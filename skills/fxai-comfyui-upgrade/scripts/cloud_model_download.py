#!/usr/bin/env python3
"""仙宫云官方「方法一」：HuggingFace 单文件高速下载（http://hf.x-gpu.com + wget -nc -P）。

在云机 Terminal 运行，不在本机跑：
  python cloud_model_download.py <HF_URL> --dir <实际模型目录/> [--as <落盘文件名>] [--size N] [--sha256 HEX]

<HF_URL> 可写 https://huggingface.co/... 或 http://hf.x-gpu.com/...，脚本自动替换域名。
--as 用于把上游文件名改成工作流引用名（同目录改名，先删旧软链/文件）。
"""
import argparse
import hashlib
import os
import subprocess
import sys


def to_xgpu(url):
    for prefix in ("https://huggingface.co", "http://huggingface.co"):
        if url.startswith(prefix):
            return "http://hf.x-gpu.com" + url[len(prefix):]
    return url


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(8 * 1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("url", help="HuggingFace 单个文件下载链接")
    ap.add_argument("--dir", required=True, help="实际模型目录（自动补末尾 /）")
    ap.add_argument("--as", dest="rename", help="下载后改名为工作流引用名")
    ap.add_argument("--size", type=int, help="期望精确字节数")
    ap.add_argument("--sha256", help="期望 sha256")
    args = ap.parse_args()

    url = to_xgpu(args.url)
    d = args.dir.rstrip("/") + "/"
    os.makedirs(d, exist_ok=True)
    base = os.path.basename(url.split("?")[0])
    target = os.path.join(d, base)
    cmd = ["wget", "-nc", "--progress=dot:giga", "-P", d, url]
    print("下载:", " ".join(cmd), flush=True)
    r = subprocess.run(cmd)
    if r.returncode != 0:
        sys.exit(f"FAIL: wget 退出码 {r.returncode}")
    if not os.path.isfile(target):
        sys.exit(f"FAIL: 目标文件不存在 {target}")

    size = os.path.getsize(target)
    if args.size is not None and size != args.size:
        sys.exit(f"FAIL: 大小不符 {size} != {args.size}")
    sha = sha256_file(target)
    if args.sha256 and sha.lower() != args.sha256.lower():
        sys.exit(f"FAIL: sha256 不符 {sha} != {args.sha256}")

    final = target
    if args.rename:
        final = os.path.join(d, args.rename)
        if os.path.lexists(final) and os.path.abspath(final) != os.path.abspath(target):
            os.remove(final)
        if os.path.abspath(final) != os.path.abspath(target):
            os.replace(target, final)
    print(f"OK: {final} size={os.path.getsize(final)} sha256={sha}", flush=True)


if __name__ == "__main__":
    main()
