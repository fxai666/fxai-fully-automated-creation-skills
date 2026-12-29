#!/usr/bin/env python
# -*- coding: utf-8 -*-
from __future__ import print_function
import argparse
import hashlib
import io
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILLS = os.path.dirname(os.path.dirname(HERE))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
from product_feed_data import (FEED, LABELS, STAGES, MOTIVES, RESISTANCES, GRADES,
                               EVIDENCE, FORMATS, CATEGORIES, ASSET_TYPES, PLATFORMS,
                               REQUIRED_FIELDS, REL_PATH_RE, COMPLIANCE_POINTERS)

COMPLIANCE_SRC = os.path.join(SKILLS, "fxai-ad-video", "scripts", "ad_compliance.py")


def _compliance():
    import importlib.util
    spec = importlib.util.spec_from_file_location("_ecommerce_ad_compliance", COMPLIANCE_SRC)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

CREATIVE_STEPS = {
    "01": ["01", "04", "09"],
    "02": ["02", "06", "09"],
    "04": ["05", "07", "08"],
    "05": ["05", "08", "09"],
}

CONTRACT = {
    "程序": "load_product_feed.py",
    "职责": "商品供料层加载器：按环节组装程序数据全文，校验商品档案并提供加载凭据",
    "真相源": "fxai-ecommerce-video/scripts/product_feed_data.py::FEED（程序数据，不读 MD）",
    "对外方法": {
        "契约": "python load_product_feed.py --contract",
        "环节清单": "python load_product_feed.py --list",
        "加载环节资料": "python load_product_feed.py <stage> [--compact]",
        "创意层按步取数": "python load_product_feed.py --creative-step <01|02|04|05>",
        "写加载凭据": "python load_product_feed.py --stamp <STAGE> <项目根>",
        "验加载凭据": "python load_product_feed.py --check-stamp <STAGE> <项目根>",
        "商品档案门禁": "python load_product_feed.py --check-product --json <商品档案.json> [--project <项目根>]",
        "文案门禁": "python load_product_feed.py --check-text --text <文案> [--project <项目根>]",
        "台词门禁": "python load_product_feed.py --check-lines --text <台词> [--project <项目根>]",
        "禁用词清单": "python load_product_feed.py --list-banned [--project <项目根>]",
        "自检": "python load_product_feed.py --validate",
    },
    "环节": sorted(STAGES.keys()),
    "退出码": {"0": "成功/凭据合格/门禁通过", "1": "缺凭据或指纹不符/门禁未过", "2": "用法错误"},
}


def assemble(keys, small=False):
    out = []
    for key in keys:
        if key not in FEED:
            raise RuntimeError("资料键缺失于 product_feed_data.FEED：%s" % key)
        text = FEED[key].rstrip()
        if small:
            keep = []
            for line in text.splitlines():
                s = line.strip()
                if (s.startswith("#") or re.match(r"^\d+\.\s", s)
                        or s.startswith("| ") or s.startswith("- ")):
                    keep.append(line)
            text = "\n".join(keep)
        out.append("【资料·%s《%s》】\n%s" % (key, LABELS[key], text))
    return "\n\n".join(out)


def fingerprint(stage):
    return hashlib.sha256(assemble(STAGES[stage]).encode("utf-8")).hexdigest()[:16]


def stamp_path(stage, project):
    return os.path.join(project, ".workbuddy", "ecommerce-feed-loaded-%s.json" % stage)


def cmd_stamp(stage, project):
    path = stamp_path(stage, project)
    d = os.path.dirname(path)
    if not os.path.isdir(d):
        os.makedirs(d)
    payload = {
        "stage": stage, "fingerprint": fingerprint(stage),
        "source": "fxai-ecommerce-video/scripts/load_product_feed.py",
        "keys": STAGES[stage],
    }
    with io.open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2) + "\n")
    print("已写入商品供料加载凭据：" + path)
    return 0


def cmd_check_stamp(stage, project):
    path = stamp_path(stage, project)
    if not os.path.isfile(path):
        print("FAIL 缺商品供料加载凭据：%s —— 本环节开工必须先 --stamp" % path, file=sys.stderr)
        return 1
    try:
        with io.open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception as exc:
        print("FAIL 凭据不可解析：%s" % exc, file=sys.stderr)
        return 1
    want = fingerprint(stage)
    if data.get("fingerprint") != want:
        print("FAIL 商品供料指纹不一致（需重跑 --stamp）：凭据 %s / 当前 %s"
              % (data.get("fingerprint"), want), file=sys.stderr)
        return 1
    print("PASS 商品供料环节 %s 已加载（指纹 %s）" % (stage, want))
    return 0


def check_product(profile, project=""):
    errs = []
    if not isinstance(profile, dict):
        return ["商品档案须为 JSON 对象"]
    for key in REQUIRED_FIELDS:
        val = profile.get(key)
        if val is None or val == "" or val == []:
            errs.append("缺必填字段：%s" % key)
    anchors = profile.get("外观锚点")
    if isinstance(anchors, list) and not (3 <= len(anchors) <= 5):
        errs.append("外观锚点须 3–5 项，实为 %d 项" % len(anchors))
    img = profile.get("商品参考图")
    if img and not re.match(REL_PATH_RE, str(img)):
        errs.append("商品参考图须填服务端相对路径 <子目录>/<文件名>：%s" % img)
    if profile.get("类目") and profile["类目"] not in CATEGORIES:
        errs.append("类目须取 %s 之一：%s" % ("/".join(CATEGORIES), profile["类目"]))
    if profile.get("购买动机") and profile["购买动机"] not in MOTIVES:
        errs.append("购买动机须取 %s 之一：%s" % ("/".join(MOTIVES), profile["购买动机"]))
    if profile.get("核心阻力") and profile["核心阻力"] not in RESISTANCES:
        errs.append("核心阻力须取 %s 之一：%s" % ("/".join(RESISTANCES), profile["核心阻力"]))
    if profile.get("出镜形态") and profile["出镜形态"] not in FORMATS:
        errs.append("出镜形态须取 %s 之一：%s" % ("/".join(FORMATS), profile["出镜形态"]))
    if profile.get("画幅") and profile["画幅"] not in ("landscape", "portrait"):
        errs.append("画幅须取 landscape / portrait：%s" % profile["画幅"])
    dur = profile.get("目标时长")
    if dur is not None:
        try:
            if float(dur) <= 0:
                errs.append("目标时长须为正数")
        except (TypeError, ValueError):
            errs.append("目标时长须为数值")
    if profile.get("目标平台") and profile["目标平台"] not in PLATFORMS:
        errs.append("目标平台须取 %s 之一：%s" % ("/".join(PLATFORMS), profile["目标平台"]))
    points = profile.get("卖点")
    if isinstance(points, list):
        if not (1 <= len(points) <= 3):
            errs.append("卖点须 1–3 条，实为 %d 条" % len(points))
        for i, p in enumerate(points, 1):
            if not isinstance(p, dict):
                errs.append("第%d条卖点须为对象" % i)
                continue
            for k in ("文案", "档位", "证据类型", "证据说明"):
                if not p.get(k):
                    errs.append("第%d条卖点缺 %s" % (i, k))
            if p.get("档位") and p["档位"] not in GRADES:
                errs.append("第%d条卖点档位须取 %s 之一：%s" % (i, "/".join(GRADES), p["档位"]))
            if p.get("证据类型") and p["证据类型"] not in EVIDENCE:
                errs.append("第%d条卖点证据类型须取 %s 之一：%s"
                            % (i, "/".join(EVIDENCE), p["证据类型"]))
    assets = profile.get("素材清单")
    if isinstance(assets, list):
        for i, a in enumerate(assets, 1):
            if not isinstance(a, dict):
                errs.append("第%d项素材须为对象" % i)
                continue
            for k in ("名称", "类别", "路径", "绑定镜头"):
                if not a.get(k):
                    errs.append("第%d项素材缺 %s" % (i, k))
            if a.get("类别") and a["类别"] not in ASSET_TYPES:
                errs.append("第%d项素材类别须取 %s 之一：%s"
                            % (i, "/".join(ASSET_TYPES), a["类别"]))
            if a.get("路径") and not re.match(REL_PATH_RE, str(a["路径"])):
                errs.append("第%d项素材路径须填服务端相对路径 <子目录>/<文件名>：%s"
                            % (i, a["路径"]))
    comp = _compliance()
    text_fields = ("品名", "卖点", "素材清单", "口播稿", "口播台词", "贴片文案",
                   "字幕", "标题", "花字", "封面字")
    for field in text_fields:
        if field in profile:
            errs += _audit_value(comp, profile[field], field, project)
    return errs


def _audit_value(comp, value, label, project):
    errs = []
    if isinstance(value, str):
        if value.strip():
            errs += ["%s：%s" % (label, e) for e in comp.audit(value, project)]
            errs += ["%s：%s" % (label, e) for e in comp.audit_lines(value, project)]
    elif isinstance(value, list):
        for i, item in enumerate(value, 1):
            errs += _audit_value(comp, item, "%s[%d]" % (label, i), project)
    elif isinstance(value, dict):
        for k, item in value.items():
            errs += _audit_value(comp, item, "%s/%s" % (label, k), project)
    return errs


def validate():
    errs = []
    for stage, keys in STAGES.items():
        for key in keys:
            if key not in FEED:
                errs.append("环节 %s 引用缺失资料键 %s" % (stage, key))
    for step, keys in CREATIVE_STEPS.items():
        for key in keys:
            if key not in FEED:
                errs.append("创意层步骤 %s 引用缺失资料键 %s" % (step, key))
    for k in COMPLIANCE_POINTERS:
        if not COMPLIANCE_POINTERS[k]:
            errs.append("合规指针缺失：%s" % k)
    if errs:
        print("商品供料层自检失败，共 %d 处：" % len(errs))
        for e in errs:
            print("  - " + e)
        return 1
    print("商品供料层自检通过：%d 组资料，%d 个环节，%d 个创意层步骤。"
          % (len(FEED), len(STAGES), len(CREATIVE_STEPS)))
    return 0


def main():
    ap = argparse.ArgumentParser(description="商品供料层加载器")
    ap.add_argument("--contract", action="store_true")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--validate", action="store_true")
    ap.add_argument("--compact", action="store_true")
    ap.add_argument("--stamp", nargs=2, metavar=("STAGE", "项目根"))
    ap.add_argument("--check-stamp", nargs=2, metavar=("STAGE", "项目根"))
    ap.add_argument("--creative-step", metavar="步骤", choices=sorted(CREATIVE_STEPS.keys()))
    ap.add_argument("--check-product", action="store_true")
    ap.add_argument("--check-text", action="store_true")
    ap.add_argument("--check-lines", action="store_true")
    ap.add_argument("--list-banned", action="store_true")
    ap.add_argument("--text", metavar="文案或台词")
    ap.add_argument("--json", metavar="商品档案")
    ap.add_argument("--project", metavar="项目根", default="")
    ap.add_argument("stage", nargs="?", choices=sorted(STAGES.keys()))
    a = ap.parse_args()
    if a.contract:
        print(json.dumps(CONTRACT, ensure_ascii=False, indent=2))
        return 0
    if a.list:
        print(json.dumps({"环节": STAGES, "创意层步骤": CREATIVE_STEPS,
                          "资料键": LABELS}, ensure_ascii=False, indent=2))
        return 0
    if a.validate:
        return validate()
    if a.stamp:
        return cmd_stamp(a.stamp[0], a.stamp[1])
    if a.check_stamp:
        return cmd_check_stamp(a.check_stamp[0], a.check_stamp[1])
    if a.list_banned:
        print(_compliance().list_banned(a.project))
        return 0
    if a.check_text or a.check_lines:
        if not a.text:
            print("FAIL 缺校验文本：--text <文案或台词>", file=sys.stderr)
            return 1
        comp = _compliance()
        errs = comp.audit_lines(a.text, a.project) if a.check_lines else comp.audit(a.text, a.project)
        if errs:
            print("FAIL 合规门禁未过，共 %d 处：" % len(errs))
            for e in errs:
                print("  - " + e)
            return 1
        print("PASS 合规门禁通过")
        return 0
    if a.check_product:
        if not a.json or not os.path.isfile(a.json):
            print("FAIL 缺商品档案 JSON：--json <商品档案.json>", file=sys.stderr)
            return 1
        with io.open(a.json, "r", encoding="utf-8") as f:
            profile = json.load(f)
        errs = check_product(profile, a.project)
        if errs:
            print("FAIL 商品档案门禁未过，共 %d 处：" % len(errs))
            for e in errs:
                print("  - " + e)
            return 1
        print("PASS 商品档案门禁与合规校验通过：%s" % profile.get("品名", ""))
        return 0
    if a.creative_step:
        print(assemble(CREATIVE_STEPS[a.creative_step], a.compact))
        return 0
    if a.stage:
        print(assemble(STAGES[a.stage], a.compact))
        return 0
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
