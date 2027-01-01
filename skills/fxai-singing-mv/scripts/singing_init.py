#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""演唱式 MV 立项（任务链）：建目录 + 需求.md + 歌曲草稿 + 制作.json + 任务链.json。

用法：
  python singing_init.py --song=<歌名> --theme=<主题> --brief=<用户原始需求>
                         [--cast=<角色组合key> | --avatars] [--orientation=landscape|portrait]

任务链 13 节点（任务名全语义化，14 册范式）：
  理解需求 → 立项 → 写词定曲风 → 出音乐与逐字对齐 → 人物图 → 场景图 →
  演唱提示词转换 → 渲染出片 → 烧字幕 → 生成封面 → 成片 → 收尾清理 → 验收交付

立项只产出音乐之前的任务产物，并把用户原始需求落盘 需求.md，供链首「理解需求」
由执行器拼进系统提示词递给模型。音乐/出图/提示词/渲染各环节由任务链逐节点推进。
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
        "# 歌曲：演唱式 MV 歌词",
        "",
        "## 主题",
        theme,
        "",
        "## 歌词",
        "[前奏]",
        "（前奏占位：无唱词也保留本节点，不得删）",
        "",
        "[主歌1]",
        "（按主题写第一段演唱歌词：交代情境与主角心绪；每段对应一个可拍画面）",
        "",
        "[副歌]",
        "（写核心情绪钩子，是整首歌演唱高潮）",
        "",
        "[主歌2]",
        "（写情绪推进的具体事件）",
        "",
        "[桥段]",
        "（写转折或心事，画面由明亮转内省）",
        "",
        "[尾奏]",
        "（尾奏占位：无唱词也保留本节点，不得删）",
        "",
        "## 曲风",
        "（写曲风关键词：如 温暖电子 / 未来感 / 舒缓流行；先查 fxai-music-style-dict；必须写数值 BPM，如 约82 BPM，不得只写中速/抒情）",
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



def write_making(path, chars, char_rels, avatar_mode=False, avatar_pair_key=""):
    data = {
        "prompt_rules": {
            "story_mode": False,
            "head_by_seg": {},
            "pair_lock": True if len(chars) >= 2 else False,
        },
        "characters": chars,
        "char_rels": char_rels,
        "char_outfits": {c: "" for c in chars},
        "scene_rels": {},
        "prop_rels": {},
        "music_model": "yue2",
        "char_sources": {c: {"mode": "generate"} for c in chars},
        "scene_sources": {},
        "nodes": [],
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
        "type": "singing_mv",
        "theme": theme or song,
        "server_subdir": sd,
        "video_subdir": _out_dir('mv', 'fxai-singing-mv'),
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


def write_chain(path, gcfg, song=""):
    """登记演唱式 MV 任务链（14 册范式，任务名全语义化，单一职责 + 门禁 + 上报目标）。

    理解需求 → 立项 → 写词定曲风 → 出音乐与逐字对齐 → 人物图 → 场景图 →
    演唱提示词转换 → 渲染出片 → 烧字幕 → 生成封面 → 成片 → 收尾清理 → 验收交付

    每节点 run/gate 只写任务名，工具路径关在 task_entry.py 封装内（黑盒封装）；
    状态字段由 chain_run.py 执行当场写回。质检并入出图节点门禁，不单设节点。
    """
    py = gcfg.get("python_exe") or sys.executable
    STD = os.path.dirname(SKILL_DIR)               # skills 根
    p_entry = os.path.join(SKILL_DIR, "scripts", "task_entry.py")
    p_spec = os.path.join(SKILL_DIR, "scripts", "load_singing_spec.py")
    p_std_spec = os.path.join(STD, "fxai-standard", "scripts", "load_std_spec.py")
    p_master_build = os.path.join(STD, "fxai-common", "master_build.py")
    q = lambda s: '"%s"' % s.replace('"', '\\"')
    Q = q(py)
    # 任务名黑盒封装：run/gate 一律只写任务名，工具路径关在 task_entry.py 内。
    S = lambda *keys: "%s %s %s" % (Q, q(p_spec), " ".join(keys))
    STDS = lambda *keys: "%s %s %s" % (Q, q(p_std_spec), " ".join(keys))
    # H3 通用运镜底座（10 册：多 [Shot N] 硬切 + 详细度八要素），与 MV 业务规范并用。
    p_h3_spec = os.path.join(STD, "fxai-h3-video-prompt", "load_h3_spec.py")
    Hh3 = lambda *keys: "%s %s %s" % (Q, q(p_h3_spec), " ".join(keys))
    _proj = os.path.dirname(os.path.abspath(path))
    V_MASTER = FN.video_name(FN.VIDEO_BASE_MASTER, _proj)
    V_FINAL = FN.video_name(FN.VIDEO_BASE_FINAL, _proj)
    EN = lambda name, action: "%s %s %s %s" % (Q, q(p_entry), q(name), action)

    intent = NeedsFlow(".").first_node(
        name="理解需求",
        spec=["fxai-understand-needs/load_needs_spec.py 01"],
        gate_cmd="%s %s . gate" % (
            Q, q(os.path.join(STD, "fxai-understand-needs", "scripts", "needs.py"))),
        role="演唱式MV需求分析师",
    )
    tasks = [
        intent,
        {"id": "init", "name": "立项", "source": "generate", "run": "",
         "outputs": [FN.SONG, FN.MAKING_NAME, FN.PROJECT_DEF, FN.CHAIN_NAME],
         "spec": [S("01")],
         "gate": EN("立项", "gate")},
        {"id": "lyrics", "name": "写词定曲风", "source": "generate", "run": "",
         "outputs": [FN.SONG],
         "spec": [S("05"), S("08"), S("09"), S("13")],
         "gate": EN("写词定曲风", "gate")},
        {"id": "music", "name": "出音乐与逐字对齐", "source": "generate", "run": EN("出音乐与逐字对齐", "run"),
         "outputs": [FN.MUSIC, FN.LYRICS_AXIS, FN.SUBTITLE],
         "intermediates": ["_align_verify.json", "_music_ref.json", "_transcript.md",
                           "人声.wav", "字幕.srt", "_字幕核定.json"],
         "spec": [S("03"), S("08"), S("09")],
         "gate": EN("出音乐与逐字对齐", "gate")},
        {"id": "char_image", "name": "人物图", "source": "mixed", "run": EN("人物图", "run"),
         "outputs": [FN.CHAR_IMAGE_1],
         "spec": [S("02")],
         # 出图节点门禁直接跑质检脚本验最终图（14/15册硬性，与来源无关）
         "gate": "%s %s ." % (Q, q(os.path.join(STD, "fxai-story-mv", "scripts", "story_char_qc.py")))},
        {"id": "scene_image", "name": "场景图", "source": "mixed", "run": EN("场景图", "run"),
         "outputs": [FN.SCENE_IMAGE_1],
         "spec": [S("02"), S("05")],
         "gate": "%s %s --root . --generated --strict" % (Q, q(os.path.join(SKILL_DIR, "scene_audit.py")))},
        {"id": "h3_prompt", "name": "演唱提示词转换", "source": "generate", "run": EN("演唱提示词转换", "run"),
         "outputs": [FN.SIX_PANEL_PROMPT],
         "intermediates": ["_h3_payload.json", "运镜提示词.md"],
         "spec": [S("10"), S("12"), Hh3("10")],
         "gate": EN("演唱提示词转换", "gate"),
         "role": "H3提示词工程师"},
        {"id": "render", "name": "渲染出片", "source": "generate", "run": EN("渲染出片", "run"),
         "outputs": [V_MASTER],
         "spec": [S("01"), S("02")],
         "gate": EN("渲染出片", "gate"),
         "role": "渲染工程师"},
        {"id": "master", "name": "母版生成", "source": "generate",
         "run": "%s %s ." % (Q, q(p_master_build)),
         "outputs": [V_MASTER],
         "spec": ["%s %s --help" % (Q, q(p_master_build))],
         "gate": "%s %s . --verify" % (Q, q(p_master_build)),
         "role": "渲染工程师"},
        {"id": "burn_subtitle", "name": "烧字幕", "source": "generate", "run": EN("烧字幕", "run"),
         "outputs": [V_FINAL],
         "spec": [S("03"), S("11")],
         "gate": EN("烧字幕", "gate"),
         "role": "剪辑师"},
        {"id": "cover", "name": "生成封面", "source": "generate", "run": EN("生成封面", "run"),
         "outputs": [FN.COVER_JSON],
         "spec": [S("05")],
         "gate": EN("生成封面", "gate"),
         "role": "美术指导"},
        {"id": "finalize", "name": "成片", "source": "generate", "run": EN("成片", "run"),
         "outputs": [V_FINAL],
         "spec": [S("05")],
         "gate": EN("成片", "gate"),
         "role": "剪辑师"},
        {"id": "cleanup", "name": "收尾清理", "source": "generate", "run": EN("收尾清理", "run"),
         "outputs": [V_FINAL],
         "spec": ["fxai-project-clean/scripts/load_fxai-project-clean_spec.py 01"],
         "gate": EN("收尾清理", "gate"),
         "role": "制片人"},
        {"id": "deliver", "name": "验收交付", "source": "generate", "run": "",
         "outputs": [V_FINAL],
         "spec": [S("05"), STDS("01")],
         "gate": EN("验收交付", "gate"),
         "role": "交付质检官"},
    ]
    DEFAULT_ROLE = {
        "init": "制片人", "lyrics": "作词人", "music": "音乐总监",
        "char_image": "美术指导", "scene_image": "美术指导",
        "h3_prompt": "H3提示词工程师", "render": "渲染工程师",
        "burn_subtitle": "剪辑师", "cover": "美术指导", "finalize": "剪辑师",
        "cleanup": "制片人", "deliver": "交付质检官",
    }
    for i, t in enumerate(tasks):
        t.setdefault("上报目标", tasks[i - 1]["id"] if i else "")
        t.setdefault("role", DEFAULT_ROLE.get(t.get("id"), ""))
        feeds = FEEDER.feeds_for(t.get("id"))
        if feeds:
            t["feeds"] = feeds
        t["status"] = "pending"
        t["started_at"] = ""
        t["finished_at"] = ""
        t["gate_result"] = ""
        t["feeds_loaded"] = False
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump({"pipeline": "singing-mv", "tasks": tasks}, f,
                  ensure_ascii=False, indent=2)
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
    ap.add_argument("--refresh-feeds", metavar="项目目录",
                    help="只重刷既有项目任务链的 feeds 供料层（代码升级后同步老项目，不改状态/产物）")
    args = ap.parse_args()

    if args.refresh_feeds:
        chain = os.path.join(os.path.abspath(args.refresh_feeds), FN.CHAIN_NAME)
        if not os.path.isfile(chain):
            print("[singing_init] 任务链不存在：%s" % chain, file=sys.stderr)
            return 2
        changed, detail = refresh_feeds(chain)
        if changed:
            print("[singing_init] feeds 已按当前代码真源重刷：")
            print("\n".join(detail))
        else:
            print("[singing_init] feeds 已是最新，无需刷新")
        return 0
    if not args.song:
        ap.error("立项需要 --song（或用 --refresh-feeds 只刷供料层）")

    ws = _workspace()
    theme = args.theme or args.song
    gcfg = load_global()
    # 路线分叉：--avatars 显式启用，或需求提到『头像』且未指定 --cast → 头像重生；
    # 否则走 role_pairs 现成套系复用。两条路线角色来源各自独立。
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
                 avatar_mode=avatar_mode, avatar_pair_key=avatar_pair_key)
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
    write_chain(os.path.join(proj, FN.CHAIN_NAME), gcfg, args.song)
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
