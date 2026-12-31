#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""角色替换链规范加载器（程序化加载，替代翻 MD 手册）。

规范全文内嵌在 ../specs/spec_*.py，本加载器按 key 输出全文、落/验加载凭据。
任务链各节点 feeds 的「读取命令」指向本脚本，chain_run.py 在每节点执行时
程序直读全文喂给模型，无需再翻任何 MD 手册。

用法：
  python load_swap_spec.py --list                      # 列出所有规范键 + 指纹
  python load_swap_spec.py 06 12                        # 输出这些键的规范全文
  python load_swap_spec.py --stamp 06 <项目根>          # 写加载凭据
  python load_swap_spec.py --check-stamp 06 <项目根>    # 验加载凭据
"""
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
SPECS_DIR = os.path.normpath(os.path.join(HERE, "..", "specs"))
from workflow_spec_data import LABELS as WF_LABELS, TEXT as WF_TEXT
if SPECS_DIR not in sys.path:
    sys.path.insert(0, SPECS_DIR)


def _load_spec(modname):
    import importlib.util as util
    path = os.path.join(SPECS_DIR, modname + ".py")
    s = util.spec_from_file_location(modname, path)
    m = util.module_from_spec(s)
    s.loader.exec_module(m)
    return m.LABEL, m.TEXT


# key -> (label, text) 惰性构建
_SPEC = {}


def _ensure():
    if _SPEC:
        return
    for key, mod in [
        ("06", "spec_06"),
        ("07", "spec_07"),
        ("12", "spec_12"),
        ("h3-02", "spec_h3_02"),
        ("std-01", "spec_std_01"),
        ("clean-01", "spec_clean_01"),
    ]:
        _SPEC[key] = _load_spec(mod)
    for key, text in WF_TEXT.items():
        _SPEC[key] = (WF_LABELS[key], text)


LABELS = {
    "06": "角色替换ComfyUI链",
    "07": "交付清单存储规范",
    "12": "角色替换任务链",
    "h3-02": "Ref2VA多参考",
    "std-01": "产出铁律",
    "clean-01": "人工判断与例外",
    "05": "人脸精修ComfyUI链",
    "08": "全场景替换工作流",
    "09": "指定人物删除",
    "10": "主体替换工作流",
    "11": "只换脸工作流",
}


def available():
    _ensure()
    return sorted(_SPEC.keys())


def get(key):
    _ensure()
    if key not in _SPEC:
        raise RuntimeError("规范键缺失于 specs/：%s（可用 %s）" % (key, " / ".join(available())))
    return _SPEC[key][1]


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
        print("【规范·%s】(程序内置·键%s·指纹%s)" % (label, key, fingerprint(key)))
        print("-" * 68)
        print(text.rstrip())
    print("=" * 68 + "\n")


def _stamp_path(key, project):
    return os.path.join(project, ".workbuddy", "swap-spec-loaded-%s.json" % key)


def cmd_stamp(key, project):
    get(key)
    path = _stamp_path(key, project)
    d = os.path.dirname(path)
    if not os.path.isdir(d):
        os.makedirs(d)
    payload = {
        "key": key, "label": LABELS.get(key, ""), "fingerprint": fingerprint(key),
        "source": "fxai-face-edit/scripts/load_swap_spec.py",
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
    print("PASS 规范 %s（%s）已加载，指纹 %s" % (key, LABELS.get(key, ""), want))
    return 0


def main():
    p = argparse.ArgumentParser(description="角色替换链规范加载器（程序化加载，替代翻手册）")
    p.add_argument("keys", nargs="*", help="要输出的规范键，如 06 07 12 h3-02 std-01 clean-01")
    p.add_argument("--list", action="store_true")
    p.add_argument("--stamp", nargs=2, metavar=("KEY", "项目根"))
    p.add_argument("--check-stamp", nargs=2, metavar=("KEY", "项目根"))
    a = p.parse_args()
    if a.list:
        for k in available():
            print("%s  %-22s 指纹 %s" % (k, LABELS.get(k, ""), fingerprint(k)))
        return 0
    if a.stamp:
        return cmd_stamp(a.stamp[0], a.stamp[1])
    if a.check_stamp:
        return cmd_check_stamp(a.check_stamp[0], a.check_stamp[1])
    if not a.keys:
        p.print_help()
        return 2
    print("===== 角色替换链规范已加载 · %s =====" % " + ".join(a.keys))
    print("（本输出即规范全文，直接消费，不必再翻 MD 手册）\n")
    print(get_many(*a.keys))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
