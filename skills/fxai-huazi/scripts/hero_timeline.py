#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""歌词时间轴 → 点睛模板 timeline_hero.json。

从 fxai-lyric-subtitle 的句级时间轴（歌词时间轴.json 的 lyric_lines）生成
render_hero.js 可直接消费的配置。题眼字交给渲染器 pickHero 按确定性规则挑选，
字体走 FXAI_FONT_DIR / 全局配置 brand.font_dir，不写死盘符。

用法：python hero_timeline.py --lyric <歌词时间轴.json> --out <timeline_hero.json> [--duration 秒]
"""
import os
import sys
import json
import argparse

sys.dont_write_bytecode = True

FONT_FILES = {
    "ZhiMang": "ZhiMangXing-Regular.ttf",
    "LongCang": "LongCang-Regular.ttf",
    "MaShan": "MaShanZheng-Regular.ttf",
    "LiuJian": "LiuJianMaoCao-Regular.ttf",
    "Yozai": "Yozai-Regular.ttf",
    "LXGW": "LXGWWenKai-Regular.ttf",
}
GLOW_EXTRA_FONTS = {
    "Maoken": "MaokenYingBiKaiShuJ-Regular.ttf",
    "YozaiLight": "Yozai-Light.ttf",
    "ChenYuluoyanMono": "ChenYuluoyan-Thin-Monospaced.ttf",
    "ChenYuluoyan": "ChenYuluoyan-Thin.ttf",
    "ChenyuThin": "ChenYuluoyan-Thin-Monospaced.ttf",
}


def font_dir():
    common = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "fxai-common", "fonts"))
    if os.path.isdir(common):
        return common
    d = os.environ.get("FXAI_FONT_DIR")
    if d and os.path.isdir(d):
        return d
    try:
        gc = os.path.join(os.path.expanduser("~"), ".workbuddy", "fxai_global.json")
        d = (json.load(open(gc, encoding="utf-8")).get("brand") or {}).get("font_dir")
        if d and os.path.isdir(d):
            return d
    except (OSError, ValueError):
        pass
    if os.name == "nt":
        return os.path.join(os.environ.get("WINDIR") or "C:/Windows", "Fonts")
    return "/usr/share/fonts"


def build(lyric_path, duration=None, width=1280, height=768, fps=24,
          template="dianjing", theme=None, colors=None, font=None,
          font_size=None, bottom=None, gap=None, blur_start=None,
          vertical=False, trail_lane=None, trail_dir=None, short_line_chars=None):
    data = json.load(open(lyric_path, encoding="utf-8"))
    lines = data.get("lyric_lines") or []
    if not lines:
        segs = data.get("segments") or []
        lines = [l for s in segs for l in (s.get("lyrics") or [])]
    out_lines = []
    seen = set()
    for l in lines:
        text = (l.get("text") or "").strip()
        if not text:
            continue
        key = (text, round(float(l.get("start") or 0), 2))
        if key in seen:
            continue
        seen.add(key)
        out_lines.append({"text": text,
                          "start": round(float(l.get("start") or 0), 3),
                          "end": round(float(l.get("end") or 0), 3)})
    if not out_lines:
        raise ValueError("歌词时间轴无有效 lyric_lines")

    dur = float(duration or data.get("duration_sec") or 0)
    if dur <= 0:
        dur = max(l["end"] for l in out_lines) + 1.0

    fd = font_dir()
    files = {}
    font_map = dict(FONT_FILES)
    if template != "dianjing":
        font_map.update(GLOW_EXTRA_FONTS)
    for alias, fn in font_map.items():
        p = os.path.join(fd, fn)
        if os.path.isfile(p):
            files[alias] = p

    cfg = {
        "width": int(width), "height": int(height), "fps": int(fps),
        "duration": round(dur, 3),
        "font_files": files,
        "lines": out_lines,
    }
    if template != "dianjing":
        cfg["preset"] = template
        cfg["theme"] = theme or "pink-purple"
        cfg["font"] = font or "Maoken"
        cfg["font_size"] = font_size or 76
        cfg["bottom"] = bottom if bottom is not None else 34
        if colors:
            cfg["colors"] = colors
        if gap is not None:
            cfg["gap"] = gap
        if blur_start is not None:
            cfg["blur_start"] = blur_start
        if vertical:
            cfg["vertical"] = True
        if trail_lane:
            cfg["trail_lane"] = trail_lane
        if trail_dir:
            cfg["trail_dir"] = trail_dir
        if short_line_chars is not None:
            cfg["short_line_chars"] = short_line_chars
    return cfg


def main():
    ap = argparse.ArgumentParser(description="歌词时间轴 → 点睛 timeline_hero.json")
    ap.add_argument("--lyric", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--duration", type=float, default=0)
    ap.add_argument("--fps", type=int, default=24)
    ap.add_argument("--template", default="dianjing", help="花字模板：dianjing（默认）/ glow-focus 等")
    ap.add_argument("--theme", default=None, help="色系：pink-purple / sakura / ice / mint / gold / cream / white")
    ap.add_argument("--colors", default=None, help="自定义颜色 JSON：{core,glow,glow2,trail,sparkle,outline}")
    ap.add_argument("--font", default=None, help="字体别名（glow-focus 默认 Maoken 猫啃硬笔楷书，100% 简体覆盖）")
    ap.add_argument("--font-size", type=float, default=None)
    ap.add_argument("--bottom", default=None, help="距底百分比或 px，如 30 或 220px")
    ap.add_argument("--gap", type=float, default=None, help="逐字对焦间隔秒")
    ap.add_argument("--blur-start", type=float, default=None, help="初始模糊像素")
    ap.add_argument("--vertical", action="store_true", help="竖排文字（逐字从上到下，画面居中）")
    ap.add_argument("--trail-lane", default=None, help="流光走位：random（默认）/ below / above / through")
    ap.add_argument("--trail-dir", default=None, help="流光方向：lr（默认，横左→右/竖上→下）/ rl / tb / bt / random")
    ap.add_argument("--short-line-chars", type=int, default=None, help="横版自动竖排的短句字数阈值（默认 6）")
    a = ap.parse_args()
    colors = json.loads(a.colors) if a.colors else None
    cfg = build(a.lyric, a.duration, fps=a.fps, template=a.template, theme=a.theme,
                colors=colors, font=a.font, font_size=a.font_size, bottom=a.bottom,
                gap=a.gap, blur_start=a.blur_start, vertical=a.vertical,
                trail_lane=a.trail_lane, trail_dir=a.trail_dir,
                short_line_chars=a.short_line_chars)
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out, "w", encoding="utf-8", newline="\n") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print("HERO_TIMELINE_DONE %s lines=%d duration=%.2fs fonts=%d template=%s"
          % (a.out, len(cfg["lines"]), cfg["duration"], len(cfg["font_files"]), a.template))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
