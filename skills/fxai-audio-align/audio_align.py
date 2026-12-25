# -*- coding: utf-8 -*-
"""音频字幕对齐（公共技能唯一入口）：输入音频 + 歌词 → 带时间轴字幕。

职责（仅此一件事）：人声分离 → whisper 时间轴 → 按字对齐 → 字幕落盘
    → 字幕.srt / 字幕.ass / 歌词时间轴.json / 歌词.md（可选 _music_ref.json）。

统一算法真相源（本技能内，不重写）：
    按字对齐 = gen_lyric_subtitle.align_chars_monotonic（fxai-lyric-subtitle）
    人声分离 = fxai-vocal-separate；转写 = fxai-whisper-transcribe（均走服务接口）
本入口不生成音乐、不生成角色/场景/道具/视频、不碰分镜/封面/成片。

两种用法：
  ① MV/剧情MV 任务链模式（保留 H3 分段时间轴，读项目上下文）：
     python audio_align.py --song=<歌名>
  ② 通用模式（口播/短剧/任意场景，只要 音频 + 歌词文本 + 输出目录）：
     python audio_align.py --audio <音频.wav> --lyrics <歌词.txt> --out-dir <目录> \
         [--width 1280 --height 720] [--audio-type music|vocal] [--translations <json>]

--audio-type：music=原音乐（先提取人声再对齐，默认）；vocal=纯人声（如数字口播，跳过提取直接对齐）。
人声提取归在本环节；--no-vocal-sep 为旧别名，等价 --audio-type vocal。
"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_STD = os.path.dirname(_HERE)
for _p in (_HERE, os.path.join(_STD, "fxai-common"),
           os.path.join(_STD, "fxai-workflow"),
           os.path.join(_STD, "fxai-vocal-separate"),
           os.path.join(_STD, "fxai-lyric-subtitle", "scripts"),
           os.path.join(_STD, "fxai-whisper-transcribe"),
           os.path.join(_STD, "fxai-singing-mv")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import json
import wave
import hashlib

import lyrics_align
import subtitle_gate as _sg
import bilingual_guard as _bi

H3_FPS = 24
_SEG_SEC_DEFAULT = 10


def audio_fingerprint(path):
    """音频内容指纹（md5 + 时长 + 大小）。

    🔴 根因修复（2026-12-17）：音乐一旦重新生成，字句时间必须全部重对齐。
    旧逻辑只看「分段数一致」就复用歌词轴，音乐重生成后时长常常没变
    （如 142.23s），旧字句时间配上新音乐 → 字幕整体错位。
    指纹绑定后：音乐字节一变，指纹就变，复用分支必然失效，强制重出。
    """
    if not path or not os.path.isfile(path):
        return ""
    h = hashlib.md5()
    try:
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
    except OSError:
        return ""
    dur = audio_duration(path)
    size = os.path.getsize(path)
    return "%s|%s|%d" % (h.hexdigest(), round(dur, 3) if dur is not None else "na", size)


def h3_align_down(frames):
    frames = int(frames)
    if frames < 5:
        return 5
    return 17 * ((frames - 5) // 17) + 5


def h3_segments(duration, avg_seg=_SEG_SEC_DEFAULT, fps=H3_FPS):
    try:
        duration = float(duration or 0)
    except (TypeError, ValueError):
        return [], []
    if duration <= 0:
        return [], []
    total_frames = round(duration * fps)
    frames_per_seg = h3_align_down(round(avg_seg * fps)) if avg_seg else 226
    if frames_per_seg <= 0:
        return [], []
    num_full = total_frames // frames_per_seg
    tail = total_frames - num_full * frames_per_seg
    min_thr = int((5.0 if avg_seg and avg_seg > 10.0 else 3.0) * fps)
    if 0 < tail < min_thr and num_full > 0:
        num_full -= 1
        tail += frames_per_seg
    frames = [frames_per_seg] * num_full
    if tail > 0:
        frames.append(tail)
    secs = [round(f / float(fps), 5) for f in frames]
    bounds, cur = [], 0.0
    for s in secs:
        bounds.append((round(cur, 2), round(cur + s, 2)))
        cur += s
    return secs, bounds


def audio_duration(wav_path):
    try:
        with wave.open(wav_path, "rb") as w:
            return w.getnframes() / float(w.getframerate())
    except Exception:
        return None


def step(msg):
    print("\n========== %s ==========" % msg, flush=True)


def _vocal_for_align(audio_rel, song_dir, audio=None):
    """取对齐用纯人声：音轨一旦重生成，旧人声必须失效重分离。

    🔴 根因修复：旧逻辑只要 人声.wav 存在就无条件复用。音乐重生成后
    （时长/字节都变），旧人声被复用到新音乐上，whisper 转出旧歌词 →
    对齐整体错位。现在给去噪人声绑定「当前音乐的音频指纹」，指纹不符
    即强制重新分离，绝不拿旧音轨的人声配新音乐。
    """
    dn = os.path.join(song_dir, "人声.wav")
    fp_path = os.path.join(song_dir, "_人声_fp.json")
    src = audio or os.path.join(song_dir, "音乐.wav")
    cur_fp = audio_fingerprint(src)
    if os.path.isfile(dn):
        old_fp = ""
        try:
            old_fp = (json.load(open(fp_path, encoding="utf-8")) or {}).get("audio_fingerprint", "")
        except Exception:
            pass
        if cur_fp and old_fp == cur_fp:
            print("[vocal] 复用已有去噪人声（音频指纹一致）：%s" % dn)
            return dn
        print("[vocal] 音频指纹变化（旧=%s / 新=%s），旧人声作废，强制重新分离"
              % (old_fp[:16] or "无", cur_fp[:16] or "无"), flush=True)
        # 删掉旧人声（含原始分离 _人声.wav），否则 separate_vocals 内部会因文件存在跳过分离
        for stale in (os.path.join(song_dir, "_人声.wav"), dn):
            try:
                if os.path.isfile(stale):
                    os.remove(stale)
            except OSError:
                pass
    try:
        import importlib
        m = importlib.import_module("separate_vocals")
    except Exception as e:
        print("[vocal] 跳过人声分离（未装 fxai-vocal-separate 技能）：%s" % e)
        return None
    try:
        r = m.separate_vocals(audio_rel, song_dir,
                              vocal_name="_人声.wav", denoise_name="人声.wav")
    except Exception as e:
        print("[vocal] 人声分离失败，回退用原音频对齐：%s" % e)
        return None
    p = r.get("denoised") or r.get("vocal")
    if p and os.path.isfile(p):
        json.dump({"audio_fingerprint": cur_fp}, open(fp_path, "w", encoding="utf-8"),
                  ensure_ascii=False, indent=2)
        print("[vocal] 歌词识别改用：%s（已绑定音频指纹）" % p)
        return p
    return None


def _sync_lyrics_with_items(lyrics_text, items):
    out = [ln for ln in (lyrics_text or "").splitlines()]
    for it in items or []:
        if "repeat" not in str(it.get("_src") or ""):
            continue
        lyric = it.get("lyric") or it.get("text") or ""
        if not lyric or lyric in out:
            continue
        pos = None
        for j in range(int(it.get("index") or 0) - 2, -1, -1):
            if j >= len(items):
                continue
            prev = items[j].get("lyric") or items[j].get("text") or ""
            if prev and prev in out:
                pos = out.index(prev) + 1
                break
        if pos is None:
            out.append(lyric)
        else:
            out.insert(pos, lyric)
    return "\n".join(out)


def align(audio, lyrics, out_dir, song_name="", video_size=(1280, 768),
          aud_rel=None, duration=None, seg_seconds=_SEG_SEC_DEFAULT,
          do_vocal_sep=True, translations=None, main_script="", segments=True,
          allow_mixed=False, allow_sub_fail=False, regen_subtitle=False,
          audio_type="music"):
    """通用对齐核心：音频 + 歌词 → 字幕 + 时间轴。两种模式共用这一段。

    audio_type: music=原音乐（先提人声再对齐）；vocal=输入本身即纯人声（跳过提取直接对齐）。
    """
    if audio_type not in ("music", "vocal"):
        raise SystemExit("audio_type 仅支持 music 或 vocal，收到：%s" % audio_type)
    if audio_type == "vocal":
        do_vocal_sep = False
    os.makedirs(out_dir, exist_ok=True)
    song_dur = float(duration or 0) or (audio_duration(audio) or 0)

    if segments:
        seg_secs, seg_bounds = h3_segments(song_dur, seg_seconds)
        seg = len(seg_secs) if seg_secs else max(1, int(
            __import__("math").ceil(song_dur / seg_seconds)))
        print("[segments] 音频≈%.2fs → 分段 %d 段" % (song_dur, seg))
    else:
        seg_bounds, seg = [], 0

    align_audio = audio
    if do_vocal_sep and lyrics_align._G.get("vocal_separation", True):
        step("人声分离 + 神经网络去噪（为歌词识别准备纯净人声）")
        align_audio = _vocal_for_align(aud_rel or audio, out_dir, audio=audio) or audio
    if (do_vocal_sep and lyrics_align._G.get("vocal_separation", True)
            and align_audio == audio and not allow_mixed):
        raise RuntimeError(
            "[字幕门禁] 人声未分离：歌词识别将回退到原混音，准确率不可用。"
            "装好 fxai-vocal-separate，或通用模式传 --no-vocal-sep；"
            "确需用混音跑一遍加 --allow-mixed-audio。")

    sub_ass = os.path.join(out_dir, "字幕.ass")
    tl_path = os.path.join(out_dir, "歌词时间轴.json")
    # 🔴 根因修复：复用前必须校验歌词轴绑定的音频指纹 == 当前音频指纹。
    # 旧逻辑只比分段数，音乐重生成后时长常不变，旧字句时间被当新轴复用 → 字幕错位。
    cur_fp = audio_fingerprint(audio)
    tl = None if regen_subtitle else lyrics_align.load_timeline(tl_path)
    fp_ok = bool(tl and tl.get("audio_fingerprint") and
                 tl.get("audio_fingerprint") == cur_fp)
    can_reuse = (segments and tl and tl.get("segments") and
                 len(tl["segments"]) == seg and os.path.isfile(sub_ass) and fp_ok)
    if tl and not fp_ok and not regen_subtitle:
        print("[对齐] 音频指纹变化或歌词轴未绑定指纹（旧=%s / 新=%s）→ 强制重出字句时间，"
              "禁止旧时间配新音乐" % (tl.get("audio_fingerprint") or "无", cur_fp),
              flush=True)
    if can_reuse:
        seg_info = tl["segments"]
        for s in seg_info:
            s["lyrics"] = [dict(x, lyric=x.get("text", "")) for x in s.get("lyrics", [])]
        lyric_items = tl.get("lyric_lines") or []
        step("复用已有对齐（字幕.ass + 歌词时间轴.json，音频指纹一致）")
        if translations:
            try:
                _bi.verify_ass(sub_ass)
            except RuntimeError:
                items = [dict(x, lyric=x.get("text", x.get("lyric", "")))
                         for x in lyric_items]
                lyrics_align.write_subtitles(
                    items, out_dir, out_name="字幕", video_size=video_size,
                    translations=translations, main_script=main_script)
    else:
        step("歌词精确对齐（whisper 时间轴 → 与歌词强制对齐）")
        trs0 = os.path.join(out_dir, "_transcript.txt")
        lyric_items = lyrics_align.run_align(
            align_audio, lyrics, out_dir, out_name="字幕",
            transcript=trs0 if os.path.isfile(trs0) else None,
            video_size=video_size, translations=translations,
            main_script=main_script)
        trs = os.path.join(out_dir, "_transcript.txt")
        vsj = os.path.join(out_dir, "_vocal_spans.json")
        vocal_spans = None
        if os.path.isfile(vsj):
            try:
                vocal_spans = [tuple(x) for x in json.load(open(vsj, encoding="utf-8"))]
            except Exception:
                vocal_spans = None
        if vocal_spans is None and os.path.isfile(trs):
            raw = lyrics_align.parse_transcript(trs)
            lyr_lines = [it.get("lyric") or it.get("text") or "" for it in lyric_items]
            keep, drop = lyrics_align.filter_vocal_segments(raw, lyr_lines, duration=song_dur)
            vocal_spans = [(a, b) for a, b, _ in keep]
            print("[align] whisper 原始 %d 段 → 人声 %d 段（剔除幻觉 %d）" % (
                len(raw), len(keep), len(drop)))
        if segments:
            seg_info = lyrics_align.classify_segments(
                seg_bounds, lyric_items, vocal_spans=vocal_spans)
            vw = os.path.join(out_dir, "人声.wav")
            if os.path.isfile(vw):
                seg_info, vad_rep = lyrics_align.cross_validate_segments_with_vad(
                    seg_info, vw, auto_fix=True)
                for line in vad_rep:
                    print("[VAD] " + line)
        else:
            seg_info = []
        lyrics_align.write_timeline(tl_path, song_name, song_dur,
                                    seg_bounds, lyric_items, seg_info)
        # 🔴 绑定音频指纹：字句时间是与「这一份音频」一起算出来的。
        # 下次若音乐被重生成，指纹必然不同，复用分支自动失效强制重出。
        if vocal_spans:
            try:
                t = json.load(open(tl_path, encoding="utf-8"))
                t["vocal_spans"] = [list(x) for x in vocal_spans]
                t["audio_fingerprint"] = cur_fp
                json.dump(t, open(tl_path, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
            except Exception:
                pass
        else:
            try:
                t = json.load(open(tl_path, encoding="utf-8"))
                t["audio_fingerprint"] = cur_fp
                json.dump(t, open(tl_path, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
            except Exception:
                pass
    lyrics = _sync_lyrics_with_items(lyrics, lyric_items)

    try:
        wv = None
        for f in ("_transcript_s1.md", "_transcript_s2.md", "_transcript_s3.md",
                  "_transcript.md", "_transcript.txt"):
            p = os.path.join(out_dir, f)
            if os.path.isfile(p):
                wv = lyrics_align.parse_transcript(p)
                break
        is_vocal = True if audio_type == "vocal" else (align_audio != audio)
        rep = _sg.evaluate(lyric_items, lyrics, duration=song_dur,
                           transcript_words=wv, audio_is_vocal=is_vocal,
                           ass_path=sub_ass)
        _sg.dump(rep, os.path.join(out_dir, "_字幕核定.json"))
        print(rep["report"])
        _sg.assert_pass(rep, allow=allow_sub_fail, where="字幕对齐核定")
    except RuntimeError:
        raise
    except Exception as e:
        print("[warn] 字幕核定执行异常（已跳过）：%s" % e)

    vocals = [s for s in seg_info if s.get("vocal")]
    print("[align] 字幕 %d 句｜分段 %d 段：演唱 %d 段 / 器乐 %d 段" % (
        len(lyric_items), len(seg_info), len(vocals), len(seg_info) - len(vocals)))

    ly_md = os.path.join(out_dir, "歌词.md")
    buf = ["# 《%s》歌词" % song_name, "",
           "- **时长**：%.2fs" % song_dur,
           "- **说明**：时间轴见 `歌词时间轴.json`，字幕见 `字幕.srt` / `字幕.ass`。",
           "", "## 歌词全文", "", "```", (lyrics or "").strip(), "```", ""]
    if lyric_items:
        buf += ["## 时间轴", "", "| # | 起 | 止 | 歌词 |", "|---|----|----|------|"]
        for i, it in enumerate(lyric_items, 1):
            buf.append("| %d | %.2fs | %.2fs | %s |" % (
                i, it.get("start", 0.0), it.get("end", 0.0),
                it.get("lyric") or it.get("text") or ""))
        buf.append("")
    open(ly_md, "w", encoding="utf-8", newline="\n").write("\n".join(buf))
    print("[lyrics] 已写出歌词档：%s" % ly_md)

    print("\n[STOP] 音频字幕对齐完成：字幕.ass / 歌词时间轴.json / 歌词.md 已落盘。")
    return {"lyric_items": len(lyric_items), "segments": len(seg_info)}


def run_song(song=None):
    """MV/剧情MV 任务链模式：读项目上下文，保留 H3 分段时间轴。"""
    from pipeline_ctx import load_ctx
    from render_tools import fi
    ctx = load_ctx(song=song, require_scenes=False)
    song_name = ctx["song"]
    song_dir = ctx["song_dir"]
    spec = ctx["spec"]
    cfg = ctx["cfg"]
    lyrics = spec["lyrics"]
    trans = spec.get("lyric_translations") or []
    main_script = spec.get("main_script") or ""
    mv_w = cfg["defaults"]["mv_width"]
    mv_h = cfg["defaults"]["mv_height"]
    video_size = (1280, 768) if int(mv_w) > int(mv_h) else (768, 1280)

    ref_path = os.path.join(song_dir, "_music_ref.json")
    try:
        ref = json.load(open(ref_path, encoding="utf-8"))
    except Exception:
        raise RuntimeError("未找到 _music_ref.json，请先跑 gen_music.py 生成音乐")
    music = ref.get("local") or os.path.join(song_dir, "音乐.wav")
    aud_rel = ref.get("aud_rel")
    song_dur = float(ref.get("duration") or 0) or (audio_duration(music) or 0)

    audio_type = _arg(list(sys.argv[1:]), "audio-type", "music")
    r = align(music, lyrics, song_dir, song_name=song_name, video_size=video_size,
              aud_rel=aud_rel, duration=song_dur,
              seg_seconds=cfg["defaults"].get("audio_segment_seconds", _SEG_SEC_DEFAULT),
              translations=trans, main_script=main_script,
              allow_mixed=("--allow-mixed-audio" in sys.argv),
              allow_sub_fail=("--allow-sub-fail" in sys.argv),
              regen_subtitle=("--regen-subtitle" in sys.argv),
              audio_type=audio_type)

    ly_md = fi.path(song_dir, "歌词.md", writing=True)
    if not os.path.isfile(ly_md):
        os.makedirs(os.path.dirname(ly_md), exist_ok=True)
        os.replace(os.path.join(song_dir, "歌词.md"), ly_md)
    return r


def _arg(argv, name, default=None):
    for i, a in enumerate(argv):
        if a == "--" + name and i + 1 < len(argv):
            return argv[i + 1]
        if a.startswith("--" + name + "="):
            return a.split("=", 1)[1]
    return default


def main():
    args = sys.argv[1:]
    song = _arg(args, "song")
    if song:
        run_song(song)
        return
    audio = _arg(args, "audio")
    lyrics_file = _arg(args, "lyrics")
    out_dir = _arg(args, "out-dir")
    if not (audio and lyrics_file and out_dir):
        raise SystemExit(
            "用法：audio_align.py --song=<歌名>  或  "
            "audio_align.py --audio <wav> --lyrics <歌词.txt> --out-dir <目录>")
    lyrics = open(lyrics_file, encoding="utf-8").read()
    w = int(_arg(args, "width", "1280"))
    h = int(_arg(args, "height", "720"))
    trans_raw = _arg(args, "translations")
    trans = json.load(open(trans_raw, encoding="utf-8")) if trans_raw else []
    audio_type = _arg(args, "audio-type", "music")
    if "--no-vocal-sep" in args:          # 旧别名：等价纯人声输入
        audio_type = "vocal"
    align(audio, lyrics, out_dir, song_name=os.path.splitext(os.path.basename(audio))[0],
          video_size=(w, h), duration=audio_duration(audio),
          do_vocal_sep=("--no-vocal-sep" not in args), translations=trans,
          segments=("--no-segments" not in args),
          allow_mixed=("--allow-mixed-audio" in args),
          allow_sub_fail=("--allow-sub-fail" in args),
          audio_type=audio_type)


if __name__ == "__main__":
    main()
