#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""短剧任务链统一任务入口。

任务链对每个环节只暴露任务名：run/gate 一律写 `task_entry.py <任务名> run|gate`。
任务名到具体工具的映射封装在本文件 TASKS 表内，任务链配置不写工具路径；
调整某环节的工具只改对应条目，任务链调用方式与完整性不受影响。

用法（cwd = 集目录）：
    python task_entry.py <任务名> run     执行该任务职责
    python task_entry.py <任务名> gate    验收该任务产物
    python task_entry.py --check          体检：环节表齐全、各环节 gate 全非空

占位符在运行时替换：{py}=当前解释器，{skills}=技能包根；`.` 为集目录（cwd）。
创作环节由执行器按 spec 驱动、run 为空；cleanup 为程序化固定动作、run 落生成入口。
退出码：0 通过；非 0 透传子进程；2 未知任务/参数。
"""
import json
import os
import subprocess
import sys

PY = sys.executable
HERE = os.path.dirname(os.path.abspath(__file__))
SKILLS = os.path.dirname(HERE)

_NEED = os.path.join(SKILLS, "fxai-understand-needs", "scripts")
_CLEAN = os.path.join(SKILLS, "fxai-project-clean", "scripts")
_ENGINE = os.path.join(SKILLS, "fxai-video-engine", "scripts", "video_engine.py")


def _gate(name):
    return ["{py}", os.path.join(HERE, "drama_gate.py"), ".", name]


TASKS = {
    "intent": {"run": [],
               "gate": ["{py}", os.path.join(_NEED, "needs.py"), ".", "gate"]},
    "init": {"run": [], "gate": _gate("init")},
    "storyboard": {"run": [], "gate": _gate("storyboard")},
    "char_image": {"run": [], "gate": [_gate("char_image"), _gate("char_qc")]},
    "scene_image": {"run": [], "gate": [_gate("scene_image"), _gate("scene_qc")]},
    # 兼容建链脚本 gate 字段里显式拼出的独立质检命令（drama_init 会在环节 gate 后追加 && char_qc/scene_qc）。
    "char_qc": {"run": [], "gate": _gate("char_qc")},
    "scene_qc": {"run": [], "gate": _gate("scene_qc")},
    "h3_prompt": {"run": [], "gate": _gate("h3_prompt")},
    "prompt": {"run": [], "gate": _gate("prompt")},
    "render": {"run": [], "gate": _gate("render")},
    "post": {"run": [], "gate": _gate("post")},
    "cleanup": {"run": ["{py}", os.path.join(_CLEAN, "clean_project.py"), ".", "--apply"],
                "gate": ["{py}", os.path.join(_CLEAN, "clean_project.py"), ".", "--verify"]},
    "deliver": {"run": [], "gate": _gate("deliver")},
}


def _expression(project):
    """链级表达方式：任务链.json 优先、制作.json 兜底；无则内置台词。"""
    for fn in ("任务链.json", "制作.json"):
        p = os.path.join(project, fn)
        try:
            with open(p, encoding="utf-8") as f:
                v = str((json.load(f) or {}).get("expression") or "").strip()
            if v:
                return v
        except Exception:
            continue
    return "内置台词"


# 按表达方式分流链内执行体：外置语音下「字幕封面」环节先经公共引擎 audio 生成/对齐旁白
EXPRESSION_TASKS = {
    "外置语音": {
        "post": {"run": ["{py}", _ENGINE, "audio", ".", "--expression", "外置语音"]},
    },
}


def selfcheck():
    """体检：环节表齐全、各环节 gate 全非空（零裸奔），缺项即拦截。"""
    bad = [k for k, v in TASKS.items() if not (v.get("gate") or [])]
    if bad:
        print("FAIL 环节 gate 为空（裸奔）：%s" % "、".join(sorted(bad)), file=sys.stderr)
        return 1
    print("OK 环节 %d 个，gate 全非空" % len(TASKS))
    return 0


def _resolve():
    return {"{py}": PY, "{skills}": SKILLS}


def _build(task, action, proj=None):
    entry = dict(TASKS.get(task) or {})
    if not entry:
        raise KeyError("未知任务名：%s" % task)
    if proj:
        entry.update(EXPRESSION_TASKS.get(_expression(proj), {}).get(task) or {})
    raw = entry.get(action) or []
    if not raw:
        return []
    segs = raw if (raw and isinstance(raw[0], list)) else [raw]
    rep = _resolve()
    out = []
    for seg in segs:
        built = []
        for a in seg:
            token = a
            for k, v in rep.items():
                token = token.replace(k, v)
            built.append(token)
        out.append(built)
    return out


def main():
    argv = sys.argv[1:]
    if argv and argv[0] in ("--check", "check"):
        return selfcheck()
    if len(argv) < 2 or argv[1] not in ("run", "gate"):
        print("用法：task_entry.py <任务名> run|gate；task_entry.py --check", file=sys.stderr)
        return 2
    task, action = argv[0], argv[1]
    proj = os.getcwd()
    try:
        cmds = _build(task, action, proj)
    except KeyError as e:
        print(str(e), file=sys.stderr)
        return 2
    for cmd in cmds:
        r = subprocess.run(cmd, cwd=proj)
        if r.returncode != 0:
            return r.returncode
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
