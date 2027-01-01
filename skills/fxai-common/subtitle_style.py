# -*- coding: utf-8 -*-
"""ASS 字幕样式与固定字号 —— 全技能唯一真相源。

规范出处：fxai-lyric-subtitle/SKILL.md「单条字幕的上限（按画面方向分档）」
   横屏按画面宽区间分两档：宽 ≤1400→32（1280×768 / 720、1344×768）、宽 >1400→36（1920×1080）；
   竖屏按画面宽区间分两档：宽 ≤960→32（704×1280 / 768×1280 / 960×1706）、宽 >960→40（1080×1920）。
   PlayResX/Y = 视频真实分辨率；Fontsize 是 em 方框像素，汉字字面约占 75%（32→24px、36→27px、40→30px）。
   2026-12-01 曾定竖屏 1080×1920 用 48（当时认为 32 显小），2026-12-12 上午并回单档 32、下午按宽 >960 补 40 档；改档只改本模块。

🔴 全技能共用本模块：MV（fxai-singing-mv）、内嵌字幕（fxai-lyric-subtitle，
   含 SRT→ASS 的 srt2ass.py）、短剧（fxai-short-drama）、幻灯片视频
   （fxai-slide-video）都从这里取字号与 ASS 表头，不得再各写一套。

历史坑：SRT 没有 PlayRes，libass 按 288 基准放大 ×(视频高/288)，竖屏 1280
就是 ×4.44，force_style 里写 28 实际烧成 124px em，是「字幕巨大」的根因。
旧「字号 ∝ 短边（横 0.056 / 竖 0.048、横 0.050 / 竖 0.042）」连续比例算法已彻底删除。
2026-12-01 起改为**离散档位**；2026-12-12 横屏改按画面宽区间：≤1400→32、>1400→36；竖屏按画面宽区间 ≤960→32、>960→40（覆盖 12-01 的 48 档）。
连续缩放与外部覆盖均不得启用；档位只在本模块登记，全技能同步。
"""
import re

# 离散档位（2026-12-12 用户定，横屏/竖屏都按**画面宽区间**分档，不按单一数值、不按比例）：
#   横屏：宽 ≤1400（1280×768 / 1280×720 / 1344×768 / 1024×768 等）→ 32
#         宽 >1400（1920×1080 / 1600×900 / 2560×1440 等）        → 36
#   竖屏：宽 ≤960（704×1280 / 768×1280 / 960×1706 等）           → 32
#         宽 >960（1080×1920 及更宽竖屏画布）                    → 40
# 竖屏各档都比同宽度横屏小一档，窄画面才放得下。
# 不按比例、不接受覆盖；超过 2200 宽的 4K 横屏暂按 36 输出、超过 1400 宽的竖屏暂按 40 输出（需另立档时改本处）。
SUBTITLE_FIXED_SIZE = {"vertical": 32, "vertical_hd": 40,
                       "landscape": 32, "landscape_hd": 36}
HORIZONTAL_HD_MIN_W = 1400    # 横屏画面宽 >1400（如 1920×1080）走 36 档；1000–1400（1280×768/720、1344×768）走 32 档
VERTICAL_HD_MIN_W = 960       # 竖屏画面宽 >960（如 1080×1920）走 40 档；≤960（768×1280、960×1706）走 32 档

# 字幕配色预设（BGR 顺序的 ASS 颜色）；颜色可换，字号档位不许换
STYLE_PRESETS = {
    "white": {"label": "A 经典白",
              "primary": "&H00FFFFFF", "outline": "&H00181A1C"},
    "cream": {"label": "B 奶油暖黄（温馨/怀旧向）",
              "primary": "&H00C8E9FF", "outline": "&H00102846"},
    "mint": {"label": "C 薄荷青（全局默认款）",
             "primary": "&H00F5FBE8", "outline": "&H003A3F0E"},
    "gold": {"label": "D 香槟金（大气/副歌感）",
             "primary": "&H00A8E4FF", "outline": "&H000E3246"},
    "sakura": {"label": "E 樱粉（甜美/情感）",
               "primary": "&H00EAE0FF", "outline": "&H002E1E3C"},
    "ice": {"label": "F 冰蓝（清冷/空灵）",
            "primary": "&H00FFF1DF", "outline": "&H00462818"},
    "drama_publish": {"label": "短剧上架发布标准（纯白字+纯黑粗描边）",
                      "primary": "&H00FFFFFF", "outline": "&H00000000",
                      "font": "Noto Sans SC", "outline_width": 3.5,
                      "shadow": 1.2, "margin_bottom_ratio": 0.16,
                      "margin_side_ratio": 0.09, "bold": 1, "spacing": 0.5},
}
DEFAULT_STYLE = "mint"
DRAMA_PUBLISH_STYLE = "drama_publish"
DRAMA_PUBLISH_FIXED_SIZE = {"vertical": 44, "vertical_hd": 64,
                            "landscape": 36, "landscape_hd": 48}
DRAMA_PUBLISH_MAX_CHARS = 12
DRAMA_PUBLISH_MIN_SECONDS = 0.55


def is_landscape(w, h):
    return int(w) >= int(h)


def fixed_font_size(w, h):
    """按画面方向 + 画面宽区间取离散档位。

    横屏（2026-12-12 用户定）：宽 ≤1400 → 32（1280×768 / 1280×720 / 1344×768 / 1024×768 同一套）；
    宽 >1400 → 36（1920×1080 / 1600×900 / 2560×1440）。
    竖屏（2026-12-12 用户定）：宽 ≤960 → 32（704×1280 / 768×1280 / 960×1706）；
    宽 >960 → 40（1080×1920 起），竖屏档始终比同宽横屏小一号。
    ASS 的 Fontsize 是 em 方框尺寸，汉字字面约占 75%：32 号 ≈ 24px 字面，36 号 ≈ 27px，40 号 ≈ 30px。
    """
    if is_landscape(w, h):
        return SUBTITLE_FIXED_SIZE["landscape_hd" if int(w) > HORIZONTAL_HD_MIN_W
                                  else "landscape"]
    return SUBTITLE_FIXED_SIZE["vertical_hd" if int(w) > VERTICAL_HD_MIN_W
                              else "vertical"]


def drama_publish_font_size(w, h):
    if is_landscape(w, h):
        return DRAMA_PUBLISH_FIXED_SIZE["landscape_hd" if int(w) > HORIZONTAL_HD_MIN_W
                                       else "landscape"]
    return DRAMA_PUBLISH_FIXED_SIZE["vertical_hd" if int(w) > VERTICAL_HD_MIN_W
                                    else "vertical"]


DRAMA_PUBLISH_BREAK_HEADS = (
    "第二天", "现在", "可是", "但是", "所以", "因为", "然后", "后来", "其实",
    "原来", "你们", "我们", "他们", "这个", "那个", "怎么", "为什么", "有没有",
    "不是", "就是", "还是", "已经", "不要", "如果", "虽然", "而且", "接着",
    "马上", "立刻", "刚才", "毕竟", "只要", "只有", "就算", "林", "陆", "苏", "孟",
    "不上", "不起", "不能", "不该", "不会", "不敢", "不止", "不够", "不对",
    "替", "把", "被", "让", "给", "拿", "跟", "对", "从", "去", "来",
)

DRAMA_PUBLISH_NO_TAIL = (
    "没", "不", "都", "也", "就", "才", "还", "已", "曾", "正", "在", "要", "会",
    "能", "可", "敢", "肯", "得", "地", "的", "了", "着", "过", "把", "被", "让",
    "给", "跟", "对", "从", "向", "往", "替", "和", "与", "及", "或", "有", "无",
    "很", "太", "更", "最", "真", "竟", "忽", "然", "刚", "又", "再", "只", "仅",
    "却", "但", "而", "因", "为", "所", "以", "于", "之", "其", "这", "那", "哪",
    "谁", "什", "么", "怎", "多", "少", "每", "各", "某", "先", "一", "二", "三",
    "四", "五", "六", "七", "八", "九", "十",
)


def _semantic_cut(chunk, target, max_chars, heads=DRAMA_PUBLISH_BREAK_HEADS):
    lo, hi = max(2, target - 4), min(len(chunk) - 2, target + 4, max_chars)
    cands = []
    for i in range(lo, hi + 1):
        if chunk[i - 1] in DRAMA_PUBLISH_NO_TAIL:
            continue
        if i >= 2 and (chunk[i - 2:i] in heads
                       or chunk[i - 1:i + 1] in heads
                       or chunk[i:i + 2] in heads):
            continue
        bonus = -1.5 if chunk[i:].startswith(tuple(heads)) else 0.0
        cands.append((abs(i - target) + bonus, i))
    if cands:
        return min(cands)[1]
    return min(target, max_chars, len(chunk) - 1)


def split_drama_subtitle(text, max_chars=DRAMA_PUBLISH_MAX_CHARS, protect=()):
    s = re.sub(r"\s+", "", str(text or ""))
    if len(s) <= max_chars:
        return [s] if s else []
    heads = set(DRAMA_PUBLISH_BREAK_HEADS) | {w for w in protect if w}
    parts = []
    for chunk in re.split(r"(?<=[，。！？、；：,.!?;:])", s):
        chunk = chunk.strip()
        if not chunk:
            continue
        while len(chunk) > max_chars:
            n = len(chunk)
            k = (n + max_chars - 1) // max_chars
            target = (n + k - 1) // k
            cut = _semantic_cut(chunk, target, max_chars, heads)
            parts.append(chunk[:cut])
            chunk = chunk[cut:]
        if chunk:
            parts.append(chunk)
    merged = []
    for p in parts:
        if merged and len(merged[-1]) + len(p) <= max_chars:
            merged[-1] += p
        else:
            merged.append(p)
    return merged


def ass_header(w=1280, h=768, style=None):
    """生成 ASS 文件头（字幕样式唯一出口）。"""
    w, h = int(w) if w else 1280, int(h) if h else 768
    name = style or DEFAULT_STYLE
    st = STYLE_PRESETS.get(name, STYLE_PRESETS[DEFAULT_STYLE])
    if name == DRAMA_PUBLISH_STYLE:
        fs = drama_publish_font_size(w, h)
        mv = max(60, int(round(h * st["margin_bottom_ratio"])))
        ml = mr = max(30, int(round(w * st["margin_side_ratio"])))
        return (
            "[Script Info]\n"
            "ScriptType: v4.00+\n"
            "PlayResX: %d\nPlayResY: %d\nWrapStyle: 0\n\n" % (w, h)
            + "[V4+ Styles]\n"
            "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
            "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, "
            "Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
            "Style: Default,%s,%d,%s,&H000000FF,%s,&H50000000,"
            "%d,0,0,0,100,100,%.1f,0,1,%.1f,%.1f,2,%d,%d,%d,1\n\n"
            % (st["font"], fs, st["primary"], st["outline"], st["bold"],
               st["spacing"], st["outline_width"], st["shadow"], ml, mr, mv)
            + "[Events]\n"
            "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Text\n"
        )
    fs = fixed_font_size(w, h)
    mv = max(24, int(round(h * 0.078)))
    return (
        "[Script Info]\n"
        "ScriptType: v4.00+\n"
        "PlayResX: %d\nPlayResY: %d\nWrapStyle: 0\n\n" % (w, h)
        + "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, "
        "Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        "Style: Default,Microsoft YaHei,%d,%s,&H000000FF,%s,&H50000000,"
        "1,0,0,0,100,100,0.8,0,1,2.5,1.2,2,30,30,%d,1\n\n" % (fs, st["primary"], st["outline"], mv)
        + "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Text\n"
    )


def assert_fixed_header(ass_text, w, h, style=None):
    """门禁：ASS 头必须带真实分辨率 PlayRes 与固定档字号，否则抛错。"""
    expect = (drama_publish_font_size(w, h) if style == DRAMA_PUBLISH_STYLE
              else fixed_font_size(w, h))
    # ASS 的 Fontsize 只是 Format 字段名，真实字号在 `Style: Default,字体,字号,...` 第三列
    m = re.search(r"^Style:\s*Default,[^,]+,(\d+)\s*,", ass_text, re.M)
    fs = int(m.group(1)) if m else -1
    pw = re.search(r"PlayResX:\s*(\d+)", ass_text)
    ph = re.search(r"PlayResY:\s*(\d+)", ass_text)
    actual = (int(pw.group(1)), int(ph.group(1))) if pw and ph else (-1, -1)
    if fs != expect:
        raise RuntimeError(f"[字幕字号门禁] 期望固定档 {expect}，实际 {fs}；按比例缩放字号不得启用")
    if actual != (int(w), int(h)):
        raise RuntimeError(f"[字幕 PlayRes 门禁] 期望 {w}x{h}，实际 {actual[0]}x{actual[1]}")
    return fs
