#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""舞蹈成片「卡点音轨」环节：默认走 ACE 音乐生成出纯器乐舞曲，并写 H3 分段网格。

引擎口径（制作.json.bgm_engine / --engine）：
  - ace（默认）：调公共配乐入口 fxai-slide-video/sv_bgm.py（model=ace，纯器乐 [Instrumental]），
    Caption 用英文白名单（只写「要什么乐器」，不写否定词）；按分镜定稿时长 duration + BGM_GENERATE_PAD
    请求生成，生成后裁掉余量精确落到 duration（不足按整小节循环补足并告警），
    令牌写 制作.json.bgm_token，请求余量写 制作.json.bgm_generate_pad。
  - score_compose：回退 fxai-score-compose/scripts/score_compose.py 本地合成，同样按 duration + BGM_GENERATE_PAD 请求。
"""
import argparse
import importlib.util
import io
import json
import math
import os
import random
import shutil
import subprocess
import sys
import tempfile
import wave

HERE = os.path.dirname(os.path.abspath(__file__))
SKILLS = os.path.dirname(os.path.dirname(HERE))
SCORE = os.path.join(SKILLS, "fxai-score-compose", "scripts", "score_compose.py")
SV_BGM = os.path.join(SKILLS, "fxai-slide-video", "sv_bgm.py")
ED_PATH = os.path.join(SKILLS, "fxai-story-mv", "scripts", "engine_duration.py")
DEFAULT_ENGINE = "ace"
BGM_GENERATE_PAD = 5.0

# ---------- ACE 纯器乐 Caption（英文白名单：只写「要什么乐器」，不写否定词） ----------
STYLE_CAPTIONS = {
    "Disco": (
        "Classic 1970s disco dance instrumental, {bpm} BPM, 4/4 time, four-on-the-floor punchy kick drum, "
        "crisp closed hi-hats and snappy claps on beats two and four, bouncy syncopated bass line, "
        "bright lush string section, warm brass stabs, sparkling electric piano chords, "
        "rhythmic hand percussion, celebratory dancefloor groove, clean vibrant mix"
    ),
    "Big Room": (
        "High-energy electro house and festival techno dance instrumental, {bpm} BPM, 4/4 time, "
        "punchy 808 kick drum, distorted growling synth bass, metallic clangs and industrial percussion, "
        "tight snare rolls, sharp handclaps, fast arpeggiated sawtooth synth lead, "
        "bright supersaw chord drops, compact rhythmic stabs locked to every downbeat, driving risers, "
        "relentless club groove, powerful dance-floor energy, clean punchy mix"
    ),
    "House": (
        "Upbeat four-on-the-floor house dance instrumental, {bpm} BPM, 4/4 time, tight kick drum, "
        "offbeat bass groove, crisp hi-hats, snappy claps, bright piano and synth stabs, "
        "warm chord pads, smooth build-ups, clean club mix, dancefloor energy"
    ),
    "Light House": (
        "Light uplifting house dance instrumental, {bpm} BPM, 4/4 time, soft punchy kick, "
        "bouncy offbeat bass, bright plucked synths, crisp hi-hats, light claps, "
        "airy chord pads, smooth build-ups, clean bright mix, sunny dancefloor energy"
    ),
    "Tech House": (
        "Tight tech house dance instrumental, {bpm} BPM, 4/4 time, rolling kick drum, "
        "groovy sub bass, crisp percussion loops, shuffled hi-hats, rhythmic vocal-free synth stabs, "
        "hypnotic chord groove, clean club mix, steady dancefloor drive"
    ),
    "Progressive House": (
        "Driving progressive house dance instrumental, {bpm} BPM, 4/4 time, punchy kick drum, "
        "rolling bass line, wide layered supersaw chords, bright arpeggios, crisp hi-hats, "
        "big emotional build-ups, soaring festival drop, clean punchy mix"
    ),
    "K-Pop": (
        "Sharp K-pop dance track instrumental, {bpm} BPM, 4/4 time, punchy kick and snare, "
        "tight handclaps, bouncy synth bass, bright plucked synth hooks, crisp hi-hats, "
        "glossy pop chords, dramatic drops, tight modern mix, stage performance energy"
    ),
    "Hip-Hop": (
        "Groovy hip-hop dance beat instrumental, {bpm} BPM, 4/4 time, heavy boom-bap kick, "
        "snappy snare, swinging hi-hats, deep sub bass, funky guitar riff, brass stabs, "
        "crisp vinyl texture, head-nod groove, punchy mix"
    ),
    "Trap": (
        "Hard trap dance beat instrumental, {bpm} BPM, 4/4 time, booming 808 sub bass, "
        "rolling hi-hat rolls, sharp snare claps, dark synth bells, fast arpeggios, "
        "dramatic risers, tight punchy mix"
    ),
    "Future Bass": (
        "Bright future bass dance instrumental, {bpm} BPM, 4/4 time, punchy kick drum, "
        "layered supersaw chords, wobbling bass, sparkling arpeggios, chopped synth leads, "
        "snappy snares, energetic festival drop, clean wide mix"
    ),
}

# 中文舞种 → 英文风格词（用于通用舞蹈模板）
DANCE_STYLE_EN = {
    "华尔兹": "elegant waltz",
    "探戈": "dramatic tango",
    "维也纳华尔兹": "fast Viennese waltz",
    "慢狐步": "smooth slow foxtrot",
    "快步": "lively quickstep",
    "桑巴": "festive samba",
    "恰恰恰": "playful cha-cha",
    "伦巴": "romantic rumba",
    "斗牛": "dramatic paso doble",
    "牛仔": "energetic jive",
    "爵士": "sassy jazz",
    "Breaking": "powerful breaking",
    "Popping": "crisp popping",
    "Locking": "playful locking",
    "Krump": "explosive krump",
    "Waacking": "glamorous waacking",
    "Voguing": "sharp voguing",
    "中国古典舞": "Chinese classical",
    "傣族舞": "Dai ethnic dance",
    "藏族舞": "Tibetan ethnic dance",
    "蒙古族舞": "Mongolian ethnic dance",
    "朝鲜族舞": "Korean ethnic dance",
    "胶州秧歌": "Jiaozhou yangge folk",
    "维吾尔族舞": "Uyghur ethnic dance",
    "现代舞": "expressive contemporary",
    "芭蕾": "graceful ballet",
}


def build_caption(style, bpm):
    """按舞种/曲风生成 ACE 英文白名单 Caption（只列要什么乐器，不写否定词）。"""
    key = str(style or "").strip()
    for name, tpl in STYLE_CAPTIONS.items():
        if key.lower() == name.lower():
            return tpl.format(bpm="%g" % bpm)
    en = DANCE_STYLE_EN.get(key) or (key if key.isascii() and key else "contemporary")
    meter = "3/4" if "华尔兹" in key else "4/4"
    return (
        "High-energy %s dance instrumental, %s BPM, %s time, punchy kick drum, "
        "crisp snare and handclaps, groovy bass line, bright synth chords, "
        "tight rhythmic stabs, driving percussion, clean dynamic mix, dancefloor energy"
        % (en, "%g" % bpm, meter)
    )


def _load_sv_bgm():
    if not os.path.isfile(SV_BGM):
        raise FileNotFoundError("缺公共配乐入口 fxai-slide-video/sv_bgm.py：%s" % SV_BGM)
    spec = importlib.util.spec_from_file_location("sv_bgm", SV_BGM)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _peak_dbfs(raw, sw):
    """PCM16 峰值 dBFS（array 取极值，不依赖 numpy）。"""
    if sw != 2:
        return None
    import array
    a = array.array("h")
    a.frombytes(raw[: len(raw) // 2 * 2])
    if sys.byteorder == "big":
        a.byteswap()
    if not len(a):
        return None
    peak = max(max(a), -min(a))
    if peak <= 0:
        return -120.0
    return round(20.0 * math.log10(peak / 32768.0), 2)


def _fit_wav(src, dst, duration, bpm):
    """把 ACE 源 WAV 精确落到 duration：长则裁、短则按整小节循环补足。返回实测信息。"""
    try:
        with wave.open(src, "rb") as w:
            sr, ch, sw = w.getframerate(), w.getnchannels(), w.getsampwidth()
            n = w.getnframes()
            raw = w.readframes(n)
        framesize = ch * sw
        src_secs = round(n / float(sr), 3)
        target = int(round(duration * sr))
        looped = False
        if n >= target:
            out = raw[:target * framesize]
        else:
            bar = 4.0 * 60.0 / max(bpm, 1e-6)
            bar_frames = max(1, int(round(bar * sr)))
            unit = (n // bar_frames) * bar_frames
            buf = bytearray(raw[:unit * framesize] if unit > 0 else raw)
            while len(buf) < target * framesize:
                buf.extend(bytes(buf))
            out = bytes(buf[:target * framesize])
            looped = True
        with wave.open(dst, "wb") as w:
            w.setnchannels(ch)
            w.setsampwidth(sw)
            w.setframerate(sr)
            w.writeframes(out)
        return {"源时长": src_secs, "时长": round(target / float(sr), 3),
                "采样率": sr, "声道": ch, "循环补足": looped,
                "峰值dBFS": _peak_dbfs(out, sw)}
    except wave.Error:
        # 非 PCM 源：交给 ffmpeg 精确裁剪
        cmd = ["ffmpeg", "-y", "-v", "error", "-i", src, "-t", "%.3f" % duration,
               "-c:a", "pcm_s16le", dst]
        subprocess.check_call(cmd)
        with wave.open(dst, "rb") as w:
            sr, ch, sw = w.getframerate(), w.getnchannels(), w.getsampwidth()
            n = w.getnframes()
        return {"源时长": None, "时长": round(n / float(sr), 3), "采样率": sr,
                "声道": ch, "循环补足": False, "峰值dBFS": None}


def run_ace(project, dur, bpm, caption):
    """ACE 纯器乐舞曲：请求 duration + BGM_GENERATE_PAD，下载后裁掉多余部分落到 duration。"""
    sv = _load_sv_bgm()
    wav = os.path.join(project, "dance_bgm.wav")
    want = max(15, min(int(math.ceil(dur + BGM_GENERATE_PAD)), 600))
    tmpdir = tempfile.mkdtemp(prefix="dance_ace_")
    try:
        r = sv.gen_bgm(tmpdir, duration=want, style=caption, model="ace",
                       name="dance_bgm_ace", timeout=3600)
        if float(r.get("duration") or 0) + 0.3 < dur + BGM_GENERATE_PAD and want < 600:
            want2 = max(want + 4, min(int(math.ceil(dur * 1.2)) + 8, 600))
            print("[卡点音轨] ACE 生成 %.2fs 短于请求 %ds，按 %ds 上限重试一次…"
                  % (float(r.get("duration") or 0), want, want2), flush=True)
            r = sv.gen_bgm(tmpdir, duration=want2, style=caption, model="ace",
                           name="dance_bgm_ace2", timeout=3600,
                           seed=random.randint(1, 2 ** 31 - 1))
            want = want2
        fit = _fit_wav(r["wav"], wav, dur, bpm)
        if fit["循环补足"]:
            print("[卡点音轨][warn] ACE 生成 %.2fs 短于画面 %.3fs + 余量 %.1fs，已按整小节循环补足"
                  % (fit["源时长"] or 0, dur, BGM_GENERATE_PAD), flush=True)
        return {"fit": fit, "remote": r.get("remote") or "", "requested": want}
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def _update_spec_ace(project, style, bpm, dur, caption, remote, fit, requested, old_spec):
    """生成基础配乐规格（score_compose --spec-only）后补 ACE 字段，落 配乐规格.json。"""
    base = [sys.executable, SCORE, project, "--scene", "舞蹈成片", "--style", style,
            "--bpm", "%g" % bpm, "--duration", "%g" % dur, "--out", "dance_bgm.wav",
            "--spec-only"]
    if subprocess.call(base):
        raise RuntimeError("配乐规格生成失败：%s" % " ".join(base))
    sp = os.path.join(project, "配乐规格.json")
    with io.open(sp, encoding="utf-8") as f:
        spec = json.load(f)
    if old_spec.get("配器分层") and "ACE" in str(old_spec.get("工具") or ""):
        spec["配器分层"] = old_spec["配器分层"]
    spec["Caption"] = caption
    spec["Lyrics"] = "[Instrumental]"
    spec["工具"] = "ACE 音乐生成（music-ace-api.json，model=ace，纯器乐）"
    spec["令牌"] = remote
    spec["音频文件"] = "dance_bgm.wav"
    spec["时长"] = round(dur, 4)
    spec["生成请求秒"] = requested
    spec["生成余量秒"] = BGM_GENERATE_PAD
    spec["采样率"] = fit["采样率"]
    spec["声道"] = fit["声道"]
    spec["无人声"] = True
    spec["实测"] = {"时长": fit["源时长"], "采样率": fit["采样率"], "声道": fit["声道"]}
    if fit.get("峰值dBFS") is not None:
        spec["实测"]["峰值dBFS"] = fit["峰值dBFS"]
    if fit.get("循环补足"):
        spec["循环补足"] = True
    with io.open(sp, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(spec, ensure_ascii=False, sort_keys=True, indent=2) + "\n")


def main():
    ap = argparse.ArgumentParser(description="舞蹈成片卡点音轨（默认 ACE 音乐生成，可回退 score_compose）")
    ap.add_argument("project")
    ap.add_argument("--engine", default="", choices=["", "ace", "score_compose"],
                    help="配乐引擎：缺省读 制作.json.bgm_engine，再缺省 ace")
    ap.add_argument("--caption", default="", help="ACE 英文白名单 Caption（缺省复用 配乐规格.json 或按曲风模板）")
    ap.add_argument("--force", action="store_true", help="dance_bgm.wav 已存在时也重新生成")
    a = ap.parse_args()
    p = os.path.abspath(a.project)
    mp = os.path.join(p, "制作.json")
    with io.open(mp, encoding="utf-8") as f:
        d = json.load(f)
    bpm = float(d.get("bpm") or 120)
    dur = float(d.get("duration") or 22.5)
    generate_pad = max(float(d.get("bgm_generate_pad") or BGM_GENERATE_PAD), BGM_GENERATE_PAD)
    want = max(15, min(int(math.ceil(dur + generate_pad)), 600))
    style = str(d.get("style") or "House")
    engine = (a.engine or str(d.get("bgm_engine") or DEFAULT_ENGINE)).strip().lower()
    if engine not in ("ace", "score_compose"):
        raise SystemExit("未知配乐引擎：%s（可选 ace / score_compose）" % engine)

    wav = os.path.join(p, "dance_bgm.wav")
    reused = False
    if os.path.isfile(wav) and not a.force:
        with wave.open(wav, "rb") as w:
            real = w.getnframes() / float(w.getframerate())
        if abs(real - dur) <= 0.2 and float(d.get("bgm_generate_pad") or 0) + 1e-6 >= BGM_GENERATE_PAD:
            reused = True
            print("[卡点音轨] 已存在 dance_bgm.wav（%.3fs）且画面时长对齐、生成余量 %.1fs，复用（--force 可重出）"
                  % (real, generate_pad))
    if not reused:
        if engine == "ace":
            sp = os.path.join(p, "配乐规格.json")
            old_spec = {}
            if os.path.isfile(sp):
                with io.open(sp, encoding="utf-8") as f:
                    old_spec = json.load(f)
            caption = (a.caption or str(d.get("bgm_caption") or "")).strip()
            if not caption and old_spec.get("Caption") and str(old_spec.get("曲风") or "") == style:
                caption = str(old_spec["Caption"])
            if not caption:
                caption = build_caption(style, bpm)
            r = run_ace(p, dur, bpm, caption)
            _update_spec_ace(p, style, bpm, dur, caption, r["remote"], r["fit"], r["requested"], old_spec)
            d["bgm_engine"] = "ace"
            d["bgm_token"] = r["remote"]
            d["bgm_caption"] = caption
            print("[卡点音轨] ACE 音乐生成完成：源 %s（请求 %ds）→ 裁到 %.3fs（%s，%dHz/%dch），令牌 %s"
                  % ("%.2fs" % r["fit"]["源时长"] if r["fit"]["源时长"] else "未知",
                     r["requested"], dur, "循环补足" if r["fit"]["循环补足"] else "直接裁剪",
                     r["fit"]["采样率"], r["fit"]["声道"], r["remote"]))
        else:
            cmd = [sys.executable, SCORE, p, "--scene", "舞蹈成片", "--style", style,
                   "--bpm", "%g" % bpm, "--duration", "%g" % want, "--out", "dance_bgm.wav"]
            rc = subprocess.call(cmd)
            if rc:
                return rc
            d["bgm_engine"] = "score_compose"
            wav2 = os.path.join(p, "dance_bgm.wav")
            with wave.open(wav2, "rb") as w:
                raw_wav = wav2 + ".raw"
                shutil.move(wav2, raw_wav)
            _fit_wav(raw_wav, wav2, dur, bpm)
            os.remove(raw_wav)
    else:
        engine = str(d.get("bgm_engine") or engine)
        if engine == "ace" and (not d.get("bgm_token") or not d.get("bgm_caption")):
            sp = os.path.join(p, "配乐规格.json")
            if os.path.isfile(sp):
                with io.open(sp, encoding="utf-8") as f:
                    spec = json.load(f)
                if spec.get("令牌") and not d.get("bgm_token"):
                    d["bgm_token"] = spec["令牌"]
                if spec.get("Caption") and not d.get("bgm_caption"):
                    d["bgm_caption"] = spec["Caption"]

    ed_spec = importlib.util.spec_from_file_location("engine_duration", ED_PATH)
    ed = importlib.util.module_from_spec(ed_spec)
    ed_spec.loader.exec_module(ed)
    avg_seg = float(d.get("avg_seg") or 3.75)
    unit = ed.align_seconds("MiniMax H3", avg_seg)
    n = max(1, int(round(dur / unit)))
    secs = [unit] * n
    ok, errs, _vinfo = ed.validate("MiniMax H3", secs, dur)
    if not ok:
        raise ValueError("分镜时长未按 H3 17k+5 对齐：" + "；".join(errs))
    bounds, cur = [], 0.0
    for s in secs:
        bounds.append([round(cur, 5), round(cur + s, 5)])
        cur += s
    d["segments"] = secs
    d["beat_grid"] = bounds
    d["bgm_duration"] = round(dur, 4)
    d["bgm_generate_pad"] = generate_pad
    if not d.get("bgm_engine"):
        d["bgm_engine"] = engine
    with io.open(mp, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(d, ensure_ascii=False, sort_keys=True, indent=2) + "\n")
    print("卡点音轨环节完成：配乐引擎 %s，分镜时长计算 engine_duration.py，%g BPM，画面/配乐 %.3fs，生成请求多 %.1fs 后裁掉余量，%d 段（17k+5 对齐）"
          % (d["bgm_engine"], bpm, dur, generate_pad, len(secs)))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
