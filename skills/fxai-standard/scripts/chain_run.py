#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""创作任务链执行器：按任务链逐节点执行，程序当场写回状态（唯一状态写入者）。

范式（每个环节同构）：来源入(生成/指定复用) → 职责(run) → 门禁出(gate，即验收) → 交付验收落盘。
- 逐节点：报「任务名称」→ 跑 run → 查 outputs → 跑 gate → 写 status → 落交付验收。
- 系统提示词：每次向执行模型递请求（status/next/run）都输出 SYS_PROMPT + 用户原始需求（需求.md），
  让模型先完整理解意图/目标/注意事项再创作；节点可用 sys_prompt 字段覆盖默认文案。
- 通过：status=done + 时间戳 + 门禁结论 + <步骤序号>_<任务名称>_交付验收.md；才允许进下一节点。
- 门禁不过：status=failed + 门禁结论，停在该节点，打印回退重修/向上溯源提示。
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
  rename-manifests    把旧命名交付验收迁移为「<步骤序号>_<任务名称>_交付验收.md」（幂等）
  refresh-manifests   按 outputs + 实际产物重刷已 done 环节的交付验收（不改状态，产物数量事后确定时用）
  sync-master         返修链收尾：把本链 done 节点状态按 id 写回主链 任务链.json（起点前环节不动）

交付验收前缀从链文件的 chain_prefix 字段读（主链空、返修链 返修_）。
退出码：0 通过/完成；1 门禁未过或前序未完成；2 参数/项目错误。
"""
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime

import file_index as fi

CHAIN = "任务链.json"
CHAIN_PREFIX = ""          # 交付验收前缀，从链文件 chain_prefix 读；主链为空
MASTER_FILE = "任务链.json"
FIELDS = ("status", "started_at", "finished_at", "gate_result")

# 默认系统提示词：程序即规则——把「第一步完整理解用户需求」固化进执行器，
# 每次向执行模型发起请求（status/next/run）时，把它连同用户原始需求一起递出去。
# 节点可用 sys_prompt 字段覆盖；未声明的默认用本段。
SYS_PROMPT = (
    "你是创作执行者。动手前先完整理解用户的创作需求，再开始创作。"
    "理解要回答清楚：①用户想要什么（题材/主角/故事/情绪/成片形态）；"
    "②想达到什么目的（用途/受众/要传达的核心）；"
    "③注意事项与硬约束（时长/画幅/禁忌/必须出现的元素）。"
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
    for t in data["tasks"]:
        for k in FIELDS:
            t.setdefault(k, "" if k != "status" else "pending")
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
    return [o for o in (task.get("outputs") or [])
            if not os.path.isfile(fi.path(project, o))]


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
    # 返修链用独立前缀（从链文件 chain_prefix 读），避免与主链同序号+同名任务覆盖交付验收。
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
    outs = _expand_images(project, t.get("outputs") or [])
    if not outs:
        lines.append("（本环节无落盘产物）")
    for rel in outs:
        p = fi.path(project, rel)
        if os.path.isfile(p):
            shown = fi.resolve(project, rel)   # 展示物理名（改名后即带序号名）
            lines.append("- `%s` — %d 字节" % (shown, os.path.getsize(p)))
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
    print("\n===== %s · 执行 =====" % tag, flush=True)
    print("【系统提示词】\n%s" % _sys_prompt(project, t), flush=True)
    spec = _spec_line(t)
    if spec:
        print(spec, flush=True)
    _write(project, data, idx, status="running", started_at=_now(),
           finished_at="", gate_result="")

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

    ok, out = _run_cmd(project, t.get("gate"))
    if not ok:
        msg = "[门禁未过] %s\n%s" % (tag, out[-1500:])
        _write(project, data, idx, status="failed", finished_at=_now(), gate_result=msg)
        print(msg, file=sys.stderr)
        print("[回退] 停在第 %d 步：门禁不过，修本节点后 `reset %s` 重跑；"
              "若根因在上游，先 `reset <上游id>` 再重跑。" %
              (idx + 1, t.get("id")), file=sys.stderr)
        return 1

    _write(project, data, idx, status="done", finished_at=_now(), gate_result="PASS")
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
        if not missing:
            ok, out = _run_cmd(project, t.get("gate"))
        if ok and not missing:
            _write(project, data, idx=i, status="done", started_at=_now(),
                   finished_at=_now(), gate_result="ADOPT 既有产物经门禁确认")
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
    for i in range(start, len(data["tasks"])):
        _write(project, data, i, status="pending", started_at="",
               finished_at="", gate_result="")
    print("[回退] %s 及其后 %d 个节点已重置 pending" %
          (task_id, len(data["tasks"]) - start))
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
    避免两份并存造成歧义。内容标题行同步改为任务名称（序号只进文件名）。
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
