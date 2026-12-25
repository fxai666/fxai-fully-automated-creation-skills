# -*- coding: utf-8 -*-
"""出图环节共享的只读上下文加载器。

只做"读"：解析项目目录、读取项目创意/配置/人物/尺寸，返回给各生成环节使用。
这里不含任何生成行为——音乐、角色、场景、道具的生成都不在本模块，
每个环节入口自己 import 自己那一个技能去生成。
完全不依赖 produce_song（含音乐的大脚本），只依赖 render_tools 纯工具。
"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_STD = os.path.dirname(_HERE)
for _p in (_HERE, _STD):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import render_tools as _RT
from mv_config import load_config, get_character, resolve_ref, normalize_scene_size
from cast_reuse import cast_reuse_refs


def _resolve_song_and_dir(song=None):
    """解析歌名与项目目录：优先 --song / 环境变量 SONG；否则 cwd 即项目目录。"""
    argv = sys.argv[1:]
    explicit = song
    if not explicit:
        for i, a in enumerate(argv):
            if a == "--song" and i + 1 < len(argv):
                explicit = argv[i + 1]
                break
            if a.startswith("--song="):
                explicit = a.split("=", 1)[1]
                break
    explicit = explicit or os.environ.get("SONG") or ""
    cwd = os.getcwd()

    if explicit:
        # 显式歌名：项目 = {workspace}/{歌名}；若 cwd 本身就是该项目则取 cwd
        ws = os.environ.get("MUSIC_WORKSPACE") or os.getcwd()
        cand = os.path.join(ws, explicit)
        if os.path.isdir(cand):
            return explicit, cand, ws
        if os.path.basename(os.path.normpath(cwd)) == explicit:
            return explicit, cwd, os.path.dirname(os.path.normpath(cwd))
        return explicit, cand, ws

    # 无显式歌名：cwd 即项目目录，歌名取目录名
    name = os.path.basename(os.path.normpath(cwd))
    return name, cwd, os.path.dirname(os.path.normpath(cwd))


def load_ctx(song=None, require_scenes=True):
    """返回出图环节共用的项目上下文（dict）。只读，不生成、不写任何产物。"""
    active_song, song_dir, cfg_workspace = _resolve_song_and_dir(song)
    if not os.path.isdir(song_dir):
        raise RuntimeError("项目目录不存在：%s" % song_dir)

    spec = _RT.load_song_project(song_dir, active_song, require_scenes=require_scenes)
    T = spec["tags"]
    cfg = load_config(cfg_workspace)
    if spec.get("size"):
        cfg["defaults"].update(spec["size"])

    song_chars = (spec.get("characters")
                  or [n for n, c in cfg["characters"].items() if c.get("enabled", True)])
    char_defs = []
    for cn in song_chars:
        cc = get_character(cfg, cn)
        if not cc:
            continue
        ref = resolve_ref(cc.get("ref_image"))
        if not ref:
            continue
        outfits = spec.get("char_outfits") or {}
        desc = outfits.get(cn) or cc.get("char_desc") or spec.get("char_desc", "")
        if desc and any(k in desc for k in ("以参考图为准", "复刻五官", "仅标记")):
            desc = spec.get("char_desc", "")
        char_defs.append((cn, cc, ref, desc))

    IMG_DIR = os.path.join(song_dir, "图片")
    os.makedirs(IMG_DIR, exist_ok=True)
    LAND_W, LAND_H, _ = normalize_scene_size(cfg["defaults"])

    return dict(song=active_song, song_dir=song_dir, cfg_workspace=cfg_workspace,
                spec=spec, tags=T, cfg=cfg, char_defs=char_defs,
                img_dir=IMG_DIR, land_w=LAND_W, land_h=LAND_H,
                cast_reuse=cast_reuse_refs(song_dir))
