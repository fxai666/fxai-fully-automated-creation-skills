#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""生图前正面描述门禁（公共件）：所有出图技能提交生图前调用 gate(prompt)。

判据唯一真相在 image_design_data.py 的 BLOCK / EXEMPT，本模块只做判定与抛出。
"""
from __future__ import print_function
import argparse
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
from load_image_design import BLOCK, EXEMPT, check_prompt, check_outfit, check_identity


class NegativePromptError(ValueError):
    """提示词命中缺陷否定描述。"""


class OutfitInRefError(ValueError):
    """复用已含穿搭参考图时，提示词写了具体服装或缺锁定句式。"""


class IdentityInRefError(ValueError):
    """多图绑定时用了文字描述主体身份/长相/品种，违反指图锚定规范。"""


def gate(prompt, allow_negative=False, outfit_in_ref=False, ref_count=0,
         model_label="千问2.1"):
    """生图前硬门：负面描述 + 穿搭继承 + 多图身份 三道校验。

    负面门命中缺陷否定描述抛 NegativePromptError；
    outfit_in_ref=True 时穿搭门命中具体服装词或缺锁定句式抛 OutfitInRefError；
    多图（ref_count>=2 或提示词含>=2 个图片引用标签）时身份门命中文字身份描述、
    标签不连续、缺逐张锚定抛 IdentityInRefError。
    判据取 load_image_design（BLOCK/EXEMPT/OUTFIT_*/IDENTITY_* 唯一真相）；
    标签写法 <imageN> / <Picture N> 都认（节点层自动互转）。
    allow_negative=True 时只返回报告不抛错（供诊断，不供出图）。
    返回判定报告 dict。
    """
    rep = check_prompt(prompt)
    if rep["verdict"] == "FAIL" and not allow_negative:
        raise NegativePromptError(
            "提示词命中缺陷否定描述（%s）；按 fxai-image-design 否定转正面写法改写"
            % "、".join(rep["hits"]))
    outfit = check_outfit(prompt, outfit_in_ref)
    if outfit["verdict"] == "FAIL" and not allow_negative:
        raise OutfitInRefError(
            "复用已含穿搭参考图时穿搭门禁未过：%s；提示词只写穿着与参考图保持一致、不做改变"
            % outfit["summary"])
    identity = check_identity(prompt, ref_count)
    if identity["verdict"] == "FAIL" and not allow_negative:
        raise IdentityInRefError(
            "%s多图身份门禁未过：%s；身份只能靠图片引用标签指图锚定，"
            "禁止文字描述身份/长相/品种" % (model_label, identity["summary"]))
    rep["outfit"] = outfit
    rep["identity"] = identity
    return rep


def main():
    ap = argparse.ArgumentParser(description="生图前正面描述门禁（公共件）")
    ap.add_argument("--text", required=True, help="待检提示词全文")
    ap.add_argument("--outfit-in-ref", action="store_true", help="参考图已含穿搭，禁写具体服装")
    ap.add_argument("--ref-count", type=int, default=0, help="参考图张数；>=2 时启用千问2.1多图身份门")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    rep = check_prompt(a.text)
    if a.outfit_in_ref:
        rep["outfit"] = check_outfit(a.text, True)
        if rep["outfit"]["verdict"] == "FAIL":
            rep["verdict"] = "FAIL"
    ident = check_identity(a.text, a.ref_count)
    rep["identity"] = ident
    if ident["verdict"] == "FAIL":
        rep["verdict"] = "FAIL"
    if a.json:
        print(json.dumps(rep, ensure_ascii=False, indent=2))
    else:
        print("[图片设计门禁] %s：%s" % (rep["verdict"], rep["summary"]))
    return 0 if rep["verdict"] == "PASS" else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
