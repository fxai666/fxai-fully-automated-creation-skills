# -*- coding: utf-8 -*-
"""小说转剧本合规校验：禁载内容 / 负面清单 / 极端复仇 / 题材报审 / AI标识。

判据来源见 references/compliance-rules.md，词表变更直接改 BANNED/NEGATIVE。

用法:
    python check_compliance.py --root "<项目根>" [--strict]
"""
import argparse
import glob
import os
import re
import sys

BANNED = {
    "国安主权": ["颠覆国家", "分裂国家", "台独", "港独", "疆独", "泄露国家机密", "恐怖主义", "极端主义"],
    "民族宗教": ["煽动民族仇恨", "民族歧视", "邪教", "封建迷信活动", "破坏宗教政策"],
    "英烈文化": ["诋毁英雄", "亵渎英雄", "丑化烈士", "历史虚无主义", "文化虚无主义"],
    "未成年人": ["侵害未成年人", "儿童色情", "猥亵儿童", "诱导未成年人自残", "教唆未成年人犯罪"],
    "人格权益": ["侮辱他人", "诽谤他人", "散布他人隐私", "人肉搜索"],
    "公序良俗": ["宣扬淫秽", "宣扬赌博", "宣扬吸毒", "拜金主义", "炫富", "奢靡之风", "种族歧视", "性别歧视", "地域歧视", "职业歧视"],
    "违法犯罪": ["教唆犯罪", "传授犯罪方法", "散布虚假信息", "以暴制暴"],
}
NEGATIVE = {
    "涉儿童有害": ["儿童色情", "未成年人恋爱", "儿童成人化", "萌系擦边"],
    "软色情擦边": ["软色情", "擦边", "露骨暗示", "胸部的特写", "大腿的特写", "床上挑逗"],
    "拜金炫富": ["拜金", "炫富", "奢侈品炫耀"],
    "畸形婚恋观": ["霸道总裁爱上", "下药迷晕", "强吻壁咚", "强迫发生性关系"],
    "封建糟粕": ["封建糟粕", "重男轻女", "殉葬", "冥婚"],
    "暴力复仇": ["私刑", "灭门", "活埋", "肢解", "虐杀", "极端复仇"],
    "低俗片名": ["低俗片名"],
    "侵权盗版": ["盗版", "盗脸", "偷声", "AI换脸", "声纹克隆"],
}
SPECIAL_TOPIC = ["政治", "军事", "外交", "国家安全", "统战", "民族", "宗教", "司法", "公安"]
LEGAL_ENDING = ["报警", "警方", "法院", "法庭", "判决", "依法", "庭审", "检察院"]
HIT_RE = re.compile(r"(?:抽|扇|打|落)[^。！？]{0,6}(?:巴掌|耳光)|(?:巴掌|耳光)[^。！？]{0,6}(?:落|抽|扇)")
SELF_HIT_RE = re.compile(r"抽了自己|扇了自己|打了自己|自掌")
NO_HIT_RE = re.compile(r"停(?:在|住)|半空|扬起|落下去|不用来")
EPISODE_HIT_EXEMPT = {13}
# 内容题材规则：触发词出现时，同集必须有配套处理，否则判违规呈现
CONTENT_RULES = [
    ("前世死亡线", ["天台", "坠下", "割腕", "前世.*死"],
     ["远景", "剪影", "无伤口", "不拍", "字幕卡"], "前世死亡须远景/字卡隔离，不拍落地与伤口"),
    ("重生设定", ["重生", "再睁眼", "前世"],
     ["再睁眼", "字幕卡", "睁眼"], "重生须睁眼直接转场，不得演超自然仪式"),
    ("群体身份词", ["你们有钱人", "穷人最", "豪门都", "用出身压人"],
     ["证据", "我没有", "别用出身压人", "骗我", "法庭"], "群体身份指控须当集落到个体证据，不得妖魔化"),
    ("下跪", ["跪下", "跪着", "跪爬", "下跪", "跪在一"],
     ["保安", "请她出去", "别碰他", "证据", "法庭"], "下跪不得作为卖点，须有制止或法律收束"),
    ("法庭惩治", ["判决", "宣判", "坐牢", "报警"],
     ["证据", "法庭", "法院", "庭审", "报警", "法官"], "惩治必须走法律途径，不得私刑"),
]
SUPERNATURAL_RE = re.compile(r"投胎|转世|灵魂附身|作法|符咒|算命|风水|改命")
PROFANITY_RE = re.compile(r"妈的|操你|他妈|去死|狗杂种")
COMPLIANCE_RE = re.compile(r"^>\s*\*\*合规\*\*[：:]\s*(.+?)\s*$", re.M)
FIELD_RE = re.compile(r"([\u4e00-\u9fa5A-Za-z]+)\s*[=＝]\s*([^；;]+)")
TIME_RE = re.compile(r"^(\d+):(\d+)\s*-\s*(\d+):(\d+)")


def load(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def script_text(src):
    keep = []
    for line in src.splitlines():
        cells = line.split("|")
        if len(cells) >= 6 and TIME_RE.match(cells[2].strip()):
            keep.append(cells[3] + cells[4])
    return "\n".join(keep)


def check_hits(text, groups, prefix):
    problems = []
    for label, words in groups.items():
        for word in words:
            if word in text:
                problems.append("%s「%s」命中 %s" % (prefix, word, label))
    return problems


def check_meta(src):
    match = COMPLIANCE_RE.search(src)
    if not match:
        return ["缺合规标记行"], {}
    fields = {name: value.strip() for name, value in FIELD_RE.findall(match.group(1))}
    problems = []
    for name in ("题材", "AI", "标识", "集名"):
        if name not in fields or not fields[name]:
            problems.append("合规标记缺字段：" + name)
    if fields.get("AI") == "是" and fields.get("标识") == "无":
        problems.append("AI剧未标提示标识")
    if fields.get("AI") not in ("是", "否"):
        problems.append("合规标记 AI 字段非法：" + fields.get("AI", ""))
    return problems, fields


def check_content(text, full_src):
    problems = []
    for label, triggers, guards, hint in CONTENT_RULES:
        hit = any(re.search(word, text) for word in triggers)
        if not hit:
            continue
        if not any(word in text or word in full_src for word in guards):
            problems.append("内容题材「%s」缺配套处理：%s" % (label, hint))
    if SUPERNATURAL_RE.search(text):
        problems.append("内容题材：出现超自然/玄学渲染，须用【再睁眼】直接转场")
    if PROFANITY_RE.search(text):
        problems.append("内容题材：出现密集脏话或辱骂用语")
    return problems


REBIRTH_WORD_RE = re.compile(r"上一世|前世|重生")
ROLE_SPLIT_RE = re.compile(r"^([^：:]{1,10})[：:]\s*(.+)$")


def check_rebirth_leak(src):
    problems = []
    for line in src.splitlines():
        cells = line.split("|")
        if len(cells) < 6 or not TIME_RE.match(cells[2].strip()):
            continue
        for part in cells[4].split("／"):
            match = ROLE_SPLIT_RE.match(part.strip())
            if not match:
                continue
            role, speech = match.group(1), match.group(2)
            if not REBIRTH_WORD_RE.search(speech):
                continue
            if "旁白" in role or "OS" in role or "画外" in role:
                continue
            problems.append("重生设定被剧中人说破（%s）：%s" % (role, speech[:24]))
    return problems


def check_slaps(src, number):
    if number in EPISODE_HIT_EXEMPT:
        return 0
    count = 0
    for line in src.splitlines():
        cells = line.split("|")
        if len(cells) < 6 or not TIME_RE.match(cells[2].strip()):
            continue
        target = cells[3] + cells[4]
        if not HIT_RE.search(target):
            continue
        if SELF_HIT_RE.search(target) or NO_HIT_RE.search(target):
            continue
        count += 1
    return count


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--strict", action="store_true", help="把 WARN 计入退出码")
    args = ap.parse_args()
    scripts = sorted(glob.glob(os.path.join(args.root, "剧本", "EP*.md")))
    if not scripts:
        print("没找到剧本: %s/剧本/EP*.md" % args.root)
        return 1
    total_error = 0
    total_warn = 0
    total_slaps = 0
    special = []
    names = {}
    for path in scripts:
        src = load(path)
        name = os.path.basename(path)
        text = script_text(src)
        meta_problems, fields = check_meta(src)
        errors = meta_problems
        errors += check_hits(text, BANNED, "禁载")
        errors += check_hits(text, NEGATIVE, "负面清单")
        errors += check_content(text, src)
        errors += check_rebirth_leak(src)
        number = int(re.search(r"EP(\d+)", name).group(1))
        slaps = check_slaps(src, number)
        total_slaps += slaps
        if slaps > 1:
            errors.append("本集耳光/巴掌 %d 处，全剧上限 1 处" % slaps)
        warnings = []
        if fields.get("题材") == "特殊":
            special.append(name)
        elif any(word in text for word in SPECIAL_TOPIC):
            warnings.append("含特殊题材关键词，核对是否需按一类报审")
        names[name] = fields.get("集名", "")
        for problem in errors:
            total_error += 1
        for problem in warnings:
            total_warn += 1
        if not errors and not warnings:
            print("OK   %s" % name)
        else:
            print("ERR  %s" % name if errors else "WARN %s" % name)
            for problem in errors:
                print("     - " + problem)
            for problem in warnings:
                print("     WARN " + problem)
    dupes = [n for n in set(names.values()) if n and list(names.values()).count(n) > 1]
    if dupes:
        total_error += len(dupes)
        print("ERR  集名重复（换名反复播出红线）：" + "、".join(dupes))
    if total_slaps > 1:
        total_warn += 1
        print("WARN 全剧耳光/巴掌累计 %d 处，上限 1 处" % total_slaps)
    if special:
        print("WARN 特殊题材集（须一类备案+协审）：" + "、".join(special))
    print("---- 剧本 %d 份，ERROR %d，WARN %d，巴掌 %d"
          % (len(scripts), total_error, total_warn, total_slaps))
    return 1 if total_error or (args.strict and total_warn) else 0


if __name__ == "__main__":
    sys.exit(main())
