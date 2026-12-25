#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""剧情式·成片组装：按时间线把逐镜带口播视频拼成成片（保留镜内人声，不叠画外旁白）。"""
import json
import os
import subprocess
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_SKILLS = os.path.dirname(os.path.dirname(_HERE))
sys.path.insert(0, os.path.join(_SKILLS, "fxai-ad-video", "scripts"))
sys.path.insert(0, os.path.join(_SKILLS, "fxai-common"))
import ad_file_names as FN
import aigc_mark as A
import video_encode as VE

TIMELINE = "时间线.json"


def tool(name):
    from shutil import which
    p = which(name)
    if not p:
        raise RuntimeError("缺工具：%s" % name)
    return p


def transcode_delivery(src, dst):
    r = subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", src,
                        "-c:v", "libx264", "-preset", "medium", "-b:v", "1500k",
                        "-maxrate", "1650k", "-bufsize", "3300k", "-pix_fmt", "yuv420p",
                        "-r", "25", "-c:a", "aac", "-b:a", "128k",
                        "-movflags", "+faststart", dst],
                       capture_output=True, text=True, errors="replace")
    if r.returncode != 0:
        raise RuntimeError("交付转码失败：%s" % r.stderr[-800:])
    VE.assert_delivery_bitrate(dst)


def probe(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                        "format=duration:stream=width,height,r_frame_rate",
                        "-of", "json", path], capture_output=True, text=True, encoding="utf-8")
    d = json.loads(r.stdout)
    st = (d.get("streams") or [{}])[0]
    return {"duration": float((d.get("format") or {}).get("duration") or 0),
            "width": st.get("width") or 1280, "height": st.get("height") or 720}


def main():
    project = sys.argv[1] if len(sys.argv) > 1 else "."
    project = os.path.abspath(project)
    tl = json.load(open(os.path.join(project, TIMELINE), encoding="utf-8"))
    segs = tl.get("segments") or []
    if not segs:
        raise SystemExit("时间线里没有 segments")
    clips = [os.path.join(project, s["media"]) for s in segs]
    for c in clips:
        if not os.path.isfile(c):
            raise RuntimeError("缺镜头视频：%s" % c)
    out = os.path.join(project, FN.video_name(FN.VIDEO_BASE_FINAL, project))
    # 短剧多参考批量链路：服务端已把全部镜头合并成整片母版，直接复用，不逐镜拼接。
    merged = tl.get("merged")
    if merged:
        import shutil
        src = os.path.join(project, merged)
        if len(set(clips)) == 1 and os.path.abspath(clips[0]) == os.path.abspath(src):
            transcode_delivery(src, out)
            A.embed(out, os.path.basename(project))
            info = probe(out)
            print("[成片组装] %s（%.2fs，批量链路整片母版直接复用）" % (out, info["duration"]), flush=True)
            return 0
    ff = tool("ffmpeg")
    lst = os.path.join(project, "_clips", "_drama_concat.txt")
    with open(lst, "w", encoding="utf-8", newline="\n") as f:
        for c in clips:
            f.write("file '%s'\n" % os.path.abspath(c).replace("'", "'\\''"))
    r = subprocess.run([ff, "-y", "-v", "error", "-f", "concat", "-safe", "0",
                        "-i", lst, "-c", "copy", out],
                       capture_output=True, text=True, errors="replace")
    if r.returncode != 0:
        info = probe(clips[0])
        w, h = 1280, 720
        parts, labels = [], []
        for i, _ in enumerate(clips):
            parts.append("[%d:v]scale=%d:%d:force_original_aspect_ratio=increase,"
                         "crop=%d:%d,setsar=1,fps=25[v%d]" % (i, w, h, w, h, i))
            parts.append("[%d:a]aformat=sample_fmts=fltp:channel_layouts=stereo,"
                         "aresample=48000[a%d]" % (i, i))
            labels.append("[v%d][a%d]" % (i, i))
        graph = ";".join(parts) + ";%sconcat=n=%d:v=1:a=1[v][a]" % ("".join(labels), len(clips))
        cmd = [ff, "-y", "-v", "error"]
        for c in clips:
            cmd += ["-i", c]
        cmd += ["-filter_complex", graph, "-map", "[v]", "-map", "[a]",
                "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "192k", "-ar", "48000", out]
        rr = subprocess.run(cmd, capture_output=True, text=True, errors="replace")
        if rr.returncode != 0:
            raise RuntimeError("拼接失败：%s" % rr.stderr[-800:])
    import tempfile
    fd, stage = tempfile.mkstemp(prefix="fxai_ad_", suffix=".mp4")
    os.close(fd)
    os.remove(stage)
    try:
        os.replace(out, stage)
        transcode_delivery(stage, out)
    finally:
        if os.path.exists(stage):
            os.remove(stage)
    A.embed(out, os.path.basename(project))
    info = probe(out)
    print("[成片组装] %s（%.2fs，%d 镜带口播拼接）" % (out, info["duration"], len(clips)), flush=True)
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
