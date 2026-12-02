# -*- coding: utf-8 -*-
"""原文转剧本适配校验：承接句落地 / 旁白锚点 / 台词窗口 / 真值源对齐 / 跨集引用。

用法:
    python check_adaptation.py --root "<项目根>" --source "<小说全文.txt>"
"""
import argparse
import glob
import os
import re
import sys

PUNCT_RE = re.compile(r"[，。！？；：、,.!?;:…—\-\s\"'「」『』（）()\[\]《》]")
ROLE_RE = re.compile(r"^(?:旁白(?:\([^)]*\))?|[^：:]{1,8})[：:]")
ACTION_RE = re.compile(r"（[^）]*）|\([^)]*\)")
BEARING_RE = re.compile(r"^>\s*\*\*承接句\*\*[：:]\s*(.+?)\s*$", re.M)
ANCHOR_RE = re.compile(r"^>\s*\*\*旁白锚\*\*[：:]\s*(.+?)\s*@(\d+)\s*$", re.M)
TIME_RE = re.compile(r"^(\d+):(\d+)\s*-\s*(\d+):(\d+)")
STORY_LINE_RE = re.compile(r"^\d+\.\s*(?:[^：:]|[^：:]{2,8})[：:]\s*(.+?)\s*$")
CROSS_REF_RE = re.compile(r"EP(\d+)\s*[「\"]([^」\"]+)[」\"]")
CHARS_PER_SEC = 3.3
GAP_SEC = 0.3


def norm(text):
    return PUNCT_RE.sub("", text or "")


def load(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def clean_line(text):
    text = ROLE_RE.sub("", text.strip())
    return ACTION_RE.sub("", text)


def table_rows(src):
    rows = []
    for line in src.splitlines():
        cells = line.split("|")
        if len(cells) < 6:
            continue
        seq_raw = cells[1].strip()
        if not re.fullmatch(r"\d+[a-z]?", seq_raw):
            continue
        time_match = TIME_RE.match(cells[2].strip())
        if not time_match:
            continue
        start = int(time_match.group(1)) * 60 + int(time_match.group(2))
        end = int(time_match.group(3)) * 60 + int(time_match.group(4))
        dialogue = cells[4].strip()
        if not dialogue or dialogue == "—" or dialogue.startswith("卡字"):
            continue
        rows.append({"seq": int(re.match(r"\d+", seq_raw).group()), "start": start,
                     "dur": max(0, end - start), "dialogue": dialogue})
    return rows


def sentences(dialogue):
    return [clean_line(part) for part in dialogue.split("／") if clean_line(part)]


def check_windows(rows):
    problems = []
    for row in rows:
        parts = sentences(row["dialogue"])
        need = sum(len(norm(p)) / CHARS_PER_SEC + GAP_SEC for p in parts)
        if need > row["dur"] - 0.2:
            problems.append("镜%s 台词需 %.1fs，镜长 %ds：%s"
                            % (row["seq"], need, row["dur"], " / ".join(parts)[:40]))
    return problems


def check_bearings(src, source_text, rows):
    problems = []
    script_text = norm(src)
    source_norm = norm(source_text)
    for raw in BEARING_RE.findall(src):
        for item in raw.split(" | "):
            pair = item.split("||", 1)
            origin = pair[0].strip()
            landed = pair[1].strip() if len(pair) == 2 else origin
            if norm(origin) not in source_norm:
                problems.append("承接句不在原文：「%s」" % origin)
            if norm(landed) not in script_text:
                problems.append("承接句未落地：「%s」" % landed)
    return problems


def check_anchors(src, rows):
    problems = []
    for line, seq in ANCHOR_RE.findall(src):
        line = line.strip()
        targets = [r for r in rows if norm(line) in norm(r["dialogue"])]
        if not targets:
            problems.append("旁白锚找不到台词：「%s」" % line)
        elif min(r["seq"] for r in targets) > int(seq):
            problems.append("旁白晚于解释对象：「%s」@%s" % (line, seq))
    return problems


def storyboard_path(project_root, script_path):
    ep_match = re.search(r"EP(\d+)", os.path.basename(script_path))
    if not ep_match:
        return None
    number = int(ep_match.group(1))
    candidates = glob.glob(os.path.join(project_root, "*", "完整分镜脚本.md"))
    for path in candidates:
        if os.path.basename(os.path.dirname(path)).startswith(str(number) + "、"):
            return path
    return None


def check_sync(script_path, story_path):
    if not story_path or not os.path.exists(story_path):
        return []
    script_src = load(script_path)
    story_src = load(story_path)
    script_text = norm("\n".join(line for line in script_src.splitlines() if not line.startswith(">")))
    problems = []
    for line in story_src.splitlines():
        match = STORY_LINE_RE.match(line)
        if not match:
            continue
        text = norm(match.group(1))
        if len(text) < 2 or text in script_text:
            continue
        problems.append("真值源有、剧本无：「%s」" % match.group(1)[:28])
    return problems


def check_cross_refs(scripts):
    problems = []
    texts = {int(re.search(r"EP(\d+)", p).group(1)): load(p) for p in scripts
             if re.search(r"EP(\d+)", p)}
    for path, src in ((p, load(p)) for p in scripts):
        for ep, quote in CROSS_REF_RE.findall(src):
            number, quote = int(ep), quote.strip()
            if number not in texts or norm(quote) not in norm(texts[number]):
                problems.append("%s 引用 EP%d「%s」落空" % (os.path.basename(path), number, quote[:24]))
    return problems


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--source", required=True, help="原文全文 txt")
    args = ap.parse_args()
    scripts = sorted(glob.glob(os.path.join(args.root, "剧本", "EP*.md")))
    if not scripts:
        print("没找到剧本: %s/剧本/EP*.md" % args.root)
        return 1
    source_text = load(args.source)
    total = 0
    for path in scripts:
        src = load(path)
        rows = table_rows(src)
        problems = []
        problems += check_bearings(src, source_text, rows)
        problems += check_anchors(src, rows)
        problems += check_sync(path, storyboard_path(args.root, path))
        windows = check_windows(rows)
        if not problems:
            print("OK   %s" % os.path.basename(path))
        else:
            total += len(problems)
            print("ERR  %s" % os.path.basename(path))
            for problem in problems:
                print("     - " + problem)
        for problem in windows[:3]:
            print("     WARN 规划时码需拆镜：" + problem)
        if len(windows) > 3:
            print("     WARN 另有 %d 镜规划时码短于台词量，分镜层拆分" % (len(windows) - 3))
    cross = check_cross_refs(scripts)
    total += len(cross)
    for problem in cross:
        print("ERR  跨集引用 " + problem)
    print("---- 剧本 %d 份，ERROR %d 条（%s）"
          % (len(scripts), total, "可移交分镜" if total == 0 else "先修"))  # std:allow
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main())
