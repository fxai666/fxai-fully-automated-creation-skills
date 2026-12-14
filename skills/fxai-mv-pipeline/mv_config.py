# -*- coding: utf-8 -*-
"""工作区级配置加载器（fxai-mv-pipeline 技能）。\n\n配置来源：{workspace}/config.json —— 这是「用户态 / 资源管理」配置，\n由用户（或后续 UI）维护：人物参考图、产出尺寸约定等。\n\n与 fxai_global.json（用户级全局部署配置）的关系（两种配置职责不同，不混）：\n- config.json（工作区根）    ← 资源/规则配置（人物、尺寸约定），UI 管、随工作区走。\n- fxai_global.json（~/.workbuddy/） ← 部署/环境配置（ComfyUI 地址、whisper 路径、ffmpeg 等），\n  机器级、所有技能共享，由 setup_env.py 探测生成，不随技能包分发。\n\n搜索顺序：环境变量 MV_CONFIG → {workspace}/config.json。\n缺失或字段不全时回退到内置 DEFAULTS，保证不崩。\n"""
import os
import json

SKILL_DIR = os.path.dirname(os.path.abspath(__file__))
# 工作区根：优先读环境变量 MUSIC_WORKSPACE（跨机器/换盘通用化），缺省回退默认
DEFAULT_WORKSPACE = os.environ.get("MUSIC_WORKSPACE") or os.getcwd()

# 全局默认值（用户未配置时使用）；这些是「尺寸约定」，一般不动。
DEFAULTS = {
    "landscape_width": 1920,   # 横屏场景图宽
    "landscape_height": 1080,  # 横屏场景图高
    "mv_width": 1280,          # 最终 MV 宽
    "mv_height": 768,          # 最终 MV 高
    "video_max_edge": 1300,     # 生视频最大边长封顶
}

# 🔴 场景图画幅白名单（2026-12-12 用户定，程序写死）：
#   场景图是**独立的一套尺寸**，与成片尺寸（mv_width/mv_height）彻底解耦——
#   成片多大多小都不参与场景图，场景图只按项目横竖屏取 1920×1080 或 1080×1920。
#   历史坑：《云上清欢》制作.json 的 size.landscape_* 被填成 1302×678（按成片比例推的），
#   场景图于是按错比例出图（实测 1296×672），人物与地面关系错位。故在加载层强制归一：
#   任何非标准画幅的 landscape_* 一律按方向回退标准值并告警，不许写歪。
SCENE_ASPECTS = {
    "landscape": (1920, 1080),   # 16:9
    "portrait": (1080, 1920),    # 9:16
}
SCENE_ASPECT_TOL = 0.02          # 2% 容差（16:9=1.7778；1302/678=1.9204 会被拦）


def normalize_scene_size(defaults, verbose=True):
    """把场景图尺寸强制归一到标准画幅；返回 (宽, 高, 是否被纠正)。

    判据只看宽高比：与 16:9 / 9:16 差超过 2% 即判歪，按方向（W≥H → 横屏）回退。
    """
    try:
        w = float(defaults.get("landscape_width") or 1920)
        h = float(defaults.get("landscape_height") or 1080)
    except (TypeError, ValueError):
        w, h = 1920.0, 1080.0
    if w <= 0 or h <= 0:
        w, h = 1920.0, 1080.0
    kind = "landscape" if w >= h else "portrait"
    std = SCENE_ASPECTS[kind]
    want = std[0] / float(std[1])   # 横屏 1.778 / 竖屏 0.5625
    got = w / h                     # 一律用 w/h，与 want 同口径
    if abs(got - want) / want <= SCENE_ASPECT_TOL:
        return std[0], std[1], False
    if verbose:
        print("[mv_config] ⚠ 场景图尺寸 %gx%g（宽高比 %.3f）不是标准画幅 %.3f —— "
              "场景图与成片尺寸解耦，强制归一到 %dx%d"
              % (w, h, got, want, std[0], std[1]))
    return std[0], std[1], True


def check_mv_size(defaults, verbose=True):
    """校验成片尺寸配置值是否「模型出得来」；只告警，绝不改写数值（2026-12-12 用户定）。

    🔴 铁律：`mv_width/mv_height` 是**方向提示**，不是出片尺寸。
      - single/multi 按「最大边长 auto」（`video_max_edge`，默认 1300）出片；
      - multiref 固定档 1280×768（横）/ 768×1280（竖）。
      所以这两个值永远不等于实际成片，**命名/画布/封面/报告一律用 ffprobe 实测**
      （`fxai-common/video_meta.probe_video_size`），不得拿本值拼文件名。

    但「写得离谱」要当场喊出来：模型侧要求宽高整除 32、最大边 ≤1300。
    《云上清欢》配置写 768×432（432÷32=13.5，不是倍数）→ 模型根本出不了，
    旧代码却拿它拼文件名，落盘成 `成片_768x432.mp4` 而实际是 1280×768。

    返回 (ok, reason)。
    """
    try:
        w = int(defaults.get("mv_width") or 0)
        h = int(defaults.get("mv_height") or 0)
    except (TypeError, ValueError):
        return False, "mv_width/mv_height 不是整数"
    if w <= 0 or h <= 0:
        return False, "mv_width/mv_height 缺失或非正数"
    edge = int(defaults.get("video_max_edge") or 1300)
    probs = []
    if w % 32 or h % 32:
        probs.append("宽或高不是 32 的倍数（模型侧必须整除 32）")
    if max(w, h) > edge:
        probs.append("最大边 %d 超过 video_max_edge=%d" % (max(w, h), edge))
    if probs:
        if verbose:
            print("[mv_config] ⚠ 成片尺寸配置 %dx%d 模型侧出不来：%s。"
                  "该值只作方向提示，**实际分辨率一律以 ffprobe 实测为准**（不得用于文件名）"
                  % (w, h, "；".join(probs)))
        return False, "；".join(probs)
    return True, ""


def cn(n):
    """图片序号统一用阿拉伯数字（人物1~N、场景1~N），便于排序、且跨数量一致。\n\n    ⚠️ 约定（2026-09-29 用户拍板）：无论数量多少，一律数字编号，\n    中文数字（一~十）与零填充（11/12）混用会在 >10 张时不一致。\n    """
    return str(n)


def _find_config(workspace):
    candidates = []
    env = os.environ.get("MV_CONFIG")
    if env:
        candidates.append(env)
    if workspace:
        candidates.append(os.path.join(workspace, "config.json"))
    for c in candidates:
        if c and os.path.exists(c):
            return c
    return None


def load_config(workspace=DEFAULT_WORKSPACE):
    """加载工作区配置，合并默认值。返回 dict；并写入 _config_path 标记实际来源（无则 None）。"""
    path = _find_config(workspace)
    cfg = {}
    if path:
        try:
            with open(path, "r", encoding="utf-8") as f:
                cfg = json.load(f)
            cfg["_config_path"] = path
        except Exception as e:
            print("[mv_config] 读取配置失败 %s: %s" % (path, e))
    # 合并默认值（用户配置优先）
    merged = dict(DEFAULTS)
    merged.update(cfg.get("defaults", {}))
    # ★ 场景图尺寸强制归一：与成片尺寸解耦，只认 1920×1080 / 1080×1920
    nw, nh, fixed = normalize_scene_size(merged)
    merged["landscape_width"] = nw
    merged["landscape_height"] = nh
    if fixed:
        merged["_scene_size_fixed"] = True
    # ★ 成片尺寸配置只作方向提示：合法就放过，写歪了就当场告警（不改数值）
    ok, _why = check_mv_size(merged)
    if not ok:
        merged["_mv_size_suspect"] = True
    cfg["defaults"] = merged
    cfg.setdefault("characters", {})
    return cfg


def get_character(cfg, name):
    return cfg["characters"].get(name)


def resolve_ref(ref_image):
    """参考图路径：绝对路径直接用；相对路径（如 'avatar/000.png'）即 workflow 节点传参规范\n    （节点图片列表相对 fxai/image/），由 ComfyUI 服务器端 fxai-toolkit 解析，客户端无需本机 fxai_root。\n    因此相对路径原样返回即可。"""


    if not ref_image:
        return ref_image
    return ref_image
