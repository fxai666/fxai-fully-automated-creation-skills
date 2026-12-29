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
C = _load("comfy_client", os.path.join("fxai-workflow", "comfy_client.py"), "ad_comfy_mat")

# 分镜参考图 → 角色库相对路径 + 锚定身份（全部复用现成四视图，不重生）
ROLE_REF = {
    "views/010.png": ("views/010.png", "真人男主"),
    "views/000.png": ("views/000.png", "机器人女主"),
    "charview/elf_heroine": ("charview/elf_heroine.png", "小精灵女主"),
    "charview/alien_heroine": ("charview/alien_heroine.png", "外星人女主"),
    "charview/hanfu_heroine.png": ("charview/hanfu_heroine.png", "古装女主"),
}


def _storyboard(project):
    board = fi.path(project, "分镜表.md")
    if os.path.isfile(board):
        text = open(board, encoding="utf-8").read()
        blocks = re.split(r"(?=^##\s*镜头\s*\d+)", text, flags=re.M)
        refs, shots = {}, {}
        for b in blocks:
            m = re.match(r"^##\s*镜头\s*(\d+)", b)
            if not m:
                continue
            n = int(m.group(1))
            def row(key):
                mm = re.search(r"^\|\s*%s\s*\|\s*([^|]+)\|" % key, b, re.M)
                return mm.group(1).strip() if mm else ""
            r = row("参考图")
            hits = [x.strip() for x in re.findall(r"`([^`]+)`", r)]
            scene_hits = [x for x in hits if not x.startswith("charview/") and x.endswith(".png")]
            if scene_hits:
                refs[n] = scene_hits[0]
            visual = "；".join(x for x in (row("起始状态"), row("动作")) if x)
            shots[n] = visual
        if shots:
            return refs, shots
    p = fi.path(project, "六段式提示词.md")
    text = open(p, encoding="utf-8").read()
    heads = list(re.finditer(r"^##\s*场景[一二三四五六七八九十百]+[^\n]*?（(\d+(?:\.\d+)?)s）[^\n]*$", text, re.M))
    refs, shots = {}, {}
    for idx, m in enumerate(heads, 1):
        rest = text[m.end():]
        nxt = re.search(r"^##\s+", rest, re.M)
        block = rest[:nxt.start()] if nxt else rest
        rm = re.search(r"\*\*参考图\*\*：([^\n]+)", block)
        if rm:
            pm = re.search(r"`([^`]+)`", rm.group(1))
            if pm:
                refs[idx] = pm.group(1).strip()
        dm = re.search(r"###\s*详细描述\s*\n+```text\n(.*?)\n```", block, re.S)
        shots[idx] = dm.group(1).strip() if dm else ""
    return refs, shots


def _scene_prompt(project):
    """场景设计.md 中的空景「场景图提示词」：有独立空景时场景图不注入人物，人物交给四视图参考。"""
    out = {}
    path = fi.path(project, "场景设计.md")
    if not os.path.isfile(path):
        return out
    for b in re.split(r"(?=^##\s*场景\s*\d+)", open(path, encoding="utf-8").read(), flags=re.M):
        m = re.match(r"^##\s*场景\s*(\d+)", b)
        if not m:
            continue
        pm = re.search(r"```text\s*\n(.*?)\n\s*```", b, re.S)
        if pm:
            out[int(m.group(1))] = pm.group(1).strip().replace("人物站位", "空位")
    return out


def _scene_numbers(project):
    out = {}
    board = fi.path(project, "分镜表.md")
    if not os.path.isfile(board):
        return out
    idx = 0
    for line in open(board, encoding="utf-8"):
        m = re.match(r"^##\s*镜头\s*(\d+)", line.strip())
        if m:
            idx = int(m.group(1))
            continue
        m = re.match(r"^\|\s*所属场景\s*\|\s*场景\s*(\d+)", line.strip())
        if m and idx:
            out[idx] = int(m.group(1))
    return out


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
    scene_prompts = _scene_prompt(project)
    scene_numbers = _scene_numbers(project)
    img_dir = os.path.join(project, "图片")
    os.makedirs(img_dir, exist_ok=True)
    pending = []
    for n in sorted(shots):
        key = "场景%d" % n
        rel = "图片/%s.png" % key
        dst = os.path.join(project, rel)
        meta = sources.get(key)
        if isinstance(meta, dict) and meta.get("server") and meta.get("rel") and os.path.isfile(dst):
            print("[素材生成] 已登记且就位，跳过重生：%s" % rel, flush=True)
            continue
        if isinstance(meta, dict) and meta.get("mode") == "reuse" and meta.get("rel"):
            src = os.path.join(project, meta["rel"])
            if os.path.isfile(src) and os.path.getsize(src) > 4096:
                shutil.copyfile(src, dst)
                print("[素材生成] 复用 %s -> %s" % (meta["rel"], rel), flush=True)
                continue
        ref = refs.get(n, "")
        role, identity = ROLE_REF.get(ref, (None, None))
        visual = _visual_prompt(shots[n])
        sc_no = scene_numbers.get(n, 1)
        if sc_no in scene_prompts:
            prompt = "%s。画面零文字，无字幕无水印。" % scene_prompts[sc_no].rstrip("。")
            role_arg = None
            outfit_in_ref = False
        elif role:
            prompt = ("<image1> 是%s，穿着与参考图保持一致，不做改变。"
                      "画面零文字，无字幕无水印。\n%s" % (identity, visual))
            role_arg = role
            outfit_in_ref = True
        else:
            prompt = "%s。画面零文字，无字幕无水印。" % visual
            role_arg = None
            outfit_in_ref = False
        pending.append({
            "n": n, "key": key, "rel": rel, "dst": dst, "ref": ref,
            "item": {"prompt": prompt, "role": role_arg,
                     "tag": "ad_%s_%d" % (os.path.basename(project)[:12], n),
                     "outfit_in_ref": outfit_in_ref},
        })

    # 批量出图：底座单次提交的 fxai_imageinput 是全局单值，按 (role, outfit_in_ref) 分组，每组一次提交。
    groups = {}
    for row in pending:
        gk = (str(row["item"]["role"]), bool(row["item"]["outfit_in_ref"]))
        groups.setdefault(gk, []).append(row)
    for (role_key, outfit_in_ref), rows in groups.items():
        items = [dict(row["item"], num=i) for i, row in enumerate(rows)]
        results = SG.gen_scene_batch(
            items, w=w, h=h, subdir="song_ref_scene",
            allow_no_outfit=True, outfit_in_ref=outfit_in_ref, timeout=1800)
        for row, (cached, _rel) in zip(rows, results):
            shutil.copyfile(cached, row["dst"])
            up_name = C.upload_image(row["dst"], subdir="图片",
                                     filename=os.path.basename(row["dst"]))
            sources[row["key"]] = {"mode": "generate", "rel": row["rel"],
                                   "server": "图片/" + up_name, "ref": row["ref"]}
            print("[素材生成] 镜头%d -> %s（%d B，服务端 图片/%s）"
                  % (row["n"], row["rel"], os.path.getsize(row["dst"]), up_name), flush=True)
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
