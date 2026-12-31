#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""视频类项目fxai_outputdir（服务端固定目录）唯一映射表（服务端固定目录，全管线共用）。"""
import os
import sys

CATEGORY_OUT_DIRS = {
    "drama": "sucai",
    "anime": "sucai",
    "storymv": "sucai",
    "mv": "mv_multiref",
    "dance": "mv_multiref",
    "voiceover": "dh_multiref",
    "slide": "dh_scene",
    "ad": "mv_multiref",
    "ecommerce": "mv_multiref",
    "remake": "视频替换",
}

SKILL_OUT_DIRS = {
    "fxai-dance-video": "mv_multiref",
    "fxai-short-drama": "sucai",
    "fxai-story-mv": "sucai",
    "fxai-singing-mv": "mv_multiref",
    "fxai-digital-human-video": "dh_multiref",
    "fxai-slide-video": "dh_scene",
    "fxai-ad-video": "mv_multiref",
    "fxai-ecommerce-video": "mv_multiref",
    "fxai-face-edit": "视频替换",
}

PIPELINE_OUT_DIRS = {
    "mv-minimax-multiref.json": "mv_multiref",
    "mv-minimax-multi.json": "mv_multi",
    "mv-minimax-single.json": "mv_single",
    "shortdrama-minimax-filmdrama-api.json": "sucai",
    "h3-char-swap-api.json": "视频替换",
}


def out_dir(category="", skill="", pipeline=""):
    if pipeline and os.path.basename(str(pipeline)) in PIPELINE_OUT_DIRS:
        return PIPELINE_OUT_DIRS[os.path.basename(str(pipeline))]
    if skill and skill in SKILL_OUT_DIRS:
        return SKILL_OUT_DIRS[skill]
    if category and category in CATEGORY_OUT_DIRS:
        return CATEGORY_OUT_DIRS[category]
    return ""


def project_dirs(title="", category="", skill="", slug="", pipeline=""):
    """返回 (slug, server_subdir, video_subdir)——项目定义目录字段唯一派生口径。

    - slug：项目真实 token（字母/数字/下划线），由 title 派生；已有合法 slug 优先。
    - server_subdir：项目服务端图片/参考图目录令牌 shortdrama_<slug>（白名单合法）。
    - video_subdir：生成视频分段固定保存目录，取 out_dir() 映射；无映射返回空串。
    """
    import re
    s = re.sub(r"[^A-Za-z0-9_]+", "_", str(slug or title or "")).strip("_")
    if not s:
        # 中文等非 ASCII 项目名：取稳定短码，避免所有项目退化到同一 token
        import hashlib
        s = "p" + hashlib.md5(str(title or slug or "project").encode("utf-8")).hexdigest()[:8]
    sd = "shortdrama_%s" % s
    vd = out_dir(category, skill, pipeline)
    return s, sd, vd


def ensure_project_def_dirs(root, category="", skill="", slug="", pipeline=""):
    """幂等补齐 <root>/project_def.json 的 slug/server_subdir/video_subdir。

    已有合法值不覆盖；video_subdir 缺项才按 out_dir() 写入。project_def 不存在时
    只返回派生值、不建文件。供 fxai_project.py init 与各产线 init 共用。
    """
    import json
    import os
    import re
    p = os.path.join(root, "project_def.json")
    if not os.path.isfile(p):
        return project_dirs(os.path.basename(root.rstrip("\\/")), category, skill, slug, pipeline)
    try:
        with open(p, "r", encoding="utf-8") as fp:
            d = json.load(fp)
    except (OSError, ValueError):
        d = {}
    if not isinstance(d, dict):
        d = {}
    title = d.get("title") or os.path.basename(root.rstrip("\\/"))
    s, sd, vd = project_dirs(title, category, skill, slug or d.get("slug"), pipeline)
    mp = os.path.join(root, "_fxai_project.json")
    if os.path.isfile(mp):
        try:
            with open(mp, "r", encoding="utf-8") as fp:
                vd = str(((json.load(fp).get("runtime") or {}).get("fxai_outputdir") or "")) or vd
        except (OSError, ValueError, AttributeError):
            pass
    changed = False
    cur_slug = str(d.get("slug") or "").strip()
    if not re.match(r"^[A-Za-z0-9_]+$", cur_slug):
        d["slug"] = s
        changed = True
    if not str(d.get("server_subdir") or "").strip():
        d["server_subdir"] = sd
        changed = True
    if vd and not str(d.get("video_subdir") or "").strip():
        d["video_subdir"] = vd
        changed = True
    if changed:
        with open(p, "w", encoding="utf-8", newline="\n") as fp:
            json.dump(d, fp, ensure_ascii=False, indent=2)
            fp.write("\n")
    return (str(d.get("slug") or s),
            str(d.get("server_subdir") or sd),
            str(d.get("video_subdir") or vd))


def main():
    import argparse
    import json
    ap = argparse.ArgumentParser()
    ap.add_argument("--category", default="")
    ap.add_argument("--skill", default="")
    ap.add_argument("--pipeline", default="")
    ap.add_argument("--title", default="")
    ap.add_argument("--slug", default="")
    ap.add_argument("--ensure", default="", help="项目根目录：幂等补齐 project_def.json 的三字段")
    a = ap.parse_args()
    if a.ensure:
        print(json.dumps(ensure_project_def_dirs(
            a.ensure, a.category, a.skill, a.slug, a.pipeline), ensure_ascii=False))
    else:
        print(out_dir(a.category, a.skill, a.pipeline))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
