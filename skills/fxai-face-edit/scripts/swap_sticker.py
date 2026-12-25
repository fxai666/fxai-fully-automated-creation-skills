#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""角色替换任务链 · 仙宫云信息贴片节点（按需环节，T-01 多段循环引导卡）。

把仙宫云三拍推广信息（仙宫云/镜像广场/全自动镜像）叠到角色替换成片上：
- 母版默认取项目根「原片对比.mp4」（横版分屏），缺失则取「成片.mp4」；
- 成片命名 = 母版去扩展名 + "_仙宫云.mp4"（如 原片对比_仙宫云.mp4），与母版同目录；
- 模板硬约束（fxai-title-card T-01）：≤30s 三拍一次排完；>30s 走多拍循环
  （parsed 由 make_loop_timeline 排：一拍 7s、留白 1.5s、相邻交替）；
- 画幅自动适配：横版左右侧栏竖排、竖版顶部横排（--position auto）；
- 卡片由 gen_cards.py 用得意黑字体现出（不依赖外部卡库），本机缺字体时回退到
  项目内已有 titles 卡组；
- 全程程序化：出卡→叠片→AIGC 隐式标识→回读验收→登记交付清单。

用法：
  python swap_sticker.py <项目目录>                    # 贴片（默认母版 原片对比.mp4）
  python swap_sticker.py <项目目录> --source 成片.mp4   # 指定母版
  python swap_sticker.py <项目目录> --verify            # 只读验收已有贴片
  python swap_sticker.py <项目目录> --json              # 机器可读结果

门禁契约（供 chain_gate / chain_run 调用）：
  退出码 0=贴片产物存在且 AIGC 标识合规；1=失败；2=参数错误。
"""
import os
import sys
import json
import shutil
import argparse
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
SKILLS = os.path.dirname(os.path.dirname(HERE))
TITLE_SCRIPTS = os.path.join(SKILLS, "fxai-title-card", "scripts")
sys.path.insert(0, TITLE_SCRIPTS)
sys.path.insert(0, os.path.join(SKILLS, "fxai-common"))

import aigc_mark

STEPS = [
    {"title": "仙宫云", "sub": "全自动化体系创作", "foot": ""},
    {"title": "镜像广场", "sub": "搜凤希AI", "foot": ""},
    {"title": "全自动镜像", "sub": "按详情教程部署", "foot": ""},
]
DEFAULT_MASTER = "原片对比.mp4"
FALLBACK_MASTER = "成片.mp4"


def _py():
    """取全局 python_exe；读不到退回当前解释器。"""
    try:
        p = os.path.join(os.path.expanduser("~"), ".workbuddy", "fxai_global.json")
        g = json.load(open(p, encoding="utf-8"))
        exe = g.get("python_exe")
        if exe and os.path.isfile(exe):
            return exe
    except Exception:
        pass
    return sys.executable


def _run(cmd, cwd=None):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def _duration_and_size(path):
    rc, out = _run(["ffprobe", "-v", "error", "-select_streams", "v:0",
                    "-show_entries", "stream=width,height:format=duration",
                    "-of", "json", path])
    if rc:
        raise RuntimeError("ffprobe 失败：%s" % out[-400:])
    d = json.loads(out)
    st = d["streams"][0]
    return float(d["format"]["duration"]) or 20.0, int(st["width"]), int(st["height"])


def _pick_master(project, source):
    if source:
        p = os.path.join(project, source)
        if not os.path.isfile(p):
            raise RuntimeError("指定母版不存在：%s" % source)
        return source
    for name in (DEFAULT_MASTER, FALLBACK_MASTER):
        if os.path.isfile(os.path.join(project, name)):
            return name
    raise RuntimeError("项目根无 %s / %s，无法贴片" % (DEFAULT_MASTER, FALLBACK_MASTER))


def _out_name(master_rel):
    stem = os.path.splitext(os.path.basename(master_rel))[0]
    return stem + "_仙宫云.mp4"


def _make_timeline(project, master, total, tmp):
    """≤30s 三拍等分一次排完；>30s 交 make_loop_timeline 多拍循环。"""
    tl = os.path.join(tmp, "timeline.json")
    if total <= 30:
        t = total / 3
        beats = []
        for i, s in enumerate(STEPS, 1):
            beats.append({"i": i, "start": round((i - 1) * t, 2),
                          "end": round(i * t, 2) if i < 3 else round(total, 2),
                          "title": s["title"], "sub": s["sub"], "foot": s["foot"],
                          "side": "left" if i % 2 else "right"})
        json.dump({"total": total, "beats": beats}, open(tl, "w", encoding="utf-8"),
                  ensure_ascii=False, indent=2)
        return tl, "三拍一次排完"
    steps = os.path.join(tmp, "steps.json")
    json.dump(STEPS, open(steps, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    rc, out = _run([_py(), os.path.join(TITLE_SCRIPTS, "make_loop_timeline.py"),
                    "--steps", steps, "--total", str(round(total, 2)),
                    "--axis", "h", "--out", tl])
    if rc:
        raise RuntimeError("多拍循环时间轴失败：%s" % out[-500:])
    return tl, "多拍循环"


def _make_cards(project, master, total, size, tmp):
    """优先现出卡（得意黑）；失败回退项目内已有 titles 卡组。"""
    cards = os.path.join(tmp, "titles")
    os.makedirs(cards, exist_ok=True)
    tl = os.path.join(tmp, "timeline.json")
    rc, out = _run([_py(), os.path.join(TITLE_SCRIPTS, "gen_cards.py"),
                    "--timeline", tl, "--size", size, "--position", "auto",
                    "--out", cards])
    produced = sorted(f for f in os.listdir(cards) if f.lower().endswith(".png"))
    if rc == 0 and len(produced) >= 3:
        return cards
    # 回退：项目内已有卡组
    for cand in (os.path.join(project, "titles"), os.path.join(project, "临时文件", "titles")):
        if os.path.isdir(cand) and any(f.lower().endswith(".png") for f in os.listdir(cand)):
            return cand
    raise RuntimeError("出卡失败且无回退卡组：%s" % out[-600:])


def _register_manifest(project, out_name, master, mode):
    """把贴片产物登记进交付清单（幂等），不写本机绝对路径。"""
    p = os.path.join(project, "交付清单.json")
    if not os.path.isfile(p):
        return
    try:
        obj = json.load(open(p, encoding="utf-8"))
    except Exception:
        return
    d = obj.setdefault("交付物", {})
    d["仙宫云信息贴片"] = out_name
    note = "仙宫云三拍推广信息（仙宫云/镜像广场/全自动镜像）叠到 %s；%s；AIGC 标识已回读。" % (master, mode)
    old = ""
    for k in d:
        if "仙宫云" in k and "说明" in k:
            old = k
            break
    if old:
        d[old] = note
    else:
        d["仙宫云信息贴片说明"] = note
    json.dump(obj, open(p, "w", encoding="utf-8", newline="\n"), ensure_ascii=False, indent=2)
    open(p, "a", encoding="utf-8").write("\n")


def make(project, source=""):
    project = os.path.abspath(project)
    if not os.path.isdir(project):
        raise RuntimeError("项目目录不存在：%s" % project)
    master = _pick_master(project, source)
    master_path = os.path.join(project, master)
    total, w, h = _duration_and_size(master_path)
    size = "%dx%d" % (w, h)
    out_name = _out_name(master)
    out_path = os.path.join(project, out_name)
    tmp = os.path.join(project, "临时文件", "仙宫云贴片")
    os.makedirs(tmp, exist_ok=True)
    try:
        tl, mode = _make_timeline(project, master, total, tmp)
        cards = _make_cards(project, master, total, size, tmp)
        rc, out = _run([_py(), os.path.join(TITLE_SCRIPTS, "overlay_cards.py"),
                        "--video", master_path, "--titles-dir", cards,
                        "--timeline", tl, "--out", out_path, "--crf", "21"])
        if rc or not os.path.isfile(out_path):
            raise RuntimeError("叠片失败：%s" % out[-600:])
        aigc_mark.embed(out_path, os.path.basename(project))
        aigc_mark.verify(out_path)
        _register_manifest(project, out_name, master, mode)
        result = {"ok": True, "项目": project, "母版": master, "成片": out_name,
                  "时长": round(total, 2), "画幅": size, "排法": mode}
        return result
    finally:
        if os.path.isdir(tmp):
            shutil.rmtree(tmp, ignore_errors=True)


def verify(project, source=""):
    project = os.path.abspath(project)
    master = _pick_master(project, source)
    name = _out_name(master)
    p = os.path.join(project, name)
    if not os.path.isfile(p):
        raise RuntimeError("贴片产物缺失：%s" % name)
    aigc_mark.verify(p)
    total, w, h = _duration_and_size(p)
    mt, mw, mh = _duration_and_size(os.path.join(project, master))
    if abs(total - mt) > 0.5:
        raise RuntimeError("贴片时长与母版不符：%s vs %s" % (round(total, 2), round(mt, 2)))
    return {"ok": True, "项目": project, "成片": name, "验收": "AIGC 合规、帧长与母版一致",
            "规格": "%dx%d" % (w, h)}


def main(argv=None):
    argv = argv if argv is not None else sys.argv[1:]
    ap = argparse.ArgumentParser(description="仙宫云信息贴片节点（角色替换链按需环节）")
    ap.add_argument("project", help="项目目录")
    ap.add_argument("--source", default="", help="母版相对路径（默认 原片对比.mp4，缺失取 成片.mp4）")
    ap.add_argument("--verify", action="store_true", help="只读验收已有贴片")
    ap.add_argument("--json", action="store_true", help="机器可读输出")
    args = ap.parse_args(argv)
    try:
        r = verify(args.project, args.source) if args.verify else make(args.project, args.source)
        if args.json:
            print(json.dumps(r, ensure_ascii=False))
        else:
            print("[仙宫云贴片] 通过：%s（母版 %s → %s）" % (r.get("排法", "验收"), r.get("母版", ""), r["成片"]))
        return 0
    except Exception as e:
        print("[仙宫云贴片] 失败：%s" % e, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
