#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""安装 ComfyUI 依赖：只装显式点名的钉死版本，自动择优镜像源，大包断点续传。

铁律：
- 不运行 pip install -r（requirements.txt 里 torch 裸写会换掉 cu132）。
- 只处理 --spec 显式给出的 pkg==version；版本来自上游 requirements 的 diff。
- 每个包先用 mirror_probe 找有该版本的国内源；官方源只在小包且国内源都没有时用。
- 大 wheel（>=BIG_WHEEL 字节）从选源取直链，curl -C - 断点续传后本地安装。

用法：
    python dep_install.py --spec "comfyui-workflow-templates==0.11.134,comfyui-workflow-templates-media-assets-03==0.1.15" \
        --python /path/to/python [--dry-run] [--report /tmp/dep.report]
    python dep_install.py --from-diff <requirements.diff文件> --python <py>
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import mirror_probe

BIG_WHEEL = 8 * 1024 * 1024  # >=8MB 走断点续传
PROTECTED = {"torch", "torchvision", "torchaudio", "torchsde", "numpy"}


def log(msg: str, report=None):
    line = f"[{time.strftime('%H:%M:%S')}] {msg}"
    print(line, flush=True)
    if report:
        with open(report, "a", encoding="utf-8") as f:
            f.write(line + "\n")


def normalize_pkg(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def parse_specs(text: str) -> list[tuple[str, str]]:
    """从逗号/换行分隔的 pkg==ver 文本提取；diff 文本取 + 行。"""
    out = []
    for raw in re.split(r"[,\n]", text):
        s = raw.strip()
        if s.startswith("+"):
            s = s[1:].strip()
        if not s or s.startswith("#"):
            continue
        m = re.match(r"^([A-Za-z0-9_.\-]+)==([0-9][A-Za-z0-9_.+!\-]*)$", s)
        if m:
            out.append((m.group(1), m.group(2)))
    return out


def pip_install(py: str, spec: str, index: str | None, report=None, timeout=180) -> bool:
    cmd = [py, "-m", "pip", "install", spec, "--timeout", "120", "--retries", "5"]
    if index:
        cmd += ["-i", index]
    log("  pip: " + " ".join(cmd), report)
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        tail = "\n".join((r.stdout or "").strip().splitlines()[-4:])
        if tail:
            log("  " + tail, report)
        return r.returncode == 0
    except subprocess.TimeoutExpired:
        log("  pip 超时", report)
        return False


def wheel_url(pkg: str, version: str, index: str, py: str) -> str | None:
    """从选源的 simple 索引页解析出 .whl 直链。"""
    base = index.rstrip("/")
    norm = normalize_pkg(pkg)
    try:
        page = urllib.parse.urljoin(base + "/", norm + "/")
        html = urllib.request.urlopen(page, timeout=30).read().decode("utf-8", "replace")
        pat = re.compile(r'href=["\']([^"\']+)["\']', re.I)
        links = [urllib.parse.urljoin(page, h) for h in pat.findall(html)]
        for u in links:
            name = u.split("/")[-1].split("#")[0]
            if re.match(rf"^{re.escape(norm)}-{re.escape(version)}.*\.whl$", name, re.I):
                return u
    except Exception:
        pass
    return None


def install_big(py: str, pkg: str, version: str, index: str, report=None) -> bool:
    """大包：取直链 + curl -C - 续传 + 本地安装。"""
    url = wheel_url(pkg, version, index, py)
    if not url:
        log("  取不到 wheel 直链，退回直接 pip", report)
        return pip_install(py, f"{pkg}=={version}", index, report, timeout=600)
    whl = os.path.join(os.environ.get("TMPDIR", "/tmp"),
                       f"{normalize_pkg(pkg)}-{version}-local.whl")
    log(f"  断点续传下载：{os.path.basename(whl)}", report)
    for _ in range(120):
        try:
            sz = os.path.getsize(whl) if os.path.exists(whl) else 0
        except OSError:
            sz = 0
        # curl -I 取 Content-Length 判完成
        try:
            r = subprocess.run(["curl", "-sIL", "--max-time", "20", url],
                               capture_output=True, text=True, timeout=30)
            sizes = re.findall(r"(?i)content-length:\s*(\d+)", r.stdout or "")
            total = int(sizes[-1]) if sizes else -1
        except Exception:
            total = -1
        if total > 0 and sz >= total:
            break
        try:
            subprocess.run(["curl", "-sL", "-C", "-", "--max-time", "60",
                            "-o", whl, url], capture_output=True, timeout=75)
        except subprocess.TimeoutExpired:
            pass
    if not os.path.exists(whl):
        return False
    ok = pip_install(py, whl, None, report, timeout=300)
    try:
        os.remove(whl)
    except OSError:
        pass
    return ok


def install_one(py: str, pkg: str, version: str, report=None, dry=False) -> bool:
    norm = normalize_pkg(pkg)
    if norm in PROTECTED:
        log(f"  {pkg} 属保护包，跳过（不得替换 cu132 torch / numpy）", report)
        return True
    spec = f"{pkg}=={version}"
    log(f"处理 {spec}", report)
    if dry:
        return True

    res = mirror_probe.resolve(pkg, version, py)
    sources = res["available"]
    log("  有该版本的国内源：" + (", ".join(sources) or "无"), report)
    if not sources:
        # 国内源都没有：小包可用官方源，大包放弃并报告
        log("  国内源均无此版本；尝试官方源", report)
        sources = ["pypi"]

    for name in sources:
        index = mirror_probe.MIRROR_MAP[name]
        log(f"  试源 {name}：{index}", report)
        # 大包走断点续传（官方源大包极慢，仅在国内源用时才试）
        if name != "pypi":
            ok = install_big(py, pkg, version, index, report)
        else:
            ok = pip_install(py, spec, index, report, timeout=600)
        if ok:
            log(f"  {spec} 安装成功（源 {name}）", report)
            return True
    log(f"  {spec} 所有源均失败", report)
    return False


def main() -> int:
    ap = argparse.ArgumentParser(description="钉死版本安装 ComfyUI 依赖")
    ap.add_argument("--spec", help="逗号/换行分隔的 pkg==version")
    ap.add_argument("--from-diff", help="requirements diff 文件（取 + 行）")
    ap.add_argument("--python", required=True)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--report", default="/tmp/comfy_dep_install.report")
    a = ap.parse_args()

    text = a.spec or ""
    if a.from_diff:
        with open(a.from_diff, encoding="utf-8", errors="replace") as f:
            text += "\n" + f.read()
    specs = parse_specs(text)
    if not specs:
        log("没有可安装的 pkg==version，退出", a.report)
        return 0
    log(f"共 {len(specs)} 个依赖待处理", a.report)
    failed = []
    for pkg, ver in specs:
        if not install_one(a.python, pkg, ver, a.report, a.dry_run):
            failed.append(f"{pkg}=={ver}")
    if failed:
        log("失败清单：" + ", ".join(failed), a.report)
        return 1
    log("全部依赖安装完成", a.report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
