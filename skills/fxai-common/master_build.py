#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""母版生成统一入口（下载原版 → [超分开关] → 按码率获取表压码率 → 母版_<宽>x<高>.mp4）。

- 默认超分：RelayVSR ×2 超分后按新尺寸压码率 → 母版，替换旧母版。
- --no-upscale：原分辨率按码率获取表压到推荐目标 → 母版。
两条路径的码率数值与编码都走 fxai-common/video_encode.py 与 bitrate_guard.py，
不在本环节另立编码参数。原版_*.mp4 与服务端合并原版保留不动。

用法：
  python -B master_build.py <原版.mp4|项目目录> [--no-upscale] [--audio 128k] [--out-dir DIR]
  python -B master_build.py <项目目录> --json
"""
import argparse
import importlib.util
import json
import os
import shutil
import sys

sys.dont_write_bytecode = True
_HERE = os.path.dirname(os.path.abspath(__file__))
_SKILLS = os.path.dirname(_HERE)
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
for _rel in ("fxai-standard/scripts", "fxai-video-upscale/scripts"):
    _p = os.path.join(_SKILLS, _rel)
    if _p not in sys.path:
        sys.path.insert(0, _p)

import bitrate_guard as _bg  # noqa: E402
import video_encode as _ve  # noqa: E402
import video_chain_naming as _nam  # noqa: E402


def _load_upscale():
    p = os.path.join(_SKILLS, "fxai-video-upscale", "scripts", "video_upscale.py")
    s = importlib.util.spec_from_file_location("video_upscale", p)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


def _resolve_source(path):
    if os.path.isfile(path):
        return os.path.abspath(path)
    if os.path.isdir(path):
        for prefix in ("原版_", "母版_", "成片_"):
            cands = [os.path.join(path, f) for f in os.listdir(path)
                     if f.startswith(prefix) and f.lower().endswith(".mp4")]
            if cands:
                return os.path.abspath(max(cands, key=os.path.getmtime))
    return ""


def _sync_making(out_dir, dst_name):
    mj = os.path.join(out_dir, "制作.json")
    if not os.path.isfile(mj):
        return
    try:
        with open(mj, "r", encoding="utf-8") as f:
            d = json.load(f)
        sz = _ve.probe_size(os.path.join(out_dir, dst_name))
        changed = False
        if d.get("master_video") and d["master_video"] != dst_name:
            d["master_video"] = dst_name
            changed = True
        if sz and d.get("video_size") != [sz[0], sz[1]]:
            d["video_size"] = [sz[0], sz[1]]
            changed = True
        if changed:
            with open(mj, "w", encoding="utf-8", newline="\n") as f:
                f.write(json.dumps(d, ensure_ascii=False, sort_keys=True, indent=2) + "\n")
    except Exception:
        pass


def build(src, out_dir="", upscale=True, audio="128k", seed=42,
          timeout=14400, url="", replace_old=True, dry_run=False):
    """生成母版：原分辨率压码率，或超分后压码率；返回机器可读结果字典。"""
    src = _resolve_source(src)
    if not src or not os.path.isfile(src):
        raise ValueError("找不到本地原版：传入 原版_<宽>x<高>.mp4 或项目目录")
    out_dir = os.path.abspath(out_dir or os.path.dirname(src))
    src_size = _ve.probe_size(src)
    if not src_size:
        raise ValueError("ffprobe 读不到源片尺寸：%s" % src)

    up = _load_upscale() if upscale else None
    work = src
    tmp_file = ""
    if upscale:
        tmp_dir = os.path.join(out_dir, "_tmp")
        os.makedirs(tmp_dir, exist_ok=True)
        if dry_run:
            print("[master] --dry-run 超分：%s → %s/_tmp" % (src, out_dir), flush=True)
            return {"upscaled": True, "dry_run": True, "source": src}
        work = up.upscale(src, out_dir=tmp_dir, seed=seed, timeout=timeout,
                          url=url, name="_up2x_master_src.mp4")
        tmp_file = work

    w, h = _ve.probe_size(work)
    if not (w and h):
        raise ValueError("ffprobe 读不到待编码片尺寸：%s" % work)
    dst_name = _nam.master_video(w, h)
    dst = os.path.join(out_dir, dst_name)
    info = _bg.get(w, h)
    if dry_run:
        print("[master] --dry-run 档位「%s」目标 %d kbps → %s（超分=%s）"
              % (info["tier"], info["target_kbps"], dst, upscale), flush=True)
        return {"upscaled": upscale, "dry_run": True, "source": src,
                "target": dst, "tier": info["tier"], "size": [w, h]}

    in_place = (os.path.abspath(dst) == os.path.abspath(work))
    orig = os.path.join(out_dir, _nam.original_video(src_size[0], src_size[1]))
    if os.path.abspath(orig) != os.path.abspath(src) and not os.path.isfile(orig):
        shutil.copyfile(src, orig)
    encode_to = (dst + ".tmp.mp4") if in_place else dst
    if os.path.isfile(encode_to):
        os.remove(encode_to)

    before = _ve.check_file(work)
    if before["kbps"] <= before["tier_target_kbps"]:
        shutil.copyfile(work, encode_to)
        encoded = False
    else:
        audio_copy = (audio.lower() == "copy")
        audio_bps = None if audio_copy else int(str(audio).lower().replace("k", "")) * 1000
        _ve.encode_delivery_2pass(work, encode_to, audio_copy=audio_copy, audio_bps=audio_bps)
        encoded = True
    if in_place:
        os.replace(encode_to, dst)

    after = _ve.check_file(dst)
    if not after["ok"]:
        raise RuntimeError("母版码率验收未过：%.0f kbps > 档位上限 %.0f kbps"
                           % (after["kbps"], after["limit_kbps"]))

    if tmp_file and os.path.isfile(tmp_file):
        os.remove(tmp_file)
    if replace_old and upscale:
        up.retire_old_master(dst, out_dir, src, src_size)
    _sync_making(out_dir, dst_name)
    return {"upscaled": upscale, "encoded": encoded, "source": src,
            "target": dst, "size": [w, h], "tier": info["tier"],
            "before_kbps": before["kbps"], "kbps": after["kbps"],
            "limit_kbps": after["limit_kbps"], "ok": after["ok"]}


def verify(project, src=None):
    """门禁：本地原版与母版齐备、母版命名与实测尺寸一致、码率过档。

    project 可传项目目录（找 原版_*.mp4），也可直接传源文件路径。
    """
    target = os.path.abspath(project)
    if os.path.isfile(target):
        src = target
        project = os.path.dirname(target)
    else:
        project = target
        src = os.path.abspath(src) if src else _resolve_source(project)
    if not src or not os.path.isfile(src):
        return False, "缺本地原版 原版_<宽>x<高>.mp4"
    origs = [f for f in os.listdir(project)
             if f.startswith("原版_") and f.lower().endswith(".mp4")]
    if not origs:
        return False, "缺保留的原版 原版_<宽>x<高>.mp4"
    masters = [f for f in os.listdir(project)
               if f.startswith("母版_") and f.lower().endswith(".mp4")]
    if not masters:
        return False, "缺母版 母版_<宽>x<高>.mp4（运行 master_build.py 生成）"
    for nm in masters:
        p = os.path.join(project, nm)
        sz = _ve.probe_size(p)
        if sz:
            expect = _nam.master_video(sz[0], sz[1])
            if nm != expect:
                return False, "母版命名与实测尺寸不符：%s，应为 %s" % (nm, expect)
        c = _ve.check_file(p)
        if not c["ok"]:
            return False, "母版码率超限：%s（%.0f > %.0f kbps）" % (nm, c["kbps"], c["limit_kbps"])
    return True, "原版 %s / 母版 %s 均合规" % (os.path.basename(src), "、".join(masters))


def main(argv=None):
    ap = argparse.ArgumentParser(description="母版生成：默认先 2× 超分再压码率，--no-upscale 原分辨率压码率")
    ap.add_argument("source", help="原版 原版_<宽>x<高>.mp4 或项目目录")
    ap.add_argument("--upscale", dest="upscale", action="store_true", help="开启超分（默认已开启，保留兼容）")
    ap.add_argument("--no-upscale", dest="upscale", action="store_false", help="关闭超分，原分辨率压码率")
    ap.set_defaults(upscale=True)
    ap.add_argument("--audio", default="128k", help="音轨：128k / 192k / copy（默认 128k）")
    ap.add_argument("--out-dir", default="", help="母版落点目录（默认原版所在目录）")
    ap.add_argument("--seed", type=int, default=42, help="超分随机种子（默认 42）")
    ap.add_argument("--timeout", type=int, default=14400, help="超分等终态上限秒数")
    ap.add_argument("--url", default="", help="指定 ComfyUI 地址")
    ap.add_argument("--no-replace", action="store_true", help="超分后不自动清掉旧低清母版")
    ap.add_argument("--dry-run", action="store_true", help="只打印路径与档位")
    ap.add_argument("--verify", action="store_true", help="门禁：验原版与母版命名、码率")
    ap.add_argument("--json", action="store_true", help="机器可读输出")
    a = ap.parse_args(argv)
    if a.verify:
        ok, msg = verify(a.source)
        print("%s：%s" % ("PASS" if ok else "FAIL", msg))
        return 0 if ok else 1
    try:
        r = build(a.source, out_dir=a.out_dir, upscale=a.upscale, audio=a.audio,
                  seed=a.seed, timeout=a.timeout, url=a.url,
                  replace_old=not a.no_replace, dry_run=a.dry_run)
    except Exception as e:
        print("失败：%s" % e, file=sys.stderr)
        return 1
    if a.json:
        print(json.dumps(r, ensure_ascii=False, indent=2))
    elif not r.get("dry_run"):
        print("母版：%s（%s，超分=%s，%.0f kbps → %.0f kbps，档位「%s」，上限 %.0f kbps）"
              % (r["target"], "%dx%d" % tuple(r["size"]), r["upscaled"],
                 r["before_kbps"], r["kbps"], r["tier"], r["limit_kbps"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
