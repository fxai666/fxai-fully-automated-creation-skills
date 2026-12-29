#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""广告片 4 秒品牌尾卡：黑金东方美学，居中对称版式，静音音轨由组装端写死。

用法：python ad_tail_card.py <项目目录> [--bg 背景图路径] [--out 输出PNG路径]
"""
import argparse
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILLS = os.path.dirname(os.path.dirname(HERE))
FONT_DIR = os.path.join(SKILLS, "fxai-common", "fonts")
ACCENT = (196, 158, 106)
CREAM = (246, 238, 224)
MUTED = (216, 200, 178)
DIM = (152, 144, 132)


def _font(name, size):
    from PIL import ImageFont
    p = os.path.join(FONT_DIR, name)
    if os.path.isfile(p):
        return ImageFont.truetype(p, size)
    return ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", size)


def _tracked(d, text, x, y, font, fill, tracking=0, center=True):
    from PIL import ImageDraw
    chars = list(text)
    widths = [d.textlength(c, font=font) for c in chars]
    total = sum(widths) + tracking * max(0, len(chars) - 1)
    cx = x - total / 2 if center else x
    for c, cw in zip(chars, widths):
        d.text((cx, y), c, font=font, fill=fill)
        cx += cw + tracking
    return total


def _diamond(d, cx, cy, r, fill, outline=None, width=1):
    pts = [(cx, cy - r), (cx + r, cy), (cx, cy + r), (cx - r, cy)]
    d.polygon(pts, fill=fill)
    if outline:
        d.line(pts + [pts[0]], fill=outline, width=width)


def _backdrop(w, h, bg_path):
    from PIL import Image, ImageDraw, ImageFilter
    if bg_path and os.path.isfile(bg_path):
        src = Image.open(bg_path).convert("RGB")
        sw, sh = src.size
        scale = max(w / sw, h / sh)
        nw, nh = max(w, int(sw * scale)), max(h, int(sh * scale))
        src = src.resize((nw, nh), Image.Resampling.LANCZOS)
        img = src.crop(((nw - w) // 2, (nh - h) // 2, (nw - w) // 2 + w, (nh - h) // 2 + h))
    else:
        img = Image.new("RGB", (w, h), (6, 6, 8))
        glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        gd = ImageDraw.Draw(glow)
        for i in range(60, 0, -1):
            t = i / 60.0
            rx, ry = int(w * 0.50 * t), int(h * 0.62 * t)
            cx, cy = int(w * 0.78), int(h * 0.88)
            a = int(3.2 * (1 - t) + 0.6)
            gd.ellipse((cx - rx, cy - ry, cx + rx, cy + ry), fill=(196, 152, 92, a))
        glow = glow.filter(ImageFilter.GaussianBlur(28))
        img = Image.alpha_composite(img.convert("RGBA"), glow).convert("RGB")
    veil = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    vd = ImageDraw.Draw(veil)
    for i in range(40, 0, -1):
        t = i / 40.0
        rx, ry = int(w * 0.48 * t), int(h * 0.46 * t)
        a = int(5.5 * (1 - t) + 1.5)
        vd.ellipse((w / 2 - rx, h * 0.44 - ry, w / 2 + rx, h * 0.44 + ry), fill=(4, 4, 6, a))
    veil = veil.filter(ImageFilter.GaussianBlur(24))
    return Image.alpha_composite(img.convert("RGBA"), veil)


def make(project, bg_path="", out_png=""):
    from PIL import Image, ImageDraw
    making = json.load(open(os.path.join(project, "制作.json"), encoding="utf-8"))
    w, h = (making.get("video_size") or [1280, 720])[:2]
    w, h = int(w), int(h)
    brand = json.load(open(os.path.join(project, "品牌信息.json"), encoding="utf-8"))
    s = h / 720.0

    img = _backdrop(w, h, bg_path)
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)

    m = int(34 * s)
    arm = int(26 * s)
    corner = (196, 158, 106, 110)
    for x, sx in ((m, 1), (w - m, -1)):
        for y, sy in ((m, 1), (h - m, -1)):
            d.line([(x, y), (x + sx * arm, y)], fill=corner, width=1)
            d.line([(x, y), (x, y + sy * arm)], fill=corner, width=1)

    cx, cy = w / 2, h * 0.222
    d.line([(cx - int(52 * s), cy), (cx - int(12 * s), cy)], fill=(*ACCENT, 180), width=1)
    d.line([(cx + int(12 * s), cy), (cx + int(52 * s), cy)], fill=(*ACCENT, 180), width=1)
    _diamond(d, cx, cy, int(4.5 * s), fill=(*ACCENT, 230))

    f_en = _font("LXGWWenKai-Regular.ttf", int(18 * s))
    f_title = _font("LXGWWenKai-Medium.ttf", int(74 * s))
    f_slogan = _font("LXGWWenKai-Regular.ttf", int(30 * s))
    f_spec = _font("LXGWWenKai-Regular.ttf", int(17 * s))

    _tracked(d, brand.get("brand_en", ""), cx, h * 0.258, f_en, (*ACCENT, 235), int(7 * s))
    title = brand.get("brand_cn", "")
    _tracked(d, title, cx + 1, h * 0.328 + 2, f_title, (0, 0, 0, 110), int(10 * s))
    _tracked(d, title, cx, h * 0.328, f_title, (*CREAM, 255), int(10 * s))

    ly = h * 0.496
    d.line([(cx - int(118 * s), ly), (cx - int(12 * s), ly)], fill=(*ACCENT, 150), width=1)
    d.line([(cx + int(12 * s), ly), (cx + int(118 * s), ly)], fill=(*ACCENT, 150), width=1)
    _diamond(d, cx, ly, int(3.5 * s), fill=(*ACCENT, 220))

    _tracked(d, brand.get("slogan", ""), cx, h * 0.535, f_slogan, (*MUTED, 245), int(4 * s))
    _tracked(d, brand.get("spec_line", ""), cx, h * 0.625, f_spec, (*DIM, 220), int(3 * s))

    img = Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")
    out = out_png or os.path.join(project, "品牌尾卡.png")
    img.save(out)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project", nargs="?", default=".")
    ap.add_argument("--bg", default="")
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    out = make(os.path.abspath(a.project), a.bg, a.out)
    print("[尾卡] %s" % out, flush=True)
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
