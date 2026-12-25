#!/usr/bin/env python
# -*- coding: utf-8 -*-
import argparse
import importlib.util
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)


def check():
    import h3_format_gate as g
    api = ("audit_ref2va_six_segment", "audit_short_drama_six_segment", "review_all", "render_six_segment_md")
    for name in api:
        if not callable(getattr(g, name, None)):
            print("FAIL 缺少入口 %s" % name, file=sys.stderr)
            return 1
    auditors = getattr(g, "_AUDITORS", ())
    if not auditors:
        print("FAIL _AUDITORS 为空", file=sys.stderr)
        return 1
    r = g.audit_ref2va_six_segment([
        "主体定义\n<Subject 1> 是图片中的女子。\n\n摘要\n[reference generation] <Subject 1> 站在画面正中。目标视频是 <Subject 1> 迎客。画面保持干净、字形清晰端正，字幕与字幕条留空。\n\n延续分析\n沿用 <Subject 1>。\n\n详细描述\n[Shot 1] <Subject 1> 站在画面正中，抬手示意。\n\n整体音效\n沿用原音频。\n\n非叙事音乐\n无。\n"
    ])
    if not isinstance(r, list):
        print("FAIL 门禁返回值非列表", file=sys.stderr)
        return 1
    print("PASS 门禁可加载 · 解释器 %s · 审计器 %d 个 · 冒烟返回列表"
          % (sys.version.split()[0], len(auditors)))
    return 0


def main():
    p = argparse.ArgumentParser(description="H3 门禁自检")
    p.add_argument("--check", action="store_true")
    a = p.parse_args()
    return check()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
