# -*- coding: utf-8 -*-
"""道具生成环节入口（单一职责）：规划道具清单 + 生成道具参考图。

本入口只做"道具生成"这一件事：
  - 只读加载项目上下文（pipeline_ctx，不含任何生成）
  - 只调用 plan_props / resolve_prop_rels（道具规划与道具参考图，底层走本技能的批量 gen_scene_batch，条件不满足时逐张回退）
  - 只落 道具清单.md 与 图片/道具N.png
不含音乐、角色、场景、渲染等任何其他环节的行为。

用法：python gen_prop.py --song=<歌名> --lock-storyboard   （cwd=项目目录亦可）
"""
import os
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

_HERE = os.path.dirname(os.path.abspath(__file__))
_STD = os.path.dirname(_HERE)
for _p in (_HERE, os.path.join(_STD, "fxai-singing-mv"), _STD):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from pipeline_ctx import load_ctx
import render_tools as _P          # 仅用纯工具函数 plan_props / resolve_prop_rels（道具层，不含音乐）


def run(song=None):
    ctx = load_ctx(song=song, require_scenes=True)
    song_dir = ctx["song_dir"]
    spec = ctx["spec"]

    props = _P.plan_props([], spec, song_dir)
    refs = [p for p in props if p.get("mode") == "ref"]
    pairs = _P.resolve_prop_rels(song_dir, refs)
    print("\n[STOP] 道具生成完成：道具清单 + 道具参考图 %d 件，本环节职责完成退出；下一步场景生成。"
          % len([r for r, _ in pairs if r]), flush=True)
    return pairs


if __name__ == "__main__":
    run()
