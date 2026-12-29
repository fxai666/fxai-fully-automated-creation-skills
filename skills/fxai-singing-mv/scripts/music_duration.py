# -*- coding: utf-8 -*-
"""歌曲时长估算（MiniMax Music 3 / ACE 音乐生成 共用，占位符 fxai_music_duration）。

按前期规划的快慢（BPM）+ 歌词字数算时长：
  - 快歌（高 BPM）唱得快，速率取高、余量收紧，避免时长给大了模型把曲子拖慢；
  - 慢歌（低 BPM）唱得慢，速率取低、余量放宽，避免唱不完被截断。

BPM 从 歌曲.md 的 ## 曲风 / ## 音乐描述 解析；读不到按歌词规模推断并在输出标注 bpm_source=inferred。
两模型共用同一套算法和 制作.json.music_duration，仅时长上限不同（M3 300 / ACE 600），
且都是「上限不是目标」：歌词唱完模型会自行收尾。

用法：
    python music_duration.py <项目目录>                    # 读项目估算
    python music_duration.py --lyrics-file l.md            # 直接读歌词文件
    python music_duration.py <项目目录> --apply             # 估算并写进 制作.json 的 music_duration
    python music_duration.py <项目目录> --model ace        # ACE 上限 600
    python music_duration.py <项目目录> --model yue2        # Yue2 锁 360 上限，无需估算
输出：建议秒数（stdout，可直接给占位符）；--json 输出明细。
"""
import os
import re
import sys
import json
import argparse
import math

CAP = 300
MIN_SEC = 30
MODEL_CAP = {"minimax3": 300, "ace": 600, "yue2": 360}

SLOW_BPM, FAST_BPM = 90, 110
SLOW_RATE, FAST_RATE = 1.6, 2.6
SLOW_MARGIN, FAST_MARGIN = 1.15, 1.02
INTRO_SEC, OUTRO_SEC = 10, 10

INTRO_TAG = re.compile(r"^\[(Intro|前奏)\]", re.M)
OUTRO_TAG = re.compile(r"^\[(Outro|尾奏)\]", re.M)
TAG_LINE = re.compile(r"^\[[^\]]+\]\s*$", re.M)
HAN = re.compile(r"[\u4e00-\u9fff]")
BPM_RE = re.compile(r"(\d{2,3})\s*(?:BPM|bpm|拍)", re.I)
BPM_LOOSE = re.compile(r"约\s*(\d{2,3})|(\d{2,3})\s*(?:BPM|bpm)", re.I)


def read_song(root):
    idx_path = os.path.join(root, "文件索引.json")
    song_md = os.path.join(root, "歌曲.md")
    if os.path.isfile(idx_path):
        try:
            idx = json.load(open(idx_path, encoding="utf-8"))
            rel = idx.get("歌曲.md")
            if rel and os.path.isfile(os.path.join(root, rel)):
                song_md = os.path.join(root, rel)
        except Exception:
            pass
    if not os.path.isfile(song_md):
        raise RuntimeError("找不到歌曲文件：%s" % song_md)
    txt = open(song_md, encoding="utf-8").read()
    m = re.search(r"^##\s*歌词\s*$(.*?)(?=^##\s|\Z)", txt, re.M | re.S)
    if not m:
        raise RuntimeError("歌曲.md 缺少 ## 歌词 段：%s" % song_md)
    return m.group(1).strip(), txt


def parse_bpm(full_text):
    for sec in ("曲风", "音乐描述"):
        m = re.search(r"^##\s*%s\s*$(.*?)(?=^##\s|\Z)" % sec, full_text, re.M | re.S)
        if not m:
            continue
        body = m.group(1)
        hit = BPM_RE.search(body) or BPM_LOOSE.search(body)
        if hit:
            for g in hit.groups():
                if g and 40 <= int(g) <= 220:
                    return int(g), "plan"
    return None, None


def infer_bpm(lyrics, n_sections):
    chars = len(HAN.findall(TAG_LINE.sub("", lyrics)))
    lines = [l for l in lyrics.splitlines() if l.strip() and not l.strip().startswith("[")]
    chars_per_line = chars / max(1, len(lines))
    if chars_per_line >= 13:
        return 124
    if chars_per_line >= 10:
        return 104
    if n_sections >= 7 or chars_per_line <= 7:
        return 76
    return 88


def resolve_pace(bpm):
    if bpm <= SLOW_BPM:
        return SLOW_RATE, SLOW_MARGIN
    if bpm >= FAST_BPM:
        return FAST_RATE, FAST_MARGIN
    t = float(bpm - SLOW_BPM) / (FAST_BPM - SLOW_BPM)
    return (SLOW_RATE + (FAST_RATE - SLOW_RATE) * t,
            SLOW_MARGIN + (FAST_MARGIN - SLOW_MARGIN) * t)


def read_model(root):
    """读 制作.json.music_model；缺省 minimax3（兼容老项目）。"""
    p = os.path.join(root, "制作.json")
    if os.path.isfile(p):
        try:
            prod = json.load(open(p, encoding="utf-8"))
            m = (prod.get("music_model") or "").strip().lower()
            if m in MODEL_CAP:
                return m
        except Exception:
            pass
    return "minimax3"


def is_yue2(root):
    return read_model(root) == "yue2"


def estimate(lyrics, bpm=None, intro=INTRO_SEC, outro=OUTRO_SEC, cap=CAP,
             rate=None, margin=None):
    has_intro = bool(INTRO_TAG.search(lyrics))
    has_outro = bool(OUTRO_TAG.search(lyrics))
    body = TAG_LINE.sub("", lyrics)
    chars = len(HAN.findall(body))
    if chars <= 0:
        raise RuntimeError("歌词正文没有可估算的汉字")
    n_sections = len(TAG_LINE.findall(lyrics))
    bpm_source = "plan"
    if bpm is None:
        bpm = infer_bpm(lyrics, n_sections)
        bpm_source = "inferred"
    if rate is None or margin is None:
        r, m = resolve_pace(bpm)
        rate = r if rate is None else rate
        margin = m if margin is None else margin
    sing = math.ceil(chars / float(rate) * float(margin))
    total = sing + (intro if has_intro else 0) + (outro if has_outro else 0)
    total = max(int(MIN_SEC), min(int(total), int(cap)))
    return {
        "seconds": total,
        "chars": chars,
        "bpm": bpm,
        "bpm_source": bpm_source,
        "rate": round(float(rate), 3),
        "margin": round(float(margin), 3),
        "sing_sec": sing,
        "intro_sec": intro if has_intro else 0,
        "outro_sec": outro if has_outro else 0,
        "has_intro": has_intro,
        "has_outro": has_outro,
    }


def apply(root, seconds):
    p = os.path.join(root, "制作.json")
    if not os.path.isfile(p):
        raise RuntimeError("找不到 制作.json：%s" % p)
    prod = json.load(open(p, encoding="utf-8"))
    prod["music_duration"] = int(seconds)
    json.dump(prod, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    return p


def main(argv=None):
    ap = argparse.ArgumentParser(description="按前期规划(BPM)+歌词字数估算 M3 / ACE 歌曲时长")
    ap.add_argument("root", nargs="?", help="项目目录（读 歌曲.md）")
    ap.add_argument("--lyrics-file", help="直接读歌词文件，跳过项目目录")
    ap.add_argument("--model", help="music_model：minimax3 / ace / yue2；缺省从 制作.json 读")
    ap.add_argument("--bpm", type=int, help="覆盖 BPM（前期规划值）")
    ap.add_argument("--rate", type=float, help="覆盖演唱速率 字/秒")
    ap.add_argument("--margin", type=float, help="覆盖时长余量")
    ap.add_argument("--intro", type=int, default=INTRO_SEC, help="前奏秒数，默认 10；无 [前奏] 标签则不计")
    ap.add_argument("--outro", type=int, default=OUTRO_SEC, help="尾奏秒数，默认 10；无 [尾奏] 标签则不计")
    ap.add_argument("--cap", type=int, default=None, help="时长上限，默认按模型取")
    ap.add_argument("--apply", action="store_true", help="把秒数写进 制作.json 的 music_duration")
    ap.add_argument("--json", action="store_true", help="输出 JSON 明细")
    a = ap.parse_args(argv)

    if not a.root and not a.lyrics_file:
        ap.error("需要项目目录或 --lyrics-file")
    model = a.model
    if not model and a.root:
        model = read_model(a.root)
    model = (model or "minimax3").lower()
    if model == "yue2":
        print("[yue2] 时长由模型按歌词自行决定，工作流锁 360s 上限，无需估算；music_duration 对 yue2 不生效。")
        return 0

    cap = a.cap or MODEL_CAP.get(model, CAP)
    if a.lyrics_file:
        lyrics = open(a.lyrics_file, encoding="utf-8").read()
        bpm = a.bpm
    else:
        lyrics, full = read_song(a.root)
        bpm = a.bpm if a.bpm is not None else parse_bpm(full)[0]

    r = estimate(lyrics, bpm=bpm, intro=a.intro, outro=a.outro, cap=cap,
                 rate=a.rate, margin=a.margin)
    if a.json:
        r["model"] = model
        r["cap"] = cap
        print(json.dumps(r, ensure_ascii=False, indent=2))
    else:
        print("%d" % r["seconds"])

    if a.apply:
        if not a.root:
            ap.error("--apply 需要项目目录")
        p = apply(a.root, r["seconds"])
        print("[已写入] %s 的 music_duration = %d" % (p, r["seconds"]), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
