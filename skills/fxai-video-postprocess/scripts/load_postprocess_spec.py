SKILL = 'fxai-video-postprocess'

#!/usr/bin/env python
# -*- coding: utf-8 -*-
import argparse
import hashlib
import importlib.util
import io
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SPECS_DIR = os.path.join(os.path.dirname(HERE), "specs")


def available():
    return sorted(f[5:-3] for f in os.listdir(SPECS_DIR)
                  if f.startswith("spec_") and f.endswith(".py"))


def load(key):
    p = os.path.join(SPECS_DIR, "spec_%s.py" % key)
    if not os.path.isfile(p):
        raise RuntimeError("规范册不存在：%s（可用 %s）" % (key, " / ".join(available())))
    s = importlib.util.spec_from_file_location("spec_%s" % key, p)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m.LABEL, m.TEXT


def fingerprint(key):
    return hashlib.sha256(load(key)[1].encode("utf-8")).hexdigest()[:16]


def stamp(key, project, flag):
    path = os.path.join(project, ".workbuddy", "%s-spec-loaded-%%s.json" % SKILL)
    if flag == "write":
        label, _ = load(key)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with io.open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps({"key": key, "label": label,
                                "fingerprint": fingerprint(key),
                                "source": "%s/scripts/load_%s_spec.py" % (SKILL, chr(39)+chr(39))},
                               ensure_ascii=False, sort_keys=True, indent=2) + "\n")
        print(path)
        return 0
    if not os.path.isfile(path):
        print("FAIL 缺加载凭据：" + path, file=sys.stderr)
        return 1
    d = json.load(io.open(path, encoding="utf-8"))
    if d.get("fingerprint") != fingerprint(key):
        print("FAIL 规范指纹已变：" + path, file=sys.stderr)
        return 1
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("key", nargs="?", help="册号（可用 --list 查看）")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--fingerprint", action="store_true")
    ap.add_argument("--stamp", choices=("write", "check"))
    ap.add_argument("--project", default="")
    a = ap.parse_args(argv)
    if a.list:
        for k in available():
            print("%s  %s" % (k, load(k)[0]))
        return 0
    if not a.key:
        ap.error("缺册号")
    if a.stamp:
        if not a.project:
            ap.error("--stamp 需 --project")
        return stamp(a.key, a.project, a.stamp)
    label, text = load(a.key)
    if a.fingerprint:
        print(fingerprint(a.key))
        return 0
    print(text.rstrip())
    return 0


if __name__ == "__main__":
    sys.exit(main())
