#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""剧情 MV 任务链统一任务入口。

任务链对每个环节只暴露任务名：run/gate 一律写 `task_entry.py <任务名> run|gate`。
任务名到具体工具的映射封装在本文件 TASKS 表内，任务链配置不写工具路径；
调整某环节的工具只改对应条目，任务链调用方式与完整性不受影响。

用法（cwd = 项目根）：
    python task_entry.py <任务名> run     执行该任务职责
    python task_entry.py <任务名> gate    验收该任务产物
    python task_entry.py --check          体检：mixed 二选一节点 run 均保留生成入口

占位符在运行时替换：{py}=当前解释器，{song}=项目名，{skills}=技能包根；`.` 为项目根（cwd）。
二选一输入：source=mixed 的节点（人物/道具/场景图）指定复用或生成由生成脚本内部判定，
入口只透传参数、run 不得写空（详见 fxai-standard 规范 14）。
退出码：0 通过；非 0 透传子进程；2 未知任务/参数。
"""
import json
import os
import subprocess
import sys

PY = sys.executable
HERE = os.path.dirname(os.path.abspath(__file__))
SKILLS = os.path.dirname(os.path.dirname(HERE))

_S = os.path.join(SKILLS, "fxai-standard", "scripts")
_MV = os.path.join(SKILLS, "fxai-story-mv", "scripts")
_FV = os.path.join(SKILLS, "fxai-fourview-gen")
_PIPE = os.path.join(SKILLS, "fxai-singing-mv")
_SCENE = os.path.join(SKILLS, "fxai-scene-gen")
_H3 = os.path.join(SKILLS, "fxai-h3-video-prompt", "scripts")
_NEED = os.path.join(SKILLS, "fxai-understand-needs", "scripts")
_CLEAN = os.path.join(SKILLS, "fxai-project-clean", "scripts")
_COMMON = os.path.join(SKILLS, "fxai-common")
_ENGINE = os.path.join(SKILLS, "fxai-video-engine", "scripts", "video_engine.py")


def _chain_gate(*args):
    return ["{py}", os.path.join(_S, "chain_gate.py"), "."] + list(args)


def _post(stage):
    return ["{py}", os.path.join(_MV, "story_post.py"), ".", "--stage", stage]


def _mr_gate(review_id, *inputs):
    """全管线模型复核挂载点：程序供规范+输入，模型按规范判语义，程序验覆盖度阻断。"""
    cmd = ["{py}", os.path.join(_H3, "model_review_hook.py"), ".", review_id]
    for x in inputs:
        cmd += ["--input", x]
    return cmd


TASKS = {
    "intent": {
        "run": [],
        "gate": ["{py}", os.path.join(_NEED, "needs.py"), ".", "gate"],
    },
    "init": {
        "run": [],
        "gate": _chain_gate("files", "歌曲.md", "制作.json", "project_def.json",
                            "任务链.json", "--upstream", "intent"),
    },
    "lyrics": {
        "run": [],
        "gate": _chain_gate("lyrics", "歌曲.md", "--upstream", "init"),
    },
    "music": {
        "run": [],
        "gate": _chain_gate("files", "音乐.wav", "歌词时间轴.json", "字幕.ass",
                            "--upstream", "lyrics"),
    },
    "blueprint": {
        "run": [],
        "gate": [
            ["{py}", os.path.join(_MV, "story_blueprint_gate.py"), "."],
            _mr_gate("mv_blueprint", "总纲.md", "场景清单.md"),
        ],
    },
    "scene": {
        "run": [["{py}", os.path.join(_MV, "story_scene_design.py"), "--plan", "."]],
        "gate": [
            ["{py}", os.path.join(_MV, "story_scene_design.py"), "--check", "."],
            ["{py}", os.path.join(_MV, "story_cinematography_gate.py"), "."],
            _mr_gate("mv_scene", "场景清单.md", "场景素材.md"),
        ],
    },
    "storyboard": {
        "run": [],
        "gate": [
            ["{py}", os.path.join(_MV, "story_storyboard_gate.py"), "."],
            _mr_gate("mv_storyboard", "分镜剧本.md"),
        ],
    },
    "char_image": {
        # mixed 二选一输入节点：run 必须保留生成入口。
        # 指定复用 vs 生成的判定在 gen_role.py 内部读 cast_reuse 完成，入口只透传参数；
        # 这里若写空，进入/复位重跑时二选一执行入口消失，gate 会拿旧产物假通过。
        "run": ["{py}", _ENGINE, "assets", ".", "--kind", "role", "--",
                "--song={song}", "--lock-storyboard"],
        "gate": [
            ["{py}", os.path.join(_MV, "story_char_qc.py"), "."],
            ["{py}", os.path.join(_FV, "charview_gate.py"), "."],
        ],
    },
    "prop_image": {
        "run": ["{py}", _ENGINE, "assets", ".", "--kind", "prop", "--",
                "--song={song}", "--lock-storyboard"],
        "gate": ["{py}", os.path.join(_MV, "story_prop_gate.py"), "."],
    },
    "scene_image": {
        # mixed 二选一输入节点：run 必须保留生成入口。
        # 指定复用 vs 生成的判定在 gen_scene.py 内部读制作.json 的场景来源完成；
        # 这里若写空，进入/复位重跑时二选一执行入口消失，gate 会拿旧产物假通过。
        "run": ["{py}", _ENGINE, "assets", ".", "--kind", "scene", "--",
                "--song={song}", "--lock-storyboard"],
        "gate": ["{py}", os.path.join(_PIPE, "scene_audit.py"),
                 "--root", ".", "--generated", "--strict"],
    },
    "h3_prompt": {
        "run": ["{py}", _ENGINE, "prompt", ".", "--model", "H3"],
        # 🔴 H3 转换通用管线节点：规则加载 + 确定性门禁 + 模型复核一次封装，任务链不自行判断
        "gate": [["{py}", os.path.join(_H3, "h3_pipeline_node.py"),
                  "--gate", ".", "--profile", "narrative", "--review-id", "mv_prompt"]],
    },
    "render": {
        # 渲染必须真实重跑：分镜/H3 时间轴改了，参考图没变时旧 PID 会被复用拿回旧画面。
        # 封装 run 不得写空，否则进入/复位重渲时什么都不做、gate 拿旧母版假通过。
        "run": ["{py}", os.path.join(_MV, "story_render_shortdrama.py"), "."],
        "gate": ["{py}", os.path.join(_MV, "story_render_gate.py"), "."],
    },
    "strip_audio": {
        "run": _post("strip-audio"),
        "gate": _post("strip-audio-gate"),
    },
    "sfx": {
        "run": _post("gen-sfx"),
        "gate": _post("gen-sfx-gate"),
    },
    "merge_audio": {
        "run": _post("merge-audio"),
        "gate": _post("merge-audio-gate"),
    },
    "audio_review": {
        "run": [],
        "gate": _post("review-gate"),
    },
    "burn_subtitle": {
        "run": _post("burn-subtitle"),
        "gate": _post("burn-subtitle-gate"),
    },
    "cover": {
        "run": _post("cover"),
        "gate": _post("cover-gate"),
    },
    "finalize": {
        "run": _post("finalize"),
        "gate": _post("finalize-gate"),
    },
    "cleanup": {
        "run": ["{py}", os.path.join(_CLEAN, "clean_project.py"), ".", "--apply"],
        "gate": ["{py}", os.path.join(_CLEAN, "clean_project.py"), ".", "--verify"],
    },
    "deliver": {
        "run": [],
        "gate": [
            ["{py}", os.path.join(_S, "chain_gate.py"), ".", "video",
             "母版_1280x768.mp4", "成片_1280x768.mp4"],
            ["{py}", os.path.join(_COMMON, "aigc_mark.py"), "成片_1280x768.mp4"],
            ["{py}", os.path.join(_S, "video_bitrate.py"), "成片_1280x768.mp4"],
        ],
    },
}

# 二选一输入节点（source=mixed）：指定复用 / 生成两条路都走这里。
# source=generate 的人工/外部节点（music 禁旧管线、render 走服务端提交、各写作节点由系统提示词驱动）
# run 允许为空，不在此集合内。
MIXED = {"char_image", "prop_image", "scene_image"}


def selfcheck():
    """体检：mixed 二选一节点的 run 必须保留生成入口，否则进入/复位重跑时
    执行入口消失、gate 拿旧产物假通过。规则落程序，不靠记忆。"""
    bad = [k for k in sorted(MIXED) if not (TASKS.get(k, {}).get("run") or [])]
    if bad:
        print("FAIL 二选一节点 run 缺生成入口：%s" % "、".join(bad), file=sys.stderr)
        return 1
    print("OK 二选一节点 run 均保留生成入口：%s" % "、".join(sorted(MIXED)))
    return 0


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
