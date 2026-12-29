# -*- coding: utf-8 -*-
"""音乐生成前交接门禁：校验 歌曲.md 的三项硬字段（程序即规范，退出码 0 过 / 1 拦）。

用法：
    python music_handoff_gate.py <项目目录> --model yue2|minimax3|ace
    python music_handoff_gate.py <项目目录> --model ace --require-duration

校验：
  1. BPM：## 曲风 必须写数值（40–220），缺失/模糊拦截
  2. 结构段：## 歌词 必须有前奏/尾奏节点占位（按模型标签体系）
  3. 时长：minimax3 / ace 必须有 制作.json.music_duration 或显式 --require-duration 校验
"""
import os
import re
import sys
import json
import argparse

BPM_RE = re.compile(r"(\d{2,3})\s*(?:BPM|bpm|拍)")
BPM_LOOSE = re.compile(r"约\s*(\d{2,3})|(\d{2,3})\s*(?:BPM|bpm)", re.I)
TAG_RE = re.compile(r"^\[([^\]]+)\]", re.M)
PLACEHOLDER_RE = re.compile(r"^[（(].*[）)]\s*$")

TAGS = {
    "yue2": {"intro": {"前奏"}, "outro": {"尾奏", "Outro"}},
    "minimax3": {"intro": {"Intro", "前奏"}, "outro": {"Outro", "尾奏"}},
    "ace": {"intro": {"Intro", "前奏"}, "outro": {"Outro", "尾奏"}},
}


def song_md(root):
    idx_path = os.path.join(root, "文件索引.json")
    path = os.path.join(root, "歌曲.md")
    if os.path.isfile(idx_path):
        try:
            idx = json.load(open(idx_path, encoding="utf-8"))
            rel = idx.get("歌曲.md")
            if rel and os.path.isfile(os.path.join(root, rel)):
                path = os.path.join(root, rel)
        except Exception:
            pass
    return path


def real_lines(text):
    """去掉立项草稿的整行占位说明，避免把模板提示字当成定稿内容。"""
    return [ln for ln in (text or "").splitlines()
            if ln.strip() and not PLACEHOLDER_RE.match(ln.strip())]


def sections(text):
    out = {}
    parts = re.split(r"^##\s+", text, flags=re.M)
    for p in parts[1:]:
        head, _, body = p.partition("\n")
        out[head.strip()] = body
    return out


def read_model(root, explicit):
    if explicit:
        return explicit.lower()
    p = os.path.join(root, "制作.json")
    if os.path.isfile(p):
        try:
            prod = json.load(open(p, encoding="utf-8"))
            return (prod.get("music_model") or "yue2").lower()
        except Exception:
            pass
    return "yue2"


def check(root, model, require_duration=False):
    errs = []
    warns = []
    path = song_md(root)
    if not os.path.isfile(path):
        return ["找不到 歌曲.md：%s" % path], warns
    txt = open(path, encoding="utf-8").read()
    sec = sections(txt)

    style = "\n".join(real_lines(sec.get("曲风", "") + "\n" + sec.get("音乐描述", "")))
    bpm = None
    hit = BPM_RE.search(style) or BPM_LOOSE.search(style)
    if hit:
        for g in hit.groups():
            if g and 40 <= int(g) <= 220:
                bpm = int(g)
                break
    if bpm is None:
        errs.append("硬字段1 BPM 缺失：## 曲风 必须写数值 BPM（如 约82 BPM），不接受中速/抒情等模糊词")

    lyrics = sec.get("歌词", "")
    if not lyrics.strip():
        errs.append("硬字段2 结构段缺失：## 歌词 段为空")
    else:
        tags = set(TAG_RE.findall(lyrics))
        spec = TAGS.get(model, TAGS["yue2"])
        if not (tags & spec["intro"]):
            errs.append("硬字段2 结构段缺失：## 歌词 缺少前奏节点 %s（无词也须占位）" % "/".join(sorted(spec["intro"])))
        if not (tags & spec["outro"]):
            errs.append("硬字段2 结构段缺失：## 歌词 缺少尾奏节点 %s（无词也须占位）" % "/".join(sorted(spec["outro"])))
        if model == "yue2":
            bad = [t for t in tags if t in ("Intro", "Chorus", "Verse", "Bridge", "Outro") or re.match(r"(Verse|Chorus|Bridge|Intro)", t)]
            if bad:
                errs.append("段落标签体系不符：yue2 须用中文 5 标签，发现英文标签 %s" % "、".join(sorted(bad)))

        body_by_tag = {}
        cur = None
        for ln in lyrics.splitlines():
            m = TAG_RE.match(ln.strip())
            if m:
                cur = m.group(1).strip()
                body_by_tag.setdefault(cur, [])
            elif cur and ln.strip():
                body_by_tag[cur].append(ln.strip())
        for tag, lines in body_by_tag.items():
            if tag in spec["intro"] or tag in spec["outro"]:
                continue
            if not real_lines("\n".join(lines)):
                errs.append("硬字段2 草稿占位未填：段落 [%s] 只有占位说明，未写正式歌词" % tag)

    if model in ("minimax3", "ace") and require_duration:
        p = os.path.join(root, "制作.json")
        dur = None
        if os.path.isfile(p):
            try:
                dur = json.load(open(p, encoding="utf-8")).get("music_duration")
            except Exception:
                pass
        if not dur:
            errs.append("硬字段3 时长缺失：%s 须先跑 music_duration.py --apply 写 music_duration" % model)

    return errs, warns


def main(argv=None):
    ap = argparse.ArgumentParser(description="音乐生成前交接门禁（程序即规范）")
    ap.add_argument("root", help="项目目录")
    ap.add_argument("--model", help="music_model：yue2 / minimax3 / ace；缺省从 制作.json 读")
    ap.add_argument("--require-duration", action="store_true", help="minimax3 / ace 必须已有 music_duration")
    a = ap.parse_args(argv)

    model = read_model(a.root, a.model)
    errs, warns = check(a.root, model, a.require_duration)
    print("音乐生成前交接门禁 · model=%s" % model)
    for w in warns:
        print("  WARN %s" % w)
    if errs:
        for e in errs:
            print("  FAIL %s" % e)
        print("结论：拦截 —— 退回歌词环节补齐三项硬字段后再出音乐")
        return 1
    print("  PASS BPM 已定 / 结构段完整 / 标签体系正确")
    print("结论：通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
