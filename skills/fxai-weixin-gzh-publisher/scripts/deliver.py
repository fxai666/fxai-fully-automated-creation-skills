# -*- coding: utf-8 -*-
"""成稿交付呈现（把「写稿后看预览」这条流程用代码固化）。

一条命令强制走完四道关卡，任一环不过就不给呈现地址：
  1. 定位项目（含 doc/正文.md 的目录）
  2. 资源体检：正文 + 平台版引用的图/音/视频缺一个就拒交（exit 2）
  3. 起本地预览服务 / 热切 root（没起就后台拉起，起了就切过去）
  4. HTTP 真探活：mark 与 root 双校验，失败自动重启一次（exit 3）
  5. 落盘 <项目>/.preview_url 并输出 PREVIEW_URL=...（呈现只认这一条）

跑本脚本 = 预览必然到位。

用法：
  python deliver.py "<项目目录>" [端口]     # 成稿后：体检 + 预览 + 出地址
  python deliver.py --finish                 # 交付后：停服务 + 删预览页 + 释放端口
退出码：0=可呈现；2=资源缺失；3=服务/探活失败；4=参数或目录错
"""
import json
import os
import subprocess
import sys
import time
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
SKILLS = os.path.dirname(os.path.dirname(HERE))
LS_DIR = os.path.join(SKILLS, "fxai-local-server", "scripts")
if LS_DIR not in sys.path:
    sys.path.insert(0, LS_DIR)
import local_server as LS  # noqa: E402

IDLE_MIN = 0            # 常驻：预览期间不闲置退出，直到发布命令成功后自动收尾（见 wx_api.py _finish_preview_on_publish）
URL_FILE = ".preview_url"


def ping(port):
    try:
        with urllib.request.urlopen("http://127.0.0.1:%d/__ping__" % port, timeout=2) as r:
            return json.loads(r.read().decode("utf-8"))
    except Exception:
        return None


def same(a, b):
    return bool(a and b) and os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def wait_ready(port, root, tries=24, gap=0.25):
    for _ in range(tries):
        info = ping(port)
        if info and info.get("mark") == LS.MARK and same(info.get("root"), root):
            return info
        time.sleep(gap)
    return None


def ensure(root, port):
    try:
        LS.cmd_ensure(root, port, IDLE_MIN)
    except SystemExit as e:
        raise RuntimeError("预览服务起不来: %s" % e)


def finish_port(port):
    """收尾指定端口的预览服务：停进程 + 删状态文件 + 删预览页。

    不复用 local_server.cmd_stop —— 那个用 wmic 查进程命令行，
    部分机器 wmic 被安全策略拦截会崩；这里只认本技能 mark，按 netstat 监听 PID 直接杀。
    """
    st = LS.read_state(port) or {}
    if not LS.port_alive(port):
        removed = LS.clean_roots(st)
        sp = LS.state_path(port)
        if os.path.exists(sp):
            try:
                os.remove(sp)
            except OSError:
                pass
            print("端口 %d 没有在跑的服务%s" %
                  (port, ("；已清理残留预览页：" + "、".join(removed)) if removed else ""))
        return
    if not LS.is_our_server(port):
        raise RuntimeError("端口 %d 被别的进程占用，不碰它" % port)
    netstat = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True,
                             text=True, encoding="utf-8", errors="ignore").stdout
    pids = set()
    for line in netstat.splitlines():
        parts = line.split()
        if "127.0.0.1:%d" % port in line and "LISTENING" in line.upper() and parts:
            if parts[-1].isdigit():
                pids.add(parts[-1])
    for pid in pids:
        subprocess.run(["taskkill", "/PID", pid, "/F"], capture_output=True)
    sp = LS.state_path(port)
    if os.path.exists(sp):
        try:
            os.remove(sp)
        except OSError:
            pass
    removed = LS.clean_roots(st)
    print("已收尾端口 %d：停服务 + 删预览页 + 释放端口%s" %
          (port, ("：" + "、".join(removed)) if removed else ""))


def main():
    args = sys.argv[1:]
    if args and args[0] == "--finish":
        # 只收尾指定端口，避免误停别的预览服务；发布脚本成功后按固定端口调这里
        finish_target = int(args[1]) if len(args) > 1 else LS.DEFAULT_PORT
        finish_port(finish_target)
        return 0
    if not args:
        print(__doc__)
        return 4

    root = os.path.abspath(os.path.expanduser(args[0]))
    port = int(args[1]) if len(args) > 1 else LS.DEFAULT_PORT
    if not os.path.isdir(root):
        print("[deliver] 项目目录不存在: %s" % root, file=sys.stderr)
        return 4
    md = os.path.join(root, "doc", "正文.md")
    if not os.path.exists(md):
        md = os.path.join(root, "正文.md")
    if not os.path.exists(md):
        print("[deliver] 找不到 doc/正文.md，不给地址", file=sys.stderr)
        return 4

    # 关卡 1：资源体检——缺图直接拒交，不给地址
    try:
        LS.cmd_check(root)
    except SystemExit as e:
        print("[deliver] 资源体检未通过，拒绝呈现（exit 2）", file=sys.stderr)
        return 2

    # 关卡 2：起服务 / 热切 root
    try:
        ensure(root, port)
    except RuntimeError as e:
        print("[deliver] %s（exit 3）" % e, file=sys.stderr)
        return 3

    # 关卡 3：HTTP 真探活，失败自动重启一次
    info = wait_ready(port, root)
    if not info:
        try:
            ensure(root, port)
        except RuntimeError as e:
            print("[deliver] %s（exit 3）" % e, file=sys.stderr)
            return 3
        info = wait_ready(port, root)
    if not info:
        print("[deliver] 探活失败，不给地址（exit 3）", file=sys.stderr)
        return 3

    # 关卡 4：落盘 + 输出唯一可呈现地址
    page = info.get("page") or LS.HTML_NAME
    url = "http://127.0.0.1:%d/%s" % (port, urllib.parse.quote(page))
    with open(os.path.join(root, URL_FILE), "w", encoding="utf-8") as f:
        f.write(url)
    print("体检通过 · HTTP 200 · root=%s" % root)
    print("PREVIEW_URL=" + url)
    print("呈现：present_files(files=['%s'])" % url)
    return 0


if __name__ == "__main__":
    sys.exit(main())
