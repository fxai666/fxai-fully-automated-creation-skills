#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""真·通用任务链打分器：一套覆盖所有场景。

公共维度 A/C/D/E/F/G 全场景共用；"B 来源范式"的场景判据从注册表按 pipeline 取。
新增场景只需往 SCENE_SOURCE_RULES 加一条，不动打分器主体。原 chain_audit.py 保留为视频专用。

用法：chain_audit_all.py <项目> [--chain <链文件名>]
退出码 0=合格(>=90 且无一票否决) 1=不合格 2=参数/项目错误。
"""
import json
import os
import re
import sys

import chain_stray

PASS = 90
VALID_SOURCE = {"generate", "reuse", "mixed"}
CHAIN = "任务链.json"


def scene_wechat(project, d):
    """图文产线：逐对象来源登记在 rules/素材来源.json（条目含表述/来源/口径）。"""
    p = os.path.join(project, "rules", "素材来源.json")
    if not os.path.isfile(p):
        return False, "rules/素材来源.json 缺失"
    try:
        data = json.load(open(p, encoding="utf-8"))
        items = data.get("条目") or []
        ok = all(all(k in e for k in ("表述", "来源", "口径")) for e in items) and bool(items)
        return ok, ("%d 条溯源" % len(items)) if ok else "条目缺表述/来源/口径或为空"
    except Exception as e:
        return False, "素材来源.json 解析失败：%s" % e


def scene_video(project, d):
    """视频产线：逐对象来源登记在 制作.json 的 char_sources/scene_sources。"""
    p = os.path.join(project, "制作.json")
    if not os.path.isfile(p):
        return False, "制作.json 缺失"
    try:
        mj = json.load(open(p, encoding="utf-8"))
        ok = any(k in mj for k in ("char_sources", "scene_sources"))
        return ok, "制作.json 已登记来源" if ok else "制作.json 未登记 char_sources/scene_sources"
    except Exception as e:
        return False, "制作.json 解析失败：%s" % e


# 场景判据注册表：pipeline 值 → 来源范式判据。要支持新场景，加一行即可。
SCENE_SOURCE_RULES = {
    "wechat-article": scene_wechat,
}
DEFAULT_SCENE = scene_video  # 视频类各产线（MV/短剧/口播/广告等）走默认


def scene_of(d):
    return str(d.get("pipeline") or "").strip()


def _script_exists(cmd, project):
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

    if n > 0 and all(isinstance(x, str) and x for x in ids) and len(set(ids)) == n:
        score["A"] = (score["A"][0] + 10, 20, score["A"][2])
    else:
        score["A"][2].append("任务 id 缺失/重复")
    multi_run = [t.get("id") for t in tasks
                 if len([c for c in (t.get("run") or "").split("&&") if c.strip()]) > 1]
    if not multi_run:
        score["A"] = (score["A"][0] + 10, 20, score["A"][2])
    else:
        score["A"][2].append("节点含多条 run 命令：%s" % "、".join(multi_run))

    bad_src = [t.get("id") for t in tasks if t.get("source") not in VALID_SOURCE]
    if not bad_src:
        score["B"] = (score["B"][0] + 8, 15, score["B"][2])
    else:
        score["B"][2].append("source 非法：%s" % "、".join(bad_src))
    scene = scene_of(d)
    checker = SCENE_SOURCE_RULES.get(scene, DEFAULT_SCENE)
    ok_src, note = checker(project, d)
    if ok_src:
        score["B"] = (score["B"][0] + 7, 15, score["B"][2])
    else:
        score["B"][2].append("场景[%s]来源范式不过：%s" % (scene or "默认", note))

    run_cmds = [(t.get("id"), (t.get("run") or "").strip()) for t in tasks]
    bad_run = [i for i, r in run_cmds if r and r.startswith("<")]
    if not bad_run:
        score["C"] = (score["C"][0] + 10, 15, score["C"][2])
    else:
        score["C"][2].append("run 含占位符：%s" % "、".join(bad_run))
    if any(not r for _, r in run_cmds):
        score["C"] = (score["C"][0] + 5, 15, score["C"][2])

    bad_out = []
    for t in tasks:
        outs = t.get("outputs") or []
        if not outs or any(os.path.isabs(o) for o in outs):
            bad_out.append(t.get("id"))
    if not bad_out:
        score["D"] = (10, 10, [])
    else:
        score["D"][2].append("outputs 缺失或绝对路径：%s" % "、".join(bad_out))

    empty_gate = [t.get("id") for t in tasks if not (t.get("gate") or "").strip()]
    if not empty_gate:
        score["E"] = (score["E"][0] + 12, 30, score["E"][2])
    else:
        score["E"][2].append("空 gate：%s" % "、".join(empty_gate))
        veto.append("一票否决：空 gate → %s" % "、".join(empty_gate))
    missing_script = []
    for t in tasks:
        ok, name = _script_exists(t.get("gate"), project)
        if not ok:
            missing_script.append("%s(%s)" % (t.get("id"), name))
    if not missing_script:
        score["E"] = (score["E"][0] + 8, 30, score["E"][2])
    else:
        score["E"][2].append("门禁脚本不存在：%s" % "、".join(missing_script))
    QUALITY_GATES = ("story_char_qc.py", "scene_audit.py", "gzh_gate.py")
    img_tasks = [t for t in tasks if str(t.get("id") or "").endswith("_image")]
    stray_qc = [t.get("id") for t in tasks if str(t.get("id") or "").endswith("_qc")]
    bad_img = [t.get("id") for t in img_tasks
               if not any(q in (t.get("gate") or "") for q in QUALITY_GATES)]
    if stray_qc:
        score["E"][2].append("质检单设节点：%s" % "、".join(stray_qc))
        veto.append("一票否决：质检须并入出图节点门禁 → %s" % "、".join(stray_qc))
    elif bad_img:
        score["E"][2].append("出图节点门禁未验最终图：%s" % "、".join(bad_img))
        veto.append("一票否决：出图门禁须验最终图 → %s" % "、".join(bad_img))
    else:
        score["E"] = (score["E"][0] + 10, 30, score["E"][2])

    need = {"status", "started_at", "finished_at", "gate_result"}
    if all(need.issubset(set(t.keys())) for t in tasks):
        score["F"] = (score["F"][0] + 1, 5, score["F"][2])
    else:
        score["F"][2].append("节点缺状态字段")
    traced = [t.get("id") for t in tasks if t.get("status") == "done"
              and t.get("gate_result") and t.get("finished_at")]
    if traced:
        score["F"] = (score["F"][0] + 1, 5, score["F"][2])
    else:
        score["F"][2].append("无 chain_run.py 执行痕迹")
        veto.append("一票否决：状态无程序写入证据")
    missing_report = [t.get("id") for i, t in enumerate(tasks)
                      if i and not str(t.get("上报目标") or "").strip()]
    if not missing_report:
        score["F"] = (score["F"][0] + 2, 5, score["F"][2])
    else:
        score["F"][2].append("节点缺上报目标：%s" % "、".join(missing_report))
        veto.append("一票否决：缺上报目标 → %s" % "、".join(missing_report))
    if any(str(t.get("role") or "").strip() for t in tasks):
        score["F"] = (score["F"][0] + 1, 5, score["F"][2])
    else:
        score["F"][2].append("无节点声明 role（验收者）")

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
            score["G"][2].append("done 但缺交付验收：%s" % "、".join(done_no_manifest))
        if bad_manifest:
            score["G"][2].append("交付验收缺四要素：%s" % "、".join(bad_manifest))
        veto.append("一票否决：交付验收缺失/不合格")

    total = sum(v[0] for v in score.values())
    strays, stray_problems = chain_stray.scan(project)
    if strays or stray_problems:
        veto.append("一票否决：越权落盘 → %s%s" % (
            "、".join(stray_problems),
            ("；根目录裸文件：" + "、".join(strays)) if strays else ""))
    return total, score, veto, scene


def main():
    global CHAIN
    argv = list(sys.argv[1:])
    if "--chain" in argv:
        i = argv.index("--chain")
        if i + 1 >= len(argv):
            print("--chain 需要文件名", file=sys.stderr)
            return 2
        CHAIN = argv.pop(i + 1)
        argv.pop(i)
    if len(argv) < 1 or not os.path.isdir(argv[0]):
        print("用法：chain_audit_all.py <项目目录> [--chain <链文件名>]", file=sys.stderr)
        return 2
    project = argv[0]
    try:
        d = json.load(open(os.path.join(project, CHAIN), encoding="utf-8"))
        if not isinstance(d.get("tasks"), list) or not d["tasks"]:
            raise RuntimeError("任务链 tasks 必须是非空数组")
    except (RuntimeError, ValueError, IOError) as e:
        print(str(e), file=sys.stderr)
        return 2
    total, score, veto, scene = audit(project, d)
    names = {"A": "节点串行", "B": "来源范式", "C": "职责命令", "D": "产物契约",
             "E": "出口门禁", "F": "状态程序化", "G": "交付验收"}
    print("任务链验收（真·通用）·场景[%s]：%s（共 %d 节点）" %
          (scene or "默认", project, len(d["tasks"])))
    for k in ("A", "B", "C", "D", "E", "F", "G"):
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
