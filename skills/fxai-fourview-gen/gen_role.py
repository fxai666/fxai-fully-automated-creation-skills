# -*- coding: utf-8 -*-
"""角色生成环节入口（单一职责）：用角色头像参考图生成古装角色四视图。

本入口只做"角色生成"这一件事：
  - 只读加载项目上下文（pipeline_ctx，不含任何生成）
  - 只调用本技能 fourview_gen.gen_char_view
  - 只做角色穿搭门禁 + 四视图生成 + 归档到 图片/角色N.png + 登记 制作.json.assets.char_rels
不含音乐、道具、场景、渲染等任何其他环节的行为。

用法：python gen_role.py --song=<歌名> --lock-storyboard   （cwd=项目目录亦可）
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
import fourview_gen as _FV
from fourview_gen import gen_char_view
import render_tools as _P          # 仅用纯工具函数 archive / audit_char_outfit_independence（不含音乐）


def run(song=None):
    ctx = load_ctx(song=song, require_scenes=True)
    song_dir = ctx["song_dir"]
    char_defs = ctx["char_defs"]
    T = ctx["tags"]
    IMG_DIR = ctx["img_dir"]
    if not char_defs:
        raise RuntimeError("未解析到任何有效角色（检查 config.json / 制作.json 的 characters.ref_image）")

    reuse = ctx["cast_reuse"]
    if reuse is not None:
        # 现成套系纯引用：不生成四视图、不落本地文件（规则在 fxai-common/cast_reuse.py）
        char_rels = [ref for _name, ref in reuse]
        print("[角色生成] 现成套系纯引用复用（%d 个角色，不生成四视图）" % len(char_rels), flush=True)
    else:
        bad = _P.audit_char_outfit_independence(char_defs)
        if bad:
            raise RuntimeError("多角色四视图穿搭独立性门禁未通过：\n  - %s" % "\n  - ".join(bad))
        print("========== 角色生成 四视图（%d 个角色）==========" % len(char_defs), flush=True)
        char_rels = []
        spec_dir = os.path.join(song_dir, "assets", "角色规格")
        subdir = "song_charview"
        _pd = os.path.join(song_dir, "project_def.json")
        if os.path.isfile(_pd):
            try:
                _sd = str(json.load(open(_pd, encoding="utf-8")).get("server_subdir") or "").strip("/")
                if _sd:
                    subdir = _sd
            except (OSError, ValueError):
                pass
        story_mode = bool((ctx["spec"].get("prompt_rules") or {}).get("story_mode"))
        for idx, (_cn, _cc, _ref, _desc) in enumerate(char_defs, 1):
            spec_path = os.path.join(spec_dir, "%03d.json" % idx)
            va, spec = {}, {}
            if os.path.isfile(spec_path):
                try:
                    spec = json.load(open(spec_path, encoding="utf-8"))
                    va = spec.get("image_audit") or {}
                except (OSError, ValueError):
                    spec, va = {}, {}
            _char, _rel = gen_char_view(_desc, ref=_ref, views=4,
                                        tag="%s_%d" % (T["char"], idx),
                                        subdir=subdir, num=idx - 1,
                                        visual_audit=va,
                                        require_visual_audit=bool(story_mode or va))
            # 产物文件名保持全链契约 FN.CHAR_IMAGE_1=图片/人物1.png（门禁与下游引用按此名），
            # "角色生成"只是环节叫法，不改文件名，避免断链。
            _P.archive(_char, IMG_DIR, "人物%d.png" % idx)
            os.makedirs(spec_dir, exist_ok=True)
            spec.update({
                "role": _cn, "rel": _rel, "prompt": _desc,
                "image_md5": _FV.LAST_ARTIFACT.get("md5"),
                "server_rel": _FV.LAST_ARTIFACT.get("rel"),
                "qc_ok": _FV.LAST_ARTIFACT.get("qc_ok"),
            })
            spec.setdefault("image_audit", {
                "prompt_match": False, "no_modern_items": False,
                "verified_by": "", "verified_at": "",
            })
            json.dump(spec, open(spec_path, "w", encoding="utf-8"),
                      ensure_ascii=False, indent=2)
            char_rels.append(_rel)
            print("[角色生成] 角色%d %s 参考图 = 四视图原图（%s）" % (idx, _cn, _rel), flush=True)

    project_assets.save(song_dir, "char_rels", char_rels)
    print("\n[STOP] 角色生成完成：图片/人物1.png … 人物%d.png，char_rels=%d，本环节职责完成退出。"
          % (len(char_rels), len(char_rels)), flush=True)
    return char_rels


if __name__ == "__main__":
    run()
