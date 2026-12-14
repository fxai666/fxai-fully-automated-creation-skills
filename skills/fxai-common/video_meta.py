# -*- coding: utf-8 -*-
"""视频实测元数据 —— 分辨率的**唯一口径**（2026-12-12 用户定，程序写死）。

🔴 铁律（为什么必须有这个模块）
  项目配置（`制作.json` / `config.json` 的 `size.mv_width` 等）里写的分辨率是**人填的标称值**，
  模型根本不认它：工作流只按「最大边长」或固定档出片，实际落盘尺寸由渲染侧决定。
  《云上清欢》实测事故：配置写 `mv_width:768, mv_height:432`（432 不是 32 的倍数，
  模型侧根本出不了这个尺寸），实际出片 1280×768，而文件名/报告却按 768×432 落盘 —— 名实不符。

  所以：**任何要写进文件名、字幕画布、封面尺寸、报告的分辨率，一律来自本模块的文件实测**，
  不许来自配置、不许来自「按方向推的常量」。探测失败就抛错停线，绝不回退猜值。

用法：
    from video_meta import probe_video_size, probe_video_meta
    w, h = probe_video_size("合并_xxx.mp4")      # 只取宽高，读不到抛 VideoSizeError
    m = probe_video_meta(video)                   # w/h/fps/frames/duration
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys


class VideoSizeError(RuntimeError):
    """探测不到真实分辨率：调用方必须停下，不许沿用任何标称值。"""


def ffprobe_bin():
    """ffprobe 定位：PATH 优先；否则取 fxai-audio-video 的 libass ffmpeg 同目录。"""
    exe = shutil.which("ffprobe")
    if exe:
        return exe
    here = os.path.dirname(os.path.abspath(__file__))
    av_dir = os.path.join(os.path.dirname(here), "fxai-audio-video")
    if av_dir not in sys.path:
        sys.path.insert(0, av_dir)
    try:
        import audio_video as av  # noqa: WPS433
        ffmpeg = av.ffmpeg_libass()
        sib = os.path.join(os.path.dirname(ffmpeg),
                           "ffprobe.exe" if ffmpeg.lower().endswith(".exe") else "ffprobe")
        if os.path.isfile(sib):
            return sib
    except Exception:
        pass
    return "ffprobe"


def probe_video_meta(video):
    """实测宽/高/帧率/帧数/时长（视频文件不存在或读不到 → VideoSizeError）。"""
    if not video or not os.path.isfile(str(video)):
        raise VideoSizeError("视频文件不存在，无法实测分辨率：%s" % video)
    cmd = [ffprobe_bin(), "-v", "error", "-select_streams", "v:0",
           "-show_entries", "stream=width,height,r_frame_rate,avg_frame_rate,nb_frames",
           "-show_entries", "format=duration",
           "-of", "json", str(video)]
    r = subprocess.run(cmd, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise VideoSizeError("ffprobe 失败（%s）：%s" % (os.path.basename(str(video)),
                                                     (r.stderr or "").strip()[-300:]))
    try:
        j = json.loads(r.stdout or "{}")
    except Exception as e:
        raise VideoSizeError("ffprobe 输出不是合法 JSON：%s" % e)
    st = (j.get("streams") or [{}])[0]
    w, h = int(st.get("width") or 0), int(st.get("height") or 0)
    if w <= 0 or h <= 0:
        raise VideoSizeError("视频没有有效宽高（w=%s h=%s）：%s" % (w, h, video))
    fps = 0.0
    for key in ("avg_frame_rate", "r_frame_rate"):
        txt = str(st.get(key) or "")
        if "/" in txt:
            n, d = txt.split("/")[:2]
            try:
                if float(d or 0):
                    fps = float(n) / float(d)
                    if fps > 0:
                        break
            except ValueError:
                pass
    dur = 0.0
    try:
        dur = float(st.get("duration") or (j.get("format") or {}).get("duration") or 0)
    except (TypeError, ValueError):
        dur = 0.0
    frames = 0
    try:
        frames = int(st.get("nb_frames") or 0)
    except (TypeError, ValueError):
        frames = 0
    if not frames and dur and fps:
        frames = int(round(dur * fps))
    return {"path": str(video), "w": w, "h": h,
            "fps": round(fps, 3), "frames": frames, "duration": round(dur, 3)}


def probe_video_size(video, expect=None, where=""):
    """实测宽高；给了 expect (w,h) 就核对，不一致打告警（以实测为准，永不反向覆盖）。"""
    m = probe_video_meta(video)
    w, h = m["w"], m["h"]
    if expect and (int(expect[0]), int(expect[1])) != (w, h):
        print("[video_meta] ⚠ %s实测分辨率 %dx%d 与预期 %dx%d 不符 —— 以实测为准"
              % (where or os.path.basename(str(video)) + " ", w, h,
                 int(expect[0]), int(expect[1])))
    return w, h
