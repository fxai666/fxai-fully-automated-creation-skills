# -*- coding: utf-8 -*-
"""预览交付网关：把「起服务 + 资源校验 + 真探活 + 出地址」焊成一条原子命令。

写稿链路里凡是「要看预览 / 要把稿子交给用户看」，只跑这一条命令。
它保证：服务必定活着、root 必定指向当前项目、资源必定齐全，才输出可呈现的地址。

做四件事（一步都不能少，全部在程序里）：
  1. ensure  本地预览服务：没起就后台拉起，已起就热切到本项目（幂等）
  2. check   资源体检：正文引用的图 / 音 / 视频缺一个就 exit 2，不算交付
  3. probe   HTTP 真探活：GET /__ping__，校验 mark 与 root 都指向当前项目；
             探活失败自动再拉起一次，仍失败 exit 3
  4. 落盘地址：stdout 输出 PREVIEW_URL=...，同时写 <项目>/.preview_url

用法：
    python preview.py "<项目目录>" [端口]              # 默认 8765
    python preview.py "<项目目录>" 8765 --no-check     # 仅调试时跳过资源体检

退出码：0=可呈现；2=资源缺失；3=服务起不来或探活失败；4=参数错

🔴 硬性约定：present_files 只准传本脚本输出的 PREVIEW_URL，
   禁止手工拼 URL，禁止直接 present doc/正文.md —— 那正是预览"掉了"的根因。
"""
import json
import os
import sys
import time
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import local_server as LS

URL_FILE = ".preview_url"
PROBE_TRIES = 20          # 探活次数
PROBE_GAP = 0.3           # 每次间隔秒
PREVIEW_IDLE_MIN = 120    # 网关拉起的服务闲置 2 小时才退（比默认 30 分钟耐活）


def probe(port):
    """真探活：HTTP 层确认服务在听、是自己的服务、root 正确。"""
    try:
        with urllib.request.urlopen("http://127.0.0.1:%d/__ping__" % port, timeout=2) as r:
            return json.loads(r.read().decode("utf-8"))
    except Exception:
        return None


def same_path(a, b):
    if not a or not b:
        return False
    return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def wait_alive(port, root):
    """轮询探活，返回可用的 ping 信息；不可用返回 None。"""
    info = None
    for _ in range(PROBE_TRIES):
        info = probe(port)
        if info and info.get("mark") == LS.MARK and same_path(info.get("root"), root):
            return info
        time.sleep(PROBE_GAP)
    return None


def main():
    args = sys.argv[1:]
    no_check = "--no-check" in args
    args = [a for a in args if a != "--no-check"]
    if not args:
        print(__doc__)
        return 4
    path = args[0]
    port = int(args[1]) if len(args) > 1 else LS.DEFAULT_PORT
    root = os.path.abspath(os.path.expanduser(path))
    if not os.path.isdir(root):
        print("[preview] 项目目录不存在：" + root, file=sys.stderr)
        return 4

    # 1. ensure：幂等起服务 / 切 root（拉起时用较长 idle，避免看稿看到一半服务自己退）
    try:
        LS.cmd_ensure(root, port, PREVIEW_IDLE_MIN)
    except SystemExit as e:
        print("[preview] 预览服务起不来：" + str(e), file=sys.stderr)
        return 3

    # 2. 资源体检：缺一个就不算交付
    if not no_check:
        try:
            LS.cmd_check(root)
        except SystemExit as e:
            if e.code not in (0, None):
                print("[preview] 资源体检未通过，这一版不许交付", file=sys.stderr)
                return 2

    # 3. 真探活：失败就再拉起一次（覆盖「会话结束进程被回收」的情况）
    info = wait_alive(port, root)
    if not info:
        print("[preview] 第一次探活失败，重启预览服务…", file=sys.stderr)
        try:
            LS.cmd_ensure(root, port, PREVIEW_IDLE_MIN)
        except SystemExit as e:
            print("[preview] 重启失败：" + str(e), file=sys.stderr)
            return 3
        info = wait_alive(port, root)
    if not info:
        print("[preview] 探活失败：服务未在 %d 端口响应或 root 不匹配" % port, file=sys.stderr)
        return 3

    # 4. 产出稳定地址 + 落盘，present_files 只认这里输出的 URL
    page = info.get("page") or LS.HTML_NAME
    url = "http://127.0.0.1:%d/%s" % (port, urllib.parse.quote(page))
    with open(os.path.join(root, URL_FILE), "w", encoding="utf-8") as f:
        f.write(url)
    print("探活通过：HTTP 200 · mark=%s · root=%s" % (LS.MARK, info.get("root")))
    print("PREVIEW_URL=" + url)
    # 🔴 呈现指令（程序写死）：present_files 只准传下面这一个 URL，
    #    禁止同时传本地 md / 图片 / 封面 —— 混传会让面板焦点落到本地文件而非服务器预览页。
    print("呈现方式：present_files(files=['%s'])，files 里只放这一条 URL，不要带本地文件" % url)
    return 0


if __name__ == "__main__":
    sys.exit(main())
