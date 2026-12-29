import argparse
import importlib.util
import json
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ad_visual_data as D
import ad_visual_feed as F


def _module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


QC = _module("ad_visual_qc", D.QC_PY)
AM = _module("ad_visual_aigc_mark", D.AIGC_MARK_PY)

_SL = D.SCENE_DIR
if _SL not in sys.path:
    sys.path.insert(0, _SL)
_TG = os.path.join(D.SKILLS_ROOT, "fxai-workflow")
if _TG not in sys.path:
    sys.path.insert(0, _TG)
_ID = os.path.join(D.SKILLS_ROOT, "fxai-image-design", "scripts")
if _ID not in sys.path:
    sys.path.insert(0, _ID)
from image_gate import gate as _image_gate


def _actions(n):
    slots = [
        "站在画面正中靠前，面向镜头微笑，双手自然交叠在身前",
        "站在画面左侧前排，身体微转朝向中心，右手轻搭身侧",
        "站在画面右侧前排，身体微转朝向中心，左手自然垂落",
        "站在画面左侧后排，抬手轻挥致意",
        "站在画面右侧后排，微微侧身面向镜头",
        "站在画面左侧后排外侧，双手交握于身前",
        "站在画面右侧后排外侧，抬起一只手放在肩前",
        "站在画面中心偏后，含笑注视镜头",
        "站在画面左侧中排，肩膀微侧向中心，视线朝向镜头",
        "站在画面右侧中排，手臂自然垂于身侧，视线朝向镜头",
        "站在画面左侧后排边缘，含笑面向镜头",
        "站在画面右侧后排边缘，含笑面向镜头",
    ]
    out = []
    for i in range(1, n + 1):
        out.append("<image%d> %s" % (i, slots[(i - 1) % len(slots)]))
    return "；".join(out)


def build_prompt(feed, style, palette, ratio, n):
    st = D.STYLES[style]
    pal = D.PALETTES[palette]
    orient = "16:9 横版" if ratio == "landscape" else ("1:1 方版" if ratio == "square" else "9:16 竖版")
    return (
        "%s商业广告大片合影，写实电影级摄影质感，画面比例 %s。\n"
        "主体：服装穿着不做改变。%s。\n"
        "场景环境：暖金色光柱从穹顶倾泻而下的星门大厅，地面有柔和反光，远处是柔焦的光影回廊，背景压暗一档。\n"
        "光影色调：%s，%s，%s，光比清晰，层次分明。\n"
        "构图落位：%s，%s，%s，%s，%s，人物整体下沉、头顶落在画面高度 38%% 以下，顶部留出连续空区。\n"
        "画面为纯净的实景照片，没有文字。"
    ) % (
        orient, orient.replace(" 横版", "").replace(" 方版", "").replace(" 竖版", ""),
        _actions(n),
        pal["main"] + " 主色调", pal["rim"], pal["accent"] + " 点缀",
        st["framing"], st["gaze"], st["light"], st["depth"], st["whitespace"],
    )


def _check_gates(prompt, n):
    p = QC.check_prompt(prompt, has_role=True, need_text=False,
                        role_count=n, outfit_in_ref=True)
    if p["verdict"] != "PASS":
        return "提示词门", p
    g = _image_gate(prompt, outfit_in_ref=True, ref_count=n)
    if g["verdict"] != "PASS":
        return "正面描述门", g
    sp = _module("ad_visual_image_prompt_spec",
                 os.path.join(D.SKILLS_ROOT, "fxai-workflow", "image_prompt_spec.py"))
    pq = sp.check_prompt_quality(prompt, role="multi", ref_count=n, outfit_in_ref=True)
    if pq.get("verdict") == "FAIL":
        return "提示词质量门", pq
    return None, p


def _preflight(feed, w, h, style, ratio):
    spec = {
        "kind": D.RATIO_SPECS[ratio]["kind"],
        "w": w, "h": h,
        "mode": "image",
        "title": feed["title"],
        "sub": feed["slogan"],
        "single_claim": True,
        "hooks": list(D.HOOKS),
        "contrast_plan": "顶部深色渐变蒙版 + 主标暖金描边",
        "subject_pos": "center",
        "metaphors": [],
    }
    return QC.preflight(spec)


def _overlay(base_png, out_png, feed, w, h, palette, ratio):
    from PIL import Image, ImageDraw, ImageFont

    im = Image.open(base_png).convert("RGBA")
    if im.size != (w, h):
        im = im.resize((w, h), Image.LANCZOS)
    pal = D.PALETTES[palette]
    veil = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    vd = ImageDraw.Draw(veil)
    top = int(h * 0.34)
    for y in range(top):
        a = int(205 * (1 - y / top) ** 1.15)
        vd.line([(0, y), (w, y)], fill=(8, 10, 20, a))
    bot = int(h * 0.24)
    for y in range(bot):
        a = int(155 * (y / bot) ** 1.3)
        vd.line([(0, h - bot + y), (w, h - bot + y)], fill=(8, 10, 20, a))
    im = Image.alpha_composite(im, veil)
    d = ImageDraw.Draw(im)

    tf = ImageFont.truetype(D.resolve_font("title"), int(w * 0.092))
    bf = ImageFont.truetype(D.resolve_font("body"), int(w * 0.030))
    sf = ImageFont.truetype(D.resolve_font("body"), int(w * 0.020))
    cf = ImageFont.truetype(D.resolve_font("body"), int(w * 0.016))

    m = int(w * 0.065)
    title = feed["title"]
    ty = int(h * 0.075)
    d.text((m + 3, ty + 3), title, font=tf, fill=(0, 0, 0, 150), anchor="lt")
    d.text((m, ty), title, font=tf, fill=pal["ink"], anchor="lt",
           stroke_width=max(1, int(w * 0.0015)),
           stroke_fill=tuple(int(pal["bar"][i:i + 2], 16) for i in (1, 3, 5)) + (170,))

    ry = ty + int(w * 0.092) + int(h * 0.022)
    d.rectangle([m, ry, m + int(w * 0.11), ry + max(3, int(h * 0.006))], fill=pal["bar"])

    by = h - int(h * 0.165)
    d.text((m, by), feed["brand"], font=bf, fill=pal["ink"], anchor="lt")
    d.text((m, by + int(h * 0.058)), feed["slogan"], font=sf,
           fill=(235, 228, 214, 235), anchor="lt")
    cast = "%d 位角色同框 · 一张脸，千种人生" % len(feed["characters"])
    d.text((m, by + int(h * 0.100)), cast, font=cf, fill=(215, 205, 190, 200), anchor="lt")

    mark_png, mw, mh = AM.make_mark_png()
    if mark_png and os.path.isfile(mark_png):
        mk = Image.open(mark_png).convert("RGBA")
        if mh and mw:
            mk = mk.resize((mw, mh), Image.LANCZOS)
        pad = int(w * 0.028)
        im.alpha_composite(mk, (w - mk.width - pad, h - mk.height - pad))
        try:
            os.remove(mark_png)
        except OSError:
            pass
    im.convert("RGB").save(out_png, "PNG")
    return out_png


def _generate(feed, style, ratio, palette, force, max_refs):
    w, h = D.size_for(ratio, feed["video_size"])
    n = min(feed["ref_count"], max_refs)
    if n < 1:
        raise SystemExit("供料层未找到角色参考图，无法生成群像合影主视觉")
    prompt = build_prompt(feed, style, palette, ratio, n)
    pre = _preflight(feed, w, h, style, ratio)
    if pre["verdict"] != "PASS":
        return dict(ok=False, stage="preflight", report=pre)
    bad, rep = _check_gates(prompt, n)
    if bad:
        return dict(ok=False, stage=bad, report=rep)

    tmp = os.path.join(feed["project"], "_tmp")
    os.makedirs(tmp, exist_ok=True)
    base = os.path.join(tmp, "ad_visual_base_%s.png" % ratio)
    tag = "ad_visual_%s_%s" % (feed["name"], ratio)
    from scene_gen import gen_scene_image
    dst, rel = gen_scene_image(
        prompt, role=feed["ref_string"], w=w, h=h,
        tag=tag, subdir="poster_img", force=force, outfit_in_ref=True,
    )
    shutil.copy(dst, base)
    final = os.path.join(feed["project"], D.cover_name(w, h, ratio))
    _overlay(base, final, feed, w, h, palette, ratio)
    post = QC.postflight(final, kind=D.RATIO_SPECS[ratio]["kind"], target=(w, h))
    if post["verdict"] != "PASS":
        return dict(ok=False, stage="postflight", report=post, output=final)
    return dict(ok=True, stage="done", output=final, prompt=prompt,
                preflight=pre, prompt_gate=rep, postflight=post, rel=rel, refs=n)


def _check(feed, ratios):
    out = []
    ok = True
    for ratio in ratios:
        w, h = D.size_for(ratio, feed["video_size"])
        p = os.path.join(feed["project"], D.cover_name(w, h, ratio))
        if not os.path.isfile(p):
            out.append(dict(ratio=ratio, ok=False, error="缺封面：" + p))
            ok = False
            continue
        rep = QC.postflight(p, kind=D.RATIO_SPECS[ratio]["kind"], target=(w, h))
        out.append(dict(ratio=ratio, ok=rep["verdict"] == "PASS", output=p, report=rep))
        if rep["verdict"] != "PASS":
            ok = False
    return ok, out


def main():
    ap = argparse.ArgumentParser(description="广告视觉设计 · 群像合影主视觉")
    ap.add_argument("project", help="项目目录")
    ap.add_argument("--style", default="ensemble", choices=D.SUPPORTED_STYLES)
    ap.add_argument("--ratio", default=D.DEFAULT_RATIO,
                    help="landscape / square / portrait / all")
    ap.add_argument("--palette", default="治愈奇幻", choices=tuple(D.PALETTES))
    ap.add_argument("--max-refs", type=int, default=D.DEFAULT_REF_LIMIT)
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    feed = F.collect(a.project, a.max_refs)
    ratios = list(D.SUPPORTED_RATIOS) if a.ratio == "all" else [a.ratio]
    for r in ratios:
        if r not in D.SUPPORTED_RATIOS:
            raise SystemExit("未知比例：" + r)

    if a.check:
        ok, report = _check(feed, ratios)
        print(json.dumps(dict(ok=ok, check=report), ensure_ascii=False, indent=2))
        return 0 if ok else 2

    results = []
    for r in ratios:
        res = _generate(feed, a.style, r, a.palette, a.force, a.max_refs)
        results.append(dict(ratio=r, **res))
        if not res["ok"]:
            print(json.dumps(dict(ok=False, results=results), ensure_ascii=False, indent=2))
            return 2
    summary = dict(ok=True, style=a.style, palette=a.palette,
                   outputs=[x["output"] for x in results], results=results)
    if a.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    else:
        for x in results:
            print("主视觉已落盘：" + x["output"])
            print("质检：" + x["postflight"]["verdict"] + " · " +
                  str(x["postflight"]["score"]) + " 分")
    return 0


if __name__ == "__main__":
    sys.exit(main())
