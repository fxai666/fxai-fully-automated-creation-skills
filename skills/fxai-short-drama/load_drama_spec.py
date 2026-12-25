#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""短剧规范加载器（按册导入，程序即规范）。

七册规则各存一个 specs/spec_NN.py（每册一个 TEXT 常量），本加载器按 key 动态导入
需要的那一册——运行时按 key 只加载被请求的册，单次只读一册。对外唯一出口：
产出规范全文、指纹凭据（--stamp）、凭据校验（--check-stamp）、程序↔md 一致性自检
（--check-consistency）。

用法（cwd = 技能根或项目根均可；--stamp/--check-stamp 第二参为项目根）：
    python load_drama_spec.py --list
    python load_drama_spec.py 01 02 07
    python load_drama_spec.py --stamp 01 <项目根>
    python load_drama_spec.py --check-stamp 01 <项目根>
    python load_drama_spec.py --check-consistency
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
STAMP_DIR = ".workbuddy"
_CACHE = {}

LABELS = {
    "01": "镜头提示词规范",
    "02": "自查门禁判据",
    "03": "字幕与对齐",
    "04": "分段与时长",
    "05": "项目档案与资源",
    "06": "生成与交付",
    "07": "任务链与门禁",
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
    spec = importlib.util.spec_from_file_location("drama_spec_%s" % key, path)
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
    print("[%s] 入口先读规范（每次执行固定从程序加载，读完再设计/校验）" % title)
    for name, key in pairs:
        text = get(key)
        print("\n" + "-" * 68)
        print("【规范·%s】(程序内置·键%s·指纹%s)" % (name, key, fingerprint(key)))
        print("-" * 68)
        print(text.rstrip())
    print("=" * 68 + "\n")


def _stamp_path(key, project):
    return os.path.join(project, STAMP_DIR, "drama-spec-loaded-%s.json" % key)


def cmd_stamp(key, project):
    get(key)
    path = _stamp_path(key, project)
    d = os.path.dirname(path)
    if not os.path.isdir(d):
        os.makedirs(d)
    payload = {
        "key": key, "label": label(key), "fingerprint": fingerprint(key),
        "source": "fxai-short-drama/load_drama_spec.py",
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
    """程序规范自检：每册可导入、TEXT/LABEL 非空；references 目录不残留 md 手册。"""
    bad = []
    for key in available():
        try:
            t = get(key)
        except Exception as exc:
            bad.append("键%s 无法加载：%s" % (key, exc))
            continue
        if not str(t).strip():
            bad.append("键%s TEXT 为空" % key)
        if not label(key):
            bad.append("键%s LABEL 为空" % key)
    refs = os.path.join(HERE, "references")
    if os.path.isdir(refs):
        left = [x for x in os.listdir(refs) if x.endswith(".md")]
        if left:
            bad.append("references 残留 md 手册：%s" % "、".join(left))
    if bad:
        for b in bad:
            print("FAIL " + b, file=sys.stderr)
        return 1
    print("PASS 程序规范 %d 册全部可加载、TEXT 非空（单一程序源，无 md 手册）" % len(available()))
    return 0


def main():
    p = argparse.ArgumentParser(description="短剧规范加载器（按册导入，程序即规范）")
    p.add_argument("keys", nargs="*", help="要输出的规范键，如 01 04 07")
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
    print("===== 短剧规范已加载 · %s =====" % " + ".join(a.keys))
    print("（本输出即规范全文，直接消费，不必再翻手册）\n")
    print(get_many(*a.keys))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
