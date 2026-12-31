#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""剧情MV全链路产物文件名的唯一真相源：所有落盘文件名在此固化成常量。

规则（内置，业务程序一律 import 本模块统一取文件名）：
- 文本 / 配置锚点文件名是固定常量，值与磁盘现有文件一致（向后兼容）。
- 视频文件名 = 基名 + 分辨率后缀，由 video_name() 按项目出片尺寸生成；
  后缀统一从 制作.json.video_size 读取：横屏默认 1280x768、竖屏默认 768x1280。
  max_edge 只是封顶，真实出片尺寸以 制作.json 为准。
- 逻辑名（键）与物理名（值）分离：逻辑名给业务代码用，物理名经 file_index 适配器落盘。

用法：
    from file_names import N
    N.REQUIRE           # -> "需求.md"（逻辑名常量）
    N.video_name("母版", proj)   # -> "母版_1280x768.mp4"（从项目实测尺寸生成）
    python file_names.py [项目]  # CLI：打印全部固化文件名
"""
import importlib.util
import json
import os

_SKILLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_np = os.path.join(_SKILLS, "fxai-standard", "scripts", "video_chain_naming.py")
_s = importlib.util.spec_from_file_location("video_chain_naming", _np)
NAMING = importlib.util.module_from_spec(_s)
_s.loader.exec_module(NAMING)

INDEX_NAME = "文件索引.json"
CHAIN_NAME = "任务链.json"
MAKING_NAME = "制作.json"
PROJECT_DEF = "project_def.json"

# 理解需求环节（同步自 fxai-understand-needs/needs.py）
REQUIRE = "需求.md"
CONFIG_SNAPSHOT = "全局配置快照.json"
UNDERSTAND = "需求理解.md"
CONFIRM = "需求确认.json"
DIALOG = "对话记录.md"

# 立项 / 音乐 / 总纲 / 文本产物
SONG = "歌曲.md"
LYRICS_AXIS = "歌词时间轴.json"
MUSIC = "音乐.wav"
SUBTITLE = "字幕.ass"
BLUEPRINT = "总纲.md"
STORYLINE = "故事线.md"
SCENE_MATERIAL = "场景素材.md"
SCENE_PLAN = "场景编排表.md"
STORYBOARD = "分镜剧本.md"
PERF_CARD = "表演设计卡.md"
SHOT_LIST = "镜号表.md"
PROP_LIST = "道具清单.md"
SCENE_LIST = "场景清单.md"
SCENE_PROMPT = "场景提示词.md"
SCENE_QC = "场景验收表.md"
SCENE_FIX = "场景修复记录.md"
SIX_PANEL_PROMPT = "六段式提示词.md"
CAMERA_PROMPT = "运镜提示词.md"

# 配置锚点（非文本、不进索引）
AUDIO_REVIEW = "音频审核确认.json"
COVER_JSON = "封面.json"
REPORT_LOG = "上报记录.json"

# 视频基名（后缀规则统一由 fxai-standard/scripts/video_chain_naming.py 登记）
VIDEO_BASE_ORIGINAL = NAMING.VIDEO_BASE_ORIGINAL
VIDEO_BASE_MASTER = NAMING.VIDEO_BASE_MASTER
VIDEO_BASE_SCORED = NAMING.VIDEO_BASE_SCORED
VIDEO_BASE_FINAL = NAMING.VIDEO_BASE_FINAL
VIDEO_BASE_SUBBED = NAMING.VIDEO_BASE_SUBBED

# 图片 / 音频产物（目录内，保持原名）
CHAR_IMAGE_1 = "图片/人物1.png"
SCENE_IMAGE_1 = "图片/场景1.png"

DEFAULT_LANDSCAPE = (1280, 768)
DEFAULT_PORTRAIT = (768, 1280)

ALL_TEXT = [
    REQUIRE, UNDERSTAND, SONG, BLUEPRINT, STORYLINE, SCENE_MATERIAL,
    SCENE_PLAN, STORYBOARD, PERF_CARD, SHOT_LIST, PROP_LIST, SCENE_LIST,
    SCENE_PROMPT, SCENE_QC, SCENE_FIX, SIX_PANEL_PROMPT, CAMERA_PROMPT,
]
ALL_ANCHOR_JSON = [
    INDEX_NAME, CHAIN_NAME, MAKING_NAME, PROJECT_DEF, CONFIG_SNAPSHOT, CONFIRM,
    LYRICS_AXIS, AUDIO_REVIEW, COVER_JSON, REPORT_LOG,
]
ALL_MEDIA = [MUSIC, SUBTITLE, CHAR_IMAGE_1, SCENE_IMAGE_1]


def _live_size(project):
    """取项目视频出片尺寸：优先 制作.json.video_size / render.size。"""
    for rel in (MAKING_NAME,):
        p = os.path.join(project or "", rel)
        if not os.path.isfile(p):
            continue
        try:
            with open(p, encoding="utf-8") as f:
                d = json.load(f)
        except (OSError, ValueError):
            continue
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


def default_size(orientation="landscape", defaults=None):
    """按方向给默认出片尺寸；defaults=(横屏, 竖屏) 可由产线覆盖。"""
    landscape, portrait = defaults or (DEFAULT_LANDSCAPE, DEFAULT_PORTRAIT)
    if str(orientation).strip() in ("竖屏", "portrait", "vertical"):
        return portrait
    return landscape


def video_name_by_size(base, w, h):
    """按实测宽高拼视频文件名：规则取公共命名登记处。"""
    key = NAMING.VIDEO_BASE_PATTERNS.get(base)
    if not key:
        raise KeyError("未登记的视频基名：%s" % base)
    return NAMING.name(key, w, h)


def video_name(base, project="", orientation="landscape", defaults=None):
    """从项目实测尺寸生成视频文件名；无实测则用方向的默认尺寸。"""
    size = _live_size(project) or default_size(orientation, defaults)
    return video_name_by_size(base, size[0], size[1])


def res_tag(project="", orientation="landscape", defaults=None):
    """返回项目实测分辨率标签 WxH，供分段/封面等复用。"""
    size = _live_size(project) or default_size(orientation, defaults)
    return "%dx%d" % (size[0], size[1])


def all_video_names(project="", orientation="landscape"):
    return [video_name(b, project, orientation) for b in
            (VIDEO_BASE_MASTER, VIDEO_BASE_SCORED, VIDEO_BASE_FINAL, VIDEO_BASE_SUBBED)]


def main():
    project = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("-") else ""
    orientation = "portrait" if "--portrait" in sys.argv else "landscape"
    print("[文件名固化] 唯一真相源：fxai-common/file_names.py")
    print("[文件名固化] 文本产物 (%d)：%s" % (len(ALL_TEXT), "、".join(ALL_TEXT)))
    print("[文件名固化] 配置锚点 (%d)：%s" % (len(ALL_ANCHOR_JSON), "、".join(ALL_ANCHOR_JSON)))
    print("[文件名固化] 媒体产物 (%d)：%s" % (len(ALL_MEDIA), "、".join(ALL_MEDIA)))
    print("[文件名固化] 视频产物（%s，实测标签 %s）：" % (orientation, res_tag(project, orientation)))
    for n in all_video_names(project, orientation):
        print("    " + n)
    return 0


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
