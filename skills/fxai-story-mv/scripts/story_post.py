#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""剧情 MV 后期处理：渲染母版之后的独立环节（--stage 分派，沿用 produce_song 范式）。

渲染母版由 story_render_shortdrama.py 产出（短剧工作流自带音轨）。本脚本分派后续各环节：
  --stage strip-audio       剥离音轨（渲染后第一步）：剥掉模板内置音轨 → 纯画面母版（视频流 copy 无损）
  --stage strip-audio-gate  剥离音轨门禁：母版无音轨 / 有视频流 / 时长对齐音乐
  --stage gen-sfx           生成环境音效（可选）：按分镜情节提示词 + 时长生成，落 音效/
  --stage merge-audio       合并音频（剧情 MV 专属）：删母版原音轨 → 替换 音乐.wav → 按场景时间段混入环境音效
  --stage merge-audio-gate  合并音频门禁：配乐可解码 / 有音轨 / 时长对齐音乐 / 音效起点对齐分镜
  --stage review-confirm    人工审核通过（写 音频审核确认.json）
  --stage review-gate       人工审核门禁：确认标记 + 配乐齐全
  --stage burn-subtitle     烧字幕：用 libass 把 字幕.ass 烧进配乐 → 成片（中间高质量，不叠角标）
  --stage burn-subtitle-gate 烧字幕门禁
  --stage cover             生成封面：复用 fxai-poster/cover_batch（横版 + 竖版）
  --stage cover-gate        封面门禁：横版 + 竖版封面齐全
  --stage finalize          成片：复用 poster.finish_with_cover（封面段 + 成片 + 角标 + 交付编码）
  --stage finalize-gate     成片门禁：时长 / 音轨 / 视频流

边界：
- 合并音频只在剧情 MV（本技能）存在；演唱对口型的 fxai-mv-pipeline 不走本脚本。
- 环境音效（可选）：按分镜场景的情节生成，按场景号绑定、程序从分镜时间轴取精确起点，杜绝错位。
  配置 制作.json.audio.sfx = [{"scene":场景号(1起), "prompt":情节提示词, "dur":秒,
                              "file":"音效/xxx.wav"(生成后填,可省), "gain":0~1}]。
  "scene" 为准："at" 由程序按该场景在分镜剧本里的 start 自动换算，不手填时间。
- 字幕/封面/成片复用 MV 管线既有实现，本脚本只做薄封装 + 门禁，不重写其规则。

用法：python story_post.py <项目目录> --stage <stage>
"""
import os
import sys
import re
import json
import glob
import shutil
import argparse
import subprocess

sys.dont_write_bytecode = True

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_DIR = os.path.dirname(HERE)
STD = os.path.dirname(SKILL_DIR)
for _p in (os.path.join(STD, "fxai-short-drama"),
           os.path.join(STD, "fxai-mv-pipeline")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import drama_pipeline as DP  # noqa: E402  ffmpeg/ffprobe 路径唯一出口

MASTER = "母版_1280x768.mp4"
SCORED = "配乐_1280x768.mp4"
FINAL = "成片_1280x768.mp4"
MUSIC = "音乐.wav"
ASS = "字幕.ass"
REVIEW = "音频审核确认.json"
MIN_VIDEO = 100 * 1024


def _ffmpeg():
    return DP._ffmpeg_path()


def _ffprobe():
    return DP._ffprobe_path()


def _load_cfg(root):
    p = os.path.join(root, "制作.json")
    return json.load(open(p, encoding="utf-8")) if os.path.isfile(p) else {}


def _dur(path, ffprobe):
    out = subprocess.check_output(
        [ffprobe, "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=s=x:p=0", path])
    return float(out.decode("utf-8").strip() or 0)


def _streams(path, ffprobe):
    out = subprocess.check_output(
        [ffprobe, "-v", "error", "-show_streams", "-of", "json", path])
    ss = json.loads(out.decode("utf-8")).get("streams") or []
    return sum(1 for s in ss if s.get("codec_type") == "video"), \
           sum(1 for s in ss if s.get("codec_type") == "audio")


# 分镜「## 分镜 N｜场景名（start s - end s）」→ {场景号: (start, end)}；
# 口径与 story_render_shortdrama.parse_storyboard 一致（同一份分镜剧本）。
_SHOT_HEAD = re.compile(
    r"^##\s*分镜\s*(\d+)\s*[｜|]\s*(.*?)（\s*([\d.]+)\s*s\s*[-~]\s*([\d.]+)\s*s\s*）")


def _scene_timeline(root):
    """读分镜剧本，返回 {场景号: {'start':秒,'end':秒,'name':场景名,'shots':[...]}}。

    音效按「场景号」绑定，起点取该场景首个分镜的 start —— 程序换算，禁止手填时间点，
    从根上杜绝环境音与画面错位。
    """
    p = os.path.join(root, "分镜剧本.md")
    # 分镜剧本经文件索引映射物理名（如 04_场景设计_03_分镜剧本.md）
    if not os.path.isfile(p):
        try:
            import importlib.util as _iu
            fi_path = os.path.join(STD, "fxai-standard", "scripts", "file_index.py")
            sp = _iu.spec_from_file_location("file_index_post", fi_path)
            fi = _iu.module_from_spec(sp)
            sp.loader.exec_module(fi)
            p = fi.path(root, "分镜剧本.md")
        except Exception:
            pass
    if not os.path.isfile(p):
        raise FileNotFoundError("缺 分镜剧本.md（环境音效对齐时间轴的依据）")

    scenes = {}
    for ln in open(p, encoding="utf-8"):
        m = _SHOT_HEAD.match(ln.strip())
        if not m:
            continue
        shots_no = int(m.group(1))
        name = m.group(2).strip()
        start, end = float(m.group(3)), float(m.group(4))
        # 场景号由该分镜块的「引用场景图：N」给出；此处先按分镜归属，稍后补 scene 号。
        scenes.setdefault(name, {"start": start, "end": end, "shots": []})
        s = scenes[name]
        s["start"] = min(s["start"], start)
        s["end"] = max(s["end"], end)
        s["shots"].append((shots_no, start, end))
    return scenes


def _scene_start(root, scene_no):
    """按「引用场景图：scene_no」定位该场景首个分镜的 start（秒）。"""
    p = os.path.join(root, "分镜剧本.md")
    if not os.path.isfile(p):
        try:
            import importlib.util as _iu
            fi_path = os.path.join(STD, "fxai-standard", "scripts", "file_index.py")
            sp = _iu.spec_from_file_location("file_index_post2", fi_path)
            fi = _iu.module_from_spec(sp)
            sp.loader.exec_module(fi)
            p = fi.path(root, "分镜剧本.md")
        except Exception:
            pass
    lines = open(p, encoding="utf-8").read().splitlines()
    cur = None          # 当前分镜的 (start, scene_no)
    first_by_scene = {} # scene_no -> 最早 start
    for i, ln in enumerate(lines):
        m = _SHOT_HEAD.match(ln.strip())
        if m:
            cur = {"start": float(m.group(3)), "scene": None}
            continue
        if cur is not None and "引用场景图" in ln:
            num = re.sub(r"\D", "", ln.split("：", 1)[-1].split(":", 1)[-1])
            if num:
                cur["scene"] = int(num)
                sn = cur["scene"]
                if sn not in first_by_scene or cur["start"] < first_by_scene[sn]:
                    first_by_scene[sn] = cur["start"]
    if scene_no not in first_by_scene:
        raise ValueError("分镜剧本里找不到场景 %s（检查「引用场景图：%s」）"
                         % (scene_no, scene_no))
    return first_by_scene[scene_no]


# ---------------------------------------------------------------- 剥离音轨
def strip_audio(root):
    """渲染后第一步：剥掉模板内置音轨 → 纯画面母版（视频流 copy，无损、秒级）。

    幂等：母版已无音轨则跳过。原子替换，失败不破坏原文件。
    """
    ffmpeg, ffprobe = _ffmpeg(), _ffprobe()
    master = os.path.join(root, MASTER)
    if not os.path.isfile(master):
        raise FileNotFoundError("缺 " + MASTER)
    v, a = _streams(master, ffprobe)
    if a == 0:
        print("[剥离音轨] 母版已无音轨，跳过（幂等）")
        return 0
    tmp = os.path.join(root, "_master_noaudio.tmp.mp4")
    cmd = [ffmpeg, "-y", "-i", master, "-map", "0:v:0",
           "-c:v", "copy", "-an", tmp]
    subprocess.check_call(cmd)
    os.replace(tmp, master)
    print("[剥离音轨] 已剥离模板内置 %d 条音轨，母版现为纯画面（视频流无损）" % a)
    return 0


def strip_audio_gate(root):
    """门禁：母版必须无音轨、有视频流、可解码、时长对齐音乐.wav。"""
    ffprobe = _ffprobe()
    master = os.path.join(root, MASTER)
    music = os.path.join(root, MUSIC)
    errs = []
    for p, label in ((master, MASTER), (music, MUSIC)):
        if not os.path.isfile(p):
            errs.append("缺 " + label)
    if errs:
        print("[剥离音轨门禁] 未通过：" + "、".join(errs))
        return 1
    try:
        v, a = _streams(master, ffprobe)
        dm, ds = _dur(music, ffprobe), _dur(master, ffprobe)
    except Exception as e:
        print("[剥离音轨门禁] 未通过：无法解码 %s" % str(e)[:120])
        return 1
    if v < 1:
        errs.append("母版无视频流")
    if a > 0:
        errs.append("母版仍有音轨（模板内置音频未剥离）")
    tol = float((_load_cfg(root).get("render") or {}).get("duration_tolerance", 0.6))
    if abs(dm - ds) > max(tol, 1.0):
        errs.append("母版时长 %.2fs 与音乐 %.2fs 偏差过大" % (ds, dm))
    if errs:
        print("[剥离音轨门禁] 未通过：" + "；".join(errs))
        return 1
    print("[剥离音轨门禁] 通过：母版 %.2fs 纯画面无音轨，时长对齐音乐 %.2fs" % (ds, dm))
    return 0


# ---------------------------------------------------------------- 环境音效生成
def _shot_span(root, shot_no):
    """取指定分镜号的 (start, end) 秒。"""
    for ln in open(_board_path(root), encoding="utf-8"):
        m = _SHOT_HEAD.match(ln.strip())
        if m and int(m.group(1)) == int(shot_no):
            return float(m.group(3)), float(m.group(4))
    raise ValueError("分镜剧本里找不到分镜 %s" % shot_no)


def _sfx_list(root):
    """读制作.json.audio.sfx，返回规范化音效条目。

    绑定粒度用 shots（分镜号区间 [起,止]），程序从分镜时间轴取精确起止：
    at = 区间首分镜 start + offset，dur = 区间时长（或显式 dur 覆盖）。
    兼容旧 scene 写法（取该场景首次出现的时间窗）。禁手填绝对时间点。
    """
    cfg = _load_cfg(root)
    raw = ((cfg.get("audio") or {}).get("sfx") or [])
    items = []
    for idx, s in enumerate(raw):
        if not isinstance(s, dict):
            continue
        shots = s.get("shots")
        if shots:
            a = sorted(int(x) for x in shots)
            st, _ = _shot_span(root, a[0])
            _, en = _shot_span(root, a[-1])
        elif s.get("scene"):
            st, en = _scene_spans(root).get(int(s["scene"]), (0, float(s.get("dur") or 0)))
            shots = []
        else:
            continue
        start = round(st + float(s.get("offset") or 0), 3)
        items.append({
            "key": s.get("key") or ("sfx%d" % (idx + 1)),
            "shots": list(shots) if shots else [],
            "scene": s.get("scene"),
            "at": start,
            "span": (st, en),
            "file": s.get("file") or ("音效/%s_%s.wav" %
                    (s.get("key") or ("sfx%d" % (idx + 1)), _slug(s.get("prompt") or "环境音"))),
            "prompt": s.get("prompt") or "",
            "dur": float(s.get("dur") or round(en - st, 2)),
            "gain": max(0.0, min(1.0, float(s.get("gain") or 1.0))),
        })
    return items


def _slug(text, n=12):
    t = re.sub(r"[^\w\u4e00-\u9fa5]+", "", str(text))[:n]
    return t or "环境音"


def gen_sfx(root):
    """按分镜区间 + 画面情节生成环境音效，落 音效/ 并回写 file。未配置则跳过。"""
    cfg = _load_cfg(root)
    raw = ((cfg.get("audio") or {}).get("sfx") or [])
    if not raw:
        print("[环境音效] 制作.json 未配置 audio.sfx，跳过（本环节可选）")
        return 0
    outdir = os.path.join(root, "音效")
    os.makedirs(outdir, exist_ok=True)
    # 引用的生成技能：配乐/音效统一由 fxai-slide-video/sv_bgm.py 提供
    bgm = os.path.join(STD, "fxai-slide-video", "sv_bgm.py")
    if not os.path.isfile(bgm):
        raise FileNotFoundError("缺配乐生成技能 fxai-slide-video/sv_bgm.py：%s" % bgm)

    # 生成清单：每条按分镜区间绑定（key → prompt + dur + shots），程序换算精确时间窗。
    items = _sfx_list(root)
    manifest = os.path.join(outdir, "生成清单.json")
    with open(manifest, "w", encoding="utf-8", newline="\n") as f:
        json.dump([{k: it[k] for k in ("key", "shots", "at", "dur", "prompt")}
                   for it in items], f, ensure_ascii=False, indent=2)
        f.write("\n")
    print("[环境音效] 按 %d 段情节生成（清单 %s，起点/时长由分镜对齐）"
          % (len(items), os.path.basename(manifest)))

    for it in items:
        target = os.path.join(root, it["file"])
        if os.path.isfile(target):       # 幂等：已生成不重出
            print("[环境音效] %s 已存在 %s，跳过" % (it["key"], os.path.basename(target)))
            continue
        s = next((x for x in raw if (x.get("key") or "") == it["key"]), {})
        style = s.get("style") or (
            "电影感环境氛围音，纯器乐无人声，画面情节：%s" % it["prompt"])
        # 按规范引用传值：调 sv_bgm.py（sa3 纯器乐），时长按分镜区间。
        cmd = [sys.executable, bgm,
               "--out-dir", outdir,
               "--duration", str(max(2, int(round(it["dur"])) + 1)),
               "--style", style,
               "--model", "sa3",
               "--vocal", "none",
               "--name", "sfx_%s" % it["key"]]
        print("[环境音效] %s（分镜%s）：%.2fs，调 sv_bgm(sa3)，提示词 %s"
              % (it["key"], it["shots"] or it["scene"], it["dur"], style[:50]))
        subprocess.check_call(cmd)
        # sv_bgm 产出 <name>.wav 于 out_dir；归一到 file 指定名
        produced = os.path.join(outdir, "sfx_%s.wav" % it["key"])
        if os.path.isfile(produced) and produced != target:
            shutil.move(produced, target)
        if os.path.isfile(target):
            s["file"] = it["file"]
    # 回写 file 到 制作.json.audio.sfx（按 key 对齐）
    filled = {}
    for s in raw:
        k = s.get("key")
        if k:
            match = next((x["file"] for x in _sfx_list(root) if x["key"] == k and
                          os.path.isfile(os.path.join(root, x["file"]))), None)
            if match:
                filled[k] = match
    for s in raw:
        if s.get("key") in filled:
            s["file"] = filled[s["key"]]
    cfg_path = os.path.join(root, "制作.json")
    with open(cfg_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print("[环境音效] 已生成并回写制作.json.audio.sfx[*].file")
    return 0


def gen_sfx_gate(root):
    """可选环节门禁：未配置 audio.sfx 则通过；配置了则验每个音效文件已落盘。"""
    cfg = _load_cfg(root)
    raw = ((cfg.get("audio") or {}).get("sfx") or [])
    if not raw:
        print("[环境音效门禁] 通过：未配置环境音效，本环节可选跳过")
        return 0
    errs = []
    for s in raw:
        if not isinstance(s, dict):
            continue
        if not (s.get("shots") or s.get("scene")):
            continue
        f = s.get("file")
        if not f or not os.path.isfile(os.path.join(root, f)):
            errs.append("%s 环境音效未生成（file 未落盘）" %
                        (s.get("key") or s.get("scene")))
    if errs:
        print("[环境音效门禁] 未通过：" + "；".join(errs))
        return 1
    print("[环境音效门禁] 通过：%d 条环境音效已生成并绑定分镜" % len(raw))
    return 0


def _scene_spans(root):
    """按「引用场景图：N」聚合每个场景的首末分镜时间 → {场景号:(start,end)}。"""
    p = os.path.join(root, "分镜剧本.md")
    if not os.path.isfile(p):
        try:
            import importlib.util as _iu
            fi_path = os.path.join(STD, "fxai-standard", "scripts", "file_index.py")
            sp = _iu.spec_from_file_location("file_index_post3", fi_path)
            fi = _iu.module_from_spec(sp)
            sp.loader.exec_module(fi)
            p = fi.path(root, "分镜剧本.md")
        except Exception:
            pass
    lines = open(p, encoding="utf-8").read().splitlines()
    cur, spans = None, {}
    for ln in lines:
        m = _SHOT_HEAD.match(ln.strip())
        if m:
            cur = {"start": float(m.group(3)), "end": float(m.group(4)), "scene": None}
            continue
        if cur is not None and "引用场景图" in ln:
            num = re.sub(r"\D", "", ln.split("：", 1)[-1].split(":", 1)[-1])
            if num:
                sn = int(num)
                if sn not in spans:
                    spans[sn] = [cur["start"], cur["end"]]
                else:
                    spans[sn][0] = min(spans[sn][0], cur["start"])
                    spans[sn][1] = max(spans[sn][1], cur["end"])
    return {k: tuple(v) for k, v in spans.items()}


def _board_path(root):
    p = os.path.join(root, "分镜剧本.md")
    if os.path.isfile(p):
        return p
    try:
        import importlib.util as _iu
        fi_path = os.path.join(STD, "fxai-standard", "scripts", "file_index.py")
        sp = _iu.spec_from_file_location("file_index_board", fi_path)
        fi = _iu.module_from_spec(sp)
        sp.loader.exec_module(fi)
        return fi.path(root, "分镜剧本.md")
    except Exception:
        return p


def _scene_prompt(root, scene_no):
    """从分镜剧本取该场景首个分镜的画面情节（img/act 行）作环境音效提示词。"""
    p = _board_path(root)
    if not os.path.isfile(p):
        return "场景%d 的环境音" % scene_no
    lines = open(p, encoding="utf-8").read().splitlines()
    cur_scene, cur_text = None, []
    for ln in lines:
        m = _SHOT_HEAD.match(ln.strip())
        if m:
            if cur_scene == scene_no and cur_text:
                return "；".join(cur_text)[:200]
            cur_scene, cur_text = None, []
            continue
        if "引用场景图" in ln:
            num = re.sub(r"\D", "", ln.split("：", 1)[-1].split(":", 1)[-1])
            if num:
                cur_scene = int(num)
        if cur_scene == scene_no:
            mm = re.match(r"^-\s*(img|act)\s*[:：]\s*(.+)$", ln.strip())
            if mm and mm.group(2).strip():
                cur_text.append(mm.group(2).strip())
    if cur_scene == scene_no and cur_text:
        return "；".join(cur_text)[:200]
    return "场景%d 的环境音" % scene_no


# ---------------------------------------------------------------- 合并音频
def merge_audio(root):
    """删母版原音轨 → 替换 音乐.wav → 按场景时间段混入环境音效（制作.json.audio.sfx）。"""
    ffmpeg, ffprobe = _ffmpeg(), _ffprobe()
    master = os.path.join(root, MASTER)
    music = os.path.join(root, MUSIC)
    out = os.path.join(root, SCORED)
    for p, label in ((master, MASTER), (music, MUSIC)):
        if not os.path.isfile(p):
            raise FileNotFoundError("缺 %s：%s" % (label, p))

    sfx = _sfx_list(root)                    # at 由分镜时间轴换算，杜绝错位
    missing = [s for s in sfx if not os.path.isfile(os.path.join(root, s["file"]))]
    if missing:
        raise FileNotFoundError("环境音效文件未生成：" + "、".join(s["file"] for s in missing))

    cmd = [ffmpeg, "-y", "-i", master, "-i", music]
    for s in sfx:
        cmd += ["-i", os.path.join(root, s["file"])]

    if not sfx:
        cmd += ["-map", "0:v:0", "-map", "1:a:0",
                "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", out]
    else:
        parts = ["[1:a]aresample=48000,aformat=channel_layouts=stereo[base]"]
        labels = ["[base]"]
        for i, s in enumerate(sfx, start=2):
            at_ms = int(round(s["at"] * 1000))
            gain = s["gain"]
            parts.append("[%d:a]aresample=48000,aformat=channel_layouts=stereo,"
                         "adelay=%d|%d,volume=%.3f[sfx%d]" % (i, at_ms, at_ms, gain, i))
            labels.append("[sfx%d]" % i)
        parts.append("%samix=inputs=%d:duration=first:dropout_transition=0:normalize=0[aout]"
                     % ("".join(labels), len(labels)))
        cmd += ["-filter_complex", ";".join(parts),
                "-map", "0:v:0", "-map", "[aout]",
                "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", out]
    print("[合并音频] 母版原音轨已丢弃，替换为 %s；环境音效 %d 条（起点按分镜对齐：%s）"
          % (MUSIC, len(sfx), ", ".join("%s@%.2fs" % (s["key"], s["at"]) for s in sfx)))
    subprocess.check_call(cmd)
    print("[合并音频] 已落盘 %s" % os.path.basename(out))
    return 0


def merge_audio_gate(root):
    ffmpeg, ffprobe = _ffmpeg(), _ffprobe()
    scored = os.path.join(root, SCORED)
    music = os.path.join(root, MUSIC)
    errs = []
    for p, label in ((scored, SCORED), (music, MUSIC)):
        if not os.path.isfile(p):
            errs.append("缺 " + label)
    if errs:
        print("[合并音频门禁] 未通过：" + "、".join(errs))
        return 1
    if os.path.getsize(scored) < MIN_VIDEO:
        print("[合并音频门禁] 未通过：配乐过小")
        return 1
    try:
        v, a = _streams(scored, ffprobe)
        dm, ds = _dur(music, ffprobe), _dur(scored, ffprobe)
    except Exception as e:
        print("[合并音频门禁] 未通过：无法解码 %s" % str(e)[:120])
        return 1
    if v < 1:
        errs.append("配乐无视频流")
    if a < 1:
        errs.append("配乐无音轨（音乐未替换进去）")
    if abs(dm - ds) > max(1.0, float((_load_cfg(root).get("render") or {}).get("duration_tolerance", 0.6))):
        errs.append("配乐时长 %.2fs 与音乐 %.2fs 偏差过大" % (ds, dm))

    # 环境音效对齐门禁：每条 sfx 的 at 必须落在它绑定的分镜区间时间窗内（防错位）。
    raw = ((_load_cfg(root).get("audio") or {}).get("sfx") or [])
    if raw:
        try:
            items = _sfx_list(root)
        except Exception as e:
            errs.append("无法读分镜时间轴校验音效对齐：%s" % str(e)[:100])
            items = []
        for it in items:
            st, en = it["span"]
            at = it["at"]
            if not (st - 0.01 <= at <= en + 0.01):
                errs.append("%s 音效起点 %.2fs 不在分镜区间 [%.2f, %.2f]（错位）"
                            % (it["key"], at, st, en))
    if errs:
        print("[合并音频门禁] 未通过：" + "；".join(errs))
        return 1
    print("[合并音频门禁] 通过：配乐 %.2fs / 音乐 %.2fs，含视频流与音轨%s"
          % (ds, dm, "；环境音效起点均对齐分镜场景时间窗" if raw else ""))
    return 0


# ---------------------------------------------------------------- 人工审核
def review_confirm(root, note=""):
    p = os.path.join(root, REVIEW)
    from datetime import datetime
    data = {"confirmed": True,
            "confirmed_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "note": note or "人工试听配乐通过"}
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print("[人工审核] 已确认：%s" % p)
    return 0


def review_gate(root):
    p = os.path.join(root, REVIEW)
    errs = []
    if not os.path.isfile(p):
        errs.append("缺 %s（未提交人工审核）" % REVIEW)
    else:
        try:
            if not json.load(open(p, encoding="utf-8")).get("confirmed"):
                errs.append("音频审核确认.json confirmed=false（人工未通过）")
        except (OSError, ValueError):
            errs.append("音频审核确认.json 解析失败")
    if not os.path.isfile(os.path.join(root, SCORED)):
        errs.append("缺 " + SCORED)
    if errs:
        print("[人工审核门禁] 未通过：" + "；".join(errs))
        return 1
    print("[人工审核门禁] 通过：配乐已由人工确认")
    return 0


# ---------------------------------------------------------------- 烧字幕
def burn_subtitle(root):
    """libass 烧 字幕.ass 到配乐 → 成片（中间高质量，不叠角标，角标留给 finalize）。"""
    ffmpeg = _ffmpeg()
    d = os.path.dirname(os.path.abspath(os.path.join(root, ASS)))
    scored = os.path.join(root, SCORED)
    out = os.path.join(root, FINAL)
    for p, label in ((scored, SCORED), (os.path.join(root, ASS), ASS)):
        if not os.path.isfile(p):
            raise FileNotFoundError("缺 " + label)
    cmd = [ffmpeg, "-y", "-i", os.path.abspath(scored),
           "-vf", "subtitles=filename=%s" % ASS,
           "-c:a", "copy", "-c:v", "libx264", "-crf", "18", "-preset", "medium",
           os.path.abspath(out)]
    subprocess.check_call(cmd, cwd=d)
    print("[烧字幕] 已落盘 %s（角标留给成片环节统一叠）" % os.path.basename(out))
    return 0


def burn_subtitle_gate(root):
    ffprobe = _ffprobe()
    subbed = os.path.join(root, FINAL)
    if not os.path.isfile(subbed) or os.path.getsize(subbed) < MIN_VIDEO:
        print("[烧字幕门禁] 未通过：成片缺失或过小")
        return 1
    try:
        v, a = _streams(subbed, ffprobe)
        dm, ds = _dur(os.path.join(root, MUSIC), ffprobe), _dur(subbed, ffprobe)
    except Exception as e:
        print("[烧字幕门禁] 未通过：无法解码 %s" % str(e)[:120])
        return 1
    if v < 1 or a < 1:
        print("[烧字幕门禁] 未通过：成片缺视频流或音轨")
        return 1
    if abs(dm - ds) > 1.0:
        print("[烧字幕门禁] 未通过：成片时长 %.2fs 与音乐 %.2fs 偏差过大" % (ds, dm))
        return 1
    print("[烧字幕门禁] 通过：成片 %.2fs，含视频流与音轨" % ds)
    return 0


# ---------------------------------------------------------------- 封面
def _char_refs(root, n=None):
    """从 制作.json.char_rels 取已记录的男女主 rel（顺序对应 <image1>/<image2>）。"""
    cfg = _load_cfg(root)
    rels_map = cfg.get("char_rels") or {}
    chars = cfg.get("characters") or []
    order = [c for c in chars if c in rels_map] or list(rels_map.keys())
    if n is not None:
        order = order[:n]
    rels = [rels_map[c] for c in order]
    if not rels:
        raise RuntimeError("制作.json 缺 char_rels（人物图环节已记录的 rel 路径）")
    return ",".join(rels)


def _video_size(root):
    ffprobe = _ffprobe()
    out = subprocess.check_output(
        [ffprobe, "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=width,height", "-of", "csv=s=x:p=0",
         os.path.join(root, FINAL)])
    w, h = out.decode("utf-8").strip().split("x")[:2]
    return int(w), int(h)


def cover(root):
    """封面三件套。"""
    cb = os.path.join(STD, "fxai-poster", "cover_batch.py")
    if not os.path.isfile(os.path.join(root, "封面.json")):
        raise FileNotFoundError("缺 封面.json（封面模板，复用 MV 管线，请先配置）")
    refs = _char_refs(root)
    video = os.path.join(root, FINAL)
    subprocess.check_call([sys.executable, cb, "--project", root, "--gen-cover",
                           "--gen-size", "horiz_16x9", "--video", video, "--gen-role", refs])
    subprocess.check_call([sys.executable, cb, "--project", root, "--gen-cover",
                           "--gen-size", "vert_3x4", "--gen-role", refs])
    subprocess.check_call([sys.executable, cb, "--project", root, "--gen-cover",
                           "--gen-size", "video_head", "--video", video, "--gen-role", refs])
    _cover_size_check(root)


def _cover_size_check(root):
    """封面与视频尺寸一致性：一致即过，不一致才缩放到视频尺寸。"""
    from PIL import Image
    w, h = _video_size(root)
    for name in ("封面_%dx%d.png" % (w, h),
                 "封面_%dx%d_生图带字.png" % (w, h)):
        p = os.path.join(root, name)
        if not os.path.isfile(p):
            continue
        im = Image.open(p)
        if im.size != (w, h):
            im.resize((w, h), Image.LANCZOS).save(p)
            print("[封面一致性] %s %s → 缩放对齐 %dx%d" % (name, im.size, w, h))
        else:
            print("[封面一致性] %s 一致 %dx%d" % (name, w, h))


def cover_gate(root):
    w, h = _video_size(root)
    head = os.path.join(root, "封面_%dx%d.png" % (w, h))
    vert = glob.glob(os.path.join(root, "封面_*1080x1440*.png"))
    errs = []
    if not os.path.isfile(head):
        errs.append("缺视频尺寸片头卡 封面_%dx%d.png" % (w, h))
    if not vert:
        errs.append("缺竖版平台封面 封面_1080x1440.png")
    if errs:
        print("[封面门禁] 未通过：" + "；".join(errs))
        return 1
    print("[封面门禁] 通过：片头卡 %dx%d / 竖版 %s"
          % (w, h, os.path.basename(vert[0])))
    return 0


# ---------------------------------------------------------------- 成片
def finalize(root):
    """复用 poster.finish_with_cover：封面段 + 成片 + 角标 + 交付编码，一次成型。"""
    poster_dir = os.path.join(STD, "fxai-poster")
    if poster_dir not in sys.path:
        sys.path.insert(0, poster_dir)
    import poster
    w, h = _video_size(root)
    cover_png = os.path.join(root, "封面_%dx%d.png" % (w, h))
    if not os.path.isfile(cover_png):
        raise FileNotFoundError("缺视频尺寸片头卡：%s" % cover_png)
    ass = os.path.join(root, ASS)
    subbed = os.path.join(root, FINAL)
    out = os.path.join(root, FINAL)
    # ass=None：字幕已在成片里，本步只拼封面段 + 叠角标 + 交付编码。
    poster.finish_with_cover(cover_png, subbed, None, out=out, project=root)
    print("[成片] 已落盘 %s" % os.path.basename(out))
    return 0


def finalize_gate(root):
    ffprobe = _ffprobe()
    final = os.path.join(root, FINAL)
    if not os.path.isfile(final) or os.path.getsize(final) < MIN_VIDEO:
        print("[成片门禁] 未通过：成片缺失或过小")
        return 1
    try:
        v, a = _streams(final, ffprobe)
        dm, df = _dur(os.path.join(root, MUSIC), ffprobe), _dur(final, ffprobe)
    except Exception as e:
        print("[成片门禁] 未通过：无法解码 %s" % str(e)[:120])
        return 1
    errs = []
    if v < 1:
        errs.append("成片无视频流")
    if a < 1:
        errs.append("成片无音轨")
    if abs(dm - df) > 3.0:   # 封面片段会多出约 10 帧（<0.5s），放宽到 3s
        errs.append("成片时长 %.2fs 与音乐 %.2fs 偏差过大" % (df, dm))
    if errs:
        print("[成片门禁] 未通过：" + "；".join(errs))
        return 1
    print("[成片门禁] 通过：成片 %.2fs / 音乐 %.2fs，含视频流与音轨" % (df, dm))
    return 0


# ---------------------------------------------------------------- 分派
STAGES = {
    "strip-audio": strip_audio,
    "strip-audio-gate": strip_audio_gate,
    "gen-sfx": gen_sfx,
    "gen-sfx-gate": gen_sfx_gate,
    "merge-audio": merge_audio,
    "merge-audio-gate": merge_audio_gate,
    "review-confirm": lambda r: review_confirm(r, ""),
    "review-gate": review_gate,
    "burn-subtitle": burn_subtitle,
    "burn-subtitle-gate": burn_subtitle_gate,
    "cover": cover,
    "cover-gate": cover_gate,
    "finalize": finalize,
    "finalize-gate": finalize_gate,
}


def main(argv=None):
    ap = argparse.ArgumentParser(description="剧情 MV 后期处理（--stage 分派）")
    ap.add_argument("project", help="项目目录")
    ap.add_argument("--stage", required=True, choices=sorted(STAGES), help="要执行的后期环节")
    ap.add_argument("--note", default="", help="review-confirm 的审核意见")
    args = ap.parse_args(argv)
    if args.stage == "review-confirm":
        return review_confirm(os.path.abspath(args.project), args.note)
    return STAGES[args.stage](os.path.abspath(args.project))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
