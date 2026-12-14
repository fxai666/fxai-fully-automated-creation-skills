#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""剧情 MV 人物图任务链的「出口质检」门禁。

职责单一：只验收本环节最终落盘的人物图（图片/人物N.png），来源无关——
图是生成的还是指定复用的，一律验同一批最终文件、同一套判据，合格才放行到下一环节。

校验项：
  ① 制作.json characters 声明的每个角色都有对应 图片/人物N.png（N 从 1 起，按声明顺序）；
  ② 每张图能被读取、是合法图片、达到四视图最小宽度（不是缩略图 / 空文件）；
  ③ 尺寸方向符合配置（横版场景项目人物图不做方向强判，只查非退化尺寸）。

退出码 0=通过，1=质检未过，2=项目/参数错误。
头部一致性（发型/发色/头饰跨格一致）由 fxai-fourview-gen/charview_qc.py 在「生成」来源内部负责；
本门禁是任务链出口的通用验收，覆盖生成与复用两种来源最终落到项目里的图。
"""
import os

# === 文件索引适配器：读写统一走 文件索引.json 映射（一次接线，改名只动字典）===
import importlib.util as _fi_util

def _fi_load():
    import os as _os
    d = _os.path.dirname(_os.path.abspath(__file__))
    for _ in range(6):
        c = _os.path.join(d, "fxai-standard", "scripts", "file_index.py")
        if _os.path.isfile(c):
            s = _fi_util.spec_from_file_location("file_index", c)
            m = _fi_util.module_from_spec(s); s.loader.exec_module(m)
            return m
        d = _os.path.dirname(d)
    raise RuntimeError("未找到 file_index.py")
fi = _fi_load()
# === /文件索引适配器 ===

import sys
import json

MIN_W = 800   # 四视图最小宽度：低于此视为缩略图/占位图，不予放行
MIN_H = 400


def _size_of(path):
    """返回 (w, h)；读不出返回 (0, 0)。不依赖 Pillow 也能读 PNG/JPEG 头。"""
    try:
        from PIL import Image
        with Image.open(path) as im:
            return im.size
    except Exception:
        pass
    try:
        with open(path, "rb") as f:
            head = f.read(24)
        if head[:8] == b"\x89PNG\r\n\x1a\n":
            return int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")
    except Exception:
        pass
    return (0, 0)


def main():
    project = sys.argv[1] if len(sys.argv) > 1 else "."
    making = os.path.join(project, "制作.json")
    if not os.path.isfile(making):
        print("缺少 制作.json", file=sys.stderr)
        return 2
    try:
        with open(making, encoding="utf-8") as f:
            chars = json.load(f).get("characters") or []
    except Exception as e:
        print("读取 制作.json 失败：%s" % e, file=sys.stderr)
        return 2
    if not chars:
        print("制作.json characters 为空，无人物可验收", file=sys.stderr)
        return 2

    errs = []
    ok = []
    for i, name in enumerate(chars, 1):
        rel = "图片/人物%d.png" % i
        p = os.path.join(project, rel)
        if not os.path.isfile(p):
            errs.append("角色「%s」缺最终人物图 %s" % (name, rel))
            continue
        if os.path.getsize(p) < 20 * 1024:
            errs.append("%s 文件过小（<20KB），疑似占位/损坏" % rel)
            continue
        w, h = _size_of(p)
        if w < MIN_W or h < MIN_H:
            errs.append("%s 尺寸 %dx%d 低于四视图下限 %dx%d" % (rel, w, h, MIN_W, MIN_H))
            continue
        ok.append("%s(%s %dx%d)" % (name, rel, w, h))

    if errs:
        print("[人物图质检] 未通过：")
        for e in errs:
            print("  - " + e)
        return 1
    print("[人物图质检] 通过：%d 张最终人物图齐备且非退化（%s）"
          % (len(ok), "；".join(ok)))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
