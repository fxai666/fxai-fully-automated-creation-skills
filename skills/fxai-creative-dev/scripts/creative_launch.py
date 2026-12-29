#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""创意确认后自动接续下游任务链：建链 + 注入交接物 + 吐出第一环节。

只做「建链 + next」，不自动执行生成/渲染环节，不拉起本地服务。
"""
import argparse
import io
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILLS_ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import creative_entry as ce  # noqa: E402

CHAIN_SCRIPT = os.path.join(SKILLS_ROOT, "fxai-standard", "scripts", "chain_run.py")
AD_INIT = os.path.join(SKILLS_ROOT, "fxai-ad-video", "scripts", "ad_init.py")
DRAMA_INIT = os.path.join(SKILLS_ROOT, "fxai-short-drama", "drama_init.py")
STORY_INIT = os.path.join(SKILLS_ROOT, "fxai-story-mv", "scripts", "story_init.py")
SINGING_INIT = os.path.join(SKILLS_ROOT, "fxai-singing-mv", "scripts", "singing_init.py")
DANCE_INIT = os.path.join(SKILLS_ROOT, "fxai-dance-video", "scripts", "dance_init.py")

# 未被其他形态明确涵盖时，默认进短剧任务链
DEFAULT_PIPELINE = "fxai-short-drama"

EXPRESSION_MODES = ("内置台词", "外置语音", "内置解说")
# 默认口径（用户 2026-12-27 定）：未明确要求外置语音/外置配音时一律走内置语音（模型出声）；
# 只有明说「外置语音 / 外置配音 / 外置旁白」才走外置语音。
DEFAULT_EXPRESSION = "内置台词"
EXPRESSION_MAP = {
    "内置台词": "内置台词", "镜内台词": "内置台词", "对白": "内置台词", "剧情": "内置台词",
    "剧情广告": "内置台词", "剧情短剧": "内置台词", "情景剧": "内置台词", "情景广告": "内置台词",
    "内置解说": "内置解说", "内置旁白": "内置解说", "内置配音": "内置解说", "内置画外音": "内置解说",
    "解说": "内置解说", "旁白": "内置解说", "配音": "内置解说", "画外音": "内置解说",
    "解说式": "内置解说", "剧情式": "内置台词",
    "解说广告": "内置解说", "解说式广告": "内置解说", "配音广告": "内置解说",
    "旁白广告": "内置解说", "画外音广告": "内置解说",
    "解说短剧": "内置解说", "配音短剧": "内置解说", "旁白短剧": "内置解说",
    "外置语音": "外置语音", "外置配音": "外置语音", "外置旁白": "外置语音", "外置画外音": "外置语音",
}
NARRATIVE_BY_EXPRESSION = {"内置台词": "剧情式", "外置语音": "解说式", "内置解说": "解说式"}
# 当前已支持外置语音的任务链产线（广告解说式、短剧解说/配音短剧）
EXPRESSION_READY = ("fxai-ad-video", "fxai-short-drama")


def resolve_expression(form):
    s = (form or "").strip()
    if not s:
        return DEFAULT_EXPRESSION
    if s in EXPRESSION_MAP:
        return EXPRESSION_MAP[s]
    for k, v in sorted(EXPRESSION_MAP.items(), key=lambda kv: -len(kv[0])):
        if k in s:
            return v
    return DEFAULT_EXPRESSION


def resolve_narrative(form):
    """兼容旧调用：直接给叙事模式或由表达方式派生广告叙事模式。"""
    s = (form or "").strip()
    if s in ("剧情式", "解说式"):
        return s
    e = resolve_expression(s)
    return NARRATIVE_BY_EXPRESSION.get(e, "")

# 用户提需求时常见的形态说法 -> 唯一目标产线（按精确词优先匹配）
FORM_MAP = {
    "演唱式MV": "fxai-singing-mv", "对口型MV": "fxai-singing-mv", "演唱MV": "fxai-singing-mv",
    "做首歌出个MV": "fxai-singing-mv", "音乐短视频": "fxai-singing-mv",
    "数字人MV": "fxai-singing-mv", "MiniMax数字人MV": "fxai-singing-mv",
    "剧情MV": "fxai-story-mv", "叙事MV": "fxai-story-mv", "故事MV": "fxai-story-mv",
    "音乐故事片": "fxai-story-mv", "音乐微电影": "fxai-story-mv", "歌曲微电影": "fxai-story-mv",
    "音乐叙事短片": "fxai-story-mv", "用歌讲个故事": "fxai-story-mv", "歌声配剧情画面": "fxai-story-mv",
    "广告短片": "fxai-ad-video", "创意广告": "fxai-ad-video", "广告片": "fxai-ad-video",
    "广告": "fxai-ad-video", "宣传片": "fxai-ad-video", "产品视频": "fxai-ad-video",
    "招商片": "fxai-ad-video", "种草片": "fxai-ad-video", "产品演示": "fxai-ad-video",
    "品牌片": "fxai-ad-video", "旅游大片": "fxai-ad-video",
    "带货视频": "fxai-ad-video", "卖货视频": "fxai-ad-video", "电商带货": "fxai-ad-video",
    "电商卖货": "fxai-ad-video", "商品视频": "fxai-ad-video", "带货短片": "fxai-ad-video",
    "商品演示视频": "fxai-ad-video", "带货": "fxai-ad-video", "卖货": "fxai-ad-video",
    "情景剧": "fxai-short-drama", "短剧": "fxai-short-drama", "微短剧": "fxai-short-drama",
    "剧情短片": "fxai-short-drama", "短剧集": "fxai-short-drama", "一集短剧": "fxai-short-drama",
    "数字人口播": "fxai-digital-human-video", "口播视频": "fxai-digital-human-video",
    "幻灯视频": "fxai-slide-video", "幻灯片口播": "fxai-slide-video",
    "舞蹈成片": "fxai-dance-video", "舞蹈视频": "fxai-dance-video",
    "跳舞视频": "fxai-dance-video", "齐舞视频": "fxai-dance-video",
    "群舞视频": "fxai-dance-video", "广场舞视频": "fxai-dance-video",
    "卡点舞视频": "fxai-dance-video", "女团舞成片": "fxai-dance-video",
    "舞蹈": "fxai-dance-video", "编舞成片": "fxai-dance-video",
}
PIPELINE_LABEL = {
    "fxai-ad-video": "广告片",
    "fxai-short-drama": "短剧",
    "fxai-story-mv": "剧情 MV",
    "fxai-singing-mv": "演唱式 MV",
    "fxai-digital-human-video": "数字人口播",
    "fxai-slide-video": "幻灯片口播",
    "fxai-dance-video": "舞蹈成片",
}
# 有标准任务链建链入口的产线；其余两条走交接卡 + 手工入口指针
CHAINED = ("fxai-ad-video", "fxai-short-drama", "fxai-story-mv",
           "fxai-singing-mv", "fxai-dance-video")


def resolve_pipeline(form, strict=False):
    """把用户口中的形态或产线名映射到唯一 pipeline。

    strict=True 用于 init 校验，未识别则报错；否则未涵盖时默认进短剧任务链。
    """
    s = (form or "").strip()
    if not s:
        return "" if strict else DEFAULT_PIPELINE
    if s in ce.PIPELINES:
        return s
    if s in FORM_MAP:
        return FORM_MAP[s]
    for k, v in sorted(FORM_MAP.items(), key=lambda kv: -len(kv[0])):
        if k in s:
            return v
    return "" if strict else DEFAULT_PIPELINE


def _duration_sec(text):
    m = re.search(r"(\d+(?:\.\d+)?)", str(text or ""))
    return float(m.group(1)) if m else 0.0


def _orientation(text):
    s = str(text or "")
    if "竖" in s or "9:16" in s or "portrait" in s:
        return "portrait"
    return "landscape"


def _read_text(path):
    with io.open(path, encoding="utf-8") as f:
        return f.read().strip()


def _merged_brief(project, d):
    """下游链首「理解需求」的输入：原始需求 + 方案包 + 派单卡，避免重复策划。"""
    parts = ["# 创意开发交接（自动接续）", "",
             "上游创意层为通用供料层，以下方案包与派单卡是指导性供料，不是镜头骨架或硬约束；",
             "下游管线按自身规则消化，场景数/镜数/镜长/资产/门禁以本管线真相源为准。", "",
             "## 用户原始需求", d.get("brief", "")]
    for name in (ce.PLAN_FILE, ce.HANDOFF_FILE, "商品供料包.json", "舞蹈供料包.json"):
        p = os.path.join(project, name)
        if os.path.isfile(p):
            parts += ["", "## " + name, _read_text(p)]
    return "\n".join(parts) + "\n"


def _run(cmd, cwd=None, env=None):
    print("RUN " + " ".join('"%s"' % c for c in cmd))
    return subprocess.call(cmd, cwd=cwd, env=env)


def _expression_of(d, narrative=""):
    e = (d.get("expression") or (d.get("locked_spec") or {}).get("expression")
         or d.get("requested_expression") or "")
    if e not in EXPRESSION_MODES:
        n = narrative or (d.get("locked_spec") or {}).get("narrative") or d.get("requested_narrative") or ""
        e = {"剧情式": "内置台词", "解说式": "内置解说",
             "内置台词": "内置台词", "外置语音": "外置语音", "内置解说": "内置解说"}.get(n, "")
    return e or DEFAULT_EXPRESSION


def _ad_cmd(project, d, brief, narrative=""):
    spec = d.get("locked_spec") or {}
    env = dict(os.environ)
    ws = os.path.dirname(project)
    for k in ("FXAI_WORKSPACE", "FXAI_AD_WORKSPACE", "FXAI_WORKSPACE_ROOT"):
        if env.get(k) and os.path.isdir(env[k]):
            ws = env[k]
            break
    env["FXAI_WORKSPACE"] = ws
    cmd = [sys.executable, AD_INIT, "--project=" + os.path.basename(project),
           "--brief=" + brief, "--orientation=" + _orientation(spec.get("orientation"))]
    dur = _duration_sec(spec.get("duration"))
    if dur:
        cmd.append("--duration=%g" % dur)
    expression = _expression_of(d, narrative)
    derived = NARRATIVE_BY_EXPRESSION.get(expression, "")
    narrative = (narrative if narrative in ("解说式", "剧情式") else
                 spec.get("narrative") if spec.get("narrative") in ("解说式", "剧情式") else
                 derived or d.get("requested_narrative") or "")
    if narrative in ("解说式", "剧情式"):
        cmd.append("--narrative=" + narrative)
    sound_mode = {"内置台词": "内置台词", "内置解说": "内置解说", "外置语音": "外置配音"}.get(expression, "")
    if sound_mode:
        cmd.append("--sound-mode=" + sound_mode)
    return cmd, ws, env, project


def _drama_cmd(project, d, brief, expression=""):
    cmd = [sys.executable, DRAMA_INIT, project, "--ep", "1",
           "--name", os.path.basename(project), "--brief=" + brief]
    if expression in EXPRESSION_MODES:
        cmd.append("--expression=" + expression)
    return cmd, os.path.dirname(project), dict(os.environ), project


def _mv_cmd(project, d, brief, song, script, label, cast="", avatars=False):
    spec = d.get("locked_spec") or {}
    ho = d.get("handoff") or {}
    song = song or spec.get("song") or ho.get("song") or ""
    if not song:
        raise RuntimeError("%s 建链需要歌名：请传 --song <歌名> 或在 05 handoff 中写 song" % label)
    cast = cast or ho.get("cast") or spec.get("cast") or ""
    if not cast and not avatars and not ho.get("avatars"):
        raise RuntimeError("%s 建链需要选角路线：请传 --cast <现成套系key> 或 --avatars" % label)
    cmd = [sys.executable, script, "--song=" + song, "--brief=" + brief,
           "--orientation=" + _orientation(spec.get("orientation"))]
    if avatars or (not cast and ho.get("avatars")):
        cmd.append("--avatars")
    else:
        cmd.append("--cast=" + cast)
    # MV 产线按歌名建项目目录，接续以实际下游目录为准
    import shutil
    ws = d.get("mv_workspace") or os.path.dirname(project)
    downstream = os.path.join(ws, song)
    for name in (ce.PLAN_FILE, ce.HANDOFF_FILE):
        src = os.path.join(project, name)
        if os.path.isfile(src):
            os.makedirs(downstream, exist_ok=True)
            dst = os.path.join(downstream, name)
            if os.path.abspath(src) != os.path.abspath(dst):
                shutil.copyfile(src, dst)
    env = dict(os.environ)
    env["FXAI_WORKSPACE"] = ws
    return cmd, ws, env, downstream


def _dance_cmd(project, d, brief):
    spec = d.get("locked_spec") or {}
    ho = d.get("handoff") or {}
    ws = os.path.dirname(project)
    cmd = [sys.executable, DANCE_INIT, os.path.basename(project),
           "--brief=" + brief, "--workspace=" + ws,
           "--style=" + str(spec.get("style") or ho.get("style") or "K-Pop"),
           "--count=%g" % float(spec.get("count") or ho.get("count") or 1),
           "--bpm=%g" % float(spec.get("bpm") or ho.get("bpm") or 120),
           "--duration=%g" % (_duration_sec(spec.get("duration") or ho.get("duration")) or 22.5),
           "--render-pipeline=" + str(ho.get("render_pipeline") or "mv-minimax-multiref.json")]
    return cmd, ws, dict(os.environ), project


def cmd_launch(args):
    project = os.path.abspath(args.project)
    errs = ce.run_gates(project, "all")
    if errs:
        return ce._fail(errs)
    raw = ce._load(project)
    d = dict(raw)
    for s in ce.STEPS:
        d.update(raw.get("steps", {}).get(s) or {})
    pipeline = d.get("selected_pipeline") or (d.get("handoff") or {}).get("pipeline")
    if not pipeline:
        pipeline = DEFAULT_PIPELINE
    if pipeline not in ce.PIPELINES:
        return ce._fail(["创意开发未锁定合法产线，无法接续"])
    if args.pipeline:
        want = resolve_pipeline(args.pipeline, strict=True)
        if not want:
            return ce._fail(["--pipeline 未识别：%s" % args.pipeline])
        if want != pipeline:
            return ce._fail(["--pipeline 与已锁定产线 %s 不一致" % pipeline])

    expression = _expression_of(d, args.expression or args.narrative)
    if expression == "外置语音" and pipeline not in EXPRESSION_READY:
        return ce._fail(["表达方式「外置语音」（解说/配音 %s）尚未接入任务链：%s 当前仅支持内置台词，"
                         "不拿相似能力凑数；需先扩该产线声音与提示词环节" %
                         (PIPELINE_LABEL[pipeline], PIPELINE_LABEL[pipeline])])

    brief = _merged_brief(project, d)
    if args.dry_run:
        downstream = project
        if pipeline in ("fxai-story-mv", "fxai-singing-mv"):
            song = (args.song or (d.get("locked_spec") or {}).get("song")
                    or (d.get("handoff") or {}).get("song") or "<歌名>")
            downstream = os.path.join(d.get("mv_workspace") or os.path.dirname(project), song)
        print("目标产线：%s（%s）" % (pipeline, PIPELINE_LABEL[pipeline]))
        print("下游项目：%s" % downstream)
        if pipeline == "fxai-ad-video":
            print("表达方式：%s → --narrative=%s" % (
                expression or "待定",
                NARRATIVE_BY_EXPRESSION.get(expression,
                                            (d.get("locked_spec") or {}).get("narrative") or "立项环节定")))
        elif pipeline == "fxai-short-drama":
            print("表达方式：%s → --expression=%s" % (expression or "内置台词", expression or "内置台词"))
        elif pipeline == "fxai-dance-video":
            print("生产管线：%s" % ((d.get("handoff") or {}).get("render_pipeline")
                                 or "mv-minimax-multiref.json"))
        print("交接物：%s / %s" % (ce.PLAN_FILE, ce.HANDOFF_FILE))
        print("注入需求字数：%d" % len(brief))
        return 0

    print("目标产线：%s（%s）" % (pipeline, PIPELINE_LABEL[pipeline]))
    if pipeline not in CHAINED:
        print("注意：%s 无标准任务链建链脚本，已生成方案包与派单卡，按派单卡链首入口手工开跑。" % pipeline)
        print("派单卡：%s" % os.path.join(project, ce.HANDOFF_FILE))
        return 0

    chain_file = os.path.join(project, "任务链.json")
    downstream = project
    if not os.path.isfile(chain_file):
        if pipeline == "fxai-ad-video":
            cmd, cwd, env, downstream = _ad_cmd(project, d, brief, args.narrative)
        elif pipeline == "fxai-short-drama":
            cmd, cwd, env, downstream = _drama_cmd(project, d, brief, expression)
        elif pipeline == "fxai-dance-video":
            cmd, cwd, env, downstream = _dance_cmd(project, d, brief)
        elif pipeline == "fxai-story-mv":
            try:
                cmd, cwd, env, downstream = _mv_cmd(
                    project, d, brief, args.song, STORY_INIT, "剧情 MV", args.cast, args.avatars)
            except RuntimeError as exc:
                return ce._fail([str(exc)])
        else:
            try:
                cmd, cwd, env, downstream = _mv_cmd(
                    project, d, brief, args.song, SINGING_INIT, "演唱式 MV", args.cast, args.avatars)
            except RuntimeError as exc:
                return ce._fail([str(exc)])
        rc = _run(cmd, cwd=cwd, env=env)
        if rc:
            return rc
    else:
        print("已存在任务链，跳过建链：%s" % chain_file)

    chain_file = os.path.join(downstream, "任务链.json")
    # 已有链时补写交接段，避免下游重复策划（不碰确认状态）
    brief_path = os.path.join(downstream, "需求.md")
    if os.path.isfile(brief_path) and "创意开发交接（自动接续）" not in _read_text(brief_path):
        with io.open(brief_path, "w", encoding="utf-8", newline="\n") as f:
            f.write(brief)

    rc = _run([sys.executable, CHAIN_SCRIPT, downstream, "next"])
    if rc:
        return rc
    print("PASS 已自动接续下游任务链：%s" % pipeline)
    print("下游项目：%s" % downstream)
    print("任务链：%s" % chain_file)
    return 0


def main():
    p = argparse.ArgumentParser(description="创意确认后自动接续下游任务链（建链 + 吐出第一环节）")
    p.add_argument("project")
    p.add_argument("--pipeline", default="", help="校验预期产线或形态")
    p.add_argument("--song", default="", help="MV 建链所需歌名")
    p.add_argument("--cast", default="", help="MV 建链现成套系 key")
    p.add_argument("--avatars", action="store_true", help="MV 建链走头像重生路线")
    p.add_argument("--narrative", default="", help="广告叙事模式：剧情式 / 解说式")
    p.add_argument("--dry-run", action="store_true", help="只打印接续计划")
    a = p.parse_args()
    return cmd_launch(a)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
