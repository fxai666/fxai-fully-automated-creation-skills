#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""口播脚本出口门禁（广告文案角色，单一职责）。

把广告脚本规范（程序内置键 01 片型与脚本，见 load_ad_spec.py）的硬判据程序化：
1. 口播稿.md 存在、非空；一句一行，行内 ≤25 字（TTS 单句过长掉语气）；
2. 数字用汉字写法（避免阿拉伯数字在 TTS/字体回退）；
3. 字数落在档位区间（钩子片 0–20 / 标准片 40–95 / 完整片 130–280），
   字数 ≈ 时长×5，超字压字不压语速；
4. 品牌名/电话/门店数只在片尾卡，不进口播正文。

时长从 制作.json.duration_target 读取；无目标时长时只校验逐行字数与数字写法。
退出 0=过、1=未过、2=参数错。口播稿 .txt 保持逻辑原名（不进索引改名）。
"""
import os
import sys
import json
import re
import importlib.util as _iu

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
from ad_common import tier_of
import ad_compliance as AC
SCRIPT = "口播稿.md"
MAKING = "制作.json"

# 档位字数区间（程序规范键 01）
TIER_WORDS = {
    "钩子片": (0, 20),
    "标准片": (40, 95),
    "完整片": (130, 280),
}


def _read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def audit(project):
    try:
        fi_spec = _iu.spec_from_file_location(
            "file_index", os.path.join(os.path.dirname(os.path.dirname(HERE)), "fxai-standard", "scripts", "file_index.py"))
        fi = _iu.module_from_spec(fi_spec)
        fi_spec.loader.exec_module(fi)
        path = fi.path(project, SCRIPT)
    except Exception:
        path = os.path.join(project, SCRIPT)
    if not os.path.isfile(path):
        return ["缺产物 %s" % SCRIPT]
    text = _read(path).strip()
    if not text:
        return ["口播稿为空"]
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    if not lines:
        return ["口播稿无有效行"]
    errs = []

    # 1. 逐行字数 / 一句一行
    for i, l in enumerate(lines, 1):
        cn = len(re.findall(r"[\u4e00-\u9fff]", l))
        tot = len(l)
        if tot > 25:
            errs.append("第%d行超 25 字（%d 字）：TTS 单句过长会掉语气，拆行" % (i, tot))
        if cn == 0:
            errs.append("第%d行无中文正文：%s" % (i, l[:30]))

    # 2. 数字汉字写法（口播正文里弧阿拉伯数字串视为风险）
    for i, l in enumerate(lines, 1):
        digits = re.findall(r"\d+", l)
        if digits:
            errs.append("第%d行含阿拉伯数字 %s：口播用汉字写法（如 五天四晚）" %
                        (i, "、".join(digits)))

    # 3. 档位字数区间 + 时长×5
    mk = os.path.join(project, MAKING)
    target = 0
    if os.path.isfile(mk):
        try:
            target = float(json.load(open(mk, encoding="utf-8")).get("duration_target") or 0)
        except (ValueError, OSError, TypeError):
            pass
    total_cn = sum(len(re.findall(r"[\u4e00-\u9fff]", l)) for l in lines)
    tier = tier_of(target)
    if tier:
        lo, hi = TIER_WORDS[tier]
        if not (lo <= total_cn <= hi):
            errs.append("口播字数 %d 不在 %s 区间 %d–%d（目标时长 %ss）：超字压字不压语速" %
                        (total_cn, tier, lo, hi, target))
        expect = int(target * 5)
        if total_cn > expect * 1.3:
            errs.append("口播字数 %d 远超时长×5≈%d：压字，不动语速" % (total_cn, expect))

    # 4. 品牌名/电话/门店数不进口播（电话号段特征）
    for i, l in enumerate(lines, 1):
        if re.search(r"1[3-9]\d{9}|400-?\d{3}-?\d{4}|\d+家门店", l):
            errs.append("第%d行含电话/门店数：这类信息只在片尾卡，不进口播" % i)

    # 5. 广告法合规（公用判据 ad_compliance.py，词表单一真相源）
    errs += AC.audit(text, project)

    return errs


def main():
    if len(sys.argv) < 2:
        print("用法：ad_script_gate.py <项目目录>", file=sys.stderr)
        return 2
    project = sys.argv[1]
    errs = audit(project)
    if errs:
        print("[口播脚本门禁] 未过：")
        for e in errs:
            print("  - " + e)
        return 1
    print("[口播脚本门禁] PASS：一句一行/行字数/汉字数字/档位字数/片尾信息归位 合规")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
