#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""舞蹈产线 · 生成封面节点（后期处理阶段，片头随片封面 + 横竖发布封面）。

与剧情 MV / 演唱 MV 同口径（尺寸、命名、参考图规则对齐）：
- 片头随片封面尺寸来自实测视频 `fxai-common/video_meta.py::probe_video_size`，不是配置标称值；
  发布封面尺寸真源 `fxai-poster/cover_sizes.json`：
  · 片头随片封面 `横版/竖版_<实测宽>x<实测高>.png`：按成片方向（NAMING.cover_image），实测尺寸
  · 横版发布封面 `sizes.horiz_16x9`（1920×1080，16:9）
  · 竖版发布封面 `sizes.vert_3x4`（1080×1440，3:4）
  三个目标尺寸相同时去重，不重复出图。
- 命名唯一入口：`fxai-standard/scripts/video_chain_naming.py::cover_image`。
- 参考图：`fxai_global.json::avatars.pairs` 四视图 + 场景参考图，逐张 `<imageN>` 锚定。
- 底图生图：调用 `fxai-comfyui-image-gen/image_gen.py::generate_image(model="h3")`，
  本节点只传目标尺寸；MiniMax H3 内部按原生 16MP 档送模、出图后缩回目标尺寸（黑盒）。
- 场景真值：优先 `封面.json::scene_desc` → `assets/场景规格/001.json::img_prompt`，缺省回退广场文案。
- 版式：舞蹈产线自有风格——底部黑金渐变横幅 + 金色主标 + 副标 + 四角细线
  （字体：霞鹜文楷 Medium / Noto Sans SC，SIL OFL 白名单 A）。

项目配置 `封面.json`（缺省按项目真相源兜底）：
{
  "style": "dance_banner",
  "title": "凤希AI编舞技能效果展示",
  "subtitle": "编舞：凤希AI编舞技能  ·  MiniMax H3 生成",
  "cast": ["魔法少女女主", "古装女主", "九尾妖狐女主", "冰雪女王女主", "机器人女主"],
  "scene_ref": "sucai/plaza_scene.png",
  "poses": ["...", "...", "..."],   // 每位角色的站姿/手势描述，与 cast 一一对应
  "appearance": ["...", "...", "..."], // 可选：每位角色的主色调锚点，防相似造型串位（不写具体服装词）
  "base_tag": "5heroines",           // 可选：底图缓存名，默认按项目名哈希
  "trim_edge": 0.02                  // 可选：四边各裁掉画幅比例（保持原比例，去生图边缘噪点）
}

用法：
  python dance_cover.py <项目目录>                   # 片头 + 横版 + 竖版（已存在则复用，--force 重出）
  python dance_cover.py <项目目录> --only horiz      # 只出横版 16:9 发布封面
  python dance_cover.py <项目目录> --only head       # 只出视频同尺寸片头随片封面
  python dance_cover.py <项目目录> --verify          # 门禁：片头 + 横版 + 竖版齐全且尺寸正确
"""
import argparse
import glob
import hashlib
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILLS = os.path.dirname(os.path.dirname(HERE))
for _p in (os.path.join(SKILLS, "fxai-standard", "scripts"),
           os.path.join(SKILLS, "fxai-workflow"),
           os.path.join(SKILLS, "fxai-comfyui-image-gen"),
           os.path.join(SKILLS, "fxai-image-design", "scripts"),
           os.path.join(SKILLS, "fxai-common"),
           os.path.join(SKILLS, "fxai-poster")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import video_chain_naming as NAMING  # noqa: E402
import video_meta as VM  # noqa: E402

POSTER_SIZES = os.path.join(SKILLS, "fxai-poster", "cover_sizes.json")
FONT_TITLE = os.path.join(SKILLS, "fxai-common", "fonts", "LXGWWenKai-Medium.ttf")
FONT_BODY = os.path.join(os.environ.get("WINDIR") or r"C:\Windows", "Fonts", "NotoSansSC-VF.ttf")
FONT_FALLBACK = os.path.join(SKILLS, "fxai-common", "fonts", "LXGWWenKai-Regular.ttf")

DEFAULT_TITLE = "凤希AI编舞技能效果展示"
DEFAULT_SUBTITLE = "编舞：凤希AI编舞技能  ·  MiniMax H3 生成"
DEFAULT_SCENE_REF = "sucai/plaza_scene.png"
DEFAULT_POSES = [
    "站在广场中央最左侧，双脚踩实石板地面，左臂上扬停在肩高，右臂自然垂落，重心落在左腿，面向镜头",
    "站在其右侧半步，双臂展开停在肩高，上身微转向镜头，重心压在右腿，脚掌踩实石板地面",
    "站在中央位置，双臂交叉停在胸前，重心落双脚，脚尖朝向镜头，急停后姿态稳定",
    "站在中央偏右半步，双臂自然展开停在肩高，双手手指自然并拢、掌心朝向镜头，重心压在左腿，上身舒展，手部结构清晰自然",
    "站在最右侧，双臂向两侧打开停在肩高，双脚与肩同宽踩实石板地面，重心居中",
]

CN_NUM = {1: "一", 2: "两", 3: "三", 4: "四", 5: "五", 6: "六", 7: "七", 8: "八", 9: "九", 10: "十"}
PORTRAIT_TEXT_LIFT = 20
LANDSCAPE_TEXT_LIFT = 50
PORTRAIT_BOTTOM_MULT = 2
LANDSCAPE_BOTTOM_MULT = 2
TITLE_SUB_GAP = 0.32
GRAD_OPACITY = 0.30
GRAD_MAX_ALPHA = int(round(255 * GRAD_OPACITY))
SUB_WEIGHT = "Medium"


# ------------------------------------------------------------------ 基础
def _read_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _video_size(project):
    """片头封面尺寸：实测项目内成片/母版分辨率，唯一真源 video_meta.probe_video_size。"""
    for key in ("master_video", "final_video"):
        pat = NAMING.pattern(key).replace("{w}", "*").replace("{h}", "*")
        for p in sorted(glob.glob(os.path.join(project, pat))):
            try:
                return VM.probe_video_size(p)
            except Exception:
                continue
    raise RuntimeError("无法确定片头封面尺寸：项目内没有实测成片/母版，须先完成渲染出片")


def _portrait_size():
    """竖版发布封面尺寸：读 fxai-poster/cover_sizes.json 的 vert_3x4（1080×1440）。"""
    reg = _read_json(POSTER_SIZES, {}) or {}
    v = (reg.get("sizes") or {}).get("vert_3x4") or {}
    if v.get("w") and v.get("h"):
        return int(v["w"]), int(v["h"])
    return 1080, 1440


def _horiz_size():
    """横版发布封面尺寸：读 fxai-poster/cover_sizes.json 的 horiz_16x9（1920×1080）。"""
    reg = _read_json(POSTER_SIZES, {}) or {}
    v = (reg.get("sizes") or {}).get("horiz_16x9") or {}
    if v.get("w") and v.get("h"):
        return int(v["w"]), int(v["h"])
    return 1920, 1080


def _cover_cfg(project):
    """读 封面.json；缺省按舞蹈产线默认风格兜底。"""
    cfg = _read_json(os.path.join(project, "封面.json"), {}) or {}
    mk = _read_json(os.path.join(project, "制作.json"), {}) or {}
    cfg.setdefault("style", "dance_banner")
    cfg.setdefault("title", DEFAULT_TITLE)
    cfg.setdefault("subtitle", DEFAULT_SUBTITLE)
    cfg.setdefault("scene_ref", DEFAULT_SCENE_REF)
    cast = cfg.get("cast") or mk.get("characters") or []
    cfg["cast"] = [str(x).strip() for x in cast if str(x).strip()]
    poses = cfg.get("poses") or []
    cfg["poses"] = [str(x).strip() for x in poses if str(x).strip()]
    cfg["appearance"] = [str(x).strip() for x in (cfg.get("appearance") or []) if str(x).strip()]
    if cfg["cast"] and len(cfg["poses"]) < len(cfg["cast"]):
        cfg["poses"] += DEFAULT_POSES[len(cfg["poses"]):len(cfg["cast"])]
    if not cfg["cast"]:
        raise RuntimeError("缺 封面.json::cast（角色库配对名列表），无法锚定封面参考图")
    return cfg


def _cast_refs(cfg):
    """角色四视图 + 场景参考图（服务端相对路径，顺序即 <image1..N>）。"""
    g = _read_json(os.path.join(os.path.expanduser("~"), ".workbuddy", "fxai_global.json"), {}) or {}
    pairs = (g.get("avatars") or {}).get("pairs") or {}
    refs = []
    for name in cfg["cast"]:
        p = pairs.get(name) or {}
        m = (p.get("members") or [{}])[0]
        rel = str(m.get("fourview") or m.get("ref_server") or "").strip()
        if not rel:
            raise RuntimeError("角色库配对缺四视图：%s（检查 fxai_global.json::avatars.pairs）" % name)
        refs.append(rel)
    refs.append(cfg["scene_ref"])
    return refs


# ------------------------------------------------------------------ 生图提示词
def _scene_desc(cfg, project):
    d = str(cfg.get("scene_desc") or "").strip()
    if d:
        return d
    sp = _read_json(os.path.join(project, "assets", "场景规格", "001.json"), {}) or {}
    d = str(sp.get("img_prompt") or "").strip()
    if d:
        return d
    return ("午后柔和自然光顺光照射开放式城市广场，浅灰石板地面、环形浅台阶、喷泉水池、"
            "两侧对称廊柱与绿化带层次清晰，电影级写实画质。")


def _build_prompt(cfg, project, orient, W, H):
    import re
    n = len(cfg["cast"])
    refs = _cast_refs(cfg)
    scene_no = n + 1
    app = cfg.get("appearance") or []
    cast_txt = "".join("<image%d> %s%s。" % (
        i + 1, cfg["poses"][i].split("，")[0],
        ("，" + app[i]) if i < len(app) and app[i] else "") for i in range(n))
    scene = re.split(r"[；。]", _scene_desc(cfg, project))[0].strip()[:90]
    scene_txt = "<image%d> 同一场景的环境、地面材质与光影。" % scene_no
    count_cn = CN_NUM.get(n, str(n))
    portrait = H > W
    if portrait and n == 3:
        group = "竖版构图，三名女子前一后二纵深三角站位，全身完整入画，下方留地面空间。"
    elif portrait:
        group = "竖版构图，%s名女子并排居中，全身完整入画，下方留地面空间。" % count_cn
    else:
        group = "横版 16:9 构图，%s名女子并排略错落居中，全身完整入画，下方留地面空间。" % count_cn
    prompt = scene + "。" + cast_txt + scene_txt + group + "35mm 广角，正面平视，五官清晰自然。"
    return prompt, refs


def _base_tag(cfg, project, W, H):
    base = str(cfg.get("base_tag") or "").strip()
    if not base:
        base = hashlib.md5(os.path.basename(os.path.abspath(project)).encode("utf-8")).hexdigest()[:8]
    return "cover_bg_%s_%dx%d" % (base, W, H)


def _gen_base(cfg, project, orient, force=False):
    """调 MiniMax H3 生图技能出目标尺寸无字底图（技能内部原生 16MP 送模后缩回）。"""
    import comfy_client as C
    import image_gen

    _out, W, H = _targets(project)[orient]
    prompt, refs = _build_prompt(cfg, project, orient, W, H)
    tag = _base_tag(cfg, project, W, H)
    prompt = re.sub(r"<image(\d+)>", r"<Picture \1>", prompt)
    dst = os.path.join(C.OUT_DIR, tag + ".png")
    if os.path.isfile(dst) and not force:
        return dst
    print("[生成封面] %s 目标 %dx%d（MiniMax H3 内部原生档送模后缩回）" % (
        TARGET_LABEL[orient], W, H))
    return image_gen.generate_image(
        prompt, role=",".join(refs), width=W, height=H, model="h3",
        tag=tag, comfy_subdir="sucai", save_dir=C.OUT_DIR,
        outfit_in_ref=True,
    )


# ------------------------------------------------------------------ 叠字版式（舞蹈产线风格）
def _font_paths():
    body = FONT_BODY if os.path.isfile(FONT_BODY) else FONT_FALLBACK
    return FONT_TITLE, body


def compose_cover(bg_path, out_path, W, H, title, subtitle, trim_edge=0.0):
    """底图 + 底部黑金渐变横幅 + 金色主标 + 副标 + 四角细线（横竖版同一套比例）。

    trim_edge：四边各裁掉画幅比例（保持原比例），用于去掉生图边缘噪点。
    """
    from PIL import Image, ImageDraw, ImageFont, ImageOps

    portrait = H > W
    img = Image.open(bg_path).convert("RGB")
    if trim_edge and float(trim_edge) > 0:
        r = min(0.2, float(trim_edge))
        bw, bh = img.size
        tx, ty = int(round(bw * r)), int(round(bh * r))
        if tx > 0 and ty > 0 and bw - 2 * tx > 8 and bh - 2 * ty > 8:
            img = img.crop((tx, ty, bw - tx, bh - ty))
    img = ImageOps.fit(img, (W, H), method=Image.Resampling.LANCZOS).convert("RGBA")

    # 主标字号：横版 56/960、竖版 78/1080；放不下时按画布宽收缩
    title_size = int(round(W * (0.072 if portrait else 0.0583)))
    sub_size = int(round(title_size * (0.40 if portrait else 0.393)))
    font_title_path, font_body_path = _font_paths()
    probe = ImageDraw.Draw(Image.new("RGBA", (8, 8)))
    max_title_w = int(W * 0.88)
    while title_size > 20:
        f = ImageFont.truetype(font_title_path, title_size)
        if probe.textlength(title, font=f) <= max_title_w:
            break
        title_size -= 2
    f_title = ImageFont.truetype(font_title_path, title_size)
    f_sub = ImageFont.truetype(font_body_path, sub_size)
    sub_bold = False
    try:
        f_sub.set_variation_by_name(SUB_WEIGHT)
        sub_bold = True
    except Exception:
        sub_bold = False

    # 版面纵向锚点（以底部为基准，横竖版同比例；竖版文字块按倍数上抬，避开平台底部遮挡）
    if portrait:
        bottom_margin = (int(round(H * 0.04)) + PORTRAIT_TEXT_LIFT) * PORTRAIT_BOTTOM_MULT
    else:
        bottom_margin = int(round(H * 0.04)) * LANDSCAPE_BOTTOM_MULT + LANDSCAPE_TEXT_LIFT
    y_sub = H - bottom_margin - int(sub_size * 1.25)
    y_title = y_sub - int(title_size * 1.25) - (int(round(title_size * TITLE_SUB_GAP)) if portrait else 0)
    y_deco = y_title - int(title_size * 0.22)
    grad_y0 = max(0, y_title - int(title_size * 1.25))
    grad_y1 = min(H, y_sub + int(sub_size * 0.6))

    # 底部黑金渐变横幅（淡渐变：最高 30% 不透明度）
    grad = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(grad)
    for y in range(grad_y0, H):
        t = min(1.0, (y - grad_y0) / float(max(1, grad_y1 - grad_y0)))
        a = int(GRAD_MAX_ALPHA * (t ** 1.35))
        gd.line([(0, y), (W, y)], fill=(6, 5, 8, a))
    img = Image.alpha_composite(img, grad)

    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    ACCENT = (240, 196, 106)

    # 四角细线
    m, arm = int(round(W * 0.023)), int(round(W * 0.019))
    for x, sx in ((m, 1), (W - m, -1)):
        for y, sy in ((m, 1), (H - m, -1)):
            d.line([(x, y), (x + sx * arm, y)], fill=(*ACCENT, 175), width=2)
            d.line([(x, y), (x, y + sy * arm)], fill=(*ACCENT, 175), width=2)

    def tracked(cx, y, text, font, fill, tracking=0, stroke=0, stroke_fill=None):
        chars = list(text)
        widths = [d.textlength(c, font=font) for c in chars]
        total = sum(widths) + tracking * max(0, len(chars) - 1)
        x = cx - total / 2
        for c, cw in zip(chars, widths):
            d.text((x, y), c, font=font, fill=fill, stroke_width=stroke, stroke_fill=stroke_fill)
            x += cw + tracking

    # 装饰线 + 菱形
    cx = W / 2
    half = int(round(W * 0.146))
    gap = int(round(W * 0.019))
    r = max(4, int(round(W * 0.00625)))
    d.line([(cx - half, y_deco), (cx - gap, y_deco)], fill=(*ACCENT, 210), width=2)
    d.line([(cx + gap, y_deco), (cx + half, y_deco)], fill=(*ACCENT, 210), width=2)
    d.polygon([(cx, y_deco - r), (cx + r, y_deco), (cx, y_deco + r), (cx - r, y_deco)],
              fill=(*ACCENT, 245))

    t_track = max(1, int(round(title_size * 0.036)))
    s_track = max(1, int(round(sub_size * 0.045)))
    dx, dy = max(1, int(round(title_size * 0.036))), max(1, int(round(title_size * 0.054)))
    t_shadow_stroke = max(2, int(round(title_size * 0.071)))
    t_stroke = max(1, int(round(title_size * 0.036)))
    if title:
        tracked(cx + dx, y_title + dy, title, f_title, (0, 0, 0, 190), t_track,
                stroke=t_shadow_stroke, stroke_fill=(18, 14, 10, 220))
        tracked(cx, y_title, title, f_title, (*ACCENT, 255), t_track,
                stroke=t_stroke, stroke_fill=(32, 22, 12, 230))
    if subtitle:
        tracked(cx, y_sub, subtitle, f_sub, (255, 255, 255, 255), s_track,
                stroke=0 if sub_bold else 1,
                stroke_fill=None if sub_bold else (255, 255, 255, 255))

    out = Image.alpha_composite(img, ov).convert("RGB")
    out.save(out_path)
    return out_path


# ------------------------------------------------------------------ 出图 / 门禁
TARGET_LABEL = {"head": "片头随片", "horiz": "横版发布", "vert": "竖版发布"}


def _targets(project):
    vw, vh = _video_size(project)
    hw, hh = _horiz_size()
    pw, ph = _portrait_size()
    return {
        "head": (os.path.join(project, NAMING.cover_image(vw, vh)), vw, vh),
        "horiz": (os.path.join(project, NAMING.cover_image(hw, hh)), hw, hh),
        "vert": (os.path.join(project, NAMING.cover_image(pw, ph)), pw, ph),
    }


def make(project, only="all", force=False):
    project = os.path.abspath(project)
    cfg = _cover_cfg(project)
    tg = _targets(project)
    want = ["head", "horiz", "vert"] if only in ("all", "both") else [only]
    done, seen = [], set()
    for orient in want:
        out, W, H = tg[orient]
        label = TARGET_LABEL[orient]
        if out in seen:
            continue
        seen.add(out)
        if os.path.isfile(out) and not force:
            print("[生成封面] 复用已有%s封面：%s" % (label, os.path.basename(out)))
            done.append(os.path.basename(out))
            continue
        bg = _gen_base(cfg, project, orient, force=force)
        compose_cover(bg, out, W, H, cfg["title"], cfg["subtitle"],
                      trim_edge=cfg.get("trim_edge", 0.0) or 0.0)
        print("[生成封面] %s封面 %dx%d -> %s" % (label, W, H, os.path.basename(out)))
        done.append(os.path.basename(out))
    return {"ok": True, "封面": done}


def verify(project):
    from PIL import Image
    project = os.path.abspath(project)
    tg = _targets(project)
    errs, info, checked = [], [], set()
    for orient, label in (("head", "片头随片封面"), ("horiz", "横版发布封面"), ("vert", "竖版发布封面")):
        p, W, H = tg[orient]
        if p in checked:
            continue
        checked.add(p)
        if not os.path.isfile(p):
            errs.append("缺%s %s" % (label, os.path.basename(p)))
            continue
        try:
            im = Image.open(p)
            if im.size != (W, H):
                errs.append("%s尺寸 %dx%d，应为 %dx%d" % (label, im.size[0], im.size[1], W, H))
            else:
                info.append("%s %dx%d" % (label, W, H))
        except Exception as e:
            errs.append("%s无法读取：%s" % (label, e))
    if errs:
        print("[生成封面门禁] 未通过：" + "；".join(errs), file=sys.stderr)
        return 1
    print("[生成封面门禁] 通过：%s" % " / ".join(info))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="舞蹈产线生成封面（片头随片 + 横版发布 + 竖版发布）")
    ap.add_argument("project", help="项目目录")
    ap.add_argument("--only", choices=["all", "both", "head", "horiz", "vert"], default="all")
    ap.add_argument("--force", action="store_true", help="忽略已有封面与底图缓存，强制重出")
    ap.add_argument("--verify", action="store_true", help="只做门禁校验")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    try:
        if a.verify:
            return verify(a.project)
        r = make(a.project, a.only, a.force)
        if a.json:
            print(json.dumps(r, ensure_ascii=False))
        return 0
    except Exception as e:
        print("[生成封面] 失败：%s" % e, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
