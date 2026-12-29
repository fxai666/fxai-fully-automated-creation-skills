#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""成片合规封装：片头随片封面（10 帧静音）+ AI 角标 + AIGC 隐式标识 + 码率上限。

- 片头封面：项目内有 `封面_<宽>x<高>.png` 即铺 COVER_FRAMES=10 帧，封面段音轨 anullsrc 静音。
- 命名规则统一取 fxai-standard/scripts/video_chain_naming.py（成片_<宽>x<高>.mp4）。
"""
import argparse
import glob
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SKILLS = os.path.dirname(os.path.dirname(HERE))
STD = os.path.join(SKILLS, "fxai-standard", "scripts")
sys.path.insert(0, STD)
import video_chain_naming as NAMING  # noqa: E402

COVER_FRAMES = 10
VB_TARGET = "1550k"
VB_MAX = "1650k"
VB_BUF = "3100k"


def _load_mark():
    p = os.path.join(SKILLS, "fxai-common", "aigc_mark.py")
    s = importlib.util.spec_from_file_location("aigc_mark", p)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


def _size_of(path):
    out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=width,height", "-of", "json", path],
        text=True, encoding="utf-8", errors="replace")
    s = (json.loads(out).get("streams") or [{}])[0]
    return int(s["width"]), int(s["height"])


def _locate_src(project, d, specified):
    """定位母版：显式 --src → 制作.json.master_video → 按公共命名模板扫描。"""
    if specified:
        return os.path.join(project, specified)
    rel = d.get("master_video") or ""
    if rel and "<" not in rel and os.path.isfile(os.path.join(project, rel)):
        return os.path.join(project, rel)
    for key in ("master_video", "final_video"):
        pat = NAMING.pattern(key).replace("{w}", "*").replace("{h}", "*")
        hits = sorted(glob.glob(os.path.join(project, pat)))
        if hits:
            return hits[-1]
    return os.path.join(project, rel or NAMING.pattern("master_video").format(w="<宽>", h="<高>"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project")
    ap.add_argument("--src", default="", help="母版路径，缺省按公共命名规范定位")
    ap.add_argument("--dst", default="", help="成片文件名，缺省按公共命名规范生成")
    ap.add_argument("--fps", type=int, default=24)
    a = ap.parse_args()
    p = os.path.abspath(a.project)
    with io.open(os.path.join(p, "制作.json"), encoding="utf-8") as f:
        d = json.load(f)
    src = _locate_src(p, d, a.src)
    if not os.path.isfile(src):
        print("FAIL 缺母版：%s" % src, file=sys.stderr)
        return 1
    w, h = _size_of(src)
    dst = os.path.join(p, a.dst) if a.dst else os.path.join(p, NAMING.final_video(w, h))
    if os.path.basename(dst) != NAMING.final_name_of(src, "final_video"):
        print("FAIL 成片命名不符合公共规范：%s，应为 %s" % (
            os.path.basename(dst), NAMING.final_video(w, h)), file=sys.stderr)
        return 1
    A = _load_mark()
    tmp = tempfile.mkdtemp(prefix="dance_pkg_")
    try:
        mark = os.path.join(tmp, "mark.png")
        A.make_mark_png(mark, text=A.mark_text() or "凤希AI生成")
        body = os.path.join(tmp, "body.mp4")
        cmd = [
            "ffmpeg", "-y", "-loglevel", "error", "-i", src,
            *A.mark_args(mark, fps=a.fps),
            "-filter_complex",
            "[0:v]fps=%d,format=yuv420p[base];%s[v]" % (a.fps, A.overlay_filter(base_label="base")),
            "-map", "[v]", "-map", "0:a:0",
            "-c:v", "libx264", "-b:v", VB_TARGET, "-maxrate", VB_MAX, "-bufsize", VB_BUF,
            "-preset", "medium", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "112k", "-movflags", "+faststart", body,
        ]
        rc = subprocess.call(cmd)
        if rc:
            return rc
        cover_png = os.path.join(p, NAMING.cover_image(w, h))
        if os.path.isfile(cover_png):
            csec = COVER_FRAMES / float(a.fps)
            cover = os.path.join(tmp, "cover.mp4")
            rc = subprocess.call([
                "ffmpeg", "-y", "-loglevel", "error",
                "-loop", "1", "-framerate", str(a.fps), "-i", cover_png,
                "-f", "lavfi", "-i",
                "anullsrc=channel_layout=stereo:sample_rate=48000:duration=%.6f" % csec,
                "-frames:v", str(COVER_FRAMES),
                "-c:v", "libx264", "-b:v", VB_TARGET, "-maxrate", VB_MAX, "-bufsize", VB_BUF,
                "-preset", "medium", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "112k", "-shortest", cover,
            ])
            if rc:
                return rc
            lst = os.path.join(tmp, "concat.txt")
            with io.open(lst, "w", encoding="utf-8") as f:
                for seg in (cover, body):
                    f.write("file '%s'\n" % seg.replace("\\", "/"))
            rc = subprocess.call([
                "ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst,
                "-af", "volume=0:enable='lt(t,%.6f)'" % (csec + 0.08),
                "-c:v", "libx264", "-b:v", VB_TARGET, "-maxrate", VB_MAX, "-bufsize", VB_BUF,
                "-preset", "medium", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "112k", "-movflags", "+faststart", dst,
            ])
            print("[封装] 片头封面 %d 帧（%.3fs，静音）" % (COVER_FRAMES, csec))
        else:
            shutil.move(body, dst)
        if rc:
            return rc
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    A.embed(dst, d.get("项目名") or os.path.basename(p))
    tags = A.verify(dst)
    print("已封装：%s" % dst)
    print("AIGC 回读：%s" % json.dumps(tags, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
