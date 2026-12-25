#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""镜头合理性检查规范加载器（程序即规范，对外唯一出口）。

用法：
    python load_shot_logic_spec.py                  输出规范全文 + 检查清单
    python load_shot_logic_spec.py --list           列 18 项检查清单（id/分类/名称/执行方式/承载门禁）
    python load_shot_logic_spec.py --stamp <项目根>     写规范加载凭据
    python load_shot_logic_spec.py --check-stamp <项目根> 验规范已加载（指纹一致）
"""
from __future__ import print_function

import argparse
import io
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from shot_logic_spec_data import (
    LABEL, TEXT, CHECKS, IMPLEMENTED, COVERED, DEFERRED,
    get, fingerprint,
)

KEY = "shot-logic"


def _stamp_path(project):
    return os.path.join(project, ".workbuddy", "shot-logic-spec-loaded-%s.json" % KEY)


def cmd_stamp(project):
    path = _stamp_path(project)
    d = os.path.dirname(path)
    if not os.path.isdir(d):
        os.makedirs(d)
    payload = {
        "key": KEY, "label": LABEL, "fingerprint": fingerprint(),
        "source": "fxai-short-drama/load_shot_logic_spec.py",
        "checks": len(CHECKS),
    }
    with io.open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2) + "\n")
    print("已写入规范加载凭据：" + path)
    return 0


def cmd_check_stamp(project):
    path = _stamp_path(project)
    if not os.path.isfile(path):
        print("FAIL 缺少规范加载凭据：%s —— 分镜检查前必须先跑 --stamp" % path, file=sys.stderr)
        return 1
    try:
        with io.open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception as exc:
        print("FAIL 凭据不可解析：%s" % exc, file=sys.stderr)
        return 1
    want = fingerprint()
    if data.get("fingerprint") != want:
        print("FAIL 规范指纹不一致（需重跑 --stamp）：凭据 %s / 当前 %s"
              % (data.get("fingerprint"), want), file=sys.stderr)
        return 1
    print("PASS 规范 %s（%s，%d 项检查）已加载，指纹 %s" % (KEY, LABEL, len(CHECKS), want))
    return 0


def _print_list():
    print("%s · 指纹 %s · 共 %d 项（本门禁实现 %d / 已有门禁覆盖 %d / 人工 %d）"
          % (LABEL, fingerprint(), len(CHECKS), len(IMPLEMENTED), len(COVERED), len(DEFERRED)))
    print("")
    cat = ""
    for c in CHECKS:
        if c["cat"] != cat:
            cat = c["cat"]
            print("【%s】" % cat)
        print("  %-14s %-26s [%s] %s"
              % (c["id"], c["name"], c["how"], c["gate"]))
    print("")
    print("严重度：error=硬拦（必改），warn=提醒（可人工判定放行）")


def main():
    p = argparse.ArgumentParser(description="镜头合理性检查规范加载器（程序即规范）")
    p.add_argument("--list", action="store_true")
    p.add_argument("--stamp", metavar="项目根")
    p.add_argument("--check-stamp", metavar="项目根")
    a = p.parse_args()
    if a.list:
        _print_list()
        return 0
    if a.stamp:
        return cmd_stamp(a.stamp)
    if a.check_stamp:
        return cmd_check_stamp(a.check_stamp)
    print("===== %s · 指纹 %s =====" % (LABEL, fingerprint()))
    print("（本输出即规范全文，直接消费，不必再翻手册）\n")
    print(get().rstrip())
    print("")
    _print_list()
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
