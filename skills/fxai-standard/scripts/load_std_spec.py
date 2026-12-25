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

from std_spec_data import LABELS, SPEC


def available():
    return sorted(SPEC.keys())


def get(key):
    if key not in SPEC:
        raise RuntimeError("规范键缺失于 std_spec_data.SPEC：%s（可用 %s）"
                           % (key, " / ".join(available())))
    return SPEC[key]


def get_many(*keys):
    return "\n\n".join(get(k) for k in keys)


def fingerprint(key):
    return hashlib.sha256(get(key).encode("utf-8")).hexdigest()[:16]


def print_specs(pairs, title="规范"):
    print("=" * 68)
    print("[%s] 入口先读规范（每次执行固定从程序加载，读完再设计/校验）" % title)
    for label, key in pairs:
        text = get(key)
        print("\n" + "-" * 68)
        print("【规范·%s】（程序内置键 %s · 指纹 %s）" % (label, key, fingerprint(key)))
        print("-" * 68)
        print(text.rstrip())
    print("=" * 68 + "\n")


def _stamp_path(key, project):
    return os.path.join(project, ".workbuddy", "std-spec-loaded-%s.json" % key)


def cmd_stamp(key, project):
    get(key)
    path = _stamp_path(key, project)
    d = os.path.dirname(path)
    if not os.path.isdir(d):
        os.makedirs(d)
    payload = {
        "key": key,
        "label": LABELS.get(key, ""),
        "fingerprint": fingerprint(key),
        "source": "fxai-standard/scripts/load_std_spec.py",
    }
    with io.open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2) + "\n")
    print("已写入规范加载凭据：" + path)
    return 0


def cmd_check_stamp(key, project):
    path = _stamp_path(key, project)
    if not os.path.isfile(path):
        print("FAIL 缺少规范加载凭据：%s —— 本环节开工必须先跑 --stamp" % path, file=sys.stderr)
        return 1
    try:
        with io.open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception as exc:
        print("FAIL 凭据不可解析：%s" % exc, file=sys.stderr)
        return 1
    want = fingerprint(key)
    if data.get("fingerprint") != want:
        print("FAIL 规范指纹不一致（规范已更新，需重跑 --stamp）：凭据 %s / 当前 %s"
              % (data.get("fingerprint"), want), file=sys.stderr)
        return 1
    print("PASS 规范 %s（%s）已加载，指纹 %s" % (key, LABELS.get(key, ""), want))
    return 0


def main():
    p = argparse.ArgumentParser(description="标准规范加载器（程序化加载，替代翻手册）")
    p.add_argument("keys", nargs="*", help="要输出的规范键，如 01 02 14")
    p.add_argument("--list", action="store_true")
    p.add_argument("--all", action="store_true", help="输出全部标准册全文")
    p.add_argument("--stamp", nargs=2, metavar=("KEY", "项目根"))
    p.add_argument("--check-stamp", nargs=2, metavar=("KEY", "项目根"))
    a = p.parse_args()
    if a.list:
        for k in available():
            print("%s  %-28s 指纹 %s" % (k, LABELS.get(k, ""), fingerprint(k)))
        return 0
    if a.stamp:
        return cmd_stamp(a.stamp[0], a.stamp[1])
    if a.check_stamp:
        return cmd_check_stamp(a.check_stamp[0], a.check_stamp[1])
    keys = available() if a.all else a.keys
    if not keys:
        p.print_help()
        return 2
    print("===== 标准规范已加载 · %s =====" % " + ".join(keys))
    print("（本输出即规范全文，直接消费，不必再翻手册）\n")
    print(get_many(*keys))
    return 0


if __name__ == "__main__":
    sys.exit(main())
