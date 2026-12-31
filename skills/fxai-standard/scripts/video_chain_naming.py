#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""全视频任务链命名规范唯一登记入口（唯一真相源）。

所有任务链共用本模块登记的规则与拼名函数：
- 任务节点与固定产物名见 COMMON；
- 带分辨率后缀的媒体产物名见 PATTERNS，业务脚本一律调用本模块函数生成，
  不再在各技能里硬编码 `成片_%dx%d.mp4` / `封面_%dx%d.png` 等字符串；
- 以后调整命名规则，只需改 PATTERNS 一处，所有消费方同步生效。

用法：
    import video_chain_naming as NAMING
    NAMING.final_video(960, 512)              # -> "成片_960x512.mp4"
    NAMING.original_video(960, 512)           # -> "原版_960x512.mp4"
    NAMING.master_video(960, 512)             # -> "母版_960x512.mp4"
    NAMING.cover_image(1920, 1080)            # -> "横版_1920x1080.png"
    NAMING.cover_image(1080, 1440)            # -> "竖版_1080x1440.png"
    NAMING.resolve("final_video", project)    # 按项目实测尺寸拼名
"""
import io
import json
import os
import re

# === 命名规则唯一登记处 ===
# 占位符：{w} 宽、{h} 高、{fps} 帧率、{suffix} 版本后缀、{name} 项目/版本名
PATTERNS = {
    "original_video": "原版_{w}x{h}.mp4",
    "master_video": "母版_{w}x{h}.mp4",
    "scored_video": "配乐_{w}x{h}.mp4",
    "final_video": "成片_{w}x{h}.mp4",
    "final_video_plain": "成片_{w}x{h}_普通版.mp4",
    "final_video_final": "成片_最终_{w}x{h}.mp4",
    "final_video_compliance": "成片_{w}x{h}_{fps}fps_上线版.mp4",
    "final_video_suffix": "成片_{w}x{h}_{suffix}.mp4",
    "final_video_xgy": "成片_{w}x{h}_仙宫云.mp4",
    # 封面（2026-12-31 用户口径：封面文件不加「封面_」前缀，直接 横版_/竖版_ + 分辨率）
    "cover_horiz": "横版_{w}x{h}.png",
    "cover_horiz_suffix": "横版_{w}x{h}_{suffix}.png",
    "cover_vert": "竖版_{w}x{h}.png",
    "cover_vert_suffix": "竖版_{w}x{h}_{suffix}.png",
    # 旧封面 pattern 仅留兼容（不再被 cover_image() 使用）
    "cover_image": "封面_{w}x{h}.png",
    "cover_image_suffix": "封面_{w}x{h}_{suffix}.png",
    "cover_portrait": "封面_1080x1440.png",
}

# 视频基名（供各技能按基名拼名时复用）
VIDEO_BASE_ORIGINAL = "原版"
VIDEO_BASE_MASTER = "母版"
VIDEO_BASE_SCORED = "配乐"
VIDEO_BASE_FINAL = "成片"
VIDEO_BASE_SUBBED = "配乐_带字幕"
VIDEO_BASE_PATTERNS = {
    VIDEO_BASE_ORIGINAL: "original_video",
    VIDEO_BASE_MASTER: "master_video",
    VIDEO_BASE_SCORED: "scored_video",
    VIDEO_BASE_FINAL: "final_video",
}

COMMON = {
    "intent": {"id": "intent", "name": "理解需求", "artifact": "需求.md"},
    "init": {"id": "init", "name": "立项", "artifact": "制作.json"},
    "planning": {"id": "planning", "name": "广告策划", "artifact": "广告策划案.md"},
    "script": {"id": "script", "name": "口播脚本", "artifact": "口播稿.md"},
    "scene_design": {"id": "scene_design", "name": "场景设计", "artifact": "场景设计.md"},
    "storyboard": {"id": "storyboard", "name": "分镜设计", "artifact": "分镜表.md"},
    "h3_prompt": {
        "id": "h3_prompt",
        "name": "H3提示词转换",
        "artifact": "六段式提示词.md",
        "format": "H3六段式",
        "sections": ("主体定义", "摘要", "延续分析", "详细描述", "整体音效", "非叙事音乐"),
        "retention_template": "fxai-h3-video-prompt/h3_format_gate.py::retention_body",
        "wrapper": "fxai-h3-video-prompt/scripts/h3_pipeline_node.py::node",
        "exporter": "fxai-short-drama/export_shot_prompts.py::export_md",
        "relay": "fxai-common/relay_plan.py::plan_shots",
    },
    "material": {"id": "material", "name": "素材生成", "artifact": "图片/场景1.png"},
    "voice": {"id": "voice", "name": "配音节拍", "artifact": "配音时间码.json"},
    "visual": {"id": "visual", "name": "画面混排", "artifact": "时间线.json"},
    "package": {"id": "package", "name": "后期包装", "artifact": "品牌信息.json"},
    "assemble": {"id": "assemble", "name": "成片组装",
                 "artifact": PATTERNS["final_video"].format(w="<宽>", h="<高>"),
                 "pattern": "final_video"},
    "ad_visual": {"id": "ad_visual", "name": "广告视觉设计",
                  "artifact": PATTERNS["cover_image"].format(w="<宽>", h="<高>"),
                  "pattern": "cover_image"},
    "cleanup": {"id": "cleanup", "name": "收尾清理", "artifact": "_清理验收.json"},
    "deliver": {"id": "deliver", "name": "验收交付", "artifact": "交付清单.md"},
}

ALIASES = {
    "shot_design": "h3_prompt",
    "prompt": "h3_prompt",
    "scene": "scene_design",
    "cover": "ad_visual",
}

# 所有共用本命名规范的任务链（新增产线在此登记）
PIPELINES = (
    "fxai-ad-video", "fxai-story-mv", "fxai-short-drama", "fxai-dance-video",
    "fxai-singing-mv", "fxai-digital-human-video", "fxai-slide-video",
    "fxai-video-postprocess", "fxai-recording-postprocess", "fxai-ad-visual-design",
    "fxai-poster",
)


def standard_id(task_id):
    return ALIASES.get(task_id, task_id)


def standard(task_id):
    return COMMON.get(standard_id(task_id))


def pattern(key):
    """取登记的规则模板；未登记直接报错，避免业务侧自造命名。"""
    if key not in PATTERNS:
        raise KeyError("未登记的命名规则：%s" % key)
    return PATTERNS[key]


def name(key, w, h=None, **kw):
    """按登记规则拼名；w/h 可为 (w, h) 元组。"""
    if h is None and isinstance(w, (list, tuple)) and len(w) >= 2:
        w, h = w[0], w[1]
    fmt = pattern(key)
    vals = {"w": int(w), "h": int(h), "suffix": "", "name": "", "fps": 24}
    vals.update(kw)
    return fmt.format(**vals)


def final_video(w, h=None, suffix=""):
    if suffix:
        return name("final_video_suffix", w, h, suffix=suffix)
    return name("final_video", w, h)


def original_video(w, h=None):
    """AI 合并原版本地副本：原版_<宽>x<高>.mp4（全产线统一）。"""
    return name("original_video", w, h)


def master_video(w, h=None):
    return name("master_video", w, h)


def cover_image(w, h=None, suffix=""):
    """封面名按方向分发：w>=h → 横版_<宽>x<高>.png，w<h → 竖版_<宽>x<高>.png。
    （2026-12-31 用户口径：封面文件不再带「封面_」前缀。旧「封面_」pattern 仅留兼容。）"""
    if h is None and isinstance(w, (tuple, list)):
        w, h = w[0], w[1]
    key = "cover_vert" if int(h) > int(w) else "cover_horiz"
    if suffix:
        key += "_suffix"
    return name(key, w, h, suffix=suffix)


def cover_horiz(w, h=None, suffix=""):
    if h is None and isinstance(w, (tuple, list)):
        w, h = w[0], w[1]
    return name("cover_horiz_suffix" if suffix else "cover_horiz", w, h, suffix=suffix)


def cover_vert(w, h=None, suffix=""):
    if h is None and isinstance(w, (tuple, list)):
        w, h = w[0], w[1]
    return name("cover_vert_suffix" if suffix else "cover_vert", w, h, suffix=suffix)


def final_video_plain(w, h=None):
    return name("final_video_plain", w, h)


def final_video_final(w, h=None):
    return name("final_video_final", w, h)


def final_video_compliance(w, h=None, fps=24):
    return name("final_video_compliance", w, h, fps=int(fps))


def final_video_xgy(w, h=None):
    """仙宫云信息贴片成片：成片_<宽>x<高>_仙宫云.mp4（独立技能输出）。"""
    return name("final_video_xgy", w, h)


def project_size(project):
    """从项目 制作.json 读取出片尺寸 (w, h)；无登记返回 None。"""
    p = os.path.join(project or "", "制作.json")
    if not os.path.isfile(p):
        return None
    try:
        with io.open(p, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        return None
    for key in ("video_size", "size", "video"):
        v = d.get(key)
        if isinstance(v, (list, tuple)) and len(v) >= 2:
            try:
                return int(v[0]), int(v[1])
            except (TypeError, ValueError):
                pass
        if isinstance(v, dict):
            w, h = v.get("w") or v.get("width"), v.get("h") or v.get("height")
            if w and h:
                try:
                    return int(w), int(h)
                except (TypeError, ValueError):
                    pass
    r = d.get("render")
    if isinstance(r, dict):
        for key in ("size", "video_size"):
            v = r.get(key)
            if isinstance(v, (list, tuple)) and len(v) >= 2:
                try:
                    return int(v[0]), int(v[1])
                except (TypeError, ValueError):
                    pass
    return None


def resolve(key, project, size=None, **kw):
    """按项目登记尺寸（或显式 size）生成最终文件名。"""
    sz = size or project_size(project)
    if not sz:
        raise ValueError("项目未登记出片尺寸，无法按命名规范解析 %s" % key)
    return name(key, sz[0], sz[1], **kw)


def final_name_of(video_path, key="final_video"):
    """按实测分辨率与登记规则校验文件名是否合规，合规返回期望名，否则返回 ''。"""
    import subprocess
    try:
        out = subprocess.check_output(
            ["ffprobe", "-v", "error", "-select_streams", "v:0",
             "-show_entries", "stream=width,height", "-of", "json", video_path],
            text=True, encoding="utf-8", errors="replace")
        s = (json.loads(out).get("streams") or [{}])[0]
        w, h = int(s["width"]), int(s["height"])
    except Exception:
        return ""
    return name(key, w, h)


def is_final_video(video_path):
    """是否形如 成片_<实测宽>x<实测高>.mp4（精确匹配，杜绝自造名）。"""
    expect = final_name_of(video_path)
    return bool(expect) and os.path.basename(video_path) == expect


# 由登记模板派生正则，避免第二处硬编码
FINAL_RE = re.compile("^" + re.escape(PATTERNS["final_video"]).replace(
    re.escape("{w}"), r"(\d+)").replace(re.escape("{h}"), r"(\d+)") + "$")
