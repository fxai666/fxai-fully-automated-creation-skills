#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""表演设计资料加载器（程序即文档）：只读 acting_data.py 的程序数据，不读任何 MD。

对外接口（调用方一律经此取数）：
  python load_acting.py --contract                       打印输入/输出契约（JSON）
  python load_acting.py --list                           列出环节与资料册映射
  python load_acting.py <stage> [--compact]              输出该环节必须消费的表演资料全文
  python load_acting.py --stamp <STAGE> <项目根>          写资料加载凭据
  python load_acting.py --check-stamp <STAGE> <项目根>    校验本环节已加载表演资料

职责：把 acting-design 的表演资料按"环节需要"组装成可消费文本，供分镜/H3提示词环节
在写卡前程序化加载； stamp/check-stamp 让"本环节确实读过资料"可由门禁验真。
只读数据、不写产物（凭据除外）、不联网。
"""
from __future__ import print_function
import argparse
import hashlib
import io
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
from acting_data import ACTING, LABELS

# 环节 -> 需要加载的资料册。按 07 册"各产线接入方式"固化：
# 单人戏 01/03/04；对手戏加 02；双人镜加 08；每镜加 09；连续集加 05；交付前 06。
STAGES = {
    "single": ["01", "03", "04"],                 # 单人戏打底
    "duo": ["01", "03", "04", "02", "08"],        # 对手戏 + 双人调度
    "expression": ["09"],                          # 每镜面部表情（命名+拆解）
    "interaction": ["08", "09"],                   # 双人互动调度 + 表情（剧情MV六人互动主用）
    "continuity": ["05"],                           # 跨镜情绪余波继承
    "review": ["06"],                               # 交付前防假人评审
    "full": ["01", "02", "03", "04", "05", "06", "07", "08", "09"],
}

CONTRACT = {
    "程序": "load_acting.py",
    "职责": "表演设计资料加载器：按环节组装程序数据全文，供分镜/H3提示词环节程序化消费",
    "真相源": "fxai-acting-design/scripts/acting_data.py::ACTING（程序数据，不读 MD）",
    "对外方法": {
        "契约": "python load_acting.py --contract",
        "环节清单": "python load_acting.py --list",
        "加载环节资料": "python load_acting.py <stage> [--compact]",
        "写加载凭据": "python load_acting.py --stamp <STAGE> <项目根>",
        "验加载凭据": "python load_acting.py --check-stamp <STAGE> <项目根>",
    },
    "环节": sorted(STAGES.keys()),
    "退出码": {"0": "成功/凭据合格", "1": "缺凭据或指纹不符", "2": "用法错误"},
}


def read_doc(key):
    if key not in ACTING:
        raise RuntimeError("资料键缺失于 acting_data.ACTING：%s" % key)
    return ACTING[key]


def compact(text):
    keep = []
    for line in text.splitlines():
        s = line.strip()
        if (s.startswith("#") or re.match(r"^\d+\.\s", s)
                or s.startswith("| ") or s.startswith("- ")
                or s[:2] in ("①", "②", "③", "④", "⑤", "⑥", "⑦")):
            keep.append(line)
    return "\n".join(keep)


def assemble(stage, small=False):
    if stage not in STAGES:
        raise ValueError("未知环节：%s（可选 %s）" % (stage, " / ".join(sorted(STAGES))))
    chunks = []
    for key in STAGES[stage]:
        text = read_doc(key)
        if small:
            text = compact(text)
        chunks.append("【资料·%s《%s》】\n%s" % (key, LABELS.get(key, ""), text.rstrip()))
    return "\n\n".join(chunks)


def fingerprint(stage):
    return hashlib.sha256(assemble(stage).encode("utf-8")).hexdigest()[:16]


def stamp_path(stage, project):
    return os.path.join(project, ".workbuddy", "acting-loaded-%s.json" % stage)


def cmd_stamp(stage, project):
    path = stamp_path(stage, project)
    d = os.path.dirname(path)
    if not os.path.isdir(d):
        os.makedirs(d)
    payload = {
        "stage": stage, "fingerprint": fingerprint(stage),
        "source": "fxai-acting-design/scripts/load_acting.py",
        "keys": STAGES[stage],
    }
    with io.open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2) + "\n")
    print("已写入表演资料加载凭据：" + path)


def cmd_check_stamp(stage, project):
    path = stamp_path(stage, project)
    if not os.path.isfile(path):
        print("FAIL 缺表演资料加载凭据：%s —— 本环节开工必须先 --stamp" % path, file=sys.stderr)
        return 1
    try:
        with io.open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception as exc:
        print("FAIL 凭据不可解析：%s" % exc, file=sys.stderr)
        return 1
    want = fingerprint(stage)
    if data.get("fingerprint") != want:
        print("FAIL 表演资料指纹不一致（需重跑 --stamp）：凭据 %s / 当前 %s"
              % (data.get("fingerprint"), want), file=sys.stderr)
        return 1
    print("PASS 表演资料环节 %s 已加载（指纹 %s）" % (stage, want))
    return 0


def main():
    p = argparse.ArgumentParser(description="表演设计资料加载器（程序化，替代翻 MD 手册）")
    p.add_argument("stage", nargs="?", choices=list(STAGES))
    p.add_argument("--compact", action="store_true", help="只输出标题与编号条目")
    p.add_argument("--list", action="store_true")
    p.add_argument("--contract", action="store_true")
    p.add_argument("--stamp", nargs=2, metavar=("STAGE", "项目根"))
    p.add_argument("--check-stamp", nargs=2, metavar=("STAGE", "项目根"))
    a = p.parse_args()
    if a.contract:
        print(json.dumps(CONTRACT, ensure_ascii=False, indent=2))
        return 0
    if a.list:
        for stage, keys in sorted(STAGES.items()):
            print("%-11s -> %s" % (stage, " + ".join(keys)))
        return 0
    if a.stamp:
        cmd_stamp(a.stamp[0], a.stamp[1])
        return 0
    if a.check_stamp:
        return cmd_check_stamp(a.check_stamp[0], a.check_stamp[1])
    if not a.stage:
        p.print_help()
        return 2
    text = assemble(a.stage, a.compact)
    print("===== 表演资料已加载 · 环节 %s · 指纹 %s =====" % (a.stage, fingerprint(a.stage)))
    print("（本输出即本环节必须消费的表演资料全文，直接消费，不读 MD 手册）\n")
    print(text)
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
