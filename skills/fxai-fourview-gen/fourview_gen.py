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
import time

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
                  num=0, model=None, allow_no_outfit=False, verify=None, max_try=2):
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
   为什么基准取提示词：参考图只锁五官，发型/头饰由本次提示词定制——
   《云上清欢》实测参考图是齐肩短发，提示词要求"长发以素银簪半束"，
   四视图前两格照抄了参考图的齐肩短发、后两格才画长发，四格不是同一造型。

🔴 subdir（项目资产目录，2026-11-14 固化）：默认 None → 由 comfy_client.resolve_asset_subdir()
   解析。规则：在短剧/MV 项目目录内工作时，自动落到该项目 project_def.json 的 server_subdir
   （角色四视图、场景图全部放同一个项目目录）；公用目录（charview/views/…）不允许在项目内使用，
   传了也会被改写成项目目录。不在任何项目目录内 → 退回 charview（一次性试验）。
   落点始终是 <subdir>/<num>.png，与上传、引用同名对齐。

⚠️ `ref` 参数格式：`ref` 是【服务端相对路径】`<子目录>/<文件名>`（如 `avatar/000.png`），直接喂给节点147「图片列表」由服务端按 rel 读取；格式与取值判据见 `fxai-standard/references/10-资源引用路径规范.md`。自有形象直接写 `avatar/000.png` / `avatar/001.png`（即 `C.REF_WOMAN`/`C.REF_MAN`）。

⚠️ 提示词只管「内容」，技术性构图由节点内置（分栏/白底/8k 等）：
  · 三/四视图只需写【发型 + 妆容 + 服装】这类穿搭内容；
  · 「完整全身人物/头身比例/站姿/镜头/白底/8k」等由自定义节点默认写好，提示词里省掉；
  · 仅当本次生图确实需要强调（如要半身、要特定镜头）时，才在提示词里额外补。
  · 工作流里的提示词与节点输出（170 提示词 / 147 图片列表 / 205、210 生成器）保持原样。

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
    # 有参考图 → 注入节点147「图片列表」喂人脸特征节点；没参考图 → 传空图列表，走纯提示词支路。
    image_input = ref if ref else ""
    do_verify = bool(ref) if verify is None else bool(verify)
    tries = max(1, int(max_try))

    last_rep = None
    for attempt in range(1, tries + 1):
        params = {
            "fxai_prompt": prompt,  # 170 正向提示词（三/四视图主生成节点）
            "fxai_imageinput": image_input,  # 147 图片列表：四视图=参考图，三视图=空
            "fxai_outputdir": subdir,  # 节点117 目录
            "fxai_filename_index": int(num),  # 节点117 文件名序号（配合已固化的「启用文件名覆盖=True」=同名覆盖）
            "fxai_seed": _seed_rand(),
        }
        url = submit_workflow(wf_path, params, tag="charview%d:%s" % (views, tag),
                              kind=("charview4" if views == 4 else "charview3"), timeout=timeout)
        dst = os.path.join(OUT_DIR, tag + ".png")
        _download(url, dst)
        if not do_verify:
            print("[charview%d] DONE ->" % views, dst)
            return dst, url_to_rel(url)
        last_rep = charview_qc.audit(dst, prompt, ref_rel=ref, panels=views)
        print(charview_qc.report_text(last_rep))
        if last_rep["ok"]:
            print("[charview%d] DONE ->" % views, dst)
            return dst, url_to_rel(url)
        if attempt < tries:
            print("[charview%d] 头部与提示词不一致，换 seed 重出（第 %d/%d 次）"
                  % (views, attempt + 1, tries), flush=True)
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
