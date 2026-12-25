#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""通用任务链出口门禁：对没有专用脚本的节点做可复用验收。

用法定门禁脚本优先；本脚本只服务没有专用门禁的节点（产物存在性 + 基本合法性）。
用法：
  chain_gate.py <项目> files <相对路径...>       # 全部存在且非空
  chain_gate.py <项目> lyrics <歌曲.md>          # 含段落标签与足够歌词行
  chain_gate.py <项目> subtitle <字幕.ass>       # ASS 结构合法、有对话行
  chain_gate.py <项目> video <母版.mp4> <成片.mp4>  # 存在、非空、体积合理
  chain_gate.py <项目> files <路径...> --upstream <上游id>  # 失败时向上游上报
退出码 0=通过，1=未过，2=参数错误。
"""
import os
import sys

import file_index as fi

MIN_VIDEO = 100 * 1024        # 成片最小 100KB，低于此视为空片/损坏
MIN_TEXT = 80                 # 歌词档最小字符数


def _f(project, rel):
    return fi.path(project, rel)


def _check_files(project, rels):
    errs = []
    for rel in rels:
        p = _f(project, rel)
        if not os.path.isfile(p):
            errs.append("缺产物 %s" % rel)
        elif os.path.getsize(p) < 16:
            errs.append("文件过小 %s" % rel)
    return errs


def _check_lyrics(project, rel):
    errs = _check_files(project, [rel])
    if errs:
        return errs
    with open(_f(project, rel), encoding="utf-8") as f:
        text = f.read()
    if len(text) < MIN_TEXT:
        errs.append("歌词档内容过短（<%d 字）" % MIN_TEXT)
    if not any(x in text for x in ("[Verse", "[Chorus", "[副歌", "[主歌")):
        errs.append("歌词档缺段落标签（Verse/Chorus）")
    return errs


def _check_subtitle(project, rel):
    errs = _check_files(project, [rel])
    if errs:
        return errs
    with open(_f(project, rel), encoding="utf-8", errors="replace") as f:
        lines = f.read().splitlines()
    if not any(x.strip().upper().startswith("[EVENTS]") for x in lines):
        errs.append("ASS 缺 [Events] 段")
    if not sum(1 for x in lines if x.lower().startswith("dialogue:")):
        errs.append("ASS 无 Dialogue 行")
    return errs


def _check_video(project, rels):
    errs = []
    for rel in rels:
        p = _f(project, rel)
        if not os.path.isfile(p):
            errs.append("缺视频 %s" % rel)
        elif os.path.getsize(p) < MIN_VIDEO:
            errs.append("视频过小（<%d KB）%s" % (MIN_VIDEO // 1024, rel))
    return errs


def main():
    argv = list(sys.argv[1:])
    upstream = ""
    if "--upstream" in argv:
        i = argv.index("--upstream")
        if i + 1 >= len(argv):
            print("--upstream 需要任务 id", file=sys.stderr)
            return 2
        upstream = argv.pop(i + 1)
        argv.pop(i)
    if len(argv) < 3:
        print(__doc__, file=sys.stderr)
        return 2
    project, kind, rest = argv[0], argv[1], argv[2:]
    if kind == "files":
        errs = _check_files(project, rest)
    elif kind == "lyrics" and rest:
        errs = _check_lyrics(project, rest[0])
    elif kind == "subtitle" and rest:
        errs = _check_subtitle(project, rest[0])
    elif kind == "video":
        errs = _check_video(project, rest)
    else:
        print("未知检查类型或缺少路径：%s" % kind, file=sys.stderr)
        return 2
    if errs:
        if upstream:
            print("↗ 上游错误：%s：%s" % (upstream, errs[0]))
        print("[通用门禁] 未通过：")
        for e in errs:
            print("  - " + e)
        return 1
    print("[通用门禁] 通过：%s（%s）" % (kind, "、".join(rest)))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
