#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""广告片成片组装：母版原声 + 逐句字幕 + 信息贴片 + AI 角标 + 4 秒品牌尾卡。

按 制作.json.sound_mode 分流：
- 内置解说 / 内置台词：保留母版原声，字幕取六段式 At 切点（或 配音时间码.json）；
- 外置配音：母版原声替换为 音效/旁白全片.wav，字幕取 配音时间码.json。

全部后期层复用公共件（fxai-common/aigc_mark、fxai-lyric-subtitle/srt2ass、
fxai-infocard/make_infocards + overlay_infocards、fxai-standard/video_bitrate），
不另写字幕/贴片/标识实现。

用法（cwd=项目根）：python ad_final_assemble.py . [--tail-png 路径]
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SKILLS = os.path.dirname(os.path.dirname(HERE))
for m in ("fxai-common", "fxai-lyric-subtitle/scripts", "fxai-infocard/scripts",
          "fxai-workflow", "fxai-standard/scripts"):
    p = os.path.join(SKILLS, m)
    if p not in sys.path:
        sys.path.insert(0, p)
import aigc_mark as MARK
import video_chain_naming as NAMING
import global_config as GC
from srt2ass import convert as srt2ass
import file_index as fi
_VIS = os.path.join(SKILLS, "fxai-ad-visual-design", "scripts")
if _VIS not in sys.path:
    sys.path.insert(0, _VIS)
import ad_visual_chain as ADVIS

SEGMENTS = ("主体定义", "摘要", "延续分析", "详细描述", "整体音效", "非叙事音乐")
COVER_FRAMES = 10
VO_RE = re.compile(r"^At (\d\d):(\d\d)\.(\d\d\d), <Subject \d+> \([^)]+\) (?:画外音)?说：<d>\[Chinese\](.*?)</d>。$")
SHOT_RE = re.compile(r"^##\s*场景[一二三四五六七八九十百]+(?:[^\n（(]*)（(\d+(?:\.\d+)?)s）")


def resolve_ffmpeg():
    cfg = GC.load() or {}
    for p in (os.environ.get("FFMPEG_PATH"), cfg.get("ffmpeg_path"),
              os.path.join(cfg.get("software_install_dir") or "", "ffmpeg", "ffmpeg.exe"),
              "ffmpeg"):
        if p and (p == "ffmpeg" or os.path.isfile(p)):
            r = subprocess.run([p, "-hide_banner", "-filters"], capture_output=True,
                               text=True, encoding="utf-8", errors="replace")
            if r.returncode == 0 and re.search(r"\bsubtitles\b", r.stdout or ""):
                return p
    raise RuntimeError("找不到带 libass(subtitles 滤镜) 的 ffmpeg")


def run(cmd, cwd=None):
    r = subprocess.run([str(x) for x in cmd], cwd=cwd, capture_output=True,
                       text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout or "")[-2000:])
    return r.stdout.strip()


def ts(sec):
    ms = int(round(sec * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return "%02d:%02d:%02d,%03d" % (h, m, s, ms)


def six_vo_lines(project):
    path = fi.path(project, "六段式提示词.md")
    text = open(path, encoding="utf-8").read()
    tl = os.path.join(project, "时间线.json")
    spans = None
    if os.path.isfile(tl):
        segs = json.load(open(tl, encoding="utf-8")).get("segments") or []
        if segs:
            spans = [(float(s["start"]), float(s["end"])) for s in segs]
    out, offset, dur, shot = [], 0.0, 0.0, 0
    for ln in text.splitlines():
        m = SHOT_RE.match(ln)
        if m:
            offset += dur
            dur = float(m.group(1))
            if spans and shot < len(spans):
                offset, dur = spans[shot][0], spans[shot][1] - spans[shot][0]
            shot += 1
            continue
        m = VO_RE.match(ln)
        if m:
            s = offset + int(m.group(1)) * 60 + int(m.group(2)) + int(m.group(3)) / 1000.0
            out.append({"start": s, "text": m.group(4), "shot_end": offset + dur})
    return out


def subtitles(project, tmp, sound_mode):
    tc = os.path.join(project, "配音时间码.json")
    if sound_mode == "外置配音" and os.path.isfile(tc):
        entries = json.load(open(tc, encoding="utf-8")).get("entries") or []
        rows = [{"start": float(e["start"]), "end": float(e["end"]), "text": e["text"]}
                for e in entries]
    else:
        lines = six_vo_lines(project)
        if not lines and os.path.isfile(tc):
            entries = json.load(open(tc, encoding="utf-8")).get("entries") or []
            rows = [{"start": float(e["start"]), "end": float(e["end"]), "text": e["text"]}
                    for e in entries]
        else:
            rows = []
            for i, ln in enumerate(lines):
                end = lines[i + 1]["start"] - 0.05 if i + 1 < len(lines) else ln["shot_end"] - 0.15
                end = min(end, ln["shot_end"] - 0.1)
                rows.append({"start": ln["start"], "end": end, "text": ln["text"]})
    srt = os.path.join(tmp, "subs.srt")
    ass = os.path.join(tmp, "subs.ass")
    open(srt, "w", encoding="utf-8").write("\n".join(
        "%d\n%s --> %s\n%s\n" % (i + 1, ts(r["start"]), ts(r["end"]), r["text"])
        for i, r in enumerate(rows) if r["end"] > r["start"]) + "\n")
    making = json.load(open(os.path.join(project, "制作.json"), encoding="utf-8"))
    w, h = (making.get("video_size") or [1280, 720])[:2]
    srt2ass(srt, ass, size="%dx%d" % (int(w), int(h)), style="white")
    print("[组装] 字幕 %d 句（%s）" % (len(rows), sound_mode), flush=True)
    return ass


def tail_card(project, tmp, out_png=None, bg_png=""):
    if out_png and os.path.isfile(out_png):
        return out_png
    cand = os.path.join(tmp, "tail.png")
    cmd = [sys.executable, os.path.join(HERE, "ad_tail_card.py"), project, "--out", cand]
    if not bg_png:
        brand = json.load(open(os.path.join(project, "品牌信息.json"), encoding="utf-8"))
        rel = brand.get("tail_bg") or ""
        bg_png = os.path.join(project, rel) if rel else ""
    if bg_png and os.path.isfile(bg_png):
        cmd += ["--bg", bg_png]
    run(cmd)
    return cand


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project", nargs="?", default=".")
    ap.add_argument("--tail-png", default="")
    ap.add_argument("--tail-bg", default="")
    a = ap.parse_args()
    project = os.path.abspath(a.project)
    tmp = os.path.join(project, "_tmp")
    os.makedirs(tmp, exist_ok=True)
    ffmpeg = resolve_ffmpeg()
    making = json.load(open(os.path.join(project, "制作.json"), encoding="utf-8"))
    w, h = (making.get("video_size") or [1280, 720])[:2]
    fps = int(making.get("fps") or 24)
    sound_mode = ADVIS.resolve_sound_mode(project)
    master = os.path.join(project, NAMING.master_video(w, h))
    if not os.path.isfile(master):
        raise RuntimeError("缺母版：" + master)

    ass = subtitles(project, tmp, sound_mode)
    step1 = os.path.join(tmp, "step1_subbed.mp4")
    vf = ("scale=%d:%d:force_original_aspect_ratio=decrease,pad=%d:%d:(ow-iw)/2:(oh-ih)/2,"
          "subtitles=filename=%s,fps=%d" % (int(w), int(h), int(w), int(h), "subs.ass", fps))
    bgm = os.path.join(project, "背景音乐.wav")
    if not os.path.isfile(bgm):
        bgm = os.path.join(tmp, "bgm.wav")
        dur = float(run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                         "-of", "default=nw=1:nk=1", master]) or 0)
        run([sys.executable, os.path.join(HERE, "ad_bgm.py"),
             "--duration", "%.3f" % (dur or 41.352), "--out", bgm])
    fc = ("[0:v]%s[v];[0:a]anull[a0];[1:a]volume=0.18[a1];"
          "[a0][a1]amix=inputs=2:duration=first:normalize=0[a]" % vf)
    run([ffmpeg, "-v", "error", "-y", "-i", master, "-i", bgm,
         "-filter_complex", fc, "-map", "[v]", "-map", "[a]",
         "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-c:a", "aac", "-b:a", "192k",
         "-movflags", "+faststart", step1], cwd=tmp)
    print("[组装] 背景音乐（0.18 音量垫底）", flush=True)

    cur = step1
    info = os.path.join(project, "信息贴片.json")
    if os.path.isfile(info):
        cards = json.load(open(info, encoding="utf-8")).get("infocards") or []
        if cards:
            card_dir = os.path.join(tmp, "infocards")
            os.makedirs(card_dir, exist_ok=True)
            run([sys.executable, os.path.join(SKILLS, "fxai-infocard", "scripts", "make_infocards.py"),
                 "--infocards", info, "--size", "%dx%d" % (int(w), int(h)), "--out", card_dir])
            step2 = os.path.join(tmp, "step2_cards.mp4")
            run([sys.executable, os.path.join(SKILLS, "fxai-infocard", "scripts", "overlay_infocards.py"),
                 "--video", cur, "--render", os.path.join(card_dir, "render.json"), "--out", step2])
            cur = step2

    mark_png, _, _ = MARK.make_mark_png(os.path.join(tmp, "ai_mark.png"))
    if mark_png:
        step3 = os.path.join(tmp, "step3_mark.mp4")
        run([ffmpeg, "-v", "error", "-y", "-i", cur] + MARK.mark_args(mark_png, fps=fps) +
            ["-filter_complex", MARK.overlay_filter("0:v", 1), "-c:v", "libx264", "-preset", "medium",
             "-crf", "19", "-c:a", "copy", "-movflags", "+faststart", step3])
        cur = step3

    parts = []
    cover_png = os.path.join(project, NAMING.cover_image(w, h))
    if not os.path.isfile(cover_png):
        cover_png = os.path.join(project, NAMING.cover_image(1280, 720))
    if os.path.isfile(cover_png):
        cover = os.path.join(tmp, "cover.mp4")
        csec = COVER_FRAMES / float(fps)
        run([ffmpeg, "-v", "error", "-y", "-loop", "1", "-framerate", str(fps), "-i", cover_png,
             "-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=32000:duration=%.6f" % csec,
             "-frames:v", str(COVER_FRAMES), "-c:v", "libx264", "-preset", "medium", "-crf", "19",
             "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-shortest", cover])
        parts.append(cover)
        print("[组装] 片头封面 %d 帧（%.3fs，静音）" % (COVER_FRAMES, csec), flush=True)
    parts.append(cur)

    tail_png = tail_card(project, tmp, a.tail_png, a.tail_bg)
    tail = os.path.join(tmp, "tail.mp4")
    run([ffmpeg, "-v", "error", "-y", "-loop", "1", "-framerate", str(fps), "-i", tail_png,
         "-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=32000:duration=4",
         "-t", "4", "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-b:a", "192k", tail])
    parts.append(tail)
    lst = os.path.join(tmp, "concat.txt")
    open(lst, "w", encoding="utf-8").write("".join("file '%s'\n" % p.replace("\\", "/") for p in parts))
    out = os.path.join(project, NAMING.final_video(w, h))
    run([ffmpeg, "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst,
         "-c:v", "libx264", "-preset", "slow", "-crf", "24", "-maxrate", "1500k", "-bufsize", "3000k",
         "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart", out])
    MARK.embed(out, os.path.basename(project))
    print("[组装] 成片 %s（%s）" % (out, MARK.verify(out).get("AIGC", "")[:60]), flush=True)
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
