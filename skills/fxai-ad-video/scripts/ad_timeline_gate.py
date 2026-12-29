#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""逐环节数据一致性门禁：分镜固定时长 → 配音时间码 → 母版 → 成片，任一环漂移即拦。"""
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                                "fxai-standard", "scripts"))
import video_chain_naming as NAMING

TOL = 0.35


def _probe(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                        "-of", "default=nw=1:nk=1", path], capture_output=True, text=True)
    if r.returncode != 0 or not r.stdout.strip():
        return None
    try:
        return float(r.stdout.strip())
    except ValueError:
        return None


def _load(project, name):
    p = os.path.join(project, name)
    return json.load(open(p, encoding="utf-8")) if os.path.isfile(p) else None


def check(project):
    bad = []
    making = _load(project, "制作.json") or {}
    target = making.get("duration_target")
    tl = _load(project, "时间线.json")
    tc = _load(project, "配音时间码.json")
    w, h = (making.get("video_size") or [1280, 720])[:2]
    master = os.path.join(project, NAMING.master_video(w, h))
    final = os.path.join(project, NAMING.final_video(w, h))

    if tl:
        segs = tl.get("segments") or []
        cur = 0.0
        for s in segs:
            a, b = float(s["start"]), float(s["end"])
            if abs(a - cur) > 0.02:
                bad.append("时间线镜%d 起点 %.3f 与前镜终点 %.3f 不连续" % (s.get("i"), a, cur))
            if b <= a:
                bad.append("时间线镜%d 时长非正" % s.get("i"))
            cur = b
        total = float(tl.get("total") or 0)
        if segs and abs(cur - total) > 0.02:
            bad.append("时间线总长 %.3f 与分段和 %.3f 不一致" % (total, cur))
        if target and abs(cur - float(target)) > 0.02:
            bad.append("时间线总长 %.3f 与 制作.json.duration_target %.3f 不一致" % (cur, float(target)))
    else:
        bad.append("缺 时间线.json")

    if tc:
        entries = tc.get("entries") or []
        prev = -1.0
        for e in entries:
            a, b = float(e["start"]), float(e["end"])
            if a < prev - 0.02 or b <= a:
                bad.append("配音时间码重叠或逆序：%.3f-%.3f" % (a, b))
            prev = b
        if tl and entries and float(entries[-1]["end"]) > float(tl.get("total") or 0) + 0.02:
            bad.append("末句台词结束 %.3f 超出时间线总长 %.3f"
                       % (float(entries[-1]["end"]), float(tl.get("total") or 0)))
    else:
        bad.append("缺 配音时间码.json")

    if os.path.isfile(master) and tl:
        dur = _probe(master)
        if dur is None:
            bad.append("母版 ffprobe 不可读")
        elif abs(dur - float(tl.get("total") or 0)) > TOL:
            bad.append("母版实测 %.3fs 与时间线总长 %.3fs 偏差 %.3fs（校准分镜设计时长，勿后置裁切重拼）"
                       % (dur, float(tl.get("total") or 0), dur - float(tl.get("total") or 0)))
    elif tl:
        bad.append("缺母版：" + os.path.basename(master))

    if os.path.isfile(final) and tl:
        dur = _probe(final)
        if dur is None:
            bad.append("成片 ffprobe 不可读")
        elif dur < float(tl.get("total") or 0) - TOL:
            bad.append("成片实测 %.3fs 短于分镜固定总长 %.3fs" % (dur, float(tl.get("total") or 0)))
    return bad


def main():
    project = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else ".")
    bad = check(project)
    if bad:
        print("[逐环节数据门禁] 未过：")
        for x in bad:
            print("  - " + x)
        return 1
    print("[逐环节数据门禁] PASS：分镜 / 台词时间码 / 母版 / 成片时长一致")
    return 0


if __name__ == "__main__":
    sys.exit(main())
