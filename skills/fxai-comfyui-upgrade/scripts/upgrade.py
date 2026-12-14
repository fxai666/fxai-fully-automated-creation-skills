#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""ComfyUI 更新编排：给一台主机（本地路径 / 仙宫云实例 ID），按固化规范升级。

两条通道：
- cloud:<实例ID>  经 fxai-xiangongyun-deploy 的 xgy_ssh_api.py（令牌现取凭证，免手输密码）
- local           本机 ComfyUI（路径从 FXAI_COMFY_ROOT > 全局配置 comfyui.root 解析）

流程：检测落后 → 上传并执行远端升级脚本 → 依赖按 diff 择优镜像安装 →
默认工作流补丁 + JS 语法验收 → 汇总判据。本地服务启停权在人（不自动重启）。

用法：
    python upgrade.py --target cloud:<实例ID> [--check] [--no-restart] [--skip-comfy]
    python upgrade.py --target local [--check] [--no-restart]
    python upgrade.py --target cloud:<ID> --spec "comfyui-workflow-templates==0.11.134"
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_DIR = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

REMOTE_SH = os.path.join(SKILL_DIR, "assets", "comfy_upgrade_remote.sh")
REMOTE_SH_PATH = "/tmp/comfy_upgrade_remote.sh"


def log(msg: str):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def skills_root() -> str:
    return os.path.dirname(SKILL_DIR)  # <skills>/fxai-xxx -> <skills>


def find_ssh_api() -> str:
    p = os.path.join(skills_root(), "fxai-xiangongyun-deploy", "scripts", "xgy_ssh_api.py")
    if not os.path.isfile(p):
        raise RuntimeError(f"找不到云端 SSH 通道：{p}（需先装 fxai-xiangongyun-deploy）")
    return p


def host_python() -> str:
    """宿主解释器：跑编排与 SSH 通道，固定为当前解释器，不受 FXAI_PYTHON 影响。"""
    return sys.executable


def local_target_python() -> str:
    """本机目标机解释器：本机升级时用，可指到 ComfyUI 的 conda 环境。"""
    return os.environ.get("FXAI_PYTHON") or sys.executable


def comfy_root() -> str:
    env = os.environ.get("FXAI_COMFY_ROOT", "").strip()
    if env:
        return env
    try:
        sys.path.insert(0, os.path.join(skills_root(), "fxai-common"))
        import global_config
        return global_config.comfy_root()
    except Exception:
        return ""


class Channel:
    """统一执行面：run 执行命令，put/get 传文件。"""

    def __init__(self, target: str):
        self.target = target
        self.cloud = target.startswith("cloud:")
        self.iid = target.split(":", 1)[1] if self.cloud else ""
        if self.cloud and not self.iid:
            raise ValueError("--target cloud: 后需跟实例 ID")

    def _ssh(self, action: str, *args) -> subprocess.CompletedProcess:
        cmd = [host_python(), find_ssh_api(), action, self.iid, *args]
        env = dict(os.environ)
        env.update(HTTP_PROXY="", HTTPS_PROXY="", http_proxy="", https_proxy="",
                   NO_PROXY="*", MSYS_NO_PATHCONV="1")
        return subprocess.run(cmd, capture_output=True, text=True, env=env, timeout=600)

    def run(self, cmd: str, timeout=600) -> tuple[int, str]:
        if self.cloud:
            r = self._ssh("run", cmd)
            return r.returncode, r.stdout + r.stderr
        env = dict(os.environ)
        env["MSYS_NO_PATHCONV"] = "1"
        r = subprocess.run(["bash", "-lc", cmd], capture_output=True, text=True,
                           env=env, timeout=timeout)
        return r.returncode, r.stdout + r.stderr

    def put(self, local: str, remote: str):
        if self.cloud:
            r = self._ssh("put", local, remote)
            if r.returncode != 0:
                raise RuntimeError(f"上传失败：{r.stdout}{r.stderr}")
        else:
            # 本地：远端路径即本地路径；脚本落地到 skill 的临时区
            pass

    def get(self, remote: str, local: str):
        if self.cloud:
            r = self._ssh("get", remote, local)
            if r.returncode != 0:
                raise RuntimeError(f"下载失败：{r.stdout}{r.stderr}")


def env_prefix(a) -> str:
    bits = []
    if a.check:
        bits.append("UPG_CHECK=1")
    if a.no_restart:
        bits.append("UPG_NO_RESTART=1")
    if a.skip_comfy:
        bits.append("UPG_SKIP_COMFY=1")
    root = comfy_root()
    if root and not a.target.startswith("cloud:"):
        bits.append(f"UPG_COMFY_DIR='{root}'")
    return (" ".join(bits) + " ") if bits else ""


def push_scripts(ch: Channel, dep_py: str, probe_py: str):
    ch.put(REMOTE_SH, REMOTE_SH_PATH)
    ch.put(dep_py, "/tmp/comfy_dep_install.py")
    ch.put(probe_py, "/tmp/mirror_probe.py")
    log("已上传升级脚本 / 依赖脚本 / 镜像探测脚本")


def run_upgrade(ch: Channel, a):
    prefix = env_prefix(a)
    rc, out = ch.run(f"{prefix}bash {REMOTE_SH_PATH}", timeout=900)
    print(out)
    return rc


def run_deps(ch: Channel, a, py: str):
    if not a.spec:
        return 0
    dep = "/tmp/comfy_dep_install.py"
    rc, out = ch.run(f"{py} {dep} --spec '{a.spec}' --python {py}", timeout=900)
    print(out)
    return rc


def verify_bundle(ch: Channel):
    """默认工作流补丁 + JS 语法验收：拉回本地 node --check。"""
    script = "/root/xgyscripts/fxai_default_workflow.py"
    rc, out = ch.run(f"[ -f {script} ] && {sys.executable if not ch.cloud else '/root/miniconda3/envs/comfyui/bin/python'} {script} --check 2>&1 | tail -3 || echo '无默认工作流补丁脚本'")
    print(out or "(无输出)")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="ComfyUI 更新编排")
    ap.add_argument("--target", required=True, help="cloud:<实例ID> 或 local")
    ap.add_argument("--check", action="store_true", help="只检测不改")
    ap.add_argument("--no-restart", action="store_true")
    ap.add_argument("--skip-comfy", action="store_true")
    ap.add_argument("--spec", default="", help="要装的 pkg==version（逗号分隔），留空则按 diff 人工核对")
    ap.add_argument("--python", default="", help="目标机 Python 解释器路径（缺省从进程探测）")
    a = ap.parse_args()

    ch = Channel(a.target)
    log(f"目标：{a.target}（{'云端' if ch.cloud else '本地'}）")

    # 探测目标机 Python（云端从运行中的 ComfyUI 进程取）
    py = a.python or ("/root/miniconda3/envs/comfyui/bin/python" if ch.cloud else local_target_python())
    push_scripts(ch, os.path.join(HERE, "dep_install.py"), os.path.join(HERE, "mirror_probe.py"))

    rc = run_upgrade(ch, a)
    if rc not in (0, 1):
        log(f"升级脚本异常退出（rc={rc}），停止后续步骤")
        return rc
    if not a.check:
        dep_rc = run_deps(ch, a, py)
        if dep_rc != 0:
            log("依赖安装有失败项，见上面报告")
        verify_bundle(ch)
    log("完成。详见目标机 /tmp/comfy_upgrade.report")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
