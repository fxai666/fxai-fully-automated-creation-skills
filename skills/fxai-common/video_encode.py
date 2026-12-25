# -*- coding: utf-8 -*-
"""交付视频编码统一出口（跨技能共用，零第三方依赖）。

规格唯一来源：fxai-standard/scripts/load_std_spec.py 12
码率数值只在本模块定义；产线只调函数，不得各自写 -b:v / -crf / -cq。

用户口径 2026-12-12：**码率固定到 1600 kbps**（网络播放足够），上限放到 1800 kbps。
1600 是编码目标，1800 是验收上限；低于上限一律合规（CRF 画质档产出的低码率成片同样放行）。
"""
import os
import subprocess
import tempfile

# 1800 是硬上限：ffprobe 实测总比特率 ≤ 此值才放行，没有下界；编码目标 1600。
DELIVERY_MAX_TOTAL_KBPS = 1800      # 上限（判据唯一出处）
DELIVERY_TARGET_TOTAL_KBPS = 1600   # 编码目标：固定 1600 kbps 总码率
DELIVERY_TOTAL_KBPS = 1800          # 兼容别名＝上限，供既有产线与静态契约引用
DELIVERY_AUDIO_BPS = 191678         # 源音轨 AAC 192k 的实测值；-c:a copy 时用
DELIVERY_MAXRATE_KBPS = 1800        # 单遍 ABR 的 VBV 峰值（不得高于上限）
DELIVERY_BUFSIZE_KBPS = 3200        # 单遍 ABR 的 VBV 缓冲
BITRATE_TOLERANCE = 0.0             # 上限判据不使用容差；保留参数位兼容旧调用
MIN_APPLY_SECONDS = 30.0            # 短于此长度的片段/对比片不受交付码率约束


def delivery_video_bps(audio_bps=DELIVERY_AUDIO_BPS):
    """返回视频目标码率（bps）：编码目标码率减去音轨码率。"""
    total = DELIVERY_TARGET_TOTAL_KBPS * 1000
    if not 0 < audio_bps < total:
        raise ValueError("音轨码率必须落在 0 与 %d bps 之间，收到 %r"
                         % (total, audio_bps))
    return total - audio_bps


def delivery_venc(audio_copy=True, audio_bps=None, preset="medium", extra=None):
    """最终成片单遍编码参数列表（不含输入/输出路径）。

    直接替换产线里原有的 -crf / -cq 参数段；输出后调 assert_delivery_bitrate() 验收。
    """
    a = DELIVERY_AUDIO_BPS if audio_copy else (audio_bps or 192000)
    v = delivery_video_bps(a)
    args = ["-c:v", "libx264", "-preset", preset,
            "-b:v", "%dk" % (v // 1000),
            "-maxrate", "%dk" % DELIVERY_MAXRATE_KBPS,
            "-bufsize", "%dk" % DELIVERY_BUFSIZE_KBPS,
            "-pix_fmt", "yuv420p", "-movflags", "+faststart"]
    args += (["-c:a", "copy"] if audio_copy
             else ["-c:a", "aac", "-b:a", "%dk" % (a // 1000)])
    if extra:
        args += list(extra)
    return args


def delivery_video_venc(preset="medium", no_audio=False):
    """交付档纯视频编码参数（无音轨素材，如纯画面母版）。

    视频码率取交付目标中的视频份额（1600-192=1408k），封顶同交付上限；
    母版全链路固定交付码率，后续 copy 环节继承，避免中间产物体积膨胀。
    无音轨素材传 no_audio=True 加 -an，避免空音频编码。
    """
    v = delivery_video_bps()
    args = ["-c:v", "libx264", "-preset", preset,
            "-b:v", "%dk" % (v // 1000),
            "-maxrate", "%dk" % DELIVERY_MAXRATE_KBPS,
            "-bufsize", "%dk" % DELIVERY_BUFSIZE_KBPS,
            "-pix_fmt", "yuv420p", "-movflags", "+faststart"]
    args += (["-an"] if no_audio else ["-c:a", "copy"])
    return args


def decoded_bitrate(path, ffprobe=None):
    """ffprobe 实测 format.bit_rate（bps）；读不到返回 0。"""
    fp = ffprobe or os.environ.get("FXAI_FFPROBE") or "ffprobe"
    r = subprocess.run([fp, "-v", "error", "-show_entries", "format=bit_rate",
                        "-of", "default=nw=1:nk=1", str(path)],
                       capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    try:
        return int((r.stdout or "").strip().splitlines()[0])
    except (ValueError, IndexError, AttributeError):
        return 0


def assert_delivery_bitrate(path, ffprobe=None, tol=BITRATE_TOLERANCE):
    """验收门：实测总比特率 ≤ 上限 1800 kbps 即放行，低于上限一律合规。

    用户口径 2026-12-12：只判上限 1800；编码目标 1600。
    低于 1800 的成片（含 CRF 画质档产物）直接放行。
    """
    kbps = decoded_bitrate(path, ffprobe) / 1000.0
    hi = DELIVERY_MAX_TOTAL_KBPS * (1 + tol)
    if kbps > hi:
        raise RuntimeError(
            "交付码率验收未过：%s 实测 %.0f kbps，超过上限 %.0f kbps（1800 以内均合规）"
            % (path, kbps, hi))
    return kbps


def encode_delivery_2pass(src, dst, vf=None, ffmpeg=None, ffprobe=None,
                          cwd=None, audio_copy=True, audio_bps=None,
                          loglevel="warning", verify=True,
                          extra_inputs=None, filter_complex=None):
    """最终成片两遍定码率编码（偏差最小），完成后自动跑码率验收。

    vf 需要烧字幕时传 "subtitles=filename=字幕.ass"；cwd 必须是字幕所在目录。
    需要叠画面角标（多路输入）时改用 filter_complex：
        extra_inputs=["-loop","1","-i",png],
        filter_complex="[0:v]subtitles=...[vs];[vs][1:v]overlay=W-w-24:H-h-24[v]"
    filter_complex 必须只产出视频标签 [v]，音轨由本函数用 `-map 0:a?` 带上。
    """
    ff = ffmpeg or os.environ.get("FXAI_FFMPEG") or "ffmpeg"
    if ffprobe is None and os.path.isabs(ff):
        _cand = os.path.join(os.path.dirname(ff),
                             "ffprobe.exe" if os.name == "nt" else "ffprobe")
        if os.path.isfile(_cand):
            ffprobe = _cand
    a = DELIVERY_AUDIO_BPS if audio_copy else (audio_bps or 192000)
    v = delivery_video_bps(a)
    passlog = os.path.join(tempfile.gettempdir(),
                           "fxai_delivery_2pass_%d" % os.getpid())
    base = [ff, "-y", "-hide_banner", "-loglevel", loglevel, "-i", str(src)]
    if extra_inputs:
        base += list(extra_inputs)
    if filter_complex:
        base += ["-filter_complex", filter_complex, "-map", "[v]"]
    elif vf:
        base += ["-vf", vf]
    base += ["-c:v", "libx264", "-preset", "medium", "-b:v", str(v),
             "-passlogfile", passlog]

    p1 = subprocess.run(base + ["-pass", "1", "-an", "-f", "null", "-"],
                        cwd=cwd, capture_output=True, text=True,
                        encoding="utf-8", errors="replace")
    if p1.returncode != 0:
        raise RuntimeError("交付编码 pass1 失败：\n" + (p1.stderr or "")[-1200:])
    tail = ["-pass", "2", "-pix_fmt", "yuv420p", "-movflags", "+faststart"]
    if filter_complex:
        tail += ["-map", "0:a?"]        # filter_complex 只出 [v]，音轨按原样带过来
    tail += (["-c:a", "copy"] if audio_copy
             else ["-c:a", "aac", "-b:a", "%dk" % (a // 1000)])
    p2 = subprocess.run(base + tail + [str(dst)], cwd=cwd,
                        capture_output=True, text=True,
                        encoding="utf-8", errors="replace")
    if p2.returncode != 0:
        raise RuntimeError("交付编码 pass2 失败：\n" + (p2.stderr or "")[-1200:])
    if verify:
        assert_delivery_bitrate(dst, ffprobe)
    return dst
