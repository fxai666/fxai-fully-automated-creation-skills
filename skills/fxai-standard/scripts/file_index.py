#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""文本文件索引适配器：产物按「逻辑名」引用，物理落盘用带序号的任务名。

落盘 文件索引.json：{逻辑名: "NN_任务名_NN_逻辑名"}。只收文本创作文档(.md)。
图片 / 音频 / 视频 / 字幕 / JSON 配置锚点不进索引，保持原名；图片路径仍由
配套的文本清单文件记录。

其它脚本 import 本模块后，一律用逻辑名访问产物，改名只改索引、不碰业务代码：
  resolve(project, logical)          逻辑名 -> 物理相对路径（未登记原样返回）
  path(project, logical)             逻辑名 -> 绝对路径
  read_text(project, logical)        按逻辑名读文本
  write_text(project, logical, text) 按逻辑名写文本（自动建父目录）
  physical_name(project, logical)    逻辑名 -> 物理文件名
  build(project)                     扫描任务链 + 项目，生成 文件索引.json
  rename(project, apply=False)       按索引物理改名（apply=True 才真改）
  revert(project, apply=False)       按索引还原原名

子命令：
  build <项目>     生成/刷新索引
  list <项目>      列出索引
  preview <项目>   预览改名计划（不落盘）
  rename <项目>    执行物理改名
  revert <项目>    还原原名
"""
import json
import os
import re
import sys

INDEX_NAME = "文件索引.json"

# 这些文件是程序入口锚点或非文本产物，永远保持原名、不进索引。
EXCLUDE_EXACT = {
    "任务链.json", "制作.json", "project_def.json", INDEX_NAME,
    "meta.json", "交付清单.json",
}
EXCLUDE_SUFFIX = (
    ".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp",
    ".wav", ".mp3", ".flac", ".m4a",
    ".mp4", ".mov", ".mkv",
    ".ass", ".srt", ".vtt",
    ".json",
)
# 交付验收/清单由执行器单独命名，不属于创作文档改名范畴。
MANIFEST_RE = re.compile(r"^\d+_.*_(交付验收|交付清单)\.md$|^\d+_交付清单_.*\.md$")

# outputs 未登记的文本创作文档，按归属表落到对应环节（兜底）。
KNOWN_OWNER = {
    "歌曲.md": "init",
    "歌词.md": "music",
    "故事线.md": "scene",
    "场景素材.md": "scene",
    "场景编排表.md": "scene",
    "分镜剧本.md": "scene",
    "表演设计卡.md": "storyboard",
    "镜号表.md": "storyboard",
    "场景清单.md": "scene_image",
    "道具清单.md": "scene_image",
    "场景提示词.md": "scene_image",
    "场景验收表.md": "scene_image",
    "镜头六段式提示词.md": "render",
}


def _index_path(project):
    return os.path.join(project, INDEX_NAME)


def _safe(s):
    for ch in '\\/:*?"<>|':
        s = s.replace(ch, "_")
    return s.strip()


def load(project):
    """读索引；缺文件返回空字典（向后兼容：未纳入改名的项目原样工作）。"""
    p = _index_path(project)
    if not os.path.isfile(p):
        return {}
    with open(p, encoding="utf-8") as f:
        d = json.load(f)
    return d if isinstance(d, dict) else {}


def _is_indexable(rel):
    rel = str(rel).replace("\\", "/")
    base = os.path.basename(rel)
    if "/" in rel:            # 子目录产物（图片等）不进索引
        return False
    if base in EXCLUDE_EXACT or MANIFEST_RE.match(base):
        return False
    if base.lower().endswith(EXCLUDE_SUFFIX):
        return False
    return base.lower().endswith(".md")


def build(project):
    """扫描任务链 + 项目里实际存在的文本创作文档，生成 文件索引.json。"""
    chain_path = os.path.join(project, "任务链.json")
    with open(chain_path, encoding="utf-8") as f:
        chain = json.load(f)
    tasks = chain.get("tasks") or []
    id_to_step = {t.get("id"): (i + 1, str(t.get("name") or t.get("id") or "环节"))
                  for i, t in enumerate(tasks)}

    owner = {}   # logical -> (step, task_name)
    seq = {}     # step -> 已占用序号

    def put(logical, step, label):
        if not _is_indexable(logical) or logical in owner:
            return
        n = seq.get(step, 0) + 1
        seq[step] = n
        owner[logical] = (step, label, n)

    # 1) 任务链 outputs 声明的产物（首次出现的环节为归属）
    for t in tasks:
        step, label = id_to_step.get(t.get("id"), (0, "环节"))
        for o in t.get("outputs") or []:
            put(os.path.basename(str(o)), step, label)

    # 2) 归属表登记的文本创作文档（如 场景编排表/表演设计卡/镜头六段式提示词），
    #    这些是创作产物但不在 outputs 里声明；不在表里的文件一律不纳入（不猜测缓存）。
    for fn, oid in KNOWN_OWNER.items():
        if not os.path.isfile(os.path.join(project, fn)):
            continue
        if oid in id_to_step:
            step, label = id_to_step[oid]
        else:
            continue
        put(fn, step, label)

    idx = {}
    for logical, (step, label, n) in owner.items():
        physical = "%02d_%s_%02d_%s" % (step, _safe(label), n, logical)
        idx[logical] = physical

    p = _index_path(project)
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        json.dump(idx, f, ensure_ascii=False, indent=2)
        f.write("\n")
    return idx


def resolve(project, logical):
    """逻辑名 -> 物理相对路径；未登记原样返回。"""
    return load(project).get(str(logical), str(logical))


def physical_name(project, logical):
    return os.path.basename(resolve(project, logical))


def path(project, logical, writing=False):
    """定位实际文件：物理名存在用物理名，否则回退逻辑名。

    这样「接线」和「物理改名」可分两步：改名前的中间态（如渲染仍在跑）按逻辑名读到
    原文件，改名后自动切到物理名。全新文件写入时直接落物理名。
    """
    rel = resolve(project, logical)
    physical = rel if os.path.isabs(rel) else os.path.join(project, rel)
    fallback = os.path.join(project, str(logical))
    if os.path.isfile(physical):
        return physical
    if os.path.isfile(fallback):
        return fallback
    return physical if writing else fallback


def read_text(project, logical, encoding="utf-8"):
    with open(path(project, logical), encoding=encoding) as f:
        return f.read()


def write_text(project, logical, text, encoding="utf-8"):
    p = path(project, logical, writing=True)
    parent = os.path.dirname(p)
    if parent and not os.path.isdir(parent):
        os.makedirs(parent, exist_ok=True)
    with open(p, "w", encoding=encoding, newline="\n") as f:
        f.write(text)


def rename(project, apply=False, skip=None):
    """按索引把逻辑名文件物理改名；apply=False 只返回计划。

    skip: 不参与改名的逻辑名集合（如渲染进程仍在写入的输出文件）。
    """
    idx = load(project)
    skip = set(skip or [])
    plan, done = [], []
    for logical, physical in idx.items():
        if logical in skip:
            continue
        src = os.path.join(project, logical)
        dst = os.path.join(project, physical)
        if not os.path.isfile(src):
            continue                      # 源不在（已改或尚未产出）跳过
        if os.path.abspath(src) == os.path.abspath(dst) or os.path.isfile(dst):
            continue
        plan.append((logical, physical))
        if apply:
            os.replace(src, dst)
            done.append((logical, physical))
    return done if apply else plan


def revert(project, apply=False):
    """按索引把物理名还原为逻辑名；apply=False 只返回计划。"""
    idx = load(project)
    plan, done = [], []
    for logical, physical in idx.items():
        src = os.path.join(project, physical)
        dst = os.path.join(project, logical)
        if not os.path.isfile(src) or os.path.isfile(dst):
            continue
        plan.append((physical, logical))
        if apply:
            os.replace(src, dst)
            done.append((physical, logical))
    return done if apply else plan


def main():
    if len(sys.argv) < 3:
        print(__doc__, file=sys.stderr)
        return 2
    action, project = sys.argv[1], sys.argv[2]
    if not os.path.isdir(project):
        print("项目目录不存在：%s" % project, file=sys.stderr)
        return 2
    if action == "build":
        idx = build(project)
        print("[索引] 已生成 %s（%d 条映射）" % (_index_path(project), len(idx)))
        for k in sorted(idx, key=lambda x: (idx[x], x)):
            print("  %s -> %s" % (k, idx[k]))
        return 0
    if action == "list":
        idx = load(project)
        for k in sorted(idx, key=lambda x: (idx[x], x)):
            print("  %s -> %s" % (k, idx[k]))
        return 0
    if action in ("preview", "rename"):
        pairs = rename(project, apply=(action == "rename"))
        tag = "已改名" if action == "rename" else "计划"
        for a, b in pairs:
            print("[%s] %s -> %s" % (tag, a, b))
        print("[%s] 共 %d 项" % (tag, len(pairs)))
        return 0
    if action == "revert":
        pairs = revert(project, apply=True)
        for a, b in pairs:
            print("[还原] %s -> %s" % (a, b))
        print("[还原] 共 %d 项" % len(pairs))
        return 0
    print("未知子命令：%s" % action, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
