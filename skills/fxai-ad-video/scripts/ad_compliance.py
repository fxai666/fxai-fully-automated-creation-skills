#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""广告合规判据（广告私有，单一真相源，各文本门禁共用一份不复制）。

《广告法》绝对化用语 / 功效承诺 / 品类禁语统一校验；词表只在本文件定义，
规范册与门禁不手抄。项目级禁语从 制作.json.banned_words 或 禁语清单.json 读。

签名（文案 / 台词两处共用一份，不复制）：
  audit(text, project="")       -> 违规字符串列表，空=通过（验文案）
  audit_lines(text, project="") -> 只抽剧情式 <d> 台词校验，复用 audit（验台词）
  list_banned(project="")       -> 禁用词清单全文，供生成前置 feeds 注入
  python ad_compliance.py --list [项目目录]             # 生成前注入禁用词清单
  python ad_compliance.py --stamp <项目目录>            # 写清单加载凭据
  python ad_compliance.py --check-stamp <项目目录>      # 验清单加载凭据
  python ad_compliance.py --lines <文本文件> [项目目录] # 验台词
  python ad_compliance.py <文本文件> [项目目录]         # 验文案
"""
import os
import re
import json
import hashlib

HARD = (
    "国家级", "最高级", "最佳", "最好", "最强", "最高", "最低", "最便宜", "最先进",
    "最安全", "最专业", "最优质", "最有效", "最快", "最全", "最大", "最新", "最棒",
    "最优", "顶级", "极品", "第一品牌", "全国第一", "世界第一", "销量第一",
    "销量冠军", "全网最低", "史上最", "绝对有效", "绝对安全", "绝无仅有", "独一无二",
    "首选", "独家", "唯一指定", "包治", "根治", "药到病除", "零风险", "包过",
    "100%有效", "永久有效", "无敌", "王牌", "特供", "专供", "彻底治愈", "保证有效",
)


def _project_banned(project):
    words = []
    if not project:
        return words
    for fn, key in (("制作.json", "banned_words"), ("禁语清单.json", None)):
        p = os.path.join(project, fn)
        if not os.path.isfile(p):
            continue
        try:
            d = json.load(open(p, encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if key:
            v = d.get(key)
        else:
            v = d if isinstance(d, list) else d.get("禁语") or d.get("words")
        if isinstance(v, list):
            words += [str(x).strip() for x in v if str(x).strip()]
        elif isinstance(v, str):
            words += [x.strip() for x in re.split(r"[,，、\n]", v) if x.strip()]
    return words


def audit(text, project=""):
    errs = []
    for w in HARD:
        if w in text:
            errs.append("命中广告法禁用词「%s」：绝对化用语/功效承诺不得写入广告内容" % w)
    for w in _project_banned(project):
        if w and w in text:
            errs.append("命中项目禁语「%s」：客户/品类红线不得写入" % w)
    return errs


def lines_of(text):
    """抽剧情式镜内台词 <d>[Chinese]...</d>；解说式无台词时返回空串。"""
    return "\n".join(re.findall(r"<d>\[Chinese\](.*?)</d>", text, re.S))


def audit_lines(text, project=""):
    """只校验台词，复用 audit（文案/台词两处同一份判据）。"""
    return audit(lines_of(text), project)


def list_banned(project=""):
    """生成前置 feeds 注入用：禁用词清单全文（含项目级禁语）。"""
    extra = _project_banned(project)
    lines = [
        "===== 广告法合规·禁用词清单（生成文案/台词前必读，写入即命中门禁）=====",
        "以下绝对化用语 / 功效承诺在任何文案、口播、镜内台词里均不得出现：",
        "、".join(HARD),
    ]
    if extra:
        lines.append("本项目客户/品类禁语（不得写入）：" + "、".join(extra))
    lines.append("校验签名：ad_compliance.audit(text, project) / audit_lines(text, project)")
    return "\n".join(lines)


def _stamp_path(project):
    return os.path.join(project, ".workbuddy", "ad-compliance-banned.json")


def _fingerprint(project):
    return hashlib.sha256(list_banned(project).encode("utf-8")).hexdigest()[:16]


def stamp(project):
    path = _stamp_path(project)
    d = os.path.dirname(path)
    if not os.path.isdir(d):
        os.makedirs(d)
    fp = _fingerprint(project)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps({"stage": "banned_words", "fingerprint": fp,
                            "source": "ad_compliance.py"}, ensure_ascii=False, indent=2) + "\n")
    print("已写禁用词清单加载凭据：" + path)
    return 0


def check_stamp(project):
    path = _stamp_path(project)
    if not os.path.isfile(path):
        print("FAIL 缺禁用词清单凭据 %s —— 先跑 --stamp" % path, file=sys.stderr)
        return 1
    got = json.load(open(path, encoding="utf-8")).get("fingerprint")
    fp = _fingerprint(project)
    if got != fp:
        print("FAIL 禁用词清单指纹不一致（重跑 --stamp）：%s / %s" % (got, fp), file=sys.stderr)
        return 1
    print("PASS 禁用词清单已前置加载，指纹 %s" % fp)
    return 0


def main():
    import sys
    argv = list(sys.argv[1:])
    if argv and argv[0] == "--list":
        print(list_banned(argv[1] if len(argv) > 1 else ""))
        return 0
    if argv and argv[0] == "--stamp":
        return stamp(argv[1] if len(argv) > 1 else ".")
    if argv and argv[0] == "--check-stamp":
        return check_stamp(argv[1] if len(argv) > 1 else ".")
    if not argv:
        print("用法：ad_compliance.py --list [项目] | --stamp <项目> | --check-stamp <项目> "
              "| --lines <文件> [项目] | <文件> [项目]", file=sys.stderr)
        return 2
    lines_only = argv[0] == "--lines"
    if lines_only:
        argv = argv[1:]
    if not argv:
        print("缺文本文件", file=sys.stderr)
        return 2
    text = open(argv[0], encoding="utf-8").read()
    project = argv[1] if len(argv) > 1 else ""
    errs = audit_lines(text, project) if lines_only else audit(text, project)
    if errs:
        print("[广告合规门禁] 未过：")
        for e in errs:
            print("  - " + e)
        return 1
    print("[广告合规门禁] PASS：无广告法禁用词/绝对化用语/项目禁语")
    return 0


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
