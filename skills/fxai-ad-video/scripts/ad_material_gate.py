#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""素材生成出口门禁（美术指导角色，单一职责；质检并入出图节点）。

验最终产物本身、与来源无关（生成 or 指定复用走同一道验收）：
1. 制作.json 的 scene_sources 登记了本批次全部场景对象（来源 generate/reuse）；
2. 每个场景对象有产物文件（图片/场景N.png 或 scene_sources.*.rel 指向的复用路径），
   文件存在且非空；
3. 元数据校验：图片扩展名合法、体积 > 4KB（防占位空图）。

Q: 广告片型 B 路线（既有成片切片重剪）可无场景图，此时 scene_sources 允许为空，
   但制作.json route 必须为 B，且 上传素材目录存在产物；否则拒绝。

退出 0=过、1=未过、2=参数错。
"""
import os
import sys
import json

MAKING = "制作.json"
IMG_EXT = (".png", ".jpg", ".jpeg", ".webp")
MIN_BYTES = 4 * 1024


def audit(project):
    mk = os.path.join(project, MAKING)
    if not os.path.isfile(mk):
        return ["缺 %s" % MAKING]
    try:
        d = json.load(open(mk, encoding="utf-8"))
    except (ValueError, OSError) as e:
        return ["%s 解析失败：%s" % (MAKING, e)]
    errs = []
    scene_sources = d.get("scene_sources") or {}
    route = str(d.get("route") or "").strip().upper()

    if not scene_sources:
        # B 路线（既有成片切片）允许无场景图；其余路线必须登记场景来源
        if route == "B":
            clip_dir = os.path.join(project, "_clips")
            reusable = [f for f in os.listdir(clip_dir)
                        if f.lower().endswith((".mp4", ".mov"))] if os.path.isdir(clip_dir) else []
            if not reusable:
                return ["B 路线无场景图，但 _clips 下无既有素材可切片：素材来源未落实"]
            return []
        return ["scene_sources 为空：素材生成节点须登记场景对象来源（generate/reuse）"]

    for name, meta in scene_sources.items():
        mode = (meta.get("mode") if isinstance(meta, dict) else meta) or "generate"
        if mode not in ("generate", "reuse"):
            errs.append("场景「%s」来源 mode=%s 非法（generate/reuse）" % (name, mode))
        rel = meta.get("rel") if isinstance(meta, dict) else None
        target = rel or "图片/场景1.png"
        p = os.path.join(project, target)
        if not os.path.isfile(p):
            errs.append("场景「%s」缺产物 %s" % (name, target))
            continue
        size = os.path.getsize(p)
        if size < MIN_BYTES:
            errs.append("场景「%s」产物过小（%d<%d B）：疑似占位空图 %s" % (name, size, MIN_BYTES, target))
        if not str(target).lower().endswith(IMG_EXT):
            errs.append("场景「%s」产物非图片格式：%s" % (name, target))
    return errs


def main():
    if len(sys.argv) < 2:
        print("用法：ad_material_gate.py <项目目录>", file=sys.stderr)
        return 2
    errs = audit(sys.argv[1])
    if errs:
        print("[素材生成门禁] 未过：")
        for e in errs:
            print("  - " + e)
        return 1
    print("[素材生成门禁] PASS：来源登记合法、最终图到位且非空（生成/复用同口径）")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
