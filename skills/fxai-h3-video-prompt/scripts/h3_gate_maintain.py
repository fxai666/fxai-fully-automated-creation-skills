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
    api = (
        "audit_ref2va_six_segment",
        "audit_short_drama_six_segment",
        "enforce_h3_conversion",
        "retention_body",
    )
    for name in api:
        if not callable(getattr(g, name, None)):
            print("FAIL 缺少入口 %s" % name, file=sys.stderr)
            return 1
    common = getattr(g, "H3_COMMON_GATE", {})
    if common.get("ban_trigger_words") is not True:
        print("FAIL H3_COMMON_GATE 未关闭触发词行（ban_trigger_words 须为 True）", file=sys.stderr)
        return 1

    # 公共提交层开关与公共门禁须同向
    sd = os.path.dirname(os.path.abspath(
        os.path.join(ROOT, "..", "fxai-short-drama", "drama_pipeline.py")
    ))
    if sd not in sys.path:
        sys.path.insert(0, sd)
    try:
        import drama_pipeline as dp
        if bool(getattr(dp, "TRIGGER_WORDS_ENABLED", True)) is not False:
            print("FAIL 公共提交层 TRIGGER_WORDS_ENABLED 须为 False", file=sys.stderr)
            return 1
        if dp.resolve_trigger_words({"is_fight": True, "finisher": True, "slow": True}):
            print("FAIL 公共提交层仍解析出触发词", file=sys.stderr)
            return 1
        sample = "详细描述\n风格句\n[Shot 1] 画面第一帧就是 <Subject 1> 的实景：…\n"
        if dp.resolve_trigger_words({}) or dp.inject_trigger_words(sample, ["camera motion"]) != sample:
            print("FAIL 公共提交层未清理历史触发词", file=sys.stderr)
            return 1
    except ImportError:
        print("FAIL 无法导入公共提交层 drama_pipeline", file=sys.stderr)
        return 1

    r = g.audit_ref2va_six_segment([
        "主体定义\n<Subject 1> 是图片中的女人。\n\n摘要\n[reference generation] <Subject 1> 站在画面正中。目标视频是 <Subject 1> 迎客。画面保持干净、字形清晰端正，字幕与字幕条留空。\n\n延续分析\n沿用 <Subject 1>。\n\n详细描述\n[Shot 1] <Subject 1> 站在画面正中，抬手示意。\n\n整体音效\n沿用原音频。\n\n非叙事音乐\n无。\n"
    ])
    if not isinstance(r, list):
        print("FAIL 门禁返回值非列表", file=sys.stderr)
        return 1
    # 硬拦历史触发词行
    try:
        g.enforce_h3_conversion([
            {"prompt": "主体定义\n<Subject 1> 是图片中的女人。\n\n摘要\n目标视频展示 <Subject 1> 迎客。\n\n延续分析\n<Picture 1>中人物造型、五官发型、服装配饰等全部外观完全保留。\n\n详细描述\ncamera motion\n[Shot 1] 画面第一帧就是 <Subject 1> 的实景：…\n\n整体音效\n沿用原音频。\n\n非叙事音乐\n无。\n",
             "images": ["charview/fengxi_heroine.png"]}
        ], require_review=False)
        print("FAIL 公共门禁未硬拦历史触发词行", file=sys.stderr)
        return 1
    except RuntimeError as e:
        if "camera motion" not in str(e):
            print("FAIL 公共门禁未硬拦历史触发词行：%s" % e, file=sys.stderr)
            return 1
    print("PASS 门禁可加载 · 解释器 %s · 触发词公共关闭 · 冒烟与硬拦通过"
          % sys.version.split()[0])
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
