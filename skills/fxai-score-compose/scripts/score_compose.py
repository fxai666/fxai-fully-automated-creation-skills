#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""按场景参数生成配乐规格与纯器乐音轨（单点公共工具）。"""
from __future__ import print_function
import argparse
import hashlib
import io
import json
import math
import os
import random
import struct
import sys
import wave

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import score_data as D  # noqa: E402

SR = 44100
SCENES = {
    "舞蹈成片": {"alias": "舞曲配乐 齐舞 广场舞 卡点舞 女团舞 跳舞", "style": "Big Room", "bpm": 128,
             "meter": 4, "volume": 0.88, "ending": "齐停＋混响尾",
             "structure": [("Intro", 0.125), ("Solo2", 0.125), ("Duo1", 0.125), ("Duo2", 0.125),
                           ("Group1", 0.125), ("Group2", 0.125), ("Build", 0.125), ("Final", 0.125)],
             "layers": ["重四拍底鼓", "十六分踩镲", "反拍拍手", "切分低频贝斯", "和弦stab", "过门fill", "爬升riser"]},
    "广告片": {"alias": "产品演示 广告配乐 卖点演示", "style": "Light House", "bpm": 112,
             "meter": 4, "volume": 0.68, "ending": "终止式解决",
             "structure": [("Establish", 0.24), ("Build", 0.26), ("Peak", 0.34), ("Tag", 0.16)],
             "layers": ["轻底鼓", "拨弦", "弦乐铺底", "短促stab"]},
    "短剧": {"alias": "情景剧 短剧配乐 剧情配乐", "style": "剧情弦乐", "bpm": 92,
           "meter": 4, "volume": 0.52, "ending": "渐弱收束",
           "structure": [("Establish", 0.28), ("Development", 0.30), ("Tension", 0.24), ("Resolution", 0.18)],
           "layers": ["弦乐铺底", "低密度脉冲", "钢琴点句"]},
    "剧情MV": {"alias": "演唱MV 音乐视频 MV配乐", "style": "Future Bass", "bpm": 120,
             "meter": 4, "volume": 0.72, "ending": "滤波收尾",
             "structure": [("Intro", 0.16), ("Verse", 0.28), ("Chorus", 0.34), ("Outro", 0.22)],
             "layers": ["底鼓", "拍手", "超级锯齿和弦", "琶音"]},
    "口播垫乐": {"alias": "数字人口播 口播配乐 讲解 幻灯片 视频配乐 背景音 BGM 背景音乐 短片配乐",
             "style": "Lo-fi", "bpm": 84, "meter": 4, "volume": 0.34, "ending": "渐弱收束",
             "structure": [("Intro", 0.20), ("Bed", 0.60), ("Outro", 0.20)],
             "layers": ["低频铺底", "稀疏拨弦", "轻刷镲"]},
    "片头尾卡": {"alias": "封面 片头 品牌尾卡 片尾", "style": "东方五声", "bpm": 100,
             "meter": 4, "volume": 0.60, "ending": "硬停",
             "structure": [("Stinger", 1.0)], "layers": ["古筝拨弦", "弦乐铺底"]},
}
STYLES = {
    "House": {"family": "electronic", "root": 220.0, "chord": (0, 3, 7, 10), "kick": "four", "bass": "offbeat"},
    "Light House": {"family": "electronic", "root": 261.63, "chord": (0, 4, 7, 11), "kick": "four", "bass": "offbeat"},
    "Big Room": {"family": "electronic", "root": 196.0, "chord": (0, 3, 7, 12), "kick": "four", "bass": "offbeat"},
    "Tech House": {"family": "electronic", "root": 233.08, "chord": (0, 3, 7, 10), "kick": "four", "bass": "offbeat"},
    "Progressive House": {"family": "electronic", "root": 246.94, "chord": (0, 4, 7, 11), "kick": "four", "bass": "offbeat"},
    "K-Pop": {"family": "electronic", "root": 261.63, "chord": (0, 4, 7, 11), "kick": "four", "bass": "offbeat"},
    "Hip-Hop": {"family": "electronic", "root": 196.0, "chord": (0, 3, 7, 10), "kick": "sync", "bass": "down"},
    "Trap": {"family": "electronic", "root": 174.61, "chord": (0, 3, 7, 10), "kick": "sync", "bass": "down"},
    "Future Bass": {"family": "electronic", "root": 293.66, "chord": (0, 4, 7, 11), "kick": "sync", "bass": "down"},
    "Lo-fi": {"family": "bed", "root": 220.0, "chord": (0, 4, 7, 11), "kick": "soft", "bass": "down"},
    "Ambient": {"family": "bed", "root": 196.0, "chord": (0, 4, 7, 11), "kick": "none", "bass": "none"},
    "东方五声": {"family": "oriental", "root": 261.63, "chord": (0, 2, 4, 7, 9), "kick": "soft", "bass": "down"},
    "剧情弦乐": {"family": "cinema", "root": 196.0, "chord": (0, 3, 7, 10), "kick": "none", "bass": "down"},
    "企业管弦": {"family": "cinema", "root": 261.63, "chord": (0, 4, 7, 11), "kick": "soft", "bass": "down"},
}
PENTA = (0, 2, 4, 7, 9)


def resolve_scene(name):
    key = (name or "").strip()
    if key in SCENES:
        return key, SCENES[key]
    for k, v in SCENES.items():
        if key in (k + " " + v["alias"]).split():
            return k, v
    for k, v in SCENES.items():
        if key and key in v["alias"]:
            return k, v
    return "口播垫乐", SCENES["口播垫乐"]


def resolve_style(name, scene_cfg):
    key = (name or "").strip()
    if key in STYLES:
        return key
    for k in STYLES:
        if key and key in k:
            return k
    return scene_cfg["style"]


def build_spec(scene_key, scene_cfg, style, bpm, duration, meter, out, cue, ending):
    beat = 60.0 / bpm
    bar = beat * meter
    sections = []
    t = 0.0
    for name, ratio in scene_cfg["structure"]:
        s = t
        t += duration * ratio
        sections.append({"段落": name, "起": round(s, 3), "止": round(t, 3),
                         "时长": round(t - s, 3), "小节": round((t - s) / bar, 2),
                         "能量": 0})
    if scene_key == "舞蹈成片":
        energy = [88, 95, 100, 92, 100, 96, 92, 100]
    elif scene_key == "广告片":
        energy = [35, 55, 80, 45]
    elif scene_key == "短剧":
        energy = [25, 45, 70, 30]
    elif scene_key == "剧情MV":
        energy = [30, 50, 90, 25]
    elif scene_key == "片头尾卡":
        energy = [80]
    else:
        energy = [22, 38, 18]
    for i, sec in enumerate(sections):
        sec["能量"] = energy[min(i, len(energy) - 1)]
    cues = []
    for i, sec in enumerate(sections):
        cues.append({"时间": sec["起"], "类型": "段落进入", "段落": sec["段落"], "能量": sec["能量"]})
        if scene_key == "舞蹈成片" and sec["段落"] == "Final":
            cues.append({"时间": round(max(0.0, sec["止"] - 1.5), 3), "类型": "定格落定",
                         "段落": sec["段落"], "说明": "音乐落定拍对齐 1.5 秒定格"})
    for c in cue or []:
        parts = str(c).split(":")
        try:
            at = float(parts[0])
        except (ValueError, IndexError):
            continue
        cues.append({"时间": at, "类型": parts[1] if len(parts) > 1 else "自定义", "段落": " cue "})
    cues.sort(key=lambda x: x["时间"])
    spec = {
        "场景": scene_key, "曲风": style, "bpm": bpm, "duration": duration,
        "meter": meter, "拍长": round(beat, 6), "小节长": round(bar, 6),
        "音频文件": out, "采样率": SR, "声道": 1, "无人声": True,
        "结构段落": sections, "能量曲线": [s["能量"] for s in sections],
        "配器分层": list(scene_cfg["layers"]), "cue表": cues,
        "收尾方式": ending or scene_cfg["ending"],
        "规范指纹": hashlib.sha256(D.SPEC["01"].encode("utf-8")).hexdigest()[:12],
        "工具": "fxai-score-compose/scripts/score_compose.py",
    }
    return spec


def _note(freq, ph, amp, decay):
    return amp * math.sin(2 * math.pi * freq * ph) * math.exp(-ph * decay)


def synth(spec):
    bpm = float(spec["bpm"])
    duration = float(spec["duration"])
    meter = int(spec["meter"])
    style = STYLES[spec["曲风"]]
    scene = spec["场景"]
    sr = SR
    n = int(round(sr * duration))
    beat = 60.0 / bpm
    bar = beat * meter
    root = style["root"]
    chord = style["chord"]
    buf = [0.0] * n
    rnd = random.Random(20261228)
    secs = spec["结构段落"]
    energy = [s["能量"] / 100.0 for s in secs]

    def level(t):
        for s, e in zip(secs, energy):
            if s["起"] <= t < s["止"]:
                return e
        return energy[-1]

    for i in range(n):
        t = i / float(sr)
        lv = level(t)
        k = int(t / beat)
        ph = t - k * beat
        bk = int(t / bar)
        prog = PENTA[bk % len(PENTA)] if style["family"] == "oriental" else chord[bk % len(chord)]
        f = root * (2.0 ** (prog / 12.0))
        v = 0.0
        if style["kick"] == "four" or (style["kick"] == "soft" and k % 2 == 0):
            if ph < 0.11:
                v += lv * 0.50 * math.sin(2 * math.pi * (58 * ph - 26 * ph * ph)) * math.exp(-ph * 32)
                v += lv * 0.12 * math.sin(2 * math.pi * 125 * ph) * math.exp(-ph * 70)
        elif style["kick"] == "sync" and k % 4 in (0, 2):
            if ph < 0.11:
                v += lv * 0.52 * math.sin(2 * math.pi * (55 * ph - 24 * ph * ph)) * math.exp(-ph * 30)
        if style["family"] == "electronic" and k % 2 == 1 and ph < 0.07:
            v += lv * 0.20 * (rnd.random() * 2 - 1) * math.exp(-ph * 46)
        if style["family"] == "electronic" and (t % (beat / 2.0)) < 0.022:
            v += lv * 0.06 * (rnd.random() * 2 - 1) * math.exp(-(t % (beat / 2.0)) * 150)
        if style["bass"] == "offbeat" and ph >= beat / 2.0:
            bp = ph - beat / 2.0
            v += lv * 0.22 * math.sin(2 * math.pi * (f / 2.0) * bp) * math.exp(-bp * 7)
        elif style["bass"] == "down" and ph < beat:
            v += lv * 0.16 * math.sin(2 * math.pi * (f / 2.0) * ph) * math.exp(-ph * 4)
        if style["family"] == "oriental":
            v += lv * 0.20 * _note(f * 2, ph, 1.0, 11)
            v += lv * 0.08 * math.sin(2 * math.pi * (f / 2.0) * (t % bar)) * math.exp(-(t % bar) * 1.4)
            v += lv * 0.07 * _note(f * 4, (t % (bar * 2)) % beat, 1.0, 6)
        elif style["family"] in ("bed", "cinema"):
            v += lv * 0.13 * math.sin(2 * math.pi * (f / 2.0) * t) * 0.5
            v += lv * 0.09 * math.sin(2 * math.pi * (f * 1.5) * t) * 0.5
            v += lv * 0.10 * _note(f * 2, ph, 1.0, 5)
        else:
            v += lv * 0.13 * _note(f, ph, 1.0, 9)
            v += lv * 0.10 * _note(f * 1.1892, ph, 1.0, 9)
        buf[i] = v * float(spec.get("音量", 0.75))

    peak = max(abs(x) for x in buf) or 1.0
    if peak > 0.88:
        scale = 0.88 / peak
        buf = [x * scale for x in buf]
    fade = min(int(sr * 0.02), n // 4)
    for i in range(fade):
        buf[i] *= i / float(fade)
        buf[n - 1 - i] *= i / float(fade)
    with wave.open(spec["_tmp_wav"], "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(b"".join(struct.pack("<h", max(-32767, min(32767, int(v * 32767)))) for v in buf))
    return peak


def synth_dance(spec):
    """舞蹈成片强节奏合成：重四拍底鼓＋十六分踩镲＋反拍拍手＋切分贝斯＋和弦stab＋过门fill。"""
    bpm = float(spec["bpm"])
    duration = float(spec["duration"])
    meter = int(spec["meter"])
    style = STYLES[spec["曲风"]]
    sr = SR
    n = int(round(sr * duration))
    beat = 60.0 / bpm
    bar = beat * meter
    sixteenth = beat / 4.0
    root, chord = style["root"], style["chord"]
    buf = [0.0] * n
    rnd = random.Random(20261228)
    secs = spec["结构段落"]
    energy = [s["能量"] / 100.0 for s in secs]
    for si, sec in enumerate(secs):
        lv = energy[si]
        sec_name = sec["段落"]
        i0 = int(round(sec["起"] * sr))
        i1 = int(round(secs[si + 1]["起"] * sr)) if si + 1 < len(secs) else n
        i1 = min(n, i1)
        for i in range(max(0, i0), i1):
            t = i / float(sr)
            k = int(t / beat)
            ph = t - k * beat
            bk = int(t / bar)
            bph = t - bk * bar
            s16 = int(t / sixteenth)
            sp16 = t - s16 * sixteenth
            f = root * (2.0 ** (chord[bk % len(chord)] / 12.0))
            v = 0.0
            if ph < 0.13:
                v += lv * 0.72 * math.sin(2 * math.pi * (66 * ph - 30 * ph * ph)) * math.exp(-ph * 34)
                v += lv * 0.18 * math.sin(2 * math.pi * 135 * ph) * math.exp(-ph * 75)
                v += lv * 0.10 * (rnd.random() * 2 - 1) * math.exp(-ph * 260)
            if sp16 < 0.018:
                hat = 0.13 if s16 % 4 == 2 else (0.07 if s16 % 2 == 0 else 0.045)
                v += lv * hat * (rnd.random() * 2 - 1) * math.exp(-sp16 * 190)
            if k % 2 == 1 and ph < 0.11:
                v += lv * 0.34 * (rnd.random() * 2 - 1) * math.exp(-ph * 38)
                v += lv * 0.16 * math.sin(2 * math.pi * 195 * ph) * math.exp(-ph * 48)
            bp = ph - beat / 2.0
            if 0 <= bp < beat * 0.45:
                v += lv * 0.34 * math.sin(2 * math.pi * (f / 2.0) * bp) * math.exp(-bp * 6)
            cp = ph - beat * 0.75
            if 0 <= cp < beat * 0.18:
                v += lv * 0.22 * math.sin(2 * math.pi * (f / 2.0) * cp) * math.exp(-cp * 14)
            if k % 2 == 1 and beat / 2.0 <= ph < beat / 2.0 + 0.14:
                st = ph - beat / 2.0
                for semi, amp in ((0, 0.14), (chord[1], 0.10), (chord[2], 0.10)):
                    v += lv * amp * math.sin(2 * math.pi * root * (2.0 ** (semi / 12.0)) * st) * math.exp(-st * 18)
            if bk % 4 == 3 and bph > bar * 0.75 and sp16 < 0.03:
                v += lv * 0.24 * (rnd.random() * 2 - 1) * math.exp(-sp16 * 120)
            if sec_name.startswith("Build"):
                v += lv * 0.05 * (t / duration) * (rnd.random() * 2 - 1)
            buf[i] = v * float(spec.get("音量", 0.82))
    peak = max(abs(x) for x in buf) or 1.0
    if peak > 0.88:
        scale = 0.88 / peak
        buf = [x * scale for x in buf]
    fade = min(int(sr * 0.02), n // 4)
    for i in range(fade):
        buf[i] *= i / float(fade)
        buf[n - 1 - i] *= i / float(fade)
    with wave.open(spec["_tmp_wav"], "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(b"".join(struct.pack("<h", max(-32767, min(32767, int(v * 32767)))) for v in buf))
    return peak


def verify(path, duration):
    with wave.open(path, "rb") as w:
        sr = w.getframerate()
        frames = w.getnframes()
        sw = w.getsampwidth()
        raw = w.readframes(frames)
    dur = frames / float(sr)
    if abs(dur - duration) > 0.2:
        raise ValueError("音频时长偏差 %.3fs 超过 0.2s" % abs(dur - duration))
    if sr not in (44100, 48000):
        raise ValueError("采样率 %d 不在 44100/48000" % sr)
    step = sw
    peak = 0
    for i in range(0, len(raw) - step + 1, step):
        val = abs(struct.unpack("<h", raw[i:i + step])[0])
        if val > peak:
            peak = val
    if peak >= 32767:
        raise ValueError("音频存在削波")
    return {"时长": round(dur, 3), "采样率": sr, "峰值dBFS": round(20 * math.log10(peak / 32768.0), 2)}


def main():
    ap = argparse.ArgumentParser(description="按场景参数生成配乐规格与纯器乐音轨")
    ap.add_argument("project", help="项目根目录")
    ap.add_argument("--scene", default="舞蹈成片", help="应用场景，如 舞蹈成片/广告片/短剧/口播垫乐")
    ap.add_argument("--style", default="", help="曲风，缺省按场景取值")
    ap.add_argument("--bpm", type=float, default=0, help="速度，缺省按场景取值")
    ap.add_argument("--duration", type=float, default=0, help="时长秒，缺省读 制作.json 或取 22.5")
    ap.add_argument("--meter", type=int, default=0, help="拍号，缺省 4")
    ap.add_argument("--out", default="", help="输出 WAV 文件名，缺省 配乐.wav")
    ap.add_argument("--cue", action="append", default=[], help="自定义 cue，格式 秒:类型")
    ap.add_argument("--ending", default="", help="收尾方式，缺省按场景取值")
    ap.add_argument("--spec-only", action="store_true", help="只出 配乐规格.json，供下游音源生成")
    a = ap.parse_args()
    p = os.path.abspath(a.project)
    if not os.path.isdir(p):
        print("FAIL 项目目录不存在：%s" % p, file=sys.stderr)
        return 1
    making = {}
    mp = os.path.join(p, "制作.json")
    if os.path.isfile(mp):
        with io.open(mp, encoding="utf-8") as f:
            making = json.load(f)
    scene_name = a.scene if a.scene != "舞蹈成片" else str(making.get("scene") or a.scene)
    scene_key, scene_cfg = resolve_scene(scene_name)
    style = resolve_style(a.style or str(making.get("style") or ""), scene_cfg)
    bpm = a.bpm or float(making.get("bpm") or scene_cfg["bpm"])
    meter = a.meter or int(making.get("meter") or scene_cfg["meter"])
    if bpm <= 0 or meter <= 0:
        print("FAIL bpm/meter 须为正数", file=sys.stderr)
        return 1
    dur = a.duration or float(making.get("duration") or 0)
    dur = dur or 22.5
    out = a.out or str(making.get("out") or ("配乐.wav" if scene_key != "舞蹈成片" else "dance_bgm.wav"))
    if os.path.isabs(out):
        wav = out
        rel = os.path.basename(out)
    else:
        rel = out
        wav = os.path.join(p, rel)
    volume = float(scene_cfg["volume"])
    if scene_key == "口播垫乐":
        volume *= 0.55
    spec = build_spec(scene_key, scene_cfg, style, bpm, dur, meter, rel, a.cue, a.ending)
    spec["音量"] = round(volume, 3)
    if a.spec_only:
        spec.pop("音量", None)
        with io.open(os.path.join(p, "配乐规格.json"), "w", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(spec, ensure_ascii=False, sort_keys=True, indent=2) + "\n")
        print("已生成配乐规格：%s（场景=%s，曲风=%s，%g BPM，%.3fs）"
              % (os.path.join(p, "配乐规格.json"), scene_key, style, bpm, dur))
        return 0
    spec["_tmp_wav"] = wav
    (synth_dance if scene_key == "舞蹈成片" else synth)(spec)
    spec.pop("_tmp_wav", None)
    v = verify(wav, dur)
    spec["实测"] = v
    with io.open(os.path.join(p, "配乐规格.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(spec, ensure_ascii=False, sort_keys=True, indent=2) + "\n")
    print("已生成配乐：%s（场景=%s，曲风=%s，%g BPM，%.3fs，%d Hz，峰值 %.2f dBFS）"
          % (wav, scene_key, style, bpm, dur, v["采样率"], v["峰值dBFS"]))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
