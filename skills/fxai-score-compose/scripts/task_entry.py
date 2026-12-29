#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""独立配乐任务链统一任务入口（任务名黑盒封装）。"""
import json
import os
import subprocess
import sys

PY = sys.executable
HERE = os.path.dirname(os.path.abspath(__file__))
SKILLS = os.path.dirname(os.path.dirname(HERE))
_S = os.path.join(SKILLS, "fxai-standard", "scripts")
_D = HERE
_NEEDS = os.path.join(SKILLS, "fxai-understand-needs", "scripts")
_CLEAN = os.path.join(SKILLS, "fxai-project-clean", "scripts", "clean_project.py")
_COMPOSE = os.path.join(_D, "score_compose.py")
_GATE = os.path.join(_D, "score_gate.py")

TASKS = {
    "理解需求": {"run": [], "gate": ["{py}", os.path.join(_NEEDS, "needs.py"), ".", "gate"]},
    "立项": {"run": [], "gate": ["{py}", os.path.join(_S, "chain_gate.py"), ".", "files",
                               "制作.json", "project_def.json", "任务链.json", "文件索引.json",
                               "--upstream", "intent"]},
    "场景选型": {"run": [], "gate": ["{py}", _GATE, "scene", "."]},
    "配乐规格": {"run": ["{py}", _COMPOSE, ".", "--spec-only"],
               "gate": ["{py}", _GATE, "spec", "."]},
    "音轨生成": {"run": ["{py}", _COMPOSE, "."],
               "gate": ["{py}", _GATE, "audio", "."]},
    "音质验收": {"run": [], "gate": ["{py}", _GATE, "audio", "."]},
    "收尾清理": {"run": ["{py}", _CLEAN, "--apply"], "gate": ["{py}", _CLEAN, "--verify"]},
    "验收交付": {"run": [], "gate": ["{py}", os.path.join(_S, "check_project_clean.py"), "--strict"]},
}


def entry(name, action):
    if name not in TASKS:
        print("FAIL 未知任务名：%s" % name, file=sys.stderr)
        return 2
    cmd = [c.replace("{py}", PY).replace("{skills}", SKILLS)
           for c in TASKS[name].get(action) or []]
    if not cmd:
        return 0
    print("RUN " + " ".join('"%s"' % c for c in cmd))
    return subprocess.call(cmd)


def check():
    bad = [n for n, v in TASKS.items() if not v.get("gate")]
    if bad:
        print("FAIL 缺门禁：" + ",".join(bad), file=sys.stderr)
        return 1
    print("PASS 独立配乐任务入口自检：%d 个任务名，门禁齐全。" % len(TASKS))
    return 0


def main():
    a = sys.argv[1:]
    if a == ["--check"]:
        return check()
    if len(a) != 2 or a[1] not in ("run", "gate"):
        print("用法：task_entry.py <任务名> run|gate | --check", file=sys.stderr)
        return 2
    return entry(a[0], a[1])


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
