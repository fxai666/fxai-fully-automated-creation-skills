#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""理解需求规范加载器（按册导入，程序即规范）。

对话澄清与确认规范存在 specs/spec_01.py（每册一个 TEXT 常量），本加载器按 key
动态导入需要的那一册——运行时按 key 只加载被请求的册。这是公共数据，归
fxai-understand-needs 统一维护，各创作技能的链首「理解需求」环节复用本加载器
程序直读，MD 手册只作人读源，环节数据源一律取程序数据。

用法（cwd = 技能根或项目根均可；--stamp/--check-stamp 第二参为项目根）：
    python load_needs_spec.py --list
    python load_needs_spec.py 01
    python load_needs_spec.py --stamp 01 <项目根>
    python load_needs_spec.py --check-stamp 01 <项目根>
    python load_needs_spec.py --check-consistency
"""
from __future__ import print_function

import argparse
import hashlib
import importlib.util
import io
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SPECS_DIR = os.path.join(HERE, "specs")
REFS_DIR = os.path.join(HERE, "references")
STAMP_DIR = ".workbuddy"
_CACHE = {}

LABELS = {
    "01": "对话澄清与确认",
}


def available():
    """按文件名给键清单，不导入任何册。"""
    out = []
    for fn in os.listdir(SPECS_DIR):
        if fn.startswith("spec_") and fn.endswith(".py"):
            key = fn[len("spec_"):-len(".py")]
            if key.isdigit() and len(key) == 2:
                out.append(key)
    return sorted(out)


def _module(key):
    """按册导入：只加载 spec_<key>.py，同一进程内缓存。"""
    if key in _CACHE:
        return _CACHE[key]
    path = os.path.join(SPECS_DIR, "spec_%s.py" % key)
    if not os.path.isfile(path):
        raise RuntimeError("规范册不存在：specs/spec_%s.py（可用 %s）"
                           % (key, " / ".join(available())))
    spec = importlib.util.spec_from_file_location("needs_spec_%s" % key, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    _CACHE[key] = mod
    return mod


def get(key):
    if key not in available():
        raise RuntimeError("规范键不存在：%s（可用 %s）" % (key, " / ".join(available())))
    return _module(key).TEXT


def label(key):
    if key in LABELS:
        return LABELS[key]
    return getattr(_module(key), "LABEL", "")


def get_many(*keys):
    return "\n\n".join(get(k) for k in keys)


def fingerprint(key):
    return hashlib.sha256(get(key).encode("utf-8")).hexdigest()[:16]


def print_specs(pairs, title="规范"):
    print("=" * 68)
    print("[%s] 入口先读规范（每次执行固定从程序加载，读完再对话/确认）" % title)
    for name, key in pairs:
        text = get(key)
        print("\n" + "-" * 68)
        print("【规范·%s】(程序内置·键%s·指纹%s)" % (name, key, fingerprint(key)))
        print("-" * 68)
        print(text.rstrip())
    print("=" * 68 + "\n")


def _stamp_path(key, project):
    return os.path.join(project, STAMP_DIR, "needs-spec-loaded-%s.json" % key)


def cmd_stamp(key, project):
    get(key)
    path = _stamp_path(key, project)
    d = os.path.dirname(path)
    if not os.path.isdir(d):
        os.makedirs(d)
    payload = {
        "key": key, "label": label(key), "fingerprint": fingerprint(key),
        "source": "fxai-understand-needs/load_needs_spec.py",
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
        print("FAIL 规范指纹不一致（需重跑 --stamp）：凭据 %s / 当前 %s"
              % (data.get("fingerprint"), want), file=sys.stderr)
        return 1
    print("PASS 规范 %s（%s）已加载，指纹 %s" % (key, label(key), want))
    return 0


def cmd_check_consistency():
    """每册程序数据 ↔ 对应 md 逐字一致；任一不符即 ERROR。"""
    bad = []
    for key in available():
        md = None
        fn = ""
        for name in os.listdir(REFS_DIR):
            if name.startswith(key) and name.endswith(".md"):
                with io.open(os.path.join(REFS_DIR, name), encoding="utf-8") as f:
                    md = f.read()
                fn = name
                break
        if md is None:
            bad.append("键%s 无对应 md" % key)
        elif md != get(key):
            bad.append("键%s 与 %s 不一致" % (key, fn))
    if bad:
        for b in bad:
            print("FAIL " + b, file=sys.stderr)
        return 1
    print("PASS 程序数据与 references md 全部逐字一致（%d 册）" % len(available()))
    return 0


def main():
    p = argparse.ArgumentParser(description="理解需求规范加载器（程序化加载，替代翻手册）")
    p.add_argument("keys", nargs="*", help="要输出的规范键，如 01")
    p.add_argument("--list", action="store_true")
    p.add_argument("--stamp", nargs=2, metavar=("KEY", "项目根"))
    p.add_argument("--check-stamp", nargs=2, metavar=("KEY", "项目根"))
    p.add_argument("--check-consistency", action="store_true")
    a = p.parse_args()
    if a.list:
        for k in available():
            print("%s  %-22s 指纹 %s" % (k, label(k), fingerprint(k)))
        return 0
    if a.stamp:
        return cmd_stamp(a.stamp[0], a.stamp[1])
    if a.check_stamp:
        return cmd_check_stamp(a.check_stamp[0], a.check_stamp[1])
    if a.check_consistency:
        return cmd_check_consistency()
    if not a.keys:
        p.print_help()
        return 2
    print("===== 理解需求规范已加载 · %s =====" % " + ".join(a.keys))
    print("（本输出即规范全文，直接消费，不必再翻手册）\n")
    print(get_many(*a.keys))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
