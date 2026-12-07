# -*- coding: utf-8 -*-
"""音乐风格字典查询入口。

命令：
  python style_dict.py families                    # 列 18 个曲风族
  python style_dict.py find [--family X] [--style K] [--vocal duet|solo_male|solo_female|choir|instrumental]
                            [--bpm-min N] [--bpm-max N] [--limit N]
  python style_dict.py show <id>                   # 打印某张卡片的完整模板
  python style_dict.py alias <中文词>               # 查中文词归到哪个曲风
退出码：0 有结果 / 1 无结果。
"""
import json
import os
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(BASE, "data")
TPL = os.path.join(BASE, "templates")


def load_cards():
    cards = []
    with open(os.path.join(DATA, "styles.jsonl"), encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                cards.append(json.loads(line))
    return cards


def load_router():
    with open(os.path.join(DATA, "genre_router.json"), encoding="utf-8") as f:
        return json.load(f)


def parse_args(argv):
    opts, i = {}, 0
    while i < len(argv):
        a = argv[i]
        if a.startswith("--"):
            key = a[2:]
            val = argv[i + 1] if i + 1 < len(argv) else ""
            opts[key] = val
            i += 2
        else:
            opts.setdefault("_pos", []).append(a)
            i += 1
    return opts


def cmd_families():
    r = load_router()
    print("18 个曲风族：")
    for fam in r["families"]:
        print("  %-34s %s" % (fam["id"], fam["cues"][:60]))
    print("\n中文别名：")
    for a in r["aliases"]:
        print("  %-16s -> %s" % (a["term"], a["normalize"]))
    return 0


def cmd_find(opts):
    cards = load_cards()
    fam = opts.get("family", "").lower()
    style = opts.get("style", "").lower()
    vocal = opts.get("vocal", "").lower()
    bmin = int(opts["bpm-min"]) if opts.get("bpm-min") else None
    bmax = int(opts["bpm-max"]) if opts.get("bpm-max") else None
    limit = int(opts["limit"]) if opts.get("limit") else 20

    hits = []
    for c in cards:
        if fam and fam not in c["family"].lower():
            continue
        if style and style not in (c["style"] + " " + " ".join(c["secondary"])).lower():
            continue
        if vocal and c["vocal_type"] != vocal:
            continue
        if bmin is not None and (c["bpm"] is None or c["bpm"] < bmin):
            continue
        if bmax is not None and (c["bpm"] is None or c["bpm"] > bmax):
            continue
        hits.append(c)

    if not hits:
        print("无匹配。")
        return 1
    print("命中 %d 条（显示前 %d）：" % (len(hits), min(limit, len(hits))))
    print("%-46s %-6s %-4s %-8s %s" % ("ID", "BPM", "声部", "族", "风格"))
    for c in hits[:limit]:
        print("%-46s %-6s %-4s %-8s %s" % (
            c["id"], c["bpm"] or "-", c["vocal_type"], c["family"][:8], c["style"][:40]))
    print("\n取完整模板：python style_dict.py show <ID>")
    return 0


def cmd_show(cid):
    cards = {c["id"]: c for c in load_cards()}
    if cid not in cards:
        print("找不到卡片: %s" % cid)
        return 1
    c = cards[cid]
    path = os.path.join(BASE, c["template"])
    print("== %s ==" % c["id"])
    print("风格: %s" % c["style"])
    print("族: %s   BPM: %s   调: %s   声部: %s" % (c["family"], c["bpm"], c["key"], c["vocal_type"]))
    print("人声提示: %s" % c["vocal"])
    print("模板: %s\n" % c["template"])
    if os.path.isfile(path):
        print(open(path, encoding="utf-8").read())
    else:
        print("[模板文件缺失] %s" % path)
    return 0


def cmd_alias(term):
    r = load_router()
    hits = [a for a in r["aliases"] if term in a["term"] or a["term"] in term]
    if not hits:
        print("别名表无此词，试按曲风族名直接 find。")
        return 1
    for a in hits:
        print("%s -> %s" % (a["term"], a["normalize"]))
    return 0


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    cmd = sys.argv[1]
    rest = sys.argv[2:]
    if cmd == "families":
        return cmd_families()
    if cmd == "find":
        return cmd_find(parse_args(rest))
    if cmd == "show":
        return cmd_show(rest[0]) if rest else (print("缺 ID") or 2)
    if cmd == "alias":
        return cmd_alias(rest[0]) if rest else (print("缺词") or 2)
    print("未知命令: %s" % cmd)
    return 2


if __name__ == "__main__":
    sys.exit(main())
