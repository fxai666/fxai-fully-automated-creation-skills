#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""剧情式·配音节拍：逐镜抽台词、按说话角色分音色出音源、写配音时间码。

剧情式下 TTS 不是画外旁白，而是 H3 镜内口播的台词音源（<Audio 1> fully_copy）。
逐镜把该镜所有台词合成一条音源，供画面混排逐镜送 H3；每句仍单独留档进时间码。
"""
import json
import os
import re
import subprocess
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_SKILLS = os.path.dirname(os.path.dirname(_HERE))
_VOICE = os.path.join(_SKILLS, "fxai-voiceover")
sys.path.insert(0, _VOICE)
import tts_client as tc

# 逐镜说话角色 -> (音色 id, 角色名, 语气指令)
SHOT_ROLE = {
    1: ("nanzhu000", "男主", "用自然的口语语气说这句话"),
    2: ("nanzhu000", "男主", "带一点疲惫、平缓的语气说这句话"),
    3: ("nanzhu000", "男主", "干脆笃定地说这句话"),
    4: ("nvzhu000", "机器人女主", "声线平稳、机械感克制地说这句话"),
    5: ("nvzhu000", "机器人女主", "笃定、逐字清晰地说这句话"),
    6: ("nvzhu000", "小精灵女主", "轻盈明快地说这句话"),
    7: ("nvzhu000", "外星人女主", "冷静亲和地说这句话"),
    8: ("nanzhu000", "男主", "语气利落地说这句话"),
    9: ("nanzhu000", "男主", "收束笃定地说这句话"),
}
STORYBOARD = "六段式提示词.md"
VOICE_DIR = "_tmp/voice"
TIMECODE = "配音时间码.json"

_SKILLS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(_SKILLS, "fxai-standard", "scripts"))
import file_index as fi


def parse_shots(project):
    path = fi.path(project, STORYBOARD)
    text = open(path, encoding="utf-8").read()
    blocks = re.split(r"(?=^## 镜头 \d+)", text, flags=re.M)
    shots = []
    for b in blocks:
        m = re.match(r"^## 镜头 (\d+)", b)
        if not m:
            continue
        idx = int(m.group(1))
        dm = re.search(r"### 详细描述\s*```text\s*(.*?)```", b, re.S)
        det = dm.group(1).strip() if dm else ""
        lines = re.findall(r"<d>\[Chinese\](.*?)</d>", det)
        shots.append({"i": idx, "detail": det, "lines": [x.strip() for x in lines]})
    return shots


def _normalize_wav(path):
    """统一成 24kHz 单声道 16bit，避免不同批次位深/声道不一致导致拼接失败。"""
    tmp = path + ".norm.wav"
    cmd = ["ffmpeg", "-y", "-v", "error", "-i", path,
           "-ac", "1", "-ar", "24000", "-c:a", "pcm_s16le", tmp]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise RuntimeError("转码失败：%s\n%s" % (path, r.stderr[-400:]))
    os.replace(tmp, path)


def synth(text, speaker, out):
    limit = len(text) / 3.0 + 6.0
    for attempt in range(3):
        if os.path.isfile(out):
            os.remove(out)
        cmd = [sys.executable, os.path.join(_VOICE, "voice_gen.py"),
               "--text", text, "--speaker", speaker, "--out", out]
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r.returncode != 0:
            raise RuntimeError("TTS 失败：%s\n%s" % (text, (r.stderr or r.stdout)[-800:]))
        _normalize_wav(out)
        dur = tc.wav_seconds(out)
        if 0.3 <= dur <= limit:
            return out
        print("[台词] 时长异常 %.2fs > %.2fs，重合成（第%d次）：%s"
              % (dur, limit, attempt + 1, text), flush=True)
    raise RuntimeError("TTS 连续异常：%s" % text)


def _builtin_timecode(project, sound_mode):
    """内置语音：模型随画面出声，不跑外置 TTS；时间码直接取六段式 At 切点。"""
    text = open(fi.path(project, STORYBOARD), encoding="utf-8").read()
    blocks = re.split(r"(?=^##\s*场景[一二三四五六七八九十百]+（\d+(?:\.\d+)?s）$)", text, flags=re.M)
    tl_path = os.path.join(project, "时间线.json")
    spans = None
    if os.path.isfile(tl_path):
        segs = json.load(open(tl_path, encoding="utf-8")).get("segments") or []
        if segs:
            spans = [(float(s["start"]), float(s["end"])) for s in segs]
    entries, n, offset = [], 0, 0.0
    for shot_no, b in enumerate([x for x in blocks if x.startswith("## 场景")], 1):
        hm = re.match(r"^##\s*场景[一二三四五六七八九十百]+（(\d+(?:\.\d+)?)s）", b)
        dur = float(hm.group(1)) if hm else 0.0
        if spans and shot_no <= len(spans):
            offset, dur = spans[shot_no - 1][0], spans[shot_no - 1][1] - spans[shot_no - 1][0]
        dm = re.search(r"###\s*详细描述\s*\n+```text\s*\n(.*?)\n```", b, re.S)
        if dm:
            for m in re.finditer(
                r"At\s+(\d{2}):(\d{2})\.(\d{3}),\s*<Subject\s*\d+>\s*\(S\d+\)\s*说：<d>\[Chinese\](.*?)</d>。",
                dm.group(1)):
                n += 1
                start = offset + int(m.group(1)) * 60 + int(m.group(2)) + int(m.group(3)) / 1000.0
                entries.append({"i": n, "shot": shot_no, "text": m.group(4).strip(),
                                "start": round(start, 3), "end": 0.0})
        offset += dur
    if not entries:
        raise SystemExit("六段式未解析到内置台词 At 行")
    making = json.load(open(os.path.join(project, "制作.json"), encoding="utf-8")) \
        if os.path.isfile(os.path.join(project, "制作.json")) else {}
    total = (float(json.load(open(tl_path, encoding="utf-8")).get("total"))
             if spans else float(making.get("duration_target") or (entries[-1]["start"] + 2.0)))
    for i, e in enumerate(entries):
        e["end"] = round(entries[i + 1]["start"] - 0.05 if i + 1 < len(entries)
                         else total - 0.15, 3)
    data = {
        "narrative_mode": "剧情式",
        "sound_mode": sound_mode,
        "voice_route": "",
        "note": "内置语音：模型随画面出声，无外置配音轨；时间码取六段式 At 切点",
        "total": total,
        "count": len(entries),
        "entries": entries,
    }
    out = os.path.join(project, TIMECODE)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print("[配音时间码] %s（内置语音 %s，%d 句，%.2fs）" % (out, sound_mode, len(entries), total), flush=True)
    return 0


def main():
    project = sys.argv[1] if len(sys.argv) > 1 else "."
    project = os.path.abspath(project)
    mk_path = os.path.join(project, "制作.json")
    making = json.load(open(mk_path, encoding="utf-8")) if os.path.isfile(mk_path) else {}
    sound_mode = str(making.get("sound_mode") or "")
    if sound_mode in ("内置台词", "内置解说"):
        return _builtin_timecode(project, sound_mode)
    vdir = os.path.join(project, VOICE_DIR)
    os.makedirs(vdir, exist_ok=True)
    shots = parse_shots(project)
    if not shots:
        raise SystemExit("分镜里没解析到台词")
    voice_gen = os.path.join(_VOICE, "voice_gen.py")

    entries = []
    cursor = 0.4
    n = 0
    for s in shots:
        speaker, role, instruct = SHOT_ROLE.get(s["i"], ("nanzhu000", "男主", "用自然的口语语气说这句话"))
        parts = []
        for j, line in enumerate(s["lines"], 1):
            n += 1
            wav = os.path.join(vdir, "台词%02d.wav" % n)
            bad = (not os.path.isfile(wav)) or (tc.wav_seconds(wav) > len(line) / 3.0 + 6.0)
            if bad:
                synth(line, speaker, wav)
            dur = tc.wav_seconds(wav)
            entries.append({
                "i": n, "shot": s["i"], "role": role, "speaker": speaker,
                "text": line, "audio": "%s/台词%02d.wav" % (VOICE_DIR, n),
                "start": round(cursor, 3), "end": round(cursor + dur, 3),
                "duration": round(dur, 3),
            })
            parts.append(wav)
            cursor += dur
            print("[台词] 镜%d/%s %s（%.2fs）" % (s["i"], role, line, dur), flush=True)
        if parts:
            joined = os.path.join(vdir, "镜%02d台词.wav" % s["i"])
            if len(parts) == 1:
                import shutil
                shutil.copyfile(parts[0], joined)
            else:
                tc.join_wavs(parts, joined)
            print("[音源] 镜%d -> %s" % (s["i"], joined), flush=True)

    total = round(max((e["end"] for e in entries), default=0) + 0.5, 3)
    data = {
        "narrative_mode": "剧情式",
        "voice_route": "系统生成音",
        "note": "逐镜台词音源，供 H3 图生视频作 <Audio 1> 音频参考；非画外旁白",
        "total": total,
        "count": len(entries),
        "entries": entries,
    }
    out = os.path.join(project, TIMECODE)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print("[配音时间码] %s（%d 句，%.2fs）" % (out, len(entries), total), flush=True)
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
