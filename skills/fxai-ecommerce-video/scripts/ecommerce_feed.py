#!/usr/bin/env python
# -*- coding: utf-8 -*-
from __future__ import print_function
import argparse
import importlib.util
import io
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILLS = os.path.dirname(os.path.dirname(HERE))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
from product_feed_data import (FEED, LABELS, STAGES, SHOT_SLOTS, STORYBOARD_FIELDS,
                               ROUTE, COMPLIANCE_POINTERS, CREATIVE_HANDOFF, STAGE_LINKS)
from load_product_feed import check_product, cmd_stamp

FEED_FILE = "商品供料包.json"
REGISTRY = os.path.join(SKILLS, "fxai-standard", "scripts", "feeder_registry.py")
COMPLIANCE_SRC = os.path.join(SKILLS, "fxai-ad-video", "scripts", "ad_compliance.py")


def _compliance():
    import importlib.util
    spec = importlib.util.spec_from_file_location("_ecommerce_feed_ad_compliance", COMPLIANCE_SRC)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _registry():
    spec = importlib.util.spec_from_file_location("_ecommerce_feeder_registry", REGISTRY)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def build(project, profile_path):
    if not os.path.isfile(profile_path):
        print("FAIL 缺商品档案：%s" % profile_path, file=sys.stderr)
        return 1
    with io.open(profile_path, "r", encoding="utf-8") as f:
        profile = json.load(f)
    errs = check_product(profile, project)
    if errs:
        print("FAIL 商品档案门禁未过，共 %d 处：" % len(errs))
        for e in errs:
            print("  - " + e)
        return 1
    reg = _registry()
    feeds = []
    for stage, role, when in STAGE_LINKS:
        row = reg.layer_feed("ecommerce", stage, role, when)
        if not row:
            print("FAIL 供料注册表缺 ecommerce/%s，先登记供料层" % stage, file=sys.stderr)
            return 1
        feeds.append(row)
    for stage in ("product", "storyboard"):
        cmd_stamp(stage, project)
    comp = _compliance()
    comp.stamp(project)
    fmt = profile.get("出镜形态", "")
    payload = {
        "品名": profile.get("品名", ""),
        "商品档案": profile,
        "目标产线": ROUTE.get(fmt, "fxai-ad-video"),
        "出镜形态": fmt,
        "分镜功能位": SHOT_SLOTS,
        "分镜表字段": STORYBOARD_FIELDS,
        "合规指针": COMPLIANCE_POINTERS,
        "合规门禁": {
            "唯一真源": "fxai-ad-video/scripts/ad_compliance.py",
            "前置清单": "python <技能根>/fxai-ad-video/scripts/ad_compliance.py --list <项目根>",
            "文案验": "python <技能根>/fxai-ecommerce-video/scripts/load_product_feed.py --check-text --text <文案> --project <项目根>",
            "台词验": "python <技能根>/fxai-ecommerce-video/scripts/load_product_feed.py --check-lines --text <台词> --project <项目根>",
            "清单凭据": "fxai-ad-video/scripts/ad_compliance.py --check-stamp <项目根>",
        },
        "创意层集成": CREATIVE_HANDOFF,
        "供料资料键": {k: LABELS[k] for k in sorted(FEED)},
        "feeds": feeds,
    }
    dst = os.path.join(project, FEED_FILE)
    with io.open(dst, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    print("PASS 商品供料包已落盘：%s（目标产线 %s，供料 %d 条）"
          % (dst, payload["目标产线"], len(feeds)))
    return 0


def check(project):
    dst = os.path.join(project, FEED_FILE)
    if not os.path.isfile(dst):
        print("FAIL 缺商品供料包：%s" % dst, file=sys.stderr)
        return 1
    try:
        with io.open(dst, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception as exc:
        print("FAIL 商品供料包不可解析：%s" % exc, file=sys.stderr)
        return 1
    errs = check_product(data.get("商品档案", {}), project)
    if not data.get("目标产线") or not data.get("feeds"):
        errs.append("供料包缺目标产线或 feeds")
    if errs:
        print("FAIL 商品供料包门禁未过，共 %d 处：" % len(errs))
        for e in errs:
            print("  - " + e)
        return 1
    print("PASS 商品供料包门禁通过：%s（目标产线 %s）"
          % (data.get("品名", ""), data["目标产线"]))
    return 0


def main():
    ap = argparse.ArgumentParser(description="商品供料包组装与校验")
    sub = ap.add_subparsers(dest="cmd")
    b = sub.add_parser("build")
    b.add_argument("项目根")
    b.add_argument("--profile", required=True, metavar="商品档案.json")
    c = sub.add_parser("check")
    c.add_argument("项目根")
    a = ap.parse_args()
    if a.cmd == "build":
        return build(a.项目根, a.profile)
    if a.cmd == "check":
        return check(a.项目根)
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
