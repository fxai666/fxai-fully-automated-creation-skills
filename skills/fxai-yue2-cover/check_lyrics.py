# -*- coding: utf-8 -*-
"""fxai-yue2-cover —— 翻唱新词 vs 原词 的字数对齐校验。

翻唱的旋律骨架由参考曲锁死（音符数、时值、换气点），新词是「往固定格子里填字」。
原句 10 字就写 10 字；差一个还能挤进去（可能吞字/连读），差两个以上基本必出问题。

本脚本逐句比对原词与新词的字数，超容差就点名是哪一句。

用法：
  python check_lyrics.py --ref 原歌词.md --new 新歌词.md
  python check_lyrics.py --ref 原歌词.md --new 新歌词.md --tol 1 --json

字数口径：
  汉字每个算 1 字位；连续英文/数字按音节近似（AI→1、hello→3）；标点与空格不计。
  两侧同规则，差值可直接比。

退出码：0 = 全部在容差内；2 = 有句子超差（便于脚本/skill 拦截）。
"""
import argparse
import json
import os
import re
import sys

CJK = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\u3040-\u30ff]")
TAG = re.compile(r"^\s*\[[^\]]+\]\s*$")
PUNCT = re.compile(
    r"[\s，。、；：？！…—～·「」『』《》〈〉（）【】“”‘’,.!?;:\"'()\[\]{}<>\-_/\\|~`@#$%^&*+=]"
)


def char_count(line):
    """一句歌词的字位数量（汉字 1 个，英文/数字串按音节近似）。"""
    s = PUNCT.sub("", line or "")
    n, i = 0, 0
    while i < len(s):
        ch = s[i]
        if CJK.match(ch):
            n += 1
            i += 1
        elif ch.isalnum():
            j = i
            while j < len(s) and s[j].isalnum() and not CJK.match(s[j]):
                j += 1
            run = s[i:j]
            n += 1 if len(run) <= 2 else (len(run) + 1) // 2
            i = j
        else:
            i += 1
    return n


def parse_text(text):
    """返回 (sections, lines)。lines 为 (原行号, 文本, 字数)，跳过空行与分段标签。"""
    raw = (text or "").splitlines()
    sections, lines = [], []
    for idx, line in enumerate(raw, 1):
        s = line.strip()
        if not s:
            continue
        if TAG.match(s):
            sections.append(s)
            continue
        lines.append((idx, s, char_count(s)))
    return sections, lines


def parse(path):
    with open(path, encoding="utf-8") as f:
        return parse_text(f.read())


def compare(ref_lines, new_lines):
    """逐句配对，返回明细行。行序即配对依据（原第 n 句 ↔ 新第 n 句）。"""
    rows = []
    for i in range(max(len(ref_lines), len(new_lines))):
        r = ref_lines[i] if i < len(ref_lines) else None
        n = new_lines[i] if i < len(new_lines) else None
        rows.append({
            "no": i + 1,
            "ref": r[1] if r else "",
            "ref_n": r[2] if r else 0,
            "new": n[1] if n else "",
            "new_n": n[2] if n else 0,
            "delta": (n[2] if n else 0) - (r[2] if r else 0),
            "missing": n is None,
            "extra": r is None,
        })
    return rows


def main():
    ap = argparse.ArgumentParser(description="翻唱新词 vs 原词字数校验")
    ap.add_argument("--ref", required=True, help="原歌词文件（原曲自带的词，字数骨架依据）")
    ap.add_argument("--new", required=True, help="新歌词文件（改编后的词）")
    ap.add_argument("--tol", type=int, default=1, help="每句允许的字数差，默认 ±1")
    ap.add_argument("--json", action="store_true", help="只输出 JSON")
    ap.add_argument("--quiet", action="store_true", help="只输出结论行")
    args = ap.parse_args()

    for p in (args.ref, args.new):
        if not os.path.isfile(p):
            ap.error("找不到文件：%s" % p)

    ref_sec, ref_lines = parse(args.ref)
    new_sec, new_lines = parse(args.new)
    if not ref_lines:
        ap.error("原歌词里没有正文行：%s" % args.ref)
    if not new_lines:
        ap.error("新歌词里没有正文行：%s" % args.new)

    rows = compare(ref_lines, new_lines)
    ref_total = sum(r[2] for r in ref_lines)
    new_total = sum(n[2] for n in new_lines)
    bad = [r for r in rows if r["missing"] or r["extra"] or abs(r["delta"]) > args.tol]

    sec_ok = ref_sec == new_sec
    result = {
        "ok": not bad and sec_ok,
        "tol": args.tol,
        "ref_file": os.path.basename(args.ref),
        "new_file": os.path.basename(args.new),
        "ref_lines": len(ref_lines),
        "new_lines": len(new_lines),
        "ref_total": ref_total,
        "new_total": new_total,
        "total_delta": new_total - ref_total,
        "sections_ref": ref_sec,
        "sections_new": new_sec,
        "sections_match": sec_ok,
        "rows": rows,
        "bad_lines": [r["no"] for r in bad],
    }

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=1))
        return 0 if result["ok"] else 2

    if not args.quiet:
        print("原词 %d 句 / %d 字　新词 %d 句 / %d 字　总差 %+d"
              % (len(ref_lines), ref_total, len(new_lines), new_total, new_total - ref_total))
        if ref_sec or new_sec:
            mark = "一致" if sec_ok else "不一致"
            print("分段标签：%s　原 %s　新 %s" % (mark, ref_sec or "无", new_sec or "无"))
        print("")
        print("%-3s %-34s %-4s %-34s %-4s %s" % ("#", "原句", "字", "新句", "字", "差"))
        for r in rows:
            flag = ""
            if r["missing"]:
                flag = "  ← 新词缺这一句"
            elif r["extra"]:
                flag = "  ← 原词没有这一句"
            elif abs(r["delta"]) > args.tol:
                flag = "  ← 超差"
            elif abs(r["delta"]) == 0:
                flag = "  ✓"
            print("%-3d %-34s %-4d %-34s %-4d %+d%s"
                  % (r["no"], r["ref"][:32], r["ref_n"], r["new"][:32], r["new_n"], r["delta"], flag))
        print("")

    if result["ok"]:
        print("PASS：%d 句全在 ±%d 字内，总字数 %d→%d" % (len(rows), args.tol, ref_total, new_total))
        return 0

    detail = []
    for r in bad:
        if r["missing"]:
            detail.append("第 %d 句新词缺失" % r["no"])
        elif r["extra"]:
            detail.append("第 %d 句原词没有（新词多写）" % r["no"])
        else:
            detail.append("第 %d 句差 %+d 字" % (r["no"], r["delta"]))
    print("WARN：%d 句超出 ±%d 字 —— %s" % (len(bad), args.tol, "；".join(detail)))
    print("      字数对不齐时模型会吞字/串字/连读，按原句字数改写后再跑。")
    return 2


if __name__ == "__main__":
    sys.exit(main())
