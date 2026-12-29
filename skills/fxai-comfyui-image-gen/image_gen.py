# -*- coding: utf-8 -*-
# =====================================================================
# 本地 ComfyUI 生图核心模块（用户级技能 fxai-comfyui-image-gen 的唯一真相源）
# ---------------------------------------------------------------------
# 本技能委托公共客户端 fxai-workflow/comfy_client.py 完成 ComfyUI 提交/轮询/下载
#（占位符工作流提交 → /prompt → /fxai/tasks/result 轮询 → 经 HTTP 接口下载产物）。
#
# 模型维度：图片处理在注册表里登记为任务 "scene"，模型 slug 见 comfy_client.IMAGE_MODEL_SPEC：
#   qwen21 = 千问2.1（默认，img-qwen21-process.json，画布 512~4096，标签 <imageN>）
#   h3     = MiniMax H3（img-h3-process.json，画布 512~8192，标签 <Picture N>，原生 16MP 档）
# generate_image(..., model=None) → 任务默认模型（qwen21）；
# generate_image(..., model="h3") → 目标尺寸照传，技能内部按 H3 原生档送模并缩回目标尺寸。
# 规范取 comfy_client.image_model_spec(model)，不在本模块写死任何模型参数。
# =====================================================================

import os
import sys
import time

# 共享 ComfyUI 客户端（与 fxai-* 技能同级的公共目录 fxai-workflow/）
_WF = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "fxai-workflow")
if _WF not in sys.path:
    sys.path.insert(0, _WF)
import comfy_client as C
import image_prompt_spec as IPS

# 复用客户端常量与函数（单一真相源）
WF_IMG = C.WF_IMG
REF_WOMAN = C.REF_WOMAN
REF_MAN = C.REF_MAN
OUT_DIR = C.OUT_DIR
COMFY = C.COMFY  # 传参换服务器走 C.comfy_url(url)，不传就是配置里那份
resolve_wf = C.resolve_wf
submit_workflow = C.submit_workflow

# 图片设计供料层：生图前正面描述门禁（判据唯一真相在 fxai-image-design）
_IG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "fxai-image-design", "scripts")
if _IG not in sys.path:
    sys.path.insert(0, _IG)
from image_gate import gate as _image_gate
require_comfyui = C.require_comfyui
prefer_local = C.prefer_local
_role_ref = C._role_ref
check_outfit = C.check_outfit  # 穿搭/发型硬校验：唯一真相源在 comfy_client，勿在本模块另抄词表
check_image_refs = C.check_image_refs  # 多参考图引用标签硬校验：传 N 张图提示词就必须有 N 个引用标签
image_model_spec = C.image_model_spec  # 图片模型规范（按模型 slug：尺寸/标签格式/默认画布）
prompt_spec = IPS.prompt_spec  # 图片提示词生成规范（按模型 slug）
check_prompt_quality = IPS.check_prompt_quality  # 提示词质检（按模型规范）
_seed_rand = C._seed_rand
_download = C._download

# 技能默认本地落点：跟随调用者工作目录（成品经 HTTP 下载到这里）。
# 建议从「项目目录」运行，落点即项目目录；技能目录只放代码，生成产物与打包内容都留在项目目录里。
DEFAULT_SAVE_DIR = os.getcwd()


# =====================================================================
# 1) 人物参考图约定：一律用自有角色，禁用他人肖像
# ref_for 保留为兼容导出（本项目 gen_ref.py 已有独立副本，这里仅作别名）。
# =====================================================================
def ref_for(role=None):
    """角色参考图相对路径（喂给工作流节点，由 ComfyUI 服务端解析，不外漏本机目录）。
role: None/""         -> 无角色参考（群演 / NPC / 其他角色由提示词决定，返回空串）
     "woman"/"女"/省略 -> 女性 000（默认）
     "man"/"男"        -> 男性 001
     "both"/"双人"/... -> 001,000（双人同框）
"""
    return _role_ref(role)


# =====================================================================
# 2) 产物完整性校验
# =====================================================================
def png_ok(path):
    """文件是否为「写完整的」PNG：末尾含 IEND 结束块。"""
    try:
        if os.path.getsize(path) < 100:
            return False
        with open(path, "rb") as f:
            f.seek(-16, 2)
            tail = f.read()
        return b"IEND" in tail
    except Exception:
        return False


# =====================================================================
# 3) 核心生图函数（唯一入口）
# =====================================================================
def _clamp_size(v, name="width", model=None):
    """把画布边长收敛到该模型允许范围（上下限/步长见 comfy_client.IMAGE_MODEL_SPEC）。"""
    return C.clamp_image_size(v, name, model)


def _fit_target(path, target_w, target_h, gen_w, gen_h):
    """黑盒收尾：送模原生档尺寸 ≠ 目标尺寸时，LANCZOS 缩回目标尺寸。"""
    if (gen_w, gen_h) == (target_w, target_h):
        return
    from PIL import Image
    im = Image.open(path).convert("RGB")
    if im.size != (target_w, target_h):
        im = im.resize((target_w, target_h), Image.Resampling.LANCZOS)
    im.save(path)
    print("[gen] 缩回目标尺寸 %dx%d → %dx%d：%s" % (gen_w, gen_h, target_w, target_h, path), flush=True)


# =====================================================================
# 2.5) 穿搭/发型硬校验：唯一真相源是 comfy_client.check_outfit（顶部已做别名引用）
#     词表与校验逻辑一律走公共件，本模块只保留引用，词表以公共件为准。
# 自有角色参考图 000/001 是「裸肩头像原始图」，只固定五官/角色一致性；衣服/发型全靠提示词补。
# 因此规则**只针对「直接引用角色底图」这一种情况**（role=woman/man/both → 挂 000/001）：
#   ①【穿搭/服装】词（缺 → 报错）；②【头型/发型】词（缺 → 报错）；③ 发饰/配饰（缺 → 告警建议）。
# 其他情况一律免检：
#   · 无角色参考图 role=None（未注入自有角色；群演 / NPC / 其他角色由提示词决定，免检）；
#   · 二次生成 / 场景融合——输入本身就是「已经穿好衣服的角色图」，不必再描述穿搭；
#     这种也走 role=None（或显式传 allow_no_outfit=True）。
# =====================================================================
# （词表 _OUTFIT_WORDS / _HAIR_WORDS / _HAIR_ACC_WORDS 与校验函数已下沉到公共件
#  comfy_client，本模块经顶部别名 check_outfit = C.check_outfit 引用，只留别名。）


def generate_image(prompt, role="woman", width=None, height=None,
                   tag=None, comfy_subdir="skill_gen", save_dir=None,
                   timeout=1800, model=None, allow_no_outfit=False,
                   outfit_in_ref=False):
    """提交中文提示词图到 ComfyUI（经共享客户端 comfy_client），返回本地 PNG 绝对路径。

参数：
  prompt      : 中文提示词（模型原生中文理解，无需翻译成英文）。
                支持两种形态——
                · 字符串  → 单图，返回单个路径字符串（老调用零改动）
                · 字符串数组 → 批量循环生图，一次提交服务端连出 N 张，返回路径字符串列表。
                  例：generate_image(["场景A","场景B","场景C"]) → [a.png, b.png, c.png]
                  批量走服务端工作流内循环（一次加载模型连出 N 张），比脚本串行调 N 次快。
  role        : "woman"(默认)/"man"/"both"/None(无角色参考)。人物图务必指定，固定自有角色五官
  width/height: 目标像素；None = 该模型默认画布（qwen21 1280x720 / h3 1920x1080），越界按模型规范收敛。
                h3 内部自动提到原生 16MP 档送模，出图后缩回本参数指定尺寸
  tag         : 输出文件名（不含扩展名）；None 则自动用时间戳。批量时自动加 _0/_1... 后缀
  comfy_subdir: ComfyUI 输出根下的子目录名（节点117「目录」）
  save_dir    : 本地成品落点；None 则用当前工作目录（建议从项目目录运行）
  timeout     : 等待生成完成的秒数（默认 1800；本机单卡，任务排在长渲染后面时要留够）
  model       : 模型 slug（qwen21 / h3）；None=该任务默认模型（qwen21）
  allow_no_outfit: True 才允许 role≠None 却无穿搭描述（默认 False：缺穿搭直接报错）
  引用标签铁律：传 N 张参考图（如 role="both"=2 张），提示词必须逐个包含 1..N 号引用标签
  （<imageN> / <Picture N> 均可，节点层自动互转；模型规范格式见 image_model_spec(model)["ref_format"]），
  把每张图显式绑到具体人物/元素上（编号=参考图列表顺序，both 时 1=男主、2=女主）；
  缺标签会被 check_image_refs 硬拦（多图强制，单图告警）。
返回：单图→本地 PNG 路径字符串；批量→路径字符串列表；失败抛 RuntimeError
"""
    spec = image_model_spec(model)
    # prompt 支持字符串(单图) / 数组(批量循环)。统一成列表处理，单图就是长度1的列表。
    _is_batch = isinstance(prompt, (list, tuple))
    prompts = [str(p).strip() for p in prompt] if _is_batch else [str(prompt)]
    if not prompts or any(not p for p in prompts):
        raise ValueError("prompt 数组不能为空，且每条提示词都不能是空串")

    # 多图身份门：role 为多张参考图时按张数校验身份只靠引用标签锚定，禁文字描述身份
    _ref_count = 0
    if role and str(role) not in ("woman", "man", "both"):
        _ref_count = len([x for x in str(role).split(",") if x.strip()])
    elif role == "both":
        _ref_count = 2
    # 逐条质检：每条提示词都过穿搭/供料/引用标签/提示词规范四道门，任一条 FAIL 即拦（点名第几条）
    for _idx, _p in enumerate(prompts):
        _where = ("第%d条" % (_idx + 1)) if _is_batch else "提示词"
        # 硬校验：裸肩底图人物图必须写穿搭；outfit_in_ref=True 由参考图承载、放行
        check_outfit(_p, role, allow_no_outfit, outfit_in_ref=outfit_in_ref)
        # 图片设计供料层：硬拦缺陷否定描述；复用含穿搭参考图禁写具体服装；多图禁文字身份
        _image_gate(_p, outfit_in_ref=outfit_in_ref, ref_count=_ref_count,
                    model_label=spec["label"])
        # 硬校验：传了 N 张参考图，提示词就必须有 N 个引用标签
        check_image_refs(_p, role, model=model)
        # 提示词质检：按该模型规范检查要素/字数
        _pq = check_prompt_quality(_p, model=spec["model"], role=role, ref_count=_ref_count,
                                   outfit_in_ref=outfit_in_ref)
        if _pq["verdict"] == "FAIL":
            raise ValueError("[%s] 质检未通过：%s" % (_where, IPS.format_failure(_pq)))
        if _pq["verdict"] == "WARN":
            print("[gen] ⚠ %s质检提醒（%s）：%s" % (_where, _pq["label"], _pq["summary"]), flush=True)
    # 本机优先：本机 ComfyUI 探得通就不碰云（不开机、不计费）；探不通才由 require_comfyui 走云自动开机
    prefer_local()
    # 云上实例关着的时候，require_comfyui 内部会先让 xgy_guard 探活 + 自动开机，再校验在线
    require_comfyui()
    if tag is None:
        tag = "img_%d" % int(time.time())
    save_dir = save_dir or DEFAULT_SAVE_DIR
    req_w = int(spec["size_default"][0] if width is None else width)
    req_h = int(spec["size_default"][1] if height is None else height)
    gw, gh = C.native_canvas(req_w, req_h, model)
    out_w, out_h = (req_w, req_h) if spec.get("native_mp") else (gw, gh)
    if (gw, gh) != (out_w, out_h):
        print("[gen] %s 原生档 %dx%d（目标 %dx%d）" % (spec["label"], gw, gh, out_w, out_h), flush=True)

    wf_path = resolve_wf("scene", model)  # model=None → 任务默认模型（qwen21 → img-qwen21-process.json）
    # 批量文件名 = fxai_filename_index(随机基数) + 循环序号(0..N-1)，连续可推算，用来逐张取回。
    base_index = _seed_rand()
    params = {
        # fxai_prompt 是加载器的「通用提示词」(节点149)：单图就是它本身；批量作兜底词(替换模式下用不到)。
        "fxai_prompt": prompts[0],
        "fxai_imageinput": _role_ref(role),
        "fxai_width": gw,
        "fxai_height": gh,
        "fxai_outputdir": comfy_subdir,
        # 服务端固定文件序号（配合「启用文件名覆盖」实现同名覆盖）；
        # 本地文件名由 tag 控制，服务端序号只需唯一，用随机值即可让并发任务各自落到不同名。
        "fxai_filename_index": base_index,
        "fxai_seed": _seed_rand(),
    }
    if _is_batch:
        # 批量：把提示词数组交给 FxAiPromptList，循环 0..N-1 逐条生成。
        import json as _json
        params["fxai_prompt_list"] = _json.dumps(prompts, ensure_ascii=False)
        params["fxai_start_index"] = 0
        params["fxai_end_index"] = len(prompts) - 1

    url = submit_workflow(wf_path, params, tag="img:" + tag, kind="scene", timeout=timeout)

    if not _is_batch:
        dst = os.path.join(save_dir, tag + ".png")
        _download(url, dst)
        if not png_ok(dst):
            raise RuntimeError("下载完成但 PNG 不完整(无 IEND)，疑似半张图：%s" % dst)
        _fit_target(dst, out_w, out_h, gw, gh)
        print("[%s] DONE -> %s (%d bytes)" % (tag, dst, os.path.getsize(dst)), flush=True)
        return dst

    # 批量取回：单个 url 令牌只指向最后一张（save_result 按 prompt_id 覆盖）；
    # 按「基数+序号」逐张拼令牌下载，只取本批 N 张，不混入目录里别人的图。
    import json as _json
    left = url.split("|")[0] if "|" in url else "image/" + comfy_subdir
    saved = []
    for i in range(len(prompts)):
        fname = "%03d.png" % (base_index + i)
        token = "%s|%s" % (left, fname)
        dst = os.path.join(save_dir, "%s_%d.png" % (tag, i))
        try:
            _download(token, dst)
        except Exception as e:
            raise RuntimeError("批量第%d张下载失败(令牌=%s)：%s" % (i + 1, token, e))
        if not png_ok(dst):
            raise RuntimeError("批量第%d张 PNG 不完整(无 IEND)：%s" % (i + 1, dst))
        _fit_target(dst, out_w, out_h, gw, gh)
        saved.append(dst)
        print("[%s] DONE[%d/%d] -> %s (%d bytes)" % (tag, i + 1, len(prompts), dst, os.path.getsize(dst)), flush=True)
    return saved


# =====================================================================
# 3.6) 批量返修：只重生成指定的某几张，覆盖原文件（2026-12-21）
# ---------------------------------------------------------------------
# 与 generate_image 的批量模式共用同一套工作流（循环节点 156 的「指定序号」）：
#   · prompts 传**完整**列表（加载器按真实索引取行，指定 2,5,6 取第 2/5/6 条词）
#   · scenes  传 1 基序号（如 "2,5,6"），转成 0 基索引交给「指定序号」
#   · 循环只跑指定轮数，index 输出真实索引 → 服务端存「序号基数 + 真实索引」
#   · 下载时按真实索引取回，存成 tag_<真实索引>.png，**覆盖原批量同名文件**
# 不动 generate_image：这里独立实现，老调用零影响。
# =====================================================================
def _parse_scenes_1base(scenes, total=None):
    """1 基场景号（逗号/顿号/空格/范围）→ 0 基索引列表，保留填写顺序、去重、越界校验。"""
    if scenes is None:
        raise ValueError("返修未指定序号：scenes 填 1 基序号，如 2,5,6")
    if isinstance(scenes, (list, tuple, set)):
        raw = list(scenes)
    else:
        raw = []
        for chunk in str(scenes).replace("，", ",").replace("、", ",").replace(" ", ",").split(","):
            chunk = chunk.strip()
            if not chunk:
                continue
            if "-" in chunk:
                a, b = chunk.split("-", 1)
                try:
                    raw.extend(range(int(a), int(b) + 1))
                except ValueError:
                    continue
            else:
                try:
                    raw.append(int(chunk))
                except ValueError:
                    continue
    out, seen = [], set()
    for n in raw:
        n = int(n)
        if n < 1 or n in seen:
            continue
        if total is not None and n > int(total):
            raise ValueError("返修序号 %d 超出提示词总数 %d" % (n, int(total)))
        seen.add(n)
        out.append(n - 1)   # 1 基 → 0 基
    if not out:
        raise ValueError("返修序号无效：填 1 基序号，如 2,5,6")
    return out


def rework_images(prompts, scenes, role="woman", width=None, height=None,
                  tag=None, comfy_subdir="skill_gen", save_dir=None,
                  timeout=1800, model=None, allow_no_outfit=False,
                  outfit_in_ref=False):
    """批量生图后只返修指定序号的几张，覆盖原 tag_<序号>.png。

    prompts : 完整提示词列表（原批量那份，改动处换成新词；加载器按真实索引取行）
    scenes  : 1 基序号，逗号串或列表，如 "2,5,6" / [2,5,6]（第 2/5/6 张）
    其余参数与 generate_image 批量模式一致。
    返回：被返修的本地路径列表（按指定序号顺序），失败抛 RuntimeError。
    """
    spec = image_model_spec(model)
    if not isinstance(prompts, (list, tuple)) or not prompts:
        raise ValueError("返修需要完整提示词列表（不能是单条字符串）")
    prompts = [str(p).strip() for p in prompts]
    if any(not p for p in prompts):
        raise ValueError("提示词列表不能含空串")
    idxs = _parse_scenes_1base(scenes, total=len(prompts))   # 0 基真实索引

    # 逐条质检（与 generate_image 批量同口径，完整列表每条都要过门）
    _ref_count = 0
    if role and str(role) not in ("woman", "man", "both"):
        _ref_count = len([x for x in str(role).split(",") if x.strip()])
    elif role == "both":
        _ref_count = 2
    for _idx, _p in enumerate(prompts):
        _where = "第%d条" % (_idx + 1)
        check_outfit(_p, role, allow_no_outfit, outfit_in_ref=outfit_in_ref)
        _image_gate(_p, outfit_in_ref=outfit_in_ref, ref_count=_ref_count,
                    model_label=spec["label"])
        check_image_refs(_p, role, model=model)
        _pq = check_prompt_quality(_p, model=spec["model"], role=role,
                                   ref_count=_ref_count, outfit_in_ref=outfit_in_ref)
        if _pq["verdict"] == "FAIL":
            raise ValueError("[%s] 质检未通过：%s" % (_where, IPS.format_failure(_pq)))

    prefer_local()
    require_comfyui()
    if tag is None:
        tag = "img_%d" % int(time.time())
    save_dir = save_dir or DEFAULT_SAVE_DIR
    req_w = int(spec["size_default"][0] if width is None else width)
    req_h = int(spec["size_default"][1] if height is None else height)
    gw, gh = C.native_canvas(req_w, req_h, model)
    out_w, out_h = (req_w, req_h) if spec.get("native_mp") else (gw, gh)
    wf_path = resolve_wf("scene", model)

    # 序号基数：本次提交与下载共用同一个值，服务端存「基数 + 真实索引」
    base_index = _seed_rand()
    import json as _json
    params = {
        "fxai_prompt": prompts[0],
        "fxai_imageinput": _role_ref(role),
        "fxai_width": gw,
        "fxai_height": gh,
        "fxai_outputdir": comfy_subdir,
        "fxai_filename_index": base_index,
        "fxai_seed": _seed_rand(),
        "fxai_prompt_list": _json.dumps(prompts, ensure_ascii=False),
        "fxai_start_index": 0,
        "fxai_end_index": len(prompts) - 1,
        # 指定序号（1 基逗号串）——核心：只跑指定几轮，index 输出真实索引
        "fxai_指定序号": ",".join(str(i + 1) for i in idxs),
    }
    url = submit_workflow(wf_path, params, tag="img:rework:" + tag, kind="scene", timeout=timeout)

    # 只取回指定几张，按真实索引拼服务端文件名，覆盖本地 tag_<真实索引>.png
    left = url.split("|")[0] if "|" in url else "image/" + comfy_subdir
    saved = []
    for idx in idxs:
        fname = "%03d.png" % (base_index + idx)
        token = "%s|%s" % (left, fname)
        dst = os.path.join(save_dir, "%s_%d.png" % (tag, idx))
        try:
            _download(token, dst)
        except Exception as e:
            raise RuntimeError("返修第%d张下载失败(令牌=%s)：%s" % (idx + 1, token, e))
        if not png_ok(dst):
            raise RuntimeError("返修第%d张 PNG 不完整(无 IEND)：%s" % (idx + 1, dst))
        _fit_target(dst, out_w, out_h, gw, gh)
        saved.append(dst)
        print("[rework] DONE[第%d张] -> %s (%d bytes，覆盖原文件)"
              % (idx + 1, dst, os.path.getsize(dst)), flush=True)
    return saved


# =====================================================================
# 4) CLI 入口：python image_gen.py "提示词" --role woman --w 1280 --h 720 --tag xxx
# =====================================================================
def main():
    import argparse
    import json
    ap = argparse.ArgumentParser(description="本地 ComfyUI 中文提示词生图（经 fxai-workflow/comfy_client）")
    ap.add_argument("prompt", nargs="?", help="中文提示词（单图）")
    ap.add_argument("--prompt-list", default=None,
                    help="批量提示词：JSON 数组字符串(如 '[\"场景A\",\"场景B\"]') 或 .json 文件路径；与位置提示词二选一")
    ap.add_argument("--scene", "--scenes", dest="scenes", default=None,
                    help="批量返修：只重生成指定序号(1基逗号串，如 2,5,6)，覆盖原 tag_序号.png；"
                         "配合 --prompt-list 传完整提示词列表")
    ap.add_argument("--role", default="woman", help="woman/man/both/空(无角色参考)")
    ap.add_argument("--w", type=int, default=None, help="宽度；缺省用该模型默认画布")
    ap.add_argument("--h", type=int, default=None, help="高度；缺省用该模型默认画布")
    ap.add_argument("--tag", default=None, help="输出文件名(无扩展名)")
    ap.add_argument("--subdir", default="skill_gen", help="ComfyUI 输出子目录")
    ap.add_argument("--save-dir", default=None, help="本地成品落点(默认当前工作目录；返修时填原批次目录以覆盖)")
    ap.add_argument("--model", default=None, help="图片模型 slug：qwen21(千问2.1，默认) / h3(MiniMax H3)")
    ap.add_argument("--spec", action="store_true", help="只打印该模型规范(JSON)：尺寸/标签格式/默认画布，不生图")
    ap.add_argument("--prompt-spec", action="store_true", help="只打印该模型的提示词生成规范(JSON)，不生图")
    ap.add_argument("--check-prompt", action="store_true", help="只对提示词做质检(按模型规范)，不生图")
    ap.add_argument("--no-outfit", action="store_true",
                    help="允许人物图无穿搭描述（默认缺穿搭会报错）")
    a = ap.parse_args()
    if a.spec:
        print(json.dumps(image_model_spec(a.model), ensure_ascii=False, indent=2))
        return
    if a.prompt_spec:
        print(json.dumps(prompt_spec(a.model), ensure_ascii=False, indent=2))
        return
    role = a.role if a.role else None
    if a.check_prompt:
        if not a.prompt:
            ap.error("缺少提示词 prompt")
        rep = check_prompt_quality(a.prompt, a.model, role=role)
        print(json.dumps(rep, ensure_ascii=False, indent=2))
        sys.exit(0 if rep["verdict"] == "PASS" else 1)
    # 批量优先：--prompt-list 接 JSON 数组字符串或 .json 文件路径；与位置提示词二选一
    prompt_arg = a.prompt
    if a.prompt_list:
        pl = a.prompt_list.strip()
        if pl.endswith(".json") and os.path.isfile(pl):
            prompt_arg = json.load(open(pl, encoding="utf-8"))
        else:
            try:
                prompt_arg = json.loads(pl)
            except Exception as e:
                ap.error("--prompt-list 不是合法 JSON 数组：%s" % e)
        if not isinstance(prompt_arg, (list, tuple)):
            ap.error("--prompt-list 必须是 JSON 数组")
    if not prompt_arg:
        ap.error("缺少提示词 prompt（或用 --prompt-list 传批量数组）")
    # 返修模式：--scene 指定序号，必须配 --prompt-list 传完整列表
    if a.scenes:
        if not isinstance(prompt_arg, (list, tuple)):
            ap.error("--scene 返修需配合 --prompt-list 传完整提示词列表")
        out = rework_images(prompt_arg, a.scenes, role=role, width=a.w, height=a.h,
                            tag=a.tag, comfy_subdir=a.subdir, save_dir=a.save_dir,
                            model=a.model, allow_no_outfit=a.no_outfit)
    else:
        out = generate_image(prompt_arg, role=role, width=a.w, height=a.h,
                             tag=a.tag, comfy_subdir=a.subdir, model=a.model,
                             allow_no_outfit=a.no_outfit)
    if isinstance(out, (list, tuple)):
        for p in out:
            print("OUTPUT:", p)
    else:
        print("OUTPUT:", out)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
