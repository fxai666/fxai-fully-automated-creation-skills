#!/usr/bin/env python3
"""模型登记读写维护：真实名一模型一文件，别名硬链接供 ComfyUI 节点读取。

规则固化在本文件的门禁里（REQUIRED / _check / EDITABLE），不靠文档约束：
写入必须对磁盘现役权重核 sha256、identity 锚与下载源文件名一致；改动只放行运行参数。
"""
import argparse
import hashlib
import json
import os
import sys

SKILLS_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(SKILLS_ROOT, "fxai-common"))
import global_config

COMFY_ROOT = global_config.comfy_root()
CFG_DIR = os.path.join(COMFY_ROOT, "fxai", "loras")
MODEL_DIR = os.path.join(COMFY_ROOT, "models")
FOLDERS = ("loras", "diffusion_models", "checkpoints", "latent_upscale_models")

# 登记必填与可改字段：身份锚（identity/alias/download_url/sha256/size）只能整条 write 并过门禁，set 不可改。
REQUIRED = ("identity", "download_url", "alias", "sha256", "size")
EDITABLE = ("enabled", "model_strength", "clip_strength", "trigger_words",
            "invert", "fade_start", "fade_end")


def _path(name):
    return os.path.join(CFG_DIR, name if name.endswith(".json") else name + ".json")


def _load(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def _dump(p, data):
    with open(p, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def _model_file(alias):
    for folder in FOLDERS:
        cand = os.path.join(MODEL_DIR, folder, alias + ".safetensors")
        if os.path.isfile(cand):
            return cand
    return None


def _digest(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 22), b""):
            h.update(chunk)
    return h.hexdigest()


def _check(data):
    """写入门禁：缺字段 / 版本错配 / 磁盘非现役，任一命中即拒，不落盘。"""
    missing = [k for k in REQUIRED if not data.get(k)]
    if missing:
        raise ValueError("登记缺必填字段: %s" % ", ".join(missing))
    ident = data["identity"].split("（")[0].strip()
    url_file = data["download_url"].rstrip("/").rsplit("/", 1)[-1]
    if ident != url_file:
        raise ValueError("identity(%s) 与 download_url(%s) 不一致，疑似登错版本" % (ident, url_file))
    wf = _model_file(data["alias"])
    if not wf:
        raise ValueError("磁盘无现役权重: %s.safetensors（旧版/未下载的不登记）" % data["alias"])
    real_sha, real_size = _digest(wf), os.path.getsize(wf)
    if real_sha != data["sha256"] or real_size != data["size"]:
        raise ValueError("磁盘权重与登记 sha256/size 不符，拒绝登记")
    return wf


def cmd_list(args):
    for fn in sorted(os.listdir(CFG_DIR)):
        if fn.endswith(".json"):
            print(fn)


def cmd_get(args):
    p = _path(args.name)
    if not os.path.isfile(p):
        print("NOT FOUND: " + p, file=sys.stderr)
        sys.exit(1)
    print(json.dumps(_load(p), ensure_ascii=False, indent=2))


def cmd_write(args):
    data = _load(args.json)
    try:
        _check(data)
    except ValueError as e:
        print("REJECT: %s" % e, file=sys.stderr)
        sys.exit(2)
    p = _path(args.name)
    _dump(p, data)
    alias = data["alias"]
    if alias != args.name:
        ap = _path(alias)
        if os.path.isfile(ap) and not os.path.samefile(ap, p):
            os.remove(ap)
        if not os.path.isfile(ap):
            try:
                os.link(p, ap)
                print("alias link: %s -> %s" % (alias, args.name))
            except OSError:
                _dump(ap, data)
                print("link failed, copied instead", file=sys.stderr)
    print("WROTE " + p)


def cmd_set(args):
    if args.field not in EDITABLE:
        print("REJECT: 字段 %s 是身份锚，须整条 write 并过门禁" % args.field, file=sys.stderr)
        sys.exit(2)
    p = _path(args.name)
    if not os.path.isfile(p):
        print("NOT FOUND: " + p, file=sys.stderr)
        sys.exit(1)
    data = _load(p)
    data[args.field] = args.value
    _dump(p, data)
    print("SET %s.%s = %s" % (args.name, args.field, args.value))


def cmd_verify(args):
    p = _path(args.name)
    if not os.path.isfile(p):
        print("NOT FOUND: " + p, file=sys.stderr)
        sys.exit(1)
    data = _load(p)
    try:
        _check(data)
    except ValueError as e:
        print("FAIL: %s" % e, file=sys.stderr)
        sys.exit(2)
    alias = data["alias"]
    print("OK identity=%s" % data["identity"])
    print("   download_url=%s" % data["download_url"])
    print("   alias=%s sha256=%s size=%d" % (alias, data["sha256"], data["size"]))


def main():
    ap = argparse.ArgumentParser(description="ComfyUI 模型登记读写维护")
    sub = ap.add_subparsers(dest="cmd")
    sub.add_parser("list")
    g = sub.add_parser("get"); g.add_argument("name")
    w = sub.add_parser("write"); w.add_argument("name"); w.add_argument("json")
    s = sub.add_parser("set"); s.add_argument("name"); s.add_argument("field"); s.add_argument("value")
    v = sub.add_parser("verify"); v.add_argument("name")
    args = ap.parse_args()
    if args.cmd == "list":
        cmd_list(args)
    elif args.cmd == "get":
        cmd_get(args)
    elif args.cmd == "write":
        cmd_write(args)
    elif args.cmd == "set":
        cmd_set(args)
    elif args.cmd == "verify":
        cmd_verify(args)
    else:
        ap.print_help()


if __name__ == "__main__":
    main()
