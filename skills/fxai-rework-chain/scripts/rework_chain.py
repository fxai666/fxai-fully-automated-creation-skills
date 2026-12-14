#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""返修链（fxai-rework-chain）唯一实现：主链「环节级切片向后跑」。

返修 = 改了主链某个上游环节（提示词 / 场景设计 / 表演卡表情 / 人物图……），
从该环节（start_node）起把它到末尾（end_node，默认末节点）切成一条返修链：
每个节点沿用主链自身的 run / gate / outputs / spec，状态重置 pending，逐环门禁 +
交付验收，跑完把切片状态回写主链（sync-master）。起点之前的环节不重做。

边界：渲染节点的「全量 / 指定场景 / 区间 / 续跑 / 单镜」是**渲染环节自己的提交方式**
（fxai-common/rework.plan_mode 唯一实现），不是返修、不建本链。本链解决的是
「上游产物改了、下游要跟着重跑」；纯渲染提交走渲染脚本的提交参数。

参数 返修参数.json（入口技能生成）：
  title              项目名（链标题用）
  start_node         必填，主链 task id（如 lyrics/scene/storyboard/char_image/scene_image）
  end_node           可选，默认主链末节点；只返修到某环节为止时填
  reason             返修原因（提示词/场景/表情……），写进链 note
  overrides          {主链节点id: {run, gate}}；起点是人工环节时把 run 覆盖为空，
                     由执行者改文本后只过门禁

产出：返修链.json（chain_run.py --chain 返修链.json 可直接跑），交付验收前缀 返修_。

用法：
  python rework_chain.py <项目> nodes     # 列主链环节 id/name（挑 start_node）
  python rework_chain.py <项目> start <环节id> [--end-node id] [--reason 原因]
                                            # 通用入口：写 返修参数.json 并建链（任意环节）
  python rework_chain.py <项目> build     # 按现有 返修参数.json 切片生成 返修链.json
  python rework_chain.py <项目> plan      # 打印切片范围（排障）
"""
import copy
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILLS = os.path.dirname(os.path.dirname(HERE))   # skills/

MASTER_FILE = "任务链.json"
CHAIN_FILE = "返修链.json"
PARAM_FILE = "返修参数.json"
CHAIN_PREFIX = "返修_"
RESET_FIELDS = ("status", "started_at", "finished_at", "gate_result")


def _p(project, name):
    return os.path.join(project, name)


def _find_script(rel):
    """在 skills/ 及更上层找脚本绝对路径（rel 如 fxai-standard/scripts/chain_run.py）。"""
    d = HERE
    for _ in range(6):
        c = os.path.join(d, rel.replace("/", os.sep))
        if os.path.isfile(c):
            return c
        d = os.path.dirname(d)
    raise RuntimeError("未找到技能脚本：%s" % rel)


def load_master(project):
    p = _p(project, MASTER_FILE)
    if not os.path.isfile(p):
        raise RuntimeError("缺主链 %s" % MASTER_FILE)
    d = json.load(open(p, encoding="utf-8"))
    if not isinstance(d.get("tasks"), list) or not d["tasks"]:
        raise RuntimeError("%s.tasks 必须非空" % MASTER_FILE)
    return d


def load_params(project):
    p = _p(project, PARAM_FILE)
    if not os.path.isfile(p):
        raise RuntimeError("缺 %s（返修链参数文件）" % PARAM_FILE)
    d = json.load(open(p, encoding="utf-8"))
    if not str(d.get("start_node") or "").strip():
        raise RuntimeError("%s 缺 start_node（返修起点环节 id）" % PARAM_FILE)
    return d


def _slice(project, d):
    """返回 (master, 切片下标起, 切片下标止)，并校验 start/end 环节存在。"""
    m = load_master(project)
    ids = [t.get("id") for t in m["tasks"]]
    s = d["start_node"]
    if s not in ids:
        raise RuntimeError("start_node=%s 不在主链环节 %s" % (s, "、".join(str(i) for i in ids)))
    si = ids.index(s)
    e = d.get("end_node")
    if e:
        if e not in ids:
            raise RuntimeError("end_node=%s 不在主链环节" % e)
        ei = ids.index(e)
        if ei < si:
            raise RuntimeError("end_node 在 start_node 之前")
    else:
        ei = len(ids) - 1
    return m, si, ei


def judge(project):
    """切片范围（起点环节 → 终点环节），供排障与链 note。"""
    d = load_params(project)
    m, si, ei = _slice(project, d)
    ids = [t.get("id") for t in m["tasks"]]
    names = [t.get("name") for t in m["tasks"]]
    return {
        "start_node": d["start_node"], "end_node": ids[ei],
        "slice": ids[si:ei + 1], "slice_names": names[si:ei + 1],
        "reason": d.get("reason") or "",
    }


def nodes(project):
    """列主链环节，供入口/执行者挑 start_node。"""
    m = load_master(project)
    print("主链环节（挑 start_node / end_node 用 task id）：")
    for i, t in enumerate(m["tasks"]):
        print("  %2d  %-14s %s" % (i + 1, t.get("id") or "-", t.get("name") or "-"))
    return 0


def start(project, start_node, end_node="", reason=""):
    """通用返修入口：从任意环节起写 返修参数.json 并建链。

    人工环节（主链 run 为空，如叙事歌词/场景设计/逐镜表演）：执行者改文本后只过门禁，
    向后各环节沿用主链 run/gate 自动重跑。渲染提交方式（全量/场景/区间/续跑/单镜）
    不在此处——它是渲染脚本自己的参数，返修链切片到 render 时沿用主链 run 全量重渲。
    """
    m = load_master(project)
    ids = [t.get("id") for t in m["tasks"]]
    if start_node not in ids:
        raise RuntimeError("start_node=%s 不在主链环节 %s" % (start_node, "、".join(str(i) for i in ids)))
    if end_node and end_node not in ids:
        raise RuntimeError("end_node=%s 不在主链环节" % end_node)
    param = {
        "title": os.path.basename(project),
        "start_node": start_node,
        "reason": reason or ("从「%s」返修" % start_node),
    }
    if end_node:
        param["end_node"] = end_node
    pp = _p(project, PARAM_FILE)
    with open(pp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(param, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print("[返修] 已写 %s：起点=%s，终点=%s"
          % (pp, start_node, end_node or "主链末节点"), flush=True)
    return build(project)


def build(project):
    """把主链从 start_node 到 end_node 切成返修链，写 返修链.json。"""
    d = load_params(project)
    j = judge(project)
    m, si, ei = _slice(project, d)
    overrides = d.get("overrides") or {}
    py = sys.executable
    cr = _find_script("fxai-standard/scripts/chain_run.py")

    tasks = []
    for t in m["tasks"][si:ei + 1]:
        nt = copy.deepcopy(t)
        for k in RESET_FIELDS:
            nt[k] = "pending" if k == "status" else ""
        ov = overrides.get(t.get("id")) or {}
        for k in ("run", "gate"):
            if k in ov:
                nt[k] = ov[k]
        nt["spec"] = nt.get("spec") or ["fxai-rework-chain/SKILL.md"]
        tasks.append(nt)

    slice_ids = ",".join(str(t.get("id")) for t in tasks)
    sync_run = subprocess.list2cmdline([py, "-B", cr, os.path.abspath(project),
                                        "--chain", CHAIN_FILE, "sync-master"])
    sync_gate = subprocess.list2cmdline([
        py, "-B", "-c",
        "import json,sys; d=json.load(open(sys.argv[1],encoding='utf-8')); "
        "ids=sys.argv[2].split(','); m={t.get('id'):t for t in d['tasks']}; "
        "bad=[i for i in ids if (m.get(i) or {}).get('status')!='done']; "
        "assert not bad, '主链未回写完成: '+','.join(bad); print('主链回写完成')",
        os.path.join(project, MASTER_FILE), slice_ids,
    ])
    tasks.append({
        "id": "writeback_master", "name": "回写主链", "source": "generate",
        "run": sync_run, "outputs": [MASTER_FILE], "gate": sync_gate,
        "status": "pending", "started_at": "", "finished_at": "", "gate_result": "",
        "spec": ["fxai-rework-chain/SKILL.md"],
    })

    chain = {
        "title": "%s · 返修（%s）" % (d.get("title") or os.path.basename(project),
                                     j["start_node"]),
        "chain_file": CHAIN_FILE,
        "chain_prefix": CHAIN_PREFIX,
        "mode": "环节返修",
        "start_node": j["start_node"],
        "end_node": j["end_node"],
        "reason": j["reason"],
        "note": ("返修链＝主链环节级切片 %s → %s（共 %d 节点）；前面环节不动，"
                 "改完从起点向后逐环重跑；跑完回写主链。"
                 % (j["start_node"], j["end_node"], len(tasks) - 1)),
        "tasks": tasks,
    }
    out = _p(project, CHAIN_FILE)
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        json.dump(chain, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print("[返修链] 生成 %s：起点=%s，切片 %s（%d 节点）+ 回写主链"
          % (out, j["start_node"], " → ".join(j["slice"]), len(tasks) - 1), flush=True)
    return out


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    if len(sys.argv) < 3:
        print(__doc__, file=sys.stderr)
        sys.exit(2)
    project, action = os.path.abspath(sys.argv[1]), sys.argv[2]
    if action == "nodes":
        sys.exit(nodes(project))
    if action == "build":
        build(project)
        sys.exit(0)
    if action == "plan":
        print(json.dumps(judge(project), ensure_ascii=False, indent=2))
        sys.exit(0)
    if action == "start":
        # start <环节id> [--end-node <id>] [--reason <原因>]
        if len(sys.argv) < 4:
            print("用法：rework_chain.py <项目> start <环节id> [--end-node id] "
                  "[--reason 原因]", file=sys.stderr)
            sys.exit(2)
        sn = sys.argv[3]
        opts = sys.argv[4:]
        en, reason = "", ""
        i = 0
        while i < len(opts):
            if opts[i] == "--end-node" and i + 1 < len(opts):
                en = opts[i + 1]; i += 2
            elif opts[i] == "--reason" and i + 1 < len(opts):
                reason = opts[i + 1]; i += 2
            else:
                print("未知/缺值参数：%s" % opts[i], file=sys.stderr)
                sys.exit(2)
        start(project, sn, end_node=en, reason=reason)
        sys.exit(0)
    print("未知动作：%s" % action, file=sys.stderr)
    sys.exit(2)
