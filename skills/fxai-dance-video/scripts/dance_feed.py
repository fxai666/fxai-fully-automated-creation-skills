#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""舞蹈供料包组装与校验：从舞蹈公共供料层派生风格/节奏/语汇，落盘供料包。"""
import argparse
import io
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILLS = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import dance_spec_data as D  # noqa: E402
import dance_gate as G  # noqa: E402


def _read(path):
    with io.open(path, encoding="utf-8") as f:
        return f.read()


def _write(path, data):
    with io.open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2) + "\n")


def _styles():
    p = os.path.join(SKILLS, "fxai-dance-design", "data", "styles.json")
    return json.loads(_read(p)).get("styles", [])


def build(project, style, count, bpm, duration, pipeline, cast=None, scene=""):
    row = next((s for s in _styles() if s["name"] == style), None)
    errs = []
    if not row:
        errs.append("舞种未登记：%s（见 fxai-dance-design/data/styles.json）" % style)
    if pipeline not in D.PIPELINES:
        errs.append("生产管线不在白名单：%s" % pipeline)
    if count <= 0 or bpm <= 0 or duration <= 0:
        errs.append("人数 / bpm / duration 须为正数")
    if errs:
        for e in errs:
            print("FAIL " + e, file=sys.stderr)
        return 1
    beat = 60.0 / bpm
    beats = int(round(duration / beat))
    payload = {
        "舞种": style,
        "舞种档案": row,
        "人数": count,
        "bpm": bpm,
        "duration": duration,
        "beat_sec": round(beat, 6),
        "总拍数": beats,
        "八拍数": beats // 8,
        "拍号": row.get("meter", ""),
        "节奏口径": row.get("tempo", ""),
        "动作语汇": row.get("keywords", []),
        "风格情绪": row.get("mood", ""),
        "三段式骨架": {"起势": "", "主段": "", "收势": ""},
        "阵型与站位": [],
        "角色参考图": cast or [],
        "场景参考图": scene,
        "render_pipeline": pipeline,
        "公共供料入口": "fxai-dance-design/scripts/load_dance_feed.py",
    }
    for k in ("舞种", "人数", "bpm", "三段式骨架", "render_pipeline"):
        if not payload.get(k):
            print("FAIL 舞蹈供料包缺字段 %s" % k, file=sys.stderr)
            return 1
    dst = os.path.join(project, "舞蹈供料包.json")
    _write(dst, payload)
    print("已生成：" + dst)
    return 0


def main():
    ap = argparse.ArgumentParser(description="舞蹈供料包组装")
    sub = ap.add_subparsers(dest="cmd")
    b = sub.add_parser("build")
    b.add_argument("project")
    b.add_argument("--style", required=True)
    b.add_argument("--count", type=int, required=True)
    b.add_argument("--bpm", type=float, required=True)
    b.add_argument("--duration", type=float, required=True)
    b.add_argument("--render-pipeline", default=D.DEFAULT_PIPELINE)
    b.add_argument("--cast", default="", help="逗号分隔角色参考图相对路径")
    b.add_argument("--scene", default="")
    c = sub.add_parser("check")
    c.add_argument("project")
    a = ap.parse_args()
    if a.cmd == "build":
        return build(os.path.abspath(a.project), a.style, a.count, a.bpm, a.duration,
                     a.render_pipeline, [x for x in a.cast.split(",") if x], a.scene)
    if a.cmd == "check":
        return G.gate_feed(os.path.abspath(a.project))
    ap.error("缺子命令")
    return 2


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
