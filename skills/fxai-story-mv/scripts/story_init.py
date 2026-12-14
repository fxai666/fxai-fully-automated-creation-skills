#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""剧情 MV 立项：建目录 + 需求.md(用户原始需求) + 歌曲草稿 + 制作.json(story_mode=true) + 任务链.json。

用法：
  python story_init.py --song=<歌名> --theme=<故事主题> --cast=<角色组合key> --brief=<用户原始需求>

立项只产出音乐之前的任务产物，并把用户原始需求落盘 需求.md，供任务链首步
「理解意图」由执行器拼进系统提示词递给模型。故事线 / 场景 / 分镜在出音乐之后由
story_scene_design.py 按真实歌词时间轴编排，不在本步生成。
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

import sys
import json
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
        return json.load(f)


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


def write_song_md(path, theme, chars, nodes):
    lead = chars[0] if chars else "主角"
    lines = [
        "# 歌曲：剧情 MV 叙事歌词",
        "",
        "## 主题",
        theme,
        "",
        "## 歌词",
        "[Verse 1]",
        "（按主题写第一段叙事歌词：交代时间地点与主角起念；每段对应一个可拍画面）",
        "",
        "[Chorus]",
        "（写核心事件与情绪钩子，是整首歌讲的故事高潮）",
        "",
        "[Verse 2]",
        "（写相遇/相处的具体事件推进）",
        "",
        "[Bridge]",
        "（写转折或心事，画面由明亮转内省）",
        "",
        "[Outro]",
        "（写收束：一个动作、一个眼神、一个留白）",
        "",
        "## 曲风",
        "（写曲风关键词：如 温暖电子 / 未来感 / 舒缓流行；先查 fxai-music-style-dict）",
        "",
        "## 音乐描述",
        "（caption 三段式：场景 / 情绪 / 声音质感）",
        "",
        "## 穿搭",
        "%s：按角色组合锚点写当歌穿搭（发型/妆容/服装，面貌由参考图锁定）" % lead,
        "",
    ]
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines))



def write_making(path, chars, char_rels):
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
        "music_model": "yue2",
        "nodes": [],
    }
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")


def write_chain(path, gcfg):
    """登记剧情 MV 任务链：理解意图 → 立项 → 歌词 → 音乐 → 场景设计 → 逐镜表演 → 人物图 → 场景图 → 渲染出片 → 收尾清理 → 验收交付。

    每个环节按单一职责 + 统一范式：来源入(生成/复用) → 本环节职责 → 门禁出(验最终产物)。
    首环节「理解意图」：执行器递系统提示词 + 需求.md 的用户原始输入，模型完整理解
    意图/目标/注意事项与技能缺口后落盘 需求理解.md；理解透了才进立项与创作。
    质检即门禁：人物图/场景图的出口门禁直接跑质检脚本验最终图，与来源无关，不单设质检节点。
    任务名只用链上正式名，不带括号补充或内部编号；序号与文件名由程序补。
    """
    py = gcfg.get("python_exe") or sys.executable
    STD = os.path.dirname(SKILL_DIR)               # skills 根
    p_scene = os.path.join(SKILL_DIR, "scripts", "story_scene_design.py")
    p_gate = os.path.join(SKILL_DIR, "scripts", "story_storyboard_gate.py")
    p_char_qc = os.path.join(SKILL_DIR, "scripts", "story_char_qc.py")
    p_mv = os.path.join(STD, "fxai-mv-pipeline", "produce_song.py")
    p_render = os.path.join(SKILL_DIR, "scripts", "story_render_shortdrama.py")
    p_render_gate = os.path.join(SKILL_DIR, "scripts", "story_render_gate.py")
    p_post = os.path.join(SKILL_DIR, "scripts", "story_post.py")
    p_scene_audit = os.path.join(STD, "fxai-mv-pipeline", "scene_audit.py")
    p_chain_gate = os.path.join(STD, "fxai-standard", "scripts", "chain_gate.py")
    p_clean = os.path.join(STD, "fxai-standard", "scripts", "check_project_clean.py")
    p_purge = os.path.join(STD, "fxai-project-clean", "scripts", "clean_project.py")
    p_needs = os.path.join(STD, "fxai-understand-needs", "scripts", "needs.py")
    q = lambda s: '"%s"' % s.replace('"', '\\"')
    Q = q(py)

    # 范式：每环节 来源入(source) → 职责(run) → 门禁出(gate)；状态由 chain_run.py 写回。
    # run = 本环节职责；gate = 出口门禁（验最终产物，来源无关，质检即门禁）；人工节点 run 可空。
    # 出图节点的 gate 直接跑对应质检脚本；不单设「图质检」节点。
    # 链首「理解需求」由通用类 NeedsFlow 生成，gate 走 needs.py：对话澄清 + 用户确认才放行。
    intent = NeedsFlow(".").first_node(
        name="理解需求",
        spec=["fxai-understand-needs/references/01-对话澄清与确认.md"],
        gate_cmd="%s %s . gate" % (Q, q(p_needs)),
    )
    tasks = [
        intent,
        {"id": "init", "name": "立项", "source": "generate", "run": "",
         "outputs": ["歌曲.md", "制作.json", "任务链.json"],
         "spec": ["fxai-story-mv/references/01-叙事歌词与故事线.md"],
         "gate": "%s %s . files 歌曲.md 制作.json 任务链.json" % (Q, q(p_chain_gate))},
        {"id": "lyrics", "name": "叙事歌词定稿", "source": "generate", "run": "",
         "outputs": ["歌曲.md"],
         "spec": ["fxai-story-mv/references/01-叙事歌词与故事线.md"],
         "gate": "%s %s . lyrics 歌曲.md" % (Q, q(p_chain_gate))},
        {"id": "music", "name": "出音乐与逐字对齐", "source": "generate",
         "run": "%s %s --stage music" % (Q, q(p_mv)),
         "outputs": ["音乐.wav", "歌词时间轴.json", "字幕.ass"],
         "gate": "%s %s . files 音乐.wav 歌词时间轴.json 字幕.ass" % (Q, q(p_chain_gate))},
        {"id": "scene", "name": "场景设计", "source": "generate",
         "run": "%s %s --plan ." % (Q, q(p_scene)),
         "outputs": ["故事线.md", "场景素材.md", "分镜剧本.md"],
         "spec": ["fxai-story-mv/references/01-叙事歌词与故事线.md",
                  "fxai-story-mv/references/02-故事线转分镜.md",
                  "fxai-story-mv/references/05-电影叙事镜头语言.md"],
         "gate": "%s %s --check ." % (Q, q(p_scene))},
        {"id": "storyboard", "name": "逐镜表演与提示词门禁", "source": "generate", "run": "",
         "outputs": ["分镜剧本.md"],
         "spec": ["fxai-story-mv/references/03-剧情表演提示词规范.md",
                  "fxai-story-mv/references/05-电影叙事镜头语言.md"],
         "gate": "%s %s ." % (Q, q(p_gate))},
        {"id": "char_image", "name": "人物图", "source": "mixed",
         "run": "%s %s --stage char_image" % (Q, q(p_mv)),
         "outputs": ["图片/人物1.png"],
         "gate": "%s %s ." % (Q, q(p_char_qc))},
        {"id": "scene_image", "name": "场景图", "source": "mixed",
         "run": "%s %s --stage scene_image" % (Q, q(p_mv)),
         "outputs": ["图片/场景1.png"],
         "gate": "%s %s --root . --generated --strict" % (Q, q(p_scene_audit))},
        # 渲染只出母版（含模板自带音轨，不混音、不成片）；音频清洗与合成交给后续各环节。
        {"id": "render", "name": "渲染出片", "source": "generate",
         "run": "%s %s ." % (Q, q(p_render)),
         "outputs": ["母版_1280x768.mp4"],
         "spec": ["fxai-story-mv/references/04-生产与门禁.md"],
         "gate": "%s %s ." % (Q, q(p_render_gate))},
        # 剥离音轨（渲染后第一步）：删掉模板内置的音乐与音效 → 纯画面母版，再往下配我们的音频。
        {"id": "strip_audio", "name": "剥离音轨", "source": "generate",
         "run": "%s %s . --stage strip-audio" % (Q, q(p_post)),
         "outputs": ["母版_1280x768.mp4"],
         "spec": ["fxai-story-mv/references/04-生产与门禁.md"],
         "gate": "%s %s . --stage strip-audio-gate" % (Q, q(p_post))},
        # 环境音效（可选）：按分镜场景情节 + 时长生成，起点由分镜时间轴对齐；未配置则跳过。
        {"id": "sfx", "name": "环境音效", "source": "generate",
         "run": "%s %s . --stage gen-sfx" % (Q, q(p_post)),
         "outputs": [],
         "spec": ["fxai-story-mv/references/04-生产与门禁.md"],
         "gate": "%s %s . --stage gen-sfx-gate" % (Q, q(p_post))},
        # 合并音频（剧情 MV 专属）：删母版原音轨 → 替换 音乐.wav → 按场景时间段混环境音效。
        {"id": "merge_audio", "name": "合并音频", "source": "generate",
         "run": "%s %s . --stage merge-audio" % (Q, q(p_post)),
         "outputs": ["配乐_1280x768.mp4"],
         "spec": ["fxai-story-mv/references/04-生产与门禁.md"],
         "gate": "%s %s . --stage merge-audio-gate" % (Q, q(p_post))},
        # 人工审核：试听配乐，人工确认通过才放行；程序只验确认标记。
        {"id": "audio_review", "name": "人工审核", "source": "generate", "run": "",
         "outputs": ["音频审核确认.json"],
         "spec": ["fxai-story-mv/references/04-生产与门禁.md"],
         "gate": "%s %s . --stage review-gate" % (Q, q(p_post))},
        # 烧字幕：复用 MV 管线字幕烧录（libass），直接落 成片（含字幕，未加封面）。
        {"id": "burn_subtitle", "name": "烧字幕", "source": "generate",
         "run": "%s %s . --stage burn-subtitle" % (Q, q(p_post)),
         "outputs": ["成片_1280x768.mp4"],
         "spec": ["fxai-story-mv/references/04-生产与门禁.md"],
         "gate": "%s %s . --stage burn-subtitle-gate" % (Q, q(p_post))},
        # 生成封面：复用 fxai-poster 出横版 + 竖版封面。
        {"id": "cover", "name": "生成封面", "source": "generate",
         "run": "%s %s . --stage cover" % (Q, q(p_post)),
         "outputs": ["封面.json"],
         "spec": ["fxai-story-mv/references/04-生产与门禁.md"],
         "gate": "%s %s . --stage cover-gate" % (Q, q(p_post))},
        # 成片：复用 poster.finish_with_cover 一次成型（封面段 + 成片（含字幕） + 角标 + 交付编码）。
        {"id": "finalize", "name": "成片", "source": "generate",
         "run": "%s %s . --stage finalize" % (Q, q(p_post)),
         "outputs": ["成片_1280x768.mp4"],
         "spec": ["fxai-story-mv/references/04-生产与门禁.md"],
         "gate": "%s %s . --stage finalize-gate" % (Q, q(p_post))},
        {"id": "cleanup", "name": "收尾清理", "source": "generate",
         "run": "%s %s . --apply" % (Q, q(p_purge)),
         "outputs": [],
         "spec": ["fxai-project-clean/references/01-人工判断与例外.md"],
         "gate": "%s %s . --verify" % (Q, q(p_purge))},
        {"id": "deliver", "name": "验收交付", "source": "generate", "run": "",
         "outputs": ["成片_1280x768.mp4"],
         "spec": ["fxai-story-mv/references/04-生产与门禁.md"],
         "gate": "%s %s . --strict" % (Q, q(p_clean))},
    ]
    for t in tasks:
        t["status"] = "pending"
        t["started_at"] = ""
        t["finished_at"] = ""
        t["gate_result"] = ""
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump({"pipeline": "story-mv", "tasks": tasks}, f,
                  ensure_ascii=False, indent=2)
        f.write("\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--song", required=True)
    ap.add_argument("--theme", default="")
    ap.add_argument("--cast", required=True)
    ap.add_argument("--brief", default="",
                    help="用户原始需求文本（第一步理解意图的输入源；原样落盘 需求.md）")
    args = ap.parse_args()

    ws = _workspace()
    theme = args.theme or args.song
    gcfg = load_global()
    chars, char_rels, members = resolve_cast(gcfg, args.cast)

    proj = os.path.join(ws, args.song)
    os.makedirs(proj, exist_ok=True)
    nodes = ["[Verse 1]", "[Chorus]", "[Verse 2]", "[Bridge]", "[Outro]"]

    NeedsFlow(proj).write(args.brief, theme, chars)   # 落盘 需求.md + 初始化确认状态
    write_song_md(fi.path(proj, "歌曲.md"), theme, chars, nodes)
    write_making(os.path.join(proj, "制作.json"), chars, char_rels)
    write_chain(os.path.join(proj, "任务链.json"), gcfg)
    # 立项时即落盘文件索引：把任务链声明的创作文档登记为「逻辑名 -> NN_任务名_NN_原名」，
    # 之后各脚本按逻辑名读写、适配器据此转物理名，改名只动字典不碰脚本。
    fi.build(proj)

    print("[story_init] 立项完成：%s" % proj)
    print("[story_init] 角色：%s" % "、".join(chars))
    print("[story_init] 任务链：%s（用 chain_run.py status / next 查下一步）"
          % os.path.join(proj, "任务链.json"))
    print("[story_init] 第一步：理解意图——执行器会把 需求.md 拼进系统提示词，"
          "按提示理解意图/目标/注意事项与技能缺口，落盘 需求理解.md")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
