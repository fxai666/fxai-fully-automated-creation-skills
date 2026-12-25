#!/usr/bin/env python
import os
import sys
import json
import argparse
import importlib.util as iu

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_ROOT = os.path.normpath(os.path.join(HERE, ".."))


def _load(name, path):
    s = iu.spec_from_file_location(name, path)
    m = iu.module_from_spec(s)
    s.loader.exec_module(m)
    return m


fi = _load("fxai_file_index", os.path.normpath(os.path.join(SKILL_ROOT, "..", "fxai-standard", "scripts", "file_index.py")))
bp = _load("fxai_story_blueprint_gate", os.path.join(HERE, "story_blueprint_gate.py"))
project_assets = _load("fxai_project_assets", os.path.normpath(os.path.join(SKILL_ROOT, "..", "fxai-standard", "scripts", "project_assets.py")))


def check(project):
    errs = bp.check_blueprint(project, require_generated=True)
    spec_path = os.path.join(project, "制作.json")
    spec = {}
    if os.path.isfile(spec_path):
        with open(spec_path, encoding="utf-8") as f:
            spec = json.load(f)
    decls = [p for p in (spec.get("prop") or []) if isinstance(p, dict) and p.get("mode") == "ref"]
    if not decls:
        return errs, 0

    md_path = fi.path(project, "道具清单.md")
    md = ""
    if os.path.isfile(md_path):
        with open(md_path, encoding="utf-8") as f:
            md = f.read()
    else:
        errs.append("缺 道具清单.md——道具图节点须写出登记清单")

    for p in decls:
        name = str(p.get("name") or "").strip()
        if not name:
            errs.append("制作.json prop 有一项缺 name")
            continue
        if name not in md:
            errs.append("道具清单.md 缺道具「%s」登记" % name)
        if p.get("photo_prop"):
            refs = [x for x in str(p.get("role") or "").split(",") if x.strip()]
            if len(refs) < 2:
                errs.append("照片道具「%s」role 须登记两张人物参考图" % name)
            prompt = str(p.get("prompt") or p.get("desc") or "")
            if "<image1>" not in prompt or "<image2>" not in prompt:
                errs.append("照片道具「%s」提示词须逐个写 <image1> / <image2> 绑定人物参考图" % name)

    rels = project_assets.get(project, "prop_rels")
    if len(rels) < len(decls):
        errs.append("制作.json.assets.prop_rels 有 %d 条，少于单独生图道具 %d 件" % (len(rels), len(decls)))

    imgdir = os.path.join(project, "图片")
    files = []
    if os.path.isdir(imgdir):
        files = [fn for fn in os.listdir(imgdir)
                 if fn.lower().startswith("道具") and fn.lower().endswith((".png", ".jpg", ".jpeg"))]
    if len(files) < len(decls):
        errs.append("图片/ 缺道具图：找到 %d 张，应有 %d 张" % (len(files), len(decls)))
    return errs, len(decls)


def main():
    ap = argparse.ArgumentParser(description="剧情 MV 道具图节点门禁")
    ap.add_argument("project", help="项目目录")
    args = ap.parse_args()
    if not os.path.isdir(args.project):
        print("项目目录不存在：%s" % args.project, file=sys.stderr)
        return 2
    errs, n = check(args.project)
    if errs:
        print("[道具图门禁] 未通过：")
        for e in errs:
            print("  - " + e)
        return 1
    print("[道具图门禁] 通过：%d 件单独生图道具，道具清单 / prop_rels / 道具图齐备，人物身份绑定一致" % n)
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
