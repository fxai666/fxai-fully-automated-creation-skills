#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""剧情 MV 场景设计任务节点（出音乐之后执行）。

两种模式：
  默认 / --plan  读 歌词时间轴.json（真实分段与歌词），生成 场景编排表.md 事实底稿：
                 逐段列出段号 / 时间 / 段落类型 / 演唱窗 / 歌词，按歌词意境给出建议场景组，
                 并给出「场景时长 → 拆几镜」的建议（每镜 ≤10s）。
  --check        校验 分镜剧本.md 的场景编排合法性（场景设计任务的完成门禁）：
                 分镜时间轴连续、合计=音乐时长、每镜≤10s / 每段有引用场景图 /
                 连续同场景≤span / 续接段有承接句 / 每个场景首次出现有非空 img。
                 分镜数独立于音乐分段数——一段歌词意境可拆 3~4 镜。
                 退出码 0=通过，1=编排违规，2=项目错误。

创意编排（哪几段合成一场戏、场景 img 描述、表演 act）由创作层按编排表填写；
本脚本固化可程序判定的部分：事实底稿与编排规则。

创作层写场景素材.md 时，每张场景图须在 img 里写清人物落脚面（地面/路面/地板等），
相邻场景换时段须写转场桥接，供引擎 scene_audit 在生成后验收通过；这两项在出图前
由创作层保证，程序判定归 fxai-mv-pipeline/scene_audit.py。
"""
import os

# === 文件索引适配器：读写统一走 文件索引.json 映射（一次接线，改名只动字典）===
import importlib.util as _fi_util

def _fi_load():
    import os as _os
    d = _os.path.dirname(_os.path.abspath(__file__))
    for _ in range(6):
        c = _os.path.join(d, "fxai-standard", "scripts", "file_index.py")
        if _os.path.isfile(c):
            s = _fi_util.spec_from_file_location("file_index", c)
            m = _fi_util.module_from_spec(s); s.loader.exec_module(m)
            return m
        d = _os.path.dirname(d)
    raise RuntimeError("未找到 file_index.py")
fi = _fi_load()
# === /文件索引适配器 ===

import sys
import re
import json
import argparse

CN = "零一二三四五六七八九十"


def _cn(n):
    n = int(n)
    return CN[n] if 0 <= n < len(CN) else str(n)


def _read_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _read_text(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def load_seg_info(project):
    p = os.path.join(project, "歌词时间轴.json")
    if not os.path.isfile(p):
        raise RuntimeError("缺少 歌词时间轴.json（须先跑 --phase music）：%s" % p)
    d = _read_json(p)
    segs = d.get("segments") or []
    if not segs:
        raise RuntimeError("歌词时间轴.json 无 segments")
    return d, segs


def duration_tolerance(project):
    p = os.path.join(project, "制作.json")
    if os.path.isfile(p):
        try:
            return float((_read_json(p).get("render") or {}).get("duration_tolerance", 0.6))
        except (ValueError, TypeError):
            pass
    return 0.6


MAX_SHOT_SECONDS = 10.0        # H3 单段硬上限；一段歌词意境须拆成多个 ≤10s 分镜


def scene_span(project):
    p = os.path.join(project, "制作.json")
    span = 3
    if os.path.isfile(p):
        try:
            spec = _read_json(p)
            span = int((spec.get("scene_span") or 3))
        except (ValueError, TypeError):
            span = 3
    return max(1, min(span, 3))


def _seg_group(sg):
    t = (sg.get("type") or "").strip()
    # 相邻同段落类型归为建议同场景组；跨大段（Verse/Chorus/桥段/尾声）提示换景
    return t or "器乐"


def cmd_plan(project):
    d, segs = load_seg_info(project)
    span = scene_span(project)
    lines = [
        "# 场景编排表 · 剧情 MV（出音乐后按真实歌词编排）",
        "",
        "- 歌曲时长：%.2f s" % (d.get("duration_sec") or 0),
        "- 真实分段：%d 段" % len(segs),
        "- 场景跨度上限：连续同场景 ≤ %d 段（引擎硬上限 3）" % span,
        "- 编排规则：相邻段歌词讲同一场戏→同场景并登记续接；换时间/地点/事件→新场景。",
        "- 本表是事实底稿；据此定稿 故事线.md / 场景素材.md / 分镜剧本.md。",
        "",
        "## 逐段事实",
        "",
        "| 段 | 起-止(s) | 类型 | 演唱 | 建议组 | 歌词 |",
        "|---|---|---|---|---|---|",
    ]
    for i, sg in enumerate(segs, 1):
        lyrics = " / ".join(
            (x.get("lyric") or x.get("text") or "")
            for x in (sg.get("lyrics") or [])
        ) or "（无唱词）"
        lyric_cell = lyrics.replace("|", "｜")
        lines.append("| %d | %.2f-%.2f | %s | %s | %s | %s |" % (
            i, sg.get("start", 0), sg.get("end", 0),
            _seg_group(sg), "是" if sg.get("vocal") else "否",
            _seg_group(sg), lyric_cell[:120]))
    lines += [
        "",
        "## 建议场景组（连续同类型，可按戏合并/拆分）",
        "",
    ]
    grp, start, rows = None, 1, []
    for i, sg in enumerate(segs, 1):
        g = _seg_group(sg)
        if grp is None:
            grp, start = g, i
        elif g != grp:
            rows.append((start, i - 1, grp))
            grp, start = g, i
    rows.append((start, len(segs), grp))
    for a, b, g in rows:
        t0, t1 = segs[a - 1].get("start", 0), segs[b - 1].get("end", 0)
        secs = float(t1) - float(t0)
        n_shot = max(1, int(secs // MAX_SHOT_SECONDS) + (1 if secs % MAX_SHOT_SECONDS else 0))
        lines.append("- 场景组「%s」：段 %d-%d（连续 %d 段，%.2fs）→ 建议拆 %d 镜（每镜 ≤%.0fs）"
                     % (g, a, b, b - a + 1, secs, n_shot, MAX_SHOT_SECONDS))
    lines += [
        "",
        "🔴 **时长动态分配**：一段歌词意境占多少秒由歌词叙事需要决定，再把这段时间拆成 3～4 个分镜"
        "（如 23s → 8+9+7，每镜 ≤10s），同场景相邻分镜构成续接链。段数不固定、时长不均分；"
        "所有分镜起止秒须首尾相接、合计等于歌曲总时长 `%.2fs`。" % (d.get("duration_sec") or 0),
        "",
    ]
    out = fi.path(project, "场景编排表.md")
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    print("[场景设计] 已生成事实底稿：%s（%d 段）" % (out, len(segs)))
    return 0


def _parse_storyboard(project):
    p = fi.path(project, "分镜剧本.md")
    if not os.path.isfile(p):
        raise RuntimeError("缺少 分镜剧本.md")
    text = _read_text(p)
    blocks = re.split(r"(?m)^##\s+", text)[1:]
    shots = []
    for b in blocks:
        head_line = b.splitlines()[0].strip() if b.splitlines() else ""
        ref_m = re.search(r"(?m)^引用场景图[：:]\s*(\d+)", b)
        img_m = re.search(r"(?m)^-\s*img[：:]\s*(.+)$", b)
        act_m = re.search(r"(?m)^-\s*act[：:]\s*(.+)$", b)
        head_s = re.search(r"(?m)^-\s*head[：:]\s*(.+)$", b)
        tm = re.search(r"（\s*([\d.]+)\s*s\s*[-~]\s*([\d.]+)\s*s\s*）", head_line)
        shots.append({
            "title": head_line,
            "start": float(tm.group(1)) if tm else None,
            "end": float(tm.group(2)) if tm else None,
            "ref": int(ref_m.group(1)) if ref_m else None,
            "img": (img_m.group(1).strip() if img_m else ""),
            "act": (act_m.group(1).strip() if act_m else ""),
            "head": (head_s.group(1).strip() if head_s else ""),
        })
    return shots


def cmd_check(project):
    d, _segs = load_seg_info(project)          # 总时长基准来自真实音乐；分镜数独立于分段数
    span = scene_span(project)
    shots = _parse_storyboard(project)
    errs = []
    total = float(d.get("duration_sec") or 0)
    tol = duration_tolerance(project)
    prev_end = 0.0
    for i, s in enumerate(shots, 1):
        if s["start"] is None or s["end"] is None:
            errs.append("段 %d 标题缺「（X.XXs - Y.YYs）」时间窗" % i)
            continue
        dur = s["end"] - s["start"]
        if dur <= 0:
            errs.append("段 %d 时长非正：%.2f-%.2f" % (i, s["start"], s["end"]))
        if dur > MAX_SHOT_SECONDS:
            errs.append("段 %d 时长 %.2fs > H3 单镜上限 %.0fs——按歌词意境拆成多个分镜"
                        % (i, dur, MAX_SHOT_SECONDS))
        if abs(s["start"] - prev_end) > 0.02:
            errs.append("段 %d 起点 %.2fs 与上镜终点 %.2fs 不接（时间轴断档/重叠）"
                        % (i, s["start"], prev_end))
        prev_end = s["end"]
    if shots and abs(prev_end - total) > tol:
        errs.append("分镜合计 %.2fs 与音乐总时长 %.2fs 偏差 %.2fs > 容差 %.2fs"
                    % (prev_end, total, abs(prev_end - total), tol))
    seen_first = set()
    prev_ref = None
    run = 0
    for i, s in enumerate(shots, 1):
        if s["ref"] is None:
            errs.append("段 %d 缺「引用场景图：N」" % i)
            continue
        if s["ref"] not in seen_first:
            seen_first.add(s["ref"])
            if not s["img"] or "复用" in s["img"]:
                errs.append("段 %d 场景%s 首次出现但 img 为空/复用" % (i, _cn(s["ref"])))
        if s["ref"] == prev_ref:
            run += 1
            if run > span:
                errs.append("段 %d 场景%s 连续 %d 段 > 跨度上限 %d" % (
                    i, _cn(s["ref"]), run + 1, span))
            if not s["head"]:
                errs.append("段 %d 为续接段但缺 head 承接句" % i)
        else:
            run = 0
        prev_ref = s["ref"]
    if errs:
        print("[场景设计门禁] 未通过：")
        for e in errs:
            print("  - " + e)
        return 1
    print("[场景设计门禁] 通过：%d 镜 / %.2fs（对齐音乐），场景跨度≤%d，续接承接齐备"
          % (len(shots), prev_end, span))
    return 0


def main():
    ap = argparse.ArgumentParser(description="剧情 MV 场景设计任务节点")
    ap.add_argument("project", help="项目目录")
    ap.add_argument("--plan", action="store_true", help="生成场景编排表事实底稿（默认）")
    ap.add_argument("--check", action="store_true", help="校验分镜剧本的场景编排（完成门禁）")
    args = ap.parse_args()
    if not os.path.isdir(args.project):
        print("项目目录不存在：%s" % args.project, file=sys.stderr)
        return 2
    try:
        if args.check:
            return cmd_check(args.project)
        return cmd_plan(args.project)
    except RuntimeError as e:
        print(str(e), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
