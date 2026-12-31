#!/usr/bin/env python
# -*- coding: utf-8 -*-
from __future__ import print_function

import argparse
import hashlib
import io
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from publish_copy_data import SPEC, COPY_RULES
from publish_rules_data import RULES

SPEC.update(RULES)

COMMON_JSON = os.environ.get("FXAI_COMMON_JSON", "")
AI_DECLARATION_SITES_JSON = os.path.join(HERE, "config", "ai_declaration_sites.json")


def ai_declaration_sites():
    with io.open(AI_DECLARATION_SITES_JSON, "r", encoding="utf-8") as f:
        return json.load(f)


def _common():
    path = COMMON_JSON
    if not path:
        return {}
    try:
        with io.open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def gen_copy(work, summary, detail, content_type, video="", covers=None):
    R = COPY_RULES
    if not (R["summary_min"] <= len(summary) <= R["summary_max"]):
        raise RuntimeError("核心概要须 %d~%d 字，实得 %d：%s"
                           % (R["summary_min"], R["summary_max"], len(summary), summary))
    common = _common()
    title = "%s｜%s %s" % (work, summary, R["brand_title"])
    brief = "%s %s" % (work, R["brand_title"])
    desc_key = "descr_lead_creative" if content_type == "creative" else "descr_lead"
    rule_key = "lead_creative" if content_type == "creative" else "lead_tutorial"
    lead = (common.get(desc_key) or R[rule_key]).strip()
    footer = (common.get("descr_footer") or "").strip()
    tags = [str(t).lstrip("#") for t in (common.get("tags") or [])]
    out = {"work": work, "content_type": content_type, "title_full": title,
           "成片": video, "封面": covers or {}, "sites": {}}
    for site in R["site_order"]:
        sc = R["sites"][site]
        mode = sc["mode"]
        head = brief if mode == "brief" else title
        title_cap = R["limits"].get(site, {}).get("title")
        if title_cap and len(head) > title_cap:
            head = brief
        if title_cap and len(head) > title_cap:
            head = head[:title_cap].rstrip()
        for ch in R.get("forbid_title", {}).get(site, []):
            head = " ".join(head.replace(ch, " ").split())
        if site == "tieba":
            head = head + sc.get("title_ai_mark", "")
        # AI 声明句一律放详情末尾（用户 2026-12-21 全局口径），不放开头
        if sc["tech"]:
            desc = footer + ("\n\n" + lead if lead else "")
        else:
            desc = (detail.strip() if detail.strip() else "") + ("\n" + lead if lead else "")
        # 短标题统一「空格版去品牌」（公共文案块 short_title_format，全站通用）：
        # 先去掉品牌/技术词，再用空格替换全角竖线｜，最后按 auto:N 在标点处收尾。
        short = head
        for brand_word in ("MiniMaxH3", "无限时长", "自动化创作", "凤希AI"):
            short = short.replace(brand_word, "")
        short = short.replace("｜", " ").replace("|", " ")
        short = " ".join(short.split())
        if len(short) > 12:
            cut = short[:12]
            for mark in ("，", "。", "！", "？", "；", "、", " "):
                pos = cut.rfind(mark)
                if pos >= 6:
                    cut = cut[:pos]
                    break
            short = cut.strip()
        out["sites"][site] = {
            "label": sc["label"], "title": head, "short_title": short,
            "desc": desc, "tags": tags,
            "cover": sc["cover"], "copy_profile": "tech" if sc["tech"] else "mass",
        }
    out["self_check"] = self_check(out)
    return out


def self_check(bundle):
    R = COPY_RULES
    ct = bundle["content_type"]
    common = _common()
    bad = []
    for site, c in bundle["sites"].items():
        t, d = c["title"], c["desc"]
        mark = R["sites"][site].get("title_ai_mark", "")
        t_check = t[:-len(mark)] if mark and t.endswith(mark) else t
        for w in R["banned_title"]:
            if w in t_check:
                bad.append("%s: 标题含工艺词「%s」" % (site, w))
        for ch in R.get("forbid_title", {}).get(site, []):
            if ch in t_check:
                bad.append("%s: 标题含平台禁用字符「%s」" % (site, ch))
        # AI 声明句位置硬门（用户 2026-12-21 全局口径）：必须是详情末尾最后一段
        desc_key = "descr_lead_creative" if ct == "creative" else "descr_lead"
        rule_key = "lead_creative" if ct == "creative" else "lead_tutorial"
        lead = (common.get(desc_key) or R[rule_key]).strip()
        desc_stripped = d.strip()
        if lead and not desc_stripped.endswith(lead):
            bad.append("%s: AI 声明句未在详情末尾（须为最后一段，不放开头）" % site)
        # 「录制」检查只看正文，末尾 creative 声明句本身不含「录制」，故整段检查仍成立
        if ct == "creative" and "录制" in d:
            bad.append("%s: creative 详情出现「录制」" % site)
        for w in R["banned_desc"]:
            if w in d and site not in ("bilibili", "youtube"):
                bad.append("%s: 详情含技术/资料「%s」" % (site, w))
        if "凤希AI" not in d:
            bad.append("%s: 详情缺 AI 标识" % site)
        lim = R["limits"].get(site, {})
        if lim.get("title") and len(t) > lim["title"]:
            bad.append("%s: 标题 %d 字超上限 %d" % (site, len(t), lim["title"]))
        if lim.get("title_min") and len(t) < lim["title_min"]:
            bad.append("%s: 标题不足 %d 字" % (site, lim["title_min"]))
        body = "" if site in ("bilibili", "youtube") else d
        if lim.get("desc") and len(body) > lim["desc"]:
            bad.append("%s: 详情 %d 字超上限 %d" % (site, len(body), lim["desc"]))
    return bad or "PASS"


def cmd_gen_copy(work, summary, detail, content_type, out_path, video, cover_h, cover_v):
    covers = {}
    if cover_h:
        covers["horiz"] = cover_h
    if cover_v:
        covers["vert"] = cover_v
    bundle = gen_copy(work, summary, detail, content_type, video, covers)
    text = json.dumps(bundle, ensure_ascii=False, indent=2)
    if out_path:
        d = os.path.dirname(out_path)
        if d and not os.path.isdir(d):
            os.makedirs(d)
        with io.open(out_path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text + "\n")
        print("已写入发布文案：" + out_path)
    print(text)
    return 0 if bundle["self_check"] == "PASS" else 3

LABELS = {
    "title_desc": "标题与详情生成规范",
    "site_order": "发布站点顺序与文案模式",
    "flow_collection": "流程迭代与合集规范",
    "compliance": "发布合规硬门",
    "iron_rules": "铁律与执行细则",
    "channel": "通道原理与边界",
    "region": "区域录制与定位规范",
    "rhythm": "真人节奏与行为仿真",
    "site_ledger": "站点接入台账与异常处理",
    "preflight": "发布前合规清单",
    "cover": "封面尺寸与版式规范",
    "steps": "步骤类型与回执",
    "anchor": "底部锚定与局部校验",
}


def available():
    return sorted(SPEC.keys())


def get(key):
    if key not in SPEC:
        raise RuntimeError("规范键缺失于 publish_copy_data.SPEC：%s（可用 %s）"
                           % (key, " / ".join(available())))
    return SPEC[key]


def get_many(*keys):
    return "\n\n".join(get(k) for k in keys)


def fingerprint(key):
    return hashlib.sha256(get(key).encode("utf-8")).hexdigest()[:16]


def print_specs(keys, title="发布规范"):
    print("=" * 68)
    print("[%s] 入口先读规范（每次执行固定从程序加载，读完再拟文案 / 发布）" % title)
    for key in keys:
        text = get(key)
        print("\n" + "-" * 68)
        print("【规范·%s】（程序内置键 %s · 指纹 %s）" % (LABELS.get(key, ""), key, fingerprint(key)))
        print("-" * 68)
        print(text.rstrip())
    print("=" * 68 + "\n")


def _stamp_path(key, project):
    return os.path.join(project, ".workbuddy", "pub-spec-loaded-%s.json" % key)


def cmd_stamp(key, project):
    get(key)
    path = _stamp_path(key, project)
    d = os.path.dirname(path)
    if not os.path.isdir(d):
        os.makedirs(d)
    payload = {
        "key": key,
        "label": LABELS.get(key, ""),
        "fingerprint": fingerprint(key),
        "source": "fxai-physical-publish/scripts/load_pub_spec.py",
    }
    with io.open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2) + "\n")
    print("已写入规范加载凭据：" + path)
    return 0


def cmd_check_stamp(keys, project):
    bad = 0
    for key in keys:
        path = _stamp_path(key, project)
        if not os.path.isfile(path):
            print("FAIL 缺少规范加载凭据：%s —— 本环节开工必须先跑 --stamp" % path, file=sys.stderr)
            bad = 1
            continue
        try:
            with io.open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception as exc:
            print("FAIL 凭据不可解析：%s" % exc, file=sys.stderr)
            bad = 1
            continue
        want = fingerprint(key)
        if data.get("fingerprint") != want:
            print("FAIL 规范指纹不一致（规范已更新，需重跑 --stamp）：凭据 %s / 当前 %s"
                  % (data.get("fingerprint"), want), file=sys.stderr)
            bad = 1
            continue
        print("PASS 规范 %s（%s）已加载，指纹 %s" % (key, LABELS.get(key, ""), want))
    return bad


def main():
    p = argparse.ArgumentParser(description="发布规范加载器（程序化加载，替代翻手册）")
    p.add_argument("keys", nargs="*", help="要输出的规范键，如 title_desc site_order compliance")
    p.add_argument("--list", action="store_true")
    p.add_argument("--all", action="store_true", help="输出全部规范正文")
    p.add_argument("--stamp", nargs=2, metavar=("KEY", "项目根"))
    p.add_argument("--check-stamp", nargs="+", metavar="KEY_OR_PROJECT", help="键列表 + 项目根（末位为项目根）")
    p.add_argument("--gen-copy", nargs=4, metavar=("作品名", "核心概要", "详情一句话", "creative或tutorial"),
                   help="按规范生成全站文案并自检")
    p.add_argument("--copy-out", default="", help="gen-copy 结果写入 JSON 路径")
    p.add_argument("--video", default="", help="成片文件名（相对项目根）")
    p.add_argument("--cover-horiz", default="", help="横版封面文件名")
    p.add_argument("--cover-vert", default="", help="竖版封面文件名")
    p.add_argument("--infer-collection", metavar="项目根", help="从项目文件夹程序化推断作品类型与目标合集")
    p.add_argument("--ai-declaration-sites", action="store_true")
    a = p.parse_args()
    if a.ai_declaration_sites:
        print(json.dumps(ai_declaration_sites(), ensure_ascii=False, indent=2))
        return 0
    if a.infer_collection:
        import work_type
        res = work_type.infer(a.infer_collection)
        print("===== 作品类型 → 目标合集（程序推断，work_type.py）=====")
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0
    if a.list:
        for k in available():
            print("%s  %-24s 指纹 %s" % (k, LABELS.get(k, ""), fingerprint(k)))
        return 0
    if a.stamp:
        return cmd_stamp(a.stamp[0], a.stamp[1])
    if a.check_stamp:
        project = a.check_stamp[-1]
        keys = a.check_stamp[:-1]
        return cmd_check_stamp(keys, project)
    if a.gen_copy:
        work, summary, detail, ct = a.gen_copy
        return cmd_gen_copy(work, summary, detail, ct, a.copy_out,
                            a.video, a.cover_horiz, a.cover_vert)
    keys = available() if a.all else a.keys
    if not keys:
        p.print_help()
        return 2
    print("===== 发布规范已加载 · %s =====" % " + ".join(keys))
    print("（本输出即规范全文，直接消费，不必再翻文本）\n")
    print(get_many(*keys))
    return 0


if __name__ == "__main__":
    sys.exit(main())
