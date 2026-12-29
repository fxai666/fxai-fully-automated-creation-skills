#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""剧情 MV 渲染节点的出口门禁（只验母版，来源无关）。

渲染环节只出母版（纯画面，不混音、不成片）。本门禁验：母版存在、非空、可解码、
有视频流、总时长对齐音乐.wav。成片/音轨由后续「合并音频→成片」各环节门禁验。

用法：
  python story_render_gate.py <项目目录> [母版.mp4] [音乐.wav]
退出码 0=通过，1=未过，2=参数错误。
"""
import os
import sys
import json
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.normpath(os.path.join(HERE, "..", "..", "fxai-short-drama")))
import drama_pipeline as DP  # noqa: E402  复用 ffprobe 路径唯一出口
sys.path.insert(0, os.path.normpath(os.path.join(HERE, "..", "..", "fxai-standard", "scripts")))
import video_chain_naming as NAMING  # noqa: E402  全链路命名规范唯一登记入口

MIN_VIDEO = 100 * 1024


def probe(path, ffprobe):
    out = subprocess.check_output(
        [ffprobe, "-v", "error", "-show_streams", "-show_entries", "format=duration",
         "-of", "json", path])
    j = json.loads(out.decode("utf-8"))
    streams = j.get("streams") or []
    return {
        "duration": float((j.get("format") or {}).get("duration") or 0),
        "video": sum(1 for s in streams if s.get("codec_type") == "video"),
        "audio": sum(1 for s in streams if s.get("codec_type") == "audio"),
    }


def main(argv):
    if len(argv) < 2:
        print(__doc__, file=sys.stderr)
        return 2
    root = os.path.abspath(argv[1])
    cfg_path = os.path.join(root, "制作.json")
    cfg = json.load(open(cfg_path, encoding="utf-8")) if os.path.isfile(cfg_path) else {}
    rc = cfg.get("render") or {}
    master = os.path.join(root, argv[2] if len(argv) > 2 else rc.get("master") or NAMING.master_video(1280, 768))
    music = os.path.join(root, argv[3] if len(argv) > 3 else "音乐.wav")
    tol = float(rc.get("duration_tolerance", 0.6))

    errs = []
    for label, path in (("母版", master), ("音乐", music)):
        if not os.path.isfile(path):
            errs.append("缺 %s：%s" % (label, os.path.basename(path)))
        elif label != "音乐" and os.path.getsize(path) < MIN_VIDEO:
            errs.append("%s 过小（<%dKB）：%s" % (label, MIN_VIDEO // 1024, os.path.basename(path)))
    if errs:
        print("[渲染门禁] 未通过：")
        for e in errs:
            print("  - " + e)
        return 1

    ffprobe = DP._ffprobe_path()
    meta = {}
    for label, path in (("母版", master), ("音乐", music)):
        try:
            meta[label] = probe(path, ffprobe)
        except Exception as e:
            errs.append("%s 无法解码：%s" % (label, str(e)[:100]))
    if errs:
        print("[渲染门禁] 未通过：")
        for e in errs:
            print("  - " + e)
        return 1

    if meta["母版"]["video"] < 1:
        errs.append("母版无视频流")
    total = meta["音乐"]["duration"]
    d = meta["母版"]["duration"]
    if abs(d - total) > max(tol, 1.0):
        errs.append("母版时长 %.2fs 与音乐 %.2fs 偏差 %.2fs > 容差"
                    % (d, total, abs(d - total)))
    if errs:
        print("[渲染门禁] 未通过：")
        for e in errs:
            print("  - " + e)
        return 1

    print("[渲染门禁] 通过：母版 %.2fs / 音乐 %.2fs，有视频流（音画合成交由后续环节）"
          % (d, total))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main(sys.argv))
