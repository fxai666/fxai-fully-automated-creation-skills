#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""创作任务链门禁：串行递进——前序任务的产物齐全且门禁通过，才允许进入后续任务。

完成判据实时校验：产物文件存在 + gate 命令退出码 0，不依赖手工勾选状态。
子命令：status（列状态）/ next（下一个可执行任务）/ gate <任务id>（校验指定任务）。
退出码：0 通过；1 前序未完成或门禁未过；2 项目/参数错误。
"""
import argparse
import json
import os
import subprocess
import sys

CHAIN_FILE = "任务链.json"


def _load(project):
    p = os.path.join(project, CHAIN_FILE)
    if not os.path.isfile(p):
        raise RuntimeError("项目缺少 %s：%s" % (CHAIN_FILE, p))
    with open(p, encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data.get("tasks"), list) or not data["tasks"]:
        raise RuntimeError("%s 的 tasks 必须是非空数组" % p)
    return data


def _outputs_ok(project, task):
    missing = [o for o in (task.get("outputs") or [])
               if not os.path.exists(os.path.join(project, o))]
    return (not missing), missing


def _gate_ok(project, task):
    cmd = (task.get("gate") or "").strip()
    if not cmd:
        return True, ""
    try:
        r = subprocess.run(cmd, shell=True, cwd=project,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           universal_newlines=True, timeout=600)
    except Exception as e:
        return False, "门禁执行失败：%s" % e
    return (r.returncode == 0), (r.stdout or "").strip()


def evaluate(project, data):
    """逐任务评估，返回 [(task, done, missing, gate_msg)]。"""
    out = []
    for t in data["tasks"]:
        ok_o, missing = _outputs_ok(project, t)
        ok_g, gate_msg = _gate_ok(project, t)
        out.append((t, ok_o and ok_g, missing, gate_msg))
    return out


def cmd_status(project, data):
    rows = evaluate(project, data)
    for t, done, missing, gate_msg in rows:
        flag = "完成" if done else "未完成"
        print("[%s] %s (%s)" % (flag, t.get("name") or t.get("id"), t.get("id")))
        if missing:
            print("    缺产物：" + "、".join(missing))
        if gate_msg and not done:
            print("    门禁：" + gate_msg[:200])
    return 0


def cmd_next(project, data):
    rows = evaluate(project, data)
    for i, (t, done, missing, gate_msg) in enumerate(rows):
        if done:
            continue
        prev = [r[0].get("id") for r in rows[:i] if not r[1]]
        if prev:
            print("前序任务未完成：%s；当前任务 %s 不可领取" %
                  ("、".join(prev), t.get("id")), file=sys.stderr)
            return 1
        print("下一步任务：%s (%s)" % (t.get("name") or t.get("id"), t.get("id")))
        if t.get("run"):
            print("执行：" + t["run"])
        return 0
    print("全部任务已完成")
    return 0


def cmd_gate(project, data, task_id):
    rows = evaluate(project, data)
    for t, done, missing, gate_msg in rows:
        if t.get("id") != task_id:
            continue
        if not done:
            if missing:
                print("缺产物：" + "、".join(missing), file=sys.stderr)
            if gate_msg:
                print("门禁：" + gate_msg[:200], file=sys.stderr)
            return 1
        print("任务 %s 通过" % task_id)
        return 0
    print("未知任务 id：%s" % task_id, file=sys.stderr)
    return 2


def main():
    ap = argparse.ArgumentParser(description="创作任务链门禁")
    ap.add_argument("project", help="项目目录")
    ap.add_argument("action", choices=["status", "next", "gate"])
    ap.add_argument("task_id", nargs="?", help="gate 动作的任务 id")
    args = ap.parse_args()
    if not os.path.isdir(args.project):
        print("项目目录不存在：%s" % args.project, file=sys.stderr)
        return 2
    try:
        data = _load(args.project)
    except (RuntimeError, ValueError) as e:
        print(str(e), file=sys.stderr)
        return 2
    if args.action == "status":
        return cmd_status(args.project, data)
    if args.action == "next":
        return cmd_next(args.project, data)
    if not args.task_id:
        print("gate 动作需要任务 id", file=sys.stderr)
        return 2
    return cmd_gate(args.project, data, args.task_id)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
