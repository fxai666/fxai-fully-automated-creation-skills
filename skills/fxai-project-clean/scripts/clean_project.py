#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""项目收尾清理：白名单之外一律永久删除。

白名单由程序汇总，来源固定（程序即规则，无需手写清单）：
  - 任务链.json 全部节点 outputs（含带目录路径）
  - 文件索引.json 的 keys 与 values（逻辑名 + 物理名）
  - 固定锚点（程序入口 / 清单 / 配置）
  - 交付物 pattern（成片 / 母版 / 字幕 / 音乐 / 交付验收）
  - 保留目录（.workbuddy / 图片 / image / assets / _base）整目录跳过

其余文件与目录在交付时删除。过程目录（_tmp/_work/_cache/_logs/_debug）与
归档备份目录（_归档*/归档*/备份*/backup* 等）整目录删除。

用法：
  python clean_project.py <项目>            预览：列出保留 / 删除清单与体积，不删
  python clean_project.py <项目> --apply    执行永久删除（os.remove / shutil.rmtree）
  python clean_project.py <项目> --verify   只读验收：白名单外有残留返回 1，干净返回 0

退出码：预览恒 0（仅展示）；--apply 0=完成；--verify 0=干净 / 1=有残留；2=参数/项目错误。
"""
import sys

sys.dont_write_bytecode = True

import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
CHAIN_FILE = "任务链.json"
INDEX_FILE = "文件索引.json"

# 固定锚点：程序入口 / 清单 / 配置 / 记忆，交付时保留。
ANCHOR_FILES = {
    CHAIN_FILE, INDEX_FILE, "制作.json", "project_def.json", "meta.json",
    "交付清单.json", "_fxai_project.json", "_fxai_memory.md", "提示词.md",
}

# 交付物：按文件名 pattern 判定，覆盖各视频管线的通用交付命名。
DELIVER_PATTERNS = (
    re.compile(r"^成片_.*\.(mp4|mov|mkv)$", re.I),
    re.compile(r"^原版_.*\.(mp4|mov|mkv)$", re.I),
    re.compile(r"^母版_.*\.(mp4|mov|mkv)$", re.I),
    re.compile(r"^配乐_.*\.(mp4|mov|mkv)$", re.I),  # 剧情 MV 按需预览的配乐视频（默认链路不产出）
    re.compile(r"^封面_.*\.(png|jpg|jpeg|webp)$", re.I),            # 横/竖版封面成品
    re.compile(r"^\d+_.*提示词.*\.md$", re.I),                       # 步骤编号的提示词审阅文档
    re.compile(r"^(本集)?(交付清单|剧情介绍).*\.md$", re.I),          # 发布目录交付清单/剧情介绍
    re.compile(r"^封面\.json$", re.I),                                # 封面可复现配置源
    re.compile(r"^字幕\.(ass|srt|vtt)$", re.I),
    re.compile(r"^subtitles_ep\d+_.*\.(ass|srt|vtt)$", re.I),
    re.compile(r"^音乐\.(wav|mp3|flac|m4a)$", re.I),
    re.compile(r"^\d+_.*_交付验收\.md$"),
    re.compile(r"^返修_\d+_.*_交付验收\.md$"),
    re.compile(r"^run_ep\d+\.py$"),                                  # 分镜真值源，返修与门禁都要读
    re.compile(r"^ep\d+_pid\.txt$"),                                 # 本集渲染 prompt_id
)

# 整目录保留：源素材 / 记忆 / 封面模板 / 环境音效，不清理内部文件。
KEEP_DIRS = {".workbuddy", "图片", "image", "assets", "_base", "音效"}

# 记忆空间：无论如何不删。
NEVER_TOUCH = {".workbuddy"}

# 缓存垃圾文件：客户端预览产生的画布缓存，一律永久删除。
JUNK_FILE_RE = re.compile(r"\.miora$", re.I)

# 过程目录与归档备份目录：整目录删除。
WORK_DIRS = {"_tmp", "_work", "_cache", "_logs", "_debug"}
ARCHIVE_DIR_RE = re.compile(
    r"^_?(归档|备份|backup|archive|历史版本|旧版|历史|存档)", re.I)


def _rel(base, path):
    return os.path.relpath(path, base).replace("\\", "/")


def load_whitelist(root):
    """汇总白名单：返回 (keep_files 集合, keep_dirs 集合, 来源统计)。"""
    keep_files = set(ANCHOR_FILES)
    stat = {"outputs": 0, "index": 0, "anchors": len(ANCHOR_FILES), "deliver": 0}

    # 任务链 outputs
    cp = os.path.join(root, CHAIN_FILE)
    if os.path.isfile(cp):
        try:
            data = json.load(open(cp, encoding="utf-8"))
            for t in data.get("tasks") or []:
                for o in t.get("outputs") or []:
                    keep_files.add(str(o).replace("\\", "/"))
                    stat["outputs"] += 1
        except Exception as e:
            print("警告：%s 解析失败：%s" % (CHAIN_FILE, e), file=sys.stderr)

    # 文件索引 keys + values
    ip = os.path.join(root, INDEX_FILE)
    if os.path.isfile(ip):
        try:
            idx = json.load(open(ip, encoding="utf-8"))
            if isinstance(idx, dict):
                for k, v in idx.items():
                    keep_files.add(str(k).replace("\\", "/"))
                    keep_files.add(str(v).replace("\\", "/"))
                    stat["index"] += 1
        except Exception as e:
            print("警告：%s 解析失败：%s" % (INDEX_FILE, e), file=sys.stderr)

    # 交付验收 pattern 命中的实际文件（含发布/等子目录内的交付物；只认文件名，不认目录层级）
    for cur, dirs, fs in os.walk(root):
        dirs[:] = [d for d in dirs if d not in NEVER_TOUCH and d not in KEEP_DIRS
                   and not is_junk_dir(d)]
        for name in fs:
            if any(p.match(name) for p in DELIVER_PATTERNS):
                keep_files.add(name)
                stat["deliver"] += 1

    return keep_files, set(KEEP_DIRS), stat


def is_protected_dir(name):
    low = name.lower()
    return low in NEVER_TOUCH or name in KEEP_DIRS


def is_junk_dir(name):
    # 白名单外的 _ 前缀目录即为过程 / 归档目录，整目录删除（保留目录已在调用前排除）。
    low = name.lower()
    return (name.startswith("_") or low in WORK_DIRS
            or bool(ARCHIVE_DIR_RE.match(name)))


def dir_size(path):
    total = 0
    for cur, _, fs in os.walk(path):
        for f in fs:
            try:
                total += os.path.getsize(os.path.join(cur, f))
            except OSError:
                pass
    return total


def file_size(path):
    try:
        return os.path.getsize(path)
    except OSError:
        return 0


def scan(root):
    """返回 (keep 列表, delete 列表)。delete 项 = {path, rel, kind, bytes}。"""
    keep_files, keep_dirs, stat = load_whitelist(root)
    keeps = []
    deletes = []

    for name in sorted(os.listdir(root)):
        p = os.path.join(root, name)
        rel = name
        if os.path.isdir(p):
            if is_protected_dir(name):
                keeps.append({"rel": rel, "kind": "dir", "size": dir_size(p)})
                continue
            if is_junk_dir(name):
                deletes.append({"path": p, "rel": rel, "kind": "dir", "bytes": dir_size(p)})
                continue
            # 普通目录：递归，目录内文件按相对路径匹配白名单
            for cur, dirs, fs in os.walk(p):
                for d in list(dirs):
                    dp = os.path.join(cur, d)
                    drel = _rel(root, dp)
                    if d in NEVER_TOUCH or drel in keep_dirs:
                        dirs.remove(d)
                    elif is_junk_dir(d):
                        dirs.remove(d)
                        deletes.append({"path": dp, "rel": drel, "kind": "dir", "bytes": dir_size(dp)})
                for f in fs:
                    fp = os.path.join(cur, f)
                    frel = _rel(root, fp)
                    if JUNK_FILE_RE.search(f):
                        deletes.append({"path": fp, "rel": frel, "kind": "file", "bytes": file_size(fp)})
                    elif frel in keep_files or f in keep_files:
                        keeps.append({"rel": frel, "kind": "file", "size": file_size(fp)})
                    else:
                        deletes.append({"path": fp, "rel": frel, "kind": "file", "bytes": file_size(fp)})
        else:
            if JUNK_FILE_RE.search(name):
                deletes.append({"path": p, "rel": rel, "kind": "file", "bytes": file_size(p)})
            elif rel in keep_files or name in keep_files:
                keeps.append({"rel": rel, "kind": "file", "size": file_size(p)})
            else:
                deletes.append({"path": p, "rel": rel, "kind": "file", "bytes": file_size(p)})

    return keeps, deletes, stat


def human(n):
    if n >= 1048576:
        return "%.1f MB" % (n / 1048576.0)
    if n >= 1024:
        return "%.1f KB" % (n / 1024.0)
    return "%d B" % n


def preview(root, keeps, deletes, stat):
    print("项目：%s" % root)
    print("白名单来源：outputs %d 项 / 索引 %d 项 / 固定锚点 %d 项 / 交付物 %d 项"
          % (stat["outputs"], stat["index"], stat["anchors"], stat["deliver"]))
    print("保留 %d 项（合计 %s）：" % (len(keeps), human(sum(k["size"] for k in keeps))))
    for k in keeps:
        print("  [留-%s] %s" % ("目录" if k["kind"] == "dir" else "文件", k["rel"]))
    total = sum(d["bytes"] for d in deletes)
    print("删除 %d 项（合计 %s）：" % (len(deletes), human(total)))
    for d in deletes:
        print("  [删-%s] %s  (%s)" % ("目录" if d["kind"] == "dir" else "文件",
                                      d["rel"], human(d["bytes"])))
    return total


def apply_deletes(deletes):
    n = 0
    for d in deletes:
        p = d["path"]
        try:
            if d["kind"] == "dir":
                if os.path.isdir(p):
                    shutil_rmtree(p)
            else:
                if os.path.isfile(p):
                    os.remove(p)
            n += 1
        except OSError as e:
            print("删除失败：%s  %s" % (d["rel"], e), file=sys.stderr)
    return n


def shutil_rmtree(path):
    import shutil
    shutil.rmtree(path)


def main(argv):
    args = [a for a in argv[1:] if not a.startswith("--")]
    do_apply = "--apply" in argv
    do_verify = "--verify" in argv
    if not args:
        print(__doc__)
        return 2
    root = os.path.abspath(args[0])
    if not os.path.isdir(root):
        print("目录不存在：%s" % root, file=sys.stderr)
        return 2

    keeps, deletes, stat = scan(root)

    if do_verify:
        if deletes:
            print("验收不通过：白名单外残留 %d 项（%s）" %
                  (len(deletes), human(sum(d["bytes"] for d in deletes))))
            for d in deletes[:30]:
                print("  %s" % d["rel"])
            if len(deletes) > 30:
                print("  …另有 %d 项" % (len(deletes) - 30))
            return 1
        print("验收通过：白名单外无残留（保留 %d 项）" % len(keeps))
        return 0

    total = preview(root, keeps, deletes, stat)
    if do_apply:
        n = apply_deletes(deletes)
        print("已永久删除 %d 项，释放 %s" % (n, human(total)))
        return 0
    print("预览模式（未删除）。加 --apply 执行永久删除。")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
