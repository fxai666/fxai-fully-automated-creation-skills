#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""独立配乐任务链门禁。"""
import argparse
import io
import json
import os
import struct
import sys
import wave

REQUIRED = ("场景", "曲风", "bpm", "duration", "meter", "结构段落", "能量曲线",
            "配器分层", "cue表", "收尾方式", "无人声")


def scene_gate(root):
    p = os.path.join(root, "场景选型.md")
    if not os.path.isfile(p):
        return "缺 场景选型.md"
    with io.open(p, encoding="utf-8") as f:
        text = f.read()
    miss = [k for k in ("场景", "曲风", "BPM", "结构", "配器", "收尾") if k not in text]
    if miss:
        return "场景选型.md 缺项：" + "、".join(miss)
    return ""


def spec_gate(root):
    p = os.path.join(root, "配乐规格.json")
    if not os.path.isfile(p):
        return "缺 配乐规格.json"
    with io.open(p, encoding="utf-8") as f:
        d = json.load(f)
    miss = [k for k in REQUIRED if k not in d]
    if miss:
        return "配乐规格.json 缺必填字段：" + "、".join(miss)
    if not d.get("结构段落") or not d.get("配器分层"):
        return "配乐规格.json 结构段落与配器分层为空"
    return ""


def audio_gate(root):
    err = spec_gate(root)
    if err:
        return err
    with io.open(os.path.join(root, "配乐规格.json"), encoding="utf-8") as f:
        spec = json.load(f)
    rel = spec.get("音频文件") or "配乐.wav"
    wav = rel if os.path.isabs(rel) else os.path.join(root, rel)
    if not os.path.isfile(wav):
        return "缺音频文件：%s" % rel
    with wave.open(wav, "rb") as w:
        sr = w.getframerate()
        frames = w.getnframes()
        sw = w.getsampwidth()
        raw = w.readframes(frames)
    dur = frames / float(sr)
    if abs(dur - float(spec["duration"])) > 0.2:
        return "音频时长 %.3fs 与规格 %.3fs 偏差超过 0.2s" % (dur, float(spec["duration"]))
    if sr not in (44100, 48000):
        return "采样率 %d 不在 44100/48000" % sr
    peak = 0
    for i in range(0, len(raw) - sw + 1, sw):
        val = abs(struct.unpack("<h", raw[i:i + sw])[0])
        if val > peak:
            peak = val
    if peak >= 32767:
        return "音频存在削波"
    return ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("kind", choices=("scene", "spec", "audio"))
    ap.add_argument("project", nargs="?", default=".")
    a = ap.parse_args()
    root = os.path.abspath(a.project)
    err = {"scene": scene_gate, "spec": spec_gate, "audio": audio_gate}[a.kind](root)
    if err:
        print("FAIL " + err, file=sys.stderr)
        return 1
    print("PASS 配乐门禁 %s" % a.kind)
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
