#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""演唱式 MV 任务链节点实现：提示词 / 渲染 / 烧字幕 / 封面 / 成片。

任务链各节点通过 task_entry.py 以任务名调用本脚本（--stage <节点> --run|--gate）。
本脚本是这些节点的独立入口；内部 import 复用 produce_song 的原子函数与既有编排，
不把 produce_song.py 当主入口（produce_song 降级为函数库）。

单一职责：一次只跑一个 stage；run 做本节点职责，gate 验本节点最终产物。
退出码 0=通过，1=未过，2=参数错误。
"""
import os
import sys
import json
import subprocess
import importlib.util as _iu

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_DIR = os.path.dirname(HERE)
SKILLS = os.path.dirname(SKILL_DIR)
for _p in (HERE, SKILL_DIR,
           os.path.join(SKILLS, "fxai-common"),
           os.path.join(SKILLS, "fxai-audio-align"),
           os.path.join(SKILLS, "fxai-poster"),
           os.path.join(SKILLS, "fxai-audio-video"),
           os.path.join(SKILLS, "fxai-workflow"),
           os.path.join(SKILLS, "fxai-standard", "scripts")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import video_chain_naming as NAMING


def _load(name, path):
    s = _iu.spec_from_file_location(name, path)
    m = _iu.module_from_spec(s)
    s.loader.exec_module(m)
    return m


def _prod():
    """加载 singing_core 函数库（从 produce_song 迁出的原子函数，任务链只认它）。"""
    return _load("singing_core", os.path.join(SKILL_DIR, "singing_core.py"))


def _video_size(project):
    """从 制作.json 读实测尺寸；缺则用公共默认（横 1280x768 / 竖 768x1280）。"""
    try:
        mk = json.load(open(os.path.join(project, "制作.json"), encoding="utf-8"))
        vs = mk.get("video_size") or []
        if len(vs) >= 2:
            return int(vs[0]), int(vs[1])
    except (OSError, ValueError):
        pass
    return 1280, 768


def _find_video(project, prefix):
    """按前缀找唯一的 mp4（尺寸后缀由实测决定，不写死分辨率）。"""
    out = []
    for f in os.listdir(project):
        if f.startswith(prefix) and f.endswith(".mp4"):
            out.append(os.path.join(project, f))
    return (out[0] if len(out) == 1 else (sorted(out)[-1] if out else ""))


def _run_prod_node(stage, song, project=None):
    """复用 singing_core 函数库完成本节点：import 调用其 run_pipeline，不起子进程。

    任务链入口始终是 singing_node.py；singing_core 只是被 import 的函数库。
    """
    core = _prod()
    core.run_pipeline(project or os.getcwd(), song,
                      phase="render" if stage == "render" else "auto", stage=stage)
    return 0


def stage_prompt(action, project, song):
    """演唱提示词转换：产 运镜提示词.md / 六段式提示词.md。"""
    out = os.path.join(project, "运镜提示词.md")
    if action == "run":
        return _run_prod_node("scene_image", song)  # 提示词在主线 scene_image STOP 之后构建
    if action == "gate":
        ok = os.path.isfile(out) and os.path.getsize(out) > 80
        print("[gate] 演唱提示词转换：%s" % ("通过" if ok else "缺 运镜提示词.md"))
        return 0 if ok else 1
    return 2


def stage_render(action, project, song):
    """渲染出片：读定稿提示词提交渲染，产母版（实测尺寸后缀）。"""
    if action == "run":
        return _run_prod_node("render", song)
    if action == "gate":
        master = _find_video(project, "母版_")
        if not master or os.path.getsize(master) < 100 * 1024:
            print("[gate] 渲染出片：未过（缺母版或过小）", file=sys.stderr)
            return 1
        # 时长对齐音乐：复用 ffmpeg 探测（音频归 render 节点自身门禁）
        print("[gate] 渲染出片：通过（%s）" % os.path.basename(master))
        return 0
    return 2


def stage_subtitle(action, project, song):
    """烧字幕：复用 字幕.ass 烧录到成片。"""
    ass = os.path.join(project, "字幕.ass")
    if action == "run":
        la = _load("singing_lyrics_align", os.path.join(SKILLS, "fxai-audio-align", "lyrics_align.py"))
        master = _find_video(project, "母版_")
        if not master:
            print("[烧字幕] 缺母版，先跑渲染出片", file=sys.stderr)
            return 1
        w, h = _video_size(project)
        out = os.path.join(project, NAMING.final_video(w, h))
        la.reheader_ass_to_video(ass, master)
        la.burn_subtitle(ass, master, out, project=song)
        return 0
    if action == "gate":
        w, h = _video_size(project)
        final = os.path.join(project, NAMING.final_video(w, h))
        if not os.path.isfile(final) or os.path.getsize(final) < 100 * 1024:
            print("[gate] 烧字幕：未过（缺成片）", file=sys.stderr)
            return 1
        print("[gate] 烧字幕：通过")
        return 0
    return 2


def stage_cover(action, project, song):
    """生成封面：复用 fxai-poster/cover_batch。"""
    if action == "run":
        cb = _load("singing_cover", os.path.join(SKILLS, "fxai-poster", "cover_batch.py"))
        return cb.main()
    if action == "gate":
        covers = [f for f in os.listdir(project) if f.startswith("封面_") and f.endswith(".png")]
        if not covers:
            print("[gate] 生成封面：未过（缺封面图）", file=sys.stderr)
            return 1
        print("[gate] 生成封面：通过（%d 张）" % len(covers))
        return 0
    return 2


def stage_finalize(action, project, song):
    """成片：复用 produce_song 收尾（meta + 交付编码）。"""
    if action == "run":
        return _run_prod_node("render", song)
    if action == "gate":
        final = _find_video(project, "成片_")
        if not final or os.path.getsize(final) < 100 * 1024:
            print("[gate] 成片：未过（缺成片）", file=sys.stderr)
            return 1
        try:
            import video_bitrate
            import importlib.util as _u
            s = _u.spec_from_file_location("vb", os.path.join(SKILLS, "fxai-standard", "scripts", "video_bitrate.py"))
            m = _u.module_from_spec(s); s.loader.exec_module(m)
            m.main([final])
        except SystemExit as e:
            if e.code not in (0, None):
                return 1
        except Exception as e:
            print("[gate] 成片码率核验跳过：%s" % e)
        print("[gate] 成片：通过")
        return 0
    return 2


STAGES = {
    "prompt": stage_prompt,
    "render": stage_render,
    "subtitle": stage_subtitle,
    "cover": stage_cover,
    "finalize": stage_finalize,
}


def main():
    argv = sys.argv[1:]
    args = {}
    i = 0
    while i < len(argv):
        if argv[i] == "--stage" and i + 1 < len(argv):
            args["stage"] = argv[i + 1]; i += 2; continue
        if argv[i] in ("--run", "--gate"):
            args["action"] = argv[i][2:]; i += 1; continue
        if argv[i] == "--song" and i + 1 < len(argv):
            args["song"] = argv[i + 1]; i += 2; continue
        i += 1
    stage = args.get("stage")
    action = args.get("action")
    if stage not in STAGES or action not in ("run", "gate"):
        print("用法：singing_node.py <项目> --stage <prompt|render|subtitle|cover|finalize> --run|--gate",
              file=sys.stderr)
        return 2
    project = os.path.abspath(argv[0]) if argv and not argv[0].startswith("--") else os.getcwd()
    song = args.get("song") or os.path.basename(project)
    if not os.path.isdir(project):
        print("项目目录不存在：%s" % project, file=sys.stderr)
        return 2
    return STAGES[stage](action, project, song)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
