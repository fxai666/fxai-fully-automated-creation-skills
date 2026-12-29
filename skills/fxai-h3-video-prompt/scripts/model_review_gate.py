#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""模型复核门禁 —— 让「规则真正被模型读」，而不是把语义判断硬编码成正则。

设计（2026-12-22 用户定，2026-12-23 全管线统一）：
  门禁规则是自然语言写的、是给模型读的。语义部分（风格句是否可拍、景别是否框得住动作、
  台词是否干净、道具是否绑定、分镜/蓝图/脚本设计是否成立……）由模型读
  「规范全文 + 检查清单 + 本次输入」逐单元逐项判。
  程序只做三件确定性的事：
    1) prepare  打包规范全文 + 检查清单 + 输入单元 → 复核任务包（数据供给模型）；
    2) verify   校验模型结论是否覆盖「每单元 × 每项」、verdict 是否合法、有无 fail → 阻断；
    3) 规范或输入任一改动 → 指纹变化 → 旧结论作废，必须重新 prepare + 复核。

  全管线**只有一套 schema、一套任务包格式、一套结论格式、一套 prepare/verify**：
    · 差别只在「输入适配器」与「检查清单档位 profile」——
      短剧从 run_ep*.py 的 SHOTS 取每镜六段（profile=short_drama），
      其它产线按 --input 收集文件单元（profile=general）；
    · 落点统一：<项目>/.workbuddy/模型复核/<review_id>/任务包.json 与 复核结论.json。
  镜头数、项目名、文件名、规则词表一律不写死；程序不做任何语义判断。

结论文件格式（模型写复核结论.json）：
{
  "task_sha256": "<复核任务包 的 sha256，防串包>",
  "reviewer": "model",
  "units": {
    "u1": {"检查项id": {"verdict": "pass|fail|na", "reason": "..."}, ...},
    ...
  },
  "episode": {"跨单元检查项id": {"verdict": "pass|fail|na", "reason": "..."}, ...}
}
"""
import argparse
import hashlib
import importlib.util
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILLS = os.path.dirname(HERE)                       # fxai-h3-video-prompt
SPECS_DIR = os.path.join(HERE, "specs")
# 公共规范（fxai-standard）——规则的完整事实源在这里（19 册空间形体/只写动态、
# 21 册动作写细、23 册因果链、26 册御剑特效……）。复核任务包必须把它一起喂给模型，
# 否则模型只能凭检查项里的一句话摘要猜规则，出现「规则明明写了却没被遵守」。
FILM_SCRIPTS = os.path.normpath(os.path.join(os.path.dirname(SKILLS), "fxai-standard", "scripts"))
# 打斗规则库（fxai-combat-design）——仅当本次输入判定含交手镜时并入任务包。
COMBAT_SCRIPTS = os.path.normpath(os.path.join(os.path.dirname(SKILLS), "fxai-combat-design", "scripts"))
for p in (HERE, SPECS_DIR, SKILLS, FILM_SCRIPTS, COMBAT_SCRIPTS):
    if p not in sys.path:
        sys.path.insert(0, p)

import load_h3_spec as LHS
import model_review_spec_data as MRD
import film_spec_data as FSD
import load_film_spec as LFS
import std_spec_data as SSD
import load_std_spec as LSS
import combat_route as CR
import fight_scope as FS

# 内部证据产物落在 .workbuddy/模型复核/<review_id>/ 子目录（chain_stray 不判游离）。
DEFAULT_REVIEW_ID = {"short_drama": "prompt", "general": "general"}


def _resolve_review_id(project, review_id=None, profile=None):
    """review_id 未显式指定时，按项目已有证据自动定位（不写死路径分叉）。"""
    if review_id:
        return review_id
    base = os.path.join(project, ".workbuddy", "模型复核")
    if os.path.isfile(os.path.join(base, "prompt", "任务包.json")):
        return "prompt"
    if os.path.isdir(base):
        hits = [d for d in os.listdir(base)
                if os.path.isfile(os.path.join(base, d, "任务包.json"))]
        if len(hits) == 1:
            return hits[0]
    return DEFAULT_REVIEW_ID.get(profile or "general", "general")


def _review_dir(project, review_id=None, profile=None):
    rid = _resolve_review_id(project, review_id, profile)
    d = os.path.join(project, ".workbuddy", "模型复核", rid)
    if not os.path.isdir(d):
        os.makedirs(d, exist_ok=True)
    return d


def _task_path(project, review_id=None, profile=None):
    return os.path.join(_review_dir(project, review_id, profile), "任务包.json")


def _verdict_path(project, review_id=None, profile=None):
    return os.path.join(_review_dir(project, review_id, profile), "复核结论.json")


def _write_json(path, obj):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write("\n")


def _sha(obj):
    return hashlib.sha256(
        json.dumps(obj, ensure_ascii=False, sort_keys=True).encode("utf-8")
    ).hexdigest()


# 六段字段名（短剧输入适配器用）
SIX = ("主体定义", "摘要", "延续分析", "详细描述", "整体音效", "非叙事音乐")


# ---------------------------------------------------------------- 规范全文打包（唯一事实源）
def _need_combat(project, units=None):
    """与分镜/场景设计阶段同一套条件判断：含打斗镜才加载打斗规则库。

    优先用设计阶段已标注的结构化 is_fight（逐镜布尔，与 drama_pipeline /
    causal_chain_gate 同源）；无结构化标记时才回退项目级 fight_scope 词表判定。
    """
    flags = []
    for u in (units or []):
        st = u.get("structured") if isinstance(u, dict) else None
        if isinstance(st, dict) and isinstance(st.get("is_fight"), bool):
            flags.append(st["is_fight"])
    if flags:
        return any(flags)
    try:
        yes, _hits = FS.detect(project)
    except Exception:
        yes = True   # 判定器异常时保守加载，绝不因判定失败漏掉打斗规则
    return yes


def _spec_sections(project=None, include_combat=None):
    """加载「模型复核该读的全部规范」，返回 [(key, 标题, 正文), ...] 分册清单。

    全文快照与按册落盘都从这一份派生，保证「全文」与「分册」内容逐字一致；
    key 与逐册指纹字典严格对应，检查项按 key 精确加载对应册。
    """
    if include_combat is None:
        include_combat = _need_combat(project) if project else False
    regs = []   # (key, 标题, 正文)

    # 1) H3 主规范（h3_spec_data.TEXT + 转译表）
    regs.append(("h3-main", "H3 主规范（h3-writing）", LHS.get()))

    # 2) specs/spec_01~09（检查清单数据文件不是规范册，跳过）
    for fn in sorted(os.listdir(SPECS_DIR)):
        if not (fn.startswith("spec_") and fn.endswith(".py")):
            continue
        if fn == "model_review_spec_data.py":
            continue
        sp = importlib.util.spec_from_file_location("_mr_" + fn[:-3], os.path.join(SPECS_DIR, fn))
        sm = importlib.util.module_from_spec(sp)
        sp.loader.exec_module(sm)
        regs.append((fn[5:-3], getattr(sm, "LABEL", fn), getattr(sm, "TEXT", "")))

    # 3) 标准规范 std_spec_data 全部册（01~15）+ 公共规范 film_spec_data 全部册（16~27）
    def _num(k):
        return (0, int(k)) if k.isdigit() else (1, k)
    for k in sorted(SSD.SPEC, key=_num):
        regs.append(("std_" + k, "标准规范 %s · %s" % (k, LSS.LABELS.get(k, "")), SSD.SPEC[k]))
    for k in sorted(FSD.SPEC, key=_num):
        regs.append(("film_" + k, "公共规范 %s · %s" % (k, LFS.LABELS.get(k, "")), FSD.SPEC[k]))

    # 4) 打斗规则库：仅含交手镜时并入（任务包 spec_files 显式挂载也走同一入口）
    if include_combat:
        try:
            _rules = CR.load_domain("rules")
            _entries = _rules.get("entries", []) if isinstance(_rules, dict) else _rules
            _by_scope = {}
            for _e in _entries:
                _by_scope.setdefault(_e.get("scope", "general"), []).append(_e)
            for _scope, _label in (("general", "通用写作范式（全产线）"),
                                   ("combat", "打斗专用规则（按镜触发）")):
                _list = _by_scope.get(_scope, [])
                if not _list:
                    continue
                _body = "\n\n".join(
                    "### %s · %s\n%s" % (e.get("id", ""), e.get("name", ""), e.get("body", ""))
                    for e in _list)
                regs.append(("combat_" + _scope, "打斗规则库 · %s（%d 条）" % (_label, len(_list)), _body))
        except Exception as _e:
            regs.append(("combat_error", "打斗规则库加载失败", "load_failed:%s" % _e))

    return regs


def _load_spec_bundle(project=None, include_combat=None):
    """加载「模型复核该读的全部规范」，返回 (全文, 逐册指纹字典)。

    prepare 与 verify 共用本函数，任一册改动 → 指纹变 → 旧结论作废。
    """
    if include_combat is None:
        include_combat = _need_combat(project) if project else False
    regs = _spec_sections(project, include_combat=include_combat)
    fps = {}
    for key, title, body in regs:
        if key == "h3-main":
            fps[key] = LHS.fingerprint(None)
        elif key.startswith("std_"):
            fps[key] = LSS.fingerprint(key[4:])
        elif key.startswith("film_"):
            fps[key] = LFS.fingerprint(key[5:])
        elif key == "combat_error":
            fps[key] = body
        elif key.isdigit():
            fps[key] = LHS.fingerprint(key)
        else:
            fps[key] = _sha(body)
    fps["combat_loaded"] = "yes" if include_combat else "no"
    full = "\n\n".join("===== %s =====\n%s" % (t, b) for _, t, b in regs)
    return full, fps


def _bundle_fingerprint(fps):
    """把逐册指纹字典压成单一规范指纹，覆盖主规范 + 全部分册 + 全部公共规范。"""
    return hashlib.sha256(
        json.dumps(fps, ensure_ascii=False, sort_keys=True).encode("utf-8")
    ).hexdigest()[:16]


def _load_extra_specs(project, spec_files):
    """挂载本管线规范全文（自然语言规则文档），并入规范指纹。"""
    regs, fps = [], {}
    for p in (spec_files or []):
        ap = p if os.path.isabs(p) else os.path.join(project, p)
        if not os.path.isfile(ap):
            continue  # 可选规范册缺失时跳过，不阻断
        text = open(ap, encoding="utf-8").read()
        key = "extra:" + os.path.basename(ap)
        regs.append((key, text))
        fps[key] = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return regs, fps


def _spec_bundle_with_extras(project, spec_files, include_combat=None):
    """返回 (全文快照, 逐册指纹字典, 分册清单)；三者同源，逐字一致。"""
    full, fps = _load_spec_bundle(project, include_combat=include_combat)
    sections = [(k, t, b) for k, t, b in _spec_sections(project, include_combat=include_combat)]
    regs, efps = _load_extra_specs(project, spec_files)
    for key, body in regs:
        sections.append((key, key, body))
    if regs:
        full += "\n\n" + "\n\n".join("===== %s =====\n%s" % (t, b) for t, b in regs)
        fps.update(efps)
    return full, fps, sections


def _spec_loaders(sections, spec_files=None, project=None):
    """规范册 key → 技能包加载命令。规范正文唯一真源始终在技能包内，项目不落副本。"""
    extras = {}
    for p in (spec_files or []):
        ap = p if os.path.isabs(p) else os.path.normpath(os.path.join(project or os.getcwd(), p))
        extras["extra:" + os.path.basename(ap)] = ap
    loaders = {}
    for key, title, _body in sections:
        if key == "h3-main":
            cmd = "python %s" % _q(os.path.join(SKILLS, "load_h3_spec.py"))
        elif key.startswith("std_"):
            cmd = "python %s %s" % (_q(os.path.join(FILM_SCRIPTS, "load_std_spec.py")), key[4:])
        elif key.startswith("film_"):
            cmd = "python %s %s" % (_q(os.path.join(FILM_SCRIPTS, "load_film_spec.py")), key[5:])
        elif key.startswith("combat_"):
            cmd = "python %s --dump rules --scope %s" % (
                _q(os.path.join(COMBAT_SCRIPTS, "combat_route.py")), key[7:])
        elif key == "combat_error":
            cmd = "python %s --dump rules --scope general" % _q(
                os.path.join(COMBAT_SCRIPTS, "combat_route.py"))
        elif key.startswith("extra:"):
            cmd = "读取挂载规范 %s" % extras.get(key, key[6:])
        else:
            cmd = "python %s %s" % (_q(os.path.join(SKILLS, "load_h3_spec.py")), key)
        loaders[key] = {"title": title, "load": cmd}
    return loaders


def _q(path):
    return '"%s"' % str(path).replace("\\", "/")


def _check_spec_binding(task, cur_fps):
    """verify 确定性事实校验：检查项绑定完整、规范册键与加载命令一致。"""
    problems = []
    loaders = task.get("spec_loaders") or {}
    fps_keys = set(cur_fps) - {"combat_loaded"}  # 条件加载标记不是正文册
    if set(loaders) != fps_keys:
        problems.append("规范册加载索引与当前规范不一致（缺 %s / 多 %s），须重新 prepare"
                        % (",".join(sorted(fps_keys - set(loaders))) or "无",
                           ",".join(sorted(set(loaders) - fps_keys)) or "无"))
    item_keys = task.get("item_spec_keys") or {}
    all_ids = set(task.get("item_ids") or []) | set(task.get("episode_item_ids") or [])
    for iid in sorted(all_ids):
        keys = item_keys.get(iid)
        if not keys:
            problems.append("检查项「%s」未绑定规范册键，须重新 prepare" % iid)
            continue
        bad = [k for k in keys if k not in cur_fps or k not in loaders]
        if bad:
            problems.append("检查项「%s」绑定了不存在的规范册：%s" % (iid, ",".join(bad)))
    return problems


# ---------------------------------------------------------------- 输入适配器（统一产出 units）
def _load_shots(run_py):
    if not run_py or not os.path.isfile(run_py):
        return None, "缺 run 脚本：%s" % run_py
    spec = importlib.util.spec_from_file_location("_mr_run", run_py)
    mod = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(mod)
    except Exception as e:
        return None, "run 脚本导入失败：%s" % e
    shots = getattr(mod, "SHOTS", None) or getattr(mod, "shots", None)
    if not isinstance(shots, list):
        return None, "run 脚本缺 SHOTS 列表"
    return shots, ""


def _auto_run(project):
    import glob
    hits = glob.glob(os.path.join(project, "run_ep*.py"))
    return hits[0] if len(hits) == 1 else None


def _split_six(prompt):
    """把六段式 prompt 切成 {段名: 正文}，供模型逐段读。"""
    out = {k: "" for k in SIX}
    marks = []
    for name in SIX:
        m = re.search(r"^[ \t]*%s[ \t]*:[ \t]*$" % re.escape(name), prompt or "", re.M)
        if m:
            marks.append((m.start(), m.end(), name))
    marks.sort()
    for i, (s, e, name) in enumerate(marks):
        end = marks[i + 1][0] if i + 1 < len(marks) else len(prompt)
        out[name] = prompt[e:end].strip()
    return out


def _shot_units(project, run_py):
    """短剧输入适配器：SHOTS → 每镜一个 unit（六段全文 + 结构化元数据）。"""
    if run_py and not os.path.isabs(run_py):
        run_py = os.path.join(project, run_py)
    shots, err = _load_shots(run_py)
    if err:
        return None, err
    units = []
    for k, s in enumerate(shots, 1):
        no = int(s.get("no") or k)
        seg = _split_six(s.get("prompt", ""))
        units.append({
            "id": "u%d" % k,
            "label": "镜%d" % no,
            "text": s.get("prompt", ""),
            "structured": {
                "no": no,
                "duration": s.get("duration"),
                "beats": s.get("beats") or [],
                "is_fight": bool(s.get("is_fight")),
                "six": seg,
            },
        })
    return units, ""


# 自动收集检查单元时排除的程序事实文件（不进语义复核）
_AUTO_EXCLUDE = (
    ".workbuddy", "交付清单", "任务链.json", "制作.json", "project_def.json",
    "全局配置快照.json", "manifest", "复核结论", "任务包", "制作清单",
)


def _fi_resolve(project, spec):
    """逻辑名经文件索引解析成物理路径（任务链 gate 传的是逻辑名，落盘后物理名带序号）。"""
    try:
        import importlib.util as _iu
        p = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
            os.path.abspath(__file__)))), "fxai-standard", "scripts", "file_index.py")
        s = _iu.spec_from_file_location("_mrg_fi", p)
        m = _iu.module_from_spec(s)
        s.loader.exec_module(m)
        return m.path(project, spec)
    except Exception:
        return ""


def _collect_units(project, inputs):
    """通用输入适配器：按 --input 动态收集检查单元；不写死文件名、镜数或项目名。"""
    import glob as _glob
    paths = []
    for spec in (inputs or []):
        cand = spec if os.path.isabs(spec) else os.path.join(project, spec)
        if os.path.isdir(cand):
            for ext in ("*.md", "*.txt", "*.json"):
                paths.extend(_glob.glob(os.path.join(cand, "**", ext), recursive=True))
        elif any(ch in spec for ch in "*?["):
            paths.extend(_glob.glob(cand, recursive=True))
        elif os.path.isfile(cand):
            paths.append(cand)
        else:
            rp = _fi_resolve(project, spec)
            if rp and os.path.isfile(rp):
                paths.append(rp)
        # 可选产物不存在时跳过；若最终一个单元都没有，下面会明确报错
    if not paths and not inputs:
        for ext in ("*.md", "*.txt", "*.json"):
            paths.extend(_glob.glob(os.path.join(project, ext)))
    units, seen = [], set()
    for p in sorted(paths):
        ap = os.path.abspath(p)
        if ap in seen or not os.path.isfile(ap):
            continue
        rel = os.path.relpath(ap, project).replace("\\", "/")
        if any(x in rel for x in _AUTO_EXCLUDE):
            continue
        try:
            text = open(ap, encoding="utf-8").read()
        except Exception:
            continue
        if not text.strip():
            continue
        seen.add(ap)
        units.append({"id": "u%d" % (len(units) + 1), "label": rel, "text": text})
    return units


def _checklist_text(unit_items, ep_items, item_spec_keys=None, spec_loaders=None):
    keys = item_spec_keys or {}
    loaders = spec_loaders or {}
    def _line(k, iid, q, ref):
        bound = keys.get(iid) or []
        cmds = "\n".join("     - %s" % loaders.get(x, {}).get("load", x) for x in bound)
        return "%d. [%s] %s\n   （规范：%s）\n   （本项从技能包加载：\n%s）" % (k, iid, q, ref, cmds)
    return "\n".join(
        ["【逐单元检查项（按本项绑定命令从技能包逐册读取后判断，不按词表穷举）】"] +
        [_line(k, iid, q, ref) for k, (iid, q, ref) in enumerate(unit_items, 1)] +
        ["\n【跨单元检查项】"] +
        [_line(k, iid, q, ref) for k, (iid, q, ref) in enumerate(ep_items, 1)])


# ---------------------------------------------------------------- prepare（唯一实现）
def prepare(project, run_py=None, profile=None, inputs=None,
            spec_files=None, review_id=None):
    # 档位自动判定：显式给输入/规范/环节 → general；否则有唯一 run_ep*.py → short_drama
    if profile is None:
        profile = "short_drama" if not (inputs or spec_files or review_id) and _auto_run(project) else "general"
    if profile == "short_drama":
        run_py = run_py or _auto_run(project)
        units, err = _shot_units(project, run_py)
        if err:
            print("[模型复核·打包] %s" % err, file=sys.stderr)
            return 2
        src_inputs = [os.path.relpath(run_py, project).replace("\\", "/")] if run_py else []
    else:
        units = _collect_units(project, inputs)
        src_inputs = list(inputs or [])
    if not units:
        print("[模型复核·打包] 未找到可复核输入单元", file=sys.stderr)
        return 2

    combat = _need_combat(project, units)
    spec_all, spec_fps, sections = _spec_bundle_with_extras(project, spec_files, include_combat=combat)
    unit_items, ep_items = MRD.items_for(profile, combat=combat)
    item_spec_keys = MRD.keys_for_all(unit_items, ep_items, combat=combat)
    spec_loaders = _spec_loaders(sections, spec_files, project)
    rid = review_id or DEFAULT_REVIEW_ID.get(profile, "general")
    inputs_fp = _sha(units)
    tp = _task_path(project, rid, profile)
    task = {
        "schema": "model-review-task",
        "profile": profile,
        "review_id": rid,
        "combat_loaded": combat,
        "project": os.path.basename(os.path.abspath(project)),
        "spec_fingerprint": _bundle_fingerprint(spec_fps),
        "specs": spec_fps,
        "spec_loaders": spec_loaders,
        "item_spec_keys": item_spec_keys,
        "inputs_fingerprint": inputs_fp,
        "checklist": _checklist_text(unit_items, ep_items, item_spec_keys, spec_loaders),
        "item_ids": [x[0] for x in unit_items],
        "episode_item_ids": [x[0] for x in ep_items],
        "spec_full_text": spec_all,
        "units": units,
        "spec_files": list(spec_files or []),
        "inputs": src_inputs,
    }
    sha = _sha(task)
    task["task_sha256"] = sha
    _write_json(tp, task)
    verdict = {
        "task_sha256": sha,
        "reviewer": "",
        "units": {u["id"]: {iid: {"verdict": "", "reason": ""}
                            for iid in task["item_ids"]} for u in units},
        "episode": {iid: {"verdict": "", "reason": ""} for iid in task["episode_item_ids"]},
    }
    vp = _verdict_path(project, rid, profile)
    if not os.path.isfile(vp):
        _write_json(vp, verdict)
    print("[模型复核·打包] %s / %s：%d 个单元 × %d 项 = %d 个判定位" %
          (profile, rid, len(units), len(task["item_ids"]), len(units) * len(task["item_ids"])))
    print("  规范指纹：%s ｜ 输入指纹：%s" % (task["spec_fingerprint"], inputs_fp[:16]))
    print("  任务包：%s" % tp)
    print("  规范来源：技能包加载器（%d 册，按 checklist 的 item_spec_keys / spec_loaders 逐项读取）" %
          len(spec_loaders))
    print("  结论表：%s  ← 模型按项从技能包加载规范后填写 verdict/reason" % vp)
    return 0


# ---------------------------------------------------------------- 反模板化校验（唯一实现）
def _unit_evidence_tokens(unit):
    """该单元特异证据：台词时间戳 / <d> 原文（只从六段结构化正文或原文提取）。"""
    body = unit.get("text") or " ".join(
        str(v) for v in ((unit.get("structured") or {}).get("six") or {}).values())
    return re.findall(r"At \d\d:\d\d\.\d\d|<d>[^<]{2,}</d>", body)


def _audit_reason_specificity(task, verdict):
    """拦"模板盖章式假复核"：理由必须逐单元定制，不许跨单元逐字复用/空泛。

    语义判断仍由模型做，本函数只验"结论形迹"：
      1. 每条理由必须有该单元特异证据（单元标识 / 台词原文 / 时间戳）；
      2. 理由不得逐字复用到 ≥2 个判定位；
      3. 理由不得短于 12 字（空泛盖章）。
    fail/na 项同样受约束——判 fail 更要指出该单元具体问题。
    """
    problems = []
    units = {u["id"]: u for u in task.get("units", [])}
    seen = {}  # 归一化理由 -> [(单元/项)]
    for uid, cells in (verdict.get("units") or {}).items():
        if uid not in units or not isinstance(cells, dict):
            continue
        u = units[uid]
        label = u.get("label", "")
        toks = _unit_evidence_tokens(u)
        for iid, cell in cells.items():
            if not isinstance(cell, dict) or cell.get("verdict") not in ("pass", "fail", "na"):
                continue
            reason = str(cell.get("reason", "")).strip()
            tag = "%s「%s」" % (label, iid)
            if len(reason) < 12:
                problems.append("%s 理由过短（%d 字），疑似模板盖章" % (tag, len(reason)))
            has_marker = (uid in reason) or (label and label in reason) or ("单元" in reason)
            has_body = any(t in reason for t in toks)
            if not has_marker and not has_body:
                problems.append("%s 理由无该单元特异证据（未引用单元标识/台词原文/时间戳），疑似跨单元复制" % tag)
            key = re.sub(r"[\s，。、；：,.;]+", "", reason)
            seen.setdefault(key, []).append(tag)
    for key, locs in seen.items():
        if len(locs) >= 2:
            problems.append("理由逐字复用到 %d 个判定位（%s…），疑似模板盖章" %
                            (len(locs), "、".join(locs[:3])))
    return problems


# ---------------------------------------------------------------- verify（唯一实现）
def verify(project, as_json=False, review_id=None):
    tp = _task_path(project, review_id)
    vp = _verdict_path(project, review_id)
    if not os.path.isfile(tp):
        return _out("缺复核任务包", as_json, ["缺复核任务包，先跑 model_review_gate.py prepare"])
    if not os.path.isfile(vp):
        return _out("缺复核结论", as_json, ["缺复核结论，模型尚未复核（禁止提交渲染）"])
    task = json.load(open(tp, encoding="utf-8"))
    verdict = json.load(open(vp, encoding="utf-8"))
    problems = []

    # 1) 输入单元与包指纹
    profile = task.get("profile", "general")
    cur_units = _shot_units(project, task.get("inputs", [None])[0])[0] if (
        profile == "short_drama" and task.get("inputs")) else _collect_units(project, task.get("inputs"))
    if cur_units is None or _sha(cur_units) != task.get("inputs_fingerprint"):
        problems.append("输入内容已变更，须重新 prepare + 复核")
    if task.get("task_sha256") != _sha({k: v for k, v in task.items() if k != "task_sha256"}):
        problems.append("复核任务包被改动（sha256 不符），须重新 prepare")
    # 2) 规范指纹（含打斗规则库条件加载标记，与分镜/场景设计阶段同一套条件判断）
    want_combat = _need_combat(project, cur_units)
    combat = task.get("combat_loaded", want_combat)
    _, cur_fps, _sections = _spec_bundle_with_extras(
        project, task.get("spec_files"), include_combat=combat)
    cur_fp = _bundle_fingerprint(cur_fps)
    if combat != want_combat:
        problems.append("打斗镜判定已变更（当前 %s / 任务包 %s），须重新 prepare + 复核"
                        % ("含打斗" if want_combat else "无打斗",
                           "含打斗" if combat else "无打斗"))
    if task.get("spec_fingerprint") != cur_fp or task.get("specs") != cur_fps:
        changed = [k for k in set(cur_fps) | set(task.get("specs") or {})
                   if (task.get("specs") or {}).get(k) != cur_fps.get(k)]
        problems.append("规范已变更（%s），须重新 prepare + 复核" % "、".join(sorted(changed)))
    if "公共规范 19" not in task.get("spec_full_text", ""):
        problems.append("任务包缺公共规范正文（19 册空间形体/场景只写动态），模型读不到规则，须重新 prepare")
    if "标准规范 01" not in task.get("spec_full_text", ""):
        problems.append("任务包缺标准规范正文（01~15 册程序化全文），模型读不到规则，须重新 prepare")
    problems += _check_spec_binding(task, cur_fps)
    # 3) 结论绑包
    if verdict.get("task_sha256") != task.get("task_sha256"):
        problems.append("结论 task_sha256 与任务包不一致（串包或规范/输入已改），须重新复核")

    # 4) 覆盖度 + verdict 合法性
    need_ids = set(task.get("item_ids") or [])
    got = verdict.get("units") or {}
    for u in task.get("units", []):
        uid = u["id"]
        cells = got.get(uid)
        if not isinstance(cells, dict):
            problems.append("%s 未复核（缺整单元结论）" % u.get("label", uid))
            continue
        for iid in need_ids:
            cell = cells.get(iid)
            if not cell or not cell.get("verdict"):
                problems.append("%s「%s」未判定（verdict 空）" % (u.get("label", uid), iid))
                continue
            v = cell["verdict"]
            if v not in ("pass", "fail", "na"):
                problems.append("%s「%s」verdict 非法：%s（只认 pass/fail/na）" % (u.get("label", uid), iid, v))
            elif v in ("fail", "na") and not str(cell.get("reason", "")).strip():
                problems.append("%s「%s」判 %s 但没写理由" % (u.get("label", uid), iid, v))
    ep = verdict.get("episode") or {}
    for iid in task.get("episode_item_ids") or []:
        cell = ep.get(iid)
        if not cell or not cell.get("verdict"):
            problems.append("跨单元「%s」未判定（verdict 空）" % iid)
            continue
        v = cell["verdict"]
        if v not in ("pass", "fail", "na"):
            problems.append("跨单元「%s」verdict 非法：%s" % (iid, v))
        elif v in ("fail", "na") and not str(cell.get("reason", "")).strip():
            problems.append("跨单元「%s」判 %s 但没写理由" % (iid, v))
    # 5) fail 汇总（模型判定不通过 = 门禁不通过）
    for label, cells in [("单元", got), ("跨单元", ep)]:
        for uid, cs in cells.items():
            if not isinstance(cs, dict):
                continue
            for iid, cell in cs.items():
                if isinstance(cell, dict) and cell.get("verdict") == "fail":
                    problems.append("%s「%s」不通过：%s" % (label, uid, cell.get("reason", "")))
    # 6) 反模板化：语义由模型判，但结论形迹由程序验——挡住"脚本批量盖章 pass"
    problems += _audit_reason_specificity(task, verdict)

    ok = not problems
    msg = ("PASS 模型复核：%d 单元 × %d 项全覆盖，无 fail" %
           (len(task.get("units", [])), len(need_ids))) if ok else "FAIL 模型复核未通过"
    return _out(msg, as_json, problems)


def require_model_review(project, review_id, inputs=None, spec_files=None, as_json=False):
    """供任意门禁脚本一行接入：打包规范+输入 → 验模型结论（无结论/有 fail 即阻断）。"""
    rc = prepare(project, profile="general", inputs=inputs,
                 spec_files=spec_files, review_id=review_id)
    if rc:
        return rc
    return verify(project, as_json=as_json, review_id=review_id)


def _out(msg, as_json, problems):
    if as_json:
        print(json.dumps({"ok": not problems, "message": msg, "problems": problems},
                         ensure_ascii=False, indent=2))
    else:
        print("[模型复核] " + msg)
        for p in problems:
            print("  - " + p)
    return 0 if not problems else 1


def status(project, review_id=None):
    tp, vp = _task_path(project, review_id), _verdict_path(project, review_id)
    print("任务包：%s %s" % (tp, "存在" if os.path.isfile(tp) else "缺失"))
    print("结论表：%s %s" % (vp, "存在" if os.path.isfile(vp) else "缺失"))
    if os.path.isfile(vp):
        v = json.load(open(vp, encoding="utf-8"))
        cells = v.get("units") or {}
        n_items = len(cells) and len(next(iter(cells.values()))) or 0
        filled = sum(1 for c in cells.values() if isinstance(c, dict)
                     for x in c.values() if isinstance(x, dict) and x.get("verdict"))
        print("判定进度：%d / %d" % (filled, len(cells) * n_items))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="模型复核门禁（全管线统一：规则给模型读，程序只验覆盖度）")
    ap.add_argument("action", choices=("prepare", "verify", "status"))
    ap.add_argument("project")
    ap.add_argument("--run", default=None, help="短剧 run_ep*.py 路径（留空自动发现）")
    ap.add_argument("--profile", default=None, choices=("short_drama", "general"),
                    help="检查清单档位；留空按输入自动判定")
    ap.add_argument("--input", action="append", default=[], dest="inputs",
                    help="复核输入（文件/目录/glob），可重复；留空则自动扫描项目根创作文档")
    ap.add_argument("--spec-file", action="append", default=[], dest="spec_files",
                    help="追加本管线规范全文（自然语言规则文档），可重复")
    ap.add_argument("--review-id", default=None,
                    help="复核证据隔离标识（如 prompt / mv_storyboard / ad_script）；留空按档位取默认")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    if a.action == "prepare":
        return prepare(a.project, a.run, profile=a.profile, inputs=a.inputs,
                       spec_files=a.spec_files, review_id=a.review_id)
    if a.action == "verify":
        return verify(a.project, a.json, review_id=a.review_id)
    return status(a.project, review_id=a.review_id)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
