#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""后期转场规范程序化加载器（规范正文唯一真源 transition_data.py::SPEC）。"""
from __future__ import print_function

import argparse
import hashlib
import io
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from transition_data import SPEC

LABELS = {"01": "后期转场工序与参数", "02": "手工工序与技能边界"}


def get(key):
    if key not in SPEC:
        raise RuntimeError("规范键缺失：%s（可用 %s）" % (key, " / ".join(sorted(SPEC))))
    return SPEC[key]


def fingerprint(key=None):
    payload = "\n".join(SPEC[k] for k in sorted(SPEC)) if key is None else get(key)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def _stamp_path(project):
    return os.path.join(project, ".workbuddy", "transition-spec-loaded.json")


def cmd_stamp(project):
    path = _stamp_path(project)
    d = os.path.dirname(path)
    if not os.path.isdir(d):
        os.makedirs(d)
    with io.open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps({"source": "fxai-video-transition/scripts/load_transition_spec.py",
                            "fingerprint": fingerprint()},
                           ensure_ascii=False, sort_keys=True, indent=2) + "\n")
    print("已写入规范加载凭据：" + path)
    return 0


def cmd_check_stamp(project):
    path = _stamp_path(project)
    if not os.path.isfile(path):
        print("FAIL 缺少规范加载凭据：%s —— 开工先跑 --stamp" % path, file=sys.stderr)
        return 1
    try:
        data = json.load(io.open(path, encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print("FAIL 凭据不可解析：%s" % exc, file=sys.stderr)
        return 1
    if data.get("fingerprint") != fingerprint():
        print("FAIL 规范指纹不一致，需重跑 --stamp", file=sys.stderr)
        return 1
    print("PASS 后期转场规范已加载，指纹 %s" % fingerprint())
    return 0


def main():
    p = argparse.ArgumentParser(description="后期转场规范加载器")
    p.add_argument("keys", nargs="*", help="册号 01 / 02")
    p.add_argument("--list", action="store_true")
    p.add_argument("--stamp", metavar="项目根")
    p.add_argument("--check-stamp", metavar="项目根")
    a = p.parse_args()
    if a.list:
        for k in sorted(SPEC):
            print("%s  %-22s 指纹 %s" % (k, LABELS.get(k, ""), fingerprint(k)))
        return 0
    if a.stamp:
        return cmd_stamp(a.stamp)
    if a.check_stamp:
        return cmd_check_stamp(a.check_stamp)
    if not a.keys:
        a.keys = sorted(SPEC)
    print("===== 后期转场规范已加载 · %s =====" % " + ".join(a.keys))
    print("（本输出即规范全文，直接消费，不必再翻手册）\n")
    print("\n\n".join(get(k) for k in a.keys))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
