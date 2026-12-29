#!/usr/bin/env python
# -*- coding: utf-8 -*-
import argparse
import hashlib
import io
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import dance_spec_data as D  # noqa: E402


def fingerprint(key):
    return hashlib.sha256(D.SPEC[key].encode("utf-8")).hexdigest()[:16]


def stamp_path(key, project):
    return os.path.join(project, ".workbuddy", "dance-spec-loaded-%s.json" % key)


def cmd_stamp(key, project):
    path = stamp_path(key, project)
    d = os.path.dirname(path)
    if not os.path.isdir(d):
        os.makedirs(d)
    payload = {"stage": key, "fingerprint": fingerprint(key),
               "source": "fxai-dance-video/scripts/load_dance_spec.py"}
    with io.open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2) + "\n")
    print("已写入舞蹈成片规范加载凭据：" + path)
    return 0


def cmd_check_stamp(key, project):
    path = stamp_path(key, project)
    if not os.path.isfile(path):
        print("FAIL 缺规范加载凭据：%s" % path, file=sys.stderr)
        return 1
    try:
        with io.open(path, encoding="utf-8") as f:
            data = json.load(f)
    except Exception as exc:
        print("FAIL 凭据不可解析：%s" % exc, file=sys.stderr)
        return 1
    if data.get("fingerprint") != fingerprint(key):
        print("FAIL 规范指纹不一致（需重跑 --stamp）", file=sys.stderr)
        return 1
    print("PASS 舞蹈成片规范 %s 已加载（指纹 %s）" % (key, fingerprint(key)))
    return 0


def main():
    ap = argparse.ArgumentParser(description="舞蹈成片产线规范加载器")
    ap.add_argument("stage", nargs="?", choices=list(D.STAGES))
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--validate", action="store_true")
    ap.add_argument("--stamp", nargs=2, metavar=("环节", "项目根"))
    ap.add_argument("--check-stamp", nargs=2, metavar=("环节", "项目根"))
    a = ap.parse_args()
    if a.list:
        print(json.dumps({"册": list(D.STAGES), "生产管线": D.PIPELINES,
                          "默认": D.DEFAULT_PIPELINE}, ensure_ascii=False, indent=2))
        return 0
    if a.validate:
        errs = [k for k, v in D.SPEC.items() if not v.strip()]
        if errs:
            print("FAIL 空规范册：" + ",".join(errs), file=sys.stderr)
            return 1
        print("PASS 舞蹈成片规范自检通过：%d 册，%d 种生产管线。"
              % (len(D.SPEC), len(D.PIPELINES)))
        return 0
    if a.stamp:
        return cmd_stamp(a.stamp[0], os.path.abspath(a.stamp[1]))
    if a.check_stamp:
        return cmd_check_stamp(a.check_stamp[0], os.path.abspath(a.check_stamp[1]))
    if not a.stage:
        ap.error("缺环节")
        return 2
    print(D.SPEC[a.stage])
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
