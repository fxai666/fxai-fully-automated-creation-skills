#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从本机模型库检索并按需拷贝模型到 ComfyUI 的 models/ 目录。"""
import argparse
import hashlib
import os
import shutil
import sys

SKILLS_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(SKILLS_ROOT, "fxai-common"))
import global_config

PLACEHOLDER = "put_"
COMPANION_EXT = ".metadata"
CHUNK = 1024 * 1024


def roots():
    lib = os.environ.get("FXAI_MODEL_LIBRARY", "").strip() or global_config.get("comfyui.model_library", "")
    comfy = os.environ.get("FXAI_COMFY_ROOT", "").strip() or global_config.comfy_root()
    if not lib or not os.path.isdir(lib):
        fail("模型库根未配置或不存在：设 FXAI_MODEL_LIBRARY 或全局配置 comfyui.model_library")
    if not comfy or not os.path.isdir(comfy):
        fail("ComfyUI 根未配置或不存在：设 FXAI_COMFY_ROOT 或全局配置 comfyui.root")
    return os.path.abspath(lib), os.path.abspath(comfy)


def fail(msg, code=2):
    print(msg, file=sys.stderr)
    sys.exit(code)


def human(size):
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024 or unit == "TB":
            return "%.1f %s" % (size, unit) if unit != "B" else "%d B" % size
        size /= 1024.0


def scan(lib):
    items = []
    for dp, _, fn in os.walk(lib):
        for name in fn:
            if name.startswith(PLACEHOLDER) or name.endswith(COMPANION_EXT):
                continue
            src = os.path.join(dp, name)
            try:
                size = os.path.getsize(src)
            except OSError:
                continue
            rel = os.path.relpath(src, lib).replace("\\", "/")
            items.append({"rel": rel, "size": size, "src": src})
    items.sort(key=lambda x: x["rel"].lower())
    return items


def local_of(comfy, rel):
    parts = [p for p in rel.split("/") if p and p not in (".", "..")]
    return os.path.join(comfy, "models", *parts)


def status_of(comfy, item):
    dst = local_of(comfy, item["rel"])
    if not os.path.isfile(dst):
        return "MISSING", dst
    if os.path.getsize(dst) == item["size"]:
        return "READY", dst
    return "SIZE_DIFF", dst


def rank(items, query, folder=""):
    q = query.strip().lower().replace("\\", "/")
    if not q:
        return []
    prefix = folder.strip("/").lower() + "/"
    pool = [it for it in items if not folder or it["rel"].lower().startswith(prefix)]
    exact = [it for it in pool if it["rel"].lower() == q]
    if exact:
        return [(0, exact[0])]
    base_q = os.path.basename(q)
    hits = []
    for it in pool:
        rel = it["rel"].lower()
        name = os.path.basename(rel)
        if q in rel:
            score = 0 if name == base_q else (1 if name.startswith(base_q) else 2)
        elif base_q in name:
            score = 3
        else:
            continue
        hits.append((score, len(rel), it))
    if not hits:
        return []
    hits.sort(key=lambda t: (t[0], t[1]))
    best = hits[0][0]
    return [(score, it) for score, _, it in hits if score == best]


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(CHUNK), b""):
            h.update(chunk)
    return h.hexdigest()


def copy_one(src, dst, force=False, checksum=False):
    if os.path.isfile(dst):
        if os.path.getsize(dst) == os.path.getsize(src):
            if checksum and sha256_of(dst) != sha256_of(src):
                if not force:
                    return "SIZE_DIFF"
            else:
                return "READY"
        elif not force:
            return "CONFLICT"
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    tmp = dst + ".fxai_sync_tmp"
    try:
        with open(src, "rb") as fi, open(tmp, "wb") as fo:
            shutil.copyfileobj(fi, fo, CHUNK)
        if os.path.getsize(tmp) != os.path.getsize(src):
            return "FAIL"
        if checksum and sha256_of(tmp) != sha256_of(src):
            return "FAIL"
        os.replace(tmp, dst)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    return "COPIED"


def cmd_list(lib, comfy, args):
    items = scan(lib)
    by_dir = {}
    for it in items:
        d = os.path.dirname(it["rel"]) or "(root)"
        a, b = by_dir.get(d, (0, 0))
        by_dir[d] = (a + 1, b + (1 if status_of(comfy, it)[0] == "READY" else 0))
    print("模型库: %s" % lib)
    print("ComfyUI: %s" % comfy)
    print("库文件 %d / 本地就绪 %d" % (len(items), sum(v[1] for v in by_dir.values())))
    for d in sorted(by_dir):
        print("  %-32s 库 %3d  就绪 %3d" % (d, by_dir[d][0], by_dir[d][1]))


def cmd_find(lib, comfy, args):
    items = scan(lib)
    q = args.query
    hits = rank(items, q, args.folder)
    if not hits:
        print("NO MATCH: %s" % q, file=sys.stderr)
        sys.exit(2)
    for score, it in hits[:args.limit]:
        st, dst = status_of(comfy, it)
        print("%-8s %-10s %s" % (st, human(it["size"]), it["rel"]))
    if len(hits) > args.limit:
        print("... 共 %d 项，收窄关键词或增大 --limit" % len(hits))


def cmd_missing(lib, comfy, args):
    items = scan(lib)
    missing = [it for it in items if status_of(comfy, it)[0] == "MISSING"]
    if args.folder:
        prefix = args.folder.strip("/").lower() + "/"
        missing = [it for it in missing if it["rel"].lower().startswith(prefix)]
    for it in missing[:args.limit]:
        print("%-10s %s" % (human(it["size"]), it["rel"]))
    print("缺少 %d 项%s" % (len(missing), "（仅显示前 %d）" % args.limit if len(missing) > args.limit else ""))


def cmd_get(lib, comfy, args):
    items = scan(lib)
    codes = []
    for query in args.query:
        hits = rank(items, query, args.folder)
        if not hits:
            print("NO MATCH: %s" % query, file=sys.stderr)
            codes.append(2)
            continue
        if len(hits) > 1:
            print("AMBIGUOUS: %s" % query, file=sys.stderr)
            for score, it in hits[:20]:
                print("  %-10s %s" % (human(it["size"]), it["rel"]), file=sys.stderr)
            codes.append(3)
            continue
        it = hits[0][1]
        rel = it["rel"]
        dst = (os.path.join(comfy, "models", *[p for p in args.dest.split("/") if p and p not in (".", "..")], os.path.basename(rel))
               if args.dest else local_of(comfy, rel))
        res = copy_one(it["src"], dst, args.force, args.sha256)
        print("%-9s %-10s %s -> %s" % (res, human(it["size"]), rel, dst))
        if res in ("CONFLICT", "FAIL", "SIZE_DIFF"):
            codes.append(4)
            continue
        companion = it["src"] + COMPANION_EXT
        if os.path.isfile(companion):
            cres = copy_one(companion, dst + COMPANION_EXT, args.force, args.sha256)
            print("%-9s %s" % (cres, os.path.basename(companion)))
    if codes:
        sys.exit(max(codes))


def cmd_check(lib, comfy, args):
    items = scan(lib)
    hits = rank(items, args.query, args.folder)
    if not hits or len(hits) > 1:
        print("NO MATCH OR AMBIGUOUS: %s" % args.query, file=sys.stderr)
        sys.exit(2)
    it = hits[0][1]
    st, dst = status_of(comfy, it)
    print("%-10s %s" % (st, dst))
    if st == "READY" and args.sha256:
        a, b = sha256_of(it["src"]), sha256_of(dst)
        print("SHA256 %s: %s" % ("OK" if a == b else "DIFF", a))
        sys.exit(0 if a == b else 4)
    sys.exit(0 if st == "READY" else 4)


def main():
    ap = argparse.ArgumentParser(description="ComfyUI 模型库按需取用")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list", help="列出库目录统计与本地就绪数")

    p = sub.add_parser("find", help="按关键词检索库内模型")
    p.add_argument("query", help="文件名关键词或库内相对路径")
    p.add_argument("--folder", default="", help="限定库内类别目录")
    p.add_argument("--limit", type=int, default=50)

    p = sub.add_parser("missing", help="列出库有本地缺的模型")
    p.add_argument("--folder", default="", help="限定库内类别目录")
    p.add_argument("--limit", type=int, default=50)

    p = sub.add_parser("get", help="按关键词或相对路径拷贝模型")
    p.add_argument("query", help="文件名关键词或库内相对路径", nargs="+")
    p.add_argument("--folder", default="", help="限定库内类别目录")
    p.add_argument("--dest", default="", help="覆盖目标类别目录（models/ 下）")
    p.add_argument("--force", action="store_true", help="覆盖本地同名不同大小的文件")
    p.add_argument("--sha256", action="store_true", help="按 sha256 校验")

    p = sub.add_parser("check", help="核对本地模型状态")
    p.add_argument("query", help="文件名关键词或库内相对路径")
    p.add_argument("--folder", default="", help="限定库内类别目录")
    p.add_argument("--sha256", action="store_true")

    args = ap.parse_args()
    lib, comfy = roots()
    {"list": cmd_list, "find": cmd_find, "missing": cmd_missing,
     "get": cmd_get, "check": cmd_check}[args.cmd](lib, comfy, args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
