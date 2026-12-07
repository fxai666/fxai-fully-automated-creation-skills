# -*- coding: utf-8 -*-
# =====================================================================
# fxai-video-relay-frame —— 视频续帧（返修续接）命令行入口
#
# 作用：调 ComfyUI 的 /fxai/scene-relay/* 接口，从指定视频取尾部帧+尾音轨
#       生成续接 PT（scene_relay/N.pt），供下一段「续接段序号=N」接着生成。
#       场景：要接上一个分镜，但上一段没生成/接点被清掉时，先从已有成片造接点。
#
# 用法：
#   python relay_frame.py ensure --seg <N> --video <视频路径> [--index I] [--frames 1] [--fps 24] [--force]
#   python relay_frame.py delete --seg <N>
#   python relay_frame.py status [--seg <N>]
#   --url 显式指定服务端（缺省：探活本机 > 全局配置 comfy_url > 本机默认）
#   --json 机器读原始 JSON
#
# 只走 HTTP 接口，不扫本机磁盘；ComfyUI 可在另一台机器。
# =====================================================================
from __future__ import print_function

import argparse
import json
import os
import sys
import urllib.parse
import urllib.request

_BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(_BASE, "..", "..", "fxai-common"))
import fxai_common as fxc  # noqa: E402

fxc.allow_local()
norm_url = fxc.norm_url

LOCAL_URL = "http://127.0.0.1:8188"
GLOBAL_CFG = os.path.join(os.path.expanduser("~"), ".workbuddy", "fxai_global.json")


def _server_alive(url, timeout=1.5):
    try:
        req = urllib.request.Request(norm_url(url) + "/system_stats")
        with urllib.request.urlopen(req, timeout=timeout):
            return True
    except Exception:
        return False


def resolve_server(explicit=""):
    """显式传入 > 探活本机 > 全局配置 comfy_url > 本机默认。"""
    s = norm_url(explicit)
    if s:
        return s
    if _server_alive(LOCAL_URL):
        return LOCAL_URL
    try:
        with open(GLOBAL_CFG, encoding="utf-8") as f:
            s = norm_url(json.load(f).get("comfy_url"))
        if s:
            return s
    except Exception:
        pass
    return LOCAL_URL


def _request(url, method="GET", payload=None, timeout=60):
    op = fxc.opener()
    if method == "POST":
        body = json.dumps(payload or {}).encode("utf-8")
        req = urllib.request.Request(url, data=body,
                                     headers={"Content-Type": "application/json"})
    else:
        req = urllib.request.Request(url)
    with op.open(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


def cmd_ensure(args, base):
    payload = {"seg": args.seg, "video": args.video}
    if args.index is not None:
        payload["index"] = args.index
    if args.frames is not None:
        payload["frames"] = args.frames
    if args.fps is not None:
        payload["fps"] = args.fps
    if args.force:
        payload["force"] = True
    return _request(base + "/fxai/scene-relay/ensure", "POST", payload)


def cmd_delete(args, base):
    return _request(base + "/fxai/scene-relay/delete", "POST", {"seg": args.seg})


def cmd_status(args, base):
    url = base + "/fxai/scene-relay/status"
    if args.seg is not None:
        url += "?seg=" + str(args.seg)
    return _request(url)


def fmt(data):
    action = data.get("action")
    if action in ("created", "rebuilt", "skipped"):
        return "续接帧 %s：段号 %s → %s" % (action, data.get("seg"), data.get("path"))
    if action in ("deleted", "absent"):
        return "删除接点 %s：段号 %s" % (action, data.get("seg"))
    if "relays" in data:
        return "接点 %d 个：%s" % (data.get("count", 0),
                                 ", ".join(str(r.get("seg")) for r in data["relays"]))
    if "exists" in data:
        relay = data.get("relay") or {}
        return "段号 %s 接点%s（from_seg=%s，source=%s）" % (
            data.get("seg"), "存在" if data.get("exists") else "不存在",
            relay.get("from_seg"), relay.get("source"))
    return json.dumps(data, ensure_ascii=False)


def main():
    ap = argparse.ArgumentParser(description="视频续帧（返修续接）")
    ap.add_argument("--url", default="", help="服务端地址，缺省自动解析")
    ap.add_argument("--json", action="store_true", help="输出原始 JSON")
    sub = ap.add_subparsers(dest="cmd")

    p1 = sub.add_parser("ensure", help="生成/跳过/强制重建续接 PT")
    p1.add_argument("--seg", type=int, required=True, help="读端段号，从 0 开始；返修第 N 段填 N")
    p1.add_argument("--video", required=True, help="视频文件路径，或目录（配 --index）")
    p1.add_argument("--index", type=int, help="视频索引；填目录时取排序后第几个（从 0）")
    p1.add_argument("--frames", type=int, help="尾部帧数，默认 1")
    p1.add_argument("--fps", type=int, help="帧率，默认 24")
    p1.add_argument("--force", action="store_true", help="无条件重建覆盖")

    p2 = sub.add_parser("delete", help="删除某段续接 PT（幂等）")
    p2.add_argument("--seg", type=int, required=True)

    p3 = sub.add_parser("status", help="查一个段或全部段的续接配对")
    p3.add_argument("--seg", type=int)

    args = ap.parse_args()
    if not args.cmd:
        ap.error("需指定子命令：ensure / delete / status")

    base = resolve_server(args.url)
    fn = {"ensure": cmd_ensure, "delete": cmd_delete, "status": cmd_status}[args.cmd]
    try:
        data = fn(args, base)
    except Exception as e:
        print("视频续帧接口调用失败（%s）：%s: %s" % (base, type(e).__name__, e),
              file=sys.stderr)
        return 1
    if data.get("error"):
        print("接口返回错误：%s" % data["error"], file=sys.stderr)
        return 1
    print(json.dumps(data, ensure_ascii=False) if args.json else fmt(data))
    return 0


if __name__ == "__main__":
    sys.exit(main())
