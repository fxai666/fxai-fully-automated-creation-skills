#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""视频类项目fxai_outputdir（服务端固定目录）唯一映射表（服务端固定目录，全管线共用）。"""
import os
import sys

CATEGORY_OUT_DIRS = {
    "drama": "sucai",
    "anime": "sucai",
    "storymv": "sucai",
    "mv": "mv_multiref",
    "dance": "mv_multiref",
    "voiceover": "dh_multiref",
    "slide": "dh_scene",
    "ad": "mv_multiref",
    "ecommerce": "mv_multiref",
    "remake": "视频替换",
}

SKILL_OUT_DIRS = {
    "fxai-dance-video": "mv_multiref",
    "fxai-short-drama": "sucai",
    "fxai-story-mv": "sucai",
    "fxai-singing-mv": "mv_multiref",
    "fxai-digital-human-video": "dh_multiref",
    "fxai-slide-video": "dh_scene",
    "fxai-ad-video": "mv_multiref",
    "fxai-ecommerce-video": "mv_multiref",
    "fxai-face-edit": "视频替换",
}

PIPELINE_OUT_DIRS = {
    "mv-minimax-multiref.json": "mv_multiref",
    "mv-minimax-multi.json": "mv_multi",
    "mv-minimax-single.json": "mv_single",
    "shortdrama-minimax-filmdrama-api.json": "sucai",
    "h3-char-swap-api.json": "视频替换",
}


def out_dir(category="", skill="", pipeline=""):
    if pipeline and os.path.basename(str(pipeline)) in PIPELINE_OUT_DIRS:
        return PIPELINE_OUT_DIRS[os.path.basename(str(pipeline))]
    if skill and skill in SKILL_OUT_DIRS:
        return SKILL_OUT_DIRS[skill]
    if category and category in CATEGORY_OUT_DIRS:
        return CATEGORY_OUT_DIRS[category]
    return ""


def main():
    import argparse
    import json
    ap = argparse.ArgumentParser()
    ap.add_argument("--category", default="")
    ap.add_argument("--skill", default="")
    ap.add_argument("--pipeline", default="")
    a = ap.parse_args()
    print(out_dir(a.category, a.skill, a.pipeline))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
