# -*- coding: utf-8 -*-
"""ASS 字幕样式与固定字号 —— 全技能唯一真相源。

规范出处：fxai-lyric-subtitle/SKILL.md「单条字幕的上限（按画面方向分档）」
   竖屏按短边分档：704 宽→32、1080 宽→48；横屏 38。PlayResX/Y = 视频真实分辨率；字号 = 真实像素。
   2026-12-01 用户定：竖屏 1080×1920 用 48（原固定 32 在新分辨率下字显小），改档只改本模块。

🔴 全技能共用本模块：MV（fxai-mv-pipeline）、内嵌字幕（fxai-lyric-subtitle，
   含 SRT→ASS 的 srt2ass.py）、短剧（fxai-short-drama）、幻灯片视频
   （fxai-slide-video）都从这里取字号与 ASS 表头，不得再各写一套。

历史坑：SRT 没有 PlayRes，libass 按 288 基准放大 ×(视频高/288)，竖屏 1280
就是 ×4.44，force_style 里写 28 实际烧成 124px em，是「字幕巨大」的根因。
旧「字号 ∝ 短边（横 0.056 / 竖 0.048、横 0.050 / 竖 0.042）」连续比例算法已彻底删除。
2026-12-01 起改为**离散档位**：竖屏按短边分 704→32 / 1080→48 两档、横屏 38，
连续缩放与外部覆盖均不得启用；档位只在本模块登记，全技能同步。
"""
import re

# 离散档位：竖屏短边两档（704→32 / 1080→48）、横屏一档 38；不按比例、不接受覆盖
SUBTITLE_FIXED_SIZE = {"vertical": 32, "vertical_hd": 48, "landscape": 38}
VERTICAL_HD_MIN_SHORT = 960  # 短边 ≥960（如 1080×1920）走 48 档；704×1280 / 768×1280 走 32 档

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
}
DEFAULT_STYLE = "mint"


def is_landscape(w, h):
    return int(w) >= int(h)


def fixed_font_size(w, h):
    """按画面方向 + 竖屏短边取离散档位；横屏恒 38，竖屏短边 ≥960 取 48、否则 32。"""
    if is_landscape(w, h):
        return SUBTITLE_FIXED_SIZE["landscape"]
    short = min(int(w), int(h))
    return SUBTITLE_FIXED_SIZE["vertical_hd" if short >= VERTICAL_HD_MIN_SHORT else "vertical"]


def ass_header(w=1280, h=768, style=None):
    """生成 ASS 文件头（字幕样式唯一出口）。

    - PlayResX/Y 必须传视频真实分辨率，否则 libass 按错误画布算坐标。
    - Fontsize 取 fixed_font_size(w, h)：横屏 38 / 竖屏短边 <960→32、≥960→48（离散档，不按比例）。
    - MarginV ∝ 高只是**下边距**定位，与字号无关（768→60，1280→100）。
    - 事件行 Text 写纯文本，不挂 \\fad 等内联特效标签（本机 libass 会当字面烧出）。
    """
    w, h = int(w) if w else 1280, int(h) if h else 768
    st = STYLE_PRESETS.get(style or DEFAULT_STYLE, STYLE_PRESETS[DEFAULT_STYLE])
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


def assert_fixed_header(ass_text, w, h):
    """门禁：ASS 头必须带真实分辨率 PlayRes 与固定档字号，否则抛错。"""
    expect = fixed_font_size(w, h)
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
