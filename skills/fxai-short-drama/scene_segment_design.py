#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""场景段连贯性门禁（程序化，零文本产物）：先整段设计再切镜、段内续接丝滑。

范式来源：剧情 MV「场景编排表 / 镜段规划」——先定场景段（连续同场景镜），
段内当一条连续戏整体设计（起→保持→收），在动作完成处切镜；切镜点靠 relay
续接（上一镜末帧 = 下一镜第 0 帧）丝滑承接。短剧不按音乐卡时间刻度，
故只校验衔接顺滑，不校验精确秒数、不落任何 md/json 文本产物。

唯一入口：audit_shots(shots) -> 问题列表（空 = 通过），由 gate_storyboard 调用。
"""
import os
import re
import sys

# 续接链上限取全局唯一真源（fxai-common/relay_plan.py），本门禁不写死。
_COMMON = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "fxai-common"))
if _COMMON not in sys.path:
    sys.path.insert(0, _COMMON)
import relay_plan as _relay

SHOT_MIN_SECONDS = 3           # 短剧单镜硬下限（所有分镜都不允许 <3s）
SHOT_MAX_SECONDS = 10          # 短剧单镜硬上限
_CONNECT_WORDS = ("承接上一镜", "接上一镜", "延续上一镜", "上镜末", "承接前镜", "接前镜", "延续前镜")
# 合法断因（与 narrative_gate._MOTION_BREAKS 同口径）：续接链有 RELAY_RUN_LIMIT 镜硬上限，
# 链边界可用镜头语言断因断开——断因须具体（机位/景别/时间），泛化断因不算。
_MOTION_BREAKS = ("换机位", "景别跨档", "时间跳", "正反打", "反打", "特写", "插入镜头",
                  "空镜", "切出", "闪回", "倒叙", "另起一场", "转场")
_GENERIC_BREAKS = ("换机位：对话正反打切镜", "换机位：对话收尾切镜", "换机位：对话切镜")


def _scene_key(shot):
    raw = str(shot.get("scene") or "")
    m = re.search(r"(\d{3})", raw)
    if m:
        return m.group(1)
    for im in (shot.get("images") or []):
        m = re.search(r"(\d{3})", str(im))
        if m:
            return m.group(1)
    return ""


def _cast(shot):
    imgs = list(shot.get("images") or [])
    return tuple(imgs[:-1]) if len(imgs) > 1 else ()


def _segments(shots):
    """从 SHOTS 连续同场景镜自动归段（场景段 = 一串连续同 scene 的镜）。"""
    segs, cur = [], []
    for i, s in enumerate(shots, 1):
        key = _scene_key(s)
        if cur and key != cur[-1][1]:
            segs.append(cur)
            cur = []
        cur.append((i, key, s))
    if cur:
        segs.append(cur)
    return segs


def audit_shots(shots):
    """场景段连贯性校验：段内该续必续、续接有承接句、续接链不超长、单镜时长在[下限,上限]。返回问题列表。"""
    errs = []
    if not shots:
        return errs
    for seg in _segments(shots):
        run = 0                                   # 连续已勾续接次数（与 relay_plan 同口径，链镜数 = run+1）
        for (a, k0, prev), (b, k1, cur) in zip(seg, seg[1:]):
            if not k0 or k0 != k1:
                run = 0                           # 换景由场景段边界管，链在此重置
                continue
            ca, cb = _cast(prev), _cast(cur)
            _why = str(prev.get("relay_reason") or prev.get("continuity_note") or "")
            _has_motion_break = any(r in _why for r in _MOTION_BREAKS) and _why not in _GENERIC_BREAKS and bool(_why)
            # 段内相邻同场景、人物序列不变 → 必须开续接（硬切会丢家具/站位连续性）；
            # 续接链有 RELAY_RUN_LIMIT 镜上限，链边界允许用具体镜头语言断因（景别跨档/机位/时间跳）断开。
            _relay_on = prev.get("relay") is True
            if ca == cb and not _relay_on and not _has_motion_break:
                errs.append("镜%d→镜%d 同场景段(%s)且人物序列不变，续接必须打开——"
                            "同一组人接着演，硬切会丢家具/站位连续性（段内切镜靠 relay 丝滑承接；"
                            "确要切镜须写明具体机位/景别断因）" % (a, b, k0))
            # 续接链长度：与 relay_plan 同口径（run+1 < LIMIT 才允许续接），超限须用具体断因断开
            if _relay_on:
                if run + 1 >= _relay.RELAY_RUN_LIMIT and not _has_motion_break:
                    errs.append("镜%d→镜%d 续接链将达 %d 镜（上限 %d，真源 relay_plan.RELAY_RUN_LIMIT）——"
                                "须在此接缝用具体断因（换机位/景别跨档/时间跳）断开，不要无限续接"
                                % (a, b, run + 2, _relay.RELAY_RUN_LIMIT))
                run += 1
            else:
                run = 0
            # 开了续接 → 下一镜建场句须写承接，否则 H3 从初始态重绘、接缝跳变
            if cur.get("relay") is True or prev.get("relay") is True:
                ptext = cur.get("prompt") or ""
                if not any(w in ptext for w in _CONNECT_WORDS):
                    errs.append("镜%d→镜%d 开了续接但下一镜建场句缺承接句"
                                "（须含「承接上一镜…」，否则 H3 从初始态重绘，接缝跳变）" % (a, b))
    # 单镜时长硬上下限（非时间刻度编排，只是 H3 硬约束）；下限所有分镜都不允许破
    for s in shots:
        try:
            d = float(s.get("duration"))
        except (TypeError, ValueError):
            continue
        if d < SHOT_MIN_SECONDS:
            errs.append("镜%s 时长 %.1fs < 单镜下限 %ds——分镜不允许短于 %ds，"
                        "把台词/动作并入相邻镜或补足时长" % (
                            s.get("no", "?"), d, SHOT_MIN_SECONDS, SHOT_MIN_SECONDS))
        if d > SHOT_MAX_SECONDS:
            errs.append("镜%s 时长 %.1fs > 单镜上限 %ds——按动作完成处切成两段并开续接" % (
                s.get("no", "?"), d, SHOT_MAX_SECONDS))
    return errs


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    # 自测入口：给 run 脚本路径，打印校验结果；不落任何文件
    if len(sys.argv) != 2:
        print("用法：python scene_segment_design.py <run脚本.py>（程序化门禁，零文本产物）")
        sys.exit(2)
    import importlib.util
    spec = importlib.util.spec_from_file_location("_seg_run", sys.argv[1])
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    bad = audit_shots(getattr(mod, "SHOTS", []))
    if bad:
        print("[场景段门禁] 未通过（%d 项）：" % len(bad))
        for e in bad:
            print("  - " + e)
        sys.exit(1)
    print("[场景段门禁] 通过：段内续接连贯、无硬切、单镜不超上限")
