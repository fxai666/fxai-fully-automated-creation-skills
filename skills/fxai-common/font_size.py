# -*- coding: utf-8 -*-
"""字幕字号查询工具：给一个画面尺寸，返回它落在哪个区间档、字号多少、一行能放几个字。

档位数值的唯一真相源是 `subtitle_style.SUBTITLE_FIXED_SIZE` / `fixed_font_size()`；
本模块只做「读表 + 区间判定 + 报表」，不另存一份字号，改档位只改 subtitle_style 一处。

用法：
    python font_size.py 1280x768                      单尺寸查询
    python font_size.py --table                       打印全部区间档
    python font_size.py --scan 1280x768,1920x1080      批量查询
    python font_size.py --range 1000-1400              查一个区间落在哪档
    python font_size.py --json 1080x1920               输出 JSON（供其它技能调用）
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import subtitle_style as _st

EM_GLYPH_RATIO = 0.75      # 微软雅黑汉字字面 ÷ em 方框
CHAR_ADVANCE_RATIO = 0.80  # 汉字横向占位 ÷ em（含 Spacing 0.8）
SIDE_MARGIN = 30           # 与 ass_header 的 MarginL / MarginR 一致

TIERS = (
    ("landscape", "横屏·小尺寸", "宽 ≤ %d" % _st.HORIZONTAL_HD_MIN_W,
     "1280×768 / 1280×720 / 1344×768 / 1024×768"),
    ("landscape_hd", "横屏·大尺寸", "宽 > %d" % _st.HORIZONTAL_HD_MIN_W,
     "1920×1080 / 1600×900 / 2560×1440"),
    ("vertical", "竖屏·小尺寸", "宽 ≤ %d" % _st.VERTICAL_HD_MIN_W,
     "704×1280 / 768×1280 / 960×1706"),
    ("vertical_hd", "竖屏·大尺寸", "宽 > %d" % _st.VERTICAL_HD_MIN_W,
     "1080×1920 及更宽竖屏"),
)
TIER_BY_KEY = dict((t[0], t) for t in TIERS)


class FontSizePicker(object):
    """一个画面尺寸的字幕字号测算：档位、字号、字面高、下边距、单行容量。"""

    def __init__(self, w, h):
        self.w, self.h = int(w), int(h)
        if self.w <= 0 or self.h <= 0:
            raise ValueError("宽高必须为正整数：%dx%d" % (self.w, self.h))
        self.landscape = _st.is_landscape(self.w, self.h)
        self.font_size = _st.fixed_font_size(self.w, self.h)
        self.key, self.tier_label, self.tier_rule, self.tier_examples = self._resolve()
        self.glyph_height = int(round(self.font_size * EM_GLYPH_RATIO))
        self.margin_v = max(24, int(round(self.h * 0.078)))
        self.char_width = self.font_size * CHAR_ADVANCE_RATIO
        usable = max(0, self.w - 2 * SIDE_MARGIN)
        self.chars_per_line = int(usable // self.char_width) if self.char_width else 0
        self.height_ratio = self.font_size / float(self.h)

    def _resolve(self):
        """落档：横屏/竖屏都看画面宽区间（与 fixed_font_size 同一判定）。"""
        if self.landscape:
            key = "landscape_hd" if self.w > _st.HORIZONTAL_HD_MIN_W else "landscape"
        else:
            key = "vertical_hd" if self.w > _st.VERTICAL_HD_MIN_W else "vertical"
        return TIER_BY_KEY[key]

    def as_dict(self):
        return {
            "size": "%dx%d" % (self.w, self.h),
            "orientation": "landscape" if self.landscape else "vertical",
            "ratio": round(self.w / float(self.h), 4),
            "tier": self.key,
            "tier_label": self.tier_label,
            "tier_rule": self.tier_rule,
            "font_size": self.font_size,
            "glyph_height": self.glyph_height,
            "margin_v": self.margin_v,
            "chars_per_line": self.chars_per_line,
            "height_ratio": round(self.height_ratio, 4),
        }

    def report(self):
        lines = [
            "%dx%d（%s，比例 %.2f:1）"
            % (self.w, self.h, "横屏" if self.landscape else "竖屏",
               self.w / float(self.h)),
            "  档位      %s「%s」（%s）" % (self.key, self.tier_label, self.tier_rule),
            "  同档实例  %s" % self.tier_examples,
            "  字号      %d（em 方框 %dpx，汉字字面约 %dpx）"
            % (self.font_size, self.font_size, self.glyph_height),
            "  下边距    %dpx（画面高 %.0f%%）" % (self.margin_v, 7.8),
            "  单行容量  约 %d 字（宽 %d 减左右各 %d）"
            % (self.chars_per_line, self.w, SIDE_MARGIN),
        ]
        return "\n".join(lines)


def parse_size(text):
    """'1280x768' / '1280×768' / '1280*768' → (1280, 768)。"""
    t = str(text).lower().replace("×", "x").replace("*", "x").strip()
    if "x" not in t:
        raise ValueError("尺寸格式应为 宽x高，如 1280x768：%s" % text)
    a, b = t.split("x")[:2]
    return int(a), int(b)


def pick(w, h):
    """给宽高，返回 FontSizePicker（其它技能 import 本函数即得字号与容量）。"""
    return FontSizePicker(w, h)


def pick_by_video(video):
    """给视频路径，用 ffprobe 实测宽高后返回 FontSizePicker（不读任何配置值）。"""
    import video_meta
    m = video_meta.probe_video_meta(video)
    return FontSizePicker(m["w"], m["h"])


def table_text():
    rows = ["%-14s %-16s %-18s %-6s %-8s %s"
            % ("档位", "名称", "落档区间", "字号", "字面高", "同档实例")]
    for key, label, rule, examples in TIERS:
        fs = _st.SUBTITLE_FIXED_SIZE[key]
        rows.append("%-14s %-16s %-18s %-6d %-8d %s"
                    % (key, label, rule, fs, int(round(fs * EM_GLYPH_RATIO)), examples))
    rows.append("")
    rows.append("判定顺序：横屏比 %d、竖屏比 %d 的画面宽区间；字号取自 subtitle_style.py，本表只读。"
                % (_st.HORIZONTAL_HD_MIN_W, _st.VERTICAL_HD_MIN_W))
    return "\n".join(rows)


def _range_report(text):
    t = str(text).replace("~", "-").split("-")
    if len(t) != 2:
        raise ValueError("区间格式应为 起-止，如 1000-1400：%s" % text)
    low, high = int(t[0]), int(t[1])
    # 区间值按「横屏宽度」或「竖屏短边」理解，两者共用同一条阈值线
    lw = low if low > high else high
    lo_tier = "landscape_hd" if low > _st.HORIZONTAL_HD_MIN_W else "landscape"
    hi_tier = "landscape_hd" if high > _st.HORIZONTAL_HD_MIN_W else "landscape"
    lo_fs = _st.SUBTITLE_FIXED_SIZE[lo_tier]
    hi_fs = _st.SUBTITLE_FIXED_SIZE[hi_tier]
    out = ["区间 %d–%d（按横屏画面宽理解；竖屏同宽另有一套阈值）" % (low, high),
           "  下端 %d → %s，字号 %d" % (low, lo_tier, lo_fs),
           "  上端 %d → %s，字号 %d" % (high, hi_tier, hi_fs)]
    if lo_tier != hi_tier:
        out.append("  ⚠ 该区间跨档（阈值 %d），同一区间内会出现两种字号"
                   % _st.HORIZONTAL_HD_MIN_W)
    else:
        out.append("  该区间同档，字号恒为 %d" % lo_fs)
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description="按画面尺寸区间查字幕字号")
    ap.add_argument("size", nargs="?", help="尺寸，如 1280x768")
    ap.add_argument("--table", action="store_true", help="打印全部区间档")
    ap.add_argument("--scan", help="批量查询，逗号分隔，如 1280x768,1920x1080")
    ap.add_argument("--range", help="查一个区间落在哪档，如 1000-1400")
    ap.add_argument("--video", help="直接给视频文件，用 ffprobe 实测尺寸")
    ap.add_argument("--json", action="store_true", help="输出 JSON")
    a = ap.parse_args(argv)

    if a.table:
        print(table_text())
        return 0
    if a.range:
        print(_range_report(a.range))
        return 0
    if a.video:
        p = pick_by_video(a.video)
        print(json.dumps(p.as_dict(), ensure_ascii=False, indent=1) if a.json else p.report())
        return 0
    items = []
    if a.scan:
        items = [parse_size(x) for x in a.scan.split(",") if x.strip()]
    elif a.size:
        items = [parse_size(a.size)]
    if not items:
        ap.print_help()
        return 2
    outs = [pick(w, h) for w, h in items]
    if a.json:
        print(json.dumps([o.as_dict() for o in outs], ensure_ascii=False, indent=1))
    else:
        print("\n\n".join(o.report() for o in outs))
    return 0


if __name__ == "__main__":
    sys.exit(main())
