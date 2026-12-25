# -*- coding: utf-8 -*-
"""场景生成环节入口（单一职责）：按已锁定的分镜剧本/场景素材生成场景图。

本入口只做"场景生成"这一件事：
  - 只读加载项目上下文（pipeline_ctx，不含任何生成）
  - 场景清单（生图前）+ 设计期验收 + 一次批量提交 gen_scene_batch（升级后的循环工作流）+ 归档 图片/场景N.png
  - 生图后验收 + 场景提示词落盘；道具参考图由"道具生成"环节负责，这里只写 embed 道具拼图
不含音乐、角色、渲染等任何其他环节的行为。

用法：python gen_scene.py --song=<歌名> --lock-storyboard   （cwd=项目目录亦可）
"""
import os
import sys
import json

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

_HERE = os.path.dirname(os.path.abspath(__file__))
_STD = os.path.dirname(_HERE)
for _p in (_HERE, os.path.join(_STD, "fxai-singing-mv"),
           os.path.join(_STD, "fxai-standard", "scripts"), _STD):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from pipeline_ctx import load_ctx
import project_assets
from scene_gen import gen_scene_image, gen_scene_batch
import render_tools as _P          # 仅用纯工具：plan_props / build_scene_inventory / stale_scene_images / archive / load_storyboard / fi
from mv_config import cn
import scene_audit


def _orient(w, h):
    return "竖屏" if h > w else ("横屏" if w > h else "正方")


def run(song=None):
    ctx = load_ctx(song=song, require_scenes=True)
    song_dir = ctx["song_dir"]
    spec = ctx["spec"]
    T = ctx["tags"]
    IMG_DIR = ctx["img_dir"]
    LAND_W, LAND_H = ctx["land_w"], ctx["land_h"]
    LAND_ORIENT = _orient(LAND_W, LAND_H)

    # 场景表来自已锁定分镜剧本（任务链"场景设计/逐镜表演门禁"已产出），只读复用、不重建
    STORYBOARD_PATH = _P.fi.path(song_dir, "分镜剧本.md", writing=True)
    SCENES = _P.load_storyboard(STORYBOARD_PATH)
    if not SCENES:
        raise RuntimeError("分镜剧本.md 无可用场景（应先完成场景设计环节）")
    # 多镜共用场景图（规范02 §三·五）：一张场景图可贯穿多镜，出图数 = 独立 scene_ref 数，
    # 场景图编号即 scene_ref（渲染按 引用场景图:N 取 图片/场景N.png）。按分镜数出图会对续接镜
    # 走 fallback 生成「复用场景N」的跑偏错图（实测 17 镜出 17 张，场景9-17 全错）。
    _refs = sorted({int(s.get("scene_ref", i)) for i, s in enumerate(SCENES, 1)})
    n_total = max(_refs)
    if len(_refs) != n_total:
        print("[warn] scene_ref 不连续（%s），场景图按 1..%d 编号，缺号镜引用需核对"
              % (_refs, n_total), flush=True)

    # 道具规划：只取 embed 道具拼进各自场景图；ref 道具由"道具生成"环节单独出图
    PROPS = _P.plan_props(SCENES, spec, song_dir)
    spec = dict(spec)
    spec["prop"] = PROPS
    _embed_by_scene = {}
    for p in PROPS:
        if p.get("mode") == "embed" and p.get("scene_ref"):
            _embed_by_scene.setdefault(int(p["scene_ref"]), []).append(p["desc"])

    # 场景清单走文件索引映射（物理名带步骤序号，如 10_场景生成_01_场景清单.md），
    # 根目录裸 场景清单.md 不存在。判定已核定清单须用 fi.path 解析逻辑名，
    # 否则改名后 --lock-storyboard 失效、把人工核定的写实清单冲成占位模板（2026-12-17 返工实证）。
    _scene_list_path = _P.fi.path(song_dir, "场景清单.md", writing=True)
    if "--lock-storyboard" in sys.argv and os.path.isfile(_scene_list_path):
        print("[场景清单] 任务链锁定：复用已核定的 场景清单.md（%s），不自动覆盖" % os.path.basename(_scene_list_path), flush=True)
    else:
        _n = _P.build_scene_inventory(SCENES, song_dir, _embed_by_scene)
        print("[场景清单] %d 张场景图元素已登记（生图前）→ 场景清单.md" % _n, flush=True)

    _df, _dw, _ = scene_audit.run(song_dir, design=True, generated=False)
    if _df:
        raise RuntimeError("场景设计期验收不通过（%d 项）：\n  - %s"
                           % (len(_df), "\n  - ".join(_df[:8])))

    print("========== 场景生成 %s纯场景图 %dx%d (%d 张) ==========" %
          (LAND_ORIENT, LAND_W, LAND_H, n_total), flush=True)

    # 每张场景图取其"首次引用段"的 img（同图贯穿多段时 img 真值只在首段）
    _first_seg = {}
    for _i, _sc in enumerate(SCENES, 1):
        _r = int(_sc.get("scene_ref", 1)) - 1
        if _r not in _first_seg and not str(_sc.get("img", "")).startswith("复用场景"):
            _first_seg[_r] = _sc

    _wrong = ("横屏" if LAND_ORIENT == "竖屏" else "竖屏")
    _regen_all = ("--regen-images" in sys.argv)
    _stale = _P.stale_scene_images(IMG_DIR, n_total, LAND_W, LAND_H)

    # 批量出图（升级后的循环工作流，一次提交出全部场景图）：先按编号收集 items，
    # 再一次交给 gen_scene_batch；role 统一 None（无主角场景）。缓存/强制逐张判定随 item 带入。
    _items = []
    _meta = []
    for i in range(1, n_total + 1):
        sc = _first_seg.get(i - 1)
        if sc is None:
            sc = next((s for s in SCENES if int(s.get("scene_ref", 1)) - 1 == i - 1),
                      SCENES[min(i - 1, len(SCENES) - 1)])
        if _wrong in sc.get("img", ""):
            print("[warn] 场景%d 提示词含「%s」但与本次%s尺寸不符" % (i, _wrong, LAND_ORIENT), flush=True)
        _img_p = sc["img"]
        _emb = _embed_by_scene.get(i, [])
        if _emb:
            _img_p = _img_p.rstrip("。. ") + "。画面中还有：" + "；".join(_emb) + "。"
        _force = bool(i in _stale)
        _items.append({"prompt": _img_p, "tag": T["scene"] % i,
                       "num": i - 1, "force": _force, "role": None})
        _meta.append((i, sc.get("name", ""), _img_p, sc.get("sdesc", "")))

    _batch = gen_scene_batch(_items, w=LAND_W, h=LAND_H, subdir="song_ref_scene",
                             gen_all=_regen_all)
    scene_rels, scene_prompts = [], []
    for (src, rel), (i, _name, _img_p, _sdesc) in zip(_batch, _meta):
        _P.archive(src, IMG_DIR, "场景%s.png" % cn(i))
        scene_rels.append(rel)
        scene_prompts.append((i, _name, _img_p, _sdesc))

    # 场景提示词落盘
    _sp = _P.fi.path(song_dir, "场景提示词.md", writing=True)
    with open(_sp, "w", encoding="utf-8") as f:
        f.write("# 场景提示词 · %s\n\n" % ctx["song"])
        f.write("> 每张场景图实际送入生图的提示词（共 %d 张，与 图片/场景1~%d.png 一一对应）。\n\n"
                % (len(scene_prompts), len(scene_prompts)))
        for _i, (_n, _name, _img, _sdesc) in enumerate(scene_prompts, 1):
            f.write("## 场景%d · %s\n\n" % (_i, _name))
            if _sdesc:
                f.write("环境概述：%s\n\n" % _sdesc)
            f.write("**生图提示词：**\n\n> %s\n\n" % _img)

    project_assets.save(song_dir, "scene_rels", scene_rels)

    _gf, _gw, _ = scene_audit.run(song_dir, design=False, generated=True)
    if _gf:
        raise RuntimeError("场景生成后验收不通过（%d 项）：\n  - %s" % (len(_gf), "\n  - ".join(_gf[:8])))

    print("\n[STOP] 场景生成完成：图片/场景1.png … 场景%d.png，本环节职责完成退出。" % n_total, flush=True)
    return scene_rels


if __name__ == "__main__":
    run()
