# -*- coding: utf-8 -*-
"""画面尺寸阈值（全局唯一口径，所有技能共用）。

短边分档线只有这一处，横屏 / 竖屏共用同一条阈值：
    SHORT_EDGE_SMALL  = 800    # 短边 ≤ 800 → 小尺寸档
    SHORT_EDGE_MEDIUM = 1200
    SHORT_EDGE_LARGE  = 1800

口径说明：
- 「短边」= 横屏取高、竖屏取宽。短边 ≤ 800 即小尺寸：
  768×1280、1280×768、1280×720、960×512 等都落在小尺寸档（768 这个高度算在内）。
- 引用方（不得再写 800 字面量）：
  ① fxai-title-card/scripts/cardkit.py::TIERS 的 upto 直接取这里的三档阈值；
  ② fxai-xiangongyun-infocard/scripts/xgy_infocard.py 小分辨率缩字号按
     「高度 < SHORT_EDGE_SMALL（含 768，不含 800）」判断；
  ③ 以后任何「竖屏短边 / 横屏短边 / 横屏高度」的小尺寸判断，统一 import 本模块。

用法：
    import screen_size as SS
    SS.is_small_short_edge(w, h)   # 短边 ≤ 800（标题卡字号小档）
    SS.is_small_height(h)          # 高度 < 800（横屏贴片缩字号，含 768）
"""

SHORT_EDGE_SMALL = 800
SHORT_EDGE_MEDIUM = 1200
SHORT_EDGE_LARGE = 1800


def short_edge(w, h):
    """画面短边：横屏取高、竖屏取宽。"""
    return min(int(w), int(h))


def is_landscape(w, h):
    """是否横屏（宽 > 高）。"""
    return int(w) > int(h)


def is_small_short_edge(w, h):
    """短边 ≤ SHORT_EDGE_SMALL(800) → 小尺寸档（含 768×1280 / 1280×768 / 960×512）。"""
    return short_edge(w, h) <= SHORT_EDGE_SMALL


def is_small_height(h):
    """按高度判小尺寸：高 < SHORT_EDGE_SMALL(800)（含 768，不含 800），横屏贴片缩字号用。"""
    return int(h) < SHORT_EDGE_SMALL
