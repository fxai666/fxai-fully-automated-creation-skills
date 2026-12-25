#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""设计三段公用出口门禁（参数化签名方法，单一实现，三段共用不复制）。

场景设计 / 分镜设计 / 镜头设计共用本脚本，靠参数区分产物与判据：
  python ad_design_gate.py <项目> <产物逻辑名> [--heading 场景|镜头]
         [--require 关键词1,关键词2] [--tier] [--single-dir] [--lines] [--upstream 上游id]

公共判据：产物存在、长度、规格行、编号连续、画面零文字。
可选判据：--require 必填项、--tier 镜数档位、--single-dir 一镜单方向动作、--lines 只验 <d> 台词。
产物经 file_index 逻辑名读取。退出 0=过、1=未过、2=参数错。
"""
import os
import sys
import json
import re
import argparse
import importlib.util as _iu

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
from ad_common import tier_of
import ad_compliance as AC

MAKING = "制作.json"
SHOT_TIERS = {"钩子片": (1, 2), "标准片": (3, 5), "完整片": (6, 9)}
TEXT_IN_FRAME = ("字幕", "文字", "标题", "字样", "文案写", "write ", "text on screen",
                 "大字", "印字")
OPPOSITE = [("推", "拉"), ("开", "合"), ("升", "降"), ("左", "右"), ("进", "退")]


def _fi_load():
    d = HERE
    for _ in range(8):
        c = os.path.join(d, "fxai-standard", "scripts", "file_index.py")
        if os.path.isfile(c):
            s = _iu.spec_from_file_location("ad_design_fi", c)
            m = _iu.module_from_spec(s)
            s.loader.exec_module(m)
            return m
        d = os.path.dirname(d)
    return None


fi = _fi_load()


def audit(project, doc, heading="", require="", tier=False, single_dir=False, lines=False):
    path = fi.path(project, doc) if fi else os.path.join(project, doc)
    if not os.path.isfile(path):
        return ["缺产物 %s" % doc]
    text = open(path, encoding="utf-8").read().strip()
    if len(text) < 120:
        return ["%s 内容过短（<120 字）" % doc]
    errs = []
    if "规格" not in text and "画幅" not in text:
        errs.append("缺规格行：画幅 / 数量 / 帧率须在开头写死")
    nums = []
    if heading:
        nums = [int(n) for n in re.findall(r"(?:^|\n)#{2,}\s*%s\s*(\d+)" % heading, text)]
        if not nums:
            nums = [int(n) for n in re.findall(r"(?:^|\n)%s\s*(\d+)" % heading, text)]
        if not nums:
            errs.append("未解析到段落（## %s N）" % heading)
        elif nums != list(range(1, len(nums) + 1)):
            errs.append("%s号不连续：%s，应为 1..%d" % (heading, nums, len(nums)))
        if tier and nums:
            mk = os.path.join(project, MAKING)
            target = 0
            if os.path.isfile(mk):
                try:
                    target = float(json.load(open(mk, encoding="utf-8")).get("duration_target") or 0)
                except (ValueError, OSError, TypeError):
                    pass
            t = tier_of(target)
            if t:
                lo, hi = SHOT_TIERS[t]
                if not (lo <= len(nums) <= hi):
                    errs.append("镜数 %d 不在 %s 区间 %d–%d" % (len(nums), t, lo, hi))
    for kw in [x.strip() for x in require.split(",") if x.strip()]:
        if kw not in text:
            errs.append("缺必填项「%s」" % kw)
    body = "\n".join(l for l in text.splitlines()
                     if not (l.startswith("#") or l.strip().startswith("|")))
    for decl in ("画面内零文字", "画面零文字", "零文字"):
        body = body.replace(decl, "")
    for kw in TEXT_IN_FRAME:
        if kw in body:
            errs.append("画面描述出现文字指令「%s」：字幕/标题/贴片一律后期加，画面内零文字" % kw)
    if single_dir and heading:
        segs = re.split(r"(?:^|\n)#{2,}\s*%s\s*\d+" % heading, text)
        for i, seg in enumerate(segs[1:], 1):
            for a, b in OPPOSITE:
                if a in seg and b in seg and re.search(r"%s.{0,40}%s|%s.{0,40}%s" % (a, b, b, a), seg):
                    errs.append("%s%d 出现反向动作「%s/%s」：一镜只写一个方向" % (heading, i, a, b))
                    break
    errs += AC.audit_lines(text, project) if lines else AC.audit(text, project)
    return errs[:40]


def main():
    p = argparse.ArgumentParser(description="设计三段公用出口门禁")
    p.add_argument("project")
    p.add_argument("doc")
    p.add_argument("--heading", default="", choices=("", "场景", "镜头"))
    p.add_argument("--require", default="")
    p.add_argument("--tier", action="store_true")
    p.add_argument("--single-dir", action="store_true")
    p.add_argument("--lines", action="store_true", help="只验 <d> 镜内台词（镜头设计）")
    p.add_argument("--upstream", default="")
    a = p.parse_args()
    errs = audit(a.project, a.doc, a.heading, a.require, a.tier, a.single_dir, a.lines)
    if errs:
        if a.upstream:
            print("↗ 上游错误：%s：%s" % (a.upstream, errs[0]))
        print("[设计门禁] 未过：")
        for e in errs:
            print("  - " + e)
        return 1
    print("[设计门禁] PASS：%s（规格/编号/必填项/画面零文字 合规）" % a.doc)
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
