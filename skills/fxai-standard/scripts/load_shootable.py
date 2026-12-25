#!/usr/bin/env python
# -*- coding: utf-8 -*-
from __future__ import print_function

import argparse
import hashlib
import io
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from shootable_data import SPEC, LABELS, RULES

KEY = "public"
_DIALOG_RE = re.compile(r"<d>[^<]*</d>")
_NARRATION_RE = re.compile(r"<[^<>]{1,40}>")


def available():
    return [KEY]


def get(key=KEY):
    if key != KEY:
        raise RuntimeError("规范键缺失于 shootable_data.SPEC：%s（可用 %s）"
                           % (key, " / ".join(available())))
    return SPEC


def fingerprint(key=KEY):
    return hashlib.sha256(get(key).encode("utf-8")).hexdigest()[:16]


def _strip(text):
    text = _DIALOG_RE.sub("", text or "")
    return _NARRATION_RE.sub("", text)


def audit(text, label=""):
    bad = []
    for no, ln in enumerate((text or "").splitlines(), 1):
        probe = _strip(ln)
        if not probe.strip():
            continue
        for key, rule in RULES.items():
            for m in rule["pattern"].finditer(probe):
                scope = rule["scope"]
                if scope:
                    present = bool(scope.search(probe))
                    if rule.get("scope_mode") == "require" and not present:
                        continue
                    if rule.get("scope_mode") != "require" and present:
                        continue
                where = ("%s 第%d行" % (label, no)) if label else ("第%d行" % no)
                bad.append("%s 文学化概括「%s」（%s）——%s"
                           % (where, m.group(0), rule["label"], rule["fix"]))
                break
    return bad


def _stamp_path(project):
    return os.path.join(project, ".workbuddy", "film-spec-loaded-shootable.json")


def cmd_stamp(project):
    path = _stamp_path(project)
    d = os.path.dirname(path)
    if not os.path.isdir(d):
        os.makedirs(d)
    payload = {"key": KEY, "label": LABELS[KEY], "fingerprint": fingerprint(),
               "source": "fxai-standard/scripts/load_shootable.py"}
    with io.open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2) + "\n")
    print("已写入规范加载凭据：" + path)
    return 0


def cmd_check_stamp(project):
    path = _stamp_path(project)
    if not os.path.isfile(path):
        print("FAIL 缺少规范加载凭据：%s —— 本环节开工必须先跑 --stamp" % path, file=sys.stderr)
        return 1
    try:
        with io.open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception as exc:
        print("FAIL 凭据不可解析：%s" % exc, file=sys.stderr)
        return 1
    want = fingerprint()
    if data.get("fingerprint") != want:
        print("FAIL 规范指纹不一致（规范已更新，需重跑 --stamp）：凭据 %s / 当前 %s"
              % (data.get("fingerprint"), want), file=sys.stderr)
        return 1
    print("PASS 规范 %s（%s）已加载，指纹 %s" % (KEY, LABELS[KEY], want))
    return 0


def selftest():
    cases = [
        ("画面正中深棕桌子齐腰与尽头投影幕；", True),
        ("后巷空荡气氛压抑，冷蓝夜色；", True),
        ("一间豪华的会议室，陈设考究；", True),
        ("她留着齐肩短发；", False),
        ("中景，腰部以上，人物站着说话；", False),
        ("桌子在画面下方，桌沿压住人物小臂，顶光照出木纹；", False),
        ("<d>[Chinese]这桌子齐腰高。</d>", False),
    ]
    ok = True
    for text, want in cases:
        got = bool(audit(text))
        if got != want:
            ok = False
            print("FAIL want=%s got=%s : %s" % (want, got, text))
        else:
            print("PASS %s : %s" % ("拦" if want else "过", text))
    return 0 if ok else 1


def main():
    p = argparse.ArgumentParser(description="画面描述可拍规范加载器（公共库）")
    p.add_argument("keys", nargs="*", help="要输出的规范键，public")
    p.add_argument("--list", action="store_true")
    p.add_argument("--stamp", metavar="项目根")
    p.add_argument("--check-stamp", metavar="项目根")
    p.add_argument("--check-text", metavar="文本文件")
    p.add_argument("--selftest", action="store_true")
    a = p.parse_args()
    if a.list:
        for k in available():
            print("%s  %-22s 指纹 %s" % (k, LABELS[k], fingerprint(k)))
        return 0
    if a.stamp:
        return cmd_stamp(a.stamp)
    if a.check_stamp:
        return cmd_check_stamp(a.check_stamp)
    if a.selftest:
        return selftest()
    if a.check_text:
        with io.open(a.check_text, encoding="utf-8") as f:
            bad = audit(f.read(), label=os.path.basename(a.check_text))
        for item in bad:
            print("[FAIL] " + item)
        print("----")
        print("%s: 命中 %d" % (os.path.basename(a.check_text), len(bad)))
        return 1 if bad else 0
    if not a.keys:
        p.print_help()
        return 2
    print("===== 画面描述可拍规范已加载 · %s =====" % " + ".join(a.keys))
    print("（本输出即规范全文，直接消费，不必再翻手册）\n")
    print("\n\n".join(get(k) for k in a.keys))
    return 0


if __name__ == "__main__":
    sys.exit(main())
