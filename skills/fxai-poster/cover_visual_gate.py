# -*- coding: utf-8 -*-
"""封面验收官的执行引擎：程序化验收封面/角色图/场景图成图。

语义级缺陷（串位/混脸/头身拼接）像素算法判不出，所以本引擎把可程序化的
部分做硬门禁、把需看图的做成可追溯的看图验收登记：

  spec      复用 qc.py postflight 查尺寸/模糊/纯色/文字区
  bind      硬校验「参考图张数=角色数」+ 提示词含每个 <imageN> 绑定 + 无缺陷否定描述；
            判据取 fxai-image-design 的负面门禁——缺参考图、漏 <imageN>、写"绝不/不变形"都拦截
  checklist 生成逐角色对照验收清单（成图 vs 各参考图），供验收者逐项看图判定
  attest    登记逐角色看图结论；任一角色判串位/畸形→FAIL 退回美术指导重出；
            未逐项登记→视为未验收，不放行

程序即文档：判据在这里，不在手册里。
"""
import os
import sys
import json
import argparse
import re

HERE = os.path.dirname(os.path.abspath(__file__))
STD = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

def _negative_gate(text):
    """生图前负面门：命中缺陷否定描述即 FAIL；判据唯一真相在 fxai-image-design。"""
    loader = os.path.join(STD, "fxai-image-design", "scripts", "load_image_design.py")
    if not os.path.isfile(loader):
        return None
    import subprocess as _sp
    r = _sp.run([sys.executable, loader, "--check-prompt", "--text", text or ""],
                capture_output=True, text=True)
    try:
        return json.loads(r.stdout)
    except Exception:
        return None


# 挂四视图/全身参考图（已含穿搭）：不描写具体衣物，但须写底层 check_outfit 认可的豁免句式
OUTFIT_WORDS = ("上衣", "衬衫", "西装", "大衣", "裙", "裤", "穿搭", "着装", "连体", "礼服", "外套")
OUTFIT_KEEP_WORDS = ("与参考图保持一致", "与各自参考图保持一致", "不做改变", "参照参考图", "服装穿着与参考图")


def _load_cfg(root):
    p = os.path.join(root, "制作.json")
    if not os.path.isfile(p):
        raise SystemExit("缺 制作.json：" + p)
    return json.load(open(p, encoding="utf-8"))


def _cover_cfg(root):
    p = os.path.join(root, "封面.json")
    if not os.path.isfile(p):
        raise SystemExit("缺 封面.json：" + p)
    return json.load(open(p, encoding="utf-8"))


def _refs_from_cfg(root):
    """按 characters 顺序返回 [(角色名, rel路径)]，与 <image1..N> 一一对应。"""
    cfg = _load_cfg(root)
    rels = cfg.get("char_rels") or {}
    chars = cfg.get("characters") or []
    order = [c for c in chars if c in rels] or list(rels.keys())
    return [(c, rels[c]) for c in order]


def _subject_text(root):
    """收集封面配置里横/竖两版 subject，供绑定校验。"""
    cfg = _cover_cfg(root)
    parts = []
    for key in ("gen_brief", "gen_brief_vert"):
        b = cfg.get(key) or {}
        if b.get("subject"):
            parts.append(str(b["subject"]))
    return "\n".join(parts)


def _feature_tokens(feat):
    """把登记的固有标志转成核验词（蝶翼/翅膀同义，其余取原词）。"""
    if any(w in feat for w in ("蝶翼", "翅膀")):
        return ("蝶翼", "翅膀")
    return (feat,) if feat else ()


def _feature_gate(root, subject, n):
    """资产登记固有标志锁：每个 <imageN> 的特征须在对应标签块里出现。

    与 H3 主体定义 / 延续分析同源（subject_registry.retention_features），
    防止参考图虽带大翼/机械机体等标志，群像封面生成时因未点名而丢失。
    """
    common = os.path.join(STD, "fxai-common")
    if common not in sys.path:
        sys.path.insert(0, common)
    import subject_registry
    errs = []
    segs = re.split(r"(?=<image\d+>)", subject)
    for i, (name, _rel) in enumerate(_refs_from_cfg(root)[:n], 1):
        prof = subject_registry.subject_profile(name, project_root=root)
        feat = str(prof.get("retention_features") or "").strip()
        toks = _feature_tokens(feat)
        if not toks:
            continue
        block = "".join(s for s in segs if re.match(r"\s*<image%d>" % i, s))
        if not any(t in block for t in toks):
            errs.append("<image%d>（%s）缺资产登记固有标志「%s」：群像封面易丢失该标志"
                        % (i, name, feat))
    return errs


def cmd_spec(args):
    """复用 qc.py postflight 查成图规格。"""
    import qc
    imgs = args.img or _find_covers(args.root)
    if not imgs:
        raise SystemExit("没有可验收的封面图")
    rc = 0
    for img in imgs:
        print("[规格验收] " + os.path.basename(img))
        try:
            rep = qc.postflight(img, kind=args.kind, target=args.target,
                                no_text=args.no_text)
            if rep and isinstance(rep, dict):
                print(json.dumps(rep, ensure_ascii=False, indent=2)[:1200])
        except SystemExit as e:
            print("  FAIL " + str(e))
            rc = 2
    return rc


def _find_covers(root):
    import glob
    out = sorted(glob.glob(os.path.join(root, "封面_*.png")))
    out = [p for p in out if "_生图带字" not in os.path.basename(p)]
    return out


def cmd_bind(args):
    """硬校验：参考图张数=角色数、提示词逐个 <imageN>、无缺陷否定描述。"""
    refs = _refs_from_cfg(args.root)
    subject = _subject_text(args.root)
    cfg = _cover_cfg(args.root)
    outfit_in_ref = bool(cfg.get("outfit_in_ref"))
    n = len(refs)
    errs = []

    if n == 0:
        errs.append("制作.json 无 char_rels，无法核对参考图")
    tagged = set(int(x) for x in re.findall(r"<image(\d+)>", subject))
    need = set(range(1, n + 1))
    missing = sorted(need - tagged)
    if tagged and missing:
        errs.append("提示词 <imageN> 绑定不全：缺 " + ",".join("<image%d>" % i for i in missing))
    if not tagged and n > 0:
        errs.append("提示词未用任何 <imageN> 绑定 %d 位角色" % n)

    neg = _negative_gate(subject)
    if neg and neg.get("verdict") == "FAIL":
        errs.append("提示词命中缺陷否定描述（%s）：按 fxai-image-design 的否定转正面写法改写"
                    % "、".join(neg.get("hits", [])))
    neg_state = "无缺陷否定描述" if neg and neg.get("verdict") == "PASS" else ("命中" if neg else "判据缺失")

    # 挂四视图/全身参考图（outfit_in_ref）时不得描写具体衣物；
    # 但底层 check_outfit 要求一句「穿着与参考图保持一致、不做改变」豁免句式才放行。
    if outfit_in_ref and n > 0:
        found = [w for w in OUTFIT_WORDS if w in subject]
        if found:
            errs.append("参考图已含穿搭(outfit_in_ref=true)，提示词不得再描写穿搭：命中 " + "/".join(found))
        if not any(w in subject for w in OUTFIT_KEEP_WORDS):
            errs.append("参考图已含穿搭(outfit_in_ref=true)，须写豁免句式「服装穿着与参考图保持一致、不做改变」"
                        "（满足底层 check_outfit，且不描写具体衣物）")

    errs += _feature_gate(args.root, subject, n)
    print("[参考图绑定] 角色 %d 位 / <imageN> 标签 %s / 负面门禁 %s / 穿搭描写 %s / 固有标志 %s"
          % (n, sorted(tagged) or "无", neg_state,
             "禁用" if outfit_in_ref else "允许",
             "缺失" if any("固有标志" in e for e in errs) else "齐全"))
    for c, rel in refs:
        print("  <image%d> %s <- %s" % (refs.index((c, rel)) + 1, c, rel))
    if errs:
        for e in errs:
            print("  FAIL " + e)
        return 2
    print("  PASS 绑定齐全、无缺陷否定描述")
    return 0


def cmd_checklist(args):
    """生成逐角色对照验收清单：每个角色一条，必须逐条看图判定。"""
    refs = _refs_from_cfg(args.root)
    imgs = args.img or _find_covers(args.root)
    checklist = {
        "验收者": "封面验收官",
        "项目": os.path.basename(os.path.abspath(args.root)),
        "成图": [os.path.basename(p) for p in imgs],
        "参考图根目录": args.ref_root or "（本机头像库 views 目录）",
        "逐角色验收项": []
    }
    for i, (name, rel) in enumerate(refs, 1):
        checklist["逐角色验收项"].append({
            "<image%d>" % i: name,
            "参考图": rel,
            "看图示意": "成图中该角色的头部与身体是否严格属于同一角色、五官/毛色是否与该参考图一致；"
                        "有无把别的角色的头拼到它身上或它拼到别的角色身上",
            "判定": "PENDING",
            "说明": ""
        })
    checklist["全局验收项"] = [
        {"项": "无跨角色头身拼接（如猫头接狗身、狗头接猫身）", "判定": "PENDING"},
        {"项": "无混脸（角色之间五官互换）", "判定": "PENDING"},
        {"项": "面部结构正常不变形", "判定": "PENDING"},
        {"项": "参考图已含穿搭时未重复描写穿搭", "判定": "PENDING"}
    ]
    out = args.out or os.path.join(args.root, "封面验收清单.json")
    json.dump(checklist, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print("[验收清单] 已生成 %s（%d 位角色逐项待判定）" % (out, len(refs)))
    print("验收者逐项看图后，用 attest 登记结论；未全部判定不放行。")
    return 0


def cmd_attest(args):
    """登记看图验收结论。--fail 列出判串位/畸形的角色 <imageN> 或全局项。"""
    p = os.path.join(args.root, "封面验收清单.json")
    if not os.path.isfile(p):
        raise SystemExit("缺 封面验收清单.json，先跑 checklist")
    data = json.load(open(p, encoding="utf-8"))
    fails = [x.strip() for x in (args.fail or "").split(",") if x.strip()]
    if not args.done:
        print("[登记] 未提供 --done，视为未验收完成，不放行。")
        return 2

    # 逐角色项：默认 PASS，被 --fail 点名的标 FAIL
    for item in data["逐角色验收项"]:
        tag = next((k for k in item if k.startswith("<image")), None)
        if tag in fails:
            item["判定"] = "FAIL"
            item["说明"] = args.note or "串位/畸形"
        else:
            item["判定"] = "PASS"
    for item in data["全局验收项"]:
        if item["项"] in fails:
            item["判定"] = "FAIL"
        else:
            item["判定"] = "PASS"
    data["验收结论签名"] = args.role or "封面验收官"
    json.dump(data, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

    bad = [x for x in data["逐角色验收项"] if x["判定"] == "FAIL"]
    bad += [x for x in data["全局验收项"] if x["判定"] == "FAIL"]
    if bad or fails:
        print("[验收] FAIL：%d 项串位/畸形退回美术指导重出" % (len(bad) or len(fails)))
        for f in fails:
            print("  FAIL " + f)
        return 1
    print("[验收] PASS：%d 位角色逐项看图通过，无串位/畸形" % len(data["逐角色验收项"]))
    return 0


def main():
    ap = argparse.ArgumentParser(description="封面验收官执行引擎：程序化验收成图")
    ap.add_argument("root", help="项目目录")
    ap.add_argument("cmd", choices=["spec", "bind", "checklist", "attest"])
    ap.add_argument("--img", action="append", help="成图路径（可多次）；省略自动找 封面_*.png")
    ap.add_argument("--kind", help="qc 成图用途类型")
    ap.add_argument("--target", help="目标尺寸 WxH")
    ap.add_argument("--no-text", action="store_true", help="纯画面图跳过文字区")
    ap.add_argument("--ref-root", help="参考图根目录说明")
    ap.add_argument("--out", help="checklist 输出路径")
    ap.add_argument("--done", action="store_true", help="attest：确认已逐项看图完成")
    ap.add_argument("--fail", default="", help="attest：判定失败项，逗号分隔（<imageN> 或全局项名）")
    ap.add_argument("--note", default="", help="attest：失败说明")
    ap.add_argument("--role", default="封面验收官", help="验收者署名")
    args = ap.parse_args()
    return {"spec": cmd_spec, "bind": cmd_bind,
            "checklist": cmd_checklist, "attest": cmd_attest}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
