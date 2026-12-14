#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""跨镜像源探测包版本，按优先级返回可用源。

国内镜像优先级高于官方源；官方源仅作兜底（大 wheel 从官方源下载极慢）。
判据：pip index versions 输出的 Available versions 含目标版本即算该源有。

用法：
    python mirror_probe.py <包名> [版本] [--python <解释器>] [--json] [--timeout 秒]
    python mirror_probe.py comfyui-workflow-templates-media-assets-03 0.1.15 --json

返回（--json）：available=有该版本的源名列表（按 MIRRORS 顺序）；recommended=首选源 URL。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys

# 顺序即优先级：国内镜像在前，官方 pypi 兜底
MIRRORS = [
    ("aliyun", "https://mirrors.aliyun.com/pypi/simple/"),
    ("huawei", "https://repo.huaweicloud.com/repository/pypi/simple/"),
    ("tencent", "https://mirrors.cloud.tencent.com/pypi/simple/"),
    ("tsinghua", "https://pypi.tuna.tsinghua.edu.cn/simple/"),
    ("ustc", "https://pypi.mirrors.ustc.edu.cn/simple/"),
    ("netease", "https://mirrors.163.com/pypi/simple/"),
    ("pypi", "https://pypi.org/simple/"),
]
MIRROR_MAP = dict(MIRRORS)


def default_python() -> str:
    return os.environ.get("FXAI_PYTHON") or sys.executable


def versions_from(text: str) -> list[str]:
    m = re.search(r"Available versions:\s*([^\n]+)", text, re.I)
    if not m:
        m = re.search(r"\(([^)]+)\)", text)
    if not m:
        return []
    return [v.strip() for v in m.group(1).rstrip(",").split(",") if v.strip()]


def probe(pkg: str, py: str, timeout: int = 15) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for name, url in MIRRORS:
        try:
            r = subprocess.run(
                [py, "-m", "pip", "index", "versions", pkg, "-i", url,
                 "--timeout", str(timeout), "--retries", "1"],
                capture_output=True, text=True, timeout=timeout + 20,
            )
            out[name] = versions_from((r.stdout or "") + (r.stderr or ""))
        except Exception:
            out[name] = []
    return out


def resolve(pkg: str, version: str, py: str, timeout: int = 15) -> dict:
    data = probe(pkg, py, timeout)
    have = [name for name, _ in MIRRORS if version in data.get(name, [])]
    return {
        "pkg": pkg,
        "version": version,
        "available": have,
        "recommended": MIRROR_MAP.get(have[0]) if have else None,
        "recommended_name": have[0] if have else None,
        "versions_by_source": data,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="跨镜像源探测包版本")
    ap.add_argument("pkg")
    ap.add_argument("version", nargs="?")
    ap.add_argument("--python")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--timeout", type=int, default=15)
    a = ap.parse_args()
    py = a.python or default_python()

    if a.version:
        result = resolve(a.pkg, a.version, py, a.timeout)
    else:
        result = {"pkg": a.pkg, "versions_by_source": probe(a.pkg, py, a.timeout)}

    if a.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    elif a.version:
        print(f"{result['pkg']}=={result['version']}")
        print("有该版本的源：" + (", ".join(result["available"]) or "无"))
        print("推荐下载源：" + (result["recommended"] or "没有源提供该版本"))
    else:
        for name, url in MIRRORS:
            vs = result["versions_by_source"].get(name, [])
            print(f"{name:10} {', '.join(vs[:6]) if vs else '-'}")
    return 0 if (not a.version or result.get("available")) else 1


if __name__ == "__main__":
    raise SystemExit(main())
