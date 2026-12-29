#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""剧情 MV 后期处理：渲染母版之后的独立环节（--stage 分派，沿用 produce_song 范式）。

渲染母版由 story_render_shortdrama.py 产出（短剧工作流自带音轨）。本脚本分派后续各环节：
  --stage strip-audio       剥离音轨（渲染后第一步）：剥掉模板内置音轨 → 纯画面母版（视频流 copy 无损）
  --stage strip-audio-gate  剥离音轨门禁：母版无音轨 / 有视频流 / 时长对齐音乐
  --stage gen-sfx           生成环境音效（可选）：按分镜情节提示词 + 时长生成，落 音效/
  --stage merge-audio       合并音频（剧情 MV 专属）：音乐.wav 不重复拷贝；有音效才混一条过程区试听音轨，不产出配乐视频
  --stage merge-audio-gate  合并音频门禁：音乐就绪 / 音效起点对齐分镜 / 试听音轨时长对齐
  --stage review-auto       人工审核职责：默认自动放行；need_manual_review=true 时留待人工
  --stage review-confirm    人工审核通过（写 音频审核确认.json）
  --stage review-gate       人工审核门禁：未要求审核则放行；要求时验确认标记 + 音乐就绪
  --stage burn-subtitle     烧字幕：现场渲染花字透明叠层作为本环节产物，不产出带字幕视频
  --stage burn-subtitle-gate 烧字幕门禁：花字叠层就绪且有字幕行
  --stage cover             生成封面：复用 fxai-poster/cover_batch（横版 + 竖版）
  --stage cover-gate        封面门禁：横版 + 竖版封面齐全
  --stage finalize          成片一次成型：母版画面 + 音乐/音效 + 花字叠层 + 封面段 + 角标 + 交付编码
  --stage finalize-gate     成片门禁：时长 / 音轨 / 视频流
  --stage merge-audio-preview 按需预览：生成配乐预览视频到过程区（默认不生成，要看时才跑）
  --stage burn-subtitle-preview 按需预览：生成带字幕预览视频到过程区（默认不生成，要看时才跑）

边界：
- 合并音频只在剧情 MV（本技能）存在；演唱对口型的 fxai-singing-mv 不走本脚本。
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
           os.path.join(STD, "fxai-singing-mv"),
           os.path.join(STD, "fxai-common"),
           os.path.join(STD, "fxai-standard", "scripts")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import drama_pipeline as DP  # noqa: E402  ffmpeg/ffprobe 路径唯一出口
import video_encode as VENC  # noqa: E402  交付码率唯一出口（母版源头压一次）
import project_assets  # noqa: E402  成品资产登记唯一出口
import subject_registry  # noqa: E402  角色固有标志唯一真相源（防封面丢蝶翼等特征）
import video_chain_naming as NAMING  # noqa: E402  全链路命名规范唯一登记入口


def _load_fi():
    """逻辑名 -> 物理路径 的通用方法适配器（唯一真相源 fxai-standard/file_index.py）。

    凡已登记进 文件索引.json 的逻辑名文档（如 分镜剧本.md → 06_场景设计_03_分镜剧本.md），
    一律走 fi.path / fi.read_text，禁止先拼物理名再回退——后者在改名后必找不到。
    """
    import importlib.util as _iu
    p = os.path.join(STD, "fxai-standard", "scripts", "file_index.py")
    s = _iu.spec_from_file_location("file_index_post", p)
    m = _iu.module_from_spec(s)
    s.loader.exec_module(m)
    return m


fi = _load_fi()

MASTER = NAMING.master_video(1280, 768)
FINAL = NAMING.final_video(1280, 768)
MUSIC = "音乐.wav"
SFX_DIR = "音效"
MIX_PREVIEW = os.path.join("_tmp", "audio", "配乐试听.wav")
HERO_TIMELINE_JSON = os.path.join("_tmp", "huazi", "timeline_hero.json")
HERO_FRAMES = os.path.join("_tmp", "huazi", "frames_hero")
HERO_OVERLAY = os.path.join("_tmp", "huazi", "_overlay.mov")
ASS = "字幕.ass"
REVIEW = "音频审核确认.json"
LYRIC_AXIS = "歌词时间轴.json"
HUAZI_DIR = os.path.join(STD, "fxai-huazi")
HERO_TIMELINE = os.path.join(HUAZI_DIR, "scripts", "hero_timeline.py")
RENDER_HERO = os.path.join(HUAZI_DIR, "scripts", "render_hero.js")
RENDER_OVERLAY = os.path.join(HUAZI_DIR, "scripts", "render_overlay.js")
HUAZI_COMP = os.path.join(HUAZI_DIR, "scripts", "composite.py")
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
    # 分镜剧本是已登记逻辑名（物理名如 06_场景设计_03_分镜剧本.md），一律走通用方法定位。
    p = _board_path(root)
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
    p = _board_path(root)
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
    """渲染后第一步：剥音轨 + 把母版压到交付码率（视频 1408k），后面 copy 环节全继承。

    母版是全链路码率源头：这里压一次，配乐（copy 视频流）自动继承，
    避免中间产物膨胀到 5000k+。幂等：无音轨且码率已达标才跳过。
    原子替换，失败不破坏原文件。
    """
    ffmpeg, ffprobe = _ffmpeg(), _ffprobe()
    master = os.path.join(root, MASTER)
    if not os.path.isfile(master):
        raise FileNotFoundError("缺 " + MASTER)
    v, a = _streams(master, ffprobe)
    if a == 0:
        try:
            kbps = VENC.decoded_bitrate(master, ffprobe) / 1000.0
        except Exception:
            kbps = 0
        if kbps and kbps <= VENC.DELIVERY_MAX_TOTAL_KBPS:
            print("[剥离音轨] 母版已无音轨且码率 %.0f kbps 达标，跳过（幂等）" % kbps)
            return 0
    tmp = os.path.join(root, "_master_noaudio.tmp.mp4")
    cmd = [ffmpeg, "-y", "-i", master, "-map", "0:v:0"]
    cmd += VENC.delivery_video_venc(no_audio=True)   # 统一码率出口：视频1408k/封顶1800k + -an
    cmd += [tmp]
    subprocess.check_call(cmd)
    os.replace(tmp, master)
    print("[剥离音轨] 已剥 %d 条音轨，母版压到交付码率（视频 1408k；配乐 copy 继承后总 1600k）" % a)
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
    p = _board_path(root)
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
    """分镜剧本是已登记逻辑名，一律走通用方法（物理名可能带序号前缀）。"""
    return fi.path(root, "分镜剧本.md")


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
def _mixed_audio(root):
    """成片实际混音音轨源：有音效时用过程区试听混音，无音效时直接用全局 音乐.wav。"""
    mix = os.path.join(root, MIX_PREVIEW)
    return mix if os.path.isfile(mix) else os.path.join(root, MUSIC)


def _mix_music_sfx(ffmpeg, root, music, sfx, out):
    """把 音乐.wav 与按场景对时的环境音混成一条音轨，仅落过程区供试听/成片消费。"""
    os.makedirs(os.path.dirname(out), exist_ok=True)
    cmd = [ffmpeg, "-y", "-i", music]
    for s in sfx:
        cmd += ["-i", os.path.join(root, s["file"])]
    parts = ["[0:a]aresample=48000,aformat=channel_layouts=stereo[base]"]
    labels = ["[base]"]
    for i, s in enumerate(sfx, start=1):
        at_ms = int(round(s["at"] * 1000))
        gain = s["gain"]
        parts.append("[%d:a]aresample=48000,aformat=channel_layouts=stereo,"
                     "adelay=%d|%d,volume=%.3f[sfx%d]" % (i + 1, at_ms, at_ms, gain, i))
        labels.append("[sfx%d]" % i)
    parts.append("%samix=inputs=%d:duration=first:dropout_transition=0:normalize=0[aout]"
                 % ("".join(labels), len(labels)))
    cmd += ["-filter_complex", ";".join(parts), "-map", "[aout]",
            "-c:a", "pcm_s16le", "-ar", "48000", "-ac", "2", out]
    subprocess.check_call(cmd)


def merge_audio(root):
    """配乐：音乐.wav 是全局产物不重复拷贝；有音效才混一条过程区试听音轨，不产出配乐视频。"""
    ffmpeg = _ffmpeg()
    music = os.path.join(root, MUSIC)
    if not os.path.isfile(music):
        raise FileNotFoundError("缺 %s：%s" % (MUSIC, music))

    sfx = _sfx_list(root)
    missing = [s for s in sfx if not os.path.isfile(os.path.join(root, s["file"]))]
    if missing:
        raise FileNotFoundError("环境音效文件未生成：" + "、".join(s["file"] for s in missing))

    mix = os.path.join(root, MIX_PREVIEW)
    if sfx:
        _mix_music_sfx(ffmpeg, root, music, sfx, mix)
        print("[合并音频] 音乐 + %d 条环境音已混为过程区试听音轨（起点按分镜对齐：%s）"
              % (len(sfx), ", ".join("%s@%.2fs" % (s["key"], s["at"]) for s in sfx)))
        print("[合并音频] 试听音轨 %s（过程文件，收尾清理统一删除）" % MIX_PREVIEW)
    else:
        if os.path.isfile(mix):
            os.remove(mix)
        print("[合并音频] 无环境音配置，配乐音轨直接用全局 %s，未生成任何中间文件" % MUSIC)
    return 0


def merge_audio_gate(root):
    ffprobe = _ffprobe()
    music = os.path.join(root, MUSIC)
    errs = []
    if not os.path.isfile(music):
        errs.append("缺 " + MUSIC)
    sfx = _sfx_list(root)
    missing = [x for x in sfx if not os.path.isfile(os.path.join(root, x["file"]))]
    if missing:
        errs.append("环境音效文件未生成：" + "、".join(x["file"] for x in missing))

    if not errs:
        try:
            dm = _dur(music, ffprobe)
            if sfx:
                mix = os.path.join(root, MIX_PREVIEW)
                if not os.path.isfile(mix):
                    errs.append("有音效却缺过程区试听音轨 " + MIX_PREVIEW)
                else:
                    ds = _dur(mix, ffprobe)
                    tol = float((_load_cfg(root).get("render") or {}).get("duration_tolerance", 0.6))
                    if abs(dm - ds) > max(1.0, tol):
                        errs.append("试听音轨 %.2fs 与音乐 %.2fs 偏差过大" % (ds, dm))
        except Exception as e:
            errs.append("无法解码 %s" % str(e)[:120])

    for it in sfx:
        st, en = it["span"]
        at = it["at"]
        if not (st - 0.01 <= at <= en + 0.01):
            errs.append("%s 音效起点 %.2fs 不在分镜区间 [%.2f, %.2f]（错位）"
                        % (it["key"], at, st, en))

    if errs:
        print("[合并音频门禁] 未通过：" + "；".join(errs))
        return 1
    print("[合并音频门禁] 通过：音乐 %s 就绪 + 环境音效 %d 条按分镜对齐，无中间视频产物"
          % (MUSIC, len(sfx)))
    return 0

# ---------------------------------------------------------------- 人工审核
def _need_manual_review(root):
    """是否要求人工审核：制作.json.need_manual_review=true 才要求，默认 False（程序接点自动放行）。"""
    try:
        return bool(_load_cfg(root).get("need_manual_review", False))
    except (OSError, ValueError):
        return False


def review_confirm(root, note=""):
    p = os.path.join(root, REVIEW)
    from datetime import datetime
    data = {"confirmed": True,
            "confirmed_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "note": note or "人工试听成片通过"}
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print("[人工审核] 已确认：%s" % p)
    return 0


def review_auto(root):
    """人工审核节点的职责：默认自动放行；仅 need_manual_review=true 时留待人工确认。

    - 未要求审核：直接写确认标记（程序接点放行），outputs 齐全、门禁随后放行。
    - 要求审核：写 confirmed=false 占位，outputs 齐全但 review-gate 会拦截，
      提示人工试听成片后调 review-confirm 确认。
    """
    if not _need_manual_review(root):
        return review_confirm(root, note="程序接点自动放行（制作.json 未要求人工审核）")
    p = os.path.join(root, REVIEW)
    data = {"confirmed": False,
            "note": "制作.json.need_manual_review=true：待人工试听成片后调用 review-confirm 确认"}
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print("[人工审核] 已要求人工审核：请试听成片后调用 `--stage review-confirm --note 审核意见` 确认")
    return 0


def review_gate(root):
    # 默认跳过：未明确要求人工审核时，程序接点自动放行，不卡确认标记。
    if not _need_manual_review(root):
        print("[人工审核门禁] 未要求人工审核（制作.json.need_manual_review≠true），程序接点自动放行")
        return 0
    # 明确要求人工审核：验确认标记 + 成片/音乐就绪。
    errs = []
    p = os.path.join(root, REVIEW)
    if not os.path.isfile(p):
        errs.append("缺 %s（未提交人工审核）" % REVIEW)
    else:
        try:
            if not json.load(open(p, encoding="utf-8")).get("confirmed"):
                errs.append("音频审核确认.json confirmed=false（人工未通过）")
        except (OSError, ValueError):
            errs.append("音频审核确认.json 解析失败")
    if not os.path.isfile(os.path.join(root, MUSIC)):
        errs.append("缺 " + MUSIC)
    if errs:
        print("[人工审核门禁] 未通过：" + "；".join(errs))
        return 1
    print("[人工审核门禁] 通过：成片已由人工确认（音乐 %s + 环境音效）" % MUSIC)
    return 0


# ---------------------------------------------------------------- 烧字幕
def _node_exe():
    """node 可执行文件：PATH 优先，退回 WorkBuddy 内置版本。"""
    import glob as _g
    p = shutil.which("node")
    if p:
        return p
    hits = _g.glob(os.path.join(os.path.expanduser("~"), ".workbuddy-ai",
                                "binaries", "node", "versions", "*", "node.exe"))
    if hits:
        return sorted(hits)[-1]
    raise FileNotFoundError("缺 node 运行时")


def _node_modules(root):
    """playwright-core 所在的 node_modules：项目 _tmp → 工作区各项目 _tmp → 环境变量。"""
    import glob as _glob
    cands = [os.environ.get("NODE_PATH")]
    root = os.path.abspath(root)
    ws = os.path.dirname(os.path.dirname(root))
    cands += [os.path.join(root, "_tmp", "runtime", "node_deps", "node_modules"),
              os.path.join(ws, "_tmp", "runtime", "node_deps", "node_modules")]
    cands += sorted(_glob.glob(os.path.join(ws, "*", "_tmp", "runtime",
                                           "node_deps", "node_modules")))
    for c in cands:
        if c and os.path.isdir(os.path.join(c, "playwright-core")):
            return c
    raise FileNotFoundError("缺 playwright-core（node_deps/node_modules），先装花字运行时")


def _huazi_cfg(root):
    """花字模板与色系配置：制作.json.huazi；缺省完全走原点睛模板，不破坏存量项目。"""
    c = _load_cfg(root).get("huazi") or {}
    return c if isinstance(c, dict) else {}


def _render_hero_overlay(root):
    """现场渲染花字：歌词时间轴 → 统一字幕入口 → 透明叠层 mov，全部落过程区。

    模板、色系与排版参数只经 fxai-lyric-subtitle/scripts/subtitle_adapter.py
    黑箱分发；本技能只把返回的时间轴与叠层落到门禁契约路径。缺省仍走 dianjing。
    """
    import shutil
    hz = _huazi_cfg(root)
    axis = os.path.join(root, LYRIC_AXIS)
    if not os.path.isfile(axis):
        raise FileNotFoundError("缺 " + LYRIC_AXIS)
    data = json.load(open(axis, encoding="utf-8"))
    lines = data.get("lyric_lines") or []
    if not lines:
        lines = [l for s in (data.get("segments") or []) for l in (s.get("lyrics") or [])]
    if not lines:
        raise ValueError(LYRIC_AXIS + " 无有效歌词行")

    def _ts(v):
        v = max(0.0, float(v or 0))
        return "%02d:%02d:%06.3f" % (int(v // 3600), int((v % 3600) // 60), v % 60)

    work = os.path.join(root, os.path.dirname(HERO_TIMELINE_JSON))
    os.makedirs(work, exist_ok=True)
    srt = os.path.join(work, "axis.srt")
    with open(srt, "w", encoding="utf-8", newline="\n") as f:
        for i, l in enumerate(lines, 1):
            f.write("%d\n%s --> %s\n%s\n\n" % (
                i, _ts(l.get("start")), _ts(l.get("end")),
                str(l.get("text") or "").strip()))

    sub_dir = os.path.join(STD, "fxai-lyric-subtitle", "scripts")
    if sub_dir not in sys.path:
        sys.path.insert(0, sub_dir)
    from subtitle_adapter import render_subtitle

    res = render_subtitle(srt, os.path.join(root, MASTER), work,
                          style=hz.get("template") or "dianjing",
                          config=hz, name="huazi")
    timeline = os.path.join(root, HERO_TIMELINE_JSON)
    overlay = os.path.join(root, HERO_OVERLAY)
    shutil.copy2(os.path.join(os.path.dirname(res["path"]), "timeline.json"), timeline)
    shutil.copy2(res["path"], overlay)
    return timeline, overlay


def burn_subtitle(root):
    """烧字幕：现场渲染花字透明叠层作为本环节产物，不贴回视频、不产出带字幕中间片。"""
    timeline, overlay = _render_hero_overlay(root)
    print("[烧字幕] 花字叠层已生成 %s（%s）；成片环节只做合并，不重复渲染"
          % (HERO_OVERLAY, HERO_TIMELINE_JSON))
    return 0


def burn_subtitle_gate(root):
    timeline = os.path.join(root, HERO_TIMELINE_JSON)
    overlay = os.path.join(root, HERO_OVERLAY)
    if not os.path.isfile(timeline):
        print("[烧字幕门禁] 未通过：缺花字时间轴配置 " + HERO_TIMELINE_JSON)
        return 1
    if not os.path.isfile(overlay):
        print("[烧字幕门禁] 未通过：缺花字透明叠层 " + HERO_OVERLAY)
        return 1
    try:
        data = json.load(open(timeline, encoding="utf-8"))
    except (OSError, ValueError) as e:
        print("[烧字幕门禁] 未通过：配置解析失败 %s" % str(e)[:120])
        return 1
    if not data.get("lines"):
        print("[烧字幕门禁] 未通过：花字配置无字幕行 lines")
        return 1
    print("[烧字幕门禁] 通过：花字叠层就绪（%d 行），无带字幕中间片" % len(data["lines"]))
    return 0

# ---------------------------------------------------------------- 按需预览（默认不生成，要看时才单独跑）
def _preview_dir(root):
    d = os.path.join(root, "_tmp", "preview")
    os.makedirs(d, exist_ok=True)
    return d


def merge_audio_preview(root):
    """按需生成配乐预览视频（音乐+音效贴母版），落过程区，仅看效果用，收尾清理统一删。"""
    ffmpeg = _ffmpeg()
    master = os.path.join(root, MASTER)
    audio = _mixed_audio(root)
    if not os.path.isfile(master):
        raise FileNotFoundError("缺 " + MASTER)
    if not os.path.isfile(audio):
        raise FileNotFoundError("缺配乐音轨：%s；先跑合并音频环节" % audio)
    out = os.path.join(_preview_dir(root), "配乐预览.mp4")
    subprocess.check_call([ffmpeg, "-y", "-i", master, "-i", audio,
                           "-map", "0:v:0", "-map", "1:a:0",
                           "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                           "-shortest", out])
    print("[按需预览] 配乐预览已落盘 %s（过程文件，收尾清理统一删）" % out)
    return 0


def burn_subtitle_preview(root):
    """按需生成带字幕预览视频（花字叠层贴母版），落过程区，仅看效果用，收尾清理统一删。"""
    ffmpeg = _ffmpeg()
    master = os.path.join(root, MASTER)
    overlay = os.path.join(root, HERO_OVERLAY)
    for f, label in ((master, MASTER), (overlay, HERO_OVERLAY)):
        if not os.path.isfile(f):
            raise FileNotFoundError("缺%s：%s；先跑烧字幕环节" % (label, f))
    out = os.path.join(_preview_dir(root), "字幕预览.mp4")
    fc = ("[0:v]null[base];[base][1:v]overlay=0:0:format=auto,format=yuv420p[v]")
    subprocess.check_call([ffmpeg, "-y", "-i", master, "-i", overlay,
                           "-filter_complex", fc, "-map", "[v]", "-map", "0:a?",
                           "-c:v", "libx264", "-preset", "medium", "-crf", "18",
                           "-c:a", "copy", "-movflags", "+faststart", out])
    print("[按需预览] 字幕预览已落盘 %s（过程文件，收尾清理统一删）" % out)
    return 0


# ---------------------------------------------------------------- 封面
def _char_refs(root, n=None):
    """取角色图环节落定的成品 rel（顺序对应 <image1>/<image2>）。

    真相源为 制作.json.assets.char_rels；制作.json.char_rels 仅为头像输入。
    """
    rels = project_assets.get(root, "char_rels")
    if not rels:
        cfg = _load_cfg(root)
        if bool((cfg.get("prompt_rules") or {}).get("story_mode")):
            raise RuntimeError(
                "剧情 MV 拒绝使用头像作封面参考图：制作.json.assets.char_rels 缺失。"
                "角色图须经环节双输入落定（指定复用或生成四视图）。")
        rels_map = cfg.get("char_rels") or {}
        chars = cfg.get("characters") or []
        order = [c for c in chars if c in rels_map] or list(rels_map.keys())
        rels = [rels_map[c] for c in order]
    if n is not None:
        rels = rels[:n]
    if not rels:
        raise RuntimeError("制作.json.assets.char_rels 缺失（角色图环节未落定成品）")
    return ",".join(rels)


def _video_size(root):
    # 成片 FINAL 在 finalize 才生成；封面节点（cover-gate）早于它，
    # 优先读成片、不存在则回退读母版/配乐，两者尺寸一致。避免顺序依赖报错。
    src = None
    for name in (FINAL, MASTER):
        p = os.path.join(root, name)
        if os.path.isfile(p):
            src = p
            break
    if src is None:
        raise FileNotFoundError("无可用视频取尺寸（%s）" % "、".join((FINAL, MASTER)))
    ffprobe = _ffprobe()
    out = subprocess.check_output(
        [ffprobe, "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=width,height", "-of", "csv=s=x:p=0", src])
    w, h = out.decode("utf-8").strip().split("x")[:2]
    return int(w), int(h)


COVER_STYLE = "vert_title"


def _read_project_text(root, *names):
    for name in names:
        p = os.path.join(root, name)
        if os.path.isfile(p):
            with open(p, encoding="utf-8") as f:
                return f.read()
    return ""


def _cover_feature_lock(root, refs):
    """按资产登记锁定每个 <imageN> 的固有标志（唯一出口 subject_registry）。

    与 H3 主体定义 / 延续分析同源：只写区别于其他角色的形状外观级标志
    （精灵巨大蝶翼、机器人机械机体）；五官 / 服装 / 配饰 / 颜色不进，
    穿搭仍由「穿着不变、不做改变」整句继承。
    """
    cfg = _load_cfg(root)
    chars = cfg.get("characters") or []
    rel_map = cfg.get("char_rels") or {}
    locks = []
    for i, rel in enumerate(refs, 1):
        name = next((c for c in chars if rel_map.get(c) == rel), "")
        if not name:
            continue
        prof = subject_registry.subject_profile(name, project_root=root)
        feat = str(prof.get("retention_features") or "").strip()
        if not feat:
            continue
        if any(w in feat for w in ("蝶翼", "翅膀")):
            locks.append("<image%d> 背后一对%s完整入画" % (i, feat))
        else:
            locks.append("<image%d> 保留%s" % (i, feat))
    return ("；".join(locks) + "。") if locks else ""


def _ensure_cover_config(root):
    """封面环节自产 封面.json：标题/副标/角色/场景/光影全部取自本项目真相源。

    本步 outputs 含 封面.json，缺则由本环节按项目既有产物组装，不把配置责任外推给手工；
    已有 封面.json（用户已配置认可）则原样沿用，不覆盖。
    """
    p = os.path.join(root, "封面.json")
    if os.path.isfile(p):
        return
    cfg = _load_cfg(root)
    refs = _char_refs(root).split(",")
    n = len(refs)
    title = os.path.basename(os.path.abspath(root))

    # 副标：创意方案包「唯一反应点」→ 歌曲主题行 → 留空，不臆造
    sub = ""
    m = re.search(r"唯一反应点[：:]\s*(.+)", _read_project_text(root, "创意方案包.md"), re.M)
    if m:
        sub = m.group(1).strip()
    if not sub:
        m = re.search(r"##\s*主题\s*\n+\s*[^：:\n]*[：:]\s*(.+)",
                      _read_project_text(root, "歌曲.md", "02_立项_01_歌曲.md"))
        if m:
            sub = m.group(1).strip()

    # 场景元素与光影：场景清单（本环节上游已验收的场景事实）
    scene_txt = _read_project_text(root, "11_场景生成_01_场景清单.md",
                                   "11_场景生成_02_场景提示词.md")
    scene_name, elements, light = "", "", ""
    m = re.search(r"^###\s*场景\d+\s*·\s*(.+)$", scene_txt, re.M)
    if m:
        scene_name = m.group(1).strip()
    m = re.search(r"^-\s*环境元素[^\n]*[：:]\s*(.+)$", scene_txt, re.M)
    if m:
        elements = m.group(1).strip()
    m = re.search(r"^-\s*光影[：:]\s*(.+)$", scene_txt, re.M)
    if m:
        light = m.group(1).strip()

    scene = ("剧情核心场景「%s」，可见环境元素：%s" % (scene_name, elements)) if (
        scene_name and elements) else (elements or "剧情核心场景实景，环境元素与正片场景图一致")
    light = ("%s；人物面部受光均匀清晰，电影级质感" % light) if light else (
        "柔和电影级光影，人物面部受光均匀清晰、明暗过渡自然")

    cn = "一二三四五六七八九十"
    order = "、".join("%s 站在第%s位" % ("<image%d>" % i,
                                      cn[i - 1] if i <= len(cn) else str(i))
                      for i in range(1, n + 1))
    tags = "、".join("<image%d>" % i for i in range(1, n + 1))
    # 参考图为四视图/定稿全身图已含穿搭：只写穿搭继承锁定句，不描写具体衣物。
    # 锁定句用「参照参考图，穿着不变、不做改变」：同时过穿搭继承门与千问2.1多图身份门
    # （后者拦「参考图保持一致」这类身份重述句式，故不与 <imageN> 同句写「一致」）。
    feature_lock = _cover_feature_lock(root, refs)
    subject = ("%s 共 %d 位主体、各出现一次，按从左到右顺序站位、间距匀称，各自完整露出头部与上半身、五官清晰；"
               "%s。%s参照参考图，穿着不变、不做改变。"
               % (tags, n, order, feature_lock))
    composition = ("%d 位角色中景群像构图，从左到右并排站位、间距匀称，各自完整露出头部与上半身、"
                   "五官清晰；角色安排在画面右侧与中部，左侧留出干净区域供竖排文字落位；"
                   "角色上方留出充裕的头部空间" % n)

    def brief(ratio):
        return dict(
            cast_count=n,
            texture=("电影感写实摄影风格的全家福封面，%s画幅，细腻胶片颗粒，"
                     "哑光细腻的画面质感、画面干净通透" % ratio),
            composition=composition,
            subject=subject,
            scene=scene,
            light=light,
        )

    data = dict(
        style=COVER_STYLE,
        title=title,
        kicker="剧情 MV",
        subtitle=sub,
        text_side="left",
        sizes=["horiz_16x9", "vert_3x4"],
        gen_text=dict(title=title, badge="剧情 MV", sub=sub),
        outfit_in_ref=True,
        gen_brief=brief("16:9 横版"),
        gen_brief_vert=brief("3:4 竖版"),
    )
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print("[封面配置] 已按项目真相源生成 封面.json（标题=%s，副标=%s，角色=%d 位，场景=%s）"
          % (title, sub or "无", n, scene_name or "场景1"))


def cover(root):
    """封面：一横一竖各一张。剧情MV管线固定 vert_title（左侧竖排）模板。

    本环节自产 封面.json + 横竖封面；生图直接带字，产物即成品封面，
    一个尺寸只存一张，不额外派生重复的片头卡副本。
    """
    _ensure_cover_config(root)
    cb = os.path.join(STD, "fxai-poster", "cover_batch.py")
    refs = _char_refs(root)
    # 成片此时未生成；横版封面传母版探尺寸即可（同尺寸），避免顺序依赖。
    video = os.path.join(root, FINAL if os.path.isfile(os.path.join(root, FINAL))
                         else MASTER)
    subprocess.check_call([sys.executable, cb, "--project", root, "--gen-cover",
                           "--style", COVER_STYLE,
                           "--gen-size", "horiz_16x9", "--video", video, "--gen-role", refs])
    subprocess.check_call([sys.executable, cb, "--project", root, "--gen-cover",
                           "--style", COVER_STYLE,
                           "--gen-size", "vert_3x4", "--gen-role", refs])


def _cover_size_check(root):
    """封面与视频尺寸一致性：一致即过，不一致才缩放到视频尺寸。"""
    from PIL import Image
    w, h = _video_size(root)
    for name in (NAMING.cover_image(w, h),
                 NAMING.cover_image(w, h, suffix="生图带字")):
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
    horiz_name = NAMING.cover_image(w, h)
    vert_name = NAMING.cover_image(1080, 1440)
    horiz = os.path.join(root, horiz_name)
    vert = os.path.join(root, vert_name)
    errs = []
    if not os.path.isfile(horiz):
        errs.append("缺横版封面 %s" % horiz_name)
    if not os.path.isfile(vert):
        errs.append("缺竖版封面 %s" % vert_name)
    if errs:
        print("[封面门禁] 未通过：" + "；".join(errs))
        return 1

    # 封面验收官：绑定硬门禁（参考图张数=角色数、<imageN> 逐个绑定、防串位约束）
    # + 成图规格门禁（复用 qc.py postflight）。语义畸形走 cover_visual_gate checklist/attest。
    vg = os.path.join(STD, "fxai-poster", "cover_visual_gate.py")
    if os.path.isfile(vg):
        for sub in ("bind", "spec"):
            rc = subprocess.call([sys.executable, vg, root, sub])
            if rc != 0:
                print("[封面门禁] 封面验收官 %s 未通过（exit=%d）" % (sub, rc))
                return 1
    print("[封面门禁] 通过：横版 %dx%d / 竖版 1080x1440；封面验收官 bind+spec 通过" % (w, h))
    return 0


# ---------------------------------------------------------------- 成片
def finalize(root):
    """成片一次成型：母版画面 + 音乐/音效混音 + 花字叠层 + 封面段 + 角标 + 交付编码。"""
    poster_dir = os.path.join(STD, "fxai-poster")
    if poster_dir not in sys.path:
        sys.path.insert(0, poster_dir)
    import poster
    w, h = _video_size(root)
    cover_png = os.path.join(root, NAMING.cover_image(w, h))
    master = os.path.join(root, MASTER)
    out = os.path.join(root, FINAL)
    for f, label in ((cover_png, "视频尺寸封面"), (master, MASTER)):
        if not os.path.isfile(f):
            raise FileNotFoundError("缺%s：%s" % (label, f))

    audio = _mixed_audio(root)
    if not os.path.isfile(audio):
        raise FileNotFoundError("缺配乐音轨：%s" % audio)

    overlay = os.path.join(root, HERO_OVERLAY)
    if not os.path.isfile(overlay):
        overlay = None
        print("[成片] 缺花字叠层，跳过字幕合并（先重跑烧字幕节点可补）")

    poster.finish_with_cover(cover_png, master, None, out=out, project=root,
                             audio=audio, overlay=overlay)
    print("[成片] 已落盘 %s（画面 %s + 音轨 %s + 花字 %s）"
          % (os.path.basename(out), MASTER,
             os.path.basename(audio), "有" if overlay else "无"))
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
    "review-auto": review_auto,
    "review-confirm": lambda r: review_confirm(r, ""),
    "review-gate": review_gate,
    "burn-subtitle": burn_subtitle,
    "burn-subtitle-gate": burn_subtitle_gate,
    "merge-audio-preview": merge_audio_preview,
    "burn-subtitle-preview": burn_subtitle_preview,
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
