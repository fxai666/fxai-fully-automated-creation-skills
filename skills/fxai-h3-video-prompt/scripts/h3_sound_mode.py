# -*- coding: utf-8 -*-
"""H3 转换公共声音模式契约（通过签名 sound_mode 收口三模式分流）。

2026-12-26 用户定：声音三模式不散落在各产线各自判断，统一由 H3 转换签名
`sound_mode` 传入并在转换内部选择不同方式。

真源复用 `fxai-ad-visual-design/scripts/ad_visual_chain.py` 的
SOUND_MODES / SOUND_MODE_ALIASES / normalize_sound_mode / resolve_sound_mode，
本模块只做「模式 → 台词行 / 配音镜头 / 门禁参数」的转换分流，不另立模式定义。
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILLS = os.path.dirname(os.path.dirname(HERE))
_VIS = os.path.join(SKILLS, "fxai-ad-visual-design", "scripts")
if _VIS not in sys.path:
    sys.path.insert(0, _VIS)

import ad_visual_chain as _AVC  # noqa: E402

SOUND_MODES = _AVC.SOUND_MODES
SOUND_MODE_ALIASES = _AVC.SOUND_MODE_ALIASES
normalize_sound_mode = _AVC.normalize_sound_mode
resolve_sound_mode = _AVC.resolve_sound_mode

VO_SHOT_MARKERS = ("配音镜头", "背景镜头", "画外隐藏镜头", "画面外隐藏镜头")
VO_SHOT_LABEL = "配音镜头（画外隐藏镜头）"


def resolve(project, sound_mode=None):
    """签名显式传入优先；未传时按项目制作.json / 配音时间码.json 解析。"""
    if sound_mode:
        mode = normalize_sound_mode(sound_mode)
        if not mode:
            raise ValueError("未知 sound_mode：%r（只认 %s）" % (sound_mode, "/".join(SOUND_MODES)))
        return mode
    mode = resolve_sound_mode(project)
    return mode or "内置解说"


def mode_spec(sound_mode=None, project=None):
    """把声音模式编译成 H3 转换所需的全部开关（唯一出口）。"""
    mode = resolve(project, sound_mode)
    return {
        "mode": mode,
        "with_vo_shot": mode == "内置解说",
        "with_d_tag": mode != "外置配音",
        "vo_shot_label": VO_SHOT_LABEL if mode == "内置解说" else "",
        "voice_line_style": "说" if mode in ("内置台词", "内置解说") else "",
        "gate_kwargs": {"require_offscreen_shot": mode == "内置解说"},
    }


def voice_line(sound_mode, subject_n, speaker_id, text, timestamp=None):
    """按模式生成台词行；外置配音返回空串（旁白不进六段式）。"""
    spec = mode_spec(sound_mode)
    if not spec["with_d_tag"]:
        return ""
    if timestamp:
        head = "At %02d:%02d.%03d, " % (
            int(timestamp) // 60, int(timestamp) % 60,
            int(round((timestamp - int(timestamp)) * 1000)))
    else:
        head = "At MM:SS.mmm, "
    return "%s<Subject %d> (%s) %s：<d>[Chinese]%s</d>。" % (
        head, int(subject_n), speaker_id, spec["voice_line_style"], text)


def vo_shot_line(sound_mode, subject_token):
    """按模式生成 [Shot 2] 配音镜头行；仅内置解说产出。"""
    spec = mode_spec(sound_mode)
    if not spec["with_vo_shot"]:
        return ""
    return "[Shot 2] %s，%s 在画面外。" % (spec["vo_shot_label"], subject_token)


def gate_kwargs(sound_mode=None, project=None):
    return mode_spec(sound_mode, project)["gate_kwargs"]
