#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""角色替换任务链 · 提示词全局标准格式门禁。

唯一事实源 = fxai-h3-video-prompt/h3_format_gate.py（六段 SEG_ORDER / 中英别名 / 人读版渲染）。
本脚本只做两件事，不另立格式规则：

  校验（默认）：项目提示词文件符合 H3 六段式全局标准——
    - 六段齐全（中英段名归一化，缺段即拒）
    - 无未替换的 【】 占位符
    - 按文件索引适配器的「逻辑名」读取（内部引用走 文件索引.json 配置）
    - 人读版 markdown（### 段名 + ```text 块）与裸六段（段名: 正文）都认

  落骨架（--emit）：用公共 render_six_segment_md() 按全局标准版式落一份可填提示词，
    保证「生成的提示词」从第一行就是跨管理器一致的标准格式。

用法：
  python swap_prompt_gate.py <项目> [逻辑名]          校验，退出码 0=通过 1=违规 2=项目/文件错误
  python swap_prompt_gate.py --emit <项目> [逻辑名]   落标准骨架（已存在则不覆盖）

逻辑名默认「提示词.md」。
"""
import os
import sys
import re
import importlib.util as _util

HERE = os.path.dirname(os.path.abspath(__file__))
SKILLS_ROOT = os.path.dirname(os.path.dirname(HERE))          # .../skills
LOGICAL_DEFAULT = "提示词.md"


def _load(name, path):
    s = _util.spec_from_file_location(name, path)
    m = _util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


def _fi():
    """文件索引适配器：逻辑名 -> 物理路径（内部引用统一走 文件索引.json）。"""
    d = SKILLS_ROOT
    for _ in range(6):
        c = os.path.join(d, "fxai-standard", "scripts", "file_index.py")
        if os.path.isfile(c):
            return _load("fi_gate", c)
        d = os.path.dirname(d)
    raise RuntimeError("未找到 file_index.py")


def _h3():
    sys.path.insert(0, os.path.join(SKILLS_ROOT, "fxai-h3-video-prompt"))
    import h3_format_gate as H3
    return H3


def _sections(text, H3):
    """把提示词归一成 {中文段名: 正文}，兼容 markdown 人读版与裸六段。"""
    secs, cur, buf = {}, None, []
    in_block = False
    for line in text.splitlines():
        s = line.strip()
        # markdown 段标题：### 主体定义 / ### subject_definitions
        hm = re.match(r"^###\s+(.+?)\s*$", s)
        # 裸六段：subject_definitions:  /  主体定义:
        bm = re.match(r"^([^:\s]+)\s*[:：]\s*(.*)$", s)
        if s.startswith("```"):
            in_block = not in_block
            continue
        key = None
        if hm:
            key = H3.SEG_ALIAS.get(hm.group(1), hm.group(1))
        elif bm and not in_block:
            cand = H3.SEG_ALIAS.get(bm.group(1), bm.group(1))
            if cand in H3.SEG_ORDER:
                key = cand
        if key in H3.SEG_ORDER:
            if cur and cur not in secs:
                secs[cur] = "\n".join(buf).strip()
            cur, buf = key, ([bm.group(2)] if (bm and not hm) else [])
            continue
        if cur is not None:
            buf.append(line)
    if cur and cur not in secs:
        secs[cur] = "\n".join(buf).strip()
    return secs


def _audit_audio_tag(secs, H3):
    """摘要任务标签须匹配延续分析的音频用途，口径同全局 h3_format_gate._audit_cross_section：
      fully_copy            -> [reference generation + audio reuse]
      reference / partial…  -> [reference generation + audio reference]
    通则：一条音频行都没有时本检查跳过（无音频的换脸任务不受约束）。"""
    ret = secs.get("延续分析", "")
    summary = secs.get("摘要", "")
    if not ret or not summary:
        return []
    kind = None
    for ln in ret.splitlines():
        m = re.match(r"^\s*<Audio\s+\d+>\s*:\s*(fully_copy|reference|partially_copy|weak_reference)\b", ln)
        if m:
            kind = m.group(1)
            break
    if kind is None:
        return []
    need = "audio reuse" if kind == "fully_copy" else "audio reference"
    tag = re.match(r"^\s*\[([^\]]*)\]", summary)
    tag_text = tag.group(1) if tag else ""
    if need not in tag_text:
        return ["摘要任务标签漏了 `%s`：延续分析音频用途=%s，摘要须写成 `[reference generation + %s]`，当前标签=%s"
                % (need, kind, need, tag_text or "无")]
    return []


def _bare(segs):
    return "\n\n".join(en + ":\n" + body for en, body in segs)


# 模式 → 六段骨架正文。新增/细分模式只在此表加一行，不改流程、不写说明。
_SPEAK = _bare([
    ("subject_definitions", "<Subject 1> 是 <Video 1> 中的人物。\n<Video 1> 是目标视频编辑的源视频。\n<Audio 1> 是 <Video 1> 的同步音轨，在目标视频中被复用。"),
    ("summary", "[reference generation + audio reuse] 目标视频展示 <Subject 1> 在 <Video 1> 中面向镜头说话，唇形逐字跟随 <Audio 1>。<Audio 1> 作为原声音频。"),
    ("retention_analysis", "<Subject 1> (appears in [Shot 1]): fully_copy\n<Audio 1>: fully_copy"),
    ("detailed_description", "[Shot 1] <Subject 1> 面向镜头持续说话，唇形从第一帧到最后一个音全程逐字跟随 <Audio 1> 的波形开合。"),
    ("overall_soundscape", "<Audio 1> 原声。"),
    ("non_diegetic_music", "无"),
])

_SWAP = _bare([
    ("subject_definitions", "<Subject 1> 是 <Picture 1> 中的人物，脸、发型、发色、肤色、体型、服装与配饰全部来自 <Picture 1>。\n<Subject 2> 是 <Video 1> 这个参考视频片段中的场景，包括场景位置、背景、构图、光照方向、透视与环境陈设。\n<Subject 3> 是 <Video 1> 这个参考视频片段中主角的表演，包括逐帧的姿态、动作节奏、手腿动作、面部表情、头部转动、视线和口型。\n<Video 1> 是参考视频的片段，作为本次视频编辑的源视频与时间结构来源。\n<Audio 1> 是 <Video 1> 的同步音轨，作为 <Subject 1> (S1) 的音色参考，并在目标视频中完整复用。"),
    ("summary", "[video editing + audio reuse] 目标视频是 <Video 1> 的编辑版本。把 <Video 1> 中唯一的主角替换成 <Picture 1> 里的人物 <Subject 1>。<Picture 1> 作为人物外观参考，<Video 1> 作为场景、表演与镜头结构的来源，<Audio 1> 作为原声音频。保持参考人物的脸、头发和服装；跟随源视频表演的姿态、视线、表情和动作；保留场景、其他人物和原始音频时序。"),
    ("retention_analysis", "<Subject 1> (appears in [Shot 1]): fully_preserved - 保留参考人物的脸、头发、服装、肤色与配饰。\n<Subject 2> (appears in [Shot 1]): fully_preserved - 保留原场景、背景、构图、光照与透视。\n<Subject 3> (appears in [Shot 1]): fully_preserved - 保留原主角的姿态、动作、表情、视线与口型。\n<Video 1> (cut and pacing structure): fully_preserved - 保留原片的镜头运动、镜头时长与剪辑节奏。\n<Audio 1>: fully_copy - <Audio 1> 作为目标视频的完整最终音轨 1:1 复用。"),
    ("detailed_description", "目标视频为写实风格，自然光，保留源片的色彩平衡、景深与画质质感。\n[Shot 1] 从第一帧到最后一帧，<Subject 1> (S1) 完全取代原片中的人物，处在相同的屏幕坐标、大小、纵深和朝向。保持参考人物的脸、头发和服装：面部身份、比例、发型、皮肤外观、服装设计、颜色、面料和配饰，全部与 <Picture 1> 一致。跟随 <Subject 3> 的姿态、视线、表情和动作，在时间节奏、手势、落脚位置、运动轨迹和口型上保持一致。保留 <Subject 2> 的场景几何、背景物体、其他人物、光照与色彩平衡，保留 <Video 1> 的镜头运动与镜头时长。当人物侧身、行走、旋转或被部分遮挡时，保持同一身份、同一服装和解剖上的连贯性。\n不要从 <Video 1> 借用原人物的身份、脸、头发或服装。不要出现原人物的脸、不要人脸混合、不要第二个人物、不要人物重复、不要新增物体、不要参考图背景、不要灰色或单色背景、不要文字叠加、不要突然切换镜头、不要闪烁、不要手部扭曲、不要多余肢体、不要服装变化、不要循环或跳帧。"),
    ("overall_soundscape", "来自 <Audio 1> 的复制环境声音与对白贯穿全程，不新增任何音效。"),
    ("non_diegetic_music", "无"),
])

_MODE_BODY = {
    "口播唇形同步": _SPEAK,
    "默认角色替换": _SWAP,
    "只换脸": _SWAP,
    "主体替换": _SWAP,
    "全场景替换": _SWAP,
}


def _skeleton(H3, mode=None):
    mode = mode if mode in _MODE_BODY else "默认角色替换"
    return H3.render_six_segment_md(
        _MODE_BODY[mode], "提示词 · %s（标准六段骨架）" % mode,
        "按全局 H3 六段式标准格式落盘；逐段替换为本次实际提示词真值，保持版式不变。",
        shots=[(1, "本镜", "起止秒")],
        params=[("格式事实源", "fxai-h3-video-prompt/h3_format_gate.py"),
                ("门禁", "fxai-face-edit/scripts/swap_prompt_gate.py"),
                ("模式", mode)])


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    emit = "--emit" in argv
    if emit:
        argv.remove("--emit")
    mode = None
    if "--mode" in argv:
        i = argv.index("--mode")
        mode = argv[i + 1] if i + 1 < len(argv) else None
        del argv[i:i + 2]
    if not argv:
        print("用法：swap_prompt_gate.py [--emit] <项目> [逻辑名] [--mode <模式>]", file=sys.stderr)
        return 2
    project = argv[0]
    logical = argv[1] if len(argv) > 1 else LOGICAL_DEFAULT
    if not os.path.isdir(project):
        print("[提示词门禁] 项目目录不存在：%s" % project, file=sys.stderr)
        return 2
    try:
        fi, H3 = _fi(), _h3()
    except Exception as e:
        print("[提示词门禁] 公共件加载失败：%s" % e, file=sys.stderr)
        return 2

    p = fi.path(project, logical, writing=True) if emit else fi.path(project, logical)
    if emit:
        if os.path.isfile(p):
            print("[提示词门禁] 骨架已存在，未覆盖：%s" % p)
            return 0
        parent = os.path.dirname(p)
        if parent and not os.path.isdir(parent):
            os.makedirs(parent, exist_ok=True)
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            f.write(_skeleton(H3, mode))
        print("[提示词门禁] 已按模式 %s 落骨架：%s" % (mode or "默认角色替换", p))
        return 0

    if not os.path.isfile(p):
        print("[提示词门禁] 缺提示词文件（逻辑名 %s）：%s" % (logical, p), file=sys.stderr)
        return 2
    with open(p, encoding="utf-8") as f:
        text = f.read()
    if not text.strip():
        print("[提示词门禁] 提示词文件为空：%s" % p, file=sys.stderr)
        return 1
    if "【" in text or "】" in text:
        print("[提示词门禁] 含未替换的【】占位符：%s" % p, file=sys.stderr)
        return 1
    secs = _sections(text, H3)
    missing = [k for k in H3.SEG_ORDER if not secs.get(k, "").strip()]
    if missing:
        print("[提示词门禁] 缺六段式标准段或段体为空：%s" % "、".join(missing), file=sys.stderr)
        print("  段名取全局事实源 SEG_ORDER，中英别名均可（subject_definitions=主体定义 …）", file=sys.stderr)
        return 1
    tag_bad = _audit_audio_tag(secs, H3)
    if tag_bad:
        for b in tag_bad:
            print("[提示词门禁] %s" % b, file=sys.stderr)
        return 1
    # 2026-12-23：结构校验到此为止；语义判断统一交给模型复核（规范全文 + 提示词）
    _h3_scripts = os.path.join(SKILLS_ROOT, "fxai-h3-video-prompt", "scripts")
    if _h3_scripts not in sys.path:
        sys.path.insert(0, _h3_scripts)
    import model_review_gate as MRG
    rc = MRG.require_model_review(project, "swap_prompt", inputs=[p])
    if rc:
        return rc
    print("[提示词门禁] 通过：六段齐全（%s）、无【】占位符、摘要音频标签与用途一致、模型复核通过"
          % "→".join(H3.SEG_ORDER))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
