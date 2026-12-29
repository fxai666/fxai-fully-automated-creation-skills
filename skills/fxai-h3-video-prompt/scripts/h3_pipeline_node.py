#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""H3 转换通用管线节点 —— 所有视频生成管线共用的「流程节点壳」。

2026-12-24 用户定：H3 转换是任务链上的一个通用流程步骤，不是各技能各自挂的私有逻辑。
各管线（剧情 MV / 唱歌 MV / 广告 MV / 数字人口播 / 短剧 …）立项写任务链时，
直接引入本节点，只提供本管线不同的 `run`（生成方式）与产物名，其余全部由本节点统一：

    from h3_pipeline_node import node as h3_node
    tasks.append(h3_node(py=py, run=my_run, name="H3提示词转换",
                         profile="narrative", review_id="mv_prompt"))

节点自带三段强制闭环（chain_run.py 执行本节点时按序执行）：
  1) spec / feeds —— H3 写作与运镜规范、公共规范、供料资料，程序直读并落加载凭据；
  2) run          —— 各管线自己的 H3 提示词生成程序；
  3) gate         —— 本文件 `--gate`：规则全文加载 + 确定性门禁 + 模型复核验收，
                     任一不过即阻断本节点，不允许跳过直接进渲染。

规范与门禁唯一事实源：h3_format_gate.py::enforce_h3_conversion()、
model_review_gate.py::require_model_review()，本节点只做管线层封装，不另立规则。
"""
import argparse
import glob
import importlib.util
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)                        # fxai-h3-video-prompt
SKILLS = os.path.dirname(SKILL)                      # skills 根
STD = os.path.join(SKILLS, "fxai-standard", "scripts")
for p in (HERE, SKILL, STD):
    if p not in sys.path:
        sys.path.insert(0, p)

import h3_format_gate as GATE                        # noqa: E402
import h3_sound_mode as SM                           # noqa: E402
import video_chain_naming as NAMING                  # noqa: E402

# 供料注册表（与各管线 refresh_feeds 同一份真相源）
def _feeder():
    p = os.path.join(STD, "feeder_registry.py")
    s = importlib.util.spec_from_file_location("_h3_feeder_registry", p)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


def q(s):
    return '"%s"' % str(s).replace('"', '\\"')


# 各产线 H3 转换节点默认规范加载命令（程序直读，落加载凭据）
def default_spec(py=None):
    py = py or sys.executable
    P = q(py)
    h3 = q(os.path.join(SKILL, "load_h3_spec.py"))
    fs = q(os.path.join(STD, "load_film_spec.py"))
    return ["%s %s" % (P, h3), "%s %s 10" % (P, h3),
            "%s %s 16" % (P, fs), "%s %s 21" % (P, fs),
            "%s %s 22" % (P, fs), "%s %s 25" % (P, fs),
            "%s %s 26" % (P, fs), "%s %s 27" % (P, fs)]


def default_feeds():
    return _feeder().feeds_for("h3_prompt")


def default_run(py=None, sound_mode=None):
    """默认 H3 转换职责：公共转换端把上游分镜/素材转成六段式提示词。"""
    py = py or sys.executable
    cmd = "%s %s --apply ." % (q(py), q(os.path.join(HERE, "h3_prompt_operator.py")))
    if sound_mode:
        cmd += " --sound-mode %s" % q(SM.resolve(None, sound_mode))
    return cmd


def node(py=None, *, run=None, name=None, outputs=None, intermediates=None,
         profile="narrative", review_id=None, summary_action=None,
         sound_mode=None, role="提示词审核官", 生成角色="H3提示词工程师", 上报目标=None, **extra):
    """生成一条任务链 H3 转换节点字典：输入 → 转换(run) → 门禁验收(gate) 整节封装。

    各管线只引入本节点，按需覆盖 run / 产物名 / profile / review_id / sound_mode，
    门禁（规则加载 + 确定性门禁 + 模型复核）一律由本节点 gate 统一执行。
    `sound_mode` 是声音三模式唯一签名入口（内置台词 / 外置配音 / 内置解说），
    由本节点透传给转换 run 与 gate，各产线不再各自判断模式分流。
    """
    py = py or sys.executable
    mode = SM.resolve(None, sound_mode) if sound_mode else None
    run = run or default_run(py, mode)
    name = name or NAMING.standard("h3_prompt")["name"]
    rid = review_id or GATE.CONVERSION_REVIEW_ID.get(profile, "h3_prompt")
    gate = "%s %s --gate . --profile %s --review-id %s" % (
        q(py), q(os.path.join(HERE, "h3_pipeline_node.py")), profile, rid)
    if summary_action:
        gate += " --summary-action %s" % summary_action
    if mode:
        gate += " --sound-mode %s" % q(mode)
    row = {
        "id": NAMING.standard("h3_prompt")["id"],
        "name": name,
        "source": "generate",
        "run": run,
        "outputs": outputs or [NAMING.standard("h3_prompt")["artifact"]],
        "intermediates": intermediates or ["_h3_payload.json"],
        "spec": default_spec(py),
        "gate": gate,
        "feeds": default_feeds(),
        "role": role,
        "生成角色": 生成角色,
        "h3_profile": profile,
        "h3_review_id": rid,
    }
    if mode:
        row["h3_sound_mode"] = mode
    if 上报目标:
        row["上报目标"] = 上报目标
    row.update(extra)
    return row


# ---------------------------------------------------------------- 门禁执行体
def _six_file(project):
    """定位本节点最终落盘的六段式提示词文件（唯一入口，供门禁与模型复核共用）。"""
    idx = os.path.join(project, "文件索引.json")
    if os.path.isfile(idx):
        try:
            d = json.load(open(idx, encoding="utf-8"))
            for k, v in (d.get("映射") or d).items():
                if isinstance(v, str) and ("六段式提示词" in v or "运镜提示词" in v) and v.endswith(".md"):
                    p = os.path.join(project, v.replace("\\", "/"))
                    if os.path.isfile(p):
                        return p
        except (OSError, ValueError):
            pass
    hits = glob.glob(os.path.join(project, "*六段式提示词*.md")) \
        + glob.glob(os.path.join(project, "*运镜提示词*.md"))
    if hits:
        return sorted(hits)[0]
    raise FileNotFoundError("缺 H3 转换节点产物（六段式提示词.md / 运镜提示词.md）：%s" % project)


SIX_NAMES = ("主体定义", "摘要", "延续分析", "详细描述", "整体音效", "非叙事音乐")


def _extract_prompts(text):
    """从落盘文档提取六段式提示词单元（兼容 ### 分段导出文档 / 整块 text 代码块 / 纯正文）。"""
    text = text or ""
    # 结构 A：## 场景/镜头 N + ### 段名 + ```text 块（标准导出文档）
    parts = re.split(r"(?m)^##\s+", text)
    out = []
    for part in parts[1:]:
        segs = {}
        for name in SIX_NAMES:
            m = re.search(r"(?ms)^###\s+" + re.escape(name) + r"\s*\n\s*```text\s*\n(.*?)\n```", part)
            if m:
                segs[name] = m.group(1).strip()
        if len(segs) >= 5:
            out.append("\n".join(n + ":" + chr(10) + segs.get(n, "无") for n in SIX_NAMES))
    if out:
        return out
    # 结构 B：整块 ```text 内自带六段段名
    blocks = re.findall(r"```text\s*\n(.*?)\n```", text, re.S)
    if blocks:
        return [b.strip() for b in blocks if "主体定义:" in b or "subject_definitions:" in b]
    return [text.strip()] if ("主体定义:" in text or "subject_definitions:" in text) else []


def _payload_prompts(project):
    """优先从转换端内部产物读提示词真值与局部主体映射（与提交端同一口径）。"""
    p = os.path.join(project, "_h3_payload.json")
    if not os.path.isfile(p):
        return [], []
    try:
        d = json.load(open(p, encoding="utf-8"))
        rows = d.get("prompts") or []
        prompts = [{"prompt": str(r.get("prompt") or ""),
                    "images": r.get("images") or []} for r in rows]
        bindings = [{int(k): int(v) for k, v in (r.get("subject_map") or {}).items()}
                    for r in rows]
        return prompts, bindings
    except (OSError, ValueError):
        return [], []


def _audit_context(project):
    """复用公共转换端的资产登记派生映射，与转换门禁完全同口径。"""
    spec_path = os.path.join(project, "制作.json")
    spec = json.load(open(spec_path, encoding="utf-8")) if os.path.isfile(spec_path) else {}
    try:
        from h3_prompt_operator import subject_audit_context, _summary_action_of
        _, features, genders, idents, rets = subject_audit_context(project, spec)
        return {"signature_features": features, "gender_map": genders,
                "identity_map": idents, "retention_map": rets,
                "summary_action": _summary_action_of(project)}
    except Exception:
        return {}


def _segment_seconds(project, doc, prompts):
    """取每段独立时长：优先 制作.json.segments，其次六段式标题里的秒数；缺失则 fail-closed。"""
    p = os.path.join(project, "制作.json")
    if os.path.isfile(p):
        try:
            segs = json.load(open(p, encoding="utf-8")).get("segments") or []
            if isinstance(segs, list) and len(segs) == len(prompts):
                return [float(x) for x in segs]
        except (OSError, ValueError):
            pass
    secs = [float(x) for x in re.findall(r"(?m)^##\s*场景[一二三四五六七八九十百]+（(\d+(?:\.\d+)?)s）", doc)]
    if len(secs) == len(prompts):
        return secs
    return [0.0] * len(prompts)


def gate(project, profile="narrative", review_id=None, summary_action=None, sound_mode=None):
    """H3 转换节点门禁：规则全文 → 确定性门禁 → 模型复核验收。"""
    project = os.path.abspath(project)
    rules = GATE.load_conversion_rules()
    six = _six_file(project)
    doc = open(six, encoding="utf-8").read()
    bad_heads = [h for h in re.findall(r"^##\s+.+$", doc, re.M)
                 if not h.startswith("## 附：")
                 and not re.match(r"^##\s*场景[一二三四五六七八九十百]+（\d+(?:\.\d+)?s）$", h)]
    if bad_heads:
        raise RuntimeError("六段式标题未严格按共用格式（## 场景<中文数字>（<秒>s））：\n  - %s"
                           % "\n  - ".join(bad_heads[:10]))
    prompts, bindings = _payload_prompts(project)
    if not prompts:
        prompts = _extract_prompts(open(six, encoding="utf-8").read())
    if not prompts:
        raise RuntimeError("H3 转换节点产物 %s 中未找到六段式提示词" % six)
    rid = review_id or GATE.CONVERSION_REVIEW_ID.get(profile, "h3_prompt")
    kw = {"project": project, "review_id": rid, "inputs": [six], "profile": profile}
    kw.update(_audit_context(project))
    # 广告等多参考产线无 assets/主体登记/主体类别.json 时，按实际挂载参考图路径读人物清单特征，
    # 与 ad_h3_convert / 短剧同口径，避免「无登记 → 跳过固有特征校验」。
    try:
        import json as _json
        payload = _json.load(open(os.path.join(project, "_h3_payload.json"), encoding="utf-8"))
        imgs = (payload.get("prompts") or [{}])[0].get("images") or []
    except Exception:
        imgs = []
    if imgs:
        pctx = GATE._path_subject_ctx(project, imgs)
        for k in ("identity_map", "retention_map", "signature_features"):
            if pctx.get(k):
                kw[k] = pctx[k]
    # H3 全产线共用同一套转换门禁口径（不按广告/短剧/MV 分叉）
    kw.update(GATE.H3_COMMON_GATE)
    mode = SM.resolve(project, sound_mode)
    kw.update(SM.gate_kwargs(mode))
    if bindings and any(bindings):
        kw["subject_bindings"] = bindings
    if summary_action:
        kw["summary_action"] = summary_action
    kw["segment_seconds"] = _segment_seconds(project, doc, prompts)
    bad = GATE.enforce_h3_conversion(prompts, **kw)
    if bad:
        raise RuntimeError("H3 转换节点门禁未过（%d 项）：\n  - %s"
                           % (len(bad), "\n  - ".join(str(x) for x in bad[:30])))
    print("[H3 转换节点门禁] 规则指纹 %s ｜ 声音模式 %s ｜ %d 条提示词 ｜ 模型复核 %s ｜ 全过"
          % (rules["fingerprint"], mode, len(prompts), rid), flush=True)
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="H3 转换通用管线节点（封装规范加载 + 门禁 + 模型复核）")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--gate", action="store_true", help="执行本节点门禁（规则加载+确定性门禁+模型复核）")
    g.add_argument("--node", action="store_true", help="打印本节点默认任务链定义")
    ap.add_argument("project", nargs="?", default=".")
    ap.add_argument("--profile", default="narrative")
    ap.add_argument("--review-id", default=None)
    ap.add_argument("--summary-action", default=None)
    ap.add_argument("--sound-mode", default=None, help="声音模式签名：内置台词 / 外置配音 / 内置解说")
    a = ap.parse_args(argv)
    if a.gate:
        return gate(a.project, profile=a.profile, review_id=a.review_id,
                    summary_action=a.summary_action, sound_mode=a.sound_mode)
    print(json.dumps(node(profile=a.profile, review_id=a.review_id, sound_mode=a.sound_mode),
                     ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
