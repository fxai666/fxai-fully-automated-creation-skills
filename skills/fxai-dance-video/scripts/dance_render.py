#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""按 制作.json.render_pipeline 下发生产管线。"""
import argparse
import importlib.util
import io
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILLS = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import dance_spec_data as D  # noqa: E402


def _load_client():
    p = os.path.join(SKILLS, "fxai-workflow", "comfy_client.py")
    if os.path.dirname(p) not in sys.path:
        sys.path.insert(0, os.path.dirname(p))
    s = importlib.util.spec_from_file_location("comfy_client", p)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project")
    ap.add_argument("--submit", action="store_true")
    ap.add_argument("--lines", default="", help="lines_data.json 路径")
    ap.add_argument("--audio", default="", help="服务端音频 rel，如 audio_input/020_dance_bgm.wav")
    ap.add_argument("--tag", default="dance_video")
    a = ap.parse_args()
    p = os.path.abspath(a.project)
    with io.open(os.path.join(p, "制作.json"), encoding="utf-8") as f:
        d = json.load(f)
    rp = d.get("render_pipeline") or D.DEFAULT_PIPELINE
    if rp not in D.PIPELINES:
        print("FAIL 生产管线不在白名单：%s" % rp, file=sys.stderr)
        return 1
    wf = os.path.join(SKILLS, "fxai-workflow", rp)
    print("下发生产管线：%s（%s）" % (rp, D.PIPELINES[rp]))
    print("工作流：%s" % wf)
    if not a.submit:
        print("DRY-RUN 加 --submit 执行提交")
        return 0
    if not a.lines:
        print("FAIL 提交需 --lines <lines_data.json>", file=sys.stderr)
        return 1
    with io.open(a.lines, encoding="utf-8") as f:
        lines = json.load(f)
    sys.path.insert(0, os.path.join(SKILLS, "fxai-h3-video-prompt"))
    import h3_format_gate as G
    if isinstance(lines, list) and lines and isinstance(lines[0], list):
        prompts = [r[1] for r in lines]
    else:
        prompts = list(lines)[1:] if isinstance(lines, list) and lines and isinstance(lines[0], int) else list(lines)
    bad = G.enforce_h3_conversion(
        prompts, profile="audio_driven", require_review=False, raise_on_fail=False,
        segment_seconds=[float(x) for x in (d.get("segments") or [])])
    if bad:
        print("FAIL H3 提交格式门禁未过（%d 项）：" % len(bad), file=sys.stderr)
        for x in bad[:30]:
            print("  - %s" % x, file=sys.stderr)
        return 1
    C = _load_client()
    params = {"fxai_outputdir": str(d.get("fxai_outputdir") or "mv_multiref"),
              "fxai_prompt": lines,
              "fxai_duration": float((d.get("segments") or [3.75])[0])}
    audio = a.audio or str(d.get("audio_rel") or "")
    if audio:
        params["fxai_audioinput"] = audio
    for k, v in (d.get("render_params") or {}).items():
        params[k] = v
    token = C.submit_workflow(wf, params, tag=a.tag, kind="multiref")
    d["submit_token"] = token
    with io.open(os.path.join(p, "制作.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(d, ensure_ascii=False, sort_keys=True, indent=2) + "\n")
    print("已提交，令牌：%s" % token)
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
