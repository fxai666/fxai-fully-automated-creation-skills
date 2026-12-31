# -*- coding: utf-8 -*-
"""字幕生成统一对外入口（外观 / 适配器 + 策略分发）。

所有需要「文字 → 字幕」的环节（后期处理、短剧、MV、数字人等）只调本模块的
render_subtitle()，传样式名与参数即可；内部按样式黑箱分发到对应引擎：
  - ASS 配色名（white/cream/mint/gold/sakura/ice/drama_publish）或 "ass" → libass 烧录用 ASS 文件
  - 花字模板名（glow-focus/dianjing/fly-scale/...）        → fxai-huazi 逐帧透明叠层
色系（文字 + 光晕 + 流光 + 星点整套颜色）统一取公共色系集 fxai-common/subtitle_style_set.py。
调用方不认识任何模板实现路径、字体/浏览器/node 依赖，只按返回的 mode 挂滤镜。

模板清单从 fxai-huazi/templates/presets.js 动态读取，新增模板无需改本入口。
"""
import glob
import importlib.util as _iu
import json
import os
import re
import subprocess
import sys

_SKILLS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_COMMON = os.path.join(_SKILLS, "fxai-common")
_SRT2ASS = os.path.join(_SKILLS, "fxai-lyric-subtitle", "scripts", "srt2ass.py")
_HUAZI = os.path.join(_SKILLS, "fxai-huazi")
_PRESETS_JS = os.path.join(_HUAZI, "templates", "presets.js")
_HERO_TIMELINE = os.path.join(_HUAZI, "scripts", "hero_timeline.py")
_RENDER_OVERLAY = os.path.join(_HUAZI, "scripts", "render_overlay.js")
_RENDER_HERO = os.path.join(_HUAZI, "scripts", "render_hero.js")
_HUAZI_COMP = os.path.join(_HUAZI, "scripts", "composite.py")
_STORY_POST = os.path.join(_SKILLS, "fxai-story-mv", "scripts", "story_post.py")

for _p in (_COMMON,):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import subtitle_style as _st  # noqa: E402  固定档字号与 ASS 配色唯一真相源
import subtitle_style_set as _ss  # noqa: E402  公共色系集（模板通用颜色）唯一真相源

ASS_STYLES = set(_st.STYLE_PRESETS) | {"ass"}


def _load_module(name, path):
    spec = _iu.spec_from_file_location(name, path)
    mod = _iu.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def huazi_templates():
    """花字模板名清单：从 presets.js 动态读取 + 题眼巨字 dianjing。"""
    txt = open(_PRESETS_JS, encoding="utf-8").read() if os.path.isfile(_PRESETS_JS) else ""
    names = set(re.findall(r"['\"]([a-z][a-z0-9-]*)['\"]\s*:\s*\{", txt))
    names.discard("compute")
    names.add("dianjing")
    return names


def resolve_style(style, config=None):
    """返回 (engine, style_name)：engine ∈ {'ass', 'huazi'}；未知样式直接报错，不静默降级。"""
    cfg = config or {}
    if cfg.get("theme"):
        _ss.get_theme(cfg["theme"])  # 色系必须来自公共色系集，未知直接报错
    s = style or cfg.get("template") or cfg.get("preset") or _st.DEFAULT_STYLE
    s = str(s).strip()
    if s.lower() in ASS_STYLES:
        return "ass", "ass" if s.lower() == "ass" else s.lower()
    if s in huazi_templates():
        return "huazi", s
    raise ValueError("未知字幕样式 %r；ASS 可选 %s，花字可选 %s"
                     % (s, ", ".join(sorted(ASS_STYLES)), ", ".join(sorted(huazi_templates()))))


def _run(cmd, cwd=None, env=None):
    r = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if r.returncode:
        raise RuntimeError("字幕生成失败：%s\n%s" % (" ".join(map(str, cmd)), (r.stderr or "")[-1500:]))
    return r


def _node_modules(video):
    """playwright-core 所在 node_modules：复用剧情 MV 的探测 + 工作区向上兜底。"""
    sp = _load_module("fxai_story_post_runtime", _STORY_POST)
    try:
        return sp._node_modules(os.path.dirname(os.path.abspath(video)))
    except FileNotFoundError:
        cur = os.path.dirname(os.path.abspath(video))
        for _ in range(5):
            cur = os.path.dirname(cur)
            hits = [c for c in glob.glob(os.path.join(cur, "*", "_tmp", "runtime",
                                                      "node_deps", "node_modules"))
                    if os.path.isdir(os.path.join(c, "playwright-core"))]
            if hits:
                return hits[0]
        raise


def _chrome():
    try:
        gc = json.load(open(os.path.join(os.path.expanduser("~"), ".workbuddy",
                                         "fxai_global.json"), encoding="utf-8"))
        p = (gc.get("chrome_path") or "").strip()
        return p if p and os.path.isfile(p) else ""
    except (OSError, ValueError):
        return ""


def _render_ass(srt, out_dir, style, width, height, name):
    out_ass = os.path.join(out_dir, name + ".ass")
    _run([sys.executable, "-B", _SRT2ASS, srt, out_ass,
          "--size", "%dx%d" % (width, height), "--style", style])
    return {"mode": "ass", "path": out_ass, "style": style, "engine": "fxai-lyric-subtitle/ass"}


def _render_huazi(srt, video, out_dir, style, width, height, fps, frames,
                  cfg, ffmpeg, name):
    s2a = _load_module("fxai_srt2ass_for_huazi", _SRT2ASS)
    segs = s2a.parse_srt(srt)
    if not segs:
        raise RuntimeError("字幕 SRT 无有效条目，无法生成花字时间轴")
    work = os.path.join(out_dir, "_huazi_" + name)
    os.makedirs(work, exist_ok=True)
    axis = os.path.join(work, "lyric_lines.json")
    with open(axis, "w", encoding="utf-8", newline="\n") as f:
        json.dump({"lyric_lines": [{"text": t, "start": round(s, 3), "end": round(e, 3)}
                                   for s, e, t in segs],
                   "duration_sec": round(frames / float(fps), 3)}, f,
                  ensure_ascii=False, indent=2)

    timeline = os.path.join(work, "timeline.json")
    cmd = [sys.executable, "-B", _HERO_TIMELINE, "--lyric", axis, "--out", timeline,
           "--fps", str(fps), "--duration", "%.3f" % (frames / float(fps)),
           "--template", style]
    for key, arg in (("theme", "--theme"), ("font", "--font"), ("bottom", "--bottom"),
                     ("font_size", "--font-size"), ("gap", "--gap"),
                     ("blur_start", "--blur-start"), ("trail_lane", "--trail-lane"),
                     ("trail_dir", "--trail-dir"), ("colors", "--colors"),
                     ("short_line_chars", "--short-line-chars")):
        if cfg.get(key) is not None:
            v = cfg[key]
            cmd += [arg, v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)]
    if cfg.get("vertical") is True:
        cmd += ["--vertical"]
    _run(cmd)
    # hero_timeline CLI 不暴露宽高，按真实分辨率落 PlayRes 与排版基准
    tl = json.load(open(timeline, encoding="utf-8"))
    tl["width"], tl["height"] = int(width), int(height)
    if cfg.get("vertical") is False:
        tl["vertical"] = False
    with open(timeline, "w", encoding="utf-8", newline="\n") as f:
        json.dump(tl, f, ensure_ascii=False, indent=2)

    sp = _load_module("fxai_story_post_runtime", _STORY_POST)
    env = os.environ.copy()
    env["NODE_PATH"] = _node_modules(video)
    renderer = _RENDER_HERO if style == "dianjing" else _RENDER_OVERLAY
    rc = [sp._node_exe(), renderer, "--timeline", timeline,
          "--frames-dir", os.path.join(work, "frames"), "--python", sys.executable]
    if style != "dianjing":
        rc += ["--preset", style]
        if cfg.get("theme"):
            rc += ["--theme", str(cfg["theme"])]
        if cfg.get("colors"):
            rc += ["--colors", json.dumps(cfg["colors"], ensure_ascii=False)]
    chrome = _chrome()
    if chrome:
        rc += ["--chrome", chrome]
    _run(rc, env=env)

    frames_dir = os.path.join(work, "frames")
    # composite.py --preview 固定把透明层写到 frames_dir 同级 _overlay.mov（--out 必填但忽略）
    _run([sys.executable, "-B", _HUAZI_COMP, "--preview",
          "--video", video, "--frames-dir", frames_dir, "--out",
          os.path.join(work, "_out.mov"), "--ffmpeg", ffmpeg])
    return {"mode": "overlay", "path": os.path.join(work, "_overlay.mov"),
            "style": style, "engine": "fxai-huazi/" + style}


def render_subtitle(srt, video, out_dir, *, style=None, config=None,
                    width=None, height=None, fps=None, frames=None,
                    ffmpeg=None, name="subtitle"):
    """统一字幕生成入口（对外唯一签名）。

    style   : 样式名。ASS 配色（white/cream/mint/gold/sakura/ice/drama_publish）或 "ass"，
              或花字模板（glow-focus/dianjing/fly-scale/keyword-pop/rise-fade/
              stagger-fly/karaoke），缺省走 config.template 或全局默认薄荷青。
              色系通过 config.theme 传公共色系集名称（如 mint 薄荷青），
              换色只换 theme，动效模板与整套颜色解耦。
    config  : 样式参数字典，缺省走模板默认值，传入即覆盖；与动效模板正交，可只传其中任意项：
              theme（色系名，须在公共色系集内）、font（字体别名）、font_size（字号）、
              bottom（距底百分比或 px）、vertical（横竖排）、gap / blur_start /
              trail_lane / trail_dir / short_line_chars / colors（色值覆盖）。
              ASS 模板字号走 fxai-common/subtitle_style.py 固定离散档，由规范锁定。
    video   : 源视频，用于探测真实尺寸/帧率与花字逐帧合成。
    返回     : {"mode": "ass"|"overlay", "path": 绝对路径, "style": 样式名, "engine": 引擎}
    """
    engine, s = resolve_style(style, config)
    cfg = config or {}
    out_dir = os.path.abspath(out_dir)
    os.makedirs(out_dir, exist_ok=True)
    from video_meta import probe_video_meta  # 只读真实分辨率；零硬编码
    meta = probe_video_meta(video) if os.path.isfile(video) else {}
    w = int(width or meta.get("w") or 1280)
    h = int(height or meta.get("h") or 768)
    if engine == "ass":
        return _render_ass(os.path.abspath(srt), out_dir, s, w, h, name)
    f = int(round(float(fps or meta.get("fps") or 24)))
    n = int(frames or meta.get("frames") or 0)
    if not ffmpeg:
        from shutil import which
        ffmpeg = which("ffmpeg") or "ffmpeg"
    return _render_huazi(os.path.abspath(srt), os.path.abspath(video), out_dir,
                         s, w, h, f, n, cfg, ffmpeg, name)
