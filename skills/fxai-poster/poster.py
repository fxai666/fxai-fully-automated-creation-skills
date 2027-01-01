#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""fxai-poster · 海报与图片设计（网页模式 / 生图模式 / 混合模式）

三种模式：
  web     HTML/CSS 排版 -> Chrome headless 截图（文字为主、排版精确）
  image   ComfyUI 千问生图（真实质感 / 人物 / 场景）
  hybrid  先生图做底图 -> 网页叠字排版 -> 截图（质感 + 精准文字）

产物统一落 <out>/<name>.png；--attach-video 可直接铺到视频首帧。
"""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile

SKILL = os.path.dirname(os.path.abspath(__file__))
THEMES = os.path.join(SKILL, "themes")

_SKILLS = os.path.dirname(SKILL)
sys.path.insert(0, os.path.join(_SKILLS, "fxai-scene-gen"))
sys.path.insert(0, os.path.join(_SKILLS, "fxai-audio-video"))
sys.path.insert(0, os.path.join(_SKILLS, "fxai-slide-video"))

# 浏览器寻址、品牌信息、ffmpeg 全部委托对应技能，本技能不自己探测、不写死地址
from gpu import chrome_exe, brand, official_site_url  # noqa: E402

# 截图与 ffmpeg 的临时目录（中文路径会让 ffmpeg 滤镜 / file:// 解析失败）
BURN = os.path.join(tempfile.gettempdir(), "fxai_burn", "poster")


# ---------------------------------------------------------------- 基础

def default_brand():
    b = brand() or {}
    return b.get("name") or "凤希AI"


def default_site():
    """海报底部只显示域名，不带协议与尾斜杠。"""
    try:
        u = official_site_url()
    except Exception:
        u = "https://" + ((brand() or {}).get("official_site") or "www.fxai.site")
    u = u.strip()
    for p in ("https://", "http://"):
        if u.startswith(p):
            u = u[len(p):]
    return u.rstrip("/")


def load_theme(name):
    path = os.path.join(THEMES, name if name.endswith(".css") else name + ".css")
    if not os.path.isfile(path):
        avail = ", ".join(sorted(f[:-4] for f in os.listdir(THEMES) if f.endswith(".css")))
        raise SystemExit("! 没有主题 %s，可用：%s" % (name, avail))
    return open(path, encoding="utf-8").read()


def _esc(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def _lines(s):
    """标题支持 | 或 \\n 分行"""
    return [x.strip() for x in str(s).replace("\\n", "|").split("|") if x.strip()]


# ---------------------------------------------------------------- 网页模板

def build_html(css_vars, tag, title, kicker, sub, keys, brand, site,
               bg_image=None, overlay=0.55):
    """三段结构海报：胶囊标签 → 大标题 → 关键词 + 品牌条。
    bg_image 存在时为混合模式：底图铺满 + 暗色蒙板保证文字可读。"""
    tl = _lines(title) or [""]
    h1 = "<br>".join(
        _esc(t) if i == 0 else '<em>%s</em>' % _esc(t)
        for i, t in enumerate(tl))
    key_html = "".join('<div class="key">%s</div>' % _esc(k) for k in keys)
    bg_css = ('background-image:linear-gradient(165deg,%s 0%%,%s 46%%,%s 100%%);'
              % (css_vars.get("--bg1", "#070c18"), css_vars.get("--bg2", "#0d1830"),
                 css_vars.get("--bg3", "#0a1226")))
    img_css = ""
    if bg_image:
        img_css = ('body::after{content:"";position:absolute;inset:0;'
                   'background:url("%s") center/cover no-repeat;'
                   'opacity:%s;}' % (bg_image, overlay))

    return """<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"><style>
*{margin:0;padding:0;box-sizing:border-box}
html,body{width:100%%;height:100%%;overflow:hidden}
body{%s background-color:%s;font-family:%s;color:%s;position:relative}
body::before{content:"";position:absolute;inset:0;z-index:0;
  background-image:linear-gradient(%s 1px,transparent 1px),
                   linear-gradient(90deg,%s 1px,transparent 1px);
  background-size:48px 48px;
  -webkit-mask-image:radial-gradient(circle at 50%% 38%%,#000 0%%,transparent 76%%);
          mask-image:radial-gradient(circle at 50%% 38%%,#000 0%%,transparent 76%%)}
%s
.wrap{position:relative;z-index:2;padding:74px 60px;height:100%%;
  display:flex;flex-direction:column}
.chip{display:inline-flex;align-items:center;gap:13px;align-self:flex-start;
  padding:13px 27px;border-radius:999px;border:1.5px solid %s;
  background:%s;font-size:27px;letter-spacing:3px;color:%s;font-weight:700}
.chip i{width:11px;height:11px;border-radius:50%%;background:%s;display:block}
.spacer{flex:1}
.kicker{font-size:31px;letter-spacing:5px;color:%s;font-weight:700;margin-bottom:26px}
.h1{font-size:88px;line-height:1.18;font-weight:800;letter-spacing:1px;margin-bottom:14px}
.h1 em{font-style:normal;color:%s}
.rule{width:132px;height:6px;border-radius:3px;margin:44px 0 34px;
  background:linear-gradient(90deg,%s,%s)}
.sub{font-size:33px;line-height:1.5;color:%s;font-weight:600}
.keys{display:flex;gap:16px;margin-top:44px}
.key{padding:13px 26px;border-radius:14px;font-size:28px;font-weight:700;
  background:%s;border:1.5px solid %s;color:%s}
.brand{position:absolute;left:60px;right:60px;bottom:74px;z-index:2;
  display:flex;align-items:center;justify-content:space-between;
  padding-top:26px;border-top:1.5px solid %s}
.brand b{font-size:31px;letter-spacing:2px;color:%s;font-weight:800}
.brand span{font-size:24px;color:%s;letter-spacing:1px;font-weight:600}
</style></head><body>
<div class="wrap">
  %s
  <div class="spacer"></div>
  %s
  <div class="h1">%s</div>
  <div class="rule"></div>
  %s
  %s
  <div class="spacer"></div>
</div>
%s
</body></html>
""" % (
        bg_css, css_vars.get("--bg1", "#070c18"),
        css_vars.get("--font", '"Microsoft YaHei",sans-serif'),
        css_vars.get("--ink", "#f5fbe8"),
        css_vars.get("--grid", "rgba(255,255,255,.05)"),
        css_vars.get("--grid", "rgba(255,255,255,.05)"),
        img_css,
        css_vars.get("--ac", "#38bdf8"), css_vars.get("--acsoft", "rgba(56,189,248,.1)"),
        css_vars.get("--ac", "#38bdf8"), css_vars.get("--ac", "#38bdf8"),
        css_vars.get("--ink3", "#7f93b5"),
        css_vars.get("--hl", "#f5c451"),
        css_vars.get("--rule1", "#38bdf8"), css_vars.get("--rule2", "#f5c451"),
        css_vars.get("--ink2", "#b9c8de"),
        css_vars.get("--panelrgba", "rgba(255,255,255,.07)"),
        css_vars.get("--panelborder", "rgba(255,255,255,.16)"),
        css_vars.get("--ink", "#f5fbe8"),
        css_vars.get("--panelborder", "rgba(255,255,255,.16)"),
        css_vars.get("--ink", "#f5fbe8"), css_vars.get("--ink3", "#7f93b5"),
        ('<div class="chip"><i></i>%s</div>' % _esc(tag)) if tag else "",
        ('<div class="kicker">%s</div>' % _esc(kicker)) if kicker else "",
        h1,
        ('<div class="sub">%s</div>' % _esc(sub)) if sub else "",
        ('<div class="keys">%s</div>' % key_html) if keys else "",
        ('<div class="brand"><b>%s</b><span>%s</span></div>' % (_esc(brand), _esc(site)))
        if (brand or site) else "",
    )


def screenshot(html_path, png_path, w, h):
    cmd = [chrome_exe(), "--headless=new", "--disable-gpu", "--no-sandbox",
           "--hide-scrollbars", "--force-device-scale-factor=1",
           "--window-size=%d,%d" % (w, h),
           "--screenshot=%s" % png_path, "file:///" + html_path.replace("\\", "/")]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0 or not os.path.isfile(png_path):
        raise SystemExit("! 截图失败：%s" % (r.stderr[-500:] or "无产物"))
    return png_path


def parse_vars(css):
    """从主题 CSS 的 :root{} 里取出变量"""
    out = {}
    body = css.split(":root", 1)[-1]
    body = body.split("}", 1)[0] if "}" in body else body
    for decl in body.split(";"):
        if ":" in decl:
            k, v = decl.split(":", 1)
            k = k.strip()
            if k.startswith("--"):
                out[k] = v.strip()
    return out


# ---------------------------------------------------------------- 三种模式

def gen_web(out_png, w, h, theme, tag, title, kicker, sub, keys, brand, site):
    v = parse_vars(load_theme(theme))
    html = build_html(v, tag, title, kicker, sub, keys, brand, site)
    os.makedirs(BURN, exist_ok=True)
    hp = os.path.join(BURN, "p.html")
    open(hp, "w", encoding="utf-8").write(html)
    screenshot(hp, os.path.join(BURN, "p.png"), w, h)
    shutil.copy(os.path.join(BURN, "p.png"), out_png)
    return out_png


def gen_image(out_png, w, h, prompt, subdir="poster_img", tag=None, role=None,
               force=False, outfit_in_ref=False, model=None):
    """生图：委托 fxai-scene-gen。role=None 纯画面；封面要人物时传作品自己的角色参考图相对路径。

    本地 GPU / 云端容器走同一个 HTTP 接口，服务寻址由 fxai-workflow 负责，本处不写地址。
    model: 图片模型 slug（qwen21 / h3），None=该任务默认模型；透传到底层生图技能。
    """
    from scene_gen import gen_scene_image
    dst, rel = gen_scene_image(prompt, role=role, w=w, h=h,
                               tag=tag or "poster", subdir=subdir, force=force,
                               outfit_in_ref=outfit_in_ref, model=model)
    shutil.copy(dst, out_png)
    return out_png


def gen_hybrid(out_png, w, h, theme, prompt, tag, title, kicker, sub, keys,
               brand, site, overlay=0.55, subdir="poster_img", role=None):
    """先生图 → 当底图 → 网页叠字 → 截图"""
    os.makedirs(BURN, exist_ok=True)
    bg_tmp = os.path.join(BURN, "bg.png")
    gen_image(bg_tmp, w, h, prompt, subdir=subdir,
              tag=(tag or "poster") + "_bg", role=role)
    v = parse_vars(load_theme(theme))
    html = build_html(v, tag, title, kicker, sub, keys, brand, site,
                      bg_image="bg.png", overlay=overlay)
    hp = os.path.join(BURN, "p.html")
    open(hp, "w", encoding="utf-8").write(html)
    screenshot(hp, os.path.join(BURN, "p.png"), w, h)
    shutil.copy(os.path.join(BURN, "p.png"), out_png)
    return out_png


# ---------------------------------------------------------------- 接入视频首帧

def _png_size(png, ffprobe):
    """读封面 PNG 像素宽高（ffprobe 已随 libass ffmpeg 一起定位，不依赖 PIL）。"""
    r = subprocess.run([ffprobe, "-v", "error", "-select_streams", "v:0",
                        "-show_entries", "stream=width,height",
                        "-of", "csv=s=x:p=0", png],
                       capture_output=True, text=True)
    txt = (r.stdout or "").strip()
    if "x" in txt:
        a, b = txt.split("x")[:2]
        try:
            return int(a), int(b)
        except ValueError:
            pass
    return None


def _cover_fit(png, w, h, ffprobe, tag=""):
    """封面铺进视频的缩放滤镜：**永远「填满」，绝不出黑边**（2026-12-12 用户定）。

    旧做法 `decrease + pad` 是「整张塞进去、空的地方补黑」——封面与成片比例一旦不同
    （如 1920×1080 铺进 1280×768），上下就各多一条黑杠，观感像「顶部没铺满」。
    用户口径：顶部要 100% 覆盖上去。

    现规则：
      1. 比例一致（相对误差 ≤0.5%）→ `scale=w:h`，不裁不补，构图完全不动（正路）；
      2. 比例不一致 → `increase + crop` 居中裁，宁可切掉边缘也不留黑边（兜底）；
         同时打告警：封面必须按成片尺寸原生直出（fxai-poster 12 册），此处只是兜底。
    """
    size = _png_size(png, ffprobe)
    if not size:
        print("[warn] 读不到封面尺寸，按填满裁切处理：%s" % png)
        return ("scale=%d:%d:force_original_aspect_ratio=increase,"
                "crop=%d:%d:(iw-%d)/2:(ih-%d)/2" % (w, h, w, h, w, h))
    pw, ph = size
    pw, ph = max(2, pw // 2 * 2), max(2, ph // 2 * 2)
    # 用「最接近的整数倍缩放」判断比例是否一致，防浮点误差误判
    if abs(pw * h - ph * w) <= 0.005 * max(pw * h, ph * w):
        return "scale=%d:%d" % (w, h)
    print("[poster] 封面 %dx%d 与视频 %dx%d 比例不一致（%s），已按「等比填满 + 居中裁」贴合；"
          "正路是用 derive_head_from_cover() 从母版派生到成片尺寸"
          % (pw, ph, w, h, tag or os.path.basename(png)))
    return ("scale=%d:%d:force_original_aspect_ratio=increase,"
            "crop=%d:%d:(iw-%d)/2:(ih-%d)/2" % (w, h, w, h, w, h))


def derive_head_from_cover(cover, video, out=None, align="top", size=None, text_side="left"):
    """从**封面母版**派生「视频首帧片头卡」—— 只缩放，不重新生图（2026-12-12 用户定）。

    🔴 为什么不得再单独生一张（实测事故《云上清欢》）：
      同一份 `gen_brief` 跑两次，1920×1080 与 1280×768 的文字位置、人物站位、天空占比
      全都不一样（顶部还多留一大截空），贴进视频就成了「另一张海报」，用户一眼判错。
      用户口径：**片头卡就是封面母版缩小，排版一丝都不许变**。

    规则：
      1. 比例一致（≤0.5%）→ `scale=W:H` 纯缩放，排版 100% 一致（正路）；
      2. 比例不一致 → 等比填满 + **顶部对齐**裁（crop y=0），保顶部排版不动，底部多出的裁掉。
         这是「封面迁就成片」的兜底路径：视频尺寸不动（2026-12-12 用户定），
         片头卡按成片尺寸派生，裁掉的只是母版边缘多出的部分。
    """
    import audio_video as av
    ffmpeg = av.ffmpeg_libass()
    ffprobe = os.path.join(os.path.dirname(ffmpeg),
                           "ffprobe.exe" if ffmpeg.endswith(".exe") else "ffprobe")
    m = None
    w, h = 0, 0
    if size:
        try:
            if isinstance(size, (tuple, list)):
                w, h = int(size[0]), int(size[1])
            else:
                a_, b_ = str(size).lower().replace("×", "x").split("x")[:2]
                w, h = int(a_), int(b_)
        except Exception:
            w, h = 0, 0
    if not w or not h:
        w, h = 0, 0
        try:
            import video_meta  # 唯一口径（fxai-common）
            mm = video_meta.probe_video_meta(video)
            w, h = int(mm["w"]), int(mm["h"])
        except Exception:
            r = subprocess.run([ffprobe, "-v", "error", "-select_streams", "v:0",
                                "-show_entries", "stream=width,height",
                                "-of", "csv=s=x:p=0", video], capture_output=True, text=True)
            txt = (r.stdout or "").strip()
            if "x" in txt:
                a, b = txt.split("x")[:2]
            w, h = int(a), int(b)
    if not w or not h:
        raise SystemExit("! 读不到成片尺寸，无法派生片头卡：%s" % video)
    w, h = w // 2 * 2, h // 2 * 2

    size = _png_size(cover, ffprobe)
    if not size:
        raise SystemExit("! 读不到封面尺寸：%s" % cover)
    cw, ch = size
    out = out or cover.replace(".png", "_片头卡_%dx%d.png" % (w, h))

    if abs(cw * h - ch * w) <= 0.005 * max(cw * h, ch * w):
        vf = "scale=%d:%d" % (w, h)
        note = "比例一致 → 纯缩放，排版与母版一致"
    else:
        y = 0 if align == "top" else "(ih-%d)/2" % h
        # 居中裁会切掉文字侧留白：只认 left/right，其余一律锁左（竖排默认贴左）。
        side = str(text_side or "").strip().lower()
        if side != "right":
            side = "left"
        if side == "left":
            x = 0
            side_note = "左侧（保文字留白）"
        else:
            x = "iw-ow"
            side_note = "右侧（保文字留白）"
        vf = ("scale=%d:%d:force_original_aspect_ratio=increase,"
              "crop=%d:%d:%s:%s" % (w, h, w, h, x, y))
        note = ("母版 %dx%d 与成片 %dx%d 比例不一致，已按「等比填满 + 水平%s + 垂直%s对齐」裁切"
                "（视频尺寸不动，封面迁就成片，文字侧留白不丢）"
                % (cw, ch, w, h, side_note, "顶部" if align == "top" else "居中"))
    r = subprocess.run([ffmpeg, "-y", "-v", "error", "-i", cover, "-vf", vf,
                        "-frames:v", "1", out], capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit("! 派生片头卡失败：%s" % (r.stderr or "")[-500:])
    print("[poster] 片头卡 %dx%d ← 母版 %s（%s）" % (w, h, os.path.basename(cover), note))
    return out


def attach_to_video(png, video, out=None, frames=10, fps=None,
                    bed_db=-56.0, bed_hz=25, dur=None):
    """把海报做成 **frames 帧**片段拼到视频前（平台安全版）。

    🔴 **顺序规则：BGM 混音必须在铺封面之后**（`bed` 垫音不动，仍是 25Hz 正弦）。
    封面段自带的是垫音，不是 BGM；要让整条音轨从第 0 帧（封面第一帧）就响着配乐，
    做法是把铺完封面的成片再混一次 BGM —— `mix_bgm` 本来就铺满整片，
    封面这一截自然被覆盖。反过来「先混 BGM 再铺封面」会把封面段替换成垫音，
    BGM 在第 0 帧缺一截，平台可能把开头当空白。规范见 04 册「铺封面与 BGM 的先后」。

    🔴 封面段长度**按帧定义，不按秒**：默认 **10 帧**（25fps 下 0.4s）。
    抖音实测：10 帧版在主页「动态封面」（观众端开关，默认开，会播视频开头一小段并循环）
    里不跳变；1 秒版会把正片第一个镜头卷进循环窗口，看着「闪」。
    帧数越少越安全，但也越看不清——10 帧是「不闪」与「还看得见一眼」的平衡点。
    ⚠️ 出片段必须用 `trim=end_frame` 卡死帧数，不得只给 `-t 秒数`：浮点取整会出 9 或 11 帧。

    🔴 另外两个致命点，都踩过：
    1. **不得用 anullsrc**：全零采样会被平台转码器判成「空音频块」，从第一个
       有声采样点开始切，画面还在原地 → 音画错位（视频号表现是「咔嚓跳一下、
       后面口型全跑」）。改成垫次声正弦（有真实采样、听不见），末尾淡出。
    2. **必须 faststart**：moov 在 mdat 后面时，网页端上传/转码解析容易异常。
       一次 filter_complex 编码（不做 concat copy），时间戳天然连续，顺带锁成 CFR。

    参数 bed_db / bed_hz：垫底用的是**次声正弦**（默认 25Hz，输入 -56dB），不是粉噪。
    ⚠️ 封面段这 0.4s 里只有垫音、没有 BGM —— 所以 **BGM 必须排在铺封面之后混**（见上）。
    🔴 历史教训：40Hz @ 输出 -50dB 被用户否了两次 ——「呼呼呼」「我音箱放出来很大」。
    原因是**带低音单元的音箱推得出 40Hz**，-50dBFS 约合 55dB SPL，高于室内底噪，
    在低音炮上就是一片隆隆声。「手机外放听不见」不等于音箱听不见，别按手机估。
    现在压到 25Hz、输出约 -72dB：低于人耳在本底噪声下的可闻阈，也低于多数音箱下潜。
    ⚠️ AAC 对 25Hz 有约 18dB 编码损失（实测 -40→-58 / -50→-68 / -60→-78 / -70→-90），
    改电平必须按映射重测，别拿输入值当输出值。
    bed_db=None 可关掉，但平台该裁还是裁 —— 那说明问题不在电平，见 04 册 Plan B。

    兼容参数 dur：老调用传秒数时按 `round(dur * fps)` 折算成帧数，仅作过渡。
    """
    import audio_video as av
    ffmpeg = av.ffmpeg_libass()
    ffprobe = os.path.join(os.path.dirname(ffmpeg),
                           "ffprobe.exe" if ffmpeg.endswith(".exe") else "ffprobe")
    os.makedirs(BURN, exist_ok=True)
    b_png, b_in, b_out = "poster.png", "in.mp4", "with_cover.mp4"
    shutil.copy(png, os.path.join(BURN, b_png))
    shutil.copy(video, os.path.join(BURN, b_in))

    def probe(sel, entries):
        return subprocess.run([ffprobe, "-v", "error", "-select_streams", sel,
                               "-show_entries", entries, "-of", "csv=s=x:p=0", b_in],
                              cwd=BURN, capture_output=True, text=True).stdout.strip()

    a = probe("a:0", "stream=sample_rate,channels")
    rate, ch = ("48000", "1")
    if "x" in a:
        r0, c0 = a.split("x")[:2]
        rate = "48000" if r0 not in ("44100", "48000") else r0
        ch = c0 or "1"
    ch = "2" if ch == "2" else "1"
    layout = "stereo" if ch == "2" else "mono"

    v = probe("v:0", "stream=width,height")
    pw, ph = (v.split("x")[:2] if "x" in v else ("1080", "1920"))
    pw, ph = int(pw) // 2 * 2, int(ph) // 2 * 2

    # 帧率：显式给了就用，没给就探源片（封面段按帧定义，fps 必须准）
    if not fps:
        fr = probe("v:0", "stream=r_frame_rate")
        try:
            n, d = (fr.split("/") + ["1"])[:2]
            fps = int(round(float(n) / float(d or 1)))
        except Exception:
            fps = 25
    fps = int(fps) or 25

    # 兼容老的 dur 调用：按秒折算成帧
    if dur is not None:
        frames = max(1, int(round(float(dur) * fps)))
    frames = int(frames) or 10
    cover_sec = frames / float(fps)

    fit = _cover_fit(png, pw, ph, ffprobe)
    fc = (
        # 封面段：trim=end_frame 卡死帧数（只给 -t 会出 9/11 帧）
        "[0:v]%s,setsar=1,fps=%d,trim=end_frame=%d,setpts=PTS-STARTPTS,"
        "format=yuv420p[v0];"
        "[1:v]%s,setsar=1,fps=%d,format=yuv420p[v1];"
        "[v0][v1]concat=n=2:v=1:a=0[v];"
        "[2:a]volume=%.1fdB,aformat=sample_fmts=fltp:sample_rates=%s:channel_layouts=%s,"
        "atrim=end=%.4f,asetpts=PTS-STARTPTS,afade=t=out:st=%.3f:d=0.06[a0];"
        "[1:a]aformat=sample_fmts=fltp:sample_rates=%s:channel_layouts=%s,"
        "asetpts=PTS-STARTPTS[a1];"
        "[a0][a1]concat=n=2:v=0:a=1[a]"
        % (fit, fps, frames, fit, fps, bed_db, rate, layout, cover_sec,
           max(0.0, cover_sec - 0.06), rate, layout))

    r = subprocess.run(
        [ffmpeg, "-y",
         "-loop", "1", "-framerate", str(fps), "-t", "%.4f" % (cover_sec + 0.2), "-i", b_png,
         "-i", b_in,
         "-f", "lavfi", "-t", "%.4f" % (cover_sec + 0.2),
         "-i", "sine=frequency=%d:sample_rate=%s" % (int(bed_hz), rate),
         "-filter_complex", fc, "-map", "[v]", "-map", "[a]",
         "-c:v", "libx264", "-preset", "medium", "-crf", "18",
         "-maxrate", "8M", "-bufsize", "16M",
         "-pix_fmt", "yuv420p", "-r", str(fps), "-g", str(fps * 2),
         "-profile:v", "high", "-level", "4.1",
         "-c:a", "aac", "-b:a", "192k", "-ar", rate, "-ac", ch,
         "-movflags", "+faststart", b_out],
        cwd=BURN, capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit("! 首帧拼接失败：%s" % r.stderr[-1200:])

    out = out or video.replace(".mp4", "_带封面.mp4")
    shutil.copy(os.path.join(BURN, b_out), out)
    return out


def finish_with_cover(png, video, ass, out=None, frames=10, fps=None,
                      bed_db=-56.0, bed_hz=25, verify=True, mark=True,
                      project=None, audio=None, overlay=None):
    """一次成型出 MV 成片：封面段 + 字幕烧录 + 右下角 AI 角标 + 1600k 交付编码，一次 filter_complex 搞定。

    🔴 为什么要有这个函数（MV 交付最省流程，2026-11-27 立）：
      旧两步法 = `attach_to_video(贴封面, crf18/8M) → burn_subtitle(烧字幕, 1800k)`。
      中间落一个高码率片（实测 5932 kbps / 172MB），再全片重编码一次到 1600k ——
      两次全片重编码、多一个 172MB 中间文件、字幕被压两遍。
      本函数把「拼封面段 + 烧字幕 + 交付编码」合成一次编码：从干净合并片（最高质量源）
      一次成型到 ≤1800 kbps，只编码一遍，字幕边缘只被处理一次。
      规格与判据见 fxai-standard/scripts/load_std_spec.py 12 §「贴封面交付一次成型」。

    ★ 字幕时间轴：字幕滤镜挂在 concat **之前**的正片分支 [1:v]，用原始「字幕.ass」
      （**不平移**）。拼上封面段后正片整体后移封面段时长，字幕自动对齐 ——
      无需另造「字幕_带封面.ass」平移版。若把字幕挂在 concat 之后的 [v] 上，
      才必须平移，别那么做。

    ★ 音轨：MV 的正片音轨本身就是配乐，封面段用 25Hz 垫音（同 attach_to_video），
      不需要再混 BGM（「BGM 最后混」那条是短剧/幻灯片场景，MV 不适用）。

    编码出口：码率参数只走 fxai-common/video_encode.py 的 delivery_venc()（按短边档位取目标与上限），
    本函数不写死 -b:v / -crf；完成后 assert_delivery_bitrate() 验收。

    ★ AI 标识（2026-12-12 用户定，由本函数统一落地，不靠事后手工补）：
      1) 显式角标：全局配置 `brand.ai_mark_text` 有值才叠；`aigc_mark.make_mark_png()` 现生成
         品牌角标 PNG，overlay 在 concat **之后**，有配置时封面段与正片都常驻，位置右下距边 24px；
         配置未设时 `make_mark_png()` 返回 None，本函数跳过叠加。
      2) 隐式标识：`project` 给了就在编码完成后 `aigc_mark.embed(out, project)` 写 AIGC 元数据并回读校验；
         不给 project 时只叠角标（供纯拼图场景），由调用方补隐式标识。
      `mark=False` 可显式关闭叠加；全局配置未设文案时自动跳过叠加，隐式标识不受影响。
    """
    import audio_video as av
    _common = os.path.join(os.path.dirname(os.path.dirname(SKILL)), "fxai-common")
    if _common not in sys.path:
        sys.path.insert(0, _common)
    import video_encode as venc
    import aigc_mark as amark

    ffmpeg = av.ffmpeg_libass()
    ffprobe = os.path.join(os.path.dirname(ffmpeg),
                           "ffprobe.exe" if ffmpeg.endswith(".exe") else "ffprobe")
    os.makedirs(BURN, exist_ok=True)
    b_png, b_in, b_ass, b_out = "poster.png", "in.mp4", "sub.ass", "finish.mp4"
    b_audio, b_overlay = "audio.wav", "overlay.mov"
    shutil.copy(png, os.path.join(BURN, b_png))
    shutil.copy(video, os.path.join(BURN, b_in))
    if ass:
        shutil.copy(ass, os.path.join(BURN, b_ass))
    if audio:
        shutil.copy(audio, os.path.join(BURN, b_audio))
    if overlay:
        shutil.copy(overlay, os.path.join(BURN, b_overlay))

    def probe(sel, entries, path=None):
        return subprocess.run([ffprobe, "-v", "error", "-select_streams", sel,
                               "-show_entries", entries, "-of", "csv=s=x:p=0", path or b_in],
                              cwd=BURN, capture_output=True, text=True).stdout.strip()

    a = probe("a:0", "stream=sample_rate,channels", b_audio if audio else None)
    rate, ch = ("48000", "2")
    if "x" in a:
        r0, c0 = a.split("x")[:2]
        rate = "48000" if r0 not in ("44100", "48000") else r0
        ch = c0 or "2"
    ch = "2" if ch == "2" else "1"
    layout = "stereo" if ch == "2" else "mono"

    v = probe("v:0", "stream=width,height")
    pw, ph = (v.split("x")[:2] if "x" in v else ("1080", "1920"))
    pw, ph = int(pw) // 2 * 2, int(ph) // 2 * 2
    if not fps:
        fr = probe("v:0", "stream=r_frame_rate")
        try:
            n, d = (fr.split("/") + ["1"])[:2]
            fps = int(round(float(n) / float(d or 1)))
        except Exception:
            fps = 24
    fps = int(fps) or 24
    frames = max(1, int(frames))
    cover_sec = frames / float(fps)

    idx = 3
    mark_idx = overlay_idx = audio_idx = None
    mark_png = None
    if mark:
        mark_png, _mw, _mh = amark.make_mark_png(os.path.join(BURN, "mark.png"))
        if mark_png:
            mark_idx = idx
            idx += 1
    if overlay:
        overlay_idx = idx
        idx += 1
    if audio:
        audio_idx = idx
        idx += 1

    fit = _cover_fit(png, pw, ph, ffprobe)
    _sub = (",subtitles=filename=%s" % b_ass) if ass else ""
    v1 = "[1:v]%s,setsar=1,fps=%d,format=yuv420p%s" % (fit, fps, _sub)
    if overlay:
        v1 += "[vbase];[vbase][%d:v]overlay=0:0:format=auto" % overlay_idx
    v1 += "[v1]"
    a1 = ("[%d:a]" % audio_idx if audio else "[1:a]") + (
        "aformat=sample_fmts=fltp:sample_rates=%s:channel_layouts=%s,"
        "asetpts=PTS-STARTPTS[a1];" % (rate, layout))
    fc = (
        "[0:v]%s,setsar=1,fps=%d,trim=end_frame=%d,setpts=PTS-STARTPTS,"
        "format=yuv420p[v0];"
        "%s;"
        "[v0][v1]concat=n=2:v=1:a=0[vcat];"
        "%s"
        "[2:a]volume=%.1fdB,aformat=sample_fmts=fltp:sample_rates=%s:channel_layouts=%s,"
        "atrim=end=%.4f,asetpts=PTS-STARTPTS,afade=t=out:st=%.3f:d=0.06[a0];"
        "%s"
        "[a0][a1]concat=n=2:v=0:a=1[a]"
        % (fit, fps, frames,
           v1,
           (amark.overlay_filter("vcat", mark_idx) + "[v];") if mark_png else "[vcat]null[v];",
           bed_db, rate, layout, cover_sec, max(0.0, cover_sec - 0.06),
           a1)
    )
    cmd = [ffmpeg, "-y", "-hide_banner", "-loglevel", "warning",
           "-loop", "1", "-framerate", str(fps), "-t", "%.4f" % (cover_sec + 0.2), "-i", b_png,
           "-i", b_in,
           "-f", "lavfi", "-t", "%.4f" % (cover_sec + 0.2),
           "-i", "sine=frequency=%d:sample_rate=%s" % (int(bed_hz), rate)]
    if mark_png:
        cmd += amark.mark_args(os.path.basename(mark_png))
    if overlay:
        cmd += ["-i", b_overlay]
    if audio:
        cmd += ["-i", b_audio]
    cmd += ["-filter_complex", fc, "-map", "[v]", "-map", "[a]"]
    cmd += venc.delivery_venc(audio_copy=False, audio_bps=192000)
    cmd += ["-r", str(fps), "-g", str(fps * 2), "-profile:v", "high", "-level", "4.1",
            "-ar", rate, "-ac", ch, b_out]
    r = subprocess.run(cmd, cwd=BURN, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise SystemExit("! 一次成型失败：%s" % r.stderr[-1600:])

    if not out:
        # 成片名程序推导：母版_/合并_ 前缀直接换成 成片_（同名覆盖无封面中间成片）；
        # 其余文件名兜底加 _成片 后缀。交付只留「母版 + 成片」两个视频。
        import re as _re
        _vname = os.path.basename(str(video))
        _stem = _re.sub(r"^(母版|合并)_", "成片_", _vname)
        if _stem == _vname:
            _stem = _vname.replace(".mp4", "_成片.mp4")
        out = os.path.join(os.path.dirname(str(video)), _stem)
    shutil.copy(os.path.join(BURN, b_out), out)
    if project:
        # 隐式标识与显式角标成对出现：写完立刻回读，不过即判出片失败
        amark.embed(out, project)
        print("[finish_with_cover] 隐式 AI 标识已写入并回读通过（%s）" % project)
    if verify:
        kbps = venc.assert_delivery_bitrate(out, ffprobe)
        print("[finish_with_cover] 交付码率 %.0f kbps 在档位上限内 ✓" % kbps)
        if mark_png:
            print("[finish_with_cover] 右下角「%s」角标已常驻（含封面段）" % amark.mark_text())
    return out



# ---------------------------------------------------------------- CLI

def main():
    ap = argparse.ArgumentParser(
        description="海报与图片设计（web 网页 / image 生图 / hybrid 混合）")
    ap.add_argument("--mode", default="web", choices=["web", "image", "hybrid"])
    ap.add_argument("--out-dir", default=".", help="产物目录")
    ap.add_argument("--name", default="poster", help="产物文件名（不含扩展名）")
    ap.add_argument("--size", default="1080x1920", help="宽x高，默认 vert_9x16 (1080x1920)；尺寸唯一真源 cover_sizes.json")
    ap.add_argument("--theme", default="深色科技", help="网页/混合模式主题")
    ap.add_argument("--tag", default="", help="胶囊标签（内容属性词）")
    ap.add_argument("--title", default="", help="主标题，| 或 \\n 分行；第二行起为强调色")
    ap.add_argument("--kicker", default="", help="标题上方小字")
    ap.add_argument("--sub", default="", help="副标题")
    ap.add_argument("--keys", default="", help="关键词，逗号分隔")
    ap.add_argument("--brand", default=None,
                    help="署名文字；默认不显示（媒体平台不允许）。给 auto = 用全局配置，给文字 = 自定义")
    ap.add_argument("--site", default=None,
                    help="网址；默认不显示（媒体平台不允许）。给 auto = 用全局配置，给文字 = 自定义")
    ap.add_argument("--prompt", default="", help="image/hybrid 模式的生图提示词")
    ap.add_argument("--role", default="",
                    help="作品自有角色参考图相对路径；留空=纯场景不含人物（封面须人物时必填）")
    ap.add_argument("--overlay", type=float, default=0.55, help="混合模式底图不透明度")
    ap.add_argument("--attach-video", default="", help="把海报铺到该视频首帧")
    ap.add_argument("--cover-frames", type=int, default=10,
                    help="首帧海报帧数，默认 10（按帧定义，不按秒；25fps 下 0.4s）")
    ap.add_argument("--cover-dur", type=float, default=None,
                    help="兼容旧参：首帧海报时长（秒），给了会按源片帧率折算成帧数")
    a = ap.parse_args()

    w, h = (int(x) for x in a.size.lower().split("x"))
    os.makedirs(a.out_dir, exist_ok=True)
    out_png = os.path.join(a.out_dir, a.name + ".png")
    keys = [k.strip() for k in a.keys.split(",") if k.strip()]
    brand_name = None
    if a.brand is not None:
        brand_name = default_brand() if a.brand == "auto" else a.brand
    site_url = None
    if a.site is not None:
        site_url = default_site() if a.site == "auto" else a.site

    if a.mode == "web":
        if not a.title:
            raise SystemExit("! web 模式必须给 --title")
        gen_web(out_png, w, h, a.theme, a.tag, a.title, a.kicker, a.sub,
                keys, brand_name, site_url)
    elif a.mode == "image":
        if not a.prompt:
            raise SystemExit("! image 模式必须给 --prompt")
        gen_image(out_png, w, h, a.prompt, role=a.role or None)
    else:
        if not a.prompt:
            raise SystemExit("! hybrid 模式必须给 --prompt（底图）")
        gen_hybrid(out_png, w, h, a.theme, a.prompt, a.tag, a.title, a.kicker,
                   a.sub, keys, brand_name, site_url, a.overlay, role=a.role or None)

    print("[poster] ->", out_png)
    if a.attach_video:
        v = attach_to_video(out_png, a.attach_video,
                            frames=a.cover_frames, dur=a.cover_dur)
        print("[poster] 已铺到首帧 ->", v)


def cover_head_swap(png, video, out=None, frames=10, fps=None):
    """Plan B：封面顶掉源片开头 frames 帧的**画面**，音频一律沿用源轨，不拼、不补任何声音。

    ⚠️ **用户已否掉这条路**（「盖上去不就把我们完整视频给破坏了吗」）。
    只有源片开头确实是黑屏/空镜、盖掉不损失内容时才用；源片开头就有人声口播时不得用。

    适用：源片第 0 帧就有人声，前几帧的静音完全是拼接引入的——此时最稳的做法不是把
    填充音压到多低，而是**根本不制造静音段**。

    和 attach_to_video 的区别：
      - attach_to_video：视频 + 音频都往后推，前面补一段（必须补音频，否则被切）
      - cover_head_swap：视频只换画面不延长，音频从 0 原样播，时长不变、零接缝

    代价：源片开头烧进去的字幕会随画面一起被盖掉（「有声无字幕」）。
    封面段帧数的定案见 scripts/load_fxai-poster_spec.py 05
    """
    import audio_video as av
    ffmpeg = av.ffmpeg_libass()
    ffprobe = os.path.join(os.path.dirname(ffmpeg),
                           "ffprobe.exe" if ffmpeg.endswith(".exe") else "ffprobe")

    def q(args):
        return subprocess.run([ffprobe, "-v", "error"] + args + ["-of", "default=nw=1:nk=1",
                                video], capture_output=True, text=True).stdout.strip()

    w = int(q(["-select_streams", "v:0", "-show_entries", "stream=width"]))
    h = int(q(["-select_streams", "v:0", "-show_entries", "stream=height"]))
    ch = int(q(["-select_streams", "a:0", "-show_entries", "stream=channels"]) or 1)
    if fps is None:
        r = q(["-select_streams", "v:0", "-show_entries", "stream=r_frame_rate"])
        try:
            n, d = r.split("/")
            fps = round(float(n) / float(d or 1))
        except Exception:
            fps = 25
    layout = "stereo" if ch >= 2 else "mono"

    frames = int(frames) or 10
    cover_sec = frames / float(fps)
    fit = _cover_fit(png, w, h, ffprobe)
    fc = ("[0:v]%s,setsar=1,fps=%d,"
          "format=yuv420p,trim=end_frame=%d,setpts=PTS-STARTPTS[v0];"
          "[1:v]trim=start_frame=%d,setpts=PTS-STARTPTS[v1];"
          "[v0][v1]concat=n=2:v=1:a=0[v];"
          "[1:a]asetpts=PTS-STARTPTS,"
          "aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=%s[a]"
          % (fit, fps, frames, frames, layout))
    cmd = [ffmpeg, "-y", "-v", "error",
           "-loop", "1", "-framerate", str(fps), "-t", "%.4f" % (cover_sec + 0.2), "-i", png,
           "-i", video,
           "-filter_complex", fc,
           "-map", "[v]", "-map", "[a]",
           "-c:v", "libx264", "-preset", "medium", "-crf", "18",
           "-maxrate", "8M", "-bufsize", "16M",
           "-profile:v", "high", "-level", "4.1", "-pix_fmt", "yuv420p",
           "-r", str(fps), "-g", str(fps * 2),
           "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", str(ch),
           "-movflags", "+faststart", "-shortest", out or video.replace(".mp4", "_换头.mp4")]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit("! 换头失败：%s" % r.stderr[-900:])
    return out or video.replace(".mp4", "_换头.mp4")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
