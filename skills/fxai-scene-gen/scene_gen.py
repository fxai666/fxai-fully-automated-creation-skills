# -*- coding: utf-8 -*-
# =====================================================================
# fxai-scene-gen —— 场景图生成（独立技能，跨项目通用）
# 用法：其它技能/脚本把自己的技能目录加入 sys.path 后
# from scene_gen import gen_scene_image
# 依赖共享客户端：fxai-workflow/comfy_client.py。
# 两种模式（抽象出来，供各项目复用）：
# · 无主角场景（role=None）：不注入角色参考图，主角由多参考阶段注入，群演 / NPC / 其他角色允许 —— MV multiref 用；
# · 含主角（role="woman"/"man"）：把主角直接放进场景 —— single/multi MV、短剧用。
# =====================================================================
import os
import sys
import time
import json

# 共享 ComfyUI 客户端（与 fxai-* 技能同级的公共目录 fxai-workflow/）
_WF = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "fxai-workflow")
if _WF not in sys.path:
 sys.path.insert(0, _WF)
import comfy_client as C

WF_IMG = C.WF_IMG
REF_WOMAN = C.REF_WOMAN
REF_MAN = C.REF_MAN
OUT_DIR = C.OUT_DIR
submit_workflow = C.submit_workflow
require_comfyui = C.require_comfyui
resolve_wf = C.resolve_wf
_role_ref = C._role_ref
check_outfit = C.check_outfit
_seed_rand = C._seed_rand

# 图片设计供料层：生图前正面描述门禁（判据唯一真相在 fxai-image-design）
_IG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "fxai-image-design", "scripts")
if _IG not in sys.path:
 sys.path.insert(0, _IG)
from image_gate import gate as _image_gate
_download = C._download
url_to_rel = C.url_to_rel


def gen_scene_image(prompt, role="woman", w=1080, h=1920, tag=None, subdir=None,
 timeout=3600, num=None, model=None, force=False, allow_no_outfit=False,
 outfit_in_ref=False):
 """生成场景图（可把人物直接放进场景）。

 模式（抽象出来，供各项目复用）：
 · 无主角场景 → role=None：不注入角色参考图，主角由多参考参考图在视频生成阶段注入；
 场景图只承载环境与群演 / NPC / 其他角色（路人/顾客/宾客等生活气息元素允许）。
 · 含主角 → role="woman"/"man"（或自有参考图相对路径）：把主角直接画进场景
 （single/multi MV、短剧用）。

 - num：写入服务端的固定文件序号（配合「启用文件名覆盖」实现同名覆盖）。
 逐张生成时传该张的序号（0 起）；None 表示沿用工作流默认（递增命名）。
 - prompt 直接写入「正向提示词」，完全按传入内容生成，**不追加任何后缀**。
 - 内容怎么描述看需要：场景图比视图更需要「完整描述」——场景、氛围、光线、
 人物在做什么与穿搭等；但「是否全身入画」等技术性构图不必每次都写，除非本次确实需要。
 - role 控制角色参考图（woman→000 / man→001 / 自定义相对路径 / None→无主角场景，不注入角色参考；群演属画面内容，不走角色参考）。
 - w/h 为规范尺寸（竖屏 1080×1920 / 1440×1920，横屏宽高交换）；缩放/对齐/裁剪由工作流内部完成。
 - timeout 默认 3600：ComfyUI 队列拥堵时（同一台机还有别人的任务）一张图可能要等十几分钟，
 600s 会误判超时。force=True 才重画已有同名图。
 - subdir（项目资产目录，2026-11-14 固化）默认 None → 由 comfy_client.resolve_asset_subdir() 解析：
 项目目录内工作时自动落本项目 server_subdir（场景图与角色图同一个项目目录）；公用目录
 （mv_scene 等）在项目内会被改写成项目目录，防止被别的项目覆盖；项目外退回 mv_scene。
 """
 subdir = C.resolve_asset_subdir(subdir)
 require_comfyui()
 spec = C.image_model_spec(model)  # 按模型 slug 取规范（qwen21 / h3）
 check_outfit(prompt, role, allow_no_outfit, outfit_in_ref=outfit_in_ref)  # 裸肩底图必写穿搭+发型；outfit_in_ref=True(参考图含穿搭)放行；role=None 免检
 # 多图身份门：role 为逗号分隔的多张参考图时按张数校验引用标签指图锚定
 _ref_count = 0
 if role and str(role) not in ("woman", "man", "both"):
     _ref_count = len([x for x in str(role).split(",") if x.strip()])
 elif role == "both":
     _ref_count = 2
 _image_gate(prompt, outfit_in_ref=outfit_in_ref, ref_count=_ref_count,
             model_label=spec["label"])  # 负面门+穿搭继承门+多图身份门
 C.check_image_refs(prompt, role, model=model)  # 传 N 张参考图必须有 N 个引用标签
 import image_prompt_spec as _IPS
 _pq = _IPS.check_prompt_quality(prompt, model=model, role=role, ref_count=_ref_count,
                                 outfit_in_ref=outfit_in_ref)
 if _pq["verdict"] != "PASS":
     print("[scene] ⚠ 提示词质检(%s)：%s" % (_pq["verdict"], _pq["summary"]), flush=True)
 tag = tag or ("scene_%d" % int(time.time()))
 cached = os.path.join(OUT_DIR, tag + ".png")
 if not force and os.path.isfile(cached) and os.path.getsize(cached) > 1024:
  print("[scene] 复用已有场景图：%s" % cached, flush=True)
  return cached, _rel_of(cached, subdir, num)
 wf_path = resolve_wf("scene", model) # model=None → 该任务默认模型（qwen21）
 params = {
  "fxai_prompt": prompt,
  "fxai_imageinput": _role_ref(role),
  "fxai_width": int(w),
  "fxai_height": int(h),
  "fxai_outputdir": subdir,
  "fxai_filename_index": int(num) if num is not None else 0,
  "fxai_seed": _seed_rand(),
 }
 url = submit_workflow(wf_path, params, tag="scene:" + tag, kind="scene", timeout=timeout)
 dst = os.path.join(OUT_DIR, tag + ".png")
 _download(url, dst)
 print("[scene] DONE ->", dst)
 return dst, url_to_rel(url)


def _rel_of(dst, subdir, num):
 """复用缓存时的服务端相对路径（节点按 fxai_filename_index 固定命名，复用它才不会错绑）。"""
 n = ("%03d" % int(num)) if num is not None else "000"
 return "%s/%s.png" % (subdir, n)


def gen_scene_batch(items, w=1080, h=1920, subdir=None, timeout=3600,
                    model=None, allow_no_outfit=False, outfit_in_ref=False,
                    gen_all=False):
    """批量出图——一次提交让千问循环工作流生成多张场景/道具图（升级后的底座能力）。

    底座（fxai-workflow/img-qwen21-process.json，2026-12-19 升级）：
    FxAiPromptList 吃 fxai_prompt_list（JSON 数组）→ FxAiStartEndIndex + ForLoop
    逐条取词 → QwenImage21Edit 生成 → FxAiImageSaveV1 按
    fxai_filename_index + 循环序号 落 <subdir>/<NNN>.png。一次 /prompt 出 N 张，
    省掉 N-1 次排队/模型重载，比逐张 gen_scene_image 快得多。

    参数 items：有序 list[dict]，每项描述一张图：
      - prompt : 该图正向提示词（必填；已含 embed 道具等拼接）
      - tag    : 本地缓存文件名（不含 .png），生图后落 OUT_DIR/<tag>.png
      - num    : 服务端固定文件序号（0 起，三位补零落盘）
      - force  : True=忽略本地同名缓存强制重画（可选，默认 False）
      - role   : 该图的角色参考（可选，默认 None=无主角场景；
                 "woman"/"man"/自定义相对路径）。⚠️ 当前底座一次提交的
                 fxai_imageinput 是全局单值，同一批内 role 必须一致；
                 不一致的图请分组多批调用（gen_scene.py / resolve_prop_rels 已按 role 分组）。

    返回：与 items 等长、同序的 list[(本地png路径, 服务端相对路径)]；
    复用缓存的项同样返回 (本地已有png, subdir/NNN.png)，与单张函数契约一致。

    门禁与单张 gen_scene_image 完全一致：逐条过 check_outfit / 图片设计门 /
    参考图引用标签 / 提示词质检——任一条不合法在提交前就抛错，不会带病批量出图。
    """
    if not items:
        return []
    subdir = C.resolve_asset_subdir(subdir)
    require_comfyui()
    spec = C.image_model_spec(model)
    model_label = spec["label"]

    # 服务端循环落盘 = fxai_filename_index + 循环序号（连续递增），所以 items 的 num
    # 必须连续且与列表顺序一一对应；否则新图会落到错误序号、与缓存图串位。
    nums = [int(it.get("num", 0)) for it in items]
    if nums != list(range(nums[0], nums[0] + len(nums))):
        raise ValueError("gen_scene_batch 的 num 必须连续且与 items 顺序一致，收到：%s" % nums)

    # ① 逐条门禁（任一条不合法在提交前就抛错，不带病批量出图）
    for it in items:
        prompt = it["prompt"]
        role = it.get("role")
        check_outfit(prompt, role, allow_no_outfit, outfit_in_ref=outfit_in_ref)
        _ref_count = 0
        if role and str(role) not in ("woman", "man", "both"):
            _ref_count = len([x for x in str(role).split(",") if x.strip()])
        elif role == "both":
            _ref_count = 2
        _image_gate(prompt, outfit_in_ref=outfit_in_ref, ref_count=_ref_count,
                    model_label=model_label)
        C.check_image_refs(prompt, role, model=model)
        import image_prompt_spec as _IPS
        _pq = _IPS.check_prompt_quality(prompt, model=model, role=role, ref_count=_ref_count,
                                       outfit_in_ref=outfit_in_ref)
        if _pq["verdict"] != "PASS":
            print("[scene-batch] ⚠ 提示词质检(%s)：%s" % (_pq["verdict"], _pq["summary"]), flush=True)

    # role 必须批内一致（底座单次提交的 fxai_imageinput 是全局单值）
    roles = {str(it.get("role")) for it in items}
    if len(roles) > 1:
        raise ValueError("gen_scene_batch 同一批内 role 必须一致，收到：%s（请按 role 分组多次调用）"
                         % sorted(roles))
    role = items[0].get("role")

    # ② 缓存语义（整批原子）：全部命中且未强制 → 零提交全复用；否则整批一次性全生成。
    #   「逐张挑子集」在连续落盘模型下会让新图序号与缓存图串位，故批量只认整批复用。
    force = bool(gen_all or any(bool(it.get("force", False)) for it in items))
    if not force:
        cached_paths = [os.path.join(OUT_DIR, (it.get("tag") or "scene_%d" % i) + ".png")
                        for i, it in enumerate(items)]
        if all(os.path.isfile(p) and os.path.getsize(p) > 1024 for p in cached_paths):
            print("[scene-batch] 全部命中本地缓存，跳过提交（%d 张）" % len(items), flush=True)
            return [(p, _rel_of(p, subdir, n)) for p, n in zip(cached_paths, nums)]

    # ③ 一次提交：提示词数组 + 起始序号（循环内序号由 FxAiMathInt=filename_index+loop_index 递增）
    wf_path = resolve_wf("scene", model)
    first_num = nums[0]
    params = {
        "fxai_prompt": "",  # 替换模式：通用词被本行顶掉；每条提示词自带完整描述
        "fxai_prompt_list": json.dumps([it["prompt"] for it in items], ensure_ascii=False),
        "fxai_imageinput": _role_ref(role),
        "fxai_width": int(w),
        "fxai_height": int(h),
        "fxai_outputdir": subdir,
        "fxai_filename_index": int(first_num),
        "fxai_start_index": 0,      # 从第 0 条提示词开始
        "fxai_end_index": -1,       # -1=跑完全部提示词
        "fxai_seed": _seed_rand(),
    }
    print("[scene-batch] 一次提交 %d 张（subdir=%s，序号 %d..%d）"
          % (len(items), subdir, first_num, nums[-1]), flush=True)
    submit_workflow(wf_path, params, tag="scene-batch", kind="scene", timeout=timeout)

    # ④ 按序号逐张下载（服务端循环里每张已独立落 subdir/<NNN>.png）
    results = []
    for idx, it in enumerate(items):
        num = nums[idx]
        token = "image/%s|%03d.png" % (subdir, num)
        tag = it.get("tag") or ("scene_%d" % num)
        dst = os.path.join(OUT_DIR, tag + ".png")
        _download(token, dst)
        results.append((dst, url_to_rel(token)))
        print("[scene-batch] DONE %d/%d -> %s" % (idx + 1, len(items), dst), flush=True)
    return results


if __name__ == "__main__":
 sys.stdout.reconfigure(encoding="utf-8", errors="replace")
 print("fxai-scene-gen 已加载；gen_scene_image 可用（role=None=无主角场景，role='woman'/'man'=含主角）。")
