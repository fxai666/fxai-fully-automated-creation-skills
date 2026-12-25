"""后期封面：给定来源 → 出一张竖版主图 PNG（视频后期处理 技能的封面环节）。

定位（2026-12-01 用户定，从短剧产线整段迁来）：
    封面归本技能——烧完字幕、成片尺寸/帧率定稿之后，最后一步铺到片头；
    短剧生成阶段与合并环节都不产出封面。
    同一张竖版主图两用：① 铺在成片第 0 帧（默认 10 帧）；② 平台投稿的作品封面。

本模块只负责「定图」，不负责往视频里拼：
    拼片头在 post_process.py 的 stage 编码里一次成型（封面段与正片同一次编码，
    封面也一起进 ≤1800kbps 交付编码，全片只编一遍）。

封面图来源优先级（resolve 的顺序）：
    1. 显式传入的 png（CLI --cover）——存在即用，跳过生图；
    2. 集目录里已生成过的封面（封面_ep*.png / ep_*_gen_*.png）——同名复用，不重跑 ComfyUI；
    3. 集目录分镜脚本里的 COVER_PROMPT + COVER_ROLE（AST 安全读取）→ 调生图技能现场出图；
    4. 都没有 → 返回 None，由调用方打印告警并跳过封面步骤（不阻断后期）。

提示词口径、角色锚定、多参考图 <imageN> 标签、穿搭校验等判据仍在
`fxai-short-drama/load_drama_spec.py 06`「封面提示词规范」一节；
本模块只按那套判据执行，不另立规矩。
"""

import glob
import os
import shutil
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_SKILLS = os.path.dirname(os.path.dirname(_HERE))          # ~/.workbuddy/skills
_GEN_SKILL = os.path.join(_SKILLS, "fxai-comfyui-image-gen")

COVER_SIZE = (1080, 1920)      # 兼容旧调用的默认尺寸；新逻辑一律走 resolve_dual 按视频尺寸
COVER_FRAMES = 10              # 铺片头帧数（按帧定义，不按秒）
# 另一方向平台封面尺寸（横屏视频配竖版平台封、竖屏视频配横版平台封）；尺寸真源 fxai-poster/cover_sizes.json
PLATFORM_COVER = {"landscape": (1080, 1920), "portrait": (1920, 1080)}


# ------------------------------------------------------------------ 提示词

def load_ep_cover_meta(ep_dir):
    """从集目录的 run_*.py 里 AST 安全提取封面三件套（不执行脚本，规避触发渲染提交）。

    返回 {"prompt": str|None, "role": str|None, "hook": str|None}。
    与 fxai-short-drama/platform_publish._load_cover_meta 同口径：脚本里没有
    COVER_PROMPT 不是错误（短剧侧把它当可选元数据），只是本集不出封面。
    """
    import ast
    var_map = {"COVER_PROMPT": "prompt", "COVER_ROLE": "role", "COVER_HOOK": "hook"}
    meta = {"prompt": None, "role": None, "hook": None}
    pats = ("run_*.py", "run_qsl1_ep*.py", "submit_*.py")
    seen = set()
    for pat in pats:
        for path in glob.glob(os.path.join(ep_dir, pat)):
            if path in seen:
                continue
            seen.add(path)
            try:
                tree = ast.parse(open(path, encoding="utf-8").read())
            except Exception:
                continue
            for node in ast.walk(tree):
                if not isinstance(node, ast.Assign):
                    continue
                for t in node.targets:
                    if not (isinstance(t, ast.Name) and t.id in var_map):
                        continue
                    v = getattr(node.value, "value", None)
                    if t.id == "COVER_ROLE":
                        meta["role"] = (v.strip() or None) if isinstance(v, str) else None
                    elif isinstance(v, str) and v.strip():
                        meta[var_map[t.id]] = v.strip()
    return meta


def _existing_cover(ep_dir):
    """集目录里已出的封面图（优先最大竖版主图）。"""
    cands = []
    for pat in ("封面_ep*.png", "ep_*_gen_*.png", "封面*.png", "cover_ep*.png"):
        cands += glob.glob(os.path.join(ep_dir, pat))
    if not cands:
        return None
    # 竖版多的优先（1080×1920 主图），其次体积大的
    def score(p):
        try:
            return (os.path.getsize(p), p)
        except OSError:
            return (0, p)
    return max(cands, key=score)


# ------------------------------------------------------------------ 生图

def _gen_cover(prompt, role, out_png, size=COVER_SIZE, tag="cover_ep"):
    """调生图技能出一张竖版主图，成功返回路径，失败抛 RuntimeError。"""
    if _GEN_SKILL not in sys.path:
        sys.path.insert(0, _GEN_SKILL)
    import image_gen
    w, h = size
    print("[后期/封面] 生图 %dx%d（role=%s）：%s…" %
          (w, h, role or "空镜", (prompt or "")[:40]), flush=True)
    dst = image_gen.generate_image(prompt, role=role or "woman", width=w, height=h,
                                   tag=tag, save_dir=os.path.dirname(out_png),
                                   timeout=600, allow_no_outfit=True, outfit_in_ref=True)
    if not (dst and os.path.isfile(dst)):
        raise RuntimeError("生图未产出文件")
    if os.path.abspath(dst) != os.path.abspath(out_png):
        shutil.copyfile(dst, out_png)
    return out_png


# ------------------------------------------------------------------ 双版（封面方向跟随视频画幅）

def probe_video_size(video):
    """复用 MV 口径探测视频真实宽高：优先 ffprobe，返回 (w, h)。无视频抛错。"""
    poster = os.path.join(_SKILLS, "fxai-poster")
    if poster not in sys.path:
        sys.path.insert(0, poster)
    import video_size as VS
    (w, h), _src = VS.resolve(video=video)
    return int(w), int(h)


def _adopt_orientation(prompt, w, h):
    """排版样式沿用项目自带提示词，只把画幅措辞按目标画幅适配（不换风格/文案/字体）。

    只改两类词：'竖版海报/横版海报' 与 '画幅方向' 的构图落位说法；其余一字不动。
    提示词里没有这些词就原样返回——不臆造、不改写项目自带文案。
    """
    if not prompt:
        return prompt
    landscape = w >= h
    out = prompt
    if landscape:
        out = out.replace("竖版海报", "横版海报")
        out = out.replace("画面下方三分之一是人物主体、画面上方三分之二留出深色的云海朦胧负空间用于压标题",
                          "画面左侧是人物主体、画面右侧留出深色的云海朦胧负空间用于压标题")
    else:
        out = out.replace("横版海报", "竖版海报")
    return out


def resolve_dual(cover=None, ep_dir=None, auto=True, video=None, size=None, reuse=True):
    """定出横竖两张封面（MV 口径），返回 dict：
       {"video": 与视频同尺寸那张(铺片头用), "platform": 另一方向平台封, "video_size": (w,h), "platform_size": (w,h)}

       video     : 母版/成片路径——横版封面尺寸 = 此视频真实宽高（ffprobe 探测）
       size      : 可选显式 (w,h)，优先于探测（dry-run 无视频时用）
       cover     : 显式指定的图，直接作为视频方向封面（另一方向仍按提示词出）
       reuse     : 集目录已有对应尺寸封面就复用，不重跑 ComfyUI
    """
    ep_dir = os.path.abspath(ep_dir or os.getcwd())
    if size:
        w, h = int(size[0]), int(size[1])
    elif video and os.path.isfile(video):
        w, h = probe_video_size(video)
    else:
        raise RuntimeError("双版封面需给 video（探尺寸）或 size=(w,h)")

    landscape = w >= h
    pw, ph = PLATFORM_COVER["landscape" if landscape else "portrait"]
    video_png = os.path.join(ep_dir, "封面_%dx%d.png" % (w, h))
    platform_png = os.path.join(ep_dir, "封面_%dx%d.png" % (pw, ph))

    # 显式封面：直接作为视频方向封面
    if cover:
        p = os.path.abspath(cover)
        if not os.path.isfile(p):
            raise RuntimeError("指定的封面图不存在：%s" % p)
        video_png = p

    meta = load_ep_cover_meta(ep_dir)
    prompt, role = meta.get("prompt"), meta.get("role")
    result = {"video": None, "platform": None, "video_size": (w, h),
              "platform_size": (pw, ph)}

    # 视频方向封面（铺片头）
    if os.path.isfile(video_png):
        if reuse:
            print("[后期/封面] 复用视频方向封面：%s（%dx%d）" % (video_png, w, h), flush=True)
        result["video"] = video_png
    elif prompt and auto:
        try:
            result["video"] = _gen_cover(
                _adopt_orientation(prompt, w, h), role, video_png, size=(w, h),
                tag="cover_video_%dx%d" % (w, h))
        except Exception as e:
            print("[后期/封面] ⚠ 视频方向封面生图失败：%s" % e, flush=True)

    # 另一方向平台封面（独立生图，不缩放凑数）
    if os.path.isfile(platform_png):
        if reuse:
            print("[后期/封面] 复用平台封面：%s（%dx%d）" % (platform_png, pw, ph), flush=True)
        result["platform"] = platform_png
    elif prompt and auto:
        try:
            result["platform"] = _gen_cover(
                _adopt_orientation(prompt, pw, ph), role, platform_png, size=(pw, ph),
                tag="cover_platform_%dx%d" % (pw, ph))
        except Exception as e:
            print("[后期/封面] ⚠ 平台封面生图失败：%s" % e, flush=True)

    return result


def describe(cover=None, ep_dir=None, frames=COVER_FRAMES):
    """dry-run 用：只说清楚本次封面会从哪来，不读图、不生图、不碰 ComfyUI。"""
    if cover:
        return "用指定图：%s（铺 %d 帧）" % (os.path.basename(str(cover)), frames)
    ep_dir = os.path.abspath(ep_dir or os.getcwd())
    got = _existing_cover(ep_dir)
    if got:
        return "复用集目录已有封面：%s（铺 %d 帧）" % (os.path.basename(got), frames)
    if load_ep_cover_meta(ep_dir).get("prompt"):
        return "按本集 COVER_PROMPT 现场出图（铺 %d 帧）" % frames
    return "本集无封面图也无 COVER_PROMPT —— 跳过"


def resolve(cover=None, ep_dir=None, auto=True, size=COVER_SIZE, reuse=True):
    """定出本次要铺的封面图。返回绝对路径；定不出来返回 None（调用方告警跳过）。

    cover   : 显式封面图路径（CLI --cover）；给了且存在就直接用
    ep_dir  : 集目录（放分镜脚本 / 已生成封面）；默认由调用方给成片所在目录
    auto    : 允许按 COVER_PROMPT 现场生图（False 时只用现成图）
    reuse   : 集目录已有封面就复用，不重跑 ComfyUI
    """
    if cover:
        p = os.path.abspath(cover)
        if not os.path.isfile(p):
            raise RuntimeError("指定的封面图不存在：%s" % p)
        print("[后期/封面] 用指定封面图：%s" % p, flush=True)
        return p

    ep_dir = os.path.abspath(ep_dir or os.getcwd())
    if reuse:
        got = _existing_cover(ep_dir)
        if got:
            print("[后期/封面] 复用集目录已有封面：%s" % got, flush=True)
            return os.path.abspath(got)

    meta = load_ep_cover_meta(ep_dir)
    prompt = meta.get("prompt")
    if not prompt:
        print("[后期/封面] 集目录没有 COVER_PROMPT，也没有现成封面图：%s" % ep_dir, flush=True)
        return None
    if not auto:
        print("[后期/封面] 有 COVER_PROMPT，但未开自动出图（加 --cover-auto 或直接给 --cover）", flush=True)
        return None

    w, h = size
    out_png = os.path.join(ep_dir, "封面_%dx%d.png" % (w, h))
    try:
        return _gen_cover(prompt, meta.get("role"), out_png, size=size,
                          tag="cover_%s_%dx%d" % (os.path.basename(ep_dir), w, h))
    except Exception as e:
        print("[后期/封面] ⚠ 生图失败：%s —— 本次跳过封面步骤；"
              "可用 --cover 指定现成图，或确认 ComfyUI 在线后重试。" % e, flush=True)
        return None
