#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""任务链验收打分：按 scripts/load_std_spec.py 15 的评分表给一条任务链打分。

对 <项目>/<链文件> 逐维度评分（满分100，>=90 合格），命中一票否决直接不合格。
用法：chain_audit.py <项目> [--chain <链文件名>]
--chain 指定要验收的链文件（默认 任务链.json，如验收续跑链传 返修续跑链.json）。
退出码 0=合格 1=不合格 2=参数/项目错误。
"""
import json
import os
import re
import shlex
import sys

import chain_stray

PASS = 90
VALID_SOURCE = {"generate", "reuse", "mixed"}
CHAIN = "任务链.json"


def _load(project):
    p = os.path.join(project, CHAIN)
    if not os.path.isfile(p):
        raise RuntimeError("项目缺少 %s：%s" % (CHAIN, p))
    d = json.load(open(p, encoding="utf-8"))
    if not isinstance(d.get("tasks"), list) or not d["tasks"]:
        raise RuntimeError("任务链 tasks 必须是非空数组")
    return d


def _script_exists(cmd, project):
    """门禁命令里引用的 .py 脚本是否存在（解析引号内的路径）。"""
    paths = re.findall(r'"([^"]+\.py)"', cmd or "")
    if not paths:
        paths = [x for x in (cmd or "").split() if x.endswith(".py")]
    for p in paths:
        if not os.path.isabs(p):
            p = os.path.join(project, p)
        if not os.path.isfile(p):
            return False, os.path.basename(p)
    return True, ""


def audit(project, d):
    tasks = d["tasks"]
    ids = [t.get("id") for t in tasks]
    n = len(tasks)
    score = {"A": (0, 20, []), "B": (0, 15, []), "C": (0, 15, []),
             "D": (0, 10, []), "E": (0, 30, []), "F": (0, 5, []), "G": (0, 5, [])}
    veto = []

    # A 节点串行：id 唯一顺序明确(10) + 职责单一(10，判据=每节点至多一条 run 命令，多命令即多职责入口)
    if n > 0 and all(isinstance(x, str) and x for x in ids) and len(set(ids)) == n:
        score["A"] = (score["A"][0] + 10, 20, score["A"][2])
    else:
        score["A"][2].append("任务 id 缺失/重复")
    multi_run = [t.get("id") for t in tasks
                 if len([c for c in (t.get("run") or "").split("&&") if c.strip()]) > 1]
    if not multi_run:
        score["A"] = (score["A"][0] + 10, 20, score["A"][2])
    else:
        score["A"][2].append("节点含多条 run 命令（职责可能不单一）：%s" % "、".join(multi_run))

    # B 来源范式：每节点 source 合法(8) + 制作.json 有 *_sources 登记(7)
    bad_src = [t.get("id") for t in tasks if t.get("source") not in VALID_SOURCE]
    if not bad_src:
        score["B"] = (score["B"][0] + 8, 15, score["B"][2])
    else:
        score["B"][2].append("source 非法：%s" % "、".join(bad_src))
    making = os.path.join(project, "制作.json")
    has_sources = False
    if os.path.isfile(making):
        try:
            mj = json.load(open(making, encoding="utf-8"))
            has_sources = any(k in mj for k in ("char_sources", "scene_sources"))
        except Exception:
            pass
    if has_sources:
        score["B"] = (score["B"][0] + 7, 15, score["B"][2])
    else:
        score["B"][2].append("制作.json 未登记 char_sources/scene_sources")

    # C 职责命令：非人工节点 run 可执行命令(10) + 人工节点 run 空(5)
    run_cmds = [(t.get("id"), (t.get("run") or "").strip()) for t in tasks]
    bad_run = [i for i, r in run_cmds if r and r.startswith("<")]
    if not bad_run:
        score["C"] = (score["C"][0] + 10, 15, score["C"][2])
    else:
        score["C"][2].append("run 含占位符未替换：%s" % "、".join(bad_run))
    has_artificial = any(not r for _, r in run_cmds)
    if has_artificial:
        score["C"] = (score["C"][0] + 5, 15, score["C"][2])

    # D 产物契约：outputs 存在且相对路径(10)
    bad_out = []
    for t in tasks:
        outs = t.get("outputs") or []
        if not outs or any(os.path.isabs(o) for o in outs):
            bad_out.append(t.get("id"))
    if not bad_out:
        score["D"] = (10, 10, [])
    else:
        score["D"][2].append("outputs 缺失或绝对路径：%s" % "、".join(bad_out))

    # E 出口门禁：零空 gate(12) + 脚本存在(8) + 出图拆图/质检两节点各带门禁(10)
    empty_gate = [t.get("id") for t in tasks if not (t.get("gate") or "").strip()]
    if not empty_gate:
        score["E"] = (score["E"][0] + 12, 30, score["E"][2])
    else:
        score["E"][2].append("空 gate：%s" % "、".join(empty_gate))
        veto.append("一票否决：以下节点 gate 为空 → %s" % "、".join(empty_gate))
    missing_script = []
    for t in tasks:
        ok, name = _script_exists(t.get("gate"), project)
        if not ok:
            missing_script.append("%s(%s)" % (t.get("id"), name))
    if not missing_script:
        score["E"] = (score["E"][0] + 8, 30, score["E"][2])
    else:
        score["E"][2].append("门禁脚本不存在：%s" % "、".join(missing_script))
    # 出图节点的门禁即质检：gate 必须指向质检脚本验最终图，不单设 *_qc 节点。
    # 短剧的质检并入出图节点第二段 gate（drama_gate.py . char_qc / scene_qc），与
    # story_char_qc.py / scene_audit.py 等价：来源无关、验最终图、同一判据。
    QUALITY_GATES = ("story_char_qc.py", "scene_audit.py")
    img_tasks = [t for t in tasks if str(t.get("id") or "").endswith("_image")]
    stray_qc = [t.get("id") for t in tasks
                if str(t.get("id") or "").endswith("_qc")]  # 质检只并入出图节点门禁
    bad_img = [t.get("id") for t in img_tasks
               if not any(q in str(t.get("gate") or "")
                          for q in QUALITY_GATES + ("char_qc", "scene_qc"))]
    if stray_qc:
        score["E"][2].append("质检单设成独立节点：%s" % "、".join(stray_qc))
        veto.append("一票否决：质检须并入出图节点门禁 → %s" % "、".join(stray_qc))
    elif bad_img:
        score["E"][2].append("出图节点门禁未跑质检脚本：%s" % "、".join(bad_img))
        veto.append("一票否决：出图节点门禁须验最终图（跑质检脚本）→ %s" % "、".join(bad_img))
    else:
        score["E"] = (score["E"][0] + 10, 30, score["E"][2])

    # F 状态程序化：四字段齐全(1) + 执行痕迹(1) + 上报目标(2) + 角色(1)
    need = {"status", "started_at", "finished_at", "gate_result"}
    if all(need.issubset(set(t.keys())) for t in tasks):
        score["F"] = (score["F"][0] + 1, 5, score["F"][2])
    else:
        score["F"][2].append("节点缺状态字段（status/started_at/finished_at/gate_result）")
    traced = [t.get("id") for t in tasks if t.get("status") == "done"
              and t.get("gate_result") and t.get("finished_at")]
    if traced:
        score["F"] = (score["F"][0] + 1, 5, score["F"][2])
    else:
        score["F"][2].append("无 chain_run.py 执行痕迹（gate_result/时间戳全空）")
        veto.append("一票否决：状态无程序写入证据（疑似手工/推算）")
    missing_report = [t.get("id") for i, t in enumerate(tasks)
                      if i and not str(t.get("上报目标") or "").strip()]
    if not missing_report:
        score["F"] = (score["F"][0] + 2, 5, score["F"][2])
    else:
        score["F"][2].append("节点缺上报目标：%s" % "、".join(missing_report))
        veto.append("一票否决：节点缺上报目标 → %s" % "、".join(missing_report))
    if any(str(t.get("role") or "").strip() for t in tasks):
        score["F"] = (score["F"][0] + 1, 5, score["F"][2])
    else:
        score["F"][2].append("无节点声明 role（角色署名上报无法定位）")

    # G 交付验收：每节点写 done 的都要有 <步骤序号>_<任务名称>_交付验收.md(3) + 含四要素(2)
    # 序号与 chain_run._manifest_name 同源：任务链位置补零两位，任务名只用链上正式名
    done_no_manifest = []
    bad_manifest = []
    for i, t in enumerate(tasks):
        if t.get("status") != "done":
            continue
        label = str(t.get("name") or t.get("id") or ("%02d" % (i + 1))).strip()
        for ch in '\\/:*?"<>|':
            label = label.replace(ch, "_")
        prefix = str(d.get("chain_prefix") or "")
        mf = "%s%02d_%s_交付验收.md" % (prefix, i + 1, label)
        p = os.path.join(project, mf)
        if not os.path.isfile(p):
            done_no_manifest.append(t.get("id"))
            continue
        txt = open(p, encoding="utf-8").read()
        if not all(k in txt for k in ("来源", "交付产物", "门禁结论", "完成")):
            bad_manifest.append(t.get("id"))
    if not done_no_manifest and not bad_manifest:
        score["G"] = (5, 5, [])
    else:
        if done_no_manifest:
            score["G"][2].append("节点 done 但缺交付验收：%s" % "、".join(done_no_manifest))
        if bad_manifest:
            score["G"][2].append("交付验收缺四要素（来源/产物/结论/时间）：%s" % "、".join(bad_manifest))
        veto.append("一票否决：节点已 done 但交付验收缺失/不合格")

    total = sum(v[0] for v in score.values())
    strays, stray_problems = chain_stray.scan(project)
    if strays or stray_problems:
        veto.append("一票否决：越权落盘 → %s%s" % (
            "、".join(stray_problems),
            ("；根目录裸文件：" + "、".join(strays)) if strays else ""))
    return total, score, veto


def main():
    global CHAIN
    argv = list(sys.argv[1:])
    if "--chain" in argv:
        _i = argv.index("--chain")
        if _i + 1 >= len(argv):
            print("--chain 需要文件名", file=sys.stderr)
            return 2
        CHAIN = argv.pop(_i + 1)
        argv.pop(_i)
    if len(argv) < 1 or not os.path.isdir(argv[0]):
        print("用法：chain_audit.py <项目目录> [--chain <链文件名>]", file=sys.stderr)
        return 2
    project = argv[0]
    try:
        d = _load(project)
    except (RuntimeError, ValueError) as e:
        print(str(e), file=sys.stderr)
        return 2
    total, score, veto = audit(project, d)
    names = {"A": "节点串行", "B": "来源范式", "C": "职责命令",
             "D": "产物契约", "E": "出口门禁", "F": "状态程序化"}
    print("任务链验收：%s（共 %d 节点）" % (project, len(d["tasks"])))
    for k in ("A", "B", "C", "D", "E", "F"):
        got, full, notes = score[k]
        print("  %s %-8s %2d/%d" % (k, names[k], got, full))
        for note in notes:
            print("      - " + note)
    ok = (total >= PASS) and not veto
    print("  总分 %d/100  %s" % (total, "合格 ✓" if ok else "不合格 ✗"))
    for v in veto:
        print("  " + v)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
