# -*- coding: utf-8 -*-
"""视频后期处理：工具箱 + 模板。无字幕母版 + SRT -> 成片（普通版 / 上线版）。

两个模板（**都带「铺片头封面」这一步**，2026-12-01 用户定：封面从短剧产线整段迁到这里）：
  normal     普通字幕成片（**默认**）：不超分、不改分辨率/帧率，烧字幕 + AI 角标
             -> 铺片头封面(10 帧) -> 交付编码 -> 隐式 AIGC 标识。产物名 成片_<宽>x<高>_普通版.mp4。
  compliance 上线合规处理（**显式**）：RelayVSR 2× 超分 -> Lanczos 缩回目标分辨率
             -> 指定 fps -> 烧字幕 + AI 角标 -> 铺片头封面(10 帧) -> 交付编码（≤2000kbps）
             -> 隐式 AIGC 标识。产物名 成片_<宽>x<高>_<fps>fps_上线版.mp4。

🔴 封面顺序（2026-12-01）：必须在**烧完字幕之后、交付编码之前**拼进成片 ——
   封面段与正片同一次编码，封面也一起进 ≤2000kbps 交付编码，全片只编一遍。
   字幕滤镜挂在 concat **之前**的正片分支（不平移），拼上封面后整体后移、自动对齐。
   封面段用 25Hz 次声正弦垫音（禁 anullsrc，平台会判空音频块），末尾淡出。
   封面图来源与提示词判据见 scripts/cover.py；封面不只能铺片头，同一张图就是平台投稿封面。

默认走 normal；只有明确要提交平台才用 --template compliance。手动单独调用，不挂常规产线。

公共件（只调不复写）：
  fxai-video-upscale/scripts/video_upscale.py   2× 超分（10 秒平均分段 / 末段不合并，仅 compliance）
  fxai-lyric-subtitle/scripts/srt2ass.py        SRT -> ASS（字号走 subtitle_style 固定档）
  fxai-common/video_encode.py                   交付编码 + 码率验收
  fxai-common/aigc_mark.py                      隐式标识 embed/verify

用法：
  python post_process.py 母版.mp4 --srt 字幕.srt --out 成片_704x1280_普通版.mp4
  python post_process.py 母版.mp4 --srt 字幕.srt --out 成片_1080x1920_30fps_上线版.mp4 \
      --template compliance --name 项目名
  python post_process.py 母版.mp4 --srt 字幕.srt --dry-run   # 只打印计划
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile

_SKILLS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for _d in ("fxai-common", "fxai-workflow",
           os.path.join("fxai-video-upscale", "scripts")):
    _p = os.path.join(_SKILLS, _d)
    if _p not in sys.path:
        sys.path.insert(0, _p)

import video_encode as _venc
import aigc_mark as _mark
import global_config as _gc
import comfy_client as _C
import video_upscale as _up   # 只借 probe_size/probe_fps/probe_dur，提交用自带工作流
import cover as _cover        # 本技能内的封面模块（定图；拼片头在本文件第 3 步）
import subtitle_style as _st  # 字幕样式唯一真相源：默认配色 = DEFAULT_STYLE（薄荷青），不在本文件另写一套

_SRT2ASS = os.path.join(_SKILLS, "fxai-lyric-subtitle", "scripts", "srt2ass.py")
_WF_STD10 = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        "relayvsr_std10.json")
SEG_SECONDS = 10.0   # 10 秒平均分段（实测最快且接缝连续）；目标模型=标准 / 末段合并=0 写在 relayvsr_std10.json
DEFAULT_TEMPLATE = "normal"
TEMPLATES = {
    "normal": "普通字幕成片",
    "普通字幕成片": "普通字幕成片",
    "compliance": "上线合规处理",
    "上线合规处理": "上线合规处理",
}
TEMPLATE_KINDS = {
    "普通字幕成片": "normal",
    "上线合规处理": "compliance",
}


def _resolve_bin(name):
    """ffmpeg/ffprobe：全局配置/env 真实文件 > 软件安装目录 > PATH。

    ffmpeg 额外要求带 libass 的 subtitles 滤镜（烧字幕用）；逐个候选探测，
    命中带该滤镜的第一个才返回——避开 PATH 上不带 libass 的 ffmpeg。
    """
    is_ff = name.startswith("ffmpeg")
    env_key = "FFMPEG_PATH" if is_ff else "FFPROBE_PATH"
    cfg_key = "ffmpeg_path" if is_ff else "ffprobe_path"
    cands = []
    env = os.environ.get(env_key)
    if env and os.path.isfile(env):
        cands.append(env)
    try:
        cfg = _gc.load()
        p = cfg.get(cfg_key)
        if p and os.path.isfile(p):
            cands.append(p)
        sid = cfg.get("software_install_dir") or ""
        if sid:
            for nm in (name, name + ".exe" if os.name == "nt" else name):
                cands.append(os.path.join(sid, "ffmpeg", nm))
    except Exception:
        pass
    cands.append(name)  # PATH 兜底
    for c in cands:
        if not c or (c != name and not os.path.isfile(c)):
            continue
        if not is_ff or _has_subtitles_filter(c):
            return c
    raise RuntimeError("找不到带 libass(subtitles 滤镜) 的 ffmpeg；"
                       "请在 fxai_global.json 配 ffmpeg_path 或设 FFMPEG_PATH")


def _has_subtitles_filter(bin_path):
    try:
        r = subprocess.run([bin_path, "-hide_banner", "-filters"],
                           capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=15)
        return bool(re.search(r"\bsubtitles\b", r.stdout or ""))
    except Exception:
        return False


def _probe(path, entries):
    r = subprocess.run([_resolve_bin("ffprobe"), "-v", "error",
                        "-show_entries", entries, "-of", "json", str(path)],
                       capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    try:
        return json.loads(r.stdout)
    except Exception:
        return {}


def _video_wh(path):
    for s in _probe(path, "stream=width,height").get("streams", []):
        if s.get("width") and s.get("height"):
            return int(s["width"]), int(s["height"])
    return 0, 0


def _has_audio(path):
    return any(s.get("codec_type") == "audio"
               for s in _probe(path, "stream=codec_type").get("streams", []))


def _probe_fps(path):
    """源帧率取整（封面段按帧定义，fps 必须准）。读不到返回 0。"""
    for s in _probe(path, "stream=r_frame_rate").get("streams", []):
        fr = s.get("r_frame_rate")
        if not fr:
            continue
        try:
            n, d = (fr.split("/") + ["1"])[:2]
            return int(round(float(n) / float(d or 1)))
        except Exception:
            continue
    return 0


def _audio_fmt(path):
    """源音轨采样率/声道/布局；无音轨给 48000/mono。封面垫音必须与正片同格式才能 concat。"""
    rate, ch = "48000", "1"
    for s in _probe(path, "stream=sample_rate,channels").get("streams", []):
        r0, c0 = s.get("sample_rate"), s.get("channels")
        if r0:
            rate = "48000" if str(r0) not in ("44100", "48000") else str(r0)
        if c0:
            ch = "2" if int(c0) == 2 else "1"
    return rate, ch, ("stereo" if ch == "2" else "mono")


def _frames(path):
    """视频帧数；读不到返回 0。"""
    d = _probe(path, "stream=nb_frames")
    for s in d.get("streams", []):
        v = s.get("nb_frames")
        if v and str(v).isdigit():
            return int(v)
    return 0


def _cover_audio_max_db(path, seconds):
    """封面段（前 seconds 秒）音量峰值；判「垫音近乎无声」用。取不到返回 None。"""
    r = subprocess.run([_resolve_bin("ffmpeg"), "-hide_banner", "-nostats",
                        "-t", "%.3f" % seconds, "-i", str(path),
                        "-af", "volumedetect", "-f", "null", "-"],
                       capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    m = re.search(r"max_volume:\s*(-?[\d.]+)\s*dB", r.stderr or "")
    return float(m.group(1)) if m else None



def _write_mark_png(text, out_png, font_size=26):
    """右下角 AI 角标 PNG（圆角深底白字）；用带 PIL 的公共解释器起子进程生成。"""
    code = (
        "from PIL import Image, ImageDraw, ImageFont\n"
        "import sys\n"
        "text,out,fs,fd=sys.argv[1],sys.argv[2],int(sys.argv[3]),sys.argv[4]\n"
        "font=ImageFont.truetype(fd+'/msyh.ttc',fs)\n"
        "p=ImageDraw.Draw(Image.new('RGBA',(1,1)))\n"
        "bb=p.textbbox((0,0),text,font=font)\n"
        "w,h=bb[2]-bb[0]+44,int(fs*2.15)\n"
        "img=Image.new('RGBA',(w,h),(0,0,0,0))\n"
        "d=ImageDraw.Draw(img)\n"
        "d.rounded_rectangle((0,0,w-1,h-1),radius=12,fill=(12,14,20,175))\n"
        "d.text((w/2,h/2),text,font=font,fill=(255,255,255,255),anchor='mm')\n"
        "img.save(out)\n"
    )
    r = subprocess.run([_gc.python_exe(), "-c", code, text, out_png,
                        str(font_size), _gc.font_dir().replace("\\", "/")],
                       capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if r.returncode or not os.path.isfile(out_png):
        raise RuntimeError("AI 角标 PNG 生成失败：%s" % (r.stderr or "")[-600:])
    return out_png


def _srt_to_ass(srt, width, height, out_ass, style=None):
    style = style or _st.DEFAULT_STYLE
    r = subprocess.run([sys.executable, "-B", _SRT2ASS, srt, out_ass,
                        "--size", "%dx%d" % (width, height), "--style", style],
                       capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if r.returncode:
        raise RuntimeError("SRT->ASS 失败：%s" % (r.stderr or "")[-800:])
    return out_ass


def _ffescape(path):
    """滤镜参数里的路径转义（Windows 盘符冒号 + 反斜杠）。"""
    return re.sub(r"([:])", r"\\:", path.replace("\\", "/"))


def _run(cmd, cwd=None):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if r.returncode:
        raise RuntimeError("ffmpeg 失败：%s" % (r.stderr or "")[-1500:])


def post_process(video, srt, out, width=None, height=None, fps=None,
                 name="", style=None, mark=True, dry_run=False,
                 timeout=14400, template=DEFAULT_TEMPLATE,
                 cover=None, cover_auto=True, cover_frames=None, cover_dir=None,
                 no_cover=False):
    """返回成片绝对路径；dry_run 只打印计划返回空串。

    cover       : 现成封面图路径（给了就用，跳过生图）
    cover_auto  : 集目录有 COVER_PROMPT 时是否现场生图
    cover_frames: 片头封面帧数（默认 10，按帧定义不按秒）
    cover_dir   : 封面提示词/已有图的集目录，默认取母版所在目录
    no_cover    : 整步跳过封面（内部看片、临时比对时用）
    """
    tpl_name = TEMPLATES.get(template)
    if not tpl_name:
        raise RuntimeError("未实现的后期模板：%s（当前可用：normal 普通字幕成片 / compliance 上线合规处理）" % template)
    kind = TEMPLATE_KINDS[tpl_name]
    video = os.path.abspath(video)
    srt = os.path.abspath(srt)
    out = os.path.abspath(out)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    src_w, src_h = _video_wh(video)
    if not (src_w and src_h):
        raise RuntimeError("读不到源片尺寸：%s" % video)
    if not os.path.isfile(srt):
        raise RuntimeError("字幕 SRT 不存在：%s" % srt)

    scale = 2  # RelayVSR 固定 2×（仅 compliance）
    if kind == "normal":
        if width is not None and (width, height) != (src_w, src_h):
            print("[视频后期处理/%s] 普通模板不改分辨率：按源片 %dx%d 处理（忽略 --width/--height）" %
                  (tpl_name, src_w, src_h), flush=True)
        width, height = src_w, src_h
    else:
        width = width or 1080
        height = height or 1920
        fps = fps or 30
        if width > src_w * scale or height > src_h * scale:
            raise RuntimeError(
                "目标 %dx%d 超过 2× 超分上限（源 %dx%d ×2 = %dx%d）；"
                "降低目标分辨率或换更高倍率链路" %
                (width, height, src_w, src_h, src_w * scale, src_h * scale))

    # 封面：母版所在目录（集目录）就是提示词与已有图的落点
    cover_frames = int(cover_frames or _cover.COVER_FRAMES)
    ep_dir = os.path.abspath(cover_dir or os.path.dirname(video))
    cover_png = None
    if no_cover:
        cover_note = "关闭（--no-cover）"
    elif dry_run:
        cover_note = _cover.describe(cover, ep_dir, frames=cover_frames)
    else:
        cover_png = _cover.resolve(cover, ep_dir, auto=cover_auto,
                                  size=_cover.COVER_SIZE, reuse=True)
        cover_note = ("铺 %d 帧：%s" % (cover_frames, os.path.basename(cover_png))
                      if cover_png else "⚠ 未定到封面图，本次跳过")

    plan = {
        "模板": tpl_name,
        "输入母版": video, "字幕SRT": srt,
        "源尺寸": "%dx%d" % (src_w, src_h),
        "超分": ("RelayVSR 2x，10 秒平均分段 / 末段不合并 → %dx%d" %
                 (src_w * scale, src_h * scale)) if kind == "compliance" else "不做（普通模板保持原画质）",
        "缩回": ("Lanczos → %dx%d" % (width, height)) if kind == "compliance"
                else "不做（保持源 %dx%d）" % (src_w, src_h),
        "帧率": ("%d fps（重复帧，等同剪辑软件导出）" % fps) if kind == "compliance"
                else "保持源帧率（不改动）",
        "烧字幕": "%d 号字重烧" % (48 if min(width, height) >= 960 else 32),
        "封面": cover_note,
        "角标": "右下角「%s」常驻" % _mark.load_author() if mark else "关闭",
        "编码": "交付编码 ≤%d kbps" % _venc.DELIVERY_MAX_TOTAL_KBPS,
        "标识": "隐式 AIGC Label=1，回读校验",
        "输出": out,
    }
    print("[视频后期处理/%s] 工序计划：" % tpl_name)
    print(json.dumps(plan, ensure_ascii=False, indent=2), flush=True)
    if dry_run:
        return ""

    ffmpeg = _resolve_bin("ffmpeg")
    tmp = tempfile.mkdtemp(prefix="fxai_post_")

    # 1) 超分（仅 compliance；normal 直接用源片）
    if kind == "compliance":
        print("[视频后期处理/%s] ① RelayVSR 2× 超分（10 秒平均分段 / 末段不合并）…" % tpl_name, flush=True)
        up = _submit_upscale(video, tmp, timeout=timeout)
        up_w, up_h = _video_wh(up)
        print("[视频后期处理/%s] 超分产物 %dx%d：%s" % (tpl_name, up_w, up_h, up), flush=True)
    else:
        print("[视频后期处理/%s] ① 保持源片 %dx%d / 原帧率，不超分…" %
              (tpl_name, src_w, src_h), flush=True)
        up = video

    # 2) SRT -> ASS（PlayRes 用目标分辨率，字号走固定档）
    ass = _srt_to_ass(srt, width, height, os.path.join(tmp, "sub.ass"), style)

    # 3) 缩回/帧率（仅 compliance）+ 烧字幕 + 角标 + 铺片头封面，一次编码成型
    if kind == "compliance":
        main_v = "scale=%d:%d:flags=lanczos,fps=%d,subtitles=filename=sub.ass" % (
            width, height, fps)
        step2 = "缩回 %dx%d / %dfps / 烧字幕 / 角标" % (width, height, fps)
    else:
        main_v = "subtitles=filename=sub.ass"
        step2 = "烧字幕 / 角标（尺寸帧率不动）"
    if cover_png:
        step2 += " / 铺封面 %d 帧" % cover_frames

    tgt_fps = int(fps) if kind == "compliance" else (_probe_fps(up) or 24)
    has_audio = _has_audio(up)
    a_rate, a_ch, a_layout = _audio_fmt(up)
    cover_sec = (cover_frames / float(tgt_fps)) if cover_png else 0.0
    cover_audio = bool(cover_png) and has_audio

    # 输入编号：0=正片；封面/角标/垫音按需追加
    inputs = ["-i", up]
    nidx, ci, mi, si = 1, None, None, None
    if cover_png:
        # -loop 1 + 冗余 -t，真正卡帧数靠 trim=end_frame（只给 -t 会出 9/11 帧）
        inputs += ["-loop", "1", "-framerate", str(tgt_fps),
                   "-t", "%.4f" % (cover_sec + 0.2), "-i", cover_png]
        ci, nidx = nidx, nidx + 1
    if mark:
        png = _write_mark_png(_mark.load_author(), os.path.join(tmp, "mark.png"))
        inputs += ["-loop", "1", "-i", png]
        mi, nidx = nidx, nidx + 1
    if cover_audio:
        inputs += ["-f", "lavfi", "-t", "%.4f" % (cover_sec + 0.2),
                   "-i", "sine=frequency=25:sample_rate=%s" % a_rate]
        si, nidx = nidx, nidx + 1

    # 滤镜图：字幕挂正片分支（不平移），拼封面后整体后移、自动对齐；角标放 concat 之后
    parts = ["[0:v]%s,setsar=1,format=yuv420p[vm]" % main_v]
    vbase = "vm"
    if cover_png:
        fit = ("scale=%d:%d:force_original_aspect_ratio=decrease,"
               "pad=%d:%d:(ow-iw)/2:(oh-ih)/2" % (width, height, width, height))
        parts.append("[%d:v]%s,setsar=1,fps=%d,trim=end_frame=%d,setpts=PTS-STARTPTS,"
                     "format=yuv420p[vc]" % (ci, fit, tgt_fps, cover_frames))
        parts.append("[vc][vm]concat=n=2:v=1:a=0[vcat]")
        vbase = "vcat"
    if mark:
        parts.append("[%s][%d:v]overlay=W-w-24:H-h-24:shortest=1[v]" % (vbase, mi))
    else:
        parts.append("[%s]null[v]" % vbase)
    if cover_audio:
        # 封面段垫 25Hz 次声正弦（禁 anullsrc：全零采样被判空音频块，音画错位），末尾淡出
        parts.append("[%d:a]volume=-56.0dB,aformat=sample_fmts=fltp:sample_rates=%s:"
                     "channel_layouts=%s,atrim=end=%.4f,asetpts=PTS-STARTPTS,"
                     "afade=t=out:st=%.3f:d=0.06[a0]"
                     % (si, a_rate, a_layout, cover_sec, max(0.0, cover_sec - 0.06)))
        parts.append("[0:a]aformat=sample_fmts=fltp:sample_rates=%s:channel_layouts=%s,"
                     "asetpts=PTS-STARTPTS[a1]" % (a_rate, a_layout))
        parts.append("[a0][a1]concat=n=2:v=0:a=1[a]")
    elif has_audio:
        parts.append("[0:a]anull[a]")

    cmd = [ffmpeg, "-y", "-hide_banner", "-loglevel", "error"] + inputs + [
        "-filter_complex", ";".join(parts), "-map", "[v]"]
    if has_audio:
        cmd += ["-map", "[a]", "-c:a", "aac", "-b:a", "192k"]
    else:
        cmd += ["-an"]
    if cover_png and not has_audio:
        print("[视频后期处理/%s] ⚠ 母版无音轨：封面段只拼画面，成片保持无音轨" % tpl_name,
              flush=True)
    print("[视频后期处理/%s] ② %s…" % (tpl_name, step2), flush=True)
    cmd += ["-c:v", "libx264", "-crf", "17", "-preset", "medium",
            "-pix_fmt", "yuv420p", "-movflags", "+faststart",
            os.path.join(tmp, "stage.mp4")]
    _run(cmd, cwd=tmp)

    # 4) 交付编码（≤2000kbps）+ 隐式标识
    print("[视频后期处理/%s] ③ 交付编码（≤%d kbps）+ 隐式标识…" %
          (tpl_name, _venc.DELIVERY_MAX_TOTAL_KBPS), flush=True)
    stage = os.path.join(tmp, "stage.mp4")
    _venc.encode_delivery_2pass(stage, out, ffmpeg=ffmpeg, audio_copy=False)
    _mark.embed(out, name or os.path.splitext(os.path.basename(out))[0])

    # 验收
    ow, oh = _video_wh(out)
    kbps = _venc.assert_delivery_bitrate(out)
    _mark.verify(out)
    d = _probe(out, "stream=r_frame_rate,nb_frames:format=duration")
    frames = next((s.get("nb_frames") for s in d.get("streams", [])
                   if s.get("nb_frames")), "?")
    fps_s = next((s.get("r_frame_rate") for s in d.get("streams", [])
                  if s.get("r_frame_rate")), "?")
    print("[视频后期处理/%s] 完成：%s" % (tpl_name, out), flush=True)
    print("[视频后期处理/%s] 验收：%dx%d / %s fps / %s 帧 / %.0f kbps / 标识 PASS%s" %
          (tpl_name, ow, oh, fps_s, frames, kbps,
           (" / 封面 %d 帧" % cover_frames) if cover_png else ""), flush=True)
    if (ow, oh) != (width, height):
        raise RuntimeError("成片尺寸不符：期望 %dx%d，实测 %dx%d" %
                           (width, height, ow, oh))
    if cover_png:
        # 帧数：成片 = 正片 + 封面段（多一帧少一帧都是浮点取整出错）
        base_n, got_n = _frames(up), _frames(out)
        if base_n and got_n and got_n != base_n + cover_frames:
            raise RuntimeError("封面段帧数不符：正片 %d + 封面 %d ≠ 实测 %d"
                               % (base_n, cover_frames, got_n))
        # 垫音：封面段应近乎无声（次声正弦，实测约 -73dB；>-40dB 说明混进正片或音量过大）
        if cover_audio:
            db = _cover_audio_max_db(out, cover_sec * 0.8)
            if db is not None and db > -40:
                raise RuntimeError("封面段垫音过响（%.1f dB > -40 dB），应近乎无声" % db)
    return out


def _submit_upscale(video, out_dir, timeout=14400):
    """提交 2× 超分（自带 10 秒平均分段 / 末段不合并 工作流），返回本地成片绝对路径。"""
    pw, ph = _up.probe_size(video)
    if not (pw and ph):
        pw, ph = 960, 544
    params = {
        "fxai_videoinput": video,
        "fxai_outputdir": "upscale",
        "fxai_seed": 42,
        "fxai_width": int(pw),
        "fxai_height": int(ph),
        "fxai_duration": SEG_SECONDS,
        "fxai_average_segment": True,
        "fxai_skip_initial": True,
        "fxai_include_tail": False,
        "fxai_segment_data": "[]",
        "fxai_start_index": 0,
        "fxai_end_index": -1,
        "fxai_auto_shutdown": False,
    }
    _C.prefer_local()
    _C.require_comfyui()
    base = _C.comfy_url("")
    token = _C.submit_workflow(_WF_STD10, params, tag="post-upscale",
                               kind="upscale", timeout=timeout)
    dst = os.path.join(out_dir, "mother_up2x.mp4")
    _C._download(token, dst, url=base)
    if not os.path.isfile(dst) or os.path.getsize(dst) < 4096:
        raise RuntimeError("超分成片下载不完整：%s" % dst)
    return dst


def main():
    ap = argparse.ArgumentParser(
        description="视频后期处理：默认普通字幕成片（烧字幕，不动尺寸帧率）；"
                    "--template compliance 走上线合规处理（超分+指定分辨率/帧率）")
    ap.add_argument("video", help="无字幕母版（合并片）")
    ap.add_argument("--srt", required=True, help="对齐后的字幕 SRT")
    ap.add_argument("--out", required=True, help="成片输出路径（普通版/上线版按命名规范）")
    ap.add_argument("--width", type=int, default=None,
                    help="目标宽度（仅 compliance；默认 1080）")
    ap.add_argument("--height", type=int, default=None,
                    help="目标高度（仅 compliance；默认 1920）")
    ap.add_argument("--fps", type=int, default=None,
                    help="目标帧率（仅 compliance；默认 30）")
    ap.add_argument("--name", default="", help="隐式标识的项目名")
    ap.add_argument("--style", default=None,
                    help="字幕配色预设（默认取 fxai-common/subtitle_style.py 的 DEFAULT_STYLE=%s；"
                         "可选 white/cream/mint/gold/sakura/ice）" % _st.DEFAULT_STYLE)
    ap.add_argument("--no-mark", action="store_true", help="不叠画面角标")
    ap.add_argument("--cover", default=None,
                    help="现成封面图（竖版主图，建议 1080x1920）；给了就直接铺，跳过生图")
    ap.add_argument("--cover-auto", dest="cover_auto", action="store_true",
                    default=True,
                    help="集目录有 COVER_PROMPT 时现场出图（默认开）")
    ap.add_argument("--no-cover-auto", dest="cover_auto", action="store_false",
                    help="只复用集目录已有封面图，不现场生图")
    ap.add_argument("--cover-frames", type=int, default=None,
                    help="片头封面帧数（默认 10；按帧定义，不按秒）")
    ap.add_argument("--cover-dir", default=None,
                    help="封面提示词 / 已有图所在集目录（默认取母版所在目录）")
    ap.add_argument("--no-cover", action="store_true",
                    help="跳过封面步骤（内部看片、临时比对时用）")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--timeout", type=int, default=14400)
    ap.add_argument("--template", default=DEFAULT_TEMPLATE,
                    help="后期模板：normal（普通字幕成片，默认）/ compliance（上线合规处理，显式）")
    a = ap.parse_args()
    post_process(a.video, a.srt, a.out, a.width, a.height, a.fps,
                 a.name, a.style, not a.no_mark, a.dry_run, a.timeout,
                 template=a.template,
                 cover=a.cover, cover_auto=a.cover_auto,
                 cover_frames=a.cover_frames, cover_dir=a.cover_dir,
                 no_cover=a.no_cover)


if __name__ == "__main__":
    main()
