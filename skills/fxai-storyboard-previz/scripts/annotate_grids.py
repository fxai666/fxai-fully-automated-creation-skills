# -*- coding: utf-8 -*-
"""
在分镜宫格总图的标注区程序化写入：镜头类型 / 表演提示 / 音效说明
（生图模型渲染长句中文不可靠，标注一律由本脚本写入）

用法:
  python annotate_grids.py --base <总图目录> --config <annotations.json> --layout 2x2

config JSON 格式（键=文件名，值=按宫格阅读顺序的 [镜头, 表演, 音效] 三元组数组）:
{
  "GRID-SEQ1-2x2.png": [
    ["大远景 · 稳定器滑行升", "她与狗登台环视群山", "山风低鸣、脚步、犬铃"],
    ["中景 · 1m 缓慢右移", "卸下背包取出旧提灯", "背包落石、铜件轻响"]
  ]
}

约定:
  - 每个文件的标注条数必须等于 cols*rows，缺的补空串、多的截断并告警
  - 字体按 --font > 内置候选顺序查找，找不到直接报错（不静默用默认字体）
"""
import argparse
import json
import os
import sys

from PIL import Image, ImageDraw, ImageFont

PAPER = (248, 246, 240, 242)
BORDER = (110, 105, 98)
INK = (58, 53, 48)

FONT_CANDIDATES = [
    # 白名单 A 优先（SIL OFL），见 fxai-standard 06 册
    r"C:\Windows\Fonts\Noto Sans SC Medium (TrueType).otf",
    r"C:\Windows\Fonts\Noto Sans SC (TrueType).otf",
    r"C:\Windows\Fonts\Source Han Serif SC Heavy (TrueType).ttf",
    # 兜底：系统字体，本机出图场景可用（06 册「微软雅黑边界」）
    r"C:\Windows\Fonts\msyh.ttc",
    r"C:\Windows\Fonts\simhei.ttf",
]


def pick_font(path):
    if path:
        if not os.path.exists(path):
            sys.exit("字体不存在: %s" % path)
        return path
    for p in FONT_CANDIDATES:
        if os.path.exists(p):
            return p
    sys.exit("找不到中文字体，请用 --font 指定（白名单见 fxai-standard 06 册）")


def annotate(path, notes, cols, rows, font, font_size):
    need = cols * rows
    if len(notes) != need:
        print("WARN %s 标注 %d 条，宫格 %dx%d=%d 格"
              % (os.path.basename(path), len(notes), rows, cols, need))
        notes = (list(notes) + [["", "", ""]] * need)[:need]

    img = Image.open(path).convert("RGBA")
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    f = ImageFont.truetype(font, font_size)
    W, H = img.size
    cw, ch = W // cols, H // rows
    line_gap = int(font_size * 1.3)
    box_h = line_gap * 3 + 16
    box_w = min(int(cw * 0.86), font_size * 20)

    for i, note in enumerate(notes):
        shot, perf, sfx = (list(note) + ["", "", ""])[:3]
        cx = (i % cols) * cw
        cy_bottom = (i // cols + 1) * ch
        x0, y0 = cx + 14, cy_bottom - box_h - 14
        d.rounded_rectangle([x0, y0, x0 + box_w, y0 + box_h], radius=10,
                            fill=PAPER, outline=BORDER, width=2)
        tx, ty = x0 + 14, y0 + 8
        for label, value in (("镜头：", shot), ("表演：", perf), ("音效：", sfx)):
            d.text((tx, ty), label + value, font=f, fill=INK)
            ty += line_gap

    Image.alpha_composite(img, overlay).convert("RGB").save(path)
    print("annotated:", os.path.basename(path))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True, help="宫格总图所在目录")
    ap.add_argument("--config", required=True, help="标注 JSON 文件路径")
    ap.add_argument("--layout", default="2x2", help="宫格布局，列x行（与图像宽高同序），如 2x2 / 3x2 / 3x3 / 4x3")
    ap.add_argument("--font", default="", help="字体路径，留空按内置候选查找")
    ap.add_argument("--fontsize", type=int, default=26)
    args = ap.parse_args()

    cols, rows = (int(v) for v in args.layout.lower().split("x"))
    font = pick_font(args.font)
    with open(args.config, "r", encoding="utf-8") as fh:
        cfg = json.load(fh)
    for name, notes in cfg.items():
        target = os.path.join(args.base, name)
        if not os.path.exists(target):
            print("SKIP 文件不存在:", target)
            continue
        annotate(target, notes, cols, rows, font, args.fontsize)


if __name__ == "__main__":
    main()
