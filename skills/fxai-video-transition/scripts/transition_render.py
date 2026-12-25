# -*- coding: utf-8 -*-
"""多段无字幕母版按转场清单做后期组接（ffmpeg 本机处理）。

用法：
  python transition_render.py --config transitions.json --out 组接母版.mp4 [--ffmpeg PATH]
  python transition_render.py --config transitions.json --dry-run
"""
from __future__ import print_function

import argparse
import json
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILLS = os.path.dirname(os.path.dirname(HERE))

# 资料库 16 册 §6.4 B 类技巧转场 → ffmpeg xfade transition 白名单
XFADE_MAP = {
    "dissolve": "dissolve",
    "fade": "fade",
    "fadeblack": "fadeblack",
    "fadewhite": "fadewhite",
    "dip_to_black": "fadeblack",
    "flash": "fadewhite",
    "slowfade": "fadeblack",
    "wipeleft": "wipeleft",
    "wiperight": "wiperight",
    "wipeup": "wipeup",
    "wipedown": "wipedown",
    "circleopen": "circleopen",
    "circleclose": "circleclose",
    "slideleft": "slideleft",
    "slideright": "slideright",
    "slideup": "slideup",
    "slidedown": "slidedown",
    "pixelize": "pixelize",
}
MANUAL_ONLY = {"flip", "split_screen", "morph"}
VALID_TYPES = set(XFADE_MAP) | {"cut", "freeze"} | MANUAL_ONLY


def _run(cmd, capture=False):
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE if capture else None,
                         stderr=subprocess.PIPE if capture else None)
    out, err = p.communicate()
    if capture:
        return p.returncode, out.decode("utf-8", "replace"), err.decode("utf-8", "replace")
    return p.returncode, "", ""


def find_ffmpeg(explicit=None):
    if explicit and os.path.isfile(explicit):
        return explicit
    cfg = os.path.join(SKILLS, "fxai-common", "global_config.json")
    if os.path.isfile(cfg):
        try:
            d = json.load(open(cfg, encoding="utf-8"))
            root = d.get("software_install_dir") or ""
            for rel in ("ffmpeg/ffmpeg.exe", "ffmpeg/bin/ffmpeg.exe"):
                p = os.path.join(root, rel)
                if os.path.isfile(p):
                    return p
        except (OSError, ValueError):
            pass
    found = shutil.which("ffmpeg")
    if found:
        return found
    raise RuntimeError("未找到 ffmpeg：用 --ffmpeg 指定可执行文件路径")


def probe(path, ffprobe):
    rc, out, err = _run([ffprobe, "-v", "error", "-show_entries",
                         "format=duration:stream=codec_type,width,height,avg_frame_rate",
                         "-of", "json", path], capture=True)
    if rc:
        raise RuntimeError("ffprobe 读取失败：%s（%s）" % (path, err.strip()))
    d = json.loads(out)
    v = next((s for s in d.get("streams", []) if s.get("codec_type") == "video"), None)
    if not v:
        raise RuntimeError("无视频流：%s" % path)
    fr = v.get("avg_frame_rate", "30/1")
    a, b = (fr.split("/") + ["1"])[:2]
    fps = float(a) / float(b) if float(b) else 30.0
    return {"duration": float(d["format"]["duration"]), "width": int(v["width"]),
            "height": int(v["height"]), "fps": fps,
            "audio": any(s.get("codec_type") == "audio" for s in d.get("streams", []))}


def xfade_support(ffmpeg):
    rc, out, err = _run([ffmpeg, "-hide_banner", "-h", "filter=xfade"], capture=True)
    if rc:
        raise RuntimeError("ffmpeg 不支持 xfade 滤镜")
    return set(re.findall(r"(?m)^\s+([a-z0-9_]+)\s+\d+\s+\.\.FV", out))


def load_config(path, base):
    c = json.load(open(path, encoding="utf-8"))
    clips = c.get("clips") or []
    if not clips:
        raise RuntimeError("清单缺 clips")
    clips = [p if os.path.isabs(p) else os.path.normpath(os.path.join(base, p)) for p in clips]
    for p in clips:
        if not os.path.isfile(p):
            raise RuntimeError("缺素材文件：%s" % p)
    trans = c.get("transitions") or []
    if len(trans) != len(clips) - 1:
        raise RuntimeError("transitions 条数须为 clips 数 - 1：%d vs %d" % (len(trans), len(clips) - 1))
    for i, t in enumerate(trans):
        kind = str(t.get("type", "cut"))
        if kind not in VALID_TYPES:
            raise RuntimeError("第 %d 处转场类型未登记：%s" % (i + 1, kind))
        if kind in MANUAL_ONLY:
            raise RuntimeError("第 %d 处「%s」属后期手工工序，用剪辑台执行；本脚本不拿相似转场替代"
                               % (i + 1, kind))
        dur = float(t.get("duration", 0.0) or 0.0)
        if kind != "cut" and dur <= 0:
            raise RuntimeError("第 %d 处转场须给正数 duration" % (i + 1))
        if kind == "flash" and dur > 0.35:
            raise RuntimeError("第 %d 处闪白 duration 须 ≤0.35 秒" % (i + 1))
    return clips, trans, c


def build(clips, trans, cfg, out, ffmpeg, ffprobe, dry=False):
    infos = [probe(p, ffprobe) for p in clips]
    w = int(cfg.get("size", "").split("x")[0]) if cfg.get("size") else infos[0]["width"]
    h = int(cfg.get("size", "").split("x")[1]) if cfg.get("size") else infos[0]["height"]
    fps = float(cfg.get("fps") or infos[0]["fps"])
    sup = xfade_support(ffmpeg)
    for i, t in enumerate(trans):
        name = t.get("type", "cut")
        if name in XFADE_MAP and XFADE_MAP[name] not in sup:
            raise RuntimeError("第 %d 处转场「%s」需 xfade=%s，当前 ffmpeg 不支持"
                               % (i + 1, name, XFADE_MAP[name]))

    parts, labels = [], []
    for i, info in enumerate(infos):
        parts.append("[%d:v]scale=%d:%d:force_original_aspect_ratio=decrease,"
                     "pad=%d:%d:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1,fps=%g,"
                     "settb=AVTB,format=yuv420p[v%d]" % (i, w, h, w, h, fps, i))
        if info["audio"]:
            parts.append("[%d:a]aresample=48000,aformat=sample_fmts=fltp:"
                         "channel_layouts=stereo,asetpts=N/SR/TB[a%d]" % (i, i))
        else:
            parts.append("anullsrc=r=48000:cl=stereo:d=%.6f[a%d]" % (info["duration"] + 1, i))
        labels.append(("v%d" % i, "a%d" % i))

    cv, ca, cur = labels[0][0], labels[0][1], infos[0]["duration"]
    for i, t in enumerate(trans):
        nv, na = labels[i + 1]
        nd = infos[i + 1]["duration"]
        kind, dur = t.get("type", "cut"), float(t.get("duration", 0.0) or 0.0)
        off = max(0.0, cur - dur)
        if kind == "freeze":
            parts.append("[%s]tpad=stop_mode=clone:stop_duration=%.6f[fv%d]" % (cv, dur, i))
            parts.append("[%s]apad=pad_dur=%.6f[fa%d]" % (ca, dur, i))
            parts.append("[fv%d][%s]concat=n=2:v=1:a=0[cv%d]" % (i, nv, i))
            parts.append("[fa%d][%s]concat=n=2:v=0:a=1[ca%d]" % (i, na, i))
            cv, ca, cur = "cv%d" % i, "ca%d" % i, cur + dur + nd
        elif kind == "cut":
            parts.append("[%s][%s]concat=n=2:v=1:a=0[cv%d]" % (cv, nv, i))
            parts.append("[%s][%s]concat=n=2:v=0:a=1[ca%d]" % (ca, na, i))
            cv, ca, cur = "cv%d" % i, "ca%d" % i, cur + nd
        else:
            parts.append("[%s][%s]xfade=transition=%s:duration=%.6f:offset=%.6f[cv%d]"
                         % (cv, nv, XFADE_MAP[kind], dur, off, i))
            parts.append("[%s][%s]acrossfade=d=%.6f:c1=tri:c2=tri[ca%d]" % (ca, na, dur, i))
            cv, ca, cur = "cv%d" % i, "ca%d" % i, cur + nd - dur

    fi = float(cfg.get("fade_in", 0.0) or 0.0)
    fo = float(cfg.get("fade_out", 0.0) or 0.0)
    if fi > 0:
        parts.append("[%s]fade=t=in:st=0:d=%.6f[vout0]" % (cv, fi))
        parts.append("[%s]afade=t=in:st=0:d=%.6f[aout0]" % (ca, fi))
        cv, ca = "vout0", "aout0"
    if fo > 0:
        parts.append("[%s]fade=t=out:st=%.6f:d=%.6f[vout]" % (cv, max(0.0, cur - fo), fo))
        parts.append("[%s]afade=t=out:st=%.6f:d=%.6f[aout]" % (ca, max(0.0, cur - fo), fo))
        cv, ca = "vout", "aout"

    fc = ";".join(parts)
    cmd = [ffmpeg, "-y", "-hide_banner", "-loglevel", "error"]
    for p in clips:
        cmd += ["-i", p]
    cmd += ["-filter_complex", fc, "-map", "[%s]" % cv, "-map", "[%s]" % ca,
            "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-t", "%.6f" % cur, "-movflags", "+faststart", out]
    if dry:
        print(json.dumps({"clips": len(clips), "size": "%dx%d" % (w, h), "fps": fps,
                          "duration": round(cur, 3), "filter_complex": fc,
                          "command": cmd}, ensure_ascii=False, indent=2))
        return 0
    rc, _, err = _run(cmd, capture=True)
    if rc:
        print("ffmpeg 执行失败：\n%s" % err[-2000:], file=sys.stderr)
        return 1
    print("完成：%s（%dx%d，%.3f 秒，%d 段，%d 处转场）"
          % (out, w, h, cur, len(clips), len(trans)))
    return 0


def main():
    ap = argparse.ArgumentParser(description="后期转场组接（多段无字幕母版 → 组接母版）")
    ap.add_argument("--config", required=True, help="转场清单 JSON")
    ap.add_argument("--out", help="输出 mp4")
    ap.add_argument("--ffmpeg", help="ffmpeg 路径（缺省自动解析）")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    ffmpeg = find_ffmpeg(a.ffmpeg)
    ffprobe = os.path.join(os.path.dirname(ffmpeg), "ffprobe.exe")
    if not os.path.isfile(ffprobe):
        ffprobe = shutil.which("ffprobe") or ffprobe
    clips, trans, cfg = load_config(a.config, os.path.dirname(os.path.abspath(a.config)))
    if not a.dry_run and not a.out:
        ap.error("非 dry-run 须给 --out")
    return build(clips, trans, cfg, a.out, ffmpeg, ffprobe, a.dry_run)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
