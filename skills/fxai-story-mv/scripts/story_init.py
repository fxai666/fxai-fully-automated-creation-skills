#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""剧情 MV 立项：建目录 + 需求.md(用户原始需求) + 歌曲草稿 + 制作.json(story_mode=true) + 任务链.json。

用法：
  python story_init.py --song=<歌名> --theme=<故事主题> --cast=<角色组合key> --brief=<用户原始需求>

立项只产出音乐之前的任务产物，并把用户原始需求落盘 需求.md，供任务链首步
「理解意图」由执行器拼进系统提示词递给模型。故事线 / 场景 / 分镜在出音乐之后由
story_scene_design.py 按真实歌词时间轴编排；道具图在人物图之后由 produce_song.py
--stage prop_image 按总纲规划单独生成，不在本步生成。
"""
import os

# === 文件索引适配器：读写统一走 文件索引.json 映射（一次接线，改名只动字典）===
import importlib.util as _fi_util

def _fi_load():
    import os as _os
    d = _os.path.dirname(_os.path.abspath(__file__))
    for _ in range(6):
        c = _os.path.join(d, "fxai-standard", "scripts", "file_index.py")
        if _os.path.isfile(c):
            s = _fi_util.spec_from_file_location("file_index", c)
            m = _fi_util.module_from_spec(s); s.loader.exec_module(m)
            return m
        d = _os.path.dirname(d)
    raise RuntimeError("未找到 file_index.py")
fi = _fi_load()
# === /文件索引适配器 ===

# === 理解需求通用类：链首第一步全管线统一走 fxai-understand-needs/NeedsFlow ===
def _needs_load():
    d = os.path.dirname(os.path.abspath(__file__))
    for _ in range(6):
        c = os.path.join(d, "fxai-understand-needs", "scripts", "needs.py")
        if os.path.isfile(c):
            s = _fi_util.spec_from_file_location("needs_flow", c)
            m = _fi_util.module_from_spec(s); s.loader.exec_module(m)
            return m
        d = os.path.dirname(d)
    raise RuntimeError("未找到 needs.py（fxai-understand-needs）")
NeedsFlow = _needs_load().NeedsFlow
# === /理解需求通用类 ===

def _advis_load():
    d = os.path.dirname(os.path.abspath(__file__))
    for _ in range(6):
        c = os.path.join(d, "fxai-ad-visual-design", "scripts", "ad_visual_chain.py")
        if os.path.isfile(c):
            s = _fi_util.spec_from_file_location("ad_visual_chain", c)
            m = _fi_util.module_from_spec(s); s.loader.exec_module(m)
            return m
        d = os.path.dirname(d)
    raise RuntimeError("未找到 ad_visual_chain.py（fxai-ad-visual-design）")
ADVIS = _advis_load()


def _naming_load():
    d = os.path.dirname(os.path.abspath(__file__))
    for _ in range(6):
        c = os.path.join(d, "fxai-standard", "scripts", "video_chain_naming.py")
        if os.path.isfile(c):
            s = _fi_util.spec_from_file_location("video_chain_naming", c)
            m = _fi_util.module_from_spec(s); s.loader.exec_module(m)
            return m
        d = os.path.dirname(d)
    raise RuntimeError("未找到 video_chain_naming.py（fxai-standard）")
NAMING = _naming_load()

# === 供料层资料注册表：每环节要程序化直读的供料资料，由注册表程序数据固化 ===
def _feeder_load():
    d = os.path.dirname(os.path.abspath(__file__))
    for _ in range(6):
        c = os.path.join(d, "fxai-standard", "scripts", "feeder_registry.py")
        if os.path.isfile(c):
            s = _fi_util.spec_from_file_location("feeder_registry", c)
            m = _fi_util.module_from_spec(s); s.loader.exec_module(m)
            return m
        d = os.path.dirname(d)
    raise RuntimeError("未找到 feeder_registry.py（fxai-standard）")
FEEDER = _feeder_load()
# === /供料层资料注册表 ===

# === H3 转换通用管线节点：规则加载 / 门禁 / 模型复核统一由节点壳封装 ===
def _h3_node_load():
    d = os.path.dirname(os.path.abspath(__file__))
    for _ in range(6):
        c = os.path.join(d, "fxai-h3-video-prompt", "scripts", "h3_pipeline_node.py")
        if os.path.isfile(c):
            s = _fi_util.spec_from_file_location("h3_pipeline_node", c)
            m = _fi_util.module_from_spec(s); s.loader.exec_module(m)
            return m
        d = os.path.dirname(d)
    raise RuntimeError("未找到 h3_pipeline_node.py（fxai-h3-video-prompt）")
H3_NODE = _h3_node_load()
# === /H3 转换通用管线节点 ===

# === 文件名唯一真相源：fxai-common/file_names.py（全链路文件名固化）===
def _fn_load():
    d = os.path.dirname(os.path.abspath(__file__))
    for _ in range(6):
        c = os.path.join(d, "fxai-common", "file_names.py")
        if os.path.isfile(c):
            s = _fi_util.spec_from_file_location("file_names", c)
            m = _fi_util.module_from_spec(s); s.loader.exec_module(m)
            return m
        d = os.path.dirname(d)
    raise RuntimeError("未找到 file_names.py（fxai-common）")
FN = _fn_load()
# === /文件名唯一真相源 ===

import sys
import json
import re
import argparse

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_DIR = os.path.dirname(HERE)
WORKSPACE = os.environ.get("FXAI_WORKSPACE") or os.environ.get("FXAI_MV_WORKSPACE") or ""


def _workspace():
    if WORKSPACE and os.path.isdir(WORKSPACE):
        return WORKSPACE
    env_ws = os.environ.get("FXAI_WORKSPACE_ROOT")
    if env_ws and os.path.isdir(env_ws):
        return env_ws
    raise RuntimeError("未定位工作区：请设 FXAI_WORKSPACE=<工作区目录>（含 config.json）")


def load_global():
    p = os.path.join(os.path.expanduser("~"), ".workbuddy", "fxai_global.json")
    with open(p, encoding="utf-8") as f:
        cfg = json.load(f)
    # 全局配置本机私有、不随技能包分发：依赖节点（avatars/role_pairs…）有就取、没有就初始化补全
    try:
        import importlib.util as _iu
        _d = os.path.dirname(SKILL_DIR)
        _gc_path = os.path.join(_d, "fxai-common", "global_config.py")
        if os.path.isfile(_gc_path):
            _s = _iu.spec_from_file_location("gc_story", _gc_path)
            _gc = _iu.module_from_spec(_s)
            _s.loader.exec_module(_gc)
            cfg, _ = _gc.ensure_default_sections(cfg, write=True)
    except Exception:
        pass  # 补全失败不阻塞立项；各读取口自身也有兜底
    return cfg


def resolve_cast(gcfg, cast_key):
    pairs = (gcfg.get("role_pairs") or {})
    if cast_key not in pairs:
        raise RuntimeError("角色组合 %r 不在配置 role_pairs（可用：%s）"
                           % (cast_key, "、".join(pairs)))
    cast = pairs[cast_key]
    members = cast.get("members") or []
    chars = [m.get("key") for m in members if m.get("key")]
    char_rels = {m.get("key"): m.get("ref_server") for m in members if m.get("key")}
    return chars, char_rels, members


def has_avatar_intent(gcfg, brief):
    """需求文本是否表达『用头像』意图：命中头像关键词或其别名即 True。"""
    av = gcfg.get("avatars") or {}
    triggers = [av.get("avatar_keyword") or "头像"]
    pairs = av.get("pairs") or {}
    default = av.get("default_pair") or ""
    triggers += list((pairs.get(default) or {}).get("alias") or [])
    return any(t and t in (brief or "") for t in triggers)


def resolve_avatars(gcfg, avatar_key=""):
    """从全局 avatars 节取头像组合（重生路线）：角色 key 与 char_rels 指向 avatar/*.png。
    char_rels 指向 avatar/ 而非 views/ → cast_reuse 判定落空 → produce_song 走四视图生成。
    """
    av = gcfg.get("avatars") or {}
    pairs = av.get("pairs") or {}
    key = (avatar_key or av.get("default_pair") or "").strip()
    pair = pairs.get(key) or {}
    if not pair:
        for name, p in pairs.items():
            if key in (p.get("alias") or []):
                pair, key = p, name
                break
    if not pair:
        raise RuntimeError("头像组合 %r 不在配置 avatars.pairs（可用：%s）"
                           % (key, "、".join(pairs) or "无"))
    members = pair.get("members") or []
    chars = [m.get("key") for m in members if m.get("key")]
    char_rels = {m.get("key"): m.get("avatar") for m in members if m.get("key") and m.get("avatar")}
    return chars, char_rels, members, key


def write_song_md(path, theme, chars, nodes, reuse=False):
    """写歌曲草稿。命中现成套系复用时角色形象由参考图锁定，不写「## 穿搭」段——
    复用模式写穿搭属违规（规范：复用视图不写穿搭/形制描述），且下游 produce_song 的
    穿搭门禁对复用模式已跳过；这里从内容源头一致处理，避免提示执行者去写穿搭。"""
    lead = chars[0] if chars else "主角"
    lines = [
        "# 歌曲：剧情 MV 叙事歌词",
        "",
        "## 主题",
        theme,
        "",
        "## 歌词",
        "[前奏]",
        "（前奏占位：无唱词也保留本节点，不得删）",
        "",
        "[主歌1]",
        "（按主题写第一段叙事歌词：交代时间地点与主角起念；每段对应一个可拍画面）",
        "",
        "[副歌]",
        "（写核心事件与情绪钩子，是整首歌讲的故事高潮）",
        "",
        "[主歌2]",
        "（写相遇/相处的具体事件推进）",
        "",
        "[桥段]",
        "（写转折或心事，画面由明亮转内省）",
        "",
        "[尾奏]",
        "（尾奏占位：无唱词也保留本节点，不得删）",
        "",
        "## 曲风",
        "（写曲风关键词：如 温暖电子 / 未来感 / 舒缓流行；先查 fxai-music-style-dict；必须写数值 BPM，如 约76 BPM，不得只写中速/抒情）",
        "",
        "## 音乐描述",
        "（caption 三段式：场景 / 情绪 / 声音质感）",
        "",
    ]
    if not reuse:
        # 仅「从头生成四视图」的场景才需要穿搭描述；命中复用时形象由参考图锁定，不写。
        lines += ["## 穿搭",
                  "%s：按角色组合锚点写当歌穿搭（发型/妆容/服装，面貌由参考图锁定）" % lead,
                  ""]
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines))



def write_making(path, chars, char_rels, avatar_mode=False, avatar_pair_key="",
                 sound_mode=None):
    data = {
        "prompt_rules": {
            "story_mode": True,
            "head_by_seg": {},
            "pair_lock": True if len(chars) >= 2 else False,
        },
        "characters": chars,
        "char_rels": char_rels,
        "char_outfits": {c: "" for c in chars},
        "scene_rels": {},
        "prop_rels": {},
        "assets": {"char_rels": [], "scene_rels": [], "prop_rels": []},
        "music_model": "yue2",
        "sound_mode": sound_mode or ADVIS.SOUND_MODES[0],
        "nodes": [],
        "timeline": {"enabled": False, "person": "", "stages": []},
    }
    if avatar_mode:
        # 头像重生标记：参考图来自全局 avatars 节（avatar/*.png），不是 views 现成套系；
        # cast_reuse 判定自动落空，produce_song 据此走四视图生成路线。
        data["avatar_regenerate"] = True
        data["avatar_pair"] = avatar_pair_key
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")


def write_project_def(path, song, theme, chars, char_rels, gcfg,
                      avatar_mode=False, avatar_pair_key=""):
    """立项落项目定义 project_def.json（标准配置锚点，与 制作.json/任务链.json 同级）。

    项目身份与资源对齐基准：title/slug/type 标识项目；characters 记录角色 → 参考图
    （现成套系复用走公用 views/）；server_subdir 遵循 MV 管线固定目录（不按项目派生，
    见 fxai-standard/01-产出铁律.md）。立项即落，不依赖后续环节补写。
    """
    slug = re.sub(r"[^A-Za-z0-9_]+", "_", song).strip("_") or "mv"
    # server_subdir 是项目级「素材兜底目录」（项目 token，shortdrama_<slug>）：
    # 场景图/道具图各有固定用途目录（song_ref_scene / song_ref_prop，白名单固定名），
    # 人物走公用 views/；视频输出目录固定 sucai，写死在 story_render_shortdrama.py
    # 的 save_dir，不属于 project_def。此处仍是独立素材兜底目录，不填 sucai。
    sd = (gcfg.get("mv_server_subdir") or "shortdrama_yishengxiangyue")
    _std = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                         '..', '..', 'fxai-standard', 'scripts'))
    if _std not in sys.path:
        sys.path.insert(0, _std)
    from render_out_dirs import out_dir as _out_dir
    data = {
        "title": song,
        "slug": slug,
        "type": "story_mv",
        "theme": theme or song,
        "server_subdir": sd,
        "video_subdir": _out_dir('storymv', 'fxai-story-mv'),
        "characters": {c: {"ref": char_rels.get(c, ""),
                           "shared": bool(char_rels.get(c))}
                       for c in chars},
        "scenes": {},
        "source": {"role_pairs_key": None, "global_config": "fxai_global.json",
                   "avatar_mode": avatar_mode, "avatar_pair": avatar_pair_key},
        "note": ("剧情 MV 项目定义；角色走头像重生路线（全局 avatars 节 avatar/*.png 当面部参考"
                 "生成四视图），不走 views 套系复用；" if avatar_mode else
                 "剧情 MV 项目定义；角色形象走全局现成套系复用（公用 views/），")
                + "MV 素材目录沿用管线固定默认值，不按项目名派生。",
    }
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
    return data


def write_chain(path, gcfg, song="", sound_mode=None):
    """登记剧情 MV 任务链：理解意图 → 立项 → 歌词 → 音乐 → 总纲规划 → 场景设计 → 逐镜表演 → 人物图 → 道具图 → 场景图 → H3提示词转换 → 渲染出片 → 收尾清理 → 验收交付。

    每个环节按单一职责 + 统一范式：来源入(生成/复用) → 本环节职责 → 门禁出(验最终产物)。
    首环节「理解意图」：执行器递系统提示词 + 需求.md 的用户原始输入，模型完整理解
    意图/目标/注意事项与技能缺口后落盘 需求理解.md；理解透了才进立项与创作。
    质检即门禁：人物图/场景图的出口门禁直接跑质检脚本验最终图，与来源无关，不单设质检节点。
    任务名只用链上正式名，不带括号补充或内部编号；序号与文件名由程序补。
    """
    py = gcfg.get("python_exe") or sys.executable
    STD = os.path.dirname(SKILL_DIR)               # skills 根
    p_blueprint = os.path.join(SKILL_DIR, "scripts", "story_blueprint_gate.py")
    p_scene = os.path.join(SKILL_DIR, "scripts", "story_scene_design.py")
    p_cine = os.path.join(SKILL_DIR, "scripts", "story_cinematography_gate.py")
    p_gate = os.path.join(SKILL_DIR, "scripts", "story_storyboard_gate.py")
    p_char_qc = os.path.join(SKILL_DIR, "scripts", "story_char_qc.py")
    p_prop_gate = os.path.join(SKILL_DIR, "scripts", "story_prop_gate.py")
    # ★ 音乐阶段两个独立入口（单一职责，均不经过老管线 mv_pipeline / produce_song）：
    #   gen_music.py = 只生成音乐（产 音乐.wav）；fxai-audio-align/audio_align.py = 音频字幕对齐（产字幕/时间轴/歌词档，公共技能）
    p_music_gen = os.path.join(STD, "fxai-singing-mv", "gen_music.py")
    p_handoff_gate = os.path.join(STD, "fxai-singing-mv", "scripts", "music_handoff_gate.py")
    p_duration = os.path.join(STD, "fxai-singing-mv", "scripts", "music_duration.py")
    p_align_gen = os.path.join(STD, "fxai-audio-align", "audio_align.py")
    # ★ 出图三环节各自调自己的技能独立入口（单一职责：入口内不含音乐/其它环节行为）
    p_role_gen = os.path.join(STD, "fxai-fourview-gen", "gen_role.py")
    p_prop_gen = os.path.join(STD, "fxai-scene-gen", "gen_prop.py")
    p_scene_gen = os.path.join(STD, "fxai-scene-gen", "gen_scene.py")
    p_render = os.path.join(SKILL_DIR, "scripts", "story_render_shortdrama.py")
    p_render_gate = os.path.join(SKILL_DIR, "scripts", "story_render_gate.py")
    p_post = os.path.join(SKILL_DIR, "scripts", "story_post.py")
    p_scene_audit = os.path.join(STD, "fxai-singing-mv", "scene_audit.py")
    p_chain_gate = os.path.join(STD, "fxai-standard", "scripts", "chain_gate.py")
    p_clean = os.path.join(STD, "fxai-standard", "scripts", "check_project_clean.py")
    p_purge = os.path.join(STD, "fxai-project-clean", "scripts", "clean_project.py")
    p_needs = os.path.join(STD, "fxai-understand-needs", "scripts", "needs.py")
    p_h3 = os.path.join(STD, "fxai-h3-video-prompt", "scripts", "h3_prompt_operator.py")
    p_story_spec = os.path.join(SKILL_DIR, "scripts", "load_story_spec.py")
    p_std_spec = os.path.join(STD, "fxai-standard", "scripts", "load_std_spec.py")
    p_master_build = os.path.join(STD, "fxai-common", "master_build.py")
    p_film_spec = os.path.join(STD, "fxai-standard", "scripts", "load_film_spec.py")
    p_h3_spec = os.path.join(STD, "fxai-h3-video-prompt", "load_h3_spec.py")
    q = lambda s: '"%s"' % s.replace('"', '\\"')
    Q = q(py)
    _making = os.path.join(os.path.dirname(path), FN.MAKING_NAME)
    try:
        _rels = list((json.load(open(_making, encoding="utf-8")).get("char_rels") or {}).values())
    except (OSError, ValueError):
        _rels = []
    _char_out = [] if _rels and all(str(r).startswith("views/") for r in _rels) else [FN.CHAR_IMAGE_1]
    # 规范已从 md 手册改为程序内置：spec 路牌改成可直接执行的加载命令。
    S = lambda *keys: "%s %s %s" % (Q, q(p_story_spec), " ".join(keys))
    STDS = lambda *keys: "%s %s %s" % (Q, q(p_std_spec), " ".join(keys))
    # 影视公共规范（含 18 摄影指导路牌）由 fxai-standard 的加载器吐出，也是程序内置。
    F = lambda *keys: "%s %s %s" % (Q, q(p_film_spec), " ".join(keys))
    # H3 提示词写作规范（距离/幅度/落点 + 创作层→模型词表转译）：程序直读，不挂 md 手册。
    # 支持传册号：H() 出主规范，H("10") 出「运镜与镜头调度通用范式」（多 [Shot N] 硬切 + 详细度八要素）。
    H = lambda *keys: "%s %s %s" % (Q, q(p_h3_spec), " ".join(keys))
    # 文件名全部取唯一真相源；视频名后缀由项目实测尺寸生成。
    _proj = os.path.dirname(os.path.abspath(path))
    V_MASTER = FN.video_name(FN.VIDEO_BASE_MASTER, _proj)
    V_FINAL = FN.video_name(FN.VIDEO_BASE_FINAL, _proj)
    _VWH = V_MASTER.rsplit("_", 1)[-1].rsplit(".", 1)[0]
    V_W, V_H = _VWH.split("x") if "x" in _VWH else ("1280", "768")
    COVER_H = NAMING.cover_image(V_W, V_H)
    COVER_V = NAMING.cover_image(1080, 1440)

    # 范式：每环节 来源入(source) → 职责(run) → 门禁出(gate)；状态由 chain_run.py 写回。
    # run = 本环节职责；gate = 出口门禁（验最终产物，来源无关，质检即门禁）；人工节点 run 可空。
    # 出图节点的 gate 直接跑对应质检脚本；不单设「图质检」节点。
    # 链首「理解需求」由通用类 NeedsFlow 生成，gate 走 needs.py：对话澄清 + 用户确认才放行。
    intent = NeedsFlow(".").first_node(
        name="理解需求",
        spec=[S("00"), "fxai-understand-needs/load_needs_spec.py 01"],
        gate_cmd="%s %s . gate" % (Q, q(p_needs)),
        role="剧情MV需求分析师",
    )
    tasks = [
        intent,
        {"id": "init", "name": "立项", "source": "generate", "run": "",
         "outputs": [FN.SONG, FN.MAKING_NAME, FN.PROJECT_DEF, FN.CHAIN_NAME],
         "spec": [S("00"), S("01")],
         "gate": "%s %s . files %s %s %s %s --upstream intent" % (
             Q, q(p_chain_gate), FN.SONG, FN.MAKING_NAME, FN.PROJECT_DEF, FN.CHAIN_NAME)},
        {"id": "lyrics", "name": "叙事歌词定稿", "source": "generate", "run": "",
         "outputs": [FN.SONG],
         "spec": [S("01"), S("09")],
         "gate": "%s %s . lyrics %s --upstream init && %s %s . --require-duration" % (
             Q, q(p_chain_gate), FN.SONG, Q, q(p_handoff_gate))},
        {"id": "music", "name": "出音乐", "source": "generate",
         "run": "%s %s . --apply && %s %s --song=%s" % (
             Q, q(p_duration), Q, q(p_music_gen), q(song)),
         "outputs": [FN.MUSIC],
         "intermediates": ["_music_ref.json"],
         "gate": "%s %s . files %s --upstream lyrics" % (
             Q, q(p_chain_gate), FN.MUSIC)},
        {"id": "align", "name": "逐字对齐", "source": "generate",
         "run": "%s %s --song=%s" % (Q, q(p_align_gen), q(song)),
         "outputs": [FN.LYRICS_AXIS, FN.SUBTITLE],
         "intermediates": ["_align_verify.json", "_transcript.md",
                           "_transcript_s1.md", "_transcript_s2.md", "_transcript_s3.md",
                           "_vad_xcheck.json", "_vocal_spans.json", "_vocal_vad.json",
                           "_人声.wav", "_人声_fp.json", "_字幕核定.json", "人声.wav", "字幕.srt", "歌词.md"],
         "gate": "%s %s . files %s %s --upstream music" % (
             Q, q(p_chain_gate), FN.LYRICS_AXIS, FN.SUBTITLE)},
        {"id": "blueprint", "name": "总纲规划", "source": "generate", "run": "",
         "outputs": [FN.BLUEPRINT],
         "spec": [S("08")],
         "gate": "%s %s ." % (Q, q(p_blueprint)),
         "role": "总导演"},
        {"id": "scene", "name": "场景设计", "source": "generate",
         "run": "%s %s --plan ." % (Q, q(p_scene)),
         "outputs": [FN.STORYLINE, FN.SCENE_MATERIAL, FN.STORYBOARD],
         # 场景设计底稿/骨架：--plan 产出编排表，逐镜时长骨架供门禁豁免均分判定
         "intermediates": ["场景编排表.md", "分镜骨架.md", "分镜骨架.json", FN.STORYLINE, FN.SCENE_MATERIAL, FN.STORYBOARD],
         "spec": [S("08"),
                  S("01"),
                  S("02"),
                  S("05"),
                  S("07"),
                  H("10"),
                  F("16"),
                  F("18"),
                  F("27")],
         "gate": "%s %s --check . && %s %s ." % (Q, q(p_scene), Q, q(p_cine)),
         "role": "摄影指导"},
        {"id": "storyboard", "name": NAMING.standard("storyboard")["name"], "source": "generate", "run": "",
         "outputs": [FN.STORYBOARD],
         "spec": [S("03"),
                  S("05"),
                  S("07"),
                  H("10"),
                  F("16"),
                  F("27")],
         "gate": "%s %s ." % (Q, q(p_gate)),
         "role": "分镜师"},
        {"id": "char_image", "name": "角色生成", "source": "mixed",
         "run": "%s %s --song=%s --lock-storyboard" % (Q, q(p_role_gen), q(song)),
         "outputs": _char_out,
         "spec": [S("04")],
         "gate": "%s %s ." % (Q, q(p_char_qc))},
        {"id": "prop_image", "name": "道具生成", "source": "mixed",
         "run": "%s %s --song=%s --lock-storyboard" % (Q, q(p_prop_gen), q(song)),
         "outputs": [FN.PROP_LIST],
         "spec": [S("08"),
                  S("04")],
         "gate": "%s %s ." % (Q, q(p_prop_gate))},
        {"id": "scene_image", "name": "场景生成", "source": "mixed",
         "run": "%s %s --song=%s --lock-storyboard" % (Q, q(p_scene_gen), q(song)),
         "outputs": [FN.SCENE_IMAGE_1],
         "intermediates": ["场景提示词.md", "场景清单.md", "场景验收表.md"],
         "gate": "%s %s --root . --generated --strict" % (Q, q(p_scene_audit))},
        # 渲染只出母版（含模板自带音轨，不混音、不成片）；音频清洗与合成交给后续各环节。
        # 🔴 H3 转换通用管线节点（规范加载 + 确定性门禁 + 模型复核统一由节点壳封装）
        H3_NODE.node(py=py, run="%s %s --apply ." % (Q, q(p_h3)),
                     name=NAMING.standard("h3_prompt")["name"], outputs=[FN.SIX_PANEL_PROMPT],
                     intermediates=["_h3_payload.json"],
                     profile="narrative", review_id="mv_prompt",
                     上报目标="scene_image", role="提示词审核官", 生成角色="H3提示词工程师"),
        {"id": "render", "name": "渲染出片", "source": "generate",
         "run": "%s %s ." % (Q, q(p_render)),
         "outputs": [V_MASTER],
         "spec": [S("04")],
         "gate": "%s %s ." % (Q, q(p_render_gate)),
         "上报目标": "h3_prompt", "role": "H3提示词工程师"},
        # 剥离音轨（渲染后第一步）：删掉模板内置的音乐与音效 → 纯画面母版，再往下配我们的音频。
        {"id": "master", "name": "母版生成", "source": "generate",
         "run": "%s %s ." % (Q, q(p_master_build)),
         "outputs": [V_MASTER],
         "spec": ["%s %s --help" % (Q, q(p_master_build))],
         "gate": "%s %s . --verify" % (Q, q(p_master_build)),
         "上报目标": "render", "role": "H3提示词工程师"},
        {"id": "strip_audio", "name": "剥离音轨", "source": "generate",
         "run": "%s %s . --stage strip-audio" % (Q, q(p_post)),
         "outputs": [V_MASTER],
         "spec": [S("04")],
         "gate": "%s %s . --stage strip-audio-gate" % (Q, q(p_post))},
        # 环境音效（可选）：按分镜场景情节 + 时长生成，起点由分镜时间轴对齐；未配置则跳过。
        {"id": "sfx", "name": "环境音效", "source": "generate",
         "run": "%s %s . --stage gen-sfx" % (Q, q(p_post)),
         "outputs": [],
         "spec": [S("04")],
         "gate": "%s %s . --stage gen-sfx-gate" % (Q, q(p_post))},
        # 合并音频（剧情 MV 专属）：音乐.wav 是全局产物不重复拷贝；有音效才混一条过程区试听音轨，不产出配乐视频。
        {"id": "merge_audio", "name": "合并音频", "source": "generate",
         "run": "%s %s . --stage merge-audio" % (Q, q(p_post)),
         "outputs": [],
         "spec": [S("04")],
         "gate": "%s %s . --stage merge-audio-gate" % (Q, q(p_post))},
        # 烧字幕：只生成花字时间轴配置，花字渲染延后到成片环节现场做，不产出带字幕视频。
        {"id": "burn_subtitle", "name": "烧字幕", "source": "generate",
         "run": "%s %s . --stage burn-subtitle" % (Q, q(p_post)),
         "outputs": [],
         "spec": [S("04")],
         "gate": "%s %s . --stage burn-subtitle-gate" % (Q, q(p_post))},
        # 生成封面：复用 fxai-poster 出横版 + 竖版封面。
        {"id": "cover", "name": "生成封面", "source": "generate",
         "run": "%s %s . --stage cover" % (Q, q(p_post)),
         "outputs": [FN.COVER_JSON, COVER_H, COVER_V],
         "intermediates": ["18_生成封面_01_封面提示词.md"],
         "spec": [S("04")],
         "gate": "%s %s . --stage cover-gate" % (Q, q(p_post))},
        # 成片：一次成型（母版画面 + 音乐/音效混音 + 花字叠层 + 封面段 + 角标 + 交付编码）。
        {"id": "finalize", "name": "成片", "source": "generate",
         "run": "%s %s . --stage finalize" % (Q, q(p_post)),
         "outputs": [V_FINAL],
         "spec": [S("04")],
         "gate": "%s %s . --stage finalize-gate" % (Q, q(p_post))},
        # 人工审核（成片之后）：默认跳过、程序接点自动放行；仅当 制作.json.need_manual_review=true
        # 时才卡人工确认。审核对象是已成片的视频（不是早期配乐），符合「生成视频过后才审核」。
        {"id": "audio_review", "name": "人工审核", "source": "generate",
         "run": "%s %s . --stage review-auto" % (Q, q(p_post)),
         "outputs": [FN.AUDIO_REVIEW],
         "spec": [S("04")],
         "gate": "%s %s . --stage review-gate" % (Q, q(p_post))},
        ADVIS.node(int(V_W), int(V_H)),
        {"id": "cleanup", "name": "收尾清理", "source": "generate",
         "run": "%s %s . --apply" % (Q, q(p_purge)),
         "outputs": [],
         "spec": ["fxai-project-clean/scripts/load_fxai-project-clean_spec.py 01"],
         "gate": "%s %s . --verify" % (Q, q(p_purge))},
        {"id": "deliver", "name": "验收交付", "source": "generate", "run": "",
         "outputs": [V_FINAL],
         "spec": [S("04"), STDS("01")],
         "gate": "%s %s . --strict" % (Q, q(p_clean))},
    ]
    # 环节默认具名角色：每个环节都有 AI军团成员负责（角色缺口补齐）。
    # 已有显式 role 的节点保留其声明；其余按现实剧组岗位在此固化。
    DEFAULT_ROLE = {
        "init": "制片人", "lyrics": "作词人", "music": "音乐总监",
        "char_image": "美术指导", "prop_image": "美术指导", "scene_image": "美术指导",
        "strip_audio": "录音师", "sfx": "录音师", "merge_audio": "录音师",
        "audio_review": "录音师", "burn_subtitle": "剪辑师", "cover": "美术指导",
        "finalize": "剪辑师", "ad_visual": "视觉设计师",
        "cleanup": "制片人", "deliver": "交付质检官",
    }
    for i, t in enumerate(tasks):
        t.setdefault("上报目标", tasks[i - 1]["id"] if i else "")
        t.setdefault("role", DEFAULT_ROLE.get(t.get("id"), ""))
        # 供料资料：从注册表程序数据取本环节要直读的资料读取命令（程序即规范，不读 MD）。
        feeds = FEEDER.feeds_for(t.get("id"))
        if feeds:
            t["feeds"] = feeds
        t["status"] = "pending"
        t["started_at"] = ""
        t["finished_at"] = ""
        t["gate_result"] = ""
        t["feeds_loaded"] = False
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump({"pipeline": "story-mv", "sound_mode": sound_mode or ADVIS.SOUND_MODES[0],
                   "tasks": tasks}, f, ensure_ascii=False, indent=2)
        f.write("\n")


def refresh_feeds(path):
    """重刷既有 MV 项目任务链的 feeds（唯一改动点），不动状态/产物/门禁。

    老项目立项时的任务链是代码快照：后来 feeder_registry 给 storyboard/h3_prompt
    补挂了 h3_spec（运镜词表 load_h3_spec.py 10 等）等 feed，老项目任务链里没有，
    chain_run run 遍历 feeds 时看不到，运镜/规范就永远不会被程序直读喂给模型。
    本命令用当前代码真源 FEEDER.feeds_for 按环节 id 重算 feeds 并写回，与重新立项等价、零副作用。

    返回 (changed, detail)：changed=是否有环节 feeds 变化；detail=人类可读差异摘要。
    """
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    changed, detail = False, []
    for t in data.get("tasks", []):
        old = t.get("feeds") or []
        new = FEEDER.feeds_for(t.get("id")) or []
        old_keys = [(x.get("layer"), x.get("stage")) for x in old if isinstance(x, dict)]
        new_keys = [(x.get("layer"), x.get("stage")) for x in new if isinstance(x, dict)]
        if old_keys != new_keys:
            changed = True
            added = [k for k in new_keys if k not in old_keys]
            removed = [k for k in old_keys if k not in new_keys]
            detail.append("  %s：+%s%s" % (
                t.get("id"),
                ",".join("%s·%s" % k for k in added) or "无",
                ("  -" + ",".join("%s·%s" % k for k in removed)) if removed else ""))
        t["feeds"] = new
    if changed:
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.write("\n")
    return changed, detail


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--song")
    ap.add_argument("--theme", default="")
    ap.add_argument("--cast", default="",
                    help="role_pairs 角色组合 key（现成套系复用路线；与 --avatars 二选一）")
    ap.add_argument("--avatars", default="", const=True, nargs="?",
                    help="头像重生路线：用全局 avatars 节的真人头像生成角色四视图；"
                         "传组合 key 指定，留空则用 default_pair。需求提到『头像』而没给 --cast 时自动启用")
    ap.add_argument("--brief", default="",
                    help="用户原始需求文本（第一步理解意图的输入源；原样落盘 需求.md）")
    ap.add_argument("--orientation", default="landscape", choices=("landscape", "portrait"),
                    help="画幅方向：landscape 横屏 / portrait 竖屏（默认横屏；决定文件名分辨率后缀）")
    ap.add_argument("--sound-mode", default=ADVIS.SOUND_MODES[0], choices=ADVIS.SOUND_MODES,
                    help="声音三模式：内置台词 / 外置配音 / 内置解说（别名内置旁白）")
    ap.add_argument("--refresh-feeds", metavar="项目目录",
                    help="只重刷既有项目任务链的 feeds 供料层（代码升级后同步老项目，不改状态/产物）")
    args = ap.parse_args()

    if args.refresh_feeds:
        chain = os.path.join(os.path.abspath(args.refresh_feeds), FN.CHAIN_NAME)
        if not os.path.isfile(chain):
            print("[story_init] 任务链不存在：%s" % chain, file=sys.stderr)
            return 2
        changed, detail = refresh_feeds(chain)
        if changed:
            print("[story_init] feeds 已按当前代码真源重刷：")
            print("\n".join(detail))
        else:
            print("[story_init] feeds 已是最新，无需刷新")
        return 0
    if not args.song:
        ap.error("立项需要 --song（或用 --refresh-feeds 只刷供料层）")

    ws = _workspace()
    theme = args.theme or args.song
    gcfg = load_global()
    # 路线分叉：--avatars 显式启用，或需求提到『头像』且未指定 --cast → 头像重生；
    # 否则走 role_pairs 现成套系复用。两条路线角色来源不同，绝不混用。
    avatar_mode = bool(args.avatars) or (bool(args.brief) and not args.cast
                                         and has_avatar_intent(gcfg, args.brief))
    avatar_pair_key = ""
    if avatar_mode:
        _akey = "" if args.avatars is True else str(args.avatars or "")
        chars, char_rels, members, avatar_pair_key = resolve_avatars(gcfg, _akey)
    else:
        if not args.cast:
            raise RuntimeError("未指定路线：需 --cast（现成套系）或 --avatars/需求含『头像』（头像重生）")
        chars, char_rels, members = resolve_cast(gcfg, args.cast)

    proj = os.path.join(ws, args.song)
    os.makedirs(proj, exist_ok=True)
    nodes = ["[前奏]", "[主歌1]", "[副歌]", "[主歌2]", "[桥段]", "[尾奏]"]

    NeedsFlow(proj).write(args.brief, theme, chars)   # 落盘 需求.md + 初始化确认状态
    # 复用判定：头像重生模式强制 reuse=False——要写穿搭段（古装造型靠文字生成），
    # 且 char_rels 指向 avatar/*.png 不在 views 登记表里，cast_reuse 自然落空走四视图生成。
    # 现成套系模式：角色全部来自 role_pairs 参考图 → reuse=True → 不写穿搭段。
    reuse = (not avatar_mode) and bool(chars) and all(char_rels.get(c) for c in chars)
    write_song_md(fi.path(proj, FN.SONG), theme, chars, nodes, reuse=reuse)
    write_project_def(os.path.join(proj, FN.PROJECT_DEF), args.song, theme, chars, char_rels,
                      gcfg, avatar_mode=avatar_mode, avatar_pair_key=avatar_pair_key)
    write_making(os.path.join(proj, FN.MAKING_NAME), chars, char_rels,
                 avatar_mode=avatar_mode, avatar_pair_key=avatar_pair_key,
                 sound_mode=args.sound_mode)
    # 先把实测尺寸写进 制作.json，write_chain 才能按实测生成视频文件名后缀。
    _size_w, _size_h = FN.default_size(args.orientation)
    _mk_path = os.path.join(proj, FN.MAKING_NAME)
    try:
        with open(_mk_path, encoding="utf-8") as _f:
            _mk = json.load(_f)
        _mk.setdefault("video_size", [_size_w, _size_h])
        with open(_mk_path, "w", encoding="utf-8", newline="\n") as _f:
            json.dump(_mk, _f, ensure_ascii=False, indent=2)
            _f.write("\n")
    except (OSError, ValueError):
        pass
    write_chain(os.path.join(proj, FN.CHAIN_NAME), gcfg, args.song, sound_mode=args.sound_mode)
    # 立项时即落盘文件索引：把任务链声明的创作文档登记为「逻辑名 -> NN_任务名_NN_原名」，
    # 之后各脚本按逻辑名读写、适配器据此转物理名，改名只动字典不碰脚本。
    fi.build(proj)
    renamed = fi.rename(proj, apply=True)
    for logical, physical in renamed:
        print("[story_init] 物理改名：%s -> %s" % (logical, physical))

    print("[story_init] 立项完成：%s" % proj)
    print("[story_init] 路线：%s" % (
        "头像重生（avatars 节 %s，头像当面部参考生成四视图，非 views 复用）" % avatar_pair_key
        if avatar_mode else "现成套系复用（role_pairs views）"))
    print("[story_init] 角色：%s" % "、".join(chars))
    print("[story_init] 任务链：%s（用 chain_run.py status / next 查下一步）"
          % os.path.join(proj, "任务链.json"))
    print("[story_init] 第一步：理解意图——执行器会把 需求.md 拼进系统提示词，"
          "按提示理解意图/目标/注意事项与技能缺口，落盘 需求理解.md")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
