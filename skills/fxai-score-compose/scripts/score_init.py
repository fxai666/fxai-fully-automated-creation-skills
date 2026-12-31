#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""纯配乐／纯音乐项目立项建链：需求 + 制作.json + project_def.json + 任务链.json + 文件索引。"""
import argparse
import importlib.util
import io
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILLS = os.path.dirname(os.path.dirname(HERE))
STD = os.path.join(SKILLS, "fxai-standard", "scripts")
sys.path.insert(0, HERE)
sys.path.insert(0, STD)
import score_data as D  # noqa: E402
import feeder_registry as FR  # noqa: E402
import file_index as FI  # noqa: E402


def _needs_flow():
    p = os.path.join(SKILLS, "fxai-understand-needs", "scripts", "needs.py")
    s = importlib.util.spec_from_file_location("needs_flow", p)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m.NeedsFlow


NeedsFlow = _needs_flow()


def _write(path, data):
    with io.open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2) + "\n")


def _text(path, s):
    with io.open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(s.rstrip() + "\n")


def _q(path):
    return '"%s"' % str(path).replace('"', '\\"')


def _cmd(rel, *args):
    return " ".join([_q(sys.executable), _q(os.path.join(SKILLS, rel))] + [_q(a) for a in args])


def build_chain(project, name, brief, scene, style, bpm, duration, meter, out):
    S = lambda k: _cmd("fxai-score-compose/scripts/load_score_spec.py", k)
    ENTRY = _cmd("fxai-score-compose/scripts/task_entry.py")
    task_defs = [
        ("init", "立项", "generate", ["制作.json", "project_def.json", "任务链.json", "文件索引.json"],
         [S("00"), S("08")], "制片", "intent", None),
        ("scene", "场景选型", "generate", ["场景选型.md"],
         [S("01"), S("02")], "配乐策划", "init",
         [FR.layer_feed("score", "validate", "配乐策划", "场景配乐选型与曲风 BPM 口径")]),
        ("spec", "配乐规格", "generate", ["配乐规格.json"],
         [S("03"), S("04"), S("07")], "配乐师", "scene", None),
        ("audio", "音轨生成", "generate", [out],
         [S("05"), S("06")], "编曲师", "spec", None),
        ("qc", "音质验收", "generate", ["配乐规格.json"],
         [S("07")], "音频质检", "audio", None),
        ("clean", "收尾清理", "generate", ["_清理验收.json"],
         [S("07")], "项目清理", "qc", None),
        ("deliver", "验收交付", "generate", [out, "交付清单.md"],
         [S("07"), _cmd("fxai-standard/scripts/load_std_spec.py", "01")], "交付验收", "clean", None),
    ]
    py = _q(sys.executable)
    needs = os.path.join(SKILLS, "fxai-understand-needs", "scripts", "needs.py")
    intent = NeedsFlow(".").first_node(
        name="理解需求", spec=[S("00"), "fxai-understand-needs/load_needs_spec.py 01"],
        gate_cmd="%s %s . gate" % (py, _q(needs)), role="配乐需求分析师")
    tasks = [intent]
    for tid, tname, src, outs, spec, role, upstream, feeds in task_defs:
        row = {
            "id": tid, "name": tname, "source": src,
            "run": "%s %s run" % (ENTRY, _q(tname)),
            "outputs": outs, "spec": spec,
            "gate": "%s %s gate" % (ENTRY, _q(tname)),
            "role": role, "上报目标": upstream,
        }
        if feeds:
            row["feeds"] = feeds
        tasks.append(row)
    chain = {
        "schema": 1, "name": name, "pipeline": "fxai-score-compose",
        "chain_prefix": "", "brief": brief, "scene": scene, "style": style,
        "bpm": bpm, "duration": duration, "meter": meter, "out": out,
        "tasks": tasks,
    }
    dst = os.path.join(project, "任务链.json")
    _write(dst, chain)
    return dst


def main():
    ap = argparse.ArgumentParser(description="纯配乐／纯音乐项目立项建链")
    ap.add_argument("name", help="项目名称")
    ap.add_argument("--brief", default="", help="用户原始需求")
    ap.add_argument("--scene", default="舞蹈成片", help="应用场景")
    ap.add_argument("--style", default="", help="曲风，缺省按场景取值")
    ap.add_argument("--bpm", type=float, default=0)
    ap.add_argument("--duration", type=float, default=22.5)
    ap.add_argument("--meter", type=int, default=4)
    ap.add_argument("--out", default="", help="输出 WAV 文件名，缺省 配乐.wav")
    ap.add_argument("--workspace", default="", help="项目所在工作区，缺省当前目录")
    a = ap.parse_args()

    ws = os.path.abspath(a.workspace or os.getcwd())
    project = os.path.join(ws, a.name)
    if not os.path.isdir(project):
        os.makedirs(project)
    scene_key, scene_cfg = _scene_cfg(a.scene)
    style = a.style or scene_cfg["style"]
    bpm = a.bpm or float(scene_cfg["bpm"])
    meter = a.meter or int(scene_cfg["meter"])
    out = a.out or ("配乐.wav" if scene_key != "舞蹈成片" else "dance_bgm.wav")
    brief = a.brief or a.name
    _text(os.path.join(project, "需求.md"), "# 用户原始需求\n\n" + brief + "\n")
    making = {
        "schema": 1, "项目名": a.name, "pipeline": "fxai-score-compose",
        "scene": scene_key, "style": style, "bpm": bpm, "duration": a.duration,
        "meter": meter, "out": out, "submit_token": "", "master_audio": out,
    }
    _write(os.path.join(project, "制作.json"), making)
    _write(os.path.join(project, "project_def.json"), {
        "schema": 1, "name": a.name, "category": "music", "skill": "fxai-score-compose",
        "scene": scene_key, "style": style, "bpm": bpm, "duration": a.duration,
    })
    chain = build_chain(project, a.name, brief, scene_key, style, bpm, a.duration, meter, out)
    FI.build(project)
    cmd = [sys.executable, os.path.join(STD, "fxai_project.py"), "init", project,
           "--title", a.name, "--category", "music", "--skill", "fxai-score-compose"]
    print("RUN " + " ".join('"%s"' % c for c in cmd))
    rc = subprocess.call(cmd)
    print("[score_init] 任务链：%s" % chain)
    print("[score_init] 下一步：python chain_run.py \"%s\" next" % project)
    return rc


def _scene_cfg(name):
    import score_compose as SC
    return SC.resolve_scene(name)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
