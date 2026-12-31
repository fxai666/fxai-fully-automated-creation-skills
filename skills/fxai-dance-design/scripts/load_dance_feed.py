#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""舞蹈公共供料层加载器：按供料方式输出全部舞蹈资料正文与程序数据。

真源唯一：scripts/dance_spec_data.py + data/*.json，本文件不复制正文。
"""
import argparse
import hashlib
import io
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
if HERE not in sys.path:
    sys.path.insert(0, HERE)
from dance_spec_data import BOOKS as BOOK_TEXT

BOOKS = {
    "skeleton": "01-舞蹈动作三段骨架.md",
    "style_base": "02-舞种与身段.md",
    "beat_base": "03-卡点与节拍.md",
    "formation_base": "04-队形与空间.md",
    "lexicon": "05-取词字典用法.md",
    "contract": "06-被上层调用契约.md",
    "styles": "07-舞种风格与节奏档案.md",
    "technique": "08-编舞方法论与动作发展.md",
    "musicality": "09-卡点八拍与音乐性.md",
    "space": "10-队形构图与空间调度.md",
    "camera": "11-舞蹈镜头设计与拍摄方式.md",
    "duet": "12-双人舞编排供料.md",
}
DATAS = {
    "glossary": "glossary.json",
    "beats": "beats.json",
    "styles_data": "styles.json",
    "choreography_data": "choreography.json",
    "camera_data": "camera.json",
}
STAGES = {
    "plan": ("skeleton", "style_base", "styles", "duet", "formation_base", "lexicon"),
    "style": ("style_base", "styles", "duet", "styles_data"),
    "choreography": ("skeleton", "style_base", "beat_base", "formation_base",
                     "technique", "musicality", "space", "camera", "duet", "lexicon",
                     "glossary", "beats", "styles_data", "choreography_data", "camera_data"),
    "technique": ("technique", "choreography_data"),
    "beat": ("beat_base", "musicality", "beats", "choreography_data"),
    "formation": ("formation_base", "space", "duet", "choreography_data"),
    "camera": ("camera", "camera_data", "contract"),
    "storyboard": ("skeleton", "beat_base", "formation_base", "musicality",
                   "space", "camera", "duet", "contract", "camera_data"),
    "h3_prompt": ("skeleton", "beat_base", "formation_base", "musicality", "space",
                  "camera", "lexicon", "contract", "glossary", "beats", "camera_data"),
    "terms": tuple(DATAS),
    "query": ("lexicon", "glossary", "beats", "styles_data", "choreography_data", "camera_data"),
    "public": tuple(BOOKS) + tuple(DATAS),
    "full": tuple(BOOKS) + tuple(DATAS),
}
CONTRACT = {
    "程序": "load_dance_feed.py",
    "职责": "舞蹈动作编排与镜头设计公共供料层，供所有视频产线涉及舞蹈镜时直读",
    "真相源": "fxai-dance-design/scripts/dance_spec_data.py + data/glossary,beats,styles,choreography,camera.json",
    "供料方式": sorted(STAGES),
    "取数": "python <fxai-dance-design>/scripts/load_dance_feed.py <供料方式> [--query 关键词]",
    "验真": "--stamp <供料方式> <项目> / --check-stamp <供料方式> <项目>",
}


def _read(path):
    with io.open(path, encoding="utf-8") as f:
        return f.read()


def _data_json(name):
    return json.loads(_read(os.path.join(DATA, name)))


def _source_text(key):
    return BOOK_TEXT[key] if key in BOOKS else _read(os.path.join(DATA, DATAS[key]))


def fingerprint(stage):
    keys = STAGES.get(stage)
    if keys is None:
        return ""
    parts = ["%s:%s" % (k, hashlib.sha256(_source_text(k).encode("utf-8")).hexdigest()[:16]) for k in keys]
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()[:16]


def _data_block(name):
    d = _data_json(DATAS[name])
    return "### %s\n\n```json\n%s\n```" % (DATAS[name], json.dumps(d, ensure_ascii=False, indent=2))


def render(stage, query=""):
    keys = STAGES.get(stage)
    if keys is None:
        return ""
    out = [BOOK_TEXT[k].strip() if k in BOOKS else _data_block(k) for k in keys]
    if stage == "query" and query:
        res = subprocess.run(
            [sys.executable, os.path.join(HERE, "dance_route.py"), "glossary", "--query", query],
            capture_output=True, text=True, encoding="utf-8", errors="replace")
        hits = []
        styles = _data_json("styles.json").get("styles", [])
        for s in styles:
            blob = " ".join([s.get("name", "")] + list(s.get("keywords") or []))
            if query in blob or any(w in blob for w in query.split()):
                hits.append(s)
        out.append("### 检索 %s\n\n```text\n%s\n```" % (
            query, (res.stdout or res.stderr).strip()))
        if hits:
            out.append("### 舞种命中\n\n```json\n%s\n```" % (
                json.dumps(hits, ensure_ascii=False, indent=2)))
    return "\n\n".join(out)


def stamp_path(stage, project):
    return os.path.join(project, ".workbuddy", "dance-feed-loaded-%s.json" % stage)


def cmd_stamp(stage, project):
    path = stamp_path(stage, project)
    d = os.path.dirname(path)
    if not os.path.isdir(d):
        os.makedirs(d)
    payload = {
        "stage": stage, "fingerprint": fingerprint(stage),
        "source": "fxai-dance-design/scripts/load_dance_feed.py", "keys": list(STAGES[stage]),
    }
    with io.open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2) + "\n")
    print("已写入舞蹈供料加载凭据：" + path)
    return 0


def cmd_check_stamp(stage, project):
    path = stamp_path(stage, project)
    if not os.path.isfile(path):
        print("FAIL 缺舞蹈供料加载凭据：%s —— 本环节开工必须先 --stamp" % path, file=sys.stderr)
        return 1
    try:
        with io.open(path, encoding="utf-8") as f:
            data = json.load(f)
    except Exception as exc:
        print("FAIL 凭据不可解析：%s" % exc, file=sys.stderr)
        return 1
    want = fingerprint(stage)
    if data.get("fingerprint") != want:
        print("FAIL 舞蹈供料指纹不一致（需重跑 --stamp）：凭据 %s / 当前 %s"
              % (data.get("fingerprint"), want), file=sys.stderr)
        return 1
    print("PASS 舞蹈供料 %s 已加载（指纹 %s）" % (stage, want))
    return 0


def validate():
    errs = []
    for k in BOOKS:
        if k not in BOOK_TEXT:
            errs.append("缺正文真源：%s" % k)
    for k in DATAS:
        p = os.path.join(DATA, DATAS[k])
        if not os.path.isfile(p):
            errs.append("缺真源：%s" % p)
        else:
            try:
                _data_json(DATAS[k])
            except Exception as exc:
                errs.append("资料不可解析 %s：%s" % (DATAS[k], exc))
    for stage, keys in STAGES.items():
        for k in keys:
            if k not in BOOKS and k not in DATAS:
                errs.append("供料方式 %s 引用未定义资料键 %s" % (stage, k))
    if errs:
        for e in errs:
            print("FAIL " + e, file=sys.stderr)
        return 1
    print("PASS 舞蹈供料层自检通过：%d 册正文 + %d 份数据，%d 种供料方式。"
          % (len(BOOKS), len(DATAS), len(STAGES)))
    return 0


def main():
    ap = argparse.ArgumentParser(description="舞蹈公共供料层加载器")
    ap.add_argument("stage", nargs="?", choices=sorted(STAGES), help="供料方式")
    ap.add_argument("--query", default="", help="query 供料的舞蹈关键词")
    ap.add_argument("--contract", action="store_true")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--validate", action="store_true")
    ap.add_argument("--stamp", nargs=2, metavar=("供料方式", "项目根"))
    ap.add_argument("--check-stamp", nargs=2, metavar=("供料方式", "项目根"))
    a = ap.parse_args()
    if a.contract:
        print(json.dumps(CONTRACT, ensure_ascii=False, indent=2))
        return 0
    if a.list:
        print(json.dumps({"资料册": BOOKS, "程序数据": DATAS, "供料方式": STAGES},
                         ensure_ascii=False, indent=2))
        return 0
    if a.validate:
        return validate()
    if a.stamp:
        return cmd_stamp(a.stamp[0], os.path.abspath(a.stamp[1]))
    if a.check_stamp:
        return cmd_check_stamp(a.check_stamp[0], os.path.abspath(a.check_stamp[1]))
    if not a.stage:
        ap.error("缺供料方式")
        return 2
    print(render(a.stage, a.query))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
