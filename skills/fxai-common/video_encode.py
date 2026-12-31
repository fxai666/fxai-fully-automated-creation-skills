# -*- coding: utf-8 -*-
"""交付视频编码统一出口（跨技能共用，零第三方依赖）。

规格唯一来源：fxai-standard/scripts/load_std_spec.py 12
码率数值只在本模块定义；产线只调函数，不得各自写 -b:v / -crf / -cq。

用户口径 2026-12-30：按画面**短边**分档（流畅 / 标清 / 高清 / 超清 / 2K / 4K），
每档给「码率区间 下限–上限 + 推荐目标」，码率获取表 BITRATE_TABLE 是数值唯一出处；
推荐目标取实测画质拐点（再往上 SSIM 收益递减），默认按目标编码省体积；
验收只判「实测总码率 ≤ 本片短边所属档位上限」，低于区间下沿仅提示不拦截、不重制。
未传尺寸的旧调用沿用 1600 / 1800 保守口径（LEGACY_*），传了尺寸就按档位走。
"""
import os
import subprocess
import tempfile
import time

# ---------- 码率获取表（短边 = min(宽, 高)，数值唯一出处） ----------
# (档位名, 短边下界(不含), 短边上界(含；None=无上限), 区间下限 kbps, 推荐目标 kbps, 上限 kbps, 典型规格)
BITRATE_TABLE = (
    ("流畅", 0, 480, 600, 900, 1200, "360p 级（360×640）"),
    ("标清", 480, 700, 900, 1200, 1800, "480p 级（480×854 / 540×960）"),
    ("高清", 700, 800, 1400, 1800, 2600, "720p 级（704×1280 / 768×1280 / 720×1280）"),
    ("超清", 800, 1080, 1800, 2400, 3200, "1080p 级（1080×1920）"),
    ("2K", 1080, 1600, 3200, 4200, 5600, "2K 级（1408×2560 / 1440×2560 / 1536×2560）"),
    ("4K", 1600, None, 8000, 9000, 12000, "4K 级（2160×3840）"),
)

# 未给尺寸时的保守口径（兼容旧调用）：仍是 1600 目标 / 1800 上限
DELIVERY_MAX_TOTAL_KBPS = 1800      # 未给尺寸时的上限兜底（判据唯一出处见 BITRATE_TABLE）
DELIVERY_TARGET_TOTAL_KBPS = 1600   # 未给尺寸时的编码目标
DELIVERY_TOTAL_KBPS = 1800          # 兼容别名＝上限兜底，供既有产线与静态契约引用
DELIVERY_AUDIO_BPS = 191678         # 源音轨 AAC 192k 的实测值；-c:a copy 时用
DELIVERY_MAXRATE_KBPS = 1800        # 未给尺寸时单遍 ABR 的 VBV 峰值
DELIVERY_BUFSIZE_KBPS = 3200        # 未给尺寸时单遍 ABR 的 VBV 缓冲
BITRATE_TOLERANCE = 0.0             # 上限判据不使用容差；保留参数位兼容旧调用
MIN_APPLY_SECONDS = 30.0            # 短于此长度的片段/对比片不受交付码率约束


def short_side(width, height):
    """画面短边（像素）：竖屏取宽、横屏取高。"""
    return min(int(width), int(height))


def tier_for_short(short):
    """按短边返回档位 (档位名, 上限kbps, 推荐目标kbps, 典型规格)。"""
    s = int(short)
    for name, lo, hi, _floor, target, cap, note in BITRATE_TABLE:
        if s > lo and (hi is None or s <= hi):
            return name, cap, target, note
    # 短边 ≤0 的异常输入按最小档处理
    name, _lo, _hi, _floor, target, cap, note = BITRATE_TABLE[0]
    return name, cap, target, note


def tier_row(short):
    """按短边返回整行 (档位名, 短边下界, 短边上界, 下限, 推荐目标, 上限, 典型规格)。"""
    s = int(short)
    for row in BITRATE_TABLE:
        name, lo, hi, floor, target, cap, note = row
        if s > lo and (hi is None or s <= hi):
            return row
    return BITRATE_TABLE[0]


def bitrate_range(width, height):
    """按分辨率返回码率区间：{tier, floor_kbps, target_kbps, max_kbps}。"""
    name, _lo, _hi, floor, target, cap, _note = tier_row(short_side(width, height))
    return {"tier": name, "floor_kbps": floor, "target_kbps": target, "max_kbps": cap}


def tier_for(width, height):
    """按宽高返回档位 (档位名, 上限kbps, 目标kbps, 典型规格)。"""
    return tier_for_short(short_side(width, height))


def _dims_kbps(width, height):
    """给了尺寸走档位；没给尺寸走 1600/1800 兜底。返回 (上限, 目标, 档位名)。"""
    if width and height:
        name, cap, target, _note = tier_for(width, height)
        return cap, target, name
    return DELIVERY_MAX_TOTAL_KBPS, DELIVERY_TARGET_TOTAL_KBPS, ""


def probe_size(path, ffprobe=None):
    """ffprobe 读视频宽高，返回 (w, h)；读不到返回 (0, 0)。"""
    fp = ffprobe or os.environ.get("FXAI_FFPROBE") or "ffprobe"
    r = subprocess.run([fp, "-v", "error", "-select_streams", "v:0",
                        "-show_entries", "stream=width,height",
                        "-of", "default=nw=1:nk=1", str(path)],
                       capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    nums = []
    for line in (r.stdout or "").splitlines():
        line = line.strip()
        if line.isdigit():
            nums.append(int(line))
        if len(nums) >= 2:
            break
    if len(nums) >= 2 and nums[0] > 0 and nums[1] > 0:
        return nums[0], nums[1]
    return 0, 0


def tier_for_path(path, ffprobe=None):
    """按成片自身实测分辨率返回 (档位名, 上限kbps, 目标kbps, 宽, 高)；读不到尺寸回退兜底档。"""
    w, h = probe_size(path, ffprobe)
    if w and h:
        name, cap, target, _note = tier_for(w, h)
        return name, cap, target, w, h
    return "", DELIVERY_MAX_TOTAL_KBPS, DELIVERY_TARGET_TOTAL_KBPS, 0, 0


def delivery_video_bps(audio_bps=DELIVERY_AUDIO_BPS, width=None, height=None):
    """返回视频目标码率（bps）：编码目标码率减去音轨码率。"""
    _cap, target, _name = _dims_kbps(width, height)
    total = target * 1000
    if not 0 < audio_bps < total:
        raise ValueError("音轨码率必须落在 0 与 %d bps 之间，收到 %r"
                         % (total, audio_bps))
    return total - audio_bps


def delivery_venc(audio_copy=True, audio_bps=None, preset="medium", extra=None,
                  width=None, height=None):
    """最终成片单遍编码参数列表（不含输入/输出路径）。

    直接替换产线里原有的 -crf / -cq 参数段；输出后调 assert_delivery_bitrate() 验收。
    给了 width/height 就按短边档位取目标与封顶；不给沿用 1600/1800 保守口径。
    """
    a = DELIVERY_AUDIO_BPS if audio_copy else (audio_bps or 192000)
    v = delivery_video_bps(a, width, height)
    cap, _target, _name = _dims_kbps(width, height)
    args = ["-c:v", "libx264", "-preset", preset,
            "-b:v", "%dk" % (v // 1000),
            "-maxrate", "%dk" % cap,
            "-bufsize", "%dk" % (cap * 2),
            "-pix_fmt", "yuv420p", "-movflags", "+faststart"]
    args += (["-c:a", "copy"] if audio_copy
             else ["-c:a", "aac", "-b:a", "%dk" % (a // 1000)])
    if extra:
        args += list(extra)
    return args


def delivery_video_venc(preset="medium", no_audio=False, width=None, height=None):
    """交付档纯视频编码参数（无音轨素材，如纯画面母版）。

    视频码率取档位目标中的视频份额（目标 - 192k），封顶同档位上限；
    母版全链路固定交付码率，后续 copy 环节继承，避免中间产物体积膨胀。
    无音轨素材传 no_audio=True 加 -an，避免空音频编码。
    """
    v = delivery_video_bps(width=width, height=height)
    cap, _target, _name = _dims_kbps(width, height)
    args = ["-c:v", "libx264", "-preset", preset,
            "-b:v", "%dk" % (v // 1000),
            "-maxrate", "%dk" % cap,
            "-bufsize", "%dk" % (cap * 2),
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


def check_file(path, ffprobe=None, tol=BITRATE_TOLERANCE):
    """单文件码率体检：返回档位、实测、区间、上限、是否合规的完整字典。"""
    name, cap, target, w, h = tier_for_path(path, ffprobe)
    kbps = decoded_bitrate(path, ffprobe) / 1000.0
    hi = cap * (1 + tol)
    floor = tier_row(short_side(w, h))[3] if (w and h) else 0
    return {
        "path": str(path),
        "width": w, "height": h,
        "short_side": short_side(w, h) if (w and h) else 0,
        "tier": name, "tier_floor_kbps": floor, "tier_target_kbps": target, "tier_max_kbps": cap,
        "kbps": kbps, "limit_kbps": hi, "ok": bool(kbps <= hi),
        "over_kbps": max(0.0, kbps - hi),
        "below_floor": bool(floor and kbps < floor),
    }


def assert_delivery_bitrate(path, ffprobe=None, tol=BITRATE_TOLERANCE):
    """验收门：实测总比特率 ≤ 本片短边所属档位上限即放行，低于上限一律合规。

    用户口径 2026-12-30：只判上界，上限按短边分档（见 BITRATE_TABLE）；
    读不到尺寸时按 1800 kbps 兜底。
    """
    info = check_file(path, ffprobe, tol)
    if not info["ok"]:
        if info["tier"]:
            raise RuntimeError(
                "交付码率验收未过：%s 实测 %.0f kbps，超过「%s」档上限 %d kbps"
                "（%dx%d，短边 %dpx）"
                % (path, info["kbps"], info["tier"], info["tier_max_kbps"],
                   info["width"], info["height"], info["short_side"]))
        raise RuntimeError(
            "交付码率验收未过：%s 实测 %.0f kbps，超过上限 %.0f kbps（尺寸读取失败，按 1800 兜底）"
            % (path, info["kbps"], info["limit_kbps"]))
    return info["kbps"]


def encode_delivery_2pass(src, dst, vf=None, ffmpeg=None, ffprobe=None,
                          cwd=None, audio_copy=True, audio_bps=None,
                          loglevel="warning", verify=True,
                          extra_inputs=None, filter_complex=None,
                          width=None, height=None):
    """最终成片两遍定码率编码（偏差最小），完成后自动跑码率验收。

    未传 width/height 时自动 ffprobe 源片尺寸取档位（上限/目标随短边变）。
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
    if not (width and height):
        pw, ph = probe_size(src, ffprobe)
        if pw and ph:
            width, height = pw, ph
    a = DELIVERY_AUDIO_BPS if audio_copy else (audio_bps or 192000)
    v = delivery_video_bps(a, width, height)
    cap, _target, _name = _dims_kbps(width, height)
    passlog = os.path.join(tempfile.gettempdir(),
                           "fxai_delivery_2pass_%d_%d" % (os.getpid(), int(time.time() * 1000)))
    base = [ff, "-y", "-hide_banner", "-loglevel", loglevel, "-i", str(src)]
    if extra_inputs:
        base += list(extra_inputs)
    if filter_complex:
        base += ["-filter_complex", filter_complex, "-map", "[v]"]
    elif vf:
        base += ["-vf", vf]
    base += ["-c:v", "libx264", "-preset", "medium", "-b:v", str(v),
             "-maxrate", "%dk" % cap, "-bufsize", "%dk" % (cap * 2),
             "-passlogfile", passlog, "-fps_mode", "passthrough"]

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
    for _ext in ("", "-0.log", "-0.log.mbtree"):
        try:
            os.remove(passlog + _ext)
        except OSError:
            pass
    if verify:
        assert_delivery_bitrate(dst, ffprobe)
    return dst
