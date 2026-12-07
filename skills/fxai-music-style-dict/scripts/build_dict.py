# -*- coding: utf-8 -*-
"""把官方 music-caption-rewriter 的 18 个 index-*.md 解析成结构化字典。

产出：
  data/styles.jsonl      每行一张风格卡片（JSON）
  data/genre_router.json 18 族路由 + 中文别名
用法：
  python build_dict.py <官方仓库 skills/music-caption-rewriter 目录>
"""
import json
import os
import re
import sys

CARD_RE = re.compile(r"^\|\s*`([^`]+)`\s*\|(.*)\|\s*$")
FAMILY_ROW_RE = re.compile(r"^\|\s*`([a-z0-9-]+)`\s*\|(.*)\|\s*$")


def split_row(rest):
    """把一行表格内容按 | 切成单元格（去掉首尾空）。"""
    cells = [c.strip() for c in rest.split("|")]
    return cells


def parse_index(path, family):
    rows = []
    lines = open(path, encoding="utf-8").read().splitlines()
    for line in lines:
        m = CARD_RE.match(line.strip())
        if not m:
            continue
        cid = m.group(1).strip()
        if cid == "ID":
            continue
        cells = split_row(m.group(2))
        # 期望：Style | Secondary | Tempo/key | Mood | Vocal | Palette | Template
        if len(cells) < 6:
            continue
        style = cells[0]
        secondary = [s.strip() for s in cells[1].split(",") if s.strip()]
        tempo_key = cells[2]
        mood = cells[3]
        vocal = cells[4]
        palette = cells[5]
        template = cells[6] if len(cells) > 6 else ""
        tm = re.search(r"`([^`]+)`", template)
        template_path = tm.group(1) if tm else template
        bpm = None
        bm = re.search(r"(\d{2,3})\s*BPM", tempo_key, re.I)
        if bm:
            bpm = int(bm.group(1))
        key = None
        km = re.search(r"BPM[;\s,]*([A-G][#b]?\s*(?:major|minor))", tempo_key, re.I)
        if km:
            key = km.group(1).strip()
        vocal_type = classify_vocal(vocal)
        rows.append({
            "id": cid,
            "family": family,
            "style": style,
            "secondary": secondary,
            "bpm": bpm,
            "key": key,
            "mood": mood,
            "vocal": vocal,
            "vocal_type": vocal_type,
            "palette": palette,
            "template": template_path,
        })
    return rows


def classify_vocal(v):
    low = v.lower()
    if "instrumental" in low or "no vocal" in low:
        return "instrumental"
    has_a = "singer a" in low
    has_b = "singer b" in low
    if has_a and has_b:
        return "duet"
    if "choir" in low or "choral" in low or "ensemble" in low:
        return "choir"
    if has_a:
        gender = "male" if "male" in low else ("female" if "female" in low else "unknown")
        return "solo_" + gender
    if "female" in low:
        return "solo_female"
    if "male" in low:
        return "solo_male"
    return "unknown"


def parse_router(path):
    families, aliases = [], []
    text = open(path, encoding="utf-8").read()
    for line in text.splitlines():
        m = FAMILY_ROW_RE.match(line.strip())
        if m:
            fid = m.group(1)
            if fid in ("east-asian-modern",) or True:
                cells = split_row(m.group(2))
                if len(cells) >= 3:
                    families.append({
                        "id": fid,
                        "cues": cells[0],
                        "disambiguation": cells[1],
                        "index": re.search(r"\(([^)]+)\)", cells[2]).group(1)
                        if re.search(r"\(([^)]+)\)", cells[2]) else cells[2],
                    })
    # 中文别名表
    in_alias = False
    for line in text.splitlines():
        if line.strip().startswith("## Common aliases"):
            in_alias = True
            continue
        if in_alias:
            if line.strip().startswith("## "):
                break
            am = re.match(r"^\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|\s*$", line.strip())
            if am and am.group(1) not in ("User wording", "---"):
                aliases.append({"term": am.group(1).strip(), "normalize": am.group(2).strip()})
    return {"families": families, "aliases": aliases}


def main():
    if len(sys.argv) != 2:
        print("用法: python build_dict.py <官方 skills/music-caption-rewriter 目录>")
        return 2
    src = sys.argv[1]
    ref = os.path.join(src, "references")
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data")
    out = os.path.abspath(out)
    os.makedirs(out, exist_ok=True)

    all_rows = []
    for fn in sorted(os.listdir(ref)):
        if not (fn.startswith("index-") and fn.endswith(".md")):
            continue
        family = fn[len("index-"):-len(".md")]
        rows = parse_index(os.path.join(ref, fn), family)
        all_rows.extend(rows)
        print("  %-42s %d" % (family, len(rows)))

    with open(os.path.join(out, "styles.jsonl"), "w", encoding="utf-8") as f:
        for r in all_rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    router = parse_router(os.path.join(ref, "genre-router.md"))
    with open(os.path.join(out, "genre_router.json"), "w", encoding="utf-8") as f:
        json.dump(router, f, ensure_ascii=False, indent=1)

    print("总计 %d 张卡片，族 %d，别名 %d" % (
        len(all_rows), len(router["families"]), len(router["aliases"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
