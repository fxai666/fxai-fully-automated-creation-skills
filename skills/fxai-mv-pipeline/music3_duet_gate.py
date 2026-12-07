# -*- coding: utf-8 -*-
"""MiniMax Music 3 男女对唱门禁（提交生成前硬拦）。

判据来源：MiniMax 官方 music-caption-rewriter 技能
（README + SKILL.md + templates 中含 duet 的模板，如 mandopop-ballad_0003.txt）。
官方格式 = 歌词只结构标签+唱词；Vocal Details 四子项，
开头用 Singer A (Male) / Singer B (Female) 绑定性别，
分工写在 Vocal Style 的自然语言里，不逐段归属、不写静默。

用法：
    python music3_duet_gate.py <歌词单.md>
退出码：0 通过 / 1 有 ERROR。
"""
import os
import re
import sys

# 官方支持的段落结构标签（结构白名单）
SECTION_TAGS = {
    "Intro", "Verse", "Pre-Chorus", "Pre Chorus", "Chorus", "Post-Chorus",
    "Hook", "Bridge", "Build Up", "Instrumental", "Solo", "Break",
    "Interlude", "Drop", "Outro",
}
_TAG_RE = re.compile(r"^\[([^\]]+)\]\s*$")

# 歌词字段里的人声/演唱者写法（官方 lyrics 只有结构标签+唱词）
_VOCAL_TAG_RE = re.compile(
    r"\[(?:male|female|duet|both|man|woman|男声|女声|合唱|对唱)(?:\s+vocal)?\]", re.I)
_SINGER_SUFFIX_RE = re.compile(r"\[[^\]]*(?:male|female|男|女)\s*[:/：]\s*[^\]]*\]", re.I)
_SINGER_PREFIX_RE = re.compile(r"^\s*(?:[（(]\s*(?:男|女|male|female)\s*[）)]|(?:男|女)[:：])", re.I)

# Vocal Details 四子项（官方模板固定结构，中英皆认）
VD_SUBSECTIONS = (
    ("Vocal Gender & Timbre", re.compile(r"vocal\s+gender\s*(?:&|and|与|和)?\s*timbre|人声性别与?音色", re.I)),
    ("Vocal Style", re.compile(r"vocal\s+style|演唱风格", re.I)),
    ("Harmony/Backing Vocals", re.compile(r"harmony\s*/?\s*backing\s*vocals?|和声与?伴唱", re.I)),
    ("Vocal FX", re.compile(r"vocal\s+fx|人声效果", re.I)),
)

# 官方 Vocal Details 不写另一声部静默
_SILENCE_WORDS = (
    "静默", "沉默", "不出声", "不唱", "闭嘴", "保持安静", "禁声",
    "silent", "silence", "is silent", "muted", "no vocal", "not singing",
)

LYRICS_HEAD_RE = re.compile(r"^##\s+.*lyrics.*$", re.I)
VD_HEAD_RE = re.compile(r"^##\s+.*Vocal\s+Details.*$", re.I)


def _extract(text, head_re):
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if head_re.match(line.strip()):
            for j in range(i + 1, len(lines)):
                if lines[j].strip() == "```":
                    block = []
                    for k in range(j + 1, len(lines)):
                        if lines[k].strip() == "```":
                            return "\n".join(block)
                        block.append(lines[k])
    return None


def _sections(lyrics):
    return [m.group(1).strip() for line in lyrics.splitlines()
            for m in [_TAG_RE.match(line.strip())] if m]


def _check_lyrics(lyrics):
    errs = []
    if not lyrics:
        return ["缺少 lyrics 代码块"]
    sections = []
    for no, raw in enumerate(lyrics.splitlines(), 1):
        line = raw.strip()
        if not line:
            continue
        m = _TAG_RE.match(line)
        if m:
            tag = m.group(1).strip()
            sections.append(tag)
            base = re.sub(r"\s*\d+$", "", tag)
            if base not in SECTION_TAGS:
                errs.append("L%d 结构标签不在白名单: [%s]" % (no, tag))
            continue
        if _SINGER_PREFIX_RE.match(line):
            errs.append("L%d 歌词写了演唱者标记: %s" % (no, line[:30]))
        if _VOCAL_TAG_RE.search(line):
            errs.append("L%d 歌词写了人声标签: %s" % (no, line[:30]))
        if _SINGER_SUFFIX_RE.search(line):
            errs.append("L%d 标签带演唱者后缀: %s" % (no, line[:30]))
        if line.startswith("[") and line.endswith("]"):
            errs.append("L%d 方括号既非结构标签也非唱词: %s" % (no, line[:30]))
    if not sections:
        errs.append("lyrics 无段落结构标签")
    return errs


def _check_vocal_details(vd):
    errs = []
    if not vd:
        return ["缺少 Vocal Details 代码块"]
    low = vd.lower()
    for w in _SILENCE_WORDS:
        if w.lower() in low:
            errs.append("Vocal Details 写了另一声部静默: %s" % w)

    # 官方四子项必须齐备
    for name, pat in VD_SUBSECTIONS:
        if not pat.search(vd):
            errs.append("Vocal Details 缺官方子项: %s" % name)

    # 男女声都要声明
    if not re.search(r"\bmale\b|男声", vd, re.I):
        errs.append("Vocal Details 未声明男声")
    if not re.search(r"\bfemale\b|女声", vd, re.I):
        errs.append("Vocal Details 未声明女声")

    # 官方用 Singer A (Male) / Singer B (Female) 绑定；代号必须先绑定性别
    bind_re = r"(?:Singer\s*|歌手\s*)([AB])\s*[（(]\s*(male|female|男声|女声)\s*[）)]"
    binds = [(m.group(1).upper(), m.group(2).lower()) for m in re.finditer(bind_re, vd, re.I)]
    has_male_bind = any("male" in g or "男" in g for _, g in binds)
    has_female_bind = any("female" in g or "女" in g for _, g in binds)
    uses_alias = bool(re.search(r"(?:Singer\s*|歌手\s*)[AB]", vd, re.I))
    if uses_alias and not (has_male_bind and has_female_bind):
        errs.append("用 Singer A/B 代号时须以 (Male)/(Female) 绑定性别")
    if binds and len(set(binds)) < len(binds):
        errs.append("Singer 代号性别绑定冲突")
    return errs


def audit_sheet(path):
    text = open(path, encoding="utf-8").read()
    lyrics = _extract(text, LYRICS_HEAD_RE)
    vd = _extract(text, VD_HEAD_RE)
    errs = _check_lyrics(lyrics)
    errs += _check_vocal_details(vd)
    return errs


def audit(caption, lyrics):
    """产线入口：传最终送模的 caption 与 lyrics，返回 ERROR 列表。"""
    errs = _check_lyrics(lyrics)
    m = re.search(r"Vocal\s+Details\s*:?\s*\n(.*?)(?=\nArrangement|\Z)", caption, re.S | re.I)
    vd = m.group(1) if m else None
    errs += _check_vocal_details(vd)
    return errs


def main():
    if len(sys.argv) != 2:
        print("用法: python music3_duet_gate.py <歌词单.md>")
        return 2
    path = sys.argv[1]
    if not os.path.isfile(path):
        print("文件不存在: %s" % path)
        return 2
    errs = audit_sheet(path)
    if errs:
        print("[music3-duet-gate] FAIL %d 项:" % len(errs))
        for e in errs:
            print("  - " + e)
        return 1
    print("[music3-duet-gate] PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
