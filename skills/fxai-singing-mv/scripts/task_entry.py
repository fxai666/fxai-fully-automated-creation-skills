#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""演唱式 MV 任务链统一任务入口（任务名黑盒封装）。

任务链对每个环节只暴露任务名：run/gate 一律写 `task_entry.py <任务名> run|gate`。
任务名到具体工具的映射封装在本文件 TASKS 表内，任务链配置不写工具路径；
调整某环节用哪个工具、怎么调，只改对应条目，任务链调用方式与完整性不受影响。

每个环节单一职责：一个任务名一条 run + 一条 gate；环节只做本环节的事。
渲染/字幕/封面/成片各节点是独立脚本，import 复用 singing_core 的原子函数；
singing_core 是函数库，任务链入口恒为 task_entry.py。

用法（cwd = 项目根）：
    python task_entry.py <任务名> run     执行该任务职责
    python task_entry.py <任务名> gate    验收该任务产物
    python task_entry.py --check          体检：mixed 节点 run 非空、每节点 gate 非空

占位符运行时替换：{py}=当前解释器，{song}=项目名，{skills}=技能包根；`.` 为项目根（cwd）。
退出码：0 通过；非 0 透传子进程；2 未知任务/参数。
"""
import os
import subprocess
import sys

PY = sys.executable
HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_DIR = os.path.dirname(HERE)
SKILLS = os.path.dirname(SKILL_DIR)

_S = os.path.join(SKILLS, "fxai-standard", "scripts")
_MV = HERE                                          # 本技能 scripts/（独立节点脚本在此）
_ROOT = SKILL_DIR                                   # 本技能根（旧入口/工具）
_AUDIO = os.path.join(SKILLS, "fxai-audio-align")
_FOURVIEW = os.path.join(SKILLS, "fxai-fourview-gen")
_SCENE = os.path.join(SKILLS, "fxai-scene-gen")
_CLEAN = os.path.join(SKILLS, "fxai-project-clean", "scripts")
_COMMON = os.path.join(SKILLS, "fxai-common")
_H3 = os.path.join(SKILLS, "fxai-h3-video-prompt", "scripts")
_ENGINE = os.path.join(SKILLS, "fxai-video-engine", "scripts", "video_engine.py")


def _mr_gate(review_id, *inputs):
    """全管线模型复核挂载点：程序供规范+输入，模型按规范判语义。"""
    cmd = ["{py}", os.path.join(_H3, "model_review_hook.py"), ".", review_id]
    for x in inputs:
        cmd += ["--input", x]
    return cmd


def _chain_gate(files=None, video=None, upstream=None):
    cmd = ["{py}", os.path.join(_S, "chain_gate.py"), "."]
    if files:
        cmd += ["files"] + list(files)
    elif video:
        cmd += ["video"] + list(video)
    if upstream:
        cmd += ["--upstream", upstream]
    return cmd


def _node(name, action):
    return ["{py}", os.path.join(_MV, "singing_node.py"), ".", "--stage", name, "--" + action]


TASKS = {
    "立项": {
        "run": [],
        "gate": [_chain_gate(files=["歌曲.md", "制作.json", "project_def.json", "任务链.json"],
                             upstream="理解需求")],
    },
    "写词定曲风": {
        "run": [],
        "gate": [_chain_gate(files=["歌曲.md"], upstream="立项"),
                 ["{py}", os.path.join(_MV, "music_handoff_gate.py"), ".", "--require-duration"],
                 _mr_gate("singing_lyrics", "歌曲.md")],
    },
    "出音乐与逐字对齐": {
        "run": [
            ["{py}", os.path.join(_MV, "music_duration.py"), ".", "--apply"],
            ["{py}", os.path.join(_ROOT, "gen_music.py"), "--song={song}"],
            ["{py}", os.path.join(_AUDIO, "audio_align.py"), "--song={song}"],
        ],
        "gate": [_chain_gate(files=["音乐.wav", "歌词时间轴.json", "字幕.ass"],
                             upstream="写词定曲风")],
    },
    "人物图": {
        "run": [["{py}", _ENGINE, "assets", ".", "--kind", "role", "--",
                 "--song={song}", "--lock-storyboard"]],
        # 出图节点门禁须跑质检脚本验最终图（15册一票否决）；复用剧情式通用人物图质检。
        "gate": [["{py}", os.path.join(SKILLS, "fxai-story-mv", "scripts", "story_char_qc.py"), "."]],
    },
    "场景图": {
        "run": [["{py}", _ENGINE, "assets", ".", "--kind", "scene", "--",
                 "--song={song}", "--lock-storyboard"]],
        "gate": [
            ["{py}", os.path.join(_ROOT, "scene_audit.py"), "--root", ".", "--generated", "--strict"],
            _chain_gate(files=["图片/场景1.png"], upstream="人物图"),
        ],
    },
    "演唱提示词转换": {
        "run": [_node("prompt", "run")],
        "gate": [_node("prompt", "gate"),
                 # 🔴 H3 转换通用管线节点：规则加载 + 确定性门禁 + 模型复核一次封装
                 ["{py}", os.path.join(_H3, "h3_pipeline_node.py"),
                  "--gate", ".", "--profile", "audio_driven",
                  "--review-id", "singing_h3_prompt"]],
    },
    "渲染出片": {
        "run": [_node("render", "run")],
        "gate": [_node("render", "gate")],
    },
    "烧字幕": {
        "run": [_node("subtitle", "run")],
        "gate": [_node("subtitle", "gate")],
    },
    "生成封面": {
        "run": [_node("cover", "run")],
        "gate": [_node("cover", "gate")],
    },
    "成片": {
        "run": [_node("finalize", "run")],
        "gate": [_node("finalize", "gate")],
    },
    "收尾清理": {
        "run": [["{py}", os.path.join(_CLEAN, "clean_project.py"), ".", "--apply"]],
        "gate": [["{py}", os.path.join(_CLEAN, "clean_project.py"), ".", "--verify"]],
    },
    "验收交付": {
        "run": [],
        "gate": [
            ["{py}", os.path.join(_S, "check_project_clean.py"), ".", "--strict"],
            ["{py}", os.path.join(_COMMON, "aigc_mark.py"), "成片_1280x768.mp4"],
        ],
    },
}

# 二选一输入节点（source=mixed）：指定复用/生成两条路都走这里，run 保留生成入口。
MIXED = {"人物图", "场景图"}


def selfcheck():
    bad_mixed = [k for k in sorted(MIXED) if not (TASKS.get(k, {}).get("run") or [])]
    bad_gate = [k for k, v in TASKS.items() if not (v.get("gate") or [])]
    rc = 0
    if bad_mixed:
        print("FAIL 二选一节点 run 缺生成入口：%s" % "、".join(bad_mixed), file=sys.stderr)
        rc = 1
    else:
        print("OK 二选一节点 run 均保留生成入口：%s" % "、".join(sorted(MIXED)))
    if bad_gate:
        print("FAIL 节点 gate 为空：%s" % "、".join(bad_gate), file=sys.stderr)
        rc = 1
    else:
        print("OK 全部 %d 个节点 gate 非空" % len(TASKS))
    return rc


def _resolve(proj):
    return {
        "{py}": PY,
        "{song}": os.path.basename(os.path.abspath(proj)),
        "{skills}": SKILLS,
    }


def _build(task, action, proj):
    entry = TASKS.get(task)
    if entry is None:
        raise KeyError("未知任务名：%s" % task)
    raw = entry.get(action) or []
    if not raw:
        return []
    segs = raw if (raw and isinstance(raw[0], list)) else [raw]
    rep = _resolve(proj)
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
