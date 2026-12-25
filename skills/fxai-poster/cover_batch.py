# -*- coding: utf-8 -*-
"""按项目配置出封面（薄入口，不含尺寸、版式、提示词或生图实现）。

尺寸与站点规格 → cover_sizes.json（唯一真源）
版式与渲染     → cover_styles.py（STYLES / render / render_matrix）
留白侧判定     → cover_side.py（detect / resolve）
版式→提示词    → cover_prompt.py（六段骨架，第三段写足排版说明）
底图/成图生图  → poster.gen_image() → fxai-scene-gen → fxai-workflow 的 HTTP 接口
                  （本地 GPU 与云端容器同一个接口，服务寻址与启停不归本处）

🔴 两条路线，**文字生在图上（--gen-cover）是默认首选**：
   千问2.1 文字渲染是强项，封面上的字应当和画面同一次生成（`10` 册第一句）。
   只有「要一次出多尺寸 / 后续要改字」才退回「无字底图 + HTML 叠加层」。
   「画面无任何文字」只在叠加层路线成立，不许写成通用生图口径。

用法：
  python cover_batch.py --project <项目>                       # 已有底图 → 多尺寸叠加层出图
  python cover_batch.py --project <项目> --gen-cover           # 首选：生图直接带字，一步成图
  python cover_batch.py --project <项目> --gen-cover --gen-size video_head \
      --video <成片.mp4>                                        # 片头卡：尺寸自动跟随成片
  python cover_batch.py --project <项目> --gen-cover --gen-size video_head \
      --video-size 1280x768                                     # 或显式传视频宽高
  python cover_batch.py --project <项目> --gen-base            # 叠加路线：生图出无字底图
  python cover_batch.py --project <项目> --only vert_9x16,horiz_16x9
  python cover_batch.py --project <项目> --side right
  python cover_batch.py --list-sizes / --sites
"""
from __future__ import annotations

import argparse
import inspect
import json
import pathlib
import re
import sys

_HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE))
import cover_styles as CS       # noqa: E402
import cover_side as SIDE       # noqa: E402
import cover_prompt as CP       # noqa: E402
import video_size as VS         # noqa: E402
_COMMON = str(_HERE.parent / "fxai-common")
if _COMMON not in sys.path:
    sys.path.insert(0, _COMMON)
import bilingual_guard as _bi   # noqa: E402  多语种封面双显示门禁


def _reg():
    return CS.load_sizes()


def _side_for_generation(cfg, cli_side):
    """生图前没有底图可测；auto 时按「主体放反侧」的默认落位。"""
    s = (cli_side or cfg.get("text_side", "auto")).strip().lower()
    if s in ("left", "right"):
        return s
    return "right"      # 主体默认偏左，文字贴右；与 cover_side 的兜底一致


def _positive_gate(prompt, skip_qc, outfit_in_ref=False, ref_count=0):
    """生图前负面门+穿搭继承门+千问2.1多图身份门。"""
    loader = _HERE.parent / "fxai-image-design" / "scripts" / "load_image_design.py"
    if not loader.is_file():
        return
    import subprocess as _sp
    cmd = [sys.executable, str(loader), "--check-prompt", "--text", prompt]
    r = _sp.run(cmd, capture_output=True, text=True)
    try:
        rep = json.loads(r.stdout)
    except Exception:
        return
    print("----- 图片设计负面门：%s -----" % rep.get("verdict"))
    fails = []
    if rep.get("verdict") == "FAIL":
        fails += ["缺陷否定描述：" + h for h in rep.get("hits", [])]
    outfit = None
    if outfit_in_ref:
        cmd2 = [sys.executable, str(loader), "--check-outfit", "--outfit-in-ref", "--text", prompt]
        r2 = _sp.run(cmd2, capture_output=True, text=True)
        try:
            outfit = json.loads(r2.stdout)
        except Exception:
            outfit = None
        print("----- 图片设计穿搭继承门：%s -----" % (outfit.get("verdict") if outfit else "判据缺失"))
        if outfit and outfit.get("verdict") == "FAIL":
            fails.append("穿搭继承：" + outfit.get("summary", ""))
    # 千问2.1 多图身份门：多张参考图时身份只靠 <imageN> 标签锚定，禁文字描述身份
    if ref_count >= 2 or len(re.findall(r"<image\d+>", prompt)) >= 2:
        cmd3 = [sys.executable, str(loader), "--check-identity",
                "--ref-count", str(ref_count), "--text", prompt]
        r3 = _sp.run(cmd3, capture_output=True, text=True)
        try:
            ident = json.loads(r3.stdout)
        except Exception:
            ident = None
        print("----- 图片设计千问2.1多图身份门：%s -----" % (ident.get("verdict") if ident else "判据缺失"))
        if ident and ident.get("verdict") == "FAIL":
            fails.append("多图身份：" + ident.get("summary", ""))
    if fails:
        for f in fails:
            print("  FAIL " + f)
        if not skip_qc:
            raise SystemExit("提示词未过图片设计门禁；按 fxai-image-design 改写；确要强出加 --skip-qc")


def _qc_or_die(prompt, has_role, need_text, skip_qc, role=None, bilingual=False,
               outfit_in_ref=False):
    print("\n----- 生图提示词 -----\n" + prompt)
    verdict, fails, summary = CP.qc_prompt(prompt, has_role=has_role,
                                           need_text=need_text, role=role,
                                           bilingual=bilingual,
                                           outfit_in_ref=outfit_in_ref)
    print("----- 提示词质检：%s（%s）-----" % (verdict, summary))
    for f in fails:
        print("  FAIL " + f)
    if verdict == "FAIL" and not skip_qc:
        raise SystemExit("提示词未过质检门，先补要素；确要强出加 --skip-qc")
    ref_count = len([x for x in str(role or "").split(",") if x.strip()])
    _positive_gate(prompt, skip_qc, outfit_in_ref=outfit_in_ref, ref_count=ref_count)
    print()


def _cast_count(proj, cfg):
    """画面声明的人物数：优先 gen_brief.cast_count，其次 制作.json 的 characters。"""
    brief = cfg.get("gen_brief") or {}
    if isinstance(brief.get("cast_count"), int) and brief["cast_count"] > 0:
        return brief["cast_count"]
    for name in ("制作.json", "封面.json"):
        p = pathlib.Path(proj) / name
        if not p.is_file():
            continue
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        cast = d.get("characters")
        if isinstance(cast, list) and cast:
            return len(cast)
    return 0


def _role_gate(proj, cfg, role, skip_qc):
    """出图前硬校验：画面几人就必须传几张参考图（2026-11-27《风过长椅》坑）。"""
    n_refs = len([x for x in str(role or "").split(",") if x.strip()])
    n_cast = _cast_count(proj, cfg)
    if n_refs == 0:
        if n_cast >= 2 and not skip_qc:
            raise SystemExit(
                "FAIL 角色参考图门禁：项目声明 %d 位人物（男女主），但 --gen-role 未传任何参考图。\n"
                "  画面几人就传几张、逗号分隔：--gen-role \"song_charview/000.png,song_charview/001.png\"\n"
                "  不许用「逆光剪影 / 只留轮廓」规避第二张脸——那样男主会变成与正片不符的路人。"
                % n_cast)
        return
    if n_cast and n_refs < n_cast and not skip_qc:
        raise SystemExit(
            "FAIL 角色参考图门禁：项目声明 %d 位人物，--gen-role 只传了 %d 张（%s）。\n"
            "  少传的那位人物会因没有参考图被模型自由发挥，与正片形象对不上。\n"
            "  按画面人数补齐参考图（逗号分隔），主体描述用 <image1>/<image2> 逐一锁定。"
            % (n_cast, n_refs, role))
    print("[gate] 人物 %d 位 / 参考图 %d 张 —— 数量校验通过" % (n_cast, n_refs))


def _image_model(proj, cfg, arg=None):
    """封面生图模型选择：命令行 --model > 封面.json image_model > 默认 qwen21。

    底层生图技能已支持 model（qwen21/h3）；本函数只把封面节点的选择读出来。
    """
    m = arg or cfg.get("image_model") or "qwen21"
    if m not in ("qwen21", "h3"):
        raise SystemExit("未知封面图片模型：%s（可选 qwen21 / h3）" % m)
    return m


def _gen_pixels(size_key, model="qwen21"):
    """生图画布：qwen21 沿用封面档位；h3 按原生 16MP 档放大，生成后再本地缩到目标尺寸。

    H3 原生 16MP、有效 4~20MP，低于 4MP 人物易变形；封面目标仅约 1MP，
    故 H3 按目标宽高比放大到接近 16MP（步长 16、上限 8192），落盘由 _fit_to_key 缩回。
    """
    gw, gh = CP.GEN_PIXELS[size_key]
    if model == "qwen21" or size_key == "video_head":
        return gw, gh
    import math
    ratio = gw / float(gh)
    w = int(math.sqrt(16_000_000 * ratio) / 16) * 16
    h = int(math.sqrt(16_000_000 / ratio) / 16) * 16
    if max(w, h) > 8192:
        s = 8192.0 / max(w, h)
        w, h = int(w * s / 16) * 16, int(h * s / 16) * 16
    return w, h


def _fit_to_key(src, dst, w, h, native=None, size_key="", anchor="center"):
    """落盘到目标尺寸。

    🔴 video_head（片头卡）：生图在 32 倍数上，最终必须 == 视频实际尺寸，
       只按 crop_box 裁切，**绝不 resize**（缩放会把文字边缘抹糊）。
    其他平台 key：沿用原有「按 key 尺寸缩放落盘」行为。
    """
    from PIL import Image
    im = Image.open(src).convert("RGB")
    if size_key == "video_head":
        nw, nh = native or im.size
        if im.size != (nw, nh):
            raise SystemExit("片头卡生图尺寸异常：期望 %dx%d，实得 %dx%d"
                             % (nw, nh, im.size[0], im.size[1]))
        if (w, h) != (nw, nh):
            box = VS.crop_box((nw, nh), (w, h), anchor=anchor)
            print("片头卡只裁不缩：生图 %dx%d → 裁 %s → 成片 %dx%d"
                  % (nw, nh, box, w, h))
            im = im.crop(box)
    elif im.size != (w, h):
        im = im.resize((w, h), Image.LANCZOS)
    im.save(dst)
    return dst


def _dump_prompt(prompt, outdir, size_key, tw, th, role=None):
    """把实际送进生图的完整提示词落盘为按步骤编号的 MD 文档。

    命名遵循任务链规范：<步骤序号补零两位>_<任务正式名>_01_封面提示词.md，
    序号与任务名从项目 任务链.json 的 cover 节点动态读取（与交付验收文档同口径）。
    横竖两版汇入同一份 MD，各成一节；每节正文用 text 代码块原样保留提示词。
    """
    root = pathlib.Path(outdir)
    idx, label = None, "生成封面"
    chain = root / "任务链.json"
    if chain.is_file():
        try:
            data = json.loads(chain.read_text(encoding="utf-8"))
            for i, t in enumerate(data.get("tasks") or [], 1):
                if t.get("id") == "cover":
                    idx = i
                    label = str(t.get("name") or "生成封面").strip()
                    break
        except Exception:
            pass
    prefix = "%02d_" % idx if idx else ""
    for ch in '\\/:*?"<>|':
        label = label.replace(ch, "_")
    name = "%s%s_01_封面提示词.md" % (prefix, label)
    path = root / name

    if tw > th:
        section, size_desc = "横版", "%dx%d" % (tw, th)
    elif th > tw:
        section, size_desc = "竖版", "%dx%d" % (tw, th)
    else:
        section, size_desc = size_key, "%dx%d" % (tw, th)

    body = prompt.rstrip()
    block = "\n## %s（%s）\n\n成品尺寸：%s ｜ 参考图：%s\n\n```text\n%s\n```\n" % (
        section, size_desc, size_desc, role or "纯场景（无角色参考图）", body)

    if path.is_file():
        text = path.read_text(encoding="utf-8")
        marker = "## %s（%s）" % (section, size_desc)
        if marker in text:
            # 已存在该尺寸小节：替换整节内容（幂等，重出封面后提示词同步更新）
            start = text.index(marker)
            end = text.find("\n## ", start + 1)
            if end == -1:
                text = text[:start].rstrip() + "\n" + block
            else:
                text = text[:start].rstrip() + "\n\n" + block + text[end:].lstrip("\n")
        else:
            text = text.rstrip() + "\n" + block
    else:
        text = "# 封面提示词（%s）\n\n> 生成封面这一步实际送入 ComfyUI 的完整提示词，逐字一致、可复现、可审阅。" \
               "横竖各一节；`text` 代码块内原样保留换行与 `<imageN>` 标签。" \
               "改封面效果改这里对应的 `封面.json` → `gen_brief`。\n" % label + block
    path.write_text(text, encoding="utf-8")
    print("[提示词落盘] %s · %s（%d 字）" % (name, section, len(body)))


def _generate_cover(cfg, size_key, side, role, outdir, custom_prompt, skip_qc,
                    force=False, native=None, anchor="center", model="qwen21"):
    """路线 A：版式排版说明写进提示词 → 生图直接把字画在画面上 → 不叠字。"""
    import poster
    reg = _reg()
    tgt = cfg.get("_cover_target_size")
    if tgt and size_key != "video_head" and size_key in reg["sizes"]:
        reg["sizes"][size_key]["w"], reg["sizes"][size_key]["h"] = tgt
    spec = reg["sizes"].get(size_key)
    if not spec:
        raise SystemExit("未知尺寸 key：%s" % size_key)
    tw, th = int(spec["w"]), int(spec["h"])
    gw, gh = _gen_pixels(size_key, model)
    outdir.mkdir(parents=True, exist_ok=True)

    prompt = custom_prompt or CP.build_prompt(cfg, size_key, side=side, role=role or None)
    _qc_or_die(prompt, has_role=bool(role), need_text=True, skip_qc=skip_qc,
               role=role, bilingual=bool(cfg.get("_bilingual")),
               outfit_in_ref=bool(cfg.get("outfit_in_ref")))
    # 提示词随生图落盘：生成封面这一步自动留下实际送进生图的完整提示词，
    # 便于复现/审阅。按尺寸命名，横版→封面提示词_横版.txt、竖版→_竖版.txt。
    _dump_prompt(prompt, outdir, size_key, tw, th, role=role)

    raw_dir = outdir / "_tmp"
    raw_dir.mkdir(parents=True, exist_ok=True)
    raw = raw_dir / ("_gen_raw_%dx%d.png" % (gw, gh))
    if size_key == "video_head":
        print("🔴 片头卡尺寸跟随成片：最终 %dx%d，原生生图 %dx%d（只裁不缩）"
              % (tw, th, gw, gh))
    print("生图直接带字（%s）：%dx%d → 成品 %dx%d  role=%s  文字侧=%s"
          % (model, gw, gh, tw, th, role or "纯场景", side))
    poster.gen_image(str(raw), gw, gh, prompt, subdir="cover_gen",
                     tag=CP.prompt_tag(prompt, cfg["title"], "gen_cover_" + model, size_key),
                     role=role or None, force=force, model=model,
                     outfit_in_ref=bool(cfg.get("outfit_in_ref")))
    if not raw.is_file():
        raise SystemExit("生图未产出文件：%s" % raw)
    out = outdir / ("封面_%dx%d.png" % (tw, th))
    _fit_to_key(raw, out, tw, th, native=(gw, gh), size_key=size_key, anchor=anchor)
    print("成品（不叠字，文字由生图渲染）：%s" % out)
    print("🔴 逐字核对文案，错字漏字重出，不修补（10 册硬规则）")
    return out


def _generate_base(cfg, size_key, side, role, outdir, custom_prompt, skip_qc,
                   force=False, model="qwen21"):
    """路线 B（例外）：无字底图，供多尺寸叠加层复用。"""
    import poster
    gw, gh = _gen_pixels(size_key, model)
    outdir.mkdir(parents=True, exist_ok=True)
    prompt = custom_prompt or CP.build_prompt(cfg, size_key, side=side,
                                              no_text=True, role=role or None)
    _qc_or_die(prompt, has_role=bool(role), need_text=False, skip_qc=skip_qc,
               role=role, bilingual=False,
               outfit_in_ref=bool(cfg.get("outfit_in_ref")))
    dst = outdir / ("_base_generated_%dx%d.png" % (gw, gh))
    print("叠加层专用无字底图：%dx%d  role=%s（本路线才写「画面无任何文字」）"
          % (gw, gh, role or "纯场景"))
    poster.gen_image(str(dst), gw, gh, prompt, subdir="cover_base",
                     tag=CP.prompt_tag(prompt, cfg["title"], "base_" + model, size_key),
                     role=role or None, force=force, model=model)
    if not dst.is_file():
        raise SystemExit("生图未产出文件：%s" % dst)
    return str(dst)


def _master_names(reg, vw, vh):
    """封面母版候选文件名：按项目方向取平台规格那张（横 1920×1080 / 竖 1080×1920），再退「封面.png」。"""
    key = "horiz_16x9" if vw >= vh else "vert_9x16"
    s = (reg.get("sizes") or {}).get(key) or {}
    names = []
    if s.get("w") and s.get("h"):
        w, h = int(s["w"]), int(s["h"])
        names.append("封面_%dx%d.png" % (w, h))
        names.append("封面_%dx%d_生图带字.png" % (w, h))
    names.append("封面.png")
    return names


def _find_master_cover(proj, outdir, reg, vw, vh):
    """在 outdir / 项目根找母版；找不到返回 None（调用方报错并给出生成命令）。

    候选顺序：规格名 → 封面_{W}x{H}（视频尺寸成品，比例一致时可直接当母版）→ 封面.png
    → 项目根任意 `封面_*.png`（如「封面_与未来有个约会.png」命名母版）。
    """
    names = _master_names(reg, vw, vh) + ["封面_%dx%d.png" % (vw, vh)]
    for d in (outdir, proj):
        for n in names:
            p = pathlib.Path(d) / n
            if p.is_file():
                return p
        # 兜底：项目根「封面_*.png」命名母版（排除带分辨率后缀的成品，优先大图）
        for p in sorted(pathlib.Path(d).glob("封面_*.png")):
            import re
            if not re.search(r"_\d+x\d+\.png$", p.name) and "_竖版" not in p.name:
                return p
    return None


# ---------------------------------------------------------------- 图片输入的两种模式
# 用户 2026-12-13 定：拿到一张原始图片时先判别意图，再走对应流程。
#   ① 图片即封面（--input-image）：图就是成品/母版，只按实测视频尺寸派生片头卡，不重生图。
#   ② 图片作参考（--ref-image）：图是风格/构图/配色参考，反推提示词后重生封面。
# 两种模式的分判决策树写进 SKILL.md / 01 册；这里只做程序落点。

_BORROW_WORDS = {
    "composition": "沿用参考图的构图、主体站位与留白布局",
    "color": "沿用参考图的配色、色调与光影氛围",
    "style": "沿用参考图的整体风格、质感与画面气质",
    "text": "沿用参考图的文字版式：位置、字号层级与样式",
    "subject": "沿用参考图的主体内容与人物/场景形象",
}


def _prepare_ref_image(local_path, subdir="cover_ref"):
    """把本机参考图上传到服务端，返回可填 --gen-role 的 rel 路径。

    🔴 upload_image 只返回裸文件名（如 test.png），而 _role_ref/生图节点要的是
    「<子目录>/<文件名>」形式的 rel（如 cover_ref/test.png），必须拼上 subdir。
    """
    p = pathlib.Path(local_path)
    if not p.is_file():
        raise SystemExit("参考图不存在：%s" % p)
    _WF = str(_HERE.parent / "fxai-workflow")
    if _WF not in sys.path:
        sys.path.insert(0, _WF)
    import comfy_client as CC
    name = CC.upload_image(str(p), subdir=subdir, filename=p.name, overwrite=True)
    rel = name if "/" in name else "%s/%s" % (subdir, name)
    print("[ref] 参考图已上传服务端：%s" % rel)
    return rel


def _borrow_prompt(parts):
    """把借鉴维度词拼成提示词引导句；空则整图借鉴。"""
    words = [_BORROW_WORDS[x] for x in parts if x in _BORROW_WORDS]
    if not words:
        return "完整参考这张图的风格、构图、配色与文字布局"
    return "；".join(words)


def main() -> int:
    ap = argparse.ArgumentParser(description="封面生成（文字生在图上 / 多尺寸叠加层）")
    ap.add_argument("--project", default="", help="作品目录（含 封面.json）")
    ap.add_argument("--only", default="", help="只出指定尺寸 key，逗号分隔")
    ap.add_argument("--outdir", default="", help="产物目录，默认项目根（封面不与项目根重复存两份）")
    ap.add_argument("--side", default="", help="文字侧 left/right/auto；默认读项目 text_side")
    ap.add_argument("--style", default="", help="封面样式模板，覆盖 封面.json 的 style；由调用管线固定传入")
    ap.add_argument("--bg", default="", help="直接指定底图路径；调版式时不必重新生图")

    ap.add_argument("--gen-cover", action="store_true",
                    help="【首选】生图直接把文字渲染在画面上，一步成图、不叠字")
    ap.add_argument("--gen-base", action="store_true",
                    help="【例外】生图出无字底图，供多尺寸叠加层复用")
    ap.add_argument("--gen-size", default="vert_9x16", help="生图尺寸 key，默认 vert_9x16")
    ap.add_argument("--model", default=None, choices=["qwen21", "h3"],
                    help="封面生图模型：qwen21(千问2.1，默认) / h3(MiniMax H3)；覆盖 封面.json 的 image_model")
    ap.add_argument("--video", default="",
                    help="成片 MP4；gen-size=video_head 时用 ffprobe 自动读宽高（首选）")
    ap.add_argument("--video-size", default="",
                    help="显式指定视频宽高 WxH（优先级高于 --video；无法读视频时用）")
    ap.add_argument("--crop-anchor", default="center",
                    choices=["center", "left", "right", "top", "bottom"],
                    help="片头卡从 32 倍数原生图裁回视频尺寸时的取景锚点，默认 center")
    ap.add_argument("--resolve-size", action="store_true",
                    help="只打印片头卡最终/原生尺寸并退出，不生图（供程序化校验）")
    ap.add_argument("--gen-role", default="", help="角色参考图相对路径；留空=不含参考图")
    ap.add_argument("--gen-prompt", default="", help="自定义提示词全文，覆盖自动拼装")
    ap.add_argument("--skip-qc", action="store_true", help="跳过提示词质检门（不推荐）")
    ap.add_argument("--force", action="store_true", help="忽略生图缓存，强制重出")

    # ---- 图片输入的两种模式（2026-12-13 用户定；分判决策树见 SKILL.md / 01 册）----
    ap.add_argument("--input-image", default="",
                    help="【模式① 图片即封面】本机原图路径：图就是成品/母版，只按实测视频尺寸派生片头卡，不重生图")
    ap.add_argument("--ref-image", default="",
                    help="【模式② 图片作参考】本机原图路径：上传作风格/构图/配色参考，反推提示词后重生封面")
    ap.add_argument("--borrow", default="",
                    help="模式②借鉴维度，逗号分隔：composition/color/style/text/subject；留空=整图借鉴")

    ap.add_argument("--list-sizes", action="store_true", help="列出尺寸注册表")
    ap.add_argument("--list-styles", action="store_true", help="列出封面模板（常用/按主题两档）")
    ap.add_argument("--sites", action="store_true", help="列出各站封面规格")
    a = ap.parse_args()

    reg = _reg()

    if a.list_styles:
        CS.print_styles()
        return 0

    if a.list_sizes:
        pol = reg.get("policy", {})
        print("最小出图集：%s" % " + ".join(pol.get("minimal_set", [])))
        print("  理由：%s" % pol.get("minimal_set_why", ""))
        print("\n%-12s %-10s %-8s %-10s %-8s %s" %
              ("key", "尺寸", "比例", "版式", "锚点", "说明"))
        for k, v in reg.get("sizes", {}).items():
            print("%-12s %-10s %-8s %-10s %-8s %s" %
                  (k, "%dx%d" % (v["w"], v["h"]), v.get("ratio", ""),
                   v.get("layout", ""), v.get("anchor", ""), v.get("note", "")))
        return 0

    if a.sites:
        print("%-18s %-12s %-12s %-6s %-6s %s" %
              ("站点", "推荐", "最小尺寸", "可裁", "证据", "备注"))
        for k, v in reg.get("site_specs", {}).items():
            print("%-18s %-12s %-12s %-6s %-6s %s" %
                  (k, v.get("prefer", ""), "x".join(str(x) for x in v.get("min", [])),
                   "是" if v.get("crop") else "否", v.get("evidence", ""), v.get("note", "")))
        return 0

    if not a.project:
        raise SystemExit("缺 --project")
    if a.gen_cover and a.gen_base:
        raise SystemExit("--gen-cover 与 --gen-base 互斥：前者文字生在图上，后者是无字底图")
    if a.gen_size not in CP.GEN_PIXELS:
        raise SystemExit("未知 --gen-size：%s" % a.gen_size)

    # ---- 🔴 路线门禁（2026-12-13《与未来有个约会》返工固化）--------------------
    # 坑：把路线 B（--gen-base 无字底图 + 叠字）当成默认，还手写 --gen-prompt
    #    重新设计底图 → 底图另起一张（白墙/分界线），与已认可样板样式全变。
    # 正解：封面默认走路线 A（--gen-cover），文字与渐变透明色带由生图一次画出。
    # 只有「一次出多尺寸 / 后续要改字 / 像素级控字」才走路线 B，且提示词必须由
    # cover_prompt.py --no-text 生成，不得手写 --gen-prompt 自行设计底图。
    if a.gen_base and a.gen_prompt:
        raise SystemExit(
            "FAIL 路线B(--gen-base)不得手写 --gen-prompt：无字底图的提示词必须由 "
            "cover_prompt.py --no-text 从 gen_brief 拼装，手写会重新设计底图、换掉已认可样式。\n"
            "  封面默认请走路线A：python cover_batch.py --project <项目> --gen-cover "
            "--gen-size horiz_16x9 --gen-role <角色图> --side <left|right>\n"
            "  确需路线B（一次出多尺寸/后续改字）才用 --gen-base，且不传 --gen-prompt。")
    if a.gen_base and not a.force:
        raise SystemExit(
            "FAIL 路线B(--gen-base)是例外、不是默认，需显式确认：\n"
            "  1) 封面默认走路线A --gen-cover（文字直接生图上、渐变透明色带由生图画出）；\n"
            "  2) 仅当「一次出多尺寸 / 后续要改字 / 像素级控字」才走路线B；\n"
            "  3) 已有认可母版时只改字、不重生底图（底图可复用就复用）。\n"
            "  确认要走路线B请加 --force；提示词由 cover_prompt.py --no-text 生成，禁手写。")

    proj = pathlib.Path(a.project)
    cfg_p = proj / "封面.json"
    if not cfg_p.is_file():
        raise SystemExit("缺配置文件：%s" % cfg_p)
    c = json.loads(cfg_p.read_text(encoding="utf-8"))
    model = _image_model(str(proj), c, a.model)
    print("[封面模型] %s（命令行 --model / 封面.json image_model / 默认 qwen21）" % model)
    if a.style:
        c["style"] = a.style
    foreign = _bi.check_cover(str(proj), c)   # 多语种歌：缺中文/外语标题直接拦
    c["_foreign_title"] = foreign or ""
    c["_bilingual"] = bool(foreign)
    outdir = pathlib.Path(a.outdir) if a.outdir else proj

    # ================= 模式① 图片即封面（图就是成品/母版，不重生图）=================
    # 顺序铁律：先实测视频宽高 → 再把图缩放/裁切成片头卡。顺序不得反。
    if a.input_image:
        if a.ref_image:
            raise SystemExit("--input-image 与 --ref-image 互斥：前者图即封面，后者图作参考重生")
        src = pathlib.Path(a.input_image)
        if not src.is_file():
            raise SystemExit("图片不存在：%s" % src)
        if not (a.video or a.video_size):
            raise SystemExit(
                "模式① 图片即封面必须给 --video <成片.mp4> 或 --video-size WxH："
                "先用 video_meta 实测视频宽高，再把图缩放到该尺寸（顺序铁律）。")
        (vw, vh), source = VS.resolve(video=a.video or None, size_text=a.video_size or None,
                                      cfg=c, default=None)
        print("[模式① 图片即封面] 实测视频 %dx%d（来源：%s）→ 图按此尺寸派生，不重生图"
              % (vw, vh, source))
        outdir.mkdir(parents=True, exist_ok=True)
        import shutil as _sh
        import poster as _P
        # 母版：把原图登记到项目（图即成品封面，一图两用的Source）
        master = proj / ("封面_%dx%d.png" % (
            int(reg["sizes"].get("horiz_16x9", {}).get("w", 1920)),
            int(reg["sizes"].get("horiz_16x9", {}).get("h", 1080))))
        _sh.copy(str(src), str(master))
        print("  封面母版：%s（原图原样，未改未重生）" % master)
        # 片头卡：母版按实测视频尺寸派生（同比例纯缩放 / 异比例填满裁）
        head = outdir / ("封面_%dx%d.png" % (vw, vh))
        if pathlib.Path(master).resolve() == head.resolve():
            print("RESULT image_as_cover master=%s head=%s final=%dx%d"
                  % (master, head, vw, vh))
            return 0
        _P.derive_head_from_cover(str(master), a.video or a.video_size,
                                  out=str(head), align="top",
                                  text_side=c.get("text_side", "auto"))
        print("RESULT image_as_cover master=%s head=%s final=%dx%d"
              % (master, head, vw, vh))
        return 0

    # ================= 模式② 图片作参考（反推/借鉴 → 重生封面）=================
    if a.ref_image:
        borrow = [x.strip().lower() for x in a.borrow.split(",") if x.strip()]
        unknown = [x for x in borrow if x not in _BORROW_WORDS]
        if unknown:
            raise SystemExit("--borrow 未知维度 %s；可选 %s"
                             % (unknown, ", ".join(_BORROW_WORDS)))
        rel = _prepare_ref_image(a.ref_image)
        guide = _borrow_prompt(borrow)
        # 反推提示词：优先用调用方（AI 看图反推后）传入的 --gen-prompt；
        # 未给则把借鉴引导句作为提示词前缀，提示词门会提示补六段骨架要素。
        prompt = a.gen_prompt or ("参考这张图的画面：%s。" % guide)
        print("[模式② 图片作参考] 借鉴维度=%s  引导=%s"
              % (",".join(borrow) if borrow else "整图", guide))
        print("  参考图(服务端 rel)=%s  提示词来源=%s"
              % (rel, "--gen-prompt（AI 反推）" if a.gen_prompt else "自动引导句（建议补 --gen-prompt）"))
        # 走路线 A：参考图注入生图、文字由生图渲染。role 传 rel，_role_ref 原样透传。
        side = _side_for_generation(c, a.side)
        outdir.mkdir(parents=True, exist_ok=True)
        _generate_cover(c, a.gen_size, side, rel, outdir,
                        prompt, a.skip_qc, a.force, native=None, anchor=a.crop_anchor, model=model)
        print("RESULT image_as_reference role=%s size=%s" % (rel, a.gen_size))
        return 0

    # ---- 🔴 片头卡尺寸来源：视频实际宽高，不手填 cover_sizes.json ----
    requested_keys = [x.strip() for x in a.only.split(",") if x.strip()]
    project_keys = c.get("sizes") or []
    will_make_head = (a.gen_size == "video_head") or (
        not a.gen_cover and
        (("video_head" in requested_keys) if requested_keys else ("video_head" in project_keys)))
    native = None
    if will_make_head:
        fallback = (reg["sizes"]["video_head"]["w"], reg["sizes"]["video_head"]["h"])
        (vw, vh), source = VS.resolve(video=a.video or None, size_text=a.video_size or None,
                                      cfg=c, default=fallback)
        gw, gh = VS.native_size(vw, vh)
        spec = reg["sizes"]["video_head"]
        spec["w"], spec["h"] = vw, vh
        CP.GEN_PIXELS["video_head"] = (gw, gh)
        # 🔴 沿用同向平台封面的画幅说法，只改生成像素尺寸。
        #    实测把「16:9 横版画幅」换成「1280×768 视频首帧画幅」会让模型
        #    把原本贴右的竖排标题挪到画面中间——版式口径一个字都不得改。
        base_key = "horiz_16x9" if vw >= vh else "vert_9x16"
        CP.RATIO_WORD["video_head"] = CP.RATIO_WORD[base_key]
        if base_key in reg["sizes"]:
            reg["sizes"][base_key]["w"], reg["sizes"][base_key]["h"] = vw, vh
        native = (gw, gh)
        print("[video] 片头卡最终尺寸 %dx%d（来源：%s）；原生生图 %dx%d → 只裁不缩"
              % (vw, vh, source, gw, gh))
        if a.resolve_size:
            print("RESULT final=%dx%d native=%dx%d source=%s"
                  % (vw, vh, gw, gh, source))
            return 0
        if not a.gen_cover:
            raise SystemExit("FAIL 片头卡只能走 --gen-cover（文字生在图上、只裁不缩）。"
                             "叠加层路线会 scale 缩放，禁用；改用 "
                             "--gen-cover --gen-size video_head --video <成片.mp4>")
        # ★★ 派生路线（2026-12-12 用户定）：片头卡不生图，直接由封面母版缩放/裁切。
        #    另生一张必然跑版（实测 1920×1080 与 1280×768 文字/人物/顶部留白全不同）。
        import poster as _P
        master = _find_master_cover(proj, outdir, reg, vw, vh)
        if not master:
            raise SystemExit(
                "FAIL 找不到封面母版（%s 或 封面.png）——请先生成母版：\n"
                "  python cover_batch.py --project %s --gen-cover --only %s\n"
                "片头卡由母版派生，不单独生图。"
                % (", ".join(_master_names(reg, vw, vh)), proj,
                   "horiz_16x9" if vw >= vh else "vert_9x16"))
        head_png = outdir / ("封面_%dx%d.png" % (vw, vh))
        # 母版查找可能命中目标成品本身（项目根单份存放时）：同路径不派生，直接用。
        if pathlib.Path(master).resolve() == head_png.resolve():
            print("RESULT head=%s (已是视频尺寸成品，跳过派生)" % head_png)
            return 0
        outdir.mkdir(parents=True, exist_ok=True)
        _P.derive_head_from_cover(str(master), a.video or a.video_size,
                                  out=str(head_png), align="top",
                                  text_side=c.get("text_side", "auto"))
        print("RESULT head=%s master=%s final=%dx%d" % (head_png, master, vw, vh))
        return 0
    elif a.resolve_size:
        raise SystemExit("--resolve-size 需配合 --gen-size video_head 使用")
    elif (a.video or a.video_size):
        # 🔴 视频封面（平台母版）同样受视频元数据约束（2026-12-13 用户定）：
        #   传了视频就先实测宽高，按实测方向锁定母版画幅（横片→horiz_16x9 / 竖片→vert_9x16）。
        #   顺序铁律：先 probe 视频 → 再定封面尺寸/叠字布局，不得反过来拿标称尺寸凑。
        (vw0, vh0), src0 = VS.resolve(video=a.video or None, size_text=a.video_size or None,
                                      cfg=c, default=None)
        want_key = "horiz_16x9" if vw0 >= vh0 else "vert_9x16"
        print("[video] 实测视频 %dx%d（来源：%s）→ 封面母版画幅锁定 %s"
              % (vw0, vh0, src0, want_key))
        if a.only and want_key not in [x.strip() for x in a.only.split(",") if x.strip()]:
            print("WARN --only 未含 %s（与实测视频方向 %s 不符），按视频方向补入"
                  % (want_key, "横" if vw0 >= vh0 else "竖"))
            a.only = ",".join([x for x in a.only.split(",") if x.strip()] + [want_key])
        # 尺寸注册表里的母版分辨率同步为实测方向对应的规格（封面一图两用的尺寸真源）
        requested_keys = [x.strip() for x in a.only.split(",") if x.strip()] or project_keys
        for k in requested_keys:
            if k in (want_key, "video_head") and k in reg["sizes"]:
                reg["sizes"][k]["w"], reg["sizes"][k]["h"] = vw0, vh0
                CP.GEN_PIXELS[k] = VS.native_size(vw0, vh0)
        c["_cover_target_size"] = (vw0, vh0)

    # 生图路线先过角色参考图数量门（画面几人传几张），再进提示词门
    if a.gen_cover or a.gen_base:
        _role_gate(proj, c, a.gen_role, a.skip_qc)

    # ---- 路线 A：生图直接带字，出完就结束，绝不叠第二层字 ----
    if a.gen_cover:
        side = _side_for_generation(c, a.side)
        _generate_cover(c, a.gen_size, side, a.gen_role, outdir,
                        a.gen_prompt, a.skip_qc, a.force,
                        native=native, anchor=a.crop_anchor, model=model)
        return 0

    # ---- 路线 B / 已有底图：叠加层出多尺寸 ----
    bg = a.bg or c.get("base_image", "")
    style = c.get("style", "")
    if not style:                                    # 不写 style 就按标题类别自动选
        text = " ".join(str(c.get(x, "")) for x in ("title", "title2", "kicker", "subtitle"))
        style, score = CS.auto_style(text, has_bg=bool(bg))
        hit = "、".join("%s×%d" % (k, v) for k, v in
                        sorted(score.items(), key=lambda x: -x[1]) if v)
        print("未指定 style → 自动选 %s（%s）" % (style, hit or "无关键词命中，走兜底"))
    if style not in CS.STYLES:
        raise SystemExit("未知样式 %s（可选 %s）" % (style, ", ".join(CS.STYLES)))
    need_bg = CS.STYLES[style].get("need_bg", True)

    if a.gen_base:
        side = _side_for_generation(c, a.side)
        bg = _generate_base(c, a.gen_size, side, a.gen_role, outdir,
                            a.gen_prompt, a.skip_qc, a.force, model=model)
    if bg and not pathlib.Path(bg).is_file():
        raise SystemExit("底图不存在：%s" % bg)
    if need_bg and not bg:
        raise SystemExit("样式 %s 必须有底图（封面.json 的 base_image 或 --bg）" % style)

    if bg:
        side, info = SIDE.resolve_side(bg, a.side or c.get("text_side", "auto"))
        print(SIDE.describe(side, info))
    else:                                            # cream_capsule 这类不需要底图
        side = a.side or c.get("text_side", "auto")

    theme = c.get("theme", {})
    kw = dict(t1=c["title"], en=c.get("_foreign_title") or c.get("title_foreign")
              or c.get("title_en", ""), kick=c.get("kicker", ""),
              sub=c.get("subtitle", ""), brand=c.get("footer", ""),
              gold=theme.get("gold", "#d8c39a"), paper=theme.get("paper", "#f7f2e9"),
              side=side,
              t2=c.get("title2", ""), cards=c.get("cards") or None,
              foot_left=c.get("foot_left", ""), foot_acc=c.get("foot_acc", ""),
              shot=c.get("shot", ""))
    # 各样式 fn 的签名不一样：只传它认的字段（空值照传，有些是必填位置参数）
    fn = CS.STYLES[style]["fn"]
    params = set(inspect.signature(fn).parameters) if fn else set()
    kw = {k: v for k, v in kw.items() if k in params}
    if c.get("_bilingual"):
        kw["bilingual"] = "%s · %s" % (c["title"], c["_foreign_title"])

    keys = requested_keys or project_keys or None
    name = "封面_%s" % c["title"]

    print("作品：%s   样式：%s   底图：%s" % (c["title"], style, pathlib.Path(bg).name))
    out = CS.render_matrix(style, outdir, name, bg=bg, keys=keys, **kw)
    for k, pth in out.items():
        v = reg["sizes"][k]
        print("  %-12s %4dx%-4d  %s" % (k, v["w"], v["h"], pathlib.Path(pth).name))
    print("输出目录：%s" % outdir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
