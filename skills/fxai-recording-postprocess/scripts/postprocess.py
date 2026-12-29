# -*- coding: utf-8 -*-
"""录制视频后期处理：降噪 → 转写字幕 → 烧字幕+封面+标识 一条链。

只做编排，不重写任何已有实现：
  1. 降噪    → fxai-vocal-separate 的 denoise_audio()（本质是直接调 ffmpeg arnndn，
               不走服务端人声分离，路径全走全局配置）
  2. 转写    → fxai-whisper-transcribe 的 whisper_client.transcribe(timestamps=True)
               带时间轴结果 → 本脚本落 SRT（断句/限长/最短时长在 01 册约定）
  3. 成片    → fxai-video-postprocess 的 post_process.py（普通模板：
               烧字幕+AI角标+铺片头封面+交付编码+隐式 AIGC 标识）

输入是人为录制的无字幕视频（录屏/口播/教程均可）。
产物落在 <项目目录>：无字幕母版_降噪.mp4（过程，可留档）、字幕.srt、成片_<宽>x<高>_普通版.mp4。
"""
import os
import sys
import json
import argparse
import subprocess

_HERE = os.path.dirname(os.path.abspath(__file__))
_SKILLS = os.path.dirname(os.path.dirname(_HERE))
sys.path.insert(0, os.path.join(_SKILLS, "fxai-standard", "scripts"))
import video_chain_naming as NAMING
_cfg = None


def global_cfg():
    global _cfg
    if _cfg is None:
        p = os.environ.get("FXAI_GLOBAL_CONFIG",
                           os.path.join(os.path.expanduser("~"), ".workbuddy", "fxai_global.json"))
        try:
            with open(p, encoding="utf-8") as f:
                _cfg = json.load(f)
        except Exception:
            _cfg = {}
    return _cfg


def _add_skill(name):
    d = os.path.join(_SKILLS, name)
    if d not in sys.path:
        sys.path.insert(0, d)
    return d


def run(cmd, **kw):
    print("$", " ".join(str(c) for c in cmd[:8]), "...", flush=True)
    p = subprocess.run(cmd, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", **kw)
    if p.returncode != 0:
        print((p.stdout or "")[-1500:], flush=True)
        print((p.stderr or "")[-2500:], flush=True)
        raise SystemExit("命令失败（退出码 %d）：%s" % (p.returncode, cmd[0]))
    return p


def ffprobe(path, entries):
    # ffprobe 与 ffmpeg 同目录；全局配置只给 ffmpeg，按同目录派生
    ffmpeg = global_cfg().get("ffmpeg") or ""
    exe = os.path.join(os.path.dirname(ffmpeg), "ffprobe") if ffmpeg else "ffprobe"
    if not os.path.isfile(exe):
        exe = "ffprobe"
    # entries 传的是 stream 段字段，补 stream= 前缀（已带 = 则原样保留）
    sel = entries if "=" in entries else "stream=" + entries
    p = subprocess.run([exe, "-v", "error", "-select_streams", "v:0",
                        "-show_entries", sel, "-of", "default=noprint_wrappers=1", path],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    return dict(l.split("=", 1) for l in (p.stdout or "").splitlines() if "=" in l)


def srt_time(sec):
    sec = max(0.0, float(sec))
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = int(sec % 60)
    ms = int(round((sec - int(sec)) * 1000))
    if ms == 1000:
        ms = 0
        s += 1
    return "%02d:%02d:%02d,%03d" % (h, m, s, ms)


def segments_to_srt(segments, out_path, max_chars=20, min_sec=0.9):
    """whisper 段 → SRT：按标点断句、单条限 max_chars 字、最短 min_sec 秒。"""
    import re
    rows = []
    for seg in segments or []:
        text = re.sub(r"\s+", "", str(seg.get("text") or "")).strip()
        if not text:
            continue
        a, b = float(seg.get("start") or 0), float(seg.get("end") or 0)
        if b <= a:
            b = a + min_sec
        # 按标点切成短句，逐句再按 max_chars 硬切
        parts = [p for p in re.split(r"[，。！？、；：,.!?;:]", text) if p]
        chunks = []
        for p in parts:
            while len(p) > max_chars:
                chunks.append(p[:max_chars])
                p = p[max_chars:]
            if p:
                chunks.append(p)
        chunks = chunks or [text[:max_chars]]
        span = b - a
        step = span / len(chunks)
        for i, ch in enumerate(chunks):
            sa = a + step * i
            sb = a + step * (i + 1)
            if sb - sa < min_sec:
                sb = sa + min_sec
            rows.append((sa, sb, ch))
    with open(out_path, "w", encoding="utf-8") as f:
        for i, (a, b, ch) in enumerate(rows, 1):
            f.write("%d\n%s --> %s\n%s\n\n" % (i, srt_time(a), srt_time(b), ch))
    print("[srt] %d 条 -> %s" % (len(rows), out_path), flush=True)
    return len(rows)


def step_denoise(video, out_dir, mix):
    """降噪：复用人声分离技能的 denoise_audio（直接 ffmpeg arnndn，不走服务端）。

    先把视频音轨抽成 wav → arnndn → 与画面 -c:v copy 重封装成「降噪无字幕母版」。
    """
    _add_skill("fxai-vocal-separate")
    from separate_vocals import denoise_audio
    wav = os.path.join(out_dir, "_audio.wav")
    ffmpeg = global_cfg().get("ffmpeg") or "ffmpeg"
    if not os.path.isfile(ffmpeg):
        ffmpeg = "ffmpeg"
    run([ffmpeg, "-y", "-v", "error", "-i", video, "-vn",
         "-acodec", "pcm_s16le", wav])
    denoised = denoise_audio(wav, mix=mix)  # -> _audio_去噪.wav（48k）
    master = os.path.join(out_dir, "无字幕母版_降噪.mp4")
    run([ffmpeg, "-y", "-v", "error", "-i", video, "-i", denoised,
         "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy",
         "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
         "-movflags", "+use_metadata_tags+faststart", master])
    for f in (wav, denoised):
        if os.path.isfile(f):
            os.remove(f)
    return master


def step_transcribe(master, srt_path):
    """用降噪音轨转写（降噪后识别更准）：抽 16k 单声道 → whisper 带时间轴 → SRT。"""
    _add_skill("fxai-whisper-transcribe")
    from whisper_client import transcribe
    wav16 = os.path.join(os.path.dirname(srt_path), "_asr16k.wav")
    ffmpeg = global_cfg().get("ffmpeg") or "ffmpeg"
    if not os.path.isfile(ffmpeg):
        ffmpeg = "ffmpeg"
    run([ffmpeg, "-y", "-v", "error", "-i", master, "-vn",
         "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", wav16])
    segs = transcribe(wav16, timestamps=True)
    n = segments_to_srt(segs, srt_path)
    if os.path.isfile(wav16):
        os.remove(wav16)
    return n


def step_finalize(master, srt_path, out_path, project, cover=None, style=None):
    """烧字幕+角标+封面+标识：复用视频后期处理技能的普通模板。"""
    pp = os.path.join(_SKILLS, "fxai-video-postprocess", "scripts", "post_process.py")
    if not os.path.isfile(pp):
        raise SystemExit("找不到视频后期处理技能：%s" % pp)
    py = global_cfg().get("python_exe") or sys.executable
    if not os.path.isfile(py):
        py = sys.executable
    cmd = [py, "-B", pp, master, "--srt", srt_path, "--out", out_path,
           "--name", project]
    if cover:
        cmd += ["--cover", cover]
    else:
        # 录制素材没有 COVER_PROMPT，默认关掉自动生图；有现成封面图时后期技能会自动复用
        cmd += ["--no-cover-auto"]
    if style:
        cmd += ["--style", style]
    run(cmd)


def main():
    ap = argparse.ArgumentParser(description="录制视频后期：降噪+转写+烧字幕+封面+标识")
    ap.add_argument("video", help="人为录制的无字幕视频（mp4/mov/mkv）")
    ap.add_argument("--project-dir", default=None, help="项目目录；默认取视频所在目录")
    ap.add_argument("--name", default=None, help="隐式标识项目名；默认取项目目录名")
    ap.add_argument("--mix", type=float, default=1.0, help="降噪混合比 0~1，默认 1.0")
    ap.add_argument("--cover", default=None, help="现成封面图路径；不给则走后期技能模板约定")
    ap.add_argument("--style", default=None, help="字幕配色档（mint/cream/gold），默认取公共默认")
    ap.add_argument("--skip-denoise", action="store_true", help="跳过降噪（已降噪素材复用时）")
    ap.add_argument("--skip-transcribe", action="store_true", help="跳过转写（已有同名 字幕.srt 时）")
    ap.add_argument("--dry-run", action="store_true", help="只打印工序计划")
    a = ap.parse_args()

    video = os.path.abspath(a.video)
    if not os.path.isfile(video):
        raise SystemExit("视频不存在：%s" % video)
    proj = os.path.abspath(a.project_dir or os.path.dirname(video))
    os.makedirs(proj, exist_ok=True)
    name = a.name or os.path.basename(proj.rstrip("/\\")) or "recording"
    srt = os.path.join(proj, "字幕.srt")
    master = os.path.join(proj, "无字幕母版_降噪.mp4")
    info = ffprobe(video, "width,height")
    w, h = info.get("width", "?"), info.get("height", "?")
    out = os.path.join(proj, NAMING.final_video_plain(w, h))

    plan = [
        "1 降噪   : %s -> %s (ffmpeg arnndn, mix=%s)" % (os.path.basename(video), os.path.basename(master), a.mix),
        "2 转写   : 降噪音轨 -> %s (whisper 带时间轴 -> SRT)" % os.path.basename(srt),
        "3 成片   : 降噪母版 + SRT -> %s (烧字幕+封面+标识)" % os.path.basename(out),
    ]
    if a.skip_denoise:
        plan[0] = "1 降噪   : 跳过（--skip-denoise）"
    if a.skip_transcribe:
        plan[1] = "2 转写   : 跳过（--skip-transcribe，复用已有 SRT）"
    print("工序计划：\n  " + "\n  ".join(plan), flush=True)
    if a.dry_run:
        return

    src = video
    if not a.skip_denoise:
        src = step_denoise(video, proj, a.mix)
    if not a.skip_transcribe:
        step_transcribe(src, srt)
    elif not os.path.isfile(srt):
        raise SystemExit("跳过转写但找不到字幕：%s" % srt)
    step_finalize(src, srt, out, name, cover=a.cover, style=a.style)
    print("[完成] %s" % out, flush=True)


if __name__ == "__main__":
    main()
