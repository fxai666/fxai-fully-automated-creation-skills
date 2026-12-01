# -*- coding: utf-8 -*-
"""SRT -> ASS：与 MV / 短剧 / 字幕技能共用同一套 ASS 标准。

唯一真相源：fxai-common/subtitle_style.py
  - PlayResX/Y = 视频真实分辨率（--size 传真实尺寸）
  - Fontsize 离散档：横屏 38 / 竖屏短边 <960→32、≥960→48，不按比例缩放
  - 表头、配色预设、MarginV 全部由 subtitle_style.ass_header() 生成

为什么不用 SRT + force_style：
  SRT 没有 PlayRes，libass 按 288 基准把字号放大 ×(视频高/288)。竖屏 1280 即 ×4.44，
  force_style 里写的 28 实际烧成 124px em，是「字幕巨大」的根因。ASS 自带 PlayRes，
  字号单位 = 真实像素，写多少就是多少。

用法：
  python srt2ass.py in.srt out.ass [--size 768x1280] [--style mint|white|...]
  --size 省略时按 768x1280 处理；分辨率未知时用 ffprobe 取真实宽高再传，别猜。
"""
import argparse
import os
import re
import sys

_SKILLS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_COMMON = os.path.join(_SKILLS, "fxai-common")
if _COMMON not in sys.path:
    sys.path.insert(0, _COMMON)
import subtitle_style as _style


def parse_srt(path):
    txt = open(path, encoding="utf-8-sig").read().replace("\r\n", "\n")
    out = []
    for blk in re.split(r"\n\s*\n", txt.strip()):
        lines = [x for x in blk.split("\n") if x.strip()]
        if len(lines) < 3:
            continue
        m = re.match(r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)", lines[1])
        if not m:
            continue
        g = list(map(int, m.groups()))
        s = g[0] * 3600 + g[1] * 60 + g[2] + g[3] / 1000.0
        e = g[4] * 3600 + g[5] * 60 + g[6] + g[7] / 1000.0
        body = "\n".join(lines[2:]).strip()
        out.append((s, e, body))
    return out


def ass_time(t):
    t = max(0.0, t)
    h = int(t // 3600)
    m = int((t % 3600) // 60)
    s = int(t % 60)
    cs = int(round((t - int(t)) * 100))
    if cs == 100:
        cs = 0
        s += 1
    return "%d:%02d:%02d.%02d" % (h, m, s, cs)


def convert(srt, out, size="768x1280", style=None):
    """纯函数入口：返回 (ass_path, fontsize)。字号固定，不接受任何覆盖参数。"""
    w, h = [int(x) for x in size.lower().split("x")]
    header = _style.ass_header(w, h, style=style)
    fs = _style.assert_fixed_header(header, w, h)
    lines = [header]
    for s, e, body in parse_srt(srt):
        lines.append("Dialogue: 0,%s,%s,Default,,0,0,0,%s"
                     % (ass_time(s), ass_time(e), body.replace("\n", "\\N")))
    with open(out, "w", encoding="utf-8", newline="") as f:
        f.write("\n".join(lines) + "\n")
    return out, fs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("srt")
    ap.add_argument("out")
    ap.add_argument("--size", default="768x1280", help="视频真实分辨率，如 768x1280")
    ap.add_argument("--style", default=None, choices=sorted(_style.STYLE_PRESETS),
                    help="字幕配色预设（默认薄荷青；短剧白字用 white）")
    a = ap.parse_args()
    # 🔴 字号取公共模块离散档（横 38 / 竖屏短边<960→32、≥960→48），不提供任何覆盖入口。
    # 旧 --fontsize 已删除——传 28 想调小、56 想调大都会破坏固定档规范。
    out, fs = convert(a.srt, a.out, a.size, a.style)
    w, h = [int(x) for x in a.size.lower().split("x")]
    print("[srt2ass] %s -> %s | PlayRes %s | 字号 %d（%s）| 样式 %s"
          % (a.srt, out, a.size, fs, "横屏档" if w >= h else "竖屏档",
             a.style or _style.DEFAULT_STYLE))


if __name__ == "__main__":
    main()
