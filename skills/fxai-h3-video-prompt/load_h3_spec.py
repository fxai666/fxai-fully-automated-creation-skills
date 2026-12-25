#!/usr/bin/env python
# -*- coding: utf-8 -*-
import argparse
import hashlib
import importlib
import io
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(HERE, "scripts")
SPECS_DIR = os.path.join(DATA_DIR, "specs")
for p in (DATA_DIR, SPECS_DIR):
    if p not in sys.path:
        sys.path.insert(0, p)

from h3_spec_data import LABEL, TEXT, TRANSLATION

KEY = "h3-writing"
_CACHE = {}


def keys():
    if not os.path.isdir(SPECS_DIR):
        return []
    out = []
    for fn in sorted(os.listdir(SPECS_DIR)):
        if fn.startswith("spec_") and fn.endswith(".py"):
            out.append(fn[5:-3])
    return out


def _load(key):
    if key in _CACHE:
        return _CACHE[key]
    mod = importlib.import_module("spec_" + key)
    _CACHE[key] = (mod.LABEL, mod.TEXT)
    return _CACHE[key]


def get(key=None):
    if key is None:
        return TEXT
    if key == "all":
        return "\n\n".join("===== %s =====\n%s" % (k, get(k)[1].rstrip()) for k in keys())
    return _load(key)[1]


def label(key=None):
    return LABEL if key is None else _load(key)[0]


def fingerprint(key=None):
    payload = get(key) + (json.dumps(TRANSLATION, ensure_ascii=False, sort_keys=True) if key is None else "")
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def all_fingerprints():
    d = {KEY: fingerprint()}
    for k in keys():
        d[k] = fingerprint(k)
    return d


def _stamp_path(project):
    return os.path.join(project, ".workbuddy", "h3-spec-loaded-%s.json" % KEY)


def cmd_stamp(project):
    path = _stamp_path(project)
    d = os.path.dirname(path)
    if not os.path.isdir(d):
        os.makedirs(d)
    payload = {
        "key": KEY, "label": LABEL, "fingerprint": fingerprint(),
        "specs": all_fingerprints(),
        "source": "fxai-h3-video-prompt/load_h3_spec.py",
    }
    with io.open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2) + "\n")
    print("已写入规范加载凭据：" + path)
    return 0


def cmd_check_stamp(project):
    path = _stamp_path(project)
    if not os.path.isfile(path):
        print("FAIL 缺少规范加载凭据：%s" % path, file=sys.stderr)
        return 1
    try:
        with io.open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception as exc:
        print("FAIL 凭据不可解析：%s" % exc, file=sys.stderr)
        return 1
    want = all_fingerprints()
    got = data.get("specs")
    if isinstance(got, dict):
        for k, v in want.items():
            if got.get(k) != v:
                print("FAIL 规范指纹不一致（需重跑 --stamp）：%s 凭据 %s / 当前 %s"
                      % (k, got.get(k), v), file=sys.stderr)
                return 1
    elif data.get("fingerprint") != want[KEY]:
        print("FAIL 规范指纹不一致（需重跑 --stamp）：凭据 %s / 当前 %s"
              % (data.get("fingerprint"), want[KEY]), file=sys.stderr)
        return 1
    print("PASS 规范 %s（%s）及 %d 册已加载，主指纹 %s"
          % (KEY, LABEL, len(keys()), want[KEY]))
    return 0


def main():
    p = argparse.ArgumentParser(description="H3 规范程序化加载器")
    p.add_argument("key", nargs="?", help="册号（01-09 / all），缺省输出主规范与转译表")
    p.add_argument("--list", action="store_true")
    p.add_argument("--stamp", metavar="项目根")
    p.add_argument("--check-stamp", metavar="项目根")
    a = p.parse_args()
    if a.list:
        for k, v in all_fingerprints().items():
            print("%-14s 指纹 %s" % (k, v))
        return 0
    if a.stamp:
        return cmd_stamp(a.stamp)
    if a.check_stamp:
        return cmd_check_stamp(a.check_stamp)
    if a.key:
        sys.stdout.write("===== H3 规范 %s · 指纹 %s =====\n\n"
                         % (a.key if a.key != "all" else "全册", fingerprint(None if a.key == "all" else a.key)))
        sys.stdout.write(get(a.key).rstrip() + "\n")
        return 0
    print("===== H3 提示词写作规范已加载 · 指纹 %s =====" % fingerprint())
    print("（本输出即规范全文，直接消费，不必再翻手册）\n")
    print(get().rstrip())
    print("\n----- 转译表（创作层统一单位 → 目标模型词表）-----")
    print(json.dumps(TRANSLATION, ensure_ascii=False, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
