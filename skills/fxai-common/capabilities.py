#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""需求转化可用的全局能力盘点：封装成全局，各创作技能在理解需求环节调用。

规则（内置，调用方不复述）：
- 需求转化的第一步是盘点手上已有的能力，再据此判断能力缺口；已有能力不进入缺口清单，
  也不按「从头生成」来写理解结论。
- 全局 role_pairs 登记的角色 = 现成套系：人物图纯引用复用，不生成四视图、不写服装/形制设定；
  场景图由场景环节按需决定，不受本盘点影响。判定细节在 fxai-common/cast_reuse.py。
- 配音(tts)/转写(whisper)/人声分离(vocal_separation)/音色克隆(rvc)/生图服务(comfy) 均为已有能力，
  本模块只登记事实，不替执行者决定用哪个。
- 发布版工作流、素材库、字体目录、品牌物料为现成资产，登记供需求转化引用。
- 本模块只读全局配置与项目 制作.json，不写任何文件。

用法：
    from capabilities import scan, reuse_conflicts
    caps = scan(project)
    bad = reuse_conflicts(understanding_text, caps)
    python capabilities.py <项目>          # CLI 打印盘点结论
"""
import json
import os
import re
import sys

try:
    import global_config as gc
    import cast_reuse as cr
except ImportError:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import global_config as gc
    import cast_reuse as cr


CONFLICT_PATTERNS = (
    "生成男女主", "生成角色", "生成人物", "生成四视图", "从头生成",
    "设计服装", "写服装", "服装描述", "写形制", "形制描述",
)
_NEG = ("不", "无需", "不用", "不需", "不必", "免", "别", "未", "非", "没有")
_CLAUSE_SEP = "，。；：、,;:!?！？\n"


def _extract_cast(c):
    key = c.get("default_role_pair", "")
    pairs = c.get("role_pairs", {})
    pair = pairs.get(key, {})
    members = []
    for m in pair.get("members", []):
        members.append({
            "key": m.get("key", ""),
            "gender": m.get("gender", ""),
            "picture_index": m.get("picture_index", 0),
            "ref_server": m.get("ref_server", ""),
            "ref_single_view": m.get("ref_single_view", ""),
            "anchor": m.get("anchor", ""),
        })
    return {
        "default_role_pair": key,
        "aliases": pair.get("alias", []),
        "casting_rule": pair.get("casting_rule", ""),
        "members": members,
    }


def _extract_layout(c):
    max_edge = 0
    root = gc.projects_root(c)
    if root:
        pc = os.path.join(root, "MV", "config.json")
        if os.path.isfile(pc):
            try:
                with open(pc, encoding="utf-8") as f:
                    max_edge = int(json.load(f).get("defaults", {}).get("video_max_edge", 0))
            except (OSError, ValueError):
                max_edge = 0
    return {
        "max_edge": max_edge,
        "orientation_rule": "二选一：横屏 / 竖屏；只用最大分辨率 max_edge 约束长边，不用固定宽高默认值",
        "max_edge_source": os.path.join(root, "MV", "config.json") if max_edge else "未提供，需人指定",
    }


def _cast_reuse(project):
    try:
        refs = cr.cast_reuse_refs(project)
    except Exception:
        refs = None
    if refs is None:
        return {
            "hit": False,
            "refs": [],
            "note": "未命中现成套系：人物图按生成逻辑走，理解结论需写角色设定",
        }
    return {
        "hit": True,
        "refs": [{"role": n, "ref": r} for n, r in refs],
        "note": "命中现成套系：人物图纯引用复用，不生成四视图、不写服装/形制设定；场景图照常生成",
    }


def _extract_avatars(c):
    """头像配置节盘点：『头像』概念真相源，重生路线参考图。
    与 role_pairs（views 现成套系纯引用复用）刻意分开——两者是两个概念。
    """
    av = (c or {}).get("avatars") or {}
    pairs = av.get("pairs") or {}
    default = av.get("default_pair") or ""
    pair = pairs.get(default, {})
    members = []
    for m in pair.get("members", []):
        members.append({
            "key": m.get("key", ""),
            "gender": m.get("gender", ""),
            "picture_index": m.get("picture_index", 0),
            "avatar": m.get("avatar", ""),
            "avatar_local": m.get("avatar_local", ""),
            "anchor": m.get("anchor", ""),
        })
    return {
        "default_pair": default,
        "mode": pair.get("mode", "regenerate"),
        "keyword": av.get("avatar_keyword", "头像"),
        "aliases": pair.get("alias", []),
        "members": members,
        "note": av.get("note", ""),
    }


def avatar_refs_from_brief(brief, caps_snapshot):
    """识别需求文本里的『头像』意图，返回头像参考图成员列表；无意图返回 []。

    触发词来自全局配置 avatars.avatar_keyword（默认『头像』）及其别名。
    命中即表示：人物角色按『重生』路线走（头像当面部参考生成四视图），
    不得套用 views 现成套系复用。
    """
    av = (caps_snapshot or {}).get("avatars") or {}
    text = brief or ""
    triggers = [av.get("keyword") or "头像"] + list(av.get("aliases") or [])
    hit = any(t and t in text for t in triggers)
    if not hit:
        return []
    return list(av.get("members") or [])


def _services(c):
    tts = c.get("tts") or {}
    speakers = tts.get("speakers") or {}
    if isinstance(speakers, dict):
        spk = list(speakers.keys())
    elif isinstance(speakers, list):
        spk = [str(x) for x in speakers]
    else:
        spk = []
    engines = tts.get("engines") or {}
    eng = list(engines.keys()) if isinstance(engines, dict) else (
        [str(x) for x in engines] if isinstance(engines, list) else [])
    whisper = c.get("whisper") or {}
    rvc = c.get("rvc") or {}
    return {
        "image_video": {"comfy_url": c.get("comfy_url", ""), "comfy_root": gc.comfy_root(c)},
        "tts": {"default_engine": tts.get("default_engine", ""), "engines": eng, "speakers": spk},
        "transcribe": {
            "local_url": whisper.get("local_url", ""),
            "cloud_url": whisper.get("cloud_url", ""),
            "prefer_local": whisper.get("prefer_local", ""),
            "default_language": whisper.get("default_language", ""),
        },
        "vocal_separation": bool(c.get("vocal_separation", False)),
        "voice_clone_rvc": {
            "local_url": rvc.get("local_url", ""),
            "cloud_url": rvc.get("cloud_url", ""),
            "prefer_local": rvc.get("prefer_local", ""),
        },
        "audio_loudness": c.get("audio_loudness", ""),
    }


def _assets(c):
    wf = c.get("workflows") or {}
    brand = c.get("brand") or {}
    return {
        "workflows_release": wf.get("release_dir", ""),
        "workflows_dev": wf.get("dev_dir", ""),
        "asset_library": gc.asset_library_root(c),
        "projects_root": gc.projects_root(c),
        "font_dir": gc.font_dir(c),
        "brand": {
            "logo_ico": brand.get("logo_ico", ""),
            "logo_svg": brand.get("logo_svg", ""),
            "avatar_512": brand.get("avatar_512", ""),
            "ai_mark_text": brand.get("ai_mark_text", ""),
        },
    }


VIDEO_ENGINE_DEFAULT = "MiniMax H3"      # 视频生成引擎缺省（剧情MV走短剧H3管线）；需求阶段可覆盖
SUPPORTED_VIDEO_ENGINES = ("MiniMax H3",)  # 已登记引擎；与 fxai-story-mv/engine_duration.py 注册表同源


def _extract_video_engine(cfg):
    """视频引擎真相源：全局配置 video_engine；未登记回落缺省。需求阶段据此选时长算法。"""
    v = str((cfg or {}).get("video_engine") or "").strip()
    return v or VIDEO_ENGINE_DEFAULT


def scan(project, cfg=None):
    """读全局配置 + 项目 制作.json，返回需求转化可用的能力盘点 dict。
    全局配置本机私有、不随技能包分发，故先自愈补齐程序依赖节点（有就取、没有就初始化）。
    """
    c = cfg if cfg is not None else gc.load()
    if hasattr(gc, "ensure_default_sections"):
        c, _ = gc.ensure_default_sections(c, write=True)
    return {
        "cast": _extract_cast(c),
        "avatars": _extract_avatars(c),             # 头像概念真相源（重生参考图，独立于 views 复用）
        "cast_reuse": _cast_reuse(project),
        "layout": _extract_layout(c),
        "video_engine": _extract_video_engine(c),   # 生成引擎真相源 → 下游按时长算法对齐
        "services": _services(c),
        "assets": _assets(c),
    }


def reuse_conflicts(text, caps=None, project=None):
    """命中现成套系时，返回理解文档里的肯定式「生成类」矛盾措辞列表；否则空列表。"""
    cap = caps if caps is not None else scan(project or ".")
    if not (cap.get("cast_reuse") or {}).get("hit"):
        return []
    body = text or ""
    found = []
    for pat in CONFLICT_PATTERNS:
        for m in re.finditer(re.escape(pat), body):
            start = m.start()
            left = start
            while left > 0 and body[left - 1] not in _CLAUSE_SEP:
                left -= 1
            clause = body[left:start]
            if any(neg in clause for neg in _NEG):
                continue
            found.append(pat)
            break
    return sorted(set(found))


def main():
    project = sys.argv[1] if len(sys.argv) > 1 else "."
    caps = scan(project)
    print("[能力盘点] 选角阵容：%s（%d 名成员）" % (
        caps["cast"]["default_role_pair"], len(caps["cast"]["members"])))
    av = caps["avatars"]
    print("[能力盘点] 头像节：%s（%s，重生路线）：%s" % (
        av["default_pair"], av["mode"],
        "、".join("%s=%s" % (m["key"], m["avatar"]) for m in av["members"]) or "无"))
    ru = caps["cast_reuse"]
    print("[能力盘点] 现成套系：%s" % ("命中，人物图纯引用复用" if ru["hit"] else "未命中，人物图按生成逻辑"))
    print("[能力盘点] 画幅：max_edge=%s；%s" % (caps["layout"]["max_edge"], caps["layout"]["orientation_rule"]))
    s = caps["services"]
    print("[能力盘点] 已有服务：生图 %s；配音 %s(%d 引擎) / %d 音色；转写 %s；人声分离 %s；音色克隆 %s" % (
        "有" if s["image_video"]["comfy_url"] else "无",
        s["tts"]["default_engine"] or "未指定", len(s["tts"]["engines"]), len(s["tts"]["speakers"]),
        "有" if (s["transcribe"]["local_url"] or s["transcribe"]["cloud_url"]) else "无",
        "有" if s["vocal_separation"] else "无",
        "有" if (s["voice_clone_rvc"]["local_url"] or s["voice_clone_rvc"]["cloud_url"]) else "无"))
    a = caps["assets"]
    print("[能力盘点] 现成资产：发布版工作流 %s；素材库 %s；字体 %s" % (
        "有" if a["workflows_release"] else "无",
        "有" if a["asset_library"] else "无",
        "有" if a["font_dir"] else "无"))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
