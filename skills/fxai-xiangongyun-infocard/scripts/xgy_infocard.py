#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""仙宫云信息贴片（独立单点工具，全视频产线通用）。

输入任意一条原始视频（成片 / 母版 / 原片对比.mp4 均可），输出同目录：
    成片_<宽>x<高>_仙宫云.mp4
命名规则唯一登记入口：fxai-standard/scripts/video_chain_naming.py::final_video_xgy。

口径：
- 贴片是独立一层，叠在「已铺封面的成片」之上；成片本身不含仙宫云信息贴片；
- 输出必须是 MP4（H.264/AAC，≤1800 kbps，+faststart），并回读 AIGC 隐式标识；
  **不重复叠右下角 AI 角标**（原片成片已叠过，贴片环节继承即可）；
- 三拍文案与循环节拍取 fxai-title-card 模板 xiangongyun-loop.json（T-02）；
- 从第一帧 0.000s 起贴（--start 0），9 拍 3 组循环、7s ON／1.5s OFF、左右交替；
- 字体走仙宫云默认样式（得意黑 SmileySans-Oblique + NotoSansSC-VF 字重实例化），
  字号走 cardkit.TIERS 标准档，绝不自行放大；锚点按画幅等比适配；
- 分辨率字号适配：按视频**高度**判断——高 < 800（全局阈值 `fxai-common/screen_size.py::SHORT_EDGE_SMALL`，
  含 768）的横屏小分辨率，整档字号与边距缩到原档的 2/3（即减少 1/3）；高 ≥ 800 保持标准档不变。

用法：
  python xgy_infocard.py <视频路径或项目目录> [--source 相对路径] [--kind general|replace]
                         [--start 0] [--crf 21] [--out 文件名] [--verify] [--json]
"""
import argparse
import glob
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILLS = os.path.dirname(os.path.dirname(HERE))
TITLE_SCRIPTS = os.path.join(SKILLS, "fxai-title-card", "scripts")
XGY_STEPS = os.path.join(SKILLS, "fxai-title-card", "templates", "xiangongyun-loop.json")
XC_VF = os.environ.get("FXAI_XGY_VF_DIR", "")
for p in (TITLE_SCRIPTS, os.path.join(SKILLS, "fxai-common"),
          os.path.join(SKILLS, "fxai-standard", "scripts")):
    if p not in sys.path:
        sys.path.insert(0, p)

import aigc_mark
import screen_size as SS
import video_chain_naming as NAMING


def _py():
    try:
        p = os.path.join(os.path.expanduser("~"), ".workbuddy", "fxai_global.json")
        exe = (json.load(open(p, encoding="utf-8")) or {}).get("python_exe")
        if exe and os.path.isfile(exe):
            return exe
    except Exception:
        pass
    return sys.executable


def _run(cmd, cwd=None):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def _probe(path):
    rc, out = _run(["ffprobe", "-v", "error", "-select_streams", "v:0",
                    "-show_entries", "stream=width,height:format=duration",
                    "-of", "json", path])
    if rc:
        raise RuntimeError("ffprobe 失败：%s" % out[-400:])
    d = json.loads(out)
    st = d["streams"][0]
    return float(d["format"]["duration"]) or 20.0, int(st["width"]), int(st["height"])


def _resolve_input(target, source=""):
    """入参可以是视频文件，也可以是项目目录（按标准命名优先找成片）。"""
    if os.path.isfile(target):
        return os.path.abspath(target)
    if not os.path.isdir(target):
        raise RuntimeError("找不到输入视频或项目目录：%s" % target)
    project = os.path.abspath(target)
    if source:
        p = os.path.join(project, source)
        if not os.path.isfile(p):
            raise RuntimeError("指定母版不存在：%s" % source)
        return p
    pat = NAMING.pattern("final_video").replace("{w}", "*").replace("{h}", "*")
    hits = sorted(glob.glob(os.path.join(project, pat)))
    if hits:
        return hits[-1]
    for name in ("原片对比.mp4", "成片.mp4", "母版.mp4"):
        p = os.path.join(project, name)
        if os.path.isfile(p):
            return p
    raise RuntimeError("项目根未找到标准成片或母版：%s" % project)


def _timeline(total, tmp, kind="general", start=0.0):
    """≤30s 三拍等分一次排完；>30s 交 make_loop_timeline 循环排法。"""
    tl = os.path.join(tmp, "timeline.json")
    if total <= 30.0:
        steps = json.load(open(XGY_STEPS, encoding="utf-8"))["steps"]
        t = total / 3.0
        beats = []
        for i, s in enumerate(steps, 1):
            sub = (s.get("sub_by_kind") or {}).get(kind) or s.get("sub", "")
            beats.append({"i": i, "start": round(start + (i - 1) * t, 2),
                          "end": round(start + i * t, 2) if i < 3 else round(total, 2),
                          "title": s["title"], "sub": sub, "foot": "",
                          "side": "left" if i % 2 else "right"})
        json.dump({"total": total, "beats": beats},
                  open(tl, "w", encoding="utf-8", newline="\n"), ensure_ascii=False, indent=2)
        return tl, "三拍一次排完"
    rc, out = _run([_py(), os.path.join(TITLE_SCRIPTS, "make_loop_timeline.py"),
                    "--steps", XGY_STEPS, "--kind", kind, "--total", "%.6f" % total,
                    "--start", str(start), "--out", tl])
    if rc:
        raise RuntimeError("循环时间轴失败：%s" % out[-500:])
    return tl, "多拍循环"


SMALL_SCALE = 2.0 / 3.0  # 缩到原档 2/3（减少 1/3）；小尺寸阈值取 screen_size.SHORT_EDGE_SMALL(800)
_TIER_KEYS = ("title", "title_long", "sub", "sub_v", "foot", "foot_v",
              "top_y", "bottom_pad", "side_x", "side_y", "gap_sub", "gap_foot")


def _tier(w, h, base):
    """贴片字号档：高 < 800（含 768，全局阈值 screen_size.SHORT_EDGE_SMALL）整档缩到 2/3；高 ≥ 800 保持原档。"""
    if not SS.is_small_height(h):
        return base
    T = dict(base)
    for k in _TIER_KEYS:
        T[k] = max(2, int(round(T[k] * SMALL_SCALE)))
    T["stroke"] = max(2, int(round(T["stroke"] * SMALL_SCALE)))
    T["name"] = "%s×2/3" % base.get("name", "")
    return T


def _make_cards(tl, w, h, tmp):
    """默认字体样式出卡 + 标准锚点对齐（高 < 800 整档缩 2/3，其余不调字号）。"""
    if XC_VF:
        sys.path.insert(0, XC_VF)
        import gen_cards_vf  # noqa: F401  内存实例化默认得意黑＋NotoSansSC-VF 字重

    import cardkit as K
    import gen_cards
    import align_titles

    beats = K.load_timeline(tl, None)
    raw = os.path.join(tmp, "titles_raw")
    cards = os.path.join(tmp, "titles")
    T = _tier(w, h, K.tier_for(w, h))
    gen_cards.make_cards(beats, w, h, raw, "auto", tier=T)

    left = T["side_x"]
    top = min(T["side_y"], int(round(T["side_y"] * min(w, h) / 704.0)))
    argv = sys.argv
    sys.argv = ["align_titles.py", "--src", raw, "--out", cards, "--size", "%dx%d" % (w, h),
                "--left", str(left), "--top", str(top), "--timeline", tl]
    try:
        align_titles.main()
    finally:
        sys.argv = argv
    return cards, beats, T


def _overlay_raw(video, cards, beats, out_raw, crf=21):
    import overlay_cards
    overlay_cards.overlay(video, cards, beats, out_raw, crf)


def _package(video, out_raw, out_path, w, h, crf):
    """交付编码直接复用已封装技能 fxai-video-postprocess（不铺封面、AI 角标、AIGC、≤1800k MP4）。"""
    pp_scripts = os.path.join(SKILLS, "fxai-video-postprocess", "scripts")
    if pp_scripts not in sys.path:
        sys.path.insert(0, pp_scripts)
    import post_process as PP
    srt = os.path.join(os.path.dirname(out_raw), "empty.srt")
    open(srt, "w", encoding="utf-8").write("\n")
    PP.post_process(out_raw, srt, out_path, name=os.path.splitext(os.path.basename(video))[0],
                    template="normal", cover_auto=False, no_cover=True, mark=False,
                    cover_dir=os.path.dirname(video))
    return aigc_mark.verify(out_path)


def make(target, source="", kind="general", start=0.0, out_name="", crf=21):
    video = _resolve_input(target, source)
    total, w, h = _probe(video)
    name = out_name or NAMING.final_video_xgy(w, h)
    if not name.lower().endswith(".mp4"):
        raise ValueError("仙宫云信息贴片产物必须是 MP4：%s" % name)
    out_path = os.path.join(os.path.dirname(video), name)
    tmp = os.path.join(os.path.dirname(video), "_tmp", "xgy_infocard")
    os.makedirs(tmp, exist_ok=True)
    try:
        tl, mode = _timeline(total, tmp, kind, start)
        cards, beats, T = _make_cards(tl, w, h, tmp)
        out_raw = os.path.join(tmp, "overlay_raw.mp4")
        _overlay_raw(video, cards, beats, out_raw, crf)
        tags = _package(video, out_raw, out_path, w, h, crf)
        return {"ok": True, "母版": os.path.basename(video), "成片": name,
                "时长": round(total, 3), "画幅": "%dx%d" % (w, h),
                "字号档": T.get("name", ""), "排法": mode, "首拍": beats[0]["start"],
                "AIGC": tags.get("AIGC", "")}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        parent = os.path.dirname(tmp)
        if os.path.isdir(parent) and not os.listdir(parent):
            os.rmdir(parent)


def verify(target, source="", out_name=""):
    video = _resolve_input(target, source)
    _t, w, h = _probe(video)
    name = out_name or NAMING.final_video_xgy(w, h)
    p = os.path.join(os.path.dirname(video), name)
    if not os.path.isfile(p):
        raise RuntimeError("贴片产物缺失：%s" % name)
    tags = aigc_mark.verify(p)
    vt, vw, vh = _probe(video)
    ot, ow, oh = _probe(p)
    if (vw, vh) != (ow, oh):
        raise RuntimeError("贴片画幅与母版不符：%dx%d vs %dx%d" % (ow, oh, vw, vh))
    if abs(vt - ot) > 0.5:
        raise RuntimeError("贴片时长与母版不符：%.3f vs %.3f" % (ot, vt))
    return {"ok": True, "成片": name, "规格": "%dx%d" % (ow, oh),
            "时长": round(ot, 3), "验收": "MP4、AIGC 合规、帧长与母版一致"}


def main(argv=None):
    argv = argv if argv is not None else sys.argv[1:]
    ap = argparse.ArgumentParser(description="仙宫云信息贴片（独立单点工具）")
    ap.add_argument("target", help="原始视频路径或项目目录")
    ap.add_argument("--source", default="", help="项目目录内母版相对路径")
    ap.add_argument("--kind", choices=["general", "replace"], default="general")
    ap.add_argument("--start", type=float, default=0.0, help="首拍起点秒，默认 0（第一帧）")
    ap.add_argument("--crf", type=int, default=21, help="叠层中间编码质量")
    ap.add_argument("--out", default="", help="输出文件名，默认 成片_<宽>x<高>_仙宫云.mp4")
    ap.add_argument("--verify", action="store_true", help="只读验收已有贴片")
    ap.add_argument("--json", action="store_true", help="机器可读输出")
    a = ap.parse_args(argv)
    try:
        r = (verify(a.target, a.source, a.out) if a.verify
             else make(a.target, a.source, a.kind, a.start, a.out, a.crf))
        if a.json:
            print(json.dumps(r, ensure_ascii=False))
        else:
            extra = ("，字号档 %s" % r["字号档"]) if r.get("字号档") else ""
            print("[仙宫云信息贴片] 通过：%s（母版 %s → %s%s）" % (
                r.get("排法", "验收"), r.get("母版", ""), r["成片"], extra))
        return 0
    except Exception as e:
        print("[仙宫云信息贴片] 失败：%s" % e, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
