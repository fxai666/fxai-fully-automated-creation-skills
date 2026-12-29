#!/usr/bin/env python
# -*- coding: utf-8 -*-
from __future__ import print_function

import argparse
import hashlib
import io
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

from rules_data import RULES

STAGES = {
    "decompose": ["01", "04", "02"],
    "director": ["01", "02", "03", "04", "06"],
    "prompt": ["01", "02", "03", "16", "06"],
    "storyboard": ["02", "04", "03", "06"],
    "continuity": ["01", "02"],
    "scene": ["04", "01", "06"],
    "acting": ["02", "03", "06"],
}
STAGES["h3_prompt"] = STAGES["prompt"]

GENRES = ["热血战斗", "悬疑惊悚", "温馨日常", "甜宠爽文", "宏大奇观", "乡土喜乐", "歌神舞台"]


def read_doc(key):
    if key not in RULES:
        raise RuntimeError("规范键缺失于 rules_data.RULES：%s" % key)
    return RULES[key]


def slice_genre(text, genre):
    lines = text.splitlines()
    out, keep = [], False
    for line in lines:
        if line.startswith("## "):
            keep = genre in line
            if keep:
                out.append(line)
            continue
        if keep:
            out.append(line)
    return "\n".join(out).strip() if out else ""


def compact(text):
    keep = []
    for line in text.splitlines():
        s = line.strip()
        if (s.startswith("#") or re.match(r"^\d+\.\s", s)
                or s.startswith("| ") or s.startswith("- ") or s.startswith("1. [")
                or s[:2] in ("①", "②", "③", "④", "⑤", "⑥", "⑦")):
            keep.append(line)
    return "\n".join(keep)


def assemble(stage, genre=None, small=False):
    if stage not in STAGES:
        raise ValueError("未知环节：%s（可选 %s）" % (stage, " / ".join(sorted(STAGES))))
    chunks = []
    for key in STAGES[stage]:
        text = read_doc(key)
        if key == "03" and genre:
            text = slice_genre(text, genre)
            if not text:
                raise ValueError("题材未找到：%s（可选 %s）" % (genre, " / ".join(GENRES)))
        if small:
            text = compact(text)
        chunks.append(text)
    return "\n\n".join(chunks)


def fingerprint(stage, genre=None):
    blob = assemble(stage, genre)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]


def stamp_path(stage, project):
    d = os.path.join(project, ".workbuddy")
    return os.path.join(d, "rules-loaded-%s.json" % stage)


def cmd_stamp(stage, project, genre=None):
    path = stamp_path(stage, project)
    d = os.path.dirname(path)
    if not os.path.isdir(d):
        os.makedirs(d)
    payload = {
        "stage": stage,
        "genre": genre or "",
        "fingerprint": fingerprint(stage, genre),
        "source": "fxai-directing-design/scripts/load_rules.py",
    }
    text = __import__("json").dumps(payload, ensure_ascii=False, sort_keys=True, indent=2)
    with io.open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text + "\n")
    print("已写入规范加载凭据：" + path)


def cmd_check_stamp(stage, project, genre=None):
    path = stamp_path(stage, project)
    if not os.path.isfile(path):
        print("FAIL 缺少规范加载凭据：%s —— 本环节开工必须先跑 --stamp" % path, file=sys.stderr)
        return 1
    import json
    try:
        with io.open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception as exc:
        print("FAIL 凭据不可解析：%s" % exc, file=sys.stderr)
        return 1
    want = fingerprint(stage, genre)
    if data.get("fingerprint") != want:
        print("FAIL 规范指纹不一致（规范已更新，需重跑 --stamp）：凭据 %s / 当前 %s"
              % (data.get("fingerprint"), want), file=sys.stderr)
        return 1
    print("PASS 环节 %s 规范已加载（指纹 %s）" % (stage, want))
    return 0


def main():
    p = argparse.ArgumentParser(description="导演规范加载器（程序化加载，替代翻手册）")
    p.add_argument("stage", nargs="?", choices=list(STAGES))
    p.add_argument("--genre", choices=GENRES)
    p.add_argument("--compact", action="store_true", help="只输出标题与编号条目")
    p.add_argument("--plain", action="store_true", help="去掉册标题分隔，仅拼接正文")
    p.add_argument("--list", action="store_true")
    p.add_argument("--stamp", nargs=2, metavar=("STAGE", "项目根"))
    p.add_argument("--check-stamp", nargs=2, metavar=("STAGE", "项目根"))
    a = p.parse_args()

    if a.list:
        for stage, keys in sorted(STAGES.items()):
            print("%-11s → %s" % (stage, " + ".join(keys)))
        print("题材（--genre）：" + " / ".join(GENRES))
        return 0
    if a.stamp:
        cmd_stamp(a.stamp[0], a.stamp[1], a.genre)
        return 0
    if a.check_stamp:
        return cmd_check_stamp(a.check_stamp[0], a.check_stamp[1], a.genre)
    if not a.stage:
        p.print_help()
        return 2

    text = assemble(a.stage, a.genre, a.compact)
    if not a.plain:
        tag = "  [题材：%s]" % a.genre if a.genre else ""
        head = "===== 导演规范已加载 · 环节 %s%s · 指纹 %s =====" % (
            a.stage, tag, fingerprint(a.stage, a.genre))
        print(head)
        print("（本输出即本环节必须遵守的规范全文，直接消费，不必再翻手册）\n")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
