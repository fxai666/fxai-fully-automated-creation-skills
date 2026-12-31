#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""舞蹈成片产线立项：建目录 + 需求 + 制作.json + project_def.json + 任务链.json + 文件索引。"""
import argparse
import importlib.util
import io
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILLS = os.path.dirname(os.path.dirname(HERE))
STD = os.path.join(SKILLS, "fxai-standard", "scripts")
sys.path.insert(0, HERE)
sys.path.insert(0, STD)
import dance_spec_data as D  # noqa: E402
import feeder_registry as FR  # noqa: E402
import file_index as FI  # noqa: E402
import render_out_dirs as RSD  # noqa: E402
import video_chain_naming as NAMING  # noqa: E402

# 立项阶段尚无实测分辨率，任务链输出用公共命名登记模板占位
ORIGINAL_TEMPLATE = NAMING.pattern("original_video").format(w="<宽>", h="<高>")
MASTER_TEMPLATE = NAMING.pattern("master_video").format(w="<宽>", h="<高>")
FINAL_TEMPLATE = NAMING.COMMON["assemble"]["artifact"]
COVER_TEMPLATE = NAMING.pattern("cover_image").format(w="<宽>", h="<高>")
COVER_PORTRAIT = NAMING.pattern("cover_portrait")
COVER_HORIZ = NAMING.cover_image(1920, 1080)  # fxai-poster/cover_sizes.json::horiz_16x9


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


def _feed(layer, stage, role="", when=""):
    return FR.layer_feed(layer, stage, role, when)


def build_chain(project, name, brief, bpm, duration, pipeline, style):
    S = lambda k: _cmd("fxai-dance-video/scripts/load_dance_spec.py", k)
    H = lambda k: _cmd("fxai-h3-video-prompt/load_h3_spec.py", k)
    ENTRY = _cmd("fxai-dance-video/scripts/task_entry.py")
    FEED = _cmd("fxai-dance-design/scripts/load_dance_feed.py")
    task_defs = [
        ("init", "立项", "generate", ["制作.json", "project_def.json", "任务链.json", "文件索引.json"],
         [S("00")], "制片", "intent", None),
        ("creative_feed", "创意供料交接", "generate", ["创意方案包.md", "产线派单卡.md", "舞蹈供料包.json"],
         [S("00"), S("01")], "创意供料官", "init",
         [FR.layer_feed("dance", "style", "编舞师", "舞蹈风格与节奏选型")]),
        ("choreography", "编舞方案", "generate", ["编舞方案.md"],
         [S("01"), "%s choreography" % FEED], "编舞师", "creative_feed",
         [FR.layer_feed("dance", "choreography", "编舞师", "编舞六项与三段骨架逐拍卡点队形"),
          FR.public_feed("shootable")]),
        ("beat_track", "卡点音轨", "generate", ["dance_bgm.wav"],
         [S("02"), _cmd("fxai-audio-video/audio_video.py", "--help")], "音乐节拍师", "choreography",
         [FR.layer_feed("dance", "beat", "音乐节拍师", "八拍网格与音色分层")]),
        ("character", "人物图", "reuse", ["image/人物1.png"],
         [S("03"), _cmd("fxai-standard/scripts/load_std_spec.py", "01")], "角色设计师", "creative_feed",
         [FR.layer_feed("image_design", "character", "角色设计师", "")]),
        ("scene", "场景图", "generate", ["image/场景1.png"],
         [S("03"), _cmd("fxai-standard/scripts/load_std_spec.py", "01")], "场景设计师", "creative_feed",
         [FR.layer_feed("image_design", "scene", "场景设计师", ""), FR.public_feed("shootable")]),
        ("h3_prompt", "H3提示词转换", "generate", ["六段式提示词.md"],
         [S("04"), H("10"), H("writing")], "H3提示词工程师", "choreography",
         [FR.layer_feed("dance", "h3_prompt", "H3提示词工程师", "动作术语、卡点链、队形与落点"),
          FR.layer_feed("h3_spec", "writing", "H3提示词工程师", ""),
          FR.layer_feed("h3_spec", "camera", "H3提示词工程师", "")]),
        ("render", "渲染出片", "generate", [ORIGINAL_TEMPLATE],
         [S("05")], "渲染执行", "h3_prompt",
         [FR.layer_feed("dance", "terms", "H3提示词工程师", "仅舞蹈镜触发：术语与卡点数据")]),
        ("master", "母版生成", "generate", [MASTER_TEMPLATE],
         [_cmd("fxai-common/master_build.py", "--help")], "渲染执行", "render", None),
        ("cover", "生成封面", "generate", [COVER_TEMPLATE, COVER_HORIZ, COVER_PORTRAIT],
         [S("06")], "美术指导", "render", None),
        ("package", "成片封装", "generate", [FINAL_TEMPLATE],
         [S("06")], "后期合规", "cover", None),
        ("clean", "收尾清理", "generate", ["_清理验收.json"],
         [S("07")], "项目清理", "package", None),
        ("overview", "编排总览", "generate", ["编排总览.html"],
         [S("07")], "编排总览", "package", None),
        ("deliver", "验收交付", "generate", [FINAL_TEMPLATE, MASTER_TEMPLATE, ORIGINAL_TEMPLATE, COVER_TEMPLATE, COVER_HORIZ,
                                          COVER_PORTRAIT, "交付清单.md", "编排总览.html"],
         [S("07"), _cmd("fxai-standard/scripts/load_std_spec.py", "01")], "交付验收", "overview", None),
    ]
    py = _q(sys.executable)
    needs = os.path.join(SKILLS, "fxai-understand-needs", "scripts", "needs.py")
    intent = NeedsFlow(".").first_node(
        name="理解需求", spec=[S("00"), "fxai-understand-needs/load_needs_spec.py 01"],
        gate_cmd="%s %s . gate" % (py, _q(needs)), role="舞蹈需求分析师")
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
        "schema": 1, "name": name, "pipeline": "fxai-dance-video",
        "chain_prefix": "", "brief": brief, "style": style,
        "render_pipeline": pipeline, "tasks": tasks,
    }
    dst = os.path.join(project, "任务链.json")
    _write(dst, chain)
    return dst


def main():
    ap = argparse.ArgumentParser(description="舞蹈成片产线立项建链")
    ap.add_argument("name", help="项目名称")
    ap.add_argument("--brief", default="", help="用户原始需求")
    ap.add_argument("--style", default="K-Pop", help="舞种（见 fxai-dance-design/data/styles.json）")
    ap.add_argument("--count", type=int, default=1, help="舞者人数")
    ap.add_argument("--bpm", type=float, default=120.0)
    ap.add_argument("--duration", type=float, default=22.5)
    ap.add_argument("--render-pipeline", default=D.DEFAULT_PIPELINE,
                    choices=sorted(D.PIPELINES), help="下发生产管线")
    ap.add_argument("--bgm-engine", dest="bgm_engine", default="ace",
                    choices=["ace", "score_compose"],
                    help="卡点音轨配乐引擎：默认 ace（ACE 音乐生成，纯器乐）；score_compose 为本地合成回退")
    ap.add_argument("--orientation", default="portrait", choices=("portrait", "landscape"),
                    help="画幅方向：portrait=竖屏 / landscape=横屏，只传最大边长与横竖屏开关，宽高由工作流自动计算")
    ap.add_argument("--workspace", default="", help="项目所在工作区，缺省当前目录")
    a = ap.parse_args()

    ws = os.path.abspath(a.workspace or os.getcwd())
    project = os.path.join(ws, a.name)
    if not os.path.isdir(project):
        os.makedirs(project)
    brief = a.brief or a.name
    _text(os.path.join(project, "需求.md"), "# 用户原始需求\n\n" + brief + "\n")
    import importlib.util as _ilu
    _cp = os.path.join(SKILLS, "fxai-common", "capabilities.py")
    _cs = _ilu.spec_from_file_location("fxai_caps", _cp)
    _cm = _ilu.module_from_spec(_cs)
    _cs.loader.exec_module(_cm)
    max_edge = int((_cm.scan(project) or {}).get("layout", {}).get("max_edge") or 1300)
    making = {
        "schema": 1, "项目名": a.name, "pipeline": "fxai-dance-video",
        "style": a.style, "count": a.count,
        "bpm": a.bpm, "duration": a.duration,
        "orientation": a.orientation,
        "render_params": {"fxai_width": max_edge, "fxai_landscape": a.orientation == "landscape"},
        "bgm_engine": a.bgm_engine,
        "render_pipeline": a.render_pipeline,
        "submit_token": "", "master_video": MASTER_TEMPLATE,
        "char_sources": {}, "scene_sources": {},
    }
    _write(os.path.join(project, "制作.json"), making)
    _write(os.path.join(project, "project_def.json"), {
        "schema": 1, "name": a.name, "category": "dance", "skill": "fxai-dance-video",
        "render_pipeline": a.render_pipeline, "orientation": a.orientation,
        "bpm": a.bpm, "duration": a.duration, "bgm_engine": a.bgm_engine,
    })
    chain = build_chain(project, a.name, brief, a.bpm, a.duration, a.render_pipeline, a.style)
    FI.build(project)
    _text(os.path.join(project, "runtime.生成服务地址"), "http://127.0.0.1:8188\n")
    proj_tool = os.path.join(STD, "fxai_project.py")
    rc = subprocess_call([sys.executable, proj_tool, "init", project,
                          "--title", a.name, "--category", "dance", "--skill", "fxai-dance-video"])
    seg = RSD.out_dir("dance", "fxai-dance-video", a.render_pipeline)
    if rc == 0 and seg:
        rc = subprocess_call([sys.executable, proj_tool, "runtime", project,
                              "--url", "http://127.0.0.1:8188",
                              "--backend", "ComfyUI@127.0.0.1:8188", "--out-dir", seg])
    print("[dance_init] 任务链：%s" % chain)
    print("[dance_init] 生产管线：%s（%s）" % (a.render_pipeline, D.PIPELINES[a.render_pipeline]))
    print("[dance_init] 下一步：python chain_run.py \"%s\" next" % project)
    return rc


def subprocess_call(cmd):
    import subprocess
    print("RUN " + " ".join('"%s"' % c for c in cmd))
    return subprocess.call(cmd)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
