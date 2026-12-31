#!/usr/bin/env python
# -*- coding: utf-8 -*-
import argparse
import hashlib
import io
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from ad_visual_spec_data import LABELS, SPEC


def available():
    return sorted(SPEC.keys())


def get(key):
    if key not in SPEC:
        raise RuntimeError("规范键缺失：%s（可用 %s）" % (key, " / ".join(available())))
    return SPEC[key]


def fingerprint(key):
    return hashlib.sha256(get(key).encode("utf-8")).hexdigest()[:16]


def print_specs(keys):
    for k in keys:
        print("=" * 68)
        print("[%s] 指纹 %s" % (LABELS.get(k, k), fingerprint(k)))
        print("-" * 68)
        print(get(k).rstrip())
    print("=" * 68)


def _stamp_path(key, project):
    return os.path.join(project, ".workbuddy", "spec-loaded-%s.json" % key)


def cmd_stamp(key, project):
    get(key)
    path = _stamp_path(key, project)
    d = os.path.dirname(path)
    if not os.path.isdir(d):
        os.makedirs(d)
    with io.open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps({"key": key, "label": LABELS.get(key, ""),
                            "fingerprint": fingerprint(key)},
                           ensure_ascii=False, sort_keys=True, indent=2) + "\n")
    print("已写入规范加载凭据：" + path)
    return 0


def cmd_check_stamp(key, project):
    path = _stamp_path(key, project)
    if not os.path.isfile(path):
        print("FAIL 缺少规范加载凭据：%s" % path, file=sys.stderr)
        return 1
    try:
        data = json.load(io.open(path, encoding="utf-8"))
    except Exception as exc:
        print("FAIL 凭据不可解析：%s" % exc, file=sys.stderr)
        return 1
    if data.get("fingerprint") != fingerprint(key):
        print("FAIL 规范指纹不一致（需重跑 --stamp）：%s" % key, file=sys.stderr)
        return 1
    print("PASS 规范 %s 已加载，指纹 %s" % (key, fingerprint(key)))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--stamp", nargs=2, metavar=("KEY", "项目根"))
    ap.add_argument("--check-stamp", nargs=2, metavar=("KEY", "项目根"))
    ap.add_argument("keys", nargs="*")
    a = ap.parse_args(argv)
    if a.list:
        for k in available():
            print("%-14s %-30s 指纹 %s" % (k, LABELS.get(k, ""), fingerprint(k)))
        return 0
    if a.all:
        return main(available())
    if a.stamp:
        return cmd_stamp(a.stamp[0], a.stamp[1])
    if a.check_stamp:
        return cmd_check_stamp(a.check_stamp[0], a.check_stamp[1])
    keys = a.keys or ["01"]
    try:
        print_specs(keys)
    except RuntimeError as exc:
        print("FAIL " + str(exc), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
