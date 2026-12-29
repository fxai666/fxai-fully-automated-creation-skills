#!/usr/bin/env python
# -*- coding: utf-8 -*-
import argparse
import io
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILLS_ROOT = os.path.dirname(os.path.dirname(HERE))
PROJECT_SCRIPT = os.path.join(SKILLS_ROOT, "fxai-standard", "scripts", "fxai_project.py")

DATA_FILE = "创意开发.json"
PLAN_FILE = "创意方案包.md"
HANDOFF_FILE = "产线派单卡.md"

STEPS = ("01", "02", "03", "04", "05")
CLAIM_TIERS = ("资料明确", "待核实", "创意表达")
EVIDENCE_TYPES = ("参数", "演示", "对比", "第三方")
MOTIVES = ("功能", "情绪", "社交")
RESISTANCES = ("不知道", "不相信", "不需要", "嫌麻烦", "嫌贵", "替代够用")
EXCLUSIVITIES = ("高", "中", "低")
AXES = ("戏剧机制", "叙事视角", "情绪曲线", "产品证明", "镜头语法", "制作路线")
SCORES = ("原创", "清晰", "产品中心", "可拍", "平台适配", "可信")
PIPELINES = ("fxai-ad-video", "fxai-short-drama", "fxai-story-mv",
             "fxai-singing-mv", "fxai-digital-human-video", "fxai-slide-video",
             "fxai-dance-video")
WORLDVIEW_KEYS = ("站位朝向", "道具归属", "光向基准", "时段锁定", "仲裁结论")
LINKS = ("动作延续", "视线延续", "同机位同景别")
PROGRESSIONS = ("由远及近", "由近及远", "交叉推进", "阶梯式")


def _read(path):
    with io.open(path, encoding="utf-8") as f:
        return json.load(f)


def _write(path, data):
    with io.open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2) + "\n")


def _data_path(project):
    return os.path.join(project, DATA_FILE)


def _load(project):
    path = _data_path(project)
    if not os.path.isfile(path):
        raise RuntimeError("缺少 %s —— 先跑 init" % DATA_FILE)
    return _read(path)


def _fail(errors):
    for e in errors:
        print("FAIL " + e, file=sys.stderr)
    return 1


def _keys_missing(obj, keys, prefix):
    return ["%s 缺字段 %s" % (prefix, k) for k in keys if k not in obj or obj[k] in (None, "", [], {})]


def gate_01(d):
    errs = []
    assets = d.get("assets") or []
    if not assets:
        errs.append("01 缺 assets 素材清单")
    for i, a in enumerate(assets):
        tag = "01 assets[%d]" % i
        errs += _keys_missing(a, ("id", "type", "facts"), tag)
    wv = d.get("worldview") or {}
    errs += _keys_missing(wv, WORLDVIEW_KEYS, "01 worldview")
    claims = d.get("claims") or []
    if not claims:
        errs.append("01 缺 claims 主张档位表")
    for i, c in enumerate(claims):
        tag = "01 claims[%d]" % i
        errs += _keys_missing(c, ("claim", "tier"), tag)
        if c.get("tier") not in CLAIM_TIERS:
            errs.append("%s tier 取值须在 %s" % (tag, "/".join(CLAIM_TIERS)))
        if c.get("tier") == "资料明确" and not c.get("source"):
            errs.append("%s 资料明确档须写 source 出处" % tag)
    btn = d.get("button") or ""
    if not (1 <= len(btn) <= 12):
        errs.append("01 button 反应点须为 1–12 字")
    return errs


def gate_02(d):
    errs = []
    if d.get("motive") not in MOTIVES:
        errs.append("02 motive 须取 %s 之一" % "/".join(MOTIVES))
    if d.get("resistance") not in RESISTANCES:
        errs.append("02 resistance 须取 %s 之一" % "/".join(RESISTANCES))
    sps = d.get("selling_points") or []
    if not sps:
        errs.append("02 缺 selling_points 卖点证据链")
    for i, s in enumerate(sps):
        tag = "02 selling_points[%d]" % i
        errs += _keys_missing(s, ("point", "evidence_type", "evidence"), tag)
        if s.get("evidence_type") not in EVIDENCE_TYPES:
            errs.append("%s evidence_type 须取 %s 之一" % (tag, "/".join(EVIDENCE_TYPES)))
    errs += _keys_missing(d, ("creative_form", "delivery_form"), "02")
    errs += _keys_missing(d.get("spec") or {}, ("orientation", "duration", "placement"), "02 spec")
    return errs


def gate_03(d):
    errs = []
    dirs = d.get("directions") or []
    if not (2 <= len(dirs) <= 3):
        errs.append("03 directions 须为 2–3 个")
    for i, x in enumerate(dirs):
        tag = "03 directions[%d]" % i
        errs += _keys_missing(x, ("name", "territory", "mechanism"), tag)
        errs += _keys_missing(x.get("axes") or {}, AXES, tag + " axes")
        scores = x.get("scores") or {}
        errs += _keys_missing(scores, SCORES, tag + " scores")
        for k in SCORES:
            v = scores.get(k)
            if v is not None and (not isinstance(v, int) or not (1 <= v <= 5)):
                errs.append("%s scores.%s 须为 1–5 整数" % (tag, k))
        if x.get("exclusivity") not in EXCLUSIVITIES:
            errs.append("%s exclusivity 须取 %s 之一" % (tag, "/".join(EXCLUSIVITIES)))
    for i in range(len(dirs)):
        for j in range(i + 1, len(dirs)):
            a = (dirs[i].get("axes") or {})
            b = (dirs[j].get("axes") or {})
            same = sum(1 for k in AXES if a.get(k) and a.get(k) == b.get(k))
            if same > 3:
                errs.append("03 directions[%d] 与 directions[%d] 相同轴 %d 条，须至少三轴不同" % (i, j, same))
    return errs


def gate_04(d):
    errs = []
    dirs = d.get("directions") or []
    props = d.get("proposals") or []
    if len(props) != len(dirs):
        errs.append("04 proposals 数量须与 directions 一致")
    for i, p in enumerate(props):
        tag = "04 proposals[%d]" % i
        errs += _keys_missing(p.get("three_questions") or {}, ("怎么拍", "怎么植入", "怎么演绎"), tag + " three_questions")
        errs += _keys_missing(p, ("name", "hook_type", "framework", "emotion_arc", "strongest_frame", "placement"), tag)
    errs += _keys_missing(d.get("desktop_check") or {}, ("静音看画面与屏幕文字", "只听音轨", "对照主张档位"), "04 desktop_check")
    if d.get("confirmed") is not True:
        errs.append("04 confirmed 须为用户确认后的 true")
    names = [x.get("name") for x in dirs]
    if d.get("selected_direction") not in names:
        errs.append("04 selected_direction 须命中已列方向")
    if d.get("selected_pipeline") not in PIPELINES:
        errs.append("04 selected_pipeline 须取 %s 之一" % "/".join(PIPELINES))
    if d.get("requested_pipeline") and d.get("selected_pipeline") != d["requested_pipeline"]:
        errs.append("04 selected_pipeline 须与 init 锁定产线 %s 一致" % d["requested_pipeline"])
    errs += _keys_missing(d.get("locked_spec") or {}, ("orientation", "duration", "placement"), "04 locked_spec")
    want_n = d.get("requested_narrative")
    got_n = (d.get("locked_spec") or {}).get("narrative")
    if want_n and got_n and got_n != want_n:
        errs.append("04 locked_spec.narrative 须与 init 锁定叙事模式 %s 一致" % want_n)
    import creative_launch as cl
    want_e = d.get("requested_expression")
    got_e = (d.get("locked_spec") or {}).get("expression")
    if want_e and got_e and got_e != want_e:
        errs.append("04 locked_spec.expression 须与 init 锁定表达方式 %s 一致" % want_e)
    if got_e == "外置语音" and d.get("selected_pipeline") not in cl.EXPRESSION_READY:
        errs.append("04 外置语音（解说/配音）尚未接入 %s 任务链，当前仅广告片与短剧支持" % d.get("selected_pipeline"))
    if got_e in cl.NARRATIVE_BY_EXPRESSION and got_n and got_n != cl.NARRATIVE_BY_EXPRESSION[got_e]:
        errs.append("04 locked_spec.narrative 须与表达方式 %s 对应 %s" % (
            got_e, cl.NARRATIVE_BY_EXPRESSION[got_e]))
    return errs


def gate_05(d):
    errs = []
    arc = d.get("story_arc") or {}
    errs += _keys_missing(arc, ("目标", "动机", "障碍", "转折", "收束"), "05 story_arc")
    shots = d.get("shot_list") or []
    if not shots:
        errs.append("05 缺 shot_list 镜号表")
    for i, s in enumerate(shots):
        tag = "05 shot_list[%d]" % i
        errs += _keys_missing(s, ("seq", "duration", "beat", "task", "link"), tag)
        dur = s.get("duration")
        if isinstance(dur, (int, float)) and dur > 15:
            errs.append("%s duration 须 ≤15 秒" % tag)
        if s.get("link") and s.get("link") not in LINKS:
            errs.append("%s link 须取 %s 之一" % (tag, "/".join(LINKS)))
    total = sum(s.get("duration", 0) for s in shots if isinstance(s.get("duration"), (int, float)))
    m = re.search(r"(\d+(?:\.\d+)?)", str(d.get("locked_spec", {}).get("duration", "")))
    if m and abs(total - float(m.group(1))) > 0.01:
        errs.append("05 逐镜秒数合计 %s 须与 locked_spec.duration %s 一致" % (total, m.group(1)))
    if d.get("shot_progression") not in PROGRESSIONS:
        errs.append("05 shot_progression 须取 %s 之一" % "/".join(PROGRESSIONS))
    errs += _keys_missing(d.get("shootability") or {},
                          ("可拍动词", "具象实物", "光影具体值", "逐镜秒数合计"), "05 shootability")
    ho = d.get("handoff") or {}
    errs += _keys_missing(ho, ("pipeline", "entry", "constraints", "acceptance", "handoffs"), "05 handoff")
    if ho.get("pipeline") and ho.get("pipeline") != d.get("selected_pipeline"):
        errs.append("05 handoff.pipeline 须与 selected_pipeline 一致")
    if d.get("requested_pipeline") and ho.get("pipeline") and ho["pipeline"] != d["requested_pipeline"]:
        errs.append("05 handoff.pipeline 须与 init 锁定产线 %s 一致" % d["requested_pipeline"])
    for p in ho.get("handoffs") or []:
        if os.path.basename(p) in (PLAN_FILE, HANDOFF_FILE):
            continue
        if not os.path.isabs(p):
            p = os.path.join(os.path.abspath(os.path.dirname(_data_path(d.get("_project", ".")))), p)
        if not os.path.exists(p):
            errs.append("05 handoff.handoffs 路径不存在：%s" % p)
    return errs


GATES = {"01": gate_01, "02": gate_02, "03": gate_03, "04": gate_04, "05": gate_05}


def run_gates(project, step):
    d = _load(project)
    d["_project"] = os.path.abspath(project)
    merged = dict(d)
    for s in STEPS:
        merged.update(d.get("steps", {}).get(s) or {})
    merged["_project"] = os.path.abspath(project)
    if step == "all":
        errs = []
        for s in STEPS:
            errs += GATES[s](merged)
        return errs
    return GATES[step](merged)


def cmd_init(args):
    project = os.path.abspath(args.project)
    if os.path.isdir(project) and os.path.isfile(_data_path(project)):
        print("FAIL %s 已初始化" % project, file=sys.stderr)
        return 1
    import creative_launch as cl
    requested = ""
    narrative = ""
    expression = (args.expression or "").strip()
    if args.pipeline:
        requested = cl.resolve_pipeline(args.pipeline, strict=True)
        if not requested:
            return _fail(["--pipeline 未识别：%s" % args.pipeline])
        if requested == "fxai-ad-video":
            narrative = cl.resolve_narrative(args.pipeline)
        if not expression:
            expression = cl.resolve_expression(args.pipeline)
    if not expression:
        expression = cl.DEFAULT_EXPRESSION
    if expression and expression not in cl.EXPRESSION_MODES:
        return _fail(["--expression 须取 %s" % "/".join(cl.EXPRESSION_MODES)])
    if expression and narrative and cl.NARRATIVE_BY_EXPRESSION.get(expression) != narrative:
        return _fail(["--expression 与 --pipeline 叙事模式冲突：%s / %s" % (expression, narrative)])
    if expression == "外置语音" and requested and requested not in cl.EXPRESSION_READY:
        return _fail(["表达方式「外置语音」（解说/配音）尚未接入 %s 任务链，当前仅广告片与短剧支持" % requested])
    if not os.path.isdir(project):
        os.makedirs(project)
    brief_path = os.path.join(project, "需求.md")
    if not os.path.isfile(brief_path):
        with io.open(brief_path, "w", encoding="utf-8", newline="\n") as f:
            f.write("# 原始需求\n\n%s\n" % args.brief)
    data = {"project": args.project, "brief": args.brief, "steps": {}}
    if requested:
        data["requested_pipeline"] = requested
    if narrative:
        data["requested_narrative"] = narrative
    if expression:
        data["requested_expression"] = expression
    _write(_data_path(project), data)
    if os.path.isfile(PROJECT_SCRIPT):
        import subprocess
        subprocess.call([sys.executable, PROJECT_SCRIPT, "init", project,
                         "--title", args.title or args.project,
                         "--category", args.category, "--skill", "fxai-creative-dev"])
    print("已初始化创意开发项目：" + project)
    if requested:
        print("已锁定目标产线：%s（03 步在该产线内发散；确认后自动接续其任务链）" % requested)
        if expression:
            print("已锁定表达方式：%s" % expression)
        if narrative:
            print("已锁定广告叙事模式：%s" % narrative)
    else:
        print("未指定形态：04 步比稿定产线，未涵盖时默认进短剧任务链")
    print("下一步：python load_creative_spec.py --stamp %s && python load_creative_spec.py 01" % project)
    return 0


def cmd_step(args):
    project = os.path.abspath(args.project)
    step = args.step
    d = _load(project)
    if step not in STEPS:
        print("FAIL 步骤须取 %s" % "/".join(STEPS), file=sys.stderr)
        return 1
    idx = STEPS.index(step)
    if idx > 0:
        prev = run_gates(project, STEPS[idx - 1])
        if prev:
            return _fail(prev)
    payload = args.data
    if os.path.isfile(payload):
        with io.open(payload, encoding="utf-8") as f:
            payload = f.read()
    try:
        new = json.loads(payload)
    except ValueError as exc:
        print("FAIL --data 须为 JSON：%s" % exc, file=sys.stderr)
        return 1
    merged = dict(d)
    for s in STEPS:
        merged.update(d.get("steps", {}).get(s) or {})
    merged.update(new)
    merged["_project"] = project
    errs = GATES[step](merged)
    if errs:
        return _fail(errs)
    d["steps"][step] = new
    _write(_data_path(project), d)
    print("PASS 步骤 %s 门禁通过" % step)
    if idx + 1 < len(STEPS):
        nxt = STEPS[idx + 1]
        print("下一步：python load_creative_spec.py %s" % nxt)
    else:
        print("下一步：python creative_entry.py render %s" % project)
    return 0


def cmd_gate(args):
    project = os.path.abspath(args.project)
    errs = run_gates(project, args.step)
    if errs:
        return _fail(errs)
    print("PASS 门禁 %s" % args.step)
    return 0


def _md_table(headers, rows):
    lines = ["| " + " | ".join(headers) + " |",
             "|" + "|".join(["---"] * len(headers)) + "|"]
    for r in rows:
        lines.append("| " + " | ".join(str(x).replace("|", "/").replace("\n", " ") for x in r) + " |")
    return "\n".join(lines)


def cmd_render(args):
    project = os.path.abspath(args.project)
    errs = run_gates(project, "all")
    if errs:
        return _fail(errs)
    d = _load(project)
    s1, s2, s3, s4, s5 = (d["steps"][k] for k in STEPS)
    plan = ["# 创意方案包 · %s" % d.get("project", ""), "",
            "## 原始需求", d.get("brief", ""), "",
            "## 01 素材盘点与命题", "",
            "### 素材编号", _md_table(["编号", "类型", "可见事实"],
                                   [(a["id"], a["type"], a["facts"]) for a in s1["assets"]]), "",
            "### 世界观基准", _md_table(["项", "内容"], [(k, s1["worldview"][k]) for k in WORLDVIEW_KEYS]), "",
            "### 主张档位", _md_table(["主张", "档位", "出处"],
                                   [(c["claim"], c["tier"], c.get("source", "")) for c in s1["claims"]]), "",
            "唯一反应点：%s" % s1["button"], "",
            "## 02 策略定位", "",
            "主线动机：%s；主要阻力：%s；创意形态：%s；交付形态：%s" % (
                s2["motive"], s2["resistance"], s2["creative_form"], s2["delivery_form"]), "",
            "规格：%s / %s / %s" % (s2["spec"]["orientation"], s2["spec"]["duration"], s2["spec"]["placement"]), "",
            "### 卖点证据链", _md_table(["卖点", "证据类型", "证据"],
                                    [(x["point"], x["evidence_type"], x["evidence"]) for x in s2["selling_points"]]), "",
            "## 03 候选方向", "",
            _md_table(["方向", "领地", "机制", "六维总分", "专属性"],
                      [(x["name"], x["territory"], x["mechanism"],
                        sum(x["scores"].values()), x["exclusivity"]) for x in s3["directions"]]), "",
            "## 04 锁定提案", "",
            "选定方向：%s；目标产线：%s" % (s4["selected_direction"], s4["selected_pipeline"]), "",
            "钩子类型：%s；结构框架：%s" % (
                next(p["hook_type"] for p in s4["proposals"] if p["name"] == s4["selected_direction"]),
                next(p["framework"] for p in s4["proposals"] if p["name"] == s4["selected_direction"])), "",
            "## 05 故事弧与镜号", "",
            "故事弧：%s" % " → ".join(s5["story_arc"][k] for k in ("目标", "动机", "障碍", "转折", "收束")), "",
            "镜头递进策略：%s" % s5["shot_progression"], "",
            _md_table(["SEQ#", "时长", "节拍", "叙事任务", "衔接对"],
                      [(x["seq"], x["duration"], x["beat"], x["task"], x["link"]) for x in s5["shot_list"]]), "",
            "可执行交接物：见 %s" % HANDOFF_FILE, ""]
    plan_path = os.path.join(project, PLAN_FILE)
    with io.open(plan_path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(plan))
    ho = s5["handoff"]
    handoff = ["# 产线派单卡 · %s" % d.get("project", ""), "",
               "目标产线：%s" % ho["pipeline"], "",
               "链首入口：%s" % ho["entry"], "",
               "创意方案包：%s" % plan_path, "",
               "交接物：", ""]
    handoff += ["- %s" % p for p in ho["handoffs"]]
    def _items(v):
        if isinstance(v, str):
            return [x.strip() for x in re.split(r"[；;\n]", v) if x.strip()]
        return list(v or [])

    handoff += ["", "硬约束：", ""]
    handoff += ["- %s" % c for c in _items(ho["constraints"])]
    handoff += ["", "验收点：", ""]
    handoff += ["- %s" % a for a in _items(ho["acceptance"])]
    handoff += [""]
    handoff_path = os.path.join(project, HANDOFF_FILE)
    with io.open(handoff_path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(handoff))
    if os.path.isfile(PROJECT_SCRIPT):
        import subprocess
        subprocess.call([sys.executable, PROJECT_SCRIPT, "deliver", project, "--script", PLAN_FILE])
    print("PASS 已生成：" + plan_path)
    print("PASS 已生成：" + handoff_path)
    print("下一步（自动接续下游任务链）：python creative_entry.py launch %s" % project)
    return 0


def cmd_status(args):
    project = os.path.abspath(args.project)
    d = _load(project)
    print("项目：%s" % d.get("project", ""))
    print("原始需求：%s" % d.get("brief", ""))
    for s in STEPS:
        errs = run_gates(project, s)
        print("%s  %s  %s" % (s, "PASS" if not errs else "PENDING", "；".join(errs[:2])))
    return 0


def main():
    p = argparse.ArgumentParser(description="创意开发层入口与门禁")
    sub = p.add_subparsers(dest="cmd")
    pi = sub.add_parser("init")
    pi.add_argument("project")
    pi.add_argument("--brief", required=True)
    pi.add_argument("--pipeline", default="", help="用户指定的形态或产线，如 广告短片 / 情景剧 / 短剧 / 剧情MV / 演唱式MV")
    pi.add_argument("--expression", default="", help="表达方式：默认内置台词（人物镜内对白）/ 内置解说（画外旁白，模型出声）/ 外置语音（仅用户明确要求外置配音时）")
    pi.add_argument("--title")
    pi.add_argument("--category", default="other")
    ps = sub.add_parser("step")
    ps.add_argument("project")
    ps.add_argument("step", choices=STEPS)
    ps.add_argument("--data", required=True)
    pg = sub.add_parser("gate")
    pg.add_argument("project")
    pg.add_argument("step", choices=STEPS + ("all",))
    pr = sub.add_parser("render")
    pr.add_argument("project")
    pl = sub.add_parser("launch")
    pl.add_argument("project")
    pl.add_argument("--pipeline", default="", help="校验预期产线或形态")
    pl.add_argument("--song", default="", help="MV 建链所需歌名")
    pl.add_argument("--cast", default="", help="MV 建链现成套系 key")
    pl.add_argument("--avatars", action="store_true", help="MV 建链走头像重生路线")
    pl.add_argument("--narrative", default="", help="广告叙事模式：剧情式 / 解说式")
    pl.add_argument("--expression", default="", help="表达方式：默认内置台词 / 内置解说 / 外置语音（仅用户明确要求时）")
    pl.add_argument("--dry-run", action="store_true", help="只打印接续计划")
    pst = sub.add_parser("status")
    pst.add_argument("project")
    a = p.parse_args()
    if a.cmd == "init":
        return cmd_init(a)
    if a.cmd == "step":
        return cmd_step(a)
    if a.cmd == "gate":
        return cmd_gate(a)
    if a.cmd == "render":
        return cmd_render(a)
    if a.cmd == "launch":
        import creative_launch as cl
        return cl.cmd_launch(a)
    if a.cmd == "status":
        return cmd_status(a)
    p.print_help()
    return 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
