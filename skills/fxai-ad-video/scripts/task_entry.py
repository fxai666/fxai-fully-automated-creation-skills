#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""广告片任务链统一任务入口（任务名黑盒封装）。

任务链对每个环节只暴露任务名：run/gate 一律写 `task_entry.py <任务名> run|gate`。
任务名到具体工具的映射封装在本文件 TASKS 表内，任务链配置不写工具路径；
调整某环节用哪个工具、怎么调，只改对应条目，任务链调用方式与完整性不受影响。

「内涵其他步骤」的环节（用户口径）：每个链条环节有自己的独立签名（任务名），
run 内部按项目制作.json 的路线 A/B/C/D 串联对应工具——这些工具关在签名内部，
链条只见任务名，不见工具。例如配音节拍=配音生成+时间码对齐、成片组装=混音+片尾卡+拼装。

单一职责：一个任务名一条 run + 一条 gate；环节只做本环节职责，不替别的环节做事。

用法（cwd = 项目根）：
    python task_entry.py <任务名> run     执行该任务职责
    python task_entry.py <任务名> gate    验收该任务产物
    python task_entry.py --check          体检：mixed 节点 run 非空、每节点 gate 非空

占位符运行时替换：{py}=当前解释器，{song}=项目名，{skills}=技能包根；`.` 为项目根（cwd）。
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
_AD = os.path.join(SKILLS, "fxai-ad-video", "scripts")
_SCENE = os.path.join(SKILLS, "fxai-scene-gen")
_VOICE = os.path.join(SKILLS, "fxai-voiceover")
_POSTER = os.path.join(SKILLS, "fxai-poster")
_CLEAN = os.path.join(SKILLS, "fxai-project-clean", "scripts")
_COMMON = os.path.join(SKILLS, "fxai-common")
_NEED = os.path.join(SKILLS, "fxai-understand-needs", "scripts")
_H3 = os.path.join(SKILLS, "fxai-h3-video-prompt", "scripts")
_ADVIS = os.path.join(SKILLS, "fxai-ad-visual-design", "scripts")
_ENGINE = os.path.join(SKILLS, "fxai-video-engine", "scripts", "video_engine.py")
if _S not in sys.path:
    sys.path.insert(0, _S)
import video_chain_naming as NAMING


def _gate(files=None, video=None, upstream=None):
    cmd = ["{py}", os.path.join(_S, "chain_gate.py"), "."]
    if files:
        cmd += ["files"] + list(files)
    elif video:
        cmd += ["video"] + list(video)
    if upstream:
        cmd += ["--upstream", upstream]
    return cmd


def _ad_gate(name):
    return ["{py}", os.path.join(_AD, name), "."]


def _design_gate(doc, heading, require="", tier=False, single_dir=False, lines=False):
    """设计三段共用同一份参数化门禁签名（ad_design_gate.py），不复制脚本。"""
    cmd = ["{py}", os.path.join(_AD, "ad_design_gate.py"), ".", doc,
           "--heading", heading]
    if require:
        cmd += ["--require", require]
    if tier:
        cmd.append("--tier")
    if single_dir:
        cmd.append("--single-dir")
    if lines:
        cmd.append("--lines")
    return cmd


def _mr_gate(review_id, *inputs):
    """全管线模型复核挂载点：程序供规范+输入，模型按规范判语义。"""
    cmd = ["{py}", os.path.join(_H3, "model_review_hook.py"), ".", review_id]
    for x in inputs:
        cmd += ["--input", x]
    return cmd


def _route(project):
    """读制作.json.route（A/B/C/D）；无则空串。"""
    p = os.path.join(project, "制作.json")
    try:
        return str(json.load(open(p, encoding="utf-8")).get("route") or "").strip().upper()
    except (OSError, ValueError):
        return ""


def _narrative(project):
    """读叙事模式（解说式/剧情式）：制作.json 优先，任务链.json 兜底；无则解说式。"""
    for fn in ("制作.json", "任务链.json"):
        p = os.path.join(project, fn)
        try:
            v = str(json.load(open(p, encoding="utf-8")).get("narrative_mode") or "").strip()
            if v:
                return v
        except (OSError, ValueError):
            continue
    return ""


TIMELINE_GATE = ["{py}", os.path.join(_AD, "ad_timeline_gate.py"), "."]

TASKS = {
    # 立项：人工节点——ad_init 已落骨架，执行者补全广告立项单七字段；run 空。
    "立项": {
        "run": [],
        "gate": [_gate(files=["广告立项单.md", "制作.json", "project_def.json",
                              "任务链.json"], upstream="理解需求")],
    },
    # 广告策划：独立职责、独立角色（广告策略总监）——人工创作广告策划案；run 空。
    "广告策划": {
        "run": [],
        "gate": [_ad_gate("ad_planning_gate.py"),
                 _mr_gate("ad_planning", "广告策划案.md")],
    },
    # 口播脚本：人工创作口播稿.md；run 空。
    "口播脚本": {
        "run": [],
        "gate": [_ad_gate("ad_script_gate.py"),
                 _mr_gate("ad_script", "口播稿.md")],
    },
    # 设计三段（场景设计 → 分镜设计 → H3提示词转换）与短剧 / 剧情 MV 同构，三声音模式共用：
    # 场景设计定场景清单/场景内故事线/视觉基调；分镜设计切镜定台词归属与场景续接；H3提示词转换出六段式真值。
    "场景设计": {
        "run": [],
        "gate": [_design_gate("场景设计.md", "场景", "故事线,视觉基调,场景图提示词"),
                 _mr_gate("ad_scene_design", "场景设计.md")],
    },
    "分镜设计": {
        "run": [],
        "gate": [_design_gate("分镜表.md", "镜头", "卖点,台词,动作,参考图", tier=True),
                 _mr_gate("ad_storyboard_table", "分镜表.md")],
    },
    NAMING.standard("h3_prompt")["name"]: {
        "run": [["{py}", os.path.join(_AD, "ad_h3_convert.py"), ".", "--apply"]],
        "gate": [["{py}", os.path.join(_AD, "ad_h3_convert.py"), ".", "--check"]],
    },
    # 素材生成：mixed 二选一节点——run 必须保留生成入口（指定复用 vs 生成由脚本内部判定）。
    # 按路线选择工具：A 人物+产品同框走场景图；C 静图运镜走场景图；B 既有切片/D 参考图由门禁放行。
    "素材生成": {
        "run": [["{py}", os.path.join(_AD, "ad_material_gen.py"), "."]],
        "gate": [_ad_gate("ad_material_gate.py"),
                 ["{py}", os.path.abspath(__file__), "--check-batch"]],
    },
    # 配音节拍：内涵两步骤（多段配音 + 时间码对齐），工具关在本签名内部。
    # en：voice_gen 按口播稿生成分段音频；时间码脚后续写配音时间码.json（人工/工具对齐）。
    "配音节拍": {
        "run": [["{py}", _ENGINE, "audio", ".", "--expression", "外置语音", "--action", "tts", "--",
                 "--project", "{song}", "--text-file", "口播稿.md", "--join-all"]],
        "gate": [_gate(files=["配音时间码.json"], upstream="口播脚本")],
    },
    # 画面混排：按路线把素材拼成无声画面片，产出 时间线.json。
    # 内涵步骤：C 路线 slots（时间线填槽）；A/B 路线 concat；工具关在本签名内部。
    "画面混排": {
        "run": [["{py}", os.path.join(_AD, "ad_render_from_six.py"), "."]],
        "gate": [_gate(files=["时间线.json"], upstream="配音节拍"), TIMELINE_GATE],
    },
    # 后期包装：内涵多步骤（标题卡/贴片/片尾卡/字幕/封面），工具关在本签名内部；
    # 品牌信息只维护 品牌信息.json，封面走 fxai-poster。产物存在性由门禁验。
    "后期包装": {
        "run": [],
        "gate": [_gate(files=["品牌信息.json", "信息贴片.json", "封面.json"],
                       upstream="画面混排")],
    },
    # 成片组装：内涵多步骤（混音 → 片尾卡 → 拼装），工具关在本签名内部。
    "成片组装": {
        "run": [["{py}", os.path.join(_AD, "ad_final_assemble.py"), "."]],
        "gate": [
            _gate(video=["{final}"], upstream="后期包装"),
            ["{py}", os.path.join(_COMMON, "aigc_mark.py"), "{final}"],
            ["{py}", os.path.join(_S, "video_bitrate.py"), "{final}"],
        ],
    },
    NAMING.standard("ad_visual")["name"]: {
        "run": [["{py}", os.path.join(_ADVIS, "ad_visual_design.py"), ".",
                 "--style", "ensemble", "--ratio", "landscape"]],
        "gate": [["{py}", os.path.join(_ADVIS, "ad_visual_design.py"), ".", "--check"]],
    },
    # 收尾清理：删白名单外过程文件，--apply 真删、--verify 验净。
    "收尾清理": {
        "run": [["{py}", os.path.join(_CLEAN, "clean_project.py"), ".", "--apply"]],
        "gate": [["{py}", os.path.join(_CLEAN, "clean_project.py"), ".", "--verify"]],
    },
    # 验收交付：ad_delivery 出交付清单；check_project_clean --strict 验全套交付规范。
    "验收交付": {
        "run": [["{py}", os.path.join(_AD, "ad_delivery.py"), "."]],
        "gate": [["{py}", os.path.join(_S, "check_project_clean.py"), ".", "--strict"], TIMELINE_GATE],
    },
}

# 链级叙事模式分流表（立项定死 narrative_mode 写进 制作.json 与 任务链.json）：
# 声音三模式由 制作.json.sound_mode 决定（真源 fxai-ad-visual-design/scripts/load_fxai-ad-visual-design_spec.py 04
# 仅「外置配音」走外置 TTS，其余两模式不生成外置配音轨。
NARRATIVE_TASKS = {
    "解说式": {
        "配音节拍": TASKS["配音节拍"],
        "画面混排": TASKS["画面混排"],
        "成片组装": TASKS["成片组装"],
    },
    "剧情式": {
        "配音节拍": {
            "run": [["{py}", os.path.join(_AD, "ad_drama_voice.py"), "."]],
            "gate": [_gate(files=["配音时间码.json"], upstream="口播脚本")],
        },
        "画面混排": {
            "run": [["{py}", os.path.join(_AD, "ad_render_from_six.py"), "."]],
            "gate": [_gate(files=["时间线.json"], upstream="配音节拍"), TIMELINE_GATE],
        },
        "成片组装": {
            "run": [["{py}", os.path.join(_AD, "ad_final_assemble.py"), "."]],
            "gate": TASKS["成片组装"]["gate"] + [TIMELINE_GATE],
        },
    },
}

# 二选一输入节点（source=mixed）：指定复用/生成两条路都走这里，run 不得空。
MIXED = {"素材生成"}


def _audit_batch_channel():
    """多图场景生成强制批量通道：禁止在循环里逐张调用 gen_scene_image 提交。"""
    src = os.path.join(_AD, "ad_material_gen.py")
    if not os.path.isfile(src):
        return ["缺素材生成脚本：%s" % src]
    code = "\n".join(ln for ln in open(src, encoding="utf-8").read().splitlines()
                     if not ln.strip().startswith("#"))
    bad = []
    if "gen_scene_batch" not in code:
        bad.append("ad_material_gen.py 未调用 gen_scene_batch：同批次多镜起始帧须一次批量提交")
    if "gen_scene_image(" in code:
        bad.append("ad_material_gen.py 出现逐张 gen_scene_image(：禁止逐条提交，须走批量通道")
    return bad


def selfcheck():
    bad_mixed = [k for k in sorted(MIXED) if not (TASKS.get(k, {}).get("run") or [])]
    bad_gate = [k for k, v in TASKS.items() if not (v.get("gate") or [])]
    bad_narr = []
    for mode, tbl in NARRATIVE_TASKS.items():
        for task, entry in tbl.items():
            if task not in TASKS:
                bad_narr.append("%s.%s 非链上任务" % (mode, task))
            if not (entry.get("gate") or []):
                bad_narr.append("%s.%s gate 为空" % (mode, task))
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
    if bad_narr:
        print("FAIL 叙事模式分流表：%s" % "、".join(bad_narr), file=sys.stderr)
        rc = 1
    else:
        print("OK 叙事模式分流表齐备：%s" % " / ".join(sorted(NARRATIVE_TASKS)))
    batch_bad = _audit_batch_channel()
    if batch_bad:
        print("FAIL 素材生成批量通道：%s" % "；".join(batch_bad), file=sys.stderr)
        rc = 1
    else:
        print("OK 素材生成走批量通道（gen_scene_batch，无逐张 gen_scene_image）")
    return rc


def _resolve(proj):
    from importlib.util import spec_from_file_location, module_from_spec
    fn_path = os.path.join(HERE, "ad_file_names.py")
    s = spec_from_file_location("ad_fn_entry", fn_path)
    FN = module_from_spec(s)
    s.loader.exec_module(FN)
    return {
        "{py}": PY,
        "{song}": os.path.basename(os.path.abspath(proj)),
        "{skills}": SKILLS,
        "{final}": FN.video_name(FN.VIDEO_BASE_FINAL, proj),
    }


def _sound_mode(proj):
    import importlib.util as _iu
    p = os.path.join(_ADVIS, "ad_visual_chain.py")
    s = _iu.spec_from_file_location("ad_visual_chain_entry", p)
    m = _iu.module_from_spec(s)
    s.loader.exec_module(m)
    return m.resolve_sound_mode(proj)


def _build(task, action, proj):
    task = {"镜头设计": NAMING.standard("h3_prompt")["name"]}.get(task, task)
    mode = _narrative(proj)
    table = NARRATIVE_TASKS.get(mode, {})
    entry = table.get(task) or TASKS.get(task)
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
    if argv and argv[0] == "--check-batch":
        bad = _audit_batch_channel()
        if bad:
            print("[素材批量通道门禁] 未过：\n  - %s" % "\n  - ".join(bad), file=sys.stderr)
            return 1
        print("[素材批量通道门禁] PASS：gen_scene_batch 批量提交，无逐张 gen_scene_image")
        return 0
    if len(argv) < 2 or argv[1] not in ("run", "gate"):
        print("用法：task_entry.py <任务名> run|gate；task_entry.py --check|--check-batch", file=sys.stderr)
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
