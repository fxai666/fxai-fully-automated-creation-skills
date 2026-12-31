#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""创作任务链执行器：按任务链逐节点执行，程序当场写回状态（唯一状态写入者）。

范式（每个环节同构）：来源入(生成/指定复用) → 职责(run) → 门禁出(gate，即验收) → 交付验收落盘。
- 逐节点：报「任务名称」→ 跑 run → 查 outputs → 跑 gate → 写 status → 落交付验收。
- 系统提示词：每次向执行模型递请求（status/next/run）都输出 SYS_PROMPT + 用户原始需求（需求.md），
  让模型先完整理解意图/目标/注意事项再创作；节点可用 sys_prompt 字段覆盖默认文案。
- 通过：status=done + 时间戳 + 门禁结论 + <步骤序号>_<任务名称>_交付验收.md；才允许进下一节点。
- 门禁不过：status=failed + 门禁结论，停在该节点；判定上游错误则写 上报记录.json 并从上游节点回退。
- 重跑某节点：run 重新执行本节点，并把该节点后续所有已完成节点重置 pending。
- 入口复位验证：每个节点进入时先 entry_reset，再 verify_entry_reset 显式验证本节点及后续
  非白名单节点确为 pending（无残留 done/failed/时间戳/门禁结论），验证不过即 fail-closed 拒绝执行；
  `verify-reset [task_id]` 可独立查验，`reset` 后自动打印验证结果。
- 手工改过某节点产物：invalidate 把该节点本身及其后续全部重置 pending，
  使本节点重新过门禁（改了产物须一并重验本节点与其下游）。
- 交付清单只列最终交付物：outputs 中以 `_` 开头的是程序中间产物（供料/缓存/核对记录），
  不进交付验收；中间文件仍在磁盘上供程序读写，并由越权门禁按 outputs 白名单承认。
- 状态只由本执行器写 任务链.json 的 status/started_at/finished_at/gate_result，
  不靠产物推算、不手工改配置。
- 🔴 交互名称用任务链里的「任务名称」（name 字段，即整体工作流程上的正式任务名），不用 T1/T2 或内部 id。
  交付验收文件名 = <步骤序号>_<任务名称>_交付验收.md，序号取任务链位置、补零两位，
  使按文件名排序即步骤顺序；任务名只用链上正式名，看文件名即知是哪一环节。

链文件：默认 任务链.json；`--chain <文件名>` 可指定其它链（如返修链.json），
  全部子命令与状态写回都落在该文件，状态写入者仍唯一（本执行器）。

子命令：
  status              列每步状态（读程序写入的字段）
  next                下一个待执行节点
  adopt               对已有产物逐节点跑门禁确认，通过则写 done（历史项目初始化）
  run [task_id]       执行一个节点（默认 next）
  run-all             从第一个未完成节点跑到全通，任一门禁失败即停
  reset <task_id>     把该节点及其后全部重置 pending（回退重修/向上溯源后重跑）
  invalidate <task_id>  把该节点本身及其后续全部重置 pending（手工调整该节点产物后）
  verify-reset [id]     独立验证从指定节点（默认首节点）起的复位状态
  rename-manifests    把旧命名交付验收迁移为「<步骤序号>_<任务名称>_交付验收.md」（幂等）
  refresh-manifests   按 outputs + 实际产物重刷已 done 环节的交付验收（不改状态，产物数量事后确定时用）
  sync-master         返修链收尾：把本链 done 节点状态按 id 写回主链 任务链.json（起点前环节不动）

交付验收前缀从链文件的 chain_prefix 字段读（主链空、返修链 返修_）。
退出码：0 通过/完成；1 门禁未过或前序未完成；2 参数/项目错误。
"""
import glob
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime

import file_index as fi
import chain_stray
import fight_scope as FS
import dance_scope as DS

CHAIN = "任务链.json"
CHAIN_PREFIX = ""          # 交付验收前缀，从链文件 chain_prefix 读；主链为空
MASTER_FILE = "任务链.json"
FIELDS = ("status", "started_at", "finished_at", "gate_result")
ESCALATION_FILE = "上报记录.json"
ESCALATION_PATTERNS = (
    re.compile(r"↗\s*上游错误[：:]\s*([^：:\n]+)[：:]\s*(.+)"),
    re.compile(r"\[上报\]\s*目标[=：:]\s*(\S+)\s+原因[=：:]\s*(.+)"),
    re.compile(r"↗\s*交【([^】]+)】审核"),
)
UPSTREAM_HINT = ("上游", "上一环节", "上游产物", "上游错误", "上游节点", "上游环节")

# 默认系统提示词：程序即规则——把「第一步完整理解用户需求」固化进执行器，
# 每次向执行模型发起请求（status/next/run）时，把它连同用户原始需求一起递出去。
# 节点可用 sys_prompt 字段覆盖；未声明的默认用本段。
SYS_PROMPT = (
    "你是创作执行者，任务是执行任务链程序给出的当前节点，不是自己翻手册决定动作。"
    "开工顺序：先 chain_run.py <项目> next，程序吐出本步的规范(spec)、职责(run)、门禁(gate)；"
    "按 spec 指向去读对应规范（需要才读），按 run 执行，产物走文件索引逻辑名落盘，"
    "最后 chain_run.py run 由程序写状态与交付验收。落盘一律由程序建目录、程序起名、"
    "只按 spec 指针读对应册——chain_stray 会一票否决裸落盘。"
    "选角与画幅的真相源是立项落盘的 全局配置快照.json，已登记角色不问用户。"
    "只认当前项目任务链与程序内置规范，禁止参考其他项目历史产物/模板/经验；"
    "指定复用与生成由程序按当前项目配置判定，未指定复用走生成逻辑；"
    "程序走不通即报程序缺陷并完善，不绕开、不手改产物凑门禁、不拿相似能力凑数。"
    "动手前完整理解创作需求：①想要什么（题材/主角/故事/情绪/成片形态）；"
    "②目的（用途/受众/核心）；③硬约束（时长/画幅/禁忌/必现元素）。"
    "理解结论落盘为该节点产物，后续所有环节以它为准。"
)
BRIEF_FILE = "需求.md"     # 用户原始需求落盘文件（立项时写入）


def _now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _path(project):
    return os.path.join(project, CHAIN)


def _load(project):
    p = _path(project)
    if not os.path.isfile(p):
        raise RuntimeError("项目缺少 %s：%s" % (CHAIN, p))
    with open(p, encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data.get("tasks"), list) or not data["tasks"]:
        raise RuntimeError("%s 的 tasks 必须非空" % p)
    for i, t in enumerate(data["tasks"]):
        for k in FIELDS:
            t.setdefault(k, "" if k != "status" else "pending")
        t.setdefault("上报目标", data["tasks"][i - 1].get("id", "") if i else "")
        t.setdefault("role", "")
    return data


def _save(project, data):
    """原子写：同目录临时文件写好后 os.replace，成功后无残留。"""
    dst = _path(project)
    d = os.path.dirname(dst)
    fd, tmp = tempfile.mkstemp(prefix=".chain_run_", suffix=".tmp", dir=d)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.write("\n")
        os.replace(tmp, dst)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def _write(project, data, idx, **fields):
    data["tasks"][idx].update(fields)
    _save(project, data)


def _outputs(project, task):
    """待补齐的最终交付物；`_` 前缀是程序中间产物，不参与交付完整性检查。

    中间产物仍由 chain_stray 按 outputs 白名单承认、程序照常读写；它可能按需生成或
    事后清理，缺了不算交付缺件（如多轮识别的 _transcript_s1/s2/s3）。
    """
    outs = [o for o in (task.get("outputs") or [])
            if not os.path.basename(str(o)).startswith("_")]
    # 现成套系纯引用复用：角色图按全局已定稿参考图引用，规则禁止在项目本地落新文件；
    # 凭据齐备（全局配置快照 cast_reuse.hit + project_assets.char_rels）时豁免 图片/人物N.png 存在性检查。
    if task.get("id") == "char_image":
        try:
            import project_assets
            snap = os.path.join(project, "全局配置快照.json")
            hit = (json.load(open(snap, encoding="utf-8")).get("cast_reuse") or {}).get("hit")
            if hit and project_assets.get(project, "char_rels"):
                outs = [o for o in outs
                        if not re.match(r"^图片[/\\]人物\d+\.png$", str(o))]
        except Exception:
            pass
    try:
        mk = json.load(open(os.path.join(project, "制作.json"), encoding="utf-8"))
        vs = mk.get("video_size") or []
        if len(vs) == 2:
            w, h = str(vs[0]), str(vs[1])
            outs = [str(o).replace("<宽>", w).replace("<高>", h) for o in outs]
    except Exception:
        pass
    origs = glob.glob(os.path.join(project, "原版_*.mp4"))
    missing = []
    for o in outs:
        if os.path.basename(str(o)).startswith("原版_") and origs:
            continue
        if not os.path.exists(fi.path(project, o)):
            missing.append(o)
    return missing


def _sync_index(project):
    """刷新 文件索引.json 并把新产出的文本创作文档改名为带序号的物理名。"""
    try:
        import project_memory as pm
        pm.prune(project)
        pm.prune(os.path.dirname(os.path.abspath(project)))
    except Exception:
        pass
    try:
        idx, done = fi.sync(project)
    except Exception as e:
        print("[索引] 同步失败（不影响本节点结论）：%s" % e, file=sys.stderr)
        return
    for a, b in done:
        print("[索引] %s -> %s" % (a, b))


def _task_label(task):
    """交互名称：一律用任务链里的「任务名称」，不用 T1/T2 序号或内部 id。"""
    return str(task.get("name") or task.get("id") or "未命名环节")


def _manifest_name(task, idx):
    """交付验收文件名 = <步骤序号>_<任务名称>_交付验收.md。

    序号 = 任务链位置（i+1）补零两位，取自程序而非手写；补零保证 10/11 排在 2 之后，
    按文件名排序即步骤顺序。任务名只用链上正式任务名称（name 字段），内部环节名不进文件名。
    """
    nm = _task_label(task).strip()
    for ch in '\\/:*?"<>|':
        nm = nm.replace(ch, "_")
    # 返修链用独立前缀（从链文件 chain_prefix 读），与主链同序号+同名任务的交付验收各自独立。
    return "%s%02d_%s_交付验收.md" % (CHAIN_PREFIX, idx + 1, nm)


def _expand_images(project, outs):
    """把 outputs 里的「带序号图片占位」展开成项目里实际存在的同系列全部图片。

    立项时 outputs 只能写一张占位（如 图片/场景1.png），出图环节实际可能产出多张
    （场景1~12）。清单要反映真实交付：对形如 <前缀><数字><后缀> 的图片产物，扫描同目录
    下同前缀同后缀的实际文件，按自然序（场景2 排在场景10 前）全部列出；非此类产物原样。
    """
    expanded = []
    for rel in outs:
        rel = str(rel)
        m = re.match(r"^(.*?)(\d+)(\.[^.]+)$", rel)
        if not m:
            expanded.append(rel)
            continue
        prefix, num, ext = m.group(1), m.group(2), m.group(3)
        parent = os.path.dirname(rel)
        folder = os.path.join(project, parent) if parent else project
        if not os.path.isdir(folder):
            expanded.append(rel)
            continue
        # os.listdir 给的是纯文件名，正则只认 basename 部分（去掉 prefix 里的目录）
        base_prefix = os.path.basename(prefix)
        name_pat = re.compile(r"^%s(\d+)%s$" % (re.escape(base_prefix), re.escape(ext)))
        hits = []
        for fn in os.listdir(folder):
            if name_pat.match(fn):
                hits.append((int(name_pat.match(fn).group(1)),
                             os.path.join(parent, fn).replace("\\", "/") if parent else fn))
        if hits:
            expanded.extend(r for _, r in sorted(hits, key=lambda x: x[0]))
        else:
            expanded.append(rel)
    return expanded


def _write_delivery_manifest(project, data, idx, gate_result="PASS"):
    """门禁通过后落盘本环节交付验收（步骤序号+任务名称，来源无关）。

    每个环节一份：<步骤序号>_<任务名称>_交付验收.md，写清来源 / 本环节产物 /
    门禁结论 / 时间。由执行器在 gate 通过后自动写，不手工维护、不靠推算。
    """
    t = data["tasks"][idx]
    name = _manifest_name(t, idx)
    lines = [
        "# 交付验收 · %s" % _task_label(t),
        "",
        "- 环节 id：%s" % (t.get("id") or ""),
        "- 来源：%s" % (t.get("source") or "generate"),
        "- 开始：%s" % (t.get("started_at") or ""),
        "- 完成：%s" % (t.get("finished_at") or ""),
        "- 门禁结论：%s" % gate_result,
        "",
        "## 本环节交付产物",
        "",
    ]
    # 交付清单只列最终交付物；`_` 前缀是程序中间产物，不进交互清单（越权白名单仍认）。
    outs = [o for o in _expand_images(project, t.get("outputs") or [])
            if not os.path.basename(str(o)).startswith("_")]
    if not outs:
        lines.append("（本环节无落盘产物）")
    for rel in outs:
        p = fi.path(project, rel)
        if os.path.isfile(p):
            shown = fi.resolve(project, rel)   # 展示物理名（改名后即带序号名）
            lines.append("- `%s` — %d 字节" % (shown, os.path.getsize(p)))
        elif os.path.isdir(p):
            n = sum(len(fs) for _r, _d, fs in os.walk(p))
            lines.append("- `%s` — 目录，%d 文件" % (fi.resolve(project, rel), n))
        else:
            lines.append("- `%s` — （缺）" % fi.resolve(project, rel))
    lines.append("")
    path = os.path.join(project, name)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines))
    return name


def _run_cmd(project, cmd):
    if not (cmd or "").strip():
        return True, ""
    try:
        r = subprocess.run(cmd, shell=True, cwd=project,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           universal_newlines=True, timeout=7200)
        return (r.returncode == 0), (r.stdout or "").strip()
    except Exception as e:
        return False, "命令执行失败：%s" % e


def _tag(i, n, task):
    """交互一律报任务名称 + 中文步数，不用 T1/T2 编号。"""
    return "%s（第%d/%d步）" % (_task_label(task), i + 1, n)


def _upstream(data, idx):
    return [t.get("id") for t in data["tasks"][:idx] if t.get("status") != "done"]


def _reset_keep(data):
    """复位白名单：链级 `复位白名单` + 节点级 `复位豁免`。

    白名单语义：这些节点「已生成即保留」——复位时不打回 pending。
    用于封面等与上游时间轴无关、重跑代价高的独立产物。
    """
    keep = set()
    for x in (data.get("复位白名单") or []):
        keep.add(x if isinstance(x, str) else str(x.get("id", "")))
    for t in data.get("tasks", []):
        if t.get("复位豁免") and t.get("id"):
            keep.add(t["id"])
    return keep


def _reset_range(project, data, start, end=None, keep=None):
    """把 [start, end) 区间复位为 pending；keep 白名单内且已 done 的节点保留。"""
    tasks = data["tasks"]
    end = len(tasks) if end is None else end
    keep = keep if keep is not None else _reset_keep(data)
    changed, skipped = 0, []
    for i in range(start, end):
        t = tasks[i]
        if t.get("id") in keep and t.get("status") == "done":
            skipped.append(t.get("id"))
            continue
        dirty = (t.get("status") != "pending" or t.get("started_at") or
                 t.get("finished_at") or t.get("gate_result"))
        if not dirty:
            continue
        t.update(status="pending", started_at="", finished_at="", gate_result="",
                 feeds_loaded=False)
        changed += 1
    if changed or skipped:
        _save(project, data)
    if skipped:
        print("[保留] 白名单节点已生成，复位时保留：%s" % "、".join(skipped), flush=True)
    return changed


def entry_reset(project, data, idx):
    """进入任一环节的统一复位入口：该节点自身 + 其后全部复位 pending（白名单除外）。

    语义（链路铁律）：进入 = 上游若重做，本节点与其下游一律回到"未准备"，
    必须从 run 重新走门禁，不靠旧产物推算状态。白名单节点已生成则保留。
    """
    changed = _reset_range(project, data, idx, len(data["tasks"]))
    if changed:
        print("[复位] 进入 %s：本节点及其后 %d 个节点已复位为未准备"
              % (_task_label(data["tasks"][idx]), changed), flush=True)
    return changed


def verify_entry_reset(project, data, idx):
    """入口复位验证（fail-closed）：确认本节点及后续非白名单节点确已复位为 pending。

    程序在 entry_reset 之后、职责与门禁之前调用；也供 `verify-reset` / `reset` 独立查验。
    只验确定性状态字段，不判语义；任一残留 done/failed/时间戳/门禁结论即拒绝进入。
    """
    keep = _reset_keep(data)
    problems = []
    checked = 0
    for i in range(idx, len(data["tasks"])):
        t = data["tasks"][i]
        tid = t.get("id")
        if tid in keep and t.get("status") == "done":
            continue
        checked += 1
        dirty = []
        if t.get("status") != "pending":
            dirty.append("status=%s" % t.get("status"))
        for k in ("started_at", "finished_at", "gate_result"):
            if t.get(k):
                dirty.append("%s=%s" % (k, str(t.get(k))[:60]))
        if dirty:
            problems.append("%s：%s" % (tid, "、".join(dirty)))
    return (not problems), checked, problems


def _invalidate_downstream(project, data, idx):
    changed = _reset_range(project, data, idx + 1, len(data["tasks"]))
    if changed:
        print("[回退] 重跑 %s，后续 %d 个节点已复位 pending"
              % (_task_label(data["tasks"][idx]), changed), flush=True)
    return changed


def _find_task(data, key, before=None):
    key = str(key or "").strip()
    if not key:
        return None
    stop = len(data["tasks"]) if before is None else before
    for i in range(stop - 1, -1, -1):
        t = data["tasks"][i]
        if key in (t.get("id"), t.get("name"), t.get("role"), t.get("上报目标")):
            return i
    return None


def _parse_escalation(out):
    lines = [x.strip() for x in (out or "").splitlines() if x.strip()]
    fallback = lines[0][:500] if lines else "门禁判定上游错误"
    for pat in ESCALATION_PATTERNS[:2]:
        m = pat.search(out or "")
        if m:
            return m.group(1).strip(), m.group(2).strip()[:500]
    m = ESCALATION_PATTERNS[2].search(out or "")
    if m:
        return m.group(1).strip(), fallback
    # 上报必须是门禁显式声明的结构化标记（↗上游错误 / [上报]目标 / ↗交【】审核）。
    # 上报只认门禁的结构化标记：门禁输出里出现“上游产物不符”等描述不带标记，
    # 把无错的上游节点复位。chain_gate.py 已标准化输出 ↗上游错误：目标：原因。
    return "", ""


def _write_escalation(project, data, idx, target_idx, reason, out):
    path = os.path.join(project, ESCALATION_FILE)
    rows = []
    if os.path.isfile(path):
        try:
            loaded = json.load(open(path, encoding="utf-8"))
            if isinstance(loaded, list):
                rows = loaded
        except (OSError, ValueError):
            rows = []
    src, dst = data["tasks"][idx], data["tasks"][target_idx]
    rows.append({
        "时间": _now(),
        "来源任务": _task_label(src),
        "来源id": src.get("id", ""),
        "目标任务": _task_label(dst),
        "目标id": dst.get("id", ""),
        "原因": reason,
        "门禁输出": (out or "")[-2000:],
    })
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(rows, f, ensure_ascii=False, indent=2)
        f.write("\n")


def _escalate(project, data, idx, out):
    key, reason = _parse_escalation(out)
    if not key:
        return None
    if key == "上报目标":
        key = data["tasks"][idx].get("上报目标")
    target_idx = _find_task(data, key, before=idx)
    if target_idx is None:
        return None
    _write_escalation(project, data, idx, target_idx, reason, out)
    _reset_range(project, data, target_idx, len(data["tasks"]))
    print("[上报] %s → %s：%s；已写入 %s，并从上游节点回退重跑" %
          (_task_label(data["tasks"][idx]), _task_label(data["tasks"][target_idx]),
           reason, ESCALATION_FILE), file=sys.stderr, flush=True)
    return target_idx


def _spec_line(task):
    """程序当入口、规范作外挂大脑：把本节点必须读的手册交给执行者。

    spec = 该节点「程序覆盖不了、须由执行者按手册做」的规范路径列表；
    程序已实现的判据（命名/门禁/状态/序号）不写进 spec，也不由手册复述。
    """
    specs = task.get("spec") or []
    if isinstance(specs, str):
        specs = [specs]
    if not specs:
        return None
    return "应读规范：%s" % "；".join(str(s) for s in specs)


# === 规范强闭环：spec 不再是"打印一行路径"，程序直读全文+落凭据，门禁验凭据 ===
_SPEC_LOADER_RE = re.compile(
    r"(load_[a-z0-9_]+\.py)[\"']?\s+([0-9A-Za-z_-]+)", re.I)
_SKILLS_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _spec_abs(path):
    if not path or os.path.isabs(path):
        return path
    cand = os.path.join(_SKILLS_ROOT, path)
    return cand if os.path.isfile(cand) else path


def _spec_commands(task):
    """解析本节点 spec 里的规范加载命令 -> [(loader_path, key, 展示名)]。"""
    specs = task.get("spec") or []
    if isinstance(specs, str):
        specs = [specs]
    out = []
    for cmd in specs:
        m = _SPEC_LOADER_RE.search(str(cmd))
        if not m:
            continue
        loader, key = m.group(1), m.group(2)
        pm = re.search(r"([\"']?)([^\"']*%s)\1" % re.escape(loader), str(cmd))
        path = _spec_abs(pm.group(2)) if pm else ""
        out.append((path, key, "%s %s" % (loader, key)))
    return out


def _spec_run_cmd(cmd):
    m = _SPEC_LOADER_RE.search(str(cmd))
    if not m:
        return str(cmd)
    loader, key = m.group(1), m.group(2)
    pm = re.search(r"([\"']?)([^\"']*%s)\1" % re.escape(loader), str(cmd))
    path = _spec_abs(pm.group(2)) if pm else ""
    if not path or os.path.isabs(str(cmd).split(loader)[0].strip().strip('"')):
        return str(cmd)
    q = lambda s: '"%s"' % str(s).replace('"', '\\"')
    return "%s %s %s" % (_spec_py(), q(path), key)


def _spec_stamp_cmds(project, task):
    """派生本节点每条 spec 的 stamp/check-stamp 命令，返回 (stamp_cmds, check_cmds, fails)。"""
    stamps, checks, fails = [], [], []
    for path, key, label in _spec_commands(task):
        if not path:
            fails.append("[规范凭据] 无法从 spec 还原加载器路径：%s" % label)
            continue
        q = lambda s: '"%s"' % str(s).replace('"', '\\"')
        stamps.append("%s %s --stamp %s %s" % (_spec_py(), q(path), key, q(project)))
        checks.append("%s %s --check-stamp %s %s" % (_spec_py(), q(path), key, q(project)))
    return stamps, checks, fails


def _spec_py():
    """规范加载器用的 python：优先当前解释器，保证与 chain_run 同环境。"""
    return '"%s"' % sys.executable.replace('"', '\\"')


def _load_specs(project, task):
    """程序直接执行本节点每条 spec 加载器取规范全文，并落加载凭据。
    返回 (规范全文文本, 失败列表)。读不到/凭据失败即视为本节点未准备。
    """
    specs = task.get("spec") or []
    if isinstance(specs, str):
        specs = [specs]
    chunks, fails = [], []
    for cmd in specs:
        cmd = str(cmd)
        if not _SPEC_LOADER_RE.search(cmd):
            continue  # 非内置规范加载器不强求
        ok, out = _run_cmd(project, _spec_run_cmd(cmd))
        if not ok:
            fails.append("[规范加载失败] %s：%s" % (cmd, out[-300:]))
            continue
        chunks.append("----- 规范（程序直读）-----\n%s" % (out or "").strip())
    stamps, checks, sfails = _spec_stamp_cmds(project, task)
    fails.extend(sfails)
    for sc in stamps:
        ok, out = _run_cmd(project, sc)
        if not ok:
            fails.append("[规范凭据失败] %s：%s" % (sc, out[-300:]))
    return "\n\n".join(chunks), fails


def _verify_stamps(project, task):
    """门禁前验真：本节点所有 spec 规范凭据 + feeds 资料凭据必须已加载。
    返回失败列表；非空即不许过门禁。
    """
    fails = []
    _, checks, _ = _spec_stamp_cmds(project, task)
    for cc in checks:
        ok, out = _run_cmd(project, cc)
        if not ok:
            fails.append("[规范未加载] %s：%s" % (cc, out[-300:]))
    for f in _feed_commands(task, project):
        vc = f.get("验资料命令")
        if not vc:
            continue
        vc = vc.replace("<项目根>", '"%s"' % project.replace('"', '\\"'))
        ok, out = _run_cmd(project, vc)
        if not ok:
            fails.append("[资料未加载] %s：%s" % (f.get("layer", ""), out[-300:]))
    return fails


def _feed_commands(task, project=None):
    """取本节点要程序化直读的供料资料命令列表（节点 feeds 字段）。

    feeds 由 story_init 立项时经 feeder_registry 固化进任务链：每条含 layer/stage/role/
    读取命令/加载凭据命令/验资料命令。资料全是程序数据（非 MD），程序直接执行读取。

    🔴 分类触发：`when_fight` 仅含打斗镜加载，`when_dance` 仅含舞蹈镜加载；
    通用层无条件加载。project 为 None 时返回全部。
    """
    feeds = task.get("feeds") or []
    rows = [f for f in feeds if isinstance(f, dict) and f.get("读取命令")]
    if project is None:
        return rows
    active = []
    for f in rows:
        if f.get("when_fight"):
            try:
                yes, _hits = FS.detect(project)
            except Exception:
                yes = True
            if not yes:
                continue
        if f.get("when_dance"):
            try:
                yes, _hits = DS.detect(project)
            except Exception:
                yes = True
            if not yes:
                continue
        active.append(f)
    return active


def _load_feeds(project, task):
    """程序直接执行本节点的供料资料读取命令，返回 (汇总文本, 失败列表)。

    这是"供料资料参与每环节工作"的落地：不读 MD 手册，直接跑各供料层加载器
    取程序数据全文，并把加载凭据落到项目 .workbuddy/ 供门禁验真。
    """
    feeds = _feed_commands(task, project)
    if not feeds:
        return "", []
    chunks, fails = [], []
    for f in feeds:
        cmd = f.get("读取命令", "")
        # 未替换的占位符（如 <关键词>）会造成检索空跑、喂垃圾给模型：跳过并明确提示。
        # 立项时无法知道动态关键词，这类 feed 应由模型在写词环节按需自跑，不做静态直读。
        placeholders = re.findall(r"<[^<>]+>", cmd)
        real_ph = [p for p in placeholders if p not in ("<项目根>",)]
        if real_ph:
            chunks.append("----- 供料资料《%s·%s》-----\n（含未替换占位符 %s，静态直读跳过；"
                          "该取词由执行者在写词环节按需自跑）"
                          % (f.get("layer", ""), f.get("stage", ""), "、".join(real_ph)))
            continue
        ok, out = _run_cmd(project, cmd)
        label = "%s·%s" % (f.get("layer", ""), f.get("stage", ""))
        if not ok:
            fails.append("[供料资料读取失败] %s：%s" % (label, out[-400:]))
            continue
        stamp = f.get("加载凭据命令")
        if stamp:
            s_ok, s_out = _run_cmd(project, stamp.replace("<项目根>", '"%s"' % project.replace('"', '\\"')))
            if not s_ok:
                fails.append("[供料资料凭据失败] %s：%s" % (label, s_out[-400:]))
                continue
        chunks.append("----- 供料资料《%s》（角色：%s；用途：%s）-----\n%s"
                      % (label, f.get("role", ""), f.get("when", ""), (out or "").strip()))
    return "\n\n".join(chunks), fails


def _feed_line(task, project=None):
    """把本节点的供料资料加载计划写成人类可读行（next/status 展示）。"""
    feeds = _feed_commands(task, project)
    if not feeds:
        return None
    items = ["%s/%s（%s）" % (f.get("layer", ""), f.get("stage", ""), f.get("role", ""))
             for f in feeds]
    return "应读供料资料（程序直读）：%s" % "；".join(items)


def _user_brief(project):
    """读用户原始需求（立项落盘的 需求.md，经文件索引适配器）；无则空串。"""
    p = fi.path(project, BRIEF_FILE)
    if not os.path.isfile(p):
        return ""
    try:
        with open(p, encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


def _sys_prompt(project, task):
    """程序在向执行模型发起请求时递出的系统提示词 + 用户原始输入。

    节点 sys_prompt 可覆盖默认；正文后拼 需求.md 的用户原始需求，
    让模型据此完整理解意图/目标/注意事项与能力缺口。
    """
    prompt = (task.get("sys_prompt") or SYS_PROMPT).strip()
    brief = _user_brief(project)
    if brief:
        prompt += "\n\n【用户原始需求】\n" + brief
    return prompt


def cmd_status(project, data):
    n = len(data["tasks"])
    for i, t in enumerate(data["tasks"]):
        print("[%-8s] %s" % (t.get("status") or "pending", _tag(i, n, t)))
        print("        系统提示词：%s" % _sys_prompt(project, t).replace("\n", "\n        "))
        spec = _spec_line(t)
        if spec:
            print("        %s" % spec)
        feed = _feed_line(t, project)
        if feed:
            print("        %s" % feed)
        if t.get("started_at"):
            print("        起 %s ／ 止 %s" % (t.get("started_at"), t.get("finished_at") or "-"))
        if t.get("gate_result") and t.get("status") in ("done", "failed"):
            print("        门禁：%s" % str(t["gate_result"]).replace("\n", " ")[:160])
    return 0


def cmd_next(project, data):
    for i, t in enumerate(data["tasks"]):
        if t.get("status") == "done":
            continue
        bad = _upstream(data, i)
        if bad:
            print("上游未完成：%s；%s 不可执行" % ("、".join(bad), t.get("id")), file=sys.stderr)
            return 1
        print("下一步：%s (%s)" % (_tag(i, len(data["tasks"]), t), t.get("id")))
        print("系统提示词：%s" % _sys_prompt(project, t))
        spec = _spec_line(t)
        if spec:
            print(spec)
        feed = _feed_line(t, project)
        if feed:
            print(feed)
        # next 即供料：程序直接执行规范加载器与供料读取器取全文并落凭据，
        # 执行器拿到的是规范/资料正文本身，不是一句"应读规范"路径。
        spec_text, spec_fails = _load_specs(project, t)
        if spec_fails:
            print("[规范未加载] %s" % "；".join(spec_fails), file=sys.stderr)
            return 1
        if spec_text:
            print("【本环节规范（程序直读，已落加载凭据）】\n%s" % spec_text)
        feed_text, feed_fails = _load_feeds(project, t)
        if feed_fails:
            print("[供料资料未加载] %s" % "；".join(feed_fails), file=sys.stderr)
            return 1
        if feed_text:
            print("【本环节供料资料（程序直读，已落加载凭据）】\n%s" % feed_text)
        if t.get("run"):
            print("职责：%s" % t["run"])
        return 0
    print("全部任务已完成")
    return 0


def run_one(project, data, idx):
    """执行单个节点：run → outputs → gate → 写状态。返回 0 通过 / 1 失败。"""
    n = len(data["tasks"])
    t = data["tasks"][idx]
    tag = _tag(idx, n, t)
    bad = _upstream(data, idx)
    if bad:
        print("[拒绝] %s：上游未完成 %s" % (tag, "、".join(bad)), file=sys.stderr)
        return 1
    # 链路铁律：进入即复位——本节点自身 + 其后全部回"未准备"，白名单除外。
    # 这样任何节点被 run（含 adopt 后重跑）都不会拿自身旧产物跳过职责与门禁。
    entry_reset(project, data, idx)
    ok_reset, n_reset, bad_reset = verify_entry_reset(project, data, idx)
    if not ok_reset:
        msg = "[入口复位验证未过] %s：%s" % (tag, "；".join(bad_reset))
        _write(project, data, idx, status="failed", finished_at=_now(), gate_result=msg)
        print(msg, file=sys.stderr)
        return 1
    print("[入口复位验证] 通过：%s 及其后 %d 个节点均为 pending"
          % (t.get("id"), n_reset), flush=True)
    print("\n===== %s · 执行 =====" % tag, flush=True)
    print("【系统提示词】\n%s" % _sys_prompt(project, t), flush=True)
    spec = _spec_line(t)
    if spec:
        print(spec, flush=True)
    feed = _feed_line(t, project)
    if feed:
        print(feed, flush=True)

    # 规范强闭环：程序直接执行 spec 加载器取规范全文并落加载凭据；
    # 读不到/凭据失败即拒绝本节点——执行者绕不过去，规范必须真的喂到。
    spec_text, spec_fails = _load_specs(project, t)
    if spec_fails:
        msg = "[规范未加载] %s\n%s" % (tag, "\n".join(spec_fails))
        _write(project, data, idx, status="failed", finished_at=_now(), gate_result=msg)
        print(msg, file=sys.stderr)
        return 1
    if spec_text:
        print("【本环节规范（程序直读，已落加载凭据）】\n%s" % spec_text, flush=True)

    # 供料资料程序化直读：本节点声明 feeds 时，程序直接跑各供料层加载器取程序数据
    # 全文并落加载凭据；读不到/凭据失败即拒绝本节点，确保"资料参与工作"不是空话。
    feed_text, feed_fails = _load_feeds(project, t)
    _write(project, data, idx, status="running", started_at=_now(),
           finished_at="", gate_result="", feeds_loaded=bool(_feed_commands(t, project)) and not feed_fails)
    if feed_fails:
        msg = "[供料资料未加载] %s\n%s" % (tag, "\n".join(feed_fails))
        _write(project, data, idx, status="failed", finished_at=_now(), gate_result=msg)
        print(msg, file=sys.stderr)
        return 1
    if feed_text:
        print("【本环节供料资料（程序直读，已落加载凭据）】\n%s" % feed_text, flush=True)

    ok, out = _run_cmd(project, t.get("run"))
    if not ok:
        msg = "[职责失败] %s\n%s" % (tag, out[-1500:])
        _write(project, data, idx, status="failed", finished_at=_now(), gate_result=msg)
        print(msg, file=sys.stderr)
        print("[回退] 停在第 %d 步：修本节点职责后 `reset %s` 重跑，或向上溯源。" %
              (idx + 1, t.get("id")), file=sys.stderr)
        return 1

    missing = _outputs(project, t)
    if missing:
        msg = "[产物缺失] %s：%s" % (tag, "、".join(missing))
        _write(project, data, idx, status="failed", finished_at=_now(), gate_result=msg)
        print(msg, file=sys.stderr)
        return 1

    strays, stray_problems = chain_stray.scan(project)
    if strays or stray_problems:
        msg = "[越权落盘] %s：%s%s" % (
            tag, "、".join(stray_problems),
            ("；根目录裸文件：" + "、".join(strays)) if strays else "")
        _write(project, data, idx, status="failed", finished_at=_now(), gate_result=msg)
        print(msg, file=sys.stderr)
        print("[回退] 删掉手工落盘文件或走立项/产物程序重新生成后，"
              "`reset %s` 重跑本节点。" % t.get("id"), file=sys.stderr)
        return 1

    # 门禁验真：规范/资料加载凭据必须齐，没喂到规范就不许过门禁（强闭环）。
    stamp_fails = _verify_stamps(project, t)
    if stamp_fails:
        msg = "[门禁拒绝·规范/资料未加载] %s\n%s" % (tag, "\n".join(stamp_fails))
        _write(project, data, idx, status="failed", finished_at=_now(), gate_result=msg)
        print(msg, file=sys.stderr)
        return 1

    ok, out = _run_cmd(project, t.get("gate"))
    if not ok:
        msg = "[门禁未过] %s\n%s" % (tag, out[-1500:])
        _write(project, data, idx, status="failed", finished_at=_now(), gate_result=msg)
        print(msg, file=sys.stderr)
        if _escalate(project, data, idx, out) is None:
            print("[回退] 停在第 %d 步：门禁不过，修本节点后 `reset %s` 重跑；"
                  "若根因在上游，先 `reset <上游id>` 再重跑。" %
                  (idx + 1, t.get("id")), file=sys.stderr)
        return 1

    _write(project, data, idx, status="done", finished_at=_now(), gate_result="PASS")
    _sync_index(project)
    manifest = _write_delivery_manifest(project, data, idx, gate_result="PASS")
    print("[通过] %s：门禁 PASS，状态由程序写回 done，交付验收 %s" % (tag, manifest), flush=True)
    return 0


def cmd_run(project, data, task_id=None):
    if task_id:
        for i, t in enumerate(data["tasks"]):
            if t.get("id") == task_id:
                return run_one(project, data, i)
        print("未知任务 id：%s" % task_id, file=sys.stderr)
        return 2
    for i, t in enumerate(data["tasks"]):
        if t.get("status") != "done":
            return run_one(project, data, i)
    print("全部任务已完成")
    return 0


def cmd_run_all(project, data):
    for i, t in enumerate(data["tasks"]):
        if t.get("status") == "done":
            continue
        rc = run_one(project, data, i)
        if rc != 0:
            print("\n[停止] 流水线在第 %d 步中断，不进入后续节点。" % (i + 1), file=sys.stderr)
            return rc
    print("\n[完成] 任务链全部节点通过。")
    return 0


def cmd_adopt(project, data):
    """历史项目初始化：逐节点跑门禁，通过写 done；失败停在该节点（保持 pending）。"""
    n = len(data["tasks"])
    for i, t in enumerate(data["tasks"]):
        if t.get("status") == "done":
            continue
        tag = _tag(i, n, t)
        missing = _outputs(project, t)
        ok, out = (True, "")
        # adopt 与 run 走同一条规范/资料强闭环：程序直读规范全文并落凭据，门禁前验真。
        # 历史产物也不能绕过"规范必须真的喂到执行器"这条铁律。
        _, spec_fails = _load_specs(project, t)
        if spec_fails:
            print("[停止] %s 规范未加载，未接纳：%s" % (tag, "；".join(spec_fails)), file=sys.stderr)
            return 1
        if not missing:
            stamp_fails = _verify_stamps(project, t)
            if stamp_fails:
                print("[停止] %s 门禁拒绝·规范/资料未加载，未接纳：%s"
                      % (tag, "；".join(stamp_fails)), file=sys.stderr)
                return 1
            ok, out = _run_cmd(project, t.get("gate"))
        if ok and not missing:
            _write(project, data, idx=i, status="done", started_at=_now(),
                   finished_at=_now(), gate_result="ADOPT 既有产物经门禁确认")
            _sync_index(project)
            manifest = _write_delivery_manifest(project, data, i,
                                                gate_result="ADOPT 既有产物经门禁确认")
            print("[接纳] %s（交付验收 %s）" % (tag, manifest))
        else:
            why = "缺产物 %s" % "、".join(missing) if missing else out[-400:]
            print("[停止] %s 未通过门禁，未接纳：%s" % (tag, why), file=sys.stderr)
            print("[提示] 从该节点 run 继续执行。", file=sys.stderr)
            return 1
    return 0


def cmd_reset(project, data, task_id):
    ids = [t.get("id") for t in data["tasks"]]
    if task_id not in ids:
        print("未知任务 id：%s" % task_id, file=sys.stderr)
        return 2
    start = ids.index(task_id)
    changed = _reset_range(project, data, start, len(data["tasks"]))
    print("[回退] %s 及其后 %d 个节点已复位 pending" % (task_id, changed))
    ok, checked, problems = verify_entry_reset(project, data, start)
    print("[入口复位验证] %s：%s 起 %d 个节点%s"
          % ("通过" if ok else "未过", task_id, checked,
             "" if ok else "；" + "；".join(problems)))
    return 0 if ok else 1


def cmd_verify_reset(project, data, task_id=None):
    ids = [t.get("id") for t in data["tasks"]]
    if task_id and task_id not in ids:
        print("未知任务 id：%s" % task_id, file=sys.stderr)
        return 2
    start = ids.index(task_id) if task_id else 0
    ok, checked, problems = verify_entry_reset(project, data, start)
    print("[入口复位验证] %s：%s 起 %d 个节点%s"
          % ("通过" if ok else "未过", ids[start], checked,
             "" if ok else "；" + "；".join(problems)))
    return 0 if ok else 1


def cmd_invalidate(project, data, task_id):
    """手工改过该节点产物：本节点本身 + 后续全部重置 pending，start 含本节点以重过门禁。"""
    ids = [t.get("id") for t in data["tasks"]]
    if task_id not in ids:
        print("未知任务 id：%s" % task_id, file=sys.stderr)
        return 2
    start = ids.index(task_id)
    changed = _reset_range(project, data, start, len(data["tasks"]))
    print("[失效] %s 及其后 %d 个节点已复位 pending（本节点将重过门禁）"
          % (task_id, changed))
    return 0


def cmd_sync_master(project, data):
    """返修链收尾：把本链切片节点（与主链同 id）的状态写回主链对应环节。

    状态仍只由本执行器写：读当前链 data 里 done 的节点，按 id 覆盖主链同名节点的
    status/started_at/finished_at/gate_result；主链起点之前的环节不动。
    writeback_master 是返修链专有节点，主链无同 id，跳过。
    """
    mp = os.path.join(project, MASTER_FILE)
    if not os.path.isfile(mp):
        print("缺主链 %s，无法回写" % MASTER_FILE, file=sys.stderr)
        return 2
    with open(mp, encoding="utf-8") as f:
        master = json.load(f)
    by_id = {t.get("id"): t for t in master.get("tasks", [])}
    n = 0
    for t in data["tasks"]:
        if t.get("status") != "done":
            continue
        m = by_id.get(t.get("id"))
        if m is None:            # writeback_master 等返修专有节点，主链无此 id
            continue
        for k in FIELDS:
            m[k] = t.get(k, "" if k != "status" else "pending")
        n += 1
    dst = os.path.join(project, MASTER_FILE)
    fd, tmp = tempfile.mkstemp(prefix=".chain_sync_", suffix=".tmp", dir=project)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            json.dump(master, f, ensure_ascii=False, indent=2)
            f.write("\n")
        os.replace(tmp, dst)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    print("[回写] 已从返修链同步 %d 个环节状态到主链 %s" % (n, MASTER_FILE), flush=True)
    return 0


def cmd_rename_manifests(project, data):
    """把旧命名交付验收迁移为 <步骤序号>_<任务名称>_交付验收.md（幂等）。

    旧名候选：T 序号命名、无步骤序号、序号在前「交付清单」居中（历史格式）。
    只重命名/改写任务链里已登记环节的验收文件；新名已存在且旧名也在时保留新名、删旧名，
    两份并存时保留新名、删旧名，标题行同步改为任务名称。内容标题行同步改为任务名称（序号只进文件名）。
    """
    moved = []
    for i, t in enumerate(data["tasks"]):
        new = _manifest_name(t, i)
        dst = os.path.join(project, new)
        label = _task_label(t).strip()
        # 旧名候选：T 序号、无序号任务名、序号在前交付清单居中、无序号交付验收
        old_t = "交付清单_T%d_%s.md" % (i + 1, t.get("id") or ("%02d" % (i + 1)))
        old_full = "交付清单_%s.md" % label
        old_mid = "%02d_交付清单_%s.md" % (i + 1, label)
        old_mid2 = "交付清单_%02d_%s.md" % (i + 1, label)
        old_new_nosep = "%s_交付验收.md" % label
        for old in dict.fromkeys([old_t, old_full, old_mid, old_mid2, old_new_nosep]):  # 去重且保序
            src = os.path.join(project, old)
            if not os.path.isfile(src):
                continue
            if os.path.abspath(src) == os.path.abspath(dst):
                continue
            if os.path.isfile(dst):
                os.remove(src)  # 新名已存在，删旧名，保留新名
                moved.append("%s（新名已在，删旧）" % old)
                continue
            with open(src, encoding="utf-8") as f:
                lines = f.read().splitlines()
            if lines and lines[0].startswith(("# 验收交付清单", "# 交付验收", "# 验收 ")):
                lines[0] = "# 交付验收 · %s" % label
            with open(dst, "w", encoding="utf-8", newline="\n") as f:
                f.write("\n".join(lines) + "\n")
            os.remove(src)
            moved.append("%s → %s" % (old, new))
    if moved:
        print("[迁移] " + "；".join(moved))
    else:
        print("[迁移] 无旧命名清单需要迁移")
    return 0


def cmd_refresh_manifests(project, data):
    """按当前任务链 outputs + 实际产物，重刷已 done 环节的交付验收（不改状态）。

    出图/渲染等产物在环节通过后数量才确定（如场景1~12），outputs 里是立项占位。
    本命令只重写清单文件的产物列举，不动 status/时间戳/门禁结论，幂等。
    """
    n = 0
    for i, t in enumerate(data["tasks"]):
        if t.get("status") != "done":
            continue
        gr = t.get("gate_result") or "PASS"
        name = _write_delivery_manifest(project, data, i, gate_result=gr)
        n += 1
        print("[重刷] %s → %s" % (_tag(i, len(data["tasks"]), t), name))
    print("[完成] 已重刷 %d 份交付验收" % n)
    return 0


def main():
    global CHAIN, CHAIN_PREFIX
    argv = list(sys.argv[1:])
    # --chain <文件名>：指定要跑的链文件（默认 任务链.json），可在任意位置。
    if "--chain" in argv:
        _i = argv.index("--chain")
        if _i + 1 >= len(argv):
            print("--chain 需要文件名", file=sys.stderr)
            return 2
        CHAIN = argv.pop(_i + 1)
        argv.pop(_i)
    if len(argv) < 2:
        print(__doc__, file=sys.stderr)
        return 2
    project, action = argv[0], argv[1]
    arg = argv[2] if len(argv) > 2 else None
    if not os.path.isdir(project):
        print("项目目录不存在：%s" % project, file=sys.stderr)
        return 2
    try:
        data = _load(project)
    except (RuntimeError, ValueError) as e:
        print(str(e), file=sys.stderr)
        return 2
    # 交付验收前缀从链文件读：主链无字段→空；返修链 chain_prefix=返修_。
    CHAIN_PREFIX = str(data.get("chain_prefix") or "")
    if action == "status":
        return cmd_status(project, data)
    if action == "next":
        return cmd_next(project, data)
    if action == "run":
        return cmd_run(project, data, arg)
    if action == "run-all":
        return cmd_run_all(project, data)
    if action == "adopt":
        return cmd_adopt(project, data)
    if action == "reset":
        if not arg:
            print("reset 需要任务 id", file=sys.stderr)
            return 2
        return cmd_reset(project, data, arg)
    if action == "invalidate":
        if not arg:
            print("invalidate 需要任务 id", file=sys.stderr)
            return 2
        return cmd_invalidate(project, data, arg)
    if action == "verify-reset":
        return cmd_verify_reset(project, data, arg)
    if action == "rename-manifests":
        return cmd_rename_manifests(project, data)
    if action == "refresh-manifests":
        return cmd_refresh_manifests(project, data)
    if action == "sync-master":
        return cmd_sync_master(project, data)
    print("未知子命令：%s" % action, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
