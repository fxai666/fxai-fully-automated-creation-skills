#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""舞蹈成片产线出口门禁。"""
import argparse
import glob
import io
import json
import os
import re
import subprocess
import sys
import wave

HERE = os.path.dirname(os.path.abspath(__file__))
SKILLS = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(SKILLS, "fxai-standard", "scripts"))
import dance_bgm as BGM  # noqa: E402
import dance_spec_data as D  # noqa: E402
import file_index as FI  # noqa: E402
import video_chain_naming as NAMING  # noqa: E402


def _read(path):
    with io.open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


def _json(path):
    with io.open(path, encoding="utf-8") as f:
        return json.load(f)


def _fail(errs):
    for e in errs:
        print("FAIL " + e, file=sys.stderr)
    return 1


def _pass(label):
    print("PASS %s" % label)
    return 0


def gate_feed(project):
    errs = []
    for fn in ("创意方案包.md", "产线派单卡.md"):
        if not os.path.isfile(FI.path(project, fn)):
            errs.append("缺 %s" % fn)
    p = os.path.join(project, "舞蹈供料包.json")
    if os.path.isfile(p):
        d = _json(p)
        for k in ("舞种", "人数", "bpm", "三段式骨架", "render_pipeline"):
            if not d.get(k):
                errs.append("舞蹈供料包缺字段 %s" % k)
        if d.get("render_pipeline") and d["render_pipeline"] not in D.PIPELINES:
            errs.append("render_pipeline 不在白名单：%s" % d["render_pipeline"])
    return _fail(errs) if errs else _pass("创意供料交接")


def gate_choreography(project):
    errs = []
    p = FI.path(project, "编舞方案.md")
    if not os.path.isfile(p):
        return _fail(["缺 编舞方案.md"])
    text = _read(p)
    for k in ("采用依据", "舞种与人数", "三段式骨架", "逐拍动作", "卡点链", "队形调度", "连续性约束"):
        if k not in text:
            errs.append("编舞方案缺 %s" % k)
    for k in ("起势", "主段", "收势"):
        if k not in text:
            errs.append("三段式骨架缺 %s" % k)
    if "At " not in text and "拍" not in text:
        errs.append("逐拍动作缺拍点落点")
    if "镜头设计" not in text:
        errs.append("编舞方案缺镜头设计（同一分镜多镜头、景别与切镜）")
    if not re.search(r"定格.{0,8}(1\.5|2|两|二)\s*秒", text):
        errs.append("编舞方案缺结尾定格 1.5–2 秒绝对秒数口径")
    return _fail(errs) if errs else _pass("编舞方案")


def gate_beat(project):
    errs = []
    mp = os.path.join(project, "制作.json")
    if not os.path.isfile(mp):
        return _fail(["缺 制作.json"])
    d = _json(mp)
    for k in ("bpm", "duration", "segments"):
        if not d.get(k):
            errs.append("制作.json 缺 %s" % k)
    pad = float(d.get("bgm_generate_pad") or 0)
    if pad + 1e-6 < BGM.BGM_GENERATE_PAD:
        errs.append("配乐生成余量不足：登记 %.2fs，须 ≥ %.1fs" % (pad, BGM.BGM_GENERATE_PAD))
    wav = os.path.join(project, "dance_bgm.wav")
    if not os.path.isfile(wav):
        errs.append("缺 dance_bgm.wav")
    elif d.get("duration"):
        with wave.open(wav, "rb") as w:
            real = w.getnframes() / float(w.getframerate())
        visual = float(d["duration"])
        if abs(real - visual) > 0.2:
            errs.append("音轨时长不符：实测 %.3fs / 计划 %.3fs" % (real, visual))
        if abs(float(d.get("bgm_duration") or 0) - real) > 0.2:
            errs.append("配乐时长登记不符：制作.json.bgm_duration=%s / 实测 %.3fs"
                        % (d.get("bgm_duration"), real))
    if d.get("segments"):
        sk = os.path.dirname(os.path.dirname(HERE))
        sys.path.insert(0, os.path.join(sk, "fxai-story-mv", "scripts"))
        import engine_duration as ed
        _ok, ed_errs, _info = ed.validate("MiniMax H3", d["segments"], float(d.get("duration") or 0))
        errs.extend(ed_errs)
    return _fail(errs) if errs else _pass("卡点音轨")


def _final_path(project, d, key="final_video"):
    """按公共命名规范定位母版/成片：先按目标类型模式扫描，再回退配置路径。"""
    pat = NAMING.pattern(key).replace("{w}", "*").replace("{h}", "*")
    hits = sorted(glob.glob(os.path.join(project, pat)))
    if hits:
        return hits[-1]
    mf = os.path.join(project, "_fxai_project.json")
    final = str((_json(mf).get("deliver") or {}).get("video") or "") if os.path.isfile(mf) else ""
    for rel in (final, d.get("master_video") or ""):
        if rel and "<" not in rel and os.path.isfile(os.path.join(project, rel)):
            return os.path.join(project, rel)
    return ""


def _check_final_name(p, errs, key="final_video"):
    expect = NAMING.final_name_of(p, key=key)
    if not expect:
        errs.append("无法探测成片实测分辨率：%s" % p)
        return
    if os.path.basename(p) != expect:
        errs.append("成片命名不符合公共规范：%s，应为 %s" % (os.path.basename(p), expect))


def gate_render(project):
    errs = []
    d = _json(os.path.join(project, "制作.json"))
    rp = d.get("render_pipeline", D.DEFAULT_PIPELINE)
    if rp not in D.PIPELINES:
        errs.append("生产管线不在白名单：%s" % rp)
    if not d.get("submit_token"):
        errs.append("制作.json 缺 submit_token")
    p = _final_path(project, d, "master_video")
    if not p:
        errs.append("缺母版（按公共命名规范 %s 查找）" % NAMING.pattern("master_video"))
    else:
        _check_final_name(p, errs, key="master_video")
    return _fail(errs) if errs else _pass("渲染出片（管线 %s）" % rp)


def gate_package(project):
    from dance_package import COVER_FRAMES
    errs = []
    d = _json(os.path.join(project, "制作.json"))
    p = _final_path(project, d)
    if not p:
        return _fail(["缺成片（按公共命名规范 %s 查找）" % NAMING.COMMON["assemble"]["artifact"]])
    _check_final_name(p, errs)
    try:
        sk = os.path.dirname(os.path.dirname(HERE))
        sys.path.insert(0, os.path.join(sk, "fxai-common"))
        import video_encode as VENC
        chk = VENC.check_file(p)
        if not chk["ok"]:
            errs.append("总比特率 %.0f kbps 超「%s」档上限 %d kbps（短边 %dpx）" % (
                chk["kbps"], chk["tier"] or "兜底", chk["tier_max_kbps"], chk["short_side"]))
        import aigc_mark as M
        M.verify(p)
        _check_head_cover(project, p, COVER_FRAMES, float(d.get("fps") or 24), errs)
    except Exception as exc:
        errs.append("成片校验失败：%s" % exc)
    return _fail(errs) if errs else _pass("成片封装")


def _check_head_cover(project, final, cover_frames, fps, errs):
    """门禁：成片已铺同尺寸片头封面 COVER_FRAMES 帧，且封面段音轨静音。"""
    import shutil
    import tempfile
    from PIL import Image, ImageChops, ImageStat
    out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=width,height", "-of", "json", final],
        text=True, encoding="utf-8", errors="replace")
    s = (json.loads(out).get("streams") or [{}])[0]
    cover = os.path.join(project, NAMING.cover_image(int(s["width"]), int(s["height"])))
    if not os.path.isfile(cover):
        errs.append("缺片头随片封面 %s（生成封面须在成片封装之前）" % os.path.basename(cover))
        return
    tmp = tempfile.mkdtemp(prefix="dance_cover_gate_")
    try:
        first = os.path.join(tmp, "first.png")
        subprocess.check_call(["ffmpeg", "-y", "-loglevel", "error", "-i", final,
                               "-frames:v", "1", first])
        diff = ImageStat.Stat(ImageChops.difference(
            Image.open(cover).convert("RGB"), Image.open(first).convert("RGB"))).mean
        if max(diff) > 12:
            errs.append("成片首帧与片头随片封面不一致（均值差 %.1f，未铺片头封面？）" % max(diff))
        csec = cover_frames / float(fps)
        r = subprocess.run(["ffmpeg", "-v", "info", "-i", final, "-t", "%.6f" % csec,
                            "-af", "volumedetect", "-f", "null", "-"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        m = re.search(r"max_volume:\s*(-?[\d.]+)\s*dB", r.stderr or "")
        if not m or float(m.group(1)) > -50:
            errs.append("片头封面 %d 帧音轨未静音（max_volume=%s）" % (
                cover_frames, m.group(1) + " dB" if m else "未检出"))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


GATES = {
    "feed": gate_feed, "choreography": gate_choreography, "beat": gate_beat,
    "render": gate_render, "package": gate_package,
}


def main():
    ap = argparse.ArgumentParser(description="舞蹈成片产线门禁")
    ap.add_argument("kind", choices=sorted(GATES))
    ap.add_argument("project", nargs="?", default=".")
    a = ap.parse_args()
    return GATES[a.kind](os.path.abspath(a.project))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
