# -*- coding: utf-8 -*-
"""多语种「中文 + 原语种」双显示的唯一判定与门禁模块。

规则（2026-12-04 用户定，程序强制）：
  · 歌词里出现非中文语种时，字幕必须逐句「原语种 + 中文译文」双行同屏显示；
  · 同一首歌的封面必须同时出现中文标题与该语种标题；
  · 译文由项目提供（歌曲.md 的「## 中文对照」），管线不擅自翻译、不静默跳过。

调用方：fxai-mv-pipeline（歌词/字幕门禁）、fxai-poster（封面门禁）、
        fxai-common/deliver_check.py（交付门禁）。
"""
import json
import os
import re
import unicodedata

CJK_RANGES = ((0x3400, 0x4DBF), (0x4E00, 0x9FFF), (0xF900, 0xFAFF))
SCRIPT_LABELS = {
    "latin": "拉丁字母", "arabic": "阿拉伯字母", "cyrillic": "西里尔字母",
    "hangul": "韩文", "kana": "日文假名", "other": "其他非中文文字",
}
FOREIGN_FONT = {"arabic": "Tahoma", "kana": "Microsoft YaHei",
                "hangul": "Microsoft YaHei", "latin": "Microsoft YaHei",
                "cyrillic": "Microsoft YaHei", "other": "Microsoft YaHei"}
CN_FONT = "Microsoft YaHei"
ASS_TAG_RE = re.compile(r"\{[^}]*\}")


def _is_cjk(ch):
    cp = ord(ch)
    return any(a <= cp <= b for a, b in CJK_RANGES)


def _script(ch):
    """返回 'zh' / 具体非中文文字类目 / None（标点、数字、空白忽略）。"""
    if _is_cjk(ch):
        return "zh"
    if ch.isspace() or ch.isdigit():
        return None
    if not unicodedata.category(ch).startswith("L"):
        return None
    cp = ord(ch)
    if 0x0600 <= cp <= 0x06FF or 0x0750 <= cp <= 0x077F or 0x08A0 <= cp <= 0x08FF:
        return "arabic"
    if 0x0400 <= cp <= 0x052F:
        return "cyrillic"
    if 0xAC00 <= cp <= 0xD7AF or 0x1100 <= cp <= 0x11FF:
        return "hangul"
    if 0x3040 <= cp <= 0x30FF:
        return "kana"
    if ("a" <= ch <= "z") or ("A" <= ch <= "Z"):
        return "latin"
    return "other"


def analyze(text):
    """统计中文 / 非中文文字占比，返回 has_foreign / scripts / 主外语类目。"""
    counts = {}
    total = 0
    for ch in (text or ""):
        s = _script(ch)
        if s:
            counts[s] = counts.get(s, 0) + 1
            total += 1
    zh = counts.get("zh", 0)
    foreign = {k: v for k, v in counts.items() if k != "zh"}
    n_for = sum(foreign.values())
    # 中文歌词里零星几个英文词不算多语种；整段外语 / 外文占比 ≥12% 才触发双语铁律。
    has = n_for >= 4 and (zh == 0 or n_for / float(total) >= 0.12)
    main = max(foreign, key=foreign.get) if foreign else ""
    return dict(has_foreign=has, zh=zh, foreign=n_for, scripts=sorted(foreign),
                main_script=main, label=SCRIPT_LABELS.get(main, ""))


def has_cjk(text):
    return any(_is_cjk(ch) for ch in (text or ""))


def has_foreign(text):
    """逐字判定是否存在非中文文字（短至一个字母也算，用于上屏双显示验收）。"""
    return any(s not in (None, "zh") for s in (_script(ch) for ch in (text or "")))


def parse_sections(md):
    out, cur, buf = {}, None, []
    for line in (md or "").splitlines():
        if line.startswith("## "):
            if cur is not None:
                out[cur] = "\n".join(buf).strip()
            cur, buf = line[3:].strip(), []
        elif cur is not None:
            buf.append(line)
    if cur is not None:
        out[cur] = "\n".join(buf).strip()
    return out


def lyric_lines(lyrics_text):
    """与 lyrics_align.parse_lyrics_struct 一致：忽略空行与 [段落] 标签行。"""
    out = []
    for line in (lyrics_text or "").splitlines():
        s = line.strip()
        if not s:
            continue
        if s.startswith("[") and s.endswith("]"):
            continue
        out.append(s)
    return out


def _read(path):
    with open(path, encoding="utf-8-sig") as f:
        return f.read()


def check_lyrics(project_dir, lyrics_text=None):
    """歌词双语门禁：多语种时要求 歌曲.md 的 ## 中文对照 与歌词逐行对应。

    返回 None（纯中文，无额外要求）或 dict(translations=[...], ...)。
    缺译文 / 行数不符 / 译文无中文 → 直接抛错，管线停在出歌与对齐之前。
    """
    song_md = os.path.join(project_dir, "歌曲.md")
    if lyrics_text is None:
        if not os.path.isfile(song_md):
            raise RuntimeError("缺少 歌曲.md：%s" % song_md)
        lyrics_text = parse_sections(_read(song_md)).get("歌词", "")
    # 只统计唱词行：`[Pre-Chorus]` / `[Verse]` 这类结构标签是排版标记，不是歌词，
    # 中文歌用英文标签不该被判成多语种（2026-12-06 修）。
    info = analyze("\n".join(lyric_lines(lyrics_text)))
    if not info["has_foreign"]:
        return None
    tr = [s.strip() for s in parse_sections(_read(song_md)).get("中文对照", "").splitlines()
          if s.strip()]
    lines = lyric_lines(lyrics_text)
    if not tr:
        raise RuntimeError(
            "[双语门禁] 歌词含%s，歌曲.md 缺少「## 中文对照」段；"
            "必须逐行提供中文译文（与 ## 歌词 的每一句一一对应）" % (info["label"] or "非中文语种"))
    if len(tr) != len(lines):
        raise RuntimeError(
            "[双语门禁] 「## 中文对照」%d 行，歌词 %d 句，必须一一对应；"
            "缺行用该句译文补齐，器乐占位句也要占一行" % (len(tr), len(lines)))
    bad = [i + 1 for i, s in enumerate(tr) if not has_cjk(s)]
    if bad:
        raise RuntimeError("[双语门禁] 中文对照第 %s 行不含中文，逐字写中文译文" %
                           "、".join(str(i) for i in bad[:8]))
    info["translations"] = tr
    info["lyric_count"] = len(lines)
    return info


def cover_foreign_title(cfg):
    """从 封面.json 读外语标题；中英双标题都要有，缺一即拦。"""
    g = cfg.get("gen_text") or {}
    title = (g.get("title") or cfg.get("title") or "").strip()
    foreign = (g.get("foreign") or cfg.get("title_foreign")
               or g.get("en") or cfg.get("title_en") or "").strip()
    if not has_cjk(title):
        raise RuntimeError("[双语门禁] 封面缺少中文标题：封面.json 的 title 必须为中文")
    if not has_foreign(foreign):
        raise RuntimeError(
            "[双语门禁] 封面缺少外语标题：封面.json 写 title_foreign（或兼容字段 title_en / "
            "gen_text.en），逐字给出该语种标题")
    return foreign


def check_cover(project_dir, cfg=None):
    """封面双语门禁。纯中文歌返回 None；多语种歌返回外语标题。"""
    song_md = os.path.join(project_dir, "歌曲.md")
    if not os.path.isfile(song_md):
        return None
    lyrics = parse_sections(_read(song_md)).get("歌词", "")
    if not analyze(lyrics)["has_foreign"]:
        return None
    if cfg is None:
        p = os.path.join(project_dir, "封面.json")
        if not os.path.isfile(p):
            raise RuntimeError("[双语门禁] 多语种歌缺少 封面.json：%s" % p)
        cfg = json.loads(_read(p))
    return cover_foreign_title(cfg)


def ass_line(original, translation, script=""):
    """ASS 双行：原文用对应字体，译文用中文字体；行内 \\fn 切换实测 libass 生效。"""
    font = FOREIGN_FONT.get(script, CN_FONT)
    return ("{\\fn%s}%s\\N{\\fn%s}%s" % (font, original, CN_FONT, translation))


def srt_line(original, translation):
    return "%s\n%s" % (original, translation)


def verify_ass(path, require=True):
    """交付门禁：ASS 每条 Dialogue 都必须同时含中文与非中文（剥掉 ASS 标签后判定）。"""
    if not os.path.isfile(path):
        if require:
            raise RuntimeError("[双语门禁] 缺少字幕文件：%s" % path)
        return False
    bad = []
    for line in _read(path).splitlines():
        if not line.startswith("Dialogue:"):
            continue
        text = ASS_TAG_RE.sub("", line.split(",", 9)[-1]).replace("\\N", "")
        if not text.strip():
            continue
        if not (has_foreign(text) and has_cjk(text)):
            bad.append(text[:24])
    if bad:
        raise RuntimeError("[双语门禁] 字幕有 %d 行未双显示：%s" %
                           (len(bad), "、".join(bad[:5])))
    return True
