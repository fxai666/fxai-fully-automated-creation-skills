# -*- coding: utf-8 -*-
# =====================================================================
# fxai-fourview-gen —— 角色视图（四视图/三视图）生成（独立技能，跨项目通用）
# 用法：其它技能/脚本把自己的技能目录加入 sys.path 后
#       from fourview_gen import gen_char_view, gen_threeview
# 依赖共享客户端：fxai-workflow/comfy_client.py（提交/下载/校验全流程）。
# 规则：有参考人物图（自有角色 000/001）→ 四视图；无参考人物 → 三视图；默认四视图。
# =====================================================================
import os
import sys
import re
import time
import hashlib
import tempfile
import uuid

# 共享 ComfyUI 客户端（与 fxai-* 技能同级的公共目录 fxai-workflow/）
_WF = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "fxai-workflow")
if _WF not in sys.path:
    sys.path.insert(0, _WF)
import comfy_client as C

# 复用客户端常量与函数
WF_FOURVIEW = C.WF_FOURVIEW
WF_THREEVIEW = C.WF_THREEVIEW
REF_WOMAN = C.REF_WOMAN
REF_MAN = C.REF_MAN
OUT_DIR = C.OUT_DIR
submit_workflow = C.submit_workflow
require_comfyui = C.require_comfyui
resolve_wf = C.resolve_wf
_seed_rand = C._seed_rand
check_outfit = C.check_outfit
_download = C._download
url_to_rel = C.url_to_rel

# 出图后头部质检（格数/发长档/发色/头饰；带参考图才启用）
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import charview_qc


class CharViewQCError(RuntimeError):
    """角色视图连续多次未过头部质检（发型与提示词不符 / 各格不一致）。"""


class CharViewContentGateError(RuntimeError):
    """过检图与返回给下游的服务端文件不是同一份内容。"""


class CharViewMakeupGateError(RuntimeError):
    """提交前门禁：主提示词有妆容描述但未传给锚脸特写节点210，禁止提交。"""


# 🔴 锚脸特写「妆容＋饰品」抽取（2026-12-25 用户定稿）：主提示词的妆容与头部饰品
#    一并经 fxai_face_prompt 追加到节点210 系统默认之后。实测只补妆容时耳环会回退
#    参考头像的珍珠耳坠；补上饰品段后银色弯月耳坠即可贴上，且妆感仍柔和。
#    严禁抽上身/领口/服装段（会把特写构图拉远、头部变小）。
_MAKEUP_KW = ("妆", "唇", "口红", "眼线", "眼影", "眉", "腮红", "粉底", "睫毛")
_ACCESSORY_KW = ("耳坠", "耳环", "耳钉", "发梳", "发夹", "发饰", "头饰", "头冠", "光环",
                 "帽", "簪", "饰针", "羽饰", "颈饰", "项链", "吊坠", "银珠", "宝石")
_OUTFIT_KW = ("身穿", "裙", "袖", "腰封", "披肩", "领口", "束腰", "开衩", "曳地",
              "裤", "靴", "袜", "腿穿", "脚穿", "贴合", "衣", "装")
_HEAD_KW = ("发", "刘海", "辫", "帽", "头饰", "头冠", "光环", "耳坠", "耳环", "耳钉",
            "发梳", "发夹", "簪") + _MAKEUP_KW


def extract_makeup(prompt):
    """从主提示词抽出妆容/唇色短语（保留旧接口，供单独取妆容用）。"""
    if not prompt:
        return ""
    picked = []
    for seg in re.split(r"[；;]", prompt):
        for piece in re.split(r"[，、,:;：]", seg):
            p = piece.strip(" 。")
            if p and any(kw in p for kw in _MAKEUP_KW) and p not in picked:
                picked.append(p)
    return ("妆容：" + "、".join(picked) + "。") if picked else ""


def extract_head(prompt):
    """从主提示词按原分句只抽出「头部造型」段（发型/发饰/帽子/头饰/耳饰/妆容）。

    按原文顺序输出、原句照抄，不夹带否定、约束句或图片引用标记，不抽上身/领口/服装段；
    <image1>/<image2> 的引用关系统一写在节点系统默认 POSITIVE_WITH_AVATAR 里。
    """
    if not prompt:
        return ""
    picked = []
    for seg in re.split(r"[；;。\n]", prompt):
        s = seg.strip(" ；;。\n")
        if s and s not in picked and any(kw in s for kw in _HEAD_KW):
            picked.append(s)
    return ("头部造型与妆容：" + "；".join(picked) + "。") if picked else ""


def extract_face_extra(prompt):
    """🔴 锚脸特写追加词（2026-12-25 定稿）：妆容短语 + 头部饰品分句。

    妆容按短语抽出（与 extract_makeup 一致），饰品按原分句照抄（发饰/帽子/帽饰/
    耳饰/颈饰），严禁抽上身/领口/服装段；不写 <image1>/<image2> 引用标记，
    引用关系统一由节点系统默认 POSITIVE_WITH_AVATAR 表达。
    """
    makeup = extract_makeup(prompt)
    accs = []
    if prompt:
        for seg in re.split(r"[；;。\n]", prompt):
            s = seg.strip(" ；;。\n")
            if (s and s not in accs and any(kw in s for kw in _ACCESSORY_KW)
                    and not any(kw in s for kw in _OUTFIT_KW)):
                accs.append(s)
    acc = ("饰品：" + "；".join(accs) + "。") if accs else ""
    return (makeup + acc).strip()


def _face_prompt_wired(wf_path):
    """工作流里锚脸特写节点210 的「提示词」是否接了 fxai_face_prompt 占位符。"""
    import json
    try:
        with open(wf_path, encoding="utf-8") as f:
            wf = json.load(f)
    except Exception:
        return False
    for node in wf.values():
        if isinstance(node, dict) and node.get("class_type") == "FxAiQwenFaceFeature":
            val = node.get("inputs", {}).get("提示词", "")
            if isinstance(val, str) and "fxai_face_prompt" in val:
                return True
    return False


def _makeup_gate(prompt, ref, face_extra, wf_path):
    """🔴 提交前门禁：带参考头像且主提示词有妆容/饰品描述时，必须传给锚脸节点210。

    两道检查：① 追加词非空；② 工作流节点210 已接 fxai_face_prompt。缺一即拒绝提交。
    """
    need = extract_face_extra(prompt)
    if not ref or not need:
        return
    if not (face_extra or "").strip():
        raise CharViewMakeupGateError(
            "主提示词含妆容/饰品描述（%s），但未传给锚脸特写节点210（fxai_face_prompt 为空），禁止提交。"
            "请检查 extract_face_extra()，或显式传 face_prompt='妆容：...；饰品：...'。"
            % need)
    if not _face_prompt_wired(wf_path):
        raise CharViewMakeupGateError(
            "主提示词含妆容/饰品描述，但工作流 %s 的节点210「提示词」未接 fxai_face_prompt，禁止提交。"
            % os.path.basename(wf_path))


LAST_ARTIFACT = {}


def _md5(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def rel_token(rel):
    """相对路径 -> 下载令牌 image/<子目录>|<文件名>。"""
    r = str(rel).replace("\\", "/")
    if "|" in r or r.startswith("image/"):
        return r
    parts = r.split("/", 1)
    return "image/" + parts[0] + "|" + parts[1] if len(parts) == 2 else "image|" + r


def bind_server_image(local_png, rel, max_reupload=1):
    """把过检本地图绑定到 rel 指向的服务端文件，返回 (服务端副本路径, md5, 是否重传)。

    判据：服务端文件 md5 == 过检本地图 md5。不等则覆盖上传后复核；仍不等抛错。
    """
    parts = rel.replace("\\", "/").split("/")
    fname = parts[-1]
    subdir = "/".join(parts[:-1])
    want = _md5(local_png)
    tmp = os.path.join(tempfile.gettempdir(),
                       "fxai_charview_bind_%s.png" % uuid.uuid4().hex)
    reuploaded = False
    for attempt in range(max(0, int(max_reupload)) + 1):
        C._download(rel_token(rel), tmp, timeout=600)
        got = _md5(tmp)
        if got == want:
            return tmp, got, reuploaded
        if attempt < max_reupload:
            C.upload_image(local_png, subdir=subdir, filename=fname, overwrite=True)
            reuploaded = True
    raise CharViewContentGateError(
        "服务端 %s 的内容与过检图不一致（本地 md5=%s，服务端 md5=%s）。"
        "覆盖上传后复核仍未一致，禁止把该路径交给下游。"
        % (rel, want, got))


def _dump_qc(tag, rep):
    """质检未过时把逐格实测值与判定理由留档，便于复盘（落缓存目录，与产物同址）。"""
    import json
    path = os.path.join(OUT_DIR, tag + "_qc.json")
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(rep, f, ensure_ascii=False, indent=2)
    except Exception:
        return "(报告写入失败)"
    return path


def gen_char_view(prompt, ref=REF_WOMAN, views=None, tag=None, subdir=None, timeout=600,
                  num=0, model=None, allow_no_outfit=False, verify=None, max_try=2,
                  visual_audit=None, require_visual_audit=False, face_prompt=None, seed=None):
    """生成角色视图（默认四视图）。
- 一律出四视图：views=None → 4。有 ref → 把参考头像注进人脸特征节点锚脸；无 ref → 纯按提示词生成。
- 尺寸由工作流内置（输出长边随宽高比浮动，实读为准），本函数不覆盖宽高。
- prompt 直接写入主生成节点的「正向提示词」，不做追加/改写。

🔴 **出图后头部质检（带参考图时自动触发，2026-12-12 固化）**：
   verify=None → 有 ref 即启用；verify=False 显式关闭。
   判定内容（`charview_qc.audit`，基准是本次提示词，不是参考图）：
     ① 格数是否为 4（1 特写 + 3 全身）；② 各格发长档位跨度（按头宽归一化，
        正面短发 vs 背面长发这类"前半身照抄参考图、后面几格另画一套"必被抓）；
     ③ 各格发色是否同色、是否偏离参考图基线；④ 提示词点名的头饰是否一格都没画。
   未过则换 seed 重出，最多 max_try 次；仍不过抛 CharViewQCError（附逐格实测值）。
   需复现某次结果时传 `seed=整数` 固定随机种子（默认 None＝每次随机）。
   为什么基准取提示词：参考图只锁五官，发型/头饰由本次提示词定制——
   《云上清欢》实测参考图是齐肩短发，提示词要求"长发以素银簪半束"，
   四视图前两格照抄了参考图的齐肩短发、后两格才画长发，四格不是同一造型。

🔴 subdir（项目资产目录，2026-11-14 固化）：默认 None → 由 comfy_client.resolve_asset_subdir()
   解析。规则：在短剧/MV 项目目录内工作时，自动落到该项目 project_def.json 的 server_subdir
   （角色四视图、场景图全部放同一个项目目录）；公用目录（charview/views/…）不允许在项目内使用，
   传了也会被改写成项目目录。不在任何项目目录内 → 退回 charview（一次性试验）。
   落点始终是 <subdir>/<num>.png，与上传、引用同名对齐。

⚠️ `ref` 参数格式：`ref` 是【服务端相对路径】`<子目录>/<文件名>`（如 `avatar/000.png`），直接喂给节点147「图片列表」由服务端按 rel 读取；格式与取值判据见 `fxai-standard/scripts/load_std_spec.py 10`。自有形象直接写 `avatar/000.png` / `avatar/001.png`（即 `C.REF_WOMAN`/`C.REF_MAN`）。

⚠️ 提示词只管「内容」，技术性构图由节点内置（分栏/白底/8k 等）：
  · 三/四视图只需写【发型 + 妆容 + 服装】这类穿搭内容；
  · 「完整全身人物/头身比例/站姿/镜头/白底/8k」等由自定义节点默认写好，提示词里省掉；
  · 仅当本次生图确实需要强调（如要半身、要特定镜头）时，才在提示词里额外补。
  · 🔴 **妆容＋饰品单独传给锚脸特写节点（2026-12-25 用户定稿）**：主提示词的妆容/唇色短语
    与头部饰品段（发饰/帽子/帽饰/耳饰/颈饰）由 `extract_face_extra(prompt)` 自动抽出，
    经 `fxai_face_prompt` 追加到节点210 系统默认之后；主提示词本身不改。
    只补妆容时耳环会回退参考头像的珍珠耳坠，补上饰品段后银色弯月耳坠才稳定贴上。
    严禁抽上身/领口/服装段；追加词不写 <image1>/<image2> 引用标记，引用关系统一由节点系统默认表达。
    要手工指定追加词可传 `face_prompt="妆容：...；饰品：..."`；无妆容/饰品描述时自动传空串。
    🔴 提交前门禁（`_makeup_gate`）：有参考图且主提示词含妆容/饰品描述，但追加词为空
    或节点210 未接 `fxai_face_prompt` 时，直接抛 `CharViewMakeupGateError` 拒绝提交。

返回 (本地png路径, ComfyUI相对路径)。
输出目录由 subdir 决定：项目目录内 = 本项目 server_subdir；项目外 = charview。
"""
    subdir = C.resolve_asset_subdir(subdir)
    require_comfyui()
    # ref 非空＝直接引用角色底图（000/001 裸肩头像），必写穿搭+发型；三视图 ref="" 时自动免检
    check_outfit(prompt, ref, allow_no_outfit)
    # 四视图：有 ref → 参考头像喂 210 人脸特征节点锚脸；无 ref → 传空图列表，纯按提示词出。两种都是四视图。
    views = 4 if views is None else views
    if views != 4:
        raise ValueError("一律出四视图：gen_char_view(prompt, ref=..., views=4) 或 gen_char_view(prompt, views=4)")
    tag = tag or ("charview_%d" % int(time.time()))
    _task = "charview4" if views == 4 else "charview3"
    wf_path = resolve_wf(_task, model)  # model=None → 该任务默认模型（qwen21）
    # 妆容＋饰品追加词：显式 face_prompt 优先；否则从主提示词自动抽妆容与头部饰品传给节点210
    face_extra = face_prompt if face_prompt is not None else extract_face_extra(prompt)
    # 🔴 提交前门禁：有妆容/饰品描述却没传到锚脸特写节点210 → 直接拒绝提交
    _makeup_gate(prompt, ref, face_extra, wf_path)
    # 有参考图 → 注入节点147「图片列表」喂人脸特征节点；没参考图 → 传空图列表，走纯提示词支路。
    image_input = ref if ref else ""
    do_verify = bool(ref) if verify is None else bool(verify)
    tries = max(1, int(max_try))

    last_rep = None
    for attempt in range(1, tries + 1):
        params = {
            "fxai_prompt": prompt,  # 170 正向提示词（三/四视图主生成节点）
            "fxai_face_prompt": face_extra,  # 210 锚脸特写节点追加提示词（追加到系统默认之后）
            "fxai_imageinput": image_input,  # 147 图片列表：四视图=参考图，三视图=空
            "fxai_outputdir": subdir,  # 节点117 目录
            "fxai_filename_index": int(num),  # 节点117 文件名序号（配合已固化的「启用文件名覆盖=True」=同名覆盖）
            "fxai_seed": int(seed) if seed is not None else _seed_rand(),
        }
        url = submit_workflow(wf_path, params, tag="charview%d:%s" % (views, tag),
                              kind=("charview4" if views == 4 else "charview3"), timeout=timeout)
        rel = url_to_rel(url)
        dst = os.path.join(OUT_DIR, tag + ".png")
        _download(url, dst)
        if do_verify:
            last_rep = charview_qc.audit(dst, prompt, ref_rel=ref, panels=views,
                                         visual_audit=visual_audit,
                                         require_visual_audit=require_visual_audit)
            print(charview_qc.report_text(last_rep))
            if not last_rep["ok"]:
                if attempt < tries:
                    print("[charview%d] 成图与提示词不一致，换 seed 重出（第 %d/%d 次）"
                          % (views, attempt + 1, tries), flush=True)
                continue
        server_copy, server_md5, reuploaded = bind_server_image(dst, rel)
        if do_verify:
            last_rep = charview_qc.audit(server_copy, prompt, ref_rel=ref, panels=views,
                                         visual_audit=visual_audit,
                                         require_visual_audit=require_visual_audit)
            if not last_rep["ok"]:
                if attempt < tries:
                    print("[charview%d] 服务端成图与提示词不一致，换 seed 重出（第 %d/%d 次）"
                          % (views, attempt + 1, tries), flush=True)
                continue
            print(charview_qc.report_text(last_rep))
        LAST_ARTIFACT.clear()
        LAST_ARTIFACT.update({
            "rel": rel, "md5": server_md5, "local": dst,
            "prompt_md5": hashlib.md5(prompt.encode("utf-8")).hexdigest(),
            "qc_ok": bool(do_verify), "reuploaded": reuploaded,
        })
        print("[charview%d] DONE -> %s（服务端 %s，md5=%s%s）"
              % (views, dst, rel, server_md5[:12], "，已覆盖上传" if reuploaded else ""),
              flush=True)
        if os.path.isfile(server_copy):
            os.remove(server_copy)
        return dst, rel
    raise CharViewQCError(
        "角色视图连续 %d 次未过头部质检（报告：%s）：\n%s\n  处理：核对提示词里的发型/头饰描述与参考图基线，"
        "或显式传 verify=False 跳过（须在交付说明写明）。"
        % (tries, _dump_qc(tag, last_rep), charview_qc.report_text(last_rep)))


def gen_threeview(prompt, w=1080, h=1920, tag=None, ref="", subdir="views", timeout=600):
    """显式生成三视图（默认不提供参考图 → 纯设定生成）。尺寸由工作流固定，w/h 忽略。
    若确实需要以某张图作基底，可显式传 ref='avatar/xxx.png'。"""
    return gen_char_view(prompt, ref=ref, views=3, tag=tag or ("threeview_%d" % int(time.time())),
                         subdir=subdir, timeout=timeout)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    print("fxai-fourview-gen 已加载；gen_char_view / gen_threeview 可用。")
