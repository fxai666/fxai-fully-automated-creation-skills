#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""广告片素材生成（美术指导角色，单一职责）：按已锁分镜出每镜起始帧，登记 scene_sources。

广告链 mixed 节点「素材生成」的 run 入口：指定复用 vs 生成由本脚本内部读
制作.json.scene_sources 判定——已登记 mode=reuse 的镜跳过生成，其余按分镜描述出图。
产物落 图片/场景N.png，scene_sources 登记每镜来源，供 ad_material_gate.py 验收。

用法（cwd=项目根）：python ad_material_gen.py .
"""
import os
import re
import sys
import json
import shutil
import importlib.util as _iu

HERE = os.path.dirname(os.path.abspath(__file__))
SKILLS = os.path.dirname(os.path.dirname(HERE))


def _load(name, rel, key=None):
    s = _iu.spec_from_file_location(key or name, os.path.join(SKILLS, rel))
    m = _iu.module_from_spec(s)
    s.loader.exec_module(m)
    return m


SG = _load("scene_gen", os.path.join("fxai-scene-gen", "scene_gen.py"), "ad_sg")
fi = _load("file_index", os.path.join("fxai-standard", "scripts", "file_index.py"), "ad_fi_mat")

# 分镜参考图 → 角色库相对路径 + 锚定身份（全部复用现成四视图，不重生）
ROLE_REF = {
    "views/010.png": ("views/010.png", "真人男主"),
    "views/000.png": ("views/000.png", "机器人女主"),
    "charview/elf_heroine": ("charview/elf_heroine.png", "小精灵女主"),
    "charview/alien_heroine": ("charview/alien_heroine.png", "外星人女主"),
}


def _storyboard(project):
    p = fi.path(project, "分镜提示词.md")
    if not os.path.isfile(p):
        p = os.path.join(project, "分镜提示词.md")
    text = open(p, encoding="utf-8").read()
    # 参考图表：| 镜头 N | `服务端编号` | ...
    refs = {}
    for m in re.finditer(r"\|\s*镜头\s*(\d+)\s*\|\s*`([^`]+)`\s*\|", text):
        refs[int(m.group(1))] = m.group(2).strip()
    # 每镜详细描述代码块
    shots = {}
    for m in re.finditer(r"##\s*镜头\s*(\d+)（[^）]*）[^\n]*\n", text):
        n = int(m.group(1))
        rest = text[m.end():]
        nxt = re.search(r"\n##\s*镜头\s*\d+", rest)
        block = rest[:nxt.start()] if nxt else rest
        dm = re.search(r"###\s*详细描述\s*```text\n(.*?)\n```", block, re.S)
        shots[n] = dm.group(1).strip() if dm else ""
    return refs, shots


def _visual_prompt(detail):
    """从六段式详细描述里取画面纪实部分，去掉 At 对白行与风格/音效句。"""
    lines = []
    for l in detail.splitlines():
        s = l.strip()
        if not s or s.startswith("At ") or "整体风格" in s or "落幅" in s and "机位" not in s:
            continue
        if "：画面零文字" in s:
            continue
        lines.append(s)
    body = " ".join(lines)
    body = re.sub(r"<d>.*?</d>", "", body)
    return body.strip()


def main():
    project = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else ".")
    mk_path = os.path.join(project, "制作.json")
    making = json.load(open(mk_path, encoding="utf-8"))
    sources = making.get("scene_sources") or {}
    size = making.get("video_size") or [1280, 720]
    w, h = int(size[0]), int(size[1])
    refs, shots = _storyboard(project)
    if not shots:
        print("[素材生成] 未解析到分镜镜头，先完成分镜设计", file=sys.stderr)
        return 1
    img_dir = os.path.join(project, "图片")
    os.makedirs(img_dir, exist_ok=True)
    for n in sorted(shots):
        key = "场景%d" % n
        rel = "图片/%s.png" % key
        dst = os.path.join(project, rel)
        meta = sources.get(key)
        if isinstance(meta, dict) and meta.get("mode") == "reuse" and meta.get("rel"):
            src = os.path.join(project, meta["rel"])
            if os.path.isfile(src) and os.path.getsize(src) > 4096:
                shutil.copyfile(src, dst)
                print("[素材生成] 复用 %s -> %s" % (meta["rel"], rel), flush=True)
                continue
        ref = refs.get(n, "")
        role, identity = ROLE_REF.get(ref, (None, None))
        visual = _visual_prompt(shots[n])
        if role:
            prompt = ("<image1> 是%s，穿着与参考图保持一致，不做改变。"
                      "画面零文字，无字幕无水印。\n%s" % (identity, visual))
            role_arg = role
            outfit_in_ref = True
        else:
            prompt = "%s。画面零文字，无字幕无水印。" % visual
            role_arg = None
            outfit_in_ref = False
        tag = "ad_%s_%d" % (os.path.basename(project)[:12], n)
        cached, _rel = SG.gen_scene_image(
            prompt, role=role_arg, w=w, h=h, tag=tag,
            subdir="song_ref_scene", outfit_in_ref=outfit_in_ref,
            allow_no_outfit=True, timeout=1800)
        shutil.copyfile(cached, dst)
        sources[key] = {"mode": "generate", "rel": rel, "ref": ref}
        print("[素材生成] 镜头%d -> %s（%d B）" % (n, rel, os.path.getsize(dst)), flush=True)
    making["scene_sources"] = sources
    with open(mk_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(making, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print("[素材生成] 完成：%d 镜起始帧，scene_sources 已登记" % len(shots))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
