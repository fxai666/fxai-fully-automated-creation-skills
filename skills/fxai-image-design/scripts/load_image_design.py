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
if HERE not in sys.path:
    sys.path.insert(0, HERE)
from image_design_data import (DESIGN, LABELS, OUTFIT_WORDS, OUTFIT_LOCK_PATTERNS,
                               IDENTITY_DESCRIBE_PAT, IDENTITY_RANGE_PAT)

STAGES = {
    "cover": ["01", "02", "03", "04", "05", "06", "07", "09"],
    "scene": ["01", "02", "04", "05", "06", "09"],
    "character": ["01", "02", "03", "05", "06", "09"],
    "layout": ["01", "02", "08", "09"],
    "rewrite": ["09", "10"],
    "gate": ["10"],
    "full": ["01", "02", "03", "04", "05", "06", "07", "08", "09", "10", "11"],
}

BLOCK = [
    "绝不", "不得", "不能", "不要", "禁止", "切勿", "避免出现", "避免写", "避免画",  # std:allow
    "不串位", "不混脸", "不错接", "不拼到", "不混合", "不接狗", "不接猫",
    "同一个体", "只接在自己",
    "不变形", "面部结构正常", "五官正常", "结构正常", "畸形",
    "不反光", "不油腻", "不油光",
    "不被裁切", "不被遮挡", "不遮住", "不裁切",
    "不叠压", "不抱成一团", "不互相",
    "不悲情", "不悲伤",
]

EXEMPT = [
    (r"服装穿着与(各自)?参考图保持一致[、,，]?不做改变", "参考图穿搭一致声明"),
    (r"穿着与(各自)?参考图保持一致[、,，]?不做改变", "参考图穿搭一致声明"),
    (r"(画面|图上)(为纯净的实景照片[，,])?(没有|无任何|没有任何)文字", "叠加层无字底图"),
]

SEGMENTS = [
    ("画布与质感", r"画布与质感|画幅|写实|摄影|电影感|渲染|插画|胶片"),
    ("构图落位", r"构图落位|景别|中景|全景|特写|画面(左|右|中|上|下)|占画面"),
    ("文字区块", r"文字区块|主标|副标|引号|\"[^\"]+\""),
    ("主体", r"主体|<image\d+>|机器人|橘猫|灰猫|牧羊犬|仓鼠|人物|角色"),
    ("场景环境", r"场景环境|客厅|厨房|窗外|室内|户外|背景|环境"),
    ("光影色调", r"光影色调|侧光|顶光|逆光|暖金|柔光|光比|受光"),
]

CONTRACT = {
    "程序": "load_image_design.py",
    "职责": "图片设计资料加载器：按环节组装程序数据全文，并提供生图前负面描述门禁",
    "真相源": "fxai-image-design/scripts/image_design_data.py::DESIGN（程序数据，不读 MD）",
    "对外方法": {
        "契约": "python load_image_design.py --contract",
        "环节清单": "python load_image_design.py --list",
        "加载环节资料": "python load_image_design.py <stage> [--compact]",
        "写加载凭据": "python load_image_design.py --stamp <STAGE> <项目根>",
        "验加载凭据": "python load_image_design.py --check-stamp <STAGE> <项目根>",
        "负面门禁": "python load_image_design.py --check-prompt --text <提示词>",
        "穿搭继承门": "python load_image_design.py --check-outfit --outfit-in-ref --text <提示词>",
        "完整体检": "python load_image_design.py --audit --text <提示词>",
    },
    "环节": sorted(STAGES.keys()),
    "退出码": {"0": "成功/凭据合格/门禁通过", "1": "缺凭据或指纹不符/门禁未过", "2": "用法错误"},
}


def read_doc(key):
    if key not in DESIGN:
        raise RuntimeError("资料键缺失于 image_design_data.DESIGN：%s" % key)
    return DESIGN[key]


def compact(text):
    keep = []
    for line in text.splitlines():
        s = line.strip()
        if (s.startswith("#") or re.match(r"^\d+\.\s", s)
                or s.startswith("| ") or s.startswith("- ")):
            keep.append(line)
    return "\n".join(keep)


def assemble(stage, small=False):
    if stage not in STAGES:
        raise ValueError("未知环节：%s（可选 %s）" % (stage, " / ".join(sorted(STAGES))))
    chunks = []
    for key in STAGES[stage]:
        text = read_doc(key)
        if small:
            text = compact(text)
        chunks.append("【资料·%s《%s》】\n%s" % (key, LABELS.get(key, ""), text.rstrip()))
    return "\n\n".join(chunks)


def fingerprint(stage):
    return hashlib.sha256(assemble(stage).encode("utf-8")).hexdigest()[:16]


def stamp_path(stage, project):
    return os.path.join(project, ".workbuddy", "image-design-loaded-%s.json" % stage)


def cmd_stamp(stage, project):
    path = stamp_path(stage, project)
    d = os.path.dirname(path)
    if not os.path.isdir(d):
        os.makedirs(d)
    payload = {
        "stage": stage, "fingerprint": fingerprint(stage),
        "source": "fxai-image-design/scripts/load_image_design.py",
        "keys": STAGES[stage],
    }
    with io.open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2) + "\n")
    print("已写入图片设计资料加载凭据：" + path)


def cmd_check_stamp(stage, project):
    path = stamp_path(stage, project)
    if not os.path.isfile(path):
        print("FAIL 缺图片设计资料加载凭据：%s —— 本环节开工必须先 --stamp" % path, file=sys.stderr)
        return 1
    try:
        with io.open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception as exc:
        print("FAIL 凭据不可解析：%s" % exc, file=sys.stderr)
        return 1
    want = fingerprint(stage)
    if data.get("fingerprint") != want:
        print("FAIL 图片设计资料指纹不一致（需重跑 --stamp）：凭据 %s / 当前 %s"
              % (data.get("fingerprint"), want), file=sys.stderr)
        return 1
    print("PASS 图片设计资料环节 %s 已加载（指纹 %s）" % (stage, want))
    return 0


def _strip_exempt(text):
    left = text or ""
    hits = []
    for pat, label in EXEMPT:
        found = re.findall(pat, left)
        if found:
            hits.append(label)
        left = re.sub(pat, "", left)
    return left, hits


def check_prompt(text):
    left, exempt = _strip_exempt(text or "")
    hits = sorted(set(w for w in BLOCK if w in left))
    ok = not hits
    return dict(
        verdict="PASS" if ok else "FAIL",
        hits=hits,
        exempt=exempt,
        summary="未命中缺陷否定描述" if ok else "命中缺陷否定描述：" + "、".join(hits),
    )


def check_outfit(text, outfit_in_ref=False):
    if not outfit_in_ref:
        return dict(verdict="PASS", hits=[], lock=False,
                    summary="未启用穿搭继承门（参考图未含穿搭）")
    t = text or ""
    lock = any(p in t for p in OUTFIT_LOCK_PATTERNS)
    t = re.sub(r"[^\u4e00-\u9fff]*服装穿着[^\u4e00-\u9fff]*(?:与各自参考图|与参考图)?", "", t)
    for pat in OUTFIT_LOCK_PATTERNS:
        t = t.replace(pat, "")
    hits = sorted(set(w for w in OUTFIT_WORDS if w in t))
    ok = not hits
    if hits:
        reason = "写了具体服装词：" + "、".join(hits)
    elif lock:
        reason = "穿搭指向参考图一致声明，符合"
    else:
        reason = "穿搭由参考图承载、正文零服装描写，符合"
    return dict(verdict="PASS" if ok else "FAIL", hits=hits, lock=lock,
                summary=reason)


_REF_TAG_RE = re.compile(r"<\s*(?:image|picture)\s*(\d+)\s*>", re.IGNORECASE)


def check_identity(text, ref_count=0):
    t = text or ""
    found = [int(n) for n in _REF_TAG_RE.findall(t)]
    tags = sorted(set(found))
    n = ref_count or len(tags)

    if n < 2:
        return dict(verdict="PASS", hits=[], tags=tags, anchored=True,
                    summary="单图不适用多图身份门")

    hits = sorted(set(p for p in IDENTITY_DESCRIBE_PAT if re.search(p, t)))
    tag_ok = tags == list(range(1, n + 1))
    range_hit = bool(re.search(IDENTITY_RANGE_PAT, t))

    positions = [(m.start(), int(m.group(1)), m.end()) for m in _REF_TAG_RE.finditer(t)]
    desc = {i: [] for i in range(1, n + 1)}
    for idx, (start, num, end) in enumerate(positions):
        nxt = positions[idx + 1][0] if idx + 1 < len(positions) else len(t)
        seg = t[end:nxt].strip(" \t，。；：、,. ")
        if seg:
            desc.setdefault(num, []).append(seg)
    missing_action = [i for i in range(1, n + 1) if not desc.get(i)]
    action_ok = not missing_action

    problems = []
    if hits:
        problems.append("标签附近出现身份/长相/品种/服装的文字重述（应由参考图承载）：" + "、".join(hits))
    if not tag_ok:
        problems.append("标签连续性不符：需覆盖 1..%d 号标签，实为 %s"
                        % (n, "、".join(str(x) for x in tags) or "无"))
    if range_hit:
        problems.append("用了范围连接词（标签A 到 标签B）：需逐个写标签+具体描述")
    if not action_ok:
        problems.append("标签后缺「做什么/什么状态」的具体描述：%s"
                        % "、".join("第%d号标签" % x for x in missing_action))

    ok = not problems
    return dict(verdict="PASS" if ok else "FAIL", hits=hits, tags=tags,
                tag_ok=tag_ok, range_hit=range_hit, action_ok=action_ok,
                summary="标签连续+逐张具体描述、零身份重述，符合顶层范式" if ok
                else "；".join(problems))


def audit_prompt(text):
    t = text or ""
    neg = check_prompt(t)
    seg = {}
    for name, pat in SEGMENTS:
        seg[name] = bool(re.search(pat, t, re.I))
    missing = [k for k, v in seg.items() if not v and k != "文字区块"]
    ok = neg["verdict"] == "PASS" and not missing
    return dict(
        verdict="PASS" if ok else "FAIL",
        negative=neg,
        segments=seg,
        missing=missing,
        summary="负面门禁通过、骨架要素齐全" if ok
        else ("命中缺陷否定描述；" if neg["hits"] else "") + ("缺段：" + "、".join(missing) if missing else ""),
    )


def main():
    p = argparse.ArgumentParser(description="图片设计资料加载器（程序化）")
    p.add_argument("stage", nargs="?", choices=list(STAGES))
    p.add_argument("--compact", action="store_true")
    p.add_argument("--list", action="store_true")
    p.add_argument("--contract", action="store_true")
    p.add_argument("--stamp", nargs=2, metavar=("STAGE", "项目根"))
    p.add_argument("--check-stamp", nargs=2, metavar=("STAGE", "项目根"))
    p.add_argument("--check-prompt", action="store_true")
    p.add_argument("--check-outfit", action="store_true", help="穿搭继承门禁：复用已含穿搭参考图时禁写具体服装")
    p.add_argument("--outfit-in-ref", action="store_true", help="参考图已含穿搭（三视图/四视图/人物图）")
    p.add_argument("--check-identity", action="store_true", help="千问2.1多图身份门禁：身份靠<imageN>标签锚定，禁文字描述身份/长相/品种")
    p.add_argument("--ref-count", type=int, default=0, help="参考图张数（>0时按此校验<imageN>连续；0按提示词标签数推断）")
    p.add_argument("--audit", action="store_true")
    p.add_argument("--text", default="", help="待检提示词全文")
    a = p.parse_args()
    if a.contract:
        print(json.dumps(CONTRACT, ensure_ascii=False, indent=2))
        return 0
    if a.list:
        for stage, keys in sorted(STAGES.items()):
            print("%-11s -> %s" % (stage, " + ".join(keys)))
        return 0
    if a.stamp:
        cmd_stamp(a.stamp[0], a.stamp[1])
        return 0
    if a.check_stamp:
        return cmd_check_stamp(a.check_stamp[0], a.check_stamp[1])
    if a.check_prompt:
        rep = check_prompt(a.text)
        print(json.dumps(rep, ensure_ascii=False, indent=2))
        return 0 if rep["verdict"] == "PASS" else 1
    if a.check_outfit:
        rep = check_outfit(a.text, a.outfit_in_ref)
        print(json.dumps(rep, ensure_ascii=False, indent=2))
        return 0 if rep["verdict"] == "PASS" else 1
    if a.check_identity:
        rep = check_identity(a.text, a.ref_count)
        print(json.dumps(rep, ensure_ascii=False, indent=2))
        return 0 if rep["verdict"] == "PASS" else 1
    if a.audit:
        rep = audit_prompt(a.text)
        print(json.dumps(rep, ensure_ascii=False, indent=2))
        return 0 if rep["verdict"] == "PASS" else 1
    if not a.stage:
        p.print_help()
        return 2
    text = assemble(a.stage, a.compact)
    print("===== 图片设计资料已加载 · 环节 %s · 指纹 %s =====" % (a.stage, fingerprint(a.stage)))
    print("（本输出即本环节必须消费的图片设计资料全文，直接消费，不读 MD 手册）\n")
    print(text)
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
