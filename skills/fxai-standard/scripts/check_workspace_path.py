#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""项目路径写法体检：项目定位只写本地盘符规范路径。

用法：
    python check_workspace_path.py <项目根> --expect <本地规范路径> [--json]
判据：项目 *.md 与 交付清单.json 命中 UNC 写法、备用盘符或正斜杠等价写法即 ERROR。
"""
import argparse
import json
import os
import re
import sys

sys.dont_write_bytecode = True

UNC_RE = re.compile(r"(?<![A-Za-z0-9_:])\\{2,}[A-Za-z0-9_.-]+\\+[^\s]+")
DRIVE_RE = re.compile(r"(?<![A-Za-z0-9_/.:])[A-Za-z]:[\\/][^\s，。；、（）\"']+")
SKIP_DIRS = {".git", "_tmp", "__pycache__", "node_modules"}
SCAN_SUFFIX = (".md",)
EXTRA_FILE = "交付清单.json"


def norm(text):
    """分隔符与转义统一，用于同路径比对。"""
    return text.replace("\\\\", "\\").replace("/", "\\").rstrip("\\").lower()


def expected_prefix(value, expect):
    """按规范路径长度截取前缀，保留原始写法供逐字比对。"""
    return value[:len(expect)]


def check_line(line, rel, lineno, expect, project, errors):
    for m in UNC_RE.finditer(line):
        errors.append("%s:%d: UNC 路径写法「%s」" % (rel, lineno, m.group(0)))
    for m in DRIVE_RE.finditer(line):
        value = m.group(0).rstrip("`").replace("\\\\", "\\")
        normalized = norm(value)
        if project not in normalized:
            continue
        base = norm(expect)
        if normalized == base or normalized.startswith(base + "\\"):
            if expected_prefix(value, expect) != expect:
                errors.append("%s:%d: 项目路径写法「%s」，规范路径 %s"
                              % (rel, lineno, value, expect))
        else:
            errors.append("%s:%d: 项目定位盘符或目录「%s」，规范路径 %s"
                          % (rel, lineno, value, expect))


def audit(root, expect):
    errors = []
    project = expect.replace("/", "\\").rstrip("\\").split("\\")[-1]
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for name in sorted(filenames):
            if not (name.endswith(SCAN_SUFFIX) or name == EXTRA_FILE):
                continue
            path = os.path.join(dirpath, name)
            rel = os.path.relpath(path, root).replace("\\", "/")
            try:
                with open(path, "r", encoding="utf-8", errors="replace") as f:
                    lines = f.read().splitlines()
            except OSError as exc:
                errors.append("%s: 读取失败 %s" % (rel, exc))
                continue
            for lineno, line in enumerate(lines, 1):
                check_line(line, rel, lineno, expect, project, errors)
    return errors


def main():
    ap = argparse.ArgumentParser(description="项目路径写法体检")
    ap.add_argument("root", help="项目根目录")
    ap.add_argument("--expect", required=True, help="本地盘符规范路径")
    ap.add_argument("--json", action="store_true", help="机器可读输出")
    args = ap.parse_args()
    root = os.path.abspath(args.root)
    if not os.path.isdir(root):
        print("目录不存在：%s" % root)
        return 2
    errors = audit(root, args.expect)
    if args.json:
        print(json.dumps({"errors": errors, "count": len(errors)}, ensure_ascii=False))
    else:
        for item in errors:
            print("[ERROR] %s" % item)
        print("----")
        print("路径写法: ERROR %d" % len(errors))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
