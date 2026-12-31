#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""舞蹈成片任务链统一任务入口（任务名黑盒封装）。

任务链只暴露任务名：run/gate 一律写 `task_entry.py <任务名> run|gate`。
任务名到工具、生产管线与门禁的映射封装在本文件 TASKS 表内。
"""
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
_CHAR_QC = os.path.join(SKILLS, "fxai-story-mv", "scripts", "story_char_qc.py")
_CLEAN = os.path.join(SKILLS, "fxai-project-clean", "scripts", "clean_project.py")
_PROJ_CLEAN = os.path.join(_S, "check_project_clean.py")
_OVERVIEW = os.path.join(_S, "project_overview.py")
_H3_SPEC = os.path.join(SKILLS, "fxai-h3-video-prompt", "load_h3_spec.py")
_FEEDER = os.path.join(SKILLS, "fxai-dance-design", "scripts", "load_dance_feed.py")

TASKS = {
    "理解需求": {
        "run": [],
        "gate": ["{py}", os.path.join(_NEEDS, "needs.py"), ".", "gate"],
    },
    "立项": {
        "run": [],
        "gate": ["{py}", os.path.join(_S, "chain_gate.py"), ".", "files",
                 "制作.json", "project_def.json", "任务链.json", "文件索引.json",
                 "--upstream", "intent"],
    },
    "创意供料交接": {
        "run": [],
        "gate": ["{py}", os.path.join(_D, "dance_gate.py"), "feed", "."],
    },
    "编舞方案": {
        "run": [],
        "gate": ["{py}", os.path.join(_D, "dance_gate.py"), "choreography", "."],
    },
    "卡点音轨": {
        "run": ["{py}", os.path.join(_D, "dance_bgm.py"), "."],
        "gate": ["{py}", os.path.join(_D, "dance_gate.py"), "beat", "."],
    },
    "人物图": {
        "run": [],
        "gate": ["{py}", os.path.join(_S, "chain_gate.py"), ".", "files",
                 "image/人物1.png", "--upstream", "creative_feed"],
    },
    "场景图": {
        "run": [],
        "gate": ["{py}", os.path.join(_S, "chain_gate.py"), ".", "files",
                 "image/场景1.png", "--upstream", "creative_feed"],
    },
    "H3提示词转换": {
        "run": [],
        "gate": ["{py}", os.path.join(_D, "dance_prompt_doc.py"), "."],
    },
    "渲染出片": {
        "run": ["{py}", os.path.join(_D, "dance_render.py"), "."],
        "gate": ["{py}", os.path.join(_D, "dance_gate.py"), "render", "."],
    },
    "母版生成": {
        "run": ["{py}", os.path.join("{skills}", "fxai-common", "master_build.py"), "."],
        "gate": ["{py}", os.path.join("{skills}", "fxai-common", "master_build.py"), ".", "--verify"],
    },
    "成片封装": {
        "run": ["{py}", os.path.join(_D, "dance_package.py"), "."],
        "gate": ["{py}", os.path.join(_D, "dance_gate.py"), "package", "."],
    },
    "生成封面": {
        "run": ["{py}", os.path.join(_D, "dance_cover.py"), "."],
        "gate": ["{py}", os.path.join(_D, "dance_cover.py"), ".", "--verify"],
    },
    "收尾清理": {
        "run": ["{py}", _CLEAN, ".", "--apply"],
        "gate": ["{py}", _CLEAN, ".", "--verify"],
    },
    "编排总览": {
        "run": ["{py}", _OVERVIEW, "."],
        "gate": ["{py}", _OVERVIEW, ".", "--verify"],
    },
    "验收交付": {
        "run": [],
        "gate": ["{py}", _PROJ_CLEAN, ".", "--strict"],
    },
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
    print("PASS 舞蹈成片任务入口自检：%d 个任务名，门禁齐全。" % len(TASKS))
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
