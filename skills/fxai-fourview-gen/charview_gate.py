# -*- coding: utf-8 -*-
"""角色图门禁：核对角色规格的视觉结论与服务端成品内容。

用法：python charview_gate.py <项目目录>
退出码 0=通过，1=失败。
"""
import os
import sys
import json
import hashlib
import tempfile

_SKILL = os.path.dirname(os.path.abspath(__file__))
_WF = os.path.join(_SKILL, "..", "fxai-workflow")
_STD_SCRIPTS = os.path.join(_SKILL, "..", "fxai-standard", "scripts")
for _p in (_WF, _STD_SCRIPTS):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import comfy_client as C
import project_assets


def md5(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def rel_token(rel):
    r = str(rel).replace("\\", "/")
    if "|" in r or r.startswith("image/"):
        return r
    parts = r.split("/", 1)
    return "image/" + parts[0] + "|" + parts[1] if len(parts) == 2 else "image|" + r


def audit(project):
    fails = []
    rels = project_assets.get(project, "char_rels")
    if not rels:
        return ["制作.json.assets.char_rels 为空，角色图环节未落定成品"]
    for i, rel in enumerate(rels, 1):
        sp = os.path.join(project, "assets", "角色规格", "%03d.json" % i)
        if not os.path.isfile(sp):
            fails.append("角色%d 缺少 assets/角色规格/%03d.json" % (i, i))
            continue
        try:
            spec = json.load(open(sp, encoding="utf-8"))
        except (OSError, ValueError) as e:
            fails.append("角色%d 规格解析失败：%s" % (i, e))
            continue
        if spec.get("rel") != rel:
            fails.append("角色%d 规格 rel=%r 与 制作.json.assets=%r 不一致"
                         % (i, spec.get("rel"), rel))
        ia = spec.get("image_audit") or {}
        for k in ("prompt_match", "no_modern_items"):
            if ia.get(k) is not True:
                fails.append("角色%d image_audit.%s 未确认为 true" % (i, k))
        if not ia.get("verified_by") or not ia.get("verified_at"):
            fails.append("角色%d 视觉核对缺少 verified_by / verified_at" % i)
        want = spec.get("image_md5")
        if not want:
            fails.append("角色%d 规格缺少 image_md5" % i)
            continue
        tmp = os.path.join(tempfile.gettempdir(),
                           "fxai_charview_gate_%d.png" % i)
        try:
            C._download(rel_token(rel), tmp, timeout=600)
        except Exception as e:
            fails.append("角色%d 服务端成品下载失败：%s" % (i, e))
            continue
        try:
            got = md5(tmp)
        except OSError as e:
            fails.append("角色%d 服务端成品读取失败：%s" % (i, e))
            continue
        finally:
            if os.path.isfile(tmp):
                os.remove(tmp)
        if got != want:
            fails.append("角色%d 服务端成品内容不符：规格 md5=%s，服务端 md5=%s"
                         % (i, want[:12], got[:12]))
    return fails


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if len(sys.argv) < 2:
        print("用法：python charview_gate.py <项目目录>")
        raise SystemExit(2)
    bad = audit(sys.argv[1])
    if bad:
        print("[角色图门禁] FAIL")
        for s in bad:
            print("  ✗ %s" % s)
        raise SystemExit(1)
    print("[角色图门禁] PASS —— 角色图规格、视觉核对与服务端成品内容一致")
