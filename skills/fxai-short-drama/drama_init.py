#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""短剧成片立项：建分集骨架 + 生成 任务链.json。

用法：
  python drama_init.py <新集目录> --ep <集号> [--name <集名>] [--width 704 --height 1280]

立项落盘用户原始需求（需求.md）+ 任务链骨架（任务链.json），其余任务由创作层按序列逐项完成：
  理解意图 → 立项 → 剧本分镜 → 角色图(生成/复用，含质检) → 场景图(生成/复用，含质检) →
  对白提示词 → 逐镜渲染与合并 → 字幕封面 → 收尾清理 → 验收交付
首步「理解意图」由执行器把 需求.md 拼进系统提示词递给模型，理解透意图/目标/注意事项/技能缺口才进创作。

任务序列与单一职责范式见 fxai-standard 14 册第六节。本脚本只做「立项」这一件事：
建目录、写任务链登记，不写分镜、不出图、不渲染。

🔴 全部环节挂出口门禁、零裸奔——每个任务「入口（来源入）→ 本环节职责
→ 出口（门禁出）」，门禁只验本环节产物、来源无关；init 门禁做零裸奔自检。
"""
import os
import re
import sys
import json
import argparse
import importlib.util as _mod_util

HERE = os.path.dirname(os.path.abspath(__file__))
ENTRY = os.path.join(HERE, "task_entry.py")
LOADER = os.path.join(HERE, "load_drama_spec.py")
FILM_LOADER = os.path.join(os.path.dirname(HERE), "fxai-standard", "scripts", "load_film_spec.py")
H3_LOADER = os.path.join(os.path.dirname(HERE), "fxai-h3-video-prompt", "load_h3_spec.py")
PROP_LOADER = os.path.join(os.path.dirname(HERE), "fxai-scene-gen", "load_prop_spec.py")
SHOT_LOGIC_LOADER = os.path.join(HERE, "load_shot_logic_spec.py")
ENGINE_SCRIPT = os.path.join(os.path.dirname(HERE), "fxai-video-engine", "scripts", "video_engine.py")
SKILLS = os.path.dirname(HERE)
if os.path.join(SKILLS, "fxai-standard", "scripts") not in sys.path:
    sys.path.insert(0, os.path.join(SKILLS, "fxai-standard", "scripts"))
MASTER_BUILD = os.path.join(SKILLS, "fxai-common", "master_build.py")
NEEDS = os.path.join(os.path.dirname(HERE), "fxai-understand-needs", "scripts", "needs.py")
FILE_INDEX = os.path.join(SKILLS, "fxai-standard", "scripts", "file_index.py")
# 跨产线通用表达方式：内置台词＝镜内人物对白；外置语音＝画外旁白/配音，画面只做演绎
EXPRESSIONS = ("内置台词", "外置语音", "内置解说")


def _advis_load():
    p = os.path.join(SKILLS, "fxai-ad-visual-design", "scripts", "ad_visual_chain.py")
    s = _mod_util.spec_from_file_location("ad_visual_chain", p)
    m = _mod_util.module_from_spec(s)
    s.loader.exec_module(m)
    return m
ADVIS = _advis_load()


def _naming_load():
    p = os.path.join(SKILLS, "fxai-standard", "scripts", "video_chain_naming.py")
    s = _mod_util.spec_from_file_location("video_chain_naming", p)
    m = _mod_util.module_from_spec(s)
    s.loader.exec_module(m)
    return m
NAMING = _naming_load()


def sound_mode_of(expression):
    return ADVIS.normalize_sound_mode(expression) or ADVIS.SOUND_MODES[0]


def _fi_load():
    s = _mod_util.spec_from_file_location("file_index", FILE_INDEX)
    m = _mod_util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


fi = _fi_load()


def _engine_spec(key):
    """公共执行引擎规范路牌：声音执行与对齐口径（如 03 册两种声音表达方式），只挂执行环节。"""
    return "%s %s %s %s" % (_q(sys.executable), _q(ENGINE_SCRIPT), "spec", key)


def _needs_load():
    s = _mod_util.spec_from_file_location("needs_flow", NEEDS)
    m = _mod_util.module_from_spec(s)
    s.loader.exec_module(m)
    return m.NeedsFlow


NeedsFlow = _needs_load()


def _q(s):
    return '"%s"' % s.replace('"', '\\"')


def _entry(task, action):
    """环节对外只有统一入口签名：task_entry.py <任务名> run|gate。"""
    return "%s %s %s %s" % (_q(sys.executable), _q(ENTRY), task, action)


def _mb(name, *extra):
    tail = " ".join(_q(x) for x in extra)
    return " ".join(x for x in (_q(sys.executable), _q(MASTER_BUILD), _q(name), tail) if x)


def _spec(*keys):
    """环节规范路牌：load_drama_spec.py <键>。规则从程序数据加载，不写 md 路径。"""
    return "%s %s %s" % (_q(sys.executable), _q(LOADER), " ".join(keys))


def _film_spec(*keys):
    """公共库规范路牌：load_film_spec.py <键>。

    空间与形体逻辑（19）等跨剧通用范式挂在写画面的环节上，chain_run 程序直读全文、
    落凭据、门禁验真——不靠 SKILL.md 指路，也不靠执行者自觉去翻供料库。
    """
    return "%s %s %s" % (_q(sys.executable), _q(FILM_LOADER), " ".join(keys))


def _h3_spec():
    """H3 提示词写作规范路牌：load_h3_spec.py（程序直读，含距离/幅度/落点 + 转译表）。

    写在 H3 提示词转换节点上；chain_run 程序直读全文、落凭据、门禁验真——
    不再把 SKILL.md / references 的 md 手册挂到链上当规范。
    """
    return "%s %s" % (_q(sys.executable), _q(H3_LOADER))


def _h3_camera_cmd():
    """运镜通用底座路牌：load_h3_spec.py 10（按场景选运镜/一条主线/绑定动作连续过程）。"""
    return "%s %s 10" % (_q(sys.executable), _q(H3_LOADER))


def _h3_lexicon_cmd():
    """运镜词表路牌：load_h3_spec.py 06（9 类运镜词表 + LoRA 挂载规范）。"""
    return "%s %s 06" % (_q(sys.executable), _q(H3_LOADER))


def _prop_spec():
    """道具参考图规范路牌：load_prop_spec.py（程序直读，含动态尺寸表 + 挂 H3 槽位模板）。

    写在 H3 提示词转换节点上；设计期就知道哪些道具必须出参考图、按什么尺寸出、
    挂到第几个 Subject——不再靠文字硬扛道具，避免打斗中途武器消失。
    """
    return "%s %s" % (_q(sys.executable), _q(PROP_LOADER))


def _shot_logic_spec():
    """镜头合理性 / 连戏规范路牌：load_shot_logic_spec.py（程序直读，18 项检查清单）。

    写在分镜与提示词环节上；对应真实制作里场记逐镜检查——轴线/方向/建立镜头/
    30°跳切/光位连贯，旧门禁没查的缺口项由 shot_logic_gate 补齐，已覆盖的只登记。
    """
    return "%s %s" % (_q(sys.executable), _q(SHOT_LOGIC_LOADER))


def _feeder_module():
    c = os.path.join(SKILLS, "fxai-standard", "scripts", "feeder_registry.py")
    s = _mod_util.spec_from_file_location("feeder_registry", c)
    m = _mod_util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


def _public_feed():
    """公共供料层的画面描述可拍规范 feed（判据/取数命令仍只在 feeder_registry 一处）。"""
    return _feeder_module().public_feed("shootable")


def _general_feed():
    """通用写作范式 feed：全产线、所有镜头无条件直读（慢感/慢镜特写/时长动作数/特效精细度/动作大白话）。"""
    return _feeder_module().layer_feed(
        "combat", "general", "执行者",
        "全产线通用必读：镜头写作范式（慢感三招/慢镜特写投放/镜头时长动作数/特效精细度/动作大白话），任何视频镜头都适用")


def _combat_rule_feed():
    """打斗专用规则 feed：仅判定含打斗镜时加载（when_fight），无打斗镜整条跳过。"""
    f = _feeder_module().layer_feed(
        "combat", "rules", "动作设计师",
        "打斗专用·仅含打斗镜触发：五层层次/每击结果/五段受力/武器首现/变身/无伤控制/战局六格局/环境利用/战术智商/五维体检")
    if f:
        f["when_fight"] = True
    return f


# 写画面描述的环节：立项时挂公共规范 feed，chain_run run 程序直读回传正文
_SHOOTABLE_STAGES = {"storyboard", "scene_image", "h3_prompt", "prompt"}
# 通用写作范式环节：所有写画面/写词环节无条件挂通用层
_GENERAL_STAGES = {"storyboard", "h3_prompt", "prompt"}
# 打斗专用规则环节：仅这些环节挂打斗层（when_fight 判定含打斗镜才加载）
_COMBAT_RULE_STAGES = {"storyboard", "h3_prompt", "prompt"}
# H3 写作规范环节：运镜词表（load_h3_spec.py 10，通用底座）等写作规范无条件挂。
# 与 build_tasks 的 h3_prompt spec 同源；老项目快照缺此命令时由 refresh_feeds 补齐。
_H3_SPEC_STAGES = {"h3_prompt", "prompt"}
# 场景调度通用底座（directing 层 06 册：轴线180°/30°法则/机位/必拍四镜头/双人站位/群戏/越轴）：
# 所有视频产线通用，按环节挂对应 directing stage，程序直读全文并验凭据。
_DIRECTING_STAGES = {"storyboard": "storyboard", "scene_image": "scene",
                     "h3_prompt": NAMING.standard("h3_prompt")["id"], "prompt": "prompt"}


def _feeds_from_spec(specs):
    """把环节 spec 路牌派生为 feeds 供料条目：chain_run run 时程序直读规范全文喂给模型。

    spec 是唯一真源，feeds 由它派生，不在环节上重复登记。读取命令取 spec 本身，
    凭据命令由 load_drama_spec.py 的 --stamp/--check-stamp 提供（<项目根> 由执行器替换）。
    """
    import re
    feeds = []
    for cmd in specs or []:
        if H3_LOADER in cmd:
            feeds.append({
                "layer": "h3_spec", "stage": "h3-writing", "role": "执行者",
                "when": "H3 提示词写作规范（距离/幅度/落点 + 创作层→模型词表转译，程序直读，开工必读）",
                "读取命令": cmd,
                "加载凭据命令": "%s --stamp <项目根>" % cmd,
                "验资料命令": "%s --check-stamp <项目根>" % cmd,
            })
            # 运镜通用底座（load_h3_spec.py 10）：按场景选运镜/一条主线/绑定动作连续过程。
            # 运镜词表（load_h3_spec.py 06）：9 类词表 + LoRA 挂载规范（10 册引用它选词）。
            # 与 MV 产线 feeder_registry 的 h3_spec·camera/lexicon 同源，所有写 H3 提示词处无条件读。
            for stage, builder, when in (
                ("h3-camera", _h3_camera_cmd, "运镜通用底座必读：按场景选运镜/一条主线/绑定动作连续过程——不因片型删减"),
                ("h3-lexicon", _h3_lexicon_cmd, "运镜词表必读：06 册 9 类运镜类型词表（slow push-in/orbit/航拍…）+ LoRA 挂载规范"),
            ):
                c = builder()
                feeds.append({
                    "layer": "h3_spec", "stage": stage, "role": "执行者",
                    "when": when,
                    "读取命令": c,
                    "加载凭据命令": "%s --stamp <项目根>" % c,
                    "验资料命令": "%s --check-stamp <项目根>" % c,
                })
            continue
        if PROP_LOADER in cmd:
            feeds.append({
                "layer": "prop_spec", "stage": "prop-ref", "role": "执行者",
                "when": "道具参考图规范（动态尺寸表 + 挂 H3 槽位模板 + 道具保留句，程序直读，开工必读）",
                "读取命令": cmd,
                "加载凭据命令": "%s --stamp <项目根>" % cmd,
                "验资料命令": "%s --check-stamp <项目根>" % cmd,
            })
            continue
        if SHOT_LOGIC_LOADER in cmd:
            feeds.append({
                "layer": "shot_logic_spec", "stage": "shot-logic", "role": "执行者",
                "when": "镜头合理性/连戏规范（18 项：轴线/方向/视线/建立镜头/30°/动作接点/道具/服装，程序直读，开工必读）",
                "读取命令": cmd,
                "加载凭据命令": "%s --stamp <项目根>" % cmd,
                "验资料命令": "%s --check-stamp <项目根>" % cmd,
            })
            continue
        if FILM_LOADER in cmd and re.search(r"\b16\b", cmd):
            feeds.append({
                "layer": "film_spec", "stage": "catalog", "role": "执行者",
                "when": "拍摄与组接手法全目必读：16 册 §6 景别 8 / 机位 8 / 运镜 38 / 转场 25 + 可拍判据与 A/B/C 落地分级",
                "读取命令": cmd,
                "加载凭据命令": "%s %s --stamp 16 <项目根>" % (_q(sys.executable), _q(FILM_LOADER)),
                "验资料命令": "%s %s --check-stamp 16 <项目根>" % (_q(sys.executable), _q(FILM_LOADER)),
            })
            continue
        if LOADER not in cmd:
            continue
        keys = re.findall(r"\b0[1-7]\b", cmd)
        if not keys:
            continue
        label = "+".join(keys)
        feeds.append({
            "layer": "drama_spec", "stage": label, "role": "执行者",
            "when": "本环节规范（程序直读，开工必读）",
            "读取命令": cmd,
            "加载凭据命令": " && ".join(
                "%s %s --stamp %s <项目根>" % (_q(sys.executable), _q(LOADER), k) for k in keys),
            "验资料命令": " && ".join(
                "%s %s --check-stamp %s <项目根>" % (_q(sys.executable), _q(LOADER), k) for k in keys),
        })
    return feeds


def build_tasks(ep_dir, width=704, height=1280, expression="内置台词"):
    """环节契约唯一真源：id/name/source/outputs/gate/run，供任务链与交付清单共用。

    - 全部环节挂门禁、零裸奔，统一范式「来源入 → 职责 → 门禁出」；
    - run/gate 一律走统一入口 task_entry.py <任务名> run|gate，工具路径收在入口内；
    - 质检并入出图节点门禁（图到位 + 图质检两段 gate），不单设独立质检环节；
    - source=generate|reuse|mixed 登记在任务上，逐对象来源另见 project_def / scenes_manifest；
    - 项目＝集目录；角色/场景图是系列级共享资产，通过 ../assets/ 引用；
    - 表达方式由 expression 决定：内置台词（默认，镜内对白）或外置语音（解说/配音短剧，
      画面只做演绎）；环节结构不变，仅门禁与 run 分流。
      外置语音与剧情 MV 同套 H3 narrative profile（画面自然表演、不跟声、不写
      <d> 台词声，声音外置后期合成），只是用途不同；提示词只写画面与运镜，
      规范供给与内置台词同一套 H3 标准，声音执行与对齐口径只在 post 环节由
      引擎 03 册供给。
    """
    if expression not in EXPRESSIONS:
        raise ValueError("未知表达方式 %s；仅支持 %s" % (expression, "/".join(EXPRESSIONS)))
    vo = (expression == "外置语音")
    original = NAMING.original_video(width, height)
    master = NAMING.master_video(width * 2, height * 2)
    final_plain = NAMING.final_video_plain(width * 2, height * 2)
    # 链首「理解需求」由通用类 NeedsFlow 生成，gate 经统一入口走 needs.py：对话澄清 + 用户确认才放行。
    intent = NeedsFlow(ep_dir).first_node(
        name="理解需求",
        spec=["fxai-understand-needs/load_needs_spec.py 01"],
        gate_cmd=_entry("intent", "gate"),
    )
    return [
        intent,
        {"id": "init", "name": "立项", "source": "generate",
         "outputs": ["任务链.json", "制作.json"], "spec": [_spec("05", "07")],
         "gate": _entry("init", "gate")},
        {"id": "storyboard", "name": NAMING.standard("storyboard")["name"],
         "source": "generate", "role": "编剧",
         "outputs": ["完整分镜脚本.md"], "spec": [_spec("02", "04", "05", "06"), _film_spec("16"), _film_spec("19"), _film_spec("23"), _film_spec("25"), _film_spec("26"), _film_spec("27"), _shot_logic_spec()],
         "gate": _entry("storyboard", "gate")},
        {"id": "char_image", "name": "角色图（生成或指定复用）", "source": "mixed",
         "outputs": ["../assets/角色四视图"], "spec": [_spec("05")],
         "gate": _entry("char_image", "gate") + " && " + _entry("char_qc", "gate")},
        {"id": "scene_image", "name": "场景图（生成或指定复用）", "source": "mixed",
         "outputs": ["../assets/场景图", "../assets/场景规格"], "spec": [_spec("05"), _film_spec("19"), _film_spec("24"), _film_spec("27")],
         "gate": _entry("scene_image", "gate") + " && " + _entry("scene_qc", "gate")},
        {"id": NAMING.standard("h3_prompt")["id"], "name": NAMING.standard("h3_prompt")["name"],
         "source": "generate", "role": "H3提示词工程师",
         "outputs": [NAMING.standard("h3_prompt")["artifact"]], "spec": [_spec("01", "02", "04"), _film_spec("16"), _film_spec("19"), _film_spec("21"), _film_spec("22"), _film_spec("23"), _film_spec("25"), _film_spec("26"), _film_spec("27"), _h3_spec(), _prop_spec(), _shot_logic_spec()],
         "gate": _entry(NAMING.standard("h3_prompt")["id"], "gate")},
        {"id": "render", "name": "逐镜渲染与合并", "source": "generate", "role": "摄影指导",
         "outputs": [original], "spec": [_spec("04", "06")],
         "gate": _entry("render", "gate")},
        {"id": "master", "name": "母版生成", "source": "generate", "role": "摄影指导",
         "run": _mb(original),
         "outputs": [master],
         "spec": [_q(sys.executable) + " " + _q(MASTER_BUILD) + " --help"],
         "gate": _mb(original, "--verify")},
        {"id": "post", "name": "字幕封面", "source": "generate", "role": "后期",
         "outputs": [final_plain], "spec": [_spec("03", "06"), _film_spec("20")] + ([_engine_spec("03")] if vo else []),
         "gate": _entry("post", "gate"),
         **({"run": _entry("post", "run")} if vo else {})},
        ADVIS.node(width, height),
        {"id": "cleanup", "name": "收尾清理", "source": "generate",
         "run": _entry("cleanup", "run"), "outputs": [master, NAMING.original_video(width, height)], "spec": [_spec("06")],
         "gate": _entry("cleanup", "gate")},
        {"id": "deliver", "name": "验收交付", "source": "generate", "role": "交付",
         "outputs": [final_plain, master, NAMING.original_video(width, height)], "spec": [_spec("06")],
         "gate": _entry("deliver", "gate")},
    ]


def write_chain(path, ep_dir, width=704, height=1280, expression="内置台词"):
    """立项写 任务链.json：环节契约取自 build_tasks（唯一真源），不重复定义。

    feeds 由环节 spec 派生：chain_run run 执行环节时程序直读规范全文喂给模型，
    模型不必自跑加载命令；spec 仍是唯一真源，不在环节上重复登记。
    顶层 expression 为链级唯一契约，门禁与执行入口按它分流。
    """
    tasks = build_tasks(ep_dir, width, height, expression)
    for t in tasks:
        feeds = _feeds_for_task(t)   # 与 refresh_feeds 共用同一派生逻辑，杜绝两套口径漂移
        if feeds:
            t["feeds"] = feeds
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump({"pipeline": "short-drama", "expression": expression,
                   "sound_mode": sound_mode_of(expression), "tasks": tasks}, f,
                  ensure_ascii=False, indent=2)
        f.write("\n")


def _feeds_for_task(task):
    """按当前代码真源重算单个环节的 feeds——write_chain 与 refresh_feeds 共用同一套派生逻辑。

    feeds 本就是 spec 的派生产物，不是独立真源；这段代码必须与 write_chain 的
    feed 组装保持逐字一致，否则「新立项」与「老项目刷新」会派生出不同的 feeds。
    """
    feeds = _feeds_from_spec(task.get("spec"))
    tid = task.get("id")
    if tid == "ad_visual":
        feeds.extend(ADVIS.node(720, 1280)["feeds"])
    if tid in _SHOOTABLE_STAGES:
        pf = _public_feed()
        if pf:
            feeds.append(pf)
    if tid in _GENERAL_STAGES:
        gf = _general_feed()
        if gf:
            feeds.append(gf)
    if tid in _COMBAT_RULE_STAGES:
        cf = _combat_rule_feed()
        if cf:
            feeds.append(cf)
    ds = _DIRECTING_STAGES.get(tid)
    if ds:
        df = _feeder_module().layer_feed(
            "directing", ds, "导演",
            "场景调度通用底座必读：轴线180°/30°法则/三角形机位/必拍四镜头/双人站位/群戏/越轴手法（所有视频产线通用）")
        if df:
            feeds.append(df)
    return feeds


def _spec_key(cmd):
    """spec 命令归一化 key：忽略 python 解释器路径，按「脚本名+册号」判同规范。

    老项目快照用 conda python、新代码用 workbuddy python，同一规范的读取命令
    字符串不同；去重/判重必须按脚本+册号，否则同一规范会被重复补入。
    """
    s = str(cmd)
    m = re.search(r'(load_[a-z_]+\.py)', s)
    script = m.group(1) if m else ""
    # 册号：脚本名之后的所有独立数字（load_drama_spec 01 02 04 → 01,02,04）
    tail = s[s.index(m.group(0)) + len(m.group(0)):] if m else s
    nums = tuple(re.findall(r'(?<![\d])\d{1,2}(?![\d])', tail))
    return (script, nums)


def _spec_label(cmd):
    """从 spec 读取命令里提取可读标签，供刷新差异摘要显示。"""
    script, nums = _spec_key(cmd)
    label = {("load_h3_spec"): "H3写作规范", ("load_drama_spec"): "短剧规范",
             ("load_film_spec"): "公共规范", ("load_prop_spec"): "道具规范",
             ("load_shot_logic_spec"): "镜头逻辑"}.get(script, script or "其他")
    return "%s(%s)" % (label, " ".join(nums)) if nums else label


def refresh_feeds(ep_dir, path=None):
    """重刷既有项目任务链的 spec + feeds（唯一改动点），不动环节状态/产物/门禁。

    老项目立项时的任务链是代码快照：后来代码给 storyboard/prompt 补挂了
    combat.general / combat.rules feed、给 prompt 补挂了 _h3_spec（运镜词表
    load_h3_spec.py 10 等），老项目任务链里既没有这些 feed、spec 里也没有 H3 命令。
    🔴 关键：feeds 由 spec 派生（_feeds_from_spec），所以只刷 feeds 不够——spec 里
    没有 H3 命令，无论如何都派生不出 h3_spec feed，运镜词表永远读不到。
    本命令先用当前代码真源 build_tasks 按每个环节补齐缺失的 spec 命令（只补不删，
    保留用户手工加的），再按补齐后的 spec 重算 feeds——与重新立项等价，零副作用。

    返回 (changed, detail)：changed=是否有环节发生变化；detail=人类可读差异摘要。
    """
    path = path or os.path.join(ep_dir, "任务链.json")
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    # 当前代码真源：每个环节应有的 spec 命令集合
    code_tasks = {t.get("id"): t for t in build_tasks(ep_dir)}
    changed, detail = False, []
    for t in data.get("tasks", []):
        tid = t.get("id")
        # 1) 按真源补齐 spec（按脚本+册号判重，忽略 python 路径；只补缺失，不删用户已有）
        old_spec = t.get("spec") or []
        code_spec = (code_tasks.get(tid) or {}).get("spec") or []
        # 先按 key 给 old_spec 去重（历史重复只保留首次那条），记下已有 key
        dedup_spec, seen = [], set()
        for c in old_spec:
            k = _spec_key(c)
            if k not in seen:
                seen.add(k)
                dedup_spec.append(c)
        # 再补 code_spec 里 key 还没出现的（用真源的规范命令，保证 python 路径是当前代码）
        added_spec = []
        for c in code_spec:
            k = _spec_key(c)
            if k not in seen:
                seen.add(k)
                added_spec.append(c)
        if added_spec or len(dedup_spec) != len(old_spec):
            changed = True
            t["spec"] = dedup_spec + added_spec
            if added_spec:
                detail.append("  %s spec：+%d 条（%s）" % (
                    tid, len(added_spec),
                    ",".join(_spec_label(c) for c in added_spec)))
        # 2) 按补齐后的 spec 重算 feeds
        old = t.get("feeds") or []
        new = _feeds_for_task(t)
        old_keys = [(x.get("layer"), x.get("stage")) for x in old if isinstance(x, dict)]
        new_keys = [(x.get("layer"), x.get("stage")) for x in new]
        if old_keys != new_keys:
            changed = True
            added = [k for k in new_keys if k not in old_keys]
            removed = [k for k in old_keys if k not in new_keys]
            detail.append("  %s feeds：+%s%s" % (
                tid,
                ",".join("%s·%s" % k for k in added) or "无",
                ("  -" + ",".join("%s·%s" % k for k in removed)) if removed else ""))
        t["feeds"] = new
    if changed:
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.write("\n")
    return changed, detail


def write_making(ep_dir, expression="内置台词"):
    """立项落 制作.json：从统一资产清单派生逐对象来源登记（char_sources / scene_sources）。

    质检来源无关，来源登记只用于声明对象是生成还是指定复用；门禁验的始终是最终产物。
    """
    try:
        import drama_pipeline as DP
        groups = DP.load_asset_groups(ep_dir)
    except Exception:
        return
    making = {"expression": expression, "sound_mode": sound_mode_of(expression)}
    for kind, key in (("characters", "char_sources"), ("scenes", "scene_sources")):
        making[key] = {}
        for name, info in (groups.get(kind) or {}).items():
            rel = (info or {}).get("local") or ""
            making[key][name] = ({"mode": "reuse", "rel": rel} if rel
                                 else {"mode": "generate"})
    with open(os.path.join(ep_dir, "制作.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(making, f, ensure_ascii=False, indent=2)
        f.write("\n")


def main():
    ap = argparse.ArgumentParser(description="短剧成片立项")
    ap.add_argument("ep_dir", help="新集目录（相对系列根或绝对路径）")
    ap.add_argument("--refresh-feeds", action="store_true",
                    help="只重刷既有任务链的 feeds 供料层（代码升级后同步老项目，不改环节状态/产物）")
    ap.add_argument("--ep", type=int, help="集号（--refresh-feeds 时不需要）")
    ap.add_argument("--name", default="", help="集名")
    ap.add_argument("--brief", default="",
                    help="用户原始需求文本（首步理解意图的输入源；原样落盘 需求.md）")
    ap.add_argument("--width", type=int, default=704)
    ap.add_argument("--height", type=int, default=1280)
    ap.add_argument("--expression", default="内置台词", choices=EXPRESSIONS,
                    help="声音三模式：内置台词=镜内人物对白；外置语音=外置配音后期贴音；内置解说=台词用画外音/旁白说出来")
    a = ap.parse_args()

    ep_dir = os.path.abspath(a.ep_dir)
    if a.refresh_feeds:
        chain = os.path.join(ep_dir, "任务链.json")
        if not os.path.isfile(chain):
            print("[drama_init] 任务链不存在：%s" % chain, file=sys.stderr)
            return 2
        changed, detail = refresh_feeds(ep_dir, chain)
        if changed:
            print("[drama_init] spec + feeds 已按当前代码真源重刷：")
            print("\n".join(detail))
        else:
            print("[drama_init] feeds 已是最新，无需刷新")
        return 0
    if a.ep is None:
        print("[drama_init] 立项需要 --ep（或用 --refresh-feeds 只刷供料层）", file=sys.stderr)
        return 2
    os.makedirs(ep_dir, exist_ok=True)
    NeedsFlow(ep_dir).write(a.brief, a.name, [])   # 落盘 需求.md + 初始化确认状态
    chain = os.path.join(ep_dir, "任务链.json")
    write_chain(chain, ep_dir, a.width, a.height, a.expression)
    write_making(ep_dir, a.expression)
    # 立项时即落盘文件索引：把任务链声明的创作文档登记为「逻辑名 -> NN_任务名_NN_原名」，
    # 与剧情 MV / 广告 / 演唱 MV 同构，之后各脚本按逻辑名读写、适配器据此转物理名。
    fi.build(ep_dir)
    renamed = fi.rename(ep_dir, apply=True)
    for logical, physical in renamed:
        print("[drama_init] 物理改名：%s -> %s" % (logical, physical))

    chain_rel = os.path.join(os.path.basename(ep_dir), "任务链.json")
    print("[drama_init] 立项完成：第%d集 %s｜表达方式：%s" % (a.ep, a.name or "（未命名）", a.expression))
    print("[drama_init] 任务链：%s" % chain)
    print("[drama_init] 下一步：python <fxai-standard>/scripts/chain_run.py <项目> next")
    print("[drama_init] 序列：理解意图→立项→%s→角色图(含质检)→场景图(含质检)→"
          "%s→逐镜渲染与合并→字幕封面→收尾清理→验收交付" %
          ("画面分镜" if a.expression == "外置语音" else "剧本分镜",
           "画面提示词" if a.expression == "外置语音" else "对白提示词"))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
