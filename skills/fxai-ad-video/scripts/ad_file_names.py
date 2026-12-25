#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""广告片全链路产物文件名的唯一真相源（广告专属，与剧情 MV 的 file_names.py 分离）。

与 fxai-common/file_names.py 同构、职责分离：剧情 MV 的歌曲/音乐/六段式等文件名归那边，
广告的立项单/策划案/口播稿/分镜提示词/时间线/品牌信息/成片等归本模块，互不越界（单一职责）。

规则（内置，广告业务程序一律 import 本模块统一取文件名）：
- 文本 / 配置锚点文件名是固定常量。
- 成片文件名 = 基名 + 分辨率后缀，由 video_name() 按项目实测尺寸生成；
  后缀统一从 制作.json.video_size 读取：横屏默认 1280x720、竖屏默认 720x1280。
- 逻辑名给业务代码用；经 file_index 适配器映射到物理名 NN_任务名_NN_逻辑名.md。

用法：
    import ad_file_names as N
    N.AD_PLANNING       # -> "广告策划案.md"
    N.video_name("成片", proj)  # -> "成片_1280x720.mp4"
    python ad_file_names.py [项目]  # CLI：打印全部固化文件名
"""
import json
import os

# === 配置锚点（非文本，不进索引）===
INDEX_NAME = "文件索引.json"
CHAIN_NAME = "任务链.json"
MAKING_NAME = "制作.json"
PROJECT_DEF = "project_def.json"

# === 理解需求环节（同步自 fxai-understand-needs/needs.py）===
REQUIRE = "需求.md"
CONFIG_SNAPSHOT = "全局配置快照.json"
UNDERSTAND = "需求理解.md"
CONFIRM = "需求确认.json"

# === 立项 / 策划 / 脚本 / 分镜 / 声音 / 后期 文本产物 ===
AD_BRIEF = "广告立项单.md"
AD_PLANNING = "广告策划案.md"
VOICE_SCRIPT = "口播稿.md"
SCENE_DESIGN = "场景设计.md"
STORYBOARD_TABLE = "分镜表.md"
STORYBOARD = "分镜提示词.md"
PERF_CARD = "表演设计卡.md"          # A 路线人物出镜表演供料（fxai-acting-design）
VOICE_TIMECODE = "配音时间码.json"   # 04 册配音时间码（声音环节产物）
TIMELINE = "时间线.json"             # 画面侧时间线（ad_assemble.py slots 输入）
BRAND_INFO = "品牌信息.json"
INFOCARD = "信息贴片.json"
COVER_JSON = "封面.json"
DELIVERY = "delivery.json"
DELIVERY_MD = "交付清单.md"
REPORT_LOG = "上报记录.json"

# === 视频基名（后缀由实测分辨率动态拼）===
VIDEO_BASE_VISUAL = "画面片"     # 画面混排输出的无声片
VIDEO_BASE_FINAL = "成片"
VIDEO_BASE_RAW = "主体"          # mix/attach 前的主体片

# === 图片 / 音频产物（目录内，保持原名）===
SCENE_IMAGE_1 = "图片/场景1.png"
CLIP_1 = "_clips/镜1.mp4"
VOICE_WAV = "_audio/口播.wav"
BGM = "_audio/背景音乐.mp3"

DEFAULT_LANDSCAPE = (1280, 720)
DEFAULT_PORTRAIT = (720, 1280)

# 纳入文件索引改名的文本创作文档（.md 且需按 NN_任务名_NN_ 物理改名）
ALL_TEXT = [
    AD_BRIEF, AD_PLANNING, SCENE_DESIGN, STORYBOARD_TABLE, STORYBOARD, PERF_CARD,
    DELIVERY_MD,
]
# 保留逻辑原名的配置 / 数据锚点（不进索引改名体系）
ALL_ANCHOR_JSON = [
    INDEX_NAME, CHAIN_NAME, MAKING_NAME, PROJECT_DEF, CONFIG_SNAPSHOT, CONFIRM,
    VOICE_TIMECODE, TIMELINE, BRAND_INFO, INFOCARD, COVER_JSON, DELIVERY, REPORT_LOG,
    VOICE_SCRIPT,   # 口播稿一句一行，下游按原名读
]
ALL_MEDIA = [SCENE_IMAGE_1, CLIP_1, VOICE_WAV, BGM]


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


def default_size(orientation="landscape"):
    """按方向给默认出片尺寸（横屏 1280x720 / 竖屏 720x1280）。"""
    if str(orientation).strip() in ("竖屏", "portrait", "vertical"):
        return DEFAULT_PORTRAIT
    return DEFAULT_LANDSCAPE


def video_name_by_size(base, w, h):
    return "%s_%dx%d.mp4" % (base, int(w), int(h))


def video_name(base, project="", orientation="landscape"):
    size = _live_size(project) or default_size(orientation)
    return video_name_by_size(base, size[0], size[1])


def res_tag(project="", orientation="landscape"):
    size = _live_size(project) or default_size(orientation)
    return "%dx%d" % (size[0], size[1])


def main():
    import sys
    project = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("-") else ""
    orientation = "portrait" if "--portrait" in sys.argv else "landscape"
    print("[广告文件名固化] 唯一真相源：fxai-ad-video/scripts/ad_file_names.py")
    print("[广告文件名固化] 文本产物 (%d)：%s" % (len(ALL_TEXT), "、".join(ALL_TEXT)))
    print("[广告文件名固化] 配置锚点 (%d)：%s" % (len(ALL_ANCHOR_JSON), "、".join(ALL_ANCHOR_JSON)))
    print("[广告文件名固化] 媒体产物 (%d)：%s" % (len(ALL_MEDIA), "、".join(ALL_MEDIA)))
    print("[广告文件名固化] 视频产物（%s，实测标签 %s）：%s" %
          (orientation, res_tag(project, orientation),
           video_name(VIDEO_BASE_FINAL, project, orientation)))
    return 0


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
