# -*- coding: utf-8 -*-
"""ACE 音乐生成男女对唱门禁（程序化唯一判据，不复制规则）。

判据唯一真相源 = fxai-workflow/comfy_client.py 的 ACE_DUET_RULES / audit_ace_duet()
+ validate_music_calling("ace", ...)；与 MiniMax Music 3 相反，ACE 允许且推荐在歌词
段落标签修饰里逐段引导声部归属（官方 examples.json 实证）。

用法：
    python ace_duet_gate.py <项目目录或歌词单.md> [--mode auto|duet|solo]
退出码：0 通过 / 1 有 ERROR / 2 用法错。
"""
import argparse
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
WORKFLOW_DIR = os.path.abspath(os.path.join(HERE, "..", "fxai-workflow"))
if WORKFLOW_DIR not in sys.path:
    sys.path.insert(0, WORKFLOW_DIR)

import comfy_client as C  # noqa: E402

_CODE_RE = re.compile(r"```[^\n]*\n(.*?)```", re.S | re.I)


def _section(text, head):
    m = re.search(r"^##\s+.*" + head + r".*$", text, re.M | re.I)
    if not m:
        return ""
    rest = text[m.end():]
    nxt = re.search(r"^##\s+", rest, re.M)
    return rest[:nxt.start()] if nxt else rest


def _code_or_text(block):
    m = _CODE_RE.search(block)
    return (m.group(1) if m else block).strip()


def load_song(path):
    """读项目目录（歌曲.md + 制作.json）或单份歌词单.md，返回 (caption, lyrics, duration, model)。"""
    duration = None
    model = None
    if os.path.isdir(path):
        prod_p = os.path.join(path, "制作.json")
        if os.path.isfile(prod_p):
            try:
                prod = json.load(open(prod_p, encoding="utf-8"))
                duration = prod.get("music_duration")
                model = prod.get("music_model")
            except Exception:
                pass
        song_p = os.path.join(path, "歌曲.md")
        if not os.path.isfile(song_p):
            return None, None, duration, model
        text = open(song_p, encoding="utf-8").read()
        caption = _code_or_text(_section(text, r"(?:曲风|音乐描述|Caption)"))
        lyrics = _code_or_text(_section(text, r"(?:Lyrics|歌词)"))
        return caption, lyrics, duration, model
    text = open(path, encoding="utf-8").read()
    caption = _code_or_text(_section(text, r"(?:曲风|音乐描述|Caption)"))
    lyrics = _code_or_text(_section(text, r"(?:Lyrics|歌词)"))
    return caption, lyrics, duration, model


def gate(path, mode="auto"):
    caption, lyrics, duration, model = load_song(path)
    errs = []
    if caption is None:
        return ["未找到 歌曲.md（项目目录）或歌词单内容"]
    if model and model != "ace":
        return ["music_model=%s，不是 ace；本门禁只验 ACE" % model]
    errs += C.audit_ace_duet(caption, lyrics, vocal_mode=mode)
    if duration is not None:
        try:
            C.validate_music_calling("ace", caption, lyrics, duration, vocal_mode=mode)
        except ValueError as e:
            errs.append(str(e))
    return errs


def main():
    ap = argparse.ArgumentParser(description="ACE 男女对唱书写规范门禁（判据在 comfy_client.ACE_DUET_RULES）")
    ap.add_argument("path", help="项目目录（歌曲.md + 制作.json）或歌词单.md")
    ap.add_argument("--mode", choices=("auto", "duet", "solo"), default="auto")
    a = ap.parse_args()
    if not os.path.exists(a.path):
        print("文件不存在: %s" % a.path)
        return 2
    errs = gate(a.path, mode=a.mode)
    if errs:
        print("[ace-duet-gate] FAIL %d 项:" % len(errs))
        for e in errs:
            print("  - " + e)
        return 1
    print("[ace-duet-gate] PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
