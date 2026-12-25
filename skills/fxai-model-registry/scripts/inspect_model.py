#!/usr/bin/env python3
import hashlib
import json
import os
import re
import struct
import sys
from collections import Counter


def read_header(path):
    with open(path, "rb") as f:
        raw = f.read(8)
        if len(raw) != 8:
            raise ValueError("not a safetensors file")
        n = struct.unpack("<Q", raw)[0]
        return json.loads(f.read(n))


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 22), b""):
            h.update(chunk)
    return h.hexdigest()


def norm_hints(filename, metadata):
    stem = re.sub(r"\.safetensors$", "", filename)
    hints = []
    low = stem.lower()
    ver = re.findall(r"(?:^|_)(v\d+(?:\.\d+)?)(?:_|$)", low)
    if ver:
        hints.append("version tokens: %s" % ",".join(ver))
    hints.append("tokens: %s" % " ".join(t for t in low.split("_") if t))
    title = metadata.get("modelspec.title")
    if title:
        hints.append("title: %s" % title)
    return hints


def main():
    if len(sys.argv) < 2:
        print("usage: python inspect_model.py <model.safetensors>", file=sys.stderr)
        sys.exit(2)
    path = sys.argv[1]
    if not os.path.isfile(path):
        print("file not found: %s" % path, file=sys.stderr)
        sys.exit(2)

    header = read_header(path)
    meta = header.get("__metadata__", {})
    keys = [k for k in header if k != "__metadata__"]
    prefixes = Counter(k.split(".")[0] for k in keys)
    module_top = Counter(".".join(k.split(".")[:2]) for k in keys)

    out = {
        "path": path,
        "filename": os.path.basename(path),
        "size": os.path.getsize(path),
        "sha256": sha256_file(path),
        "tensor_count": len(keys),
        "metadata": meta,
        "key_prefix_top": dict(prefixes.most_common(6)),
        "module_top": dict(module_top.most_common(10)),
        "sample_keys": keys[:8],
        "naming_hints": norm_hints(os.path.basename(path), meta),
    }
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
