# -*- coding: utf-8 -*-
"""封面文字区版式常量：贴边像素 + 遮罩浓度（生图路线与 HTML 叠加路线共用）。

2026-11-28 立。起因：片头卡文字被推到画面中间（距右边缘 188px）、
文字区深蓝黑遮罩压到近乎纯黑，背景台灯/麦克风全看不见。
参考实测：正确贴边约 69px（1080 宽），遮罩浓度 0.3 时背景细节透得出、米白字仍可读。

🔴 这两个值是全局唯一真源，改这里，提示词与 CSS 自动跟随；不得在
   cover_prompt.py / cover_styles.py / 各项目 封面.json 里另写数值。

路线边界：
- 生图带字（--gen-cover）：AI 照提示词画色带，本常量翻译进提示词；底图严禁
  写「深色/压暗/压黑落字区」，否则背景细节整片丢失、色带无法补救。
- HTML 叠加（render_matrix）：本常量注入 CSS 的 veilL / tint，精确 alpha 生效。
- still 剧照压底是例外（成片截帧压底），压暗口径见 scripts/load_fxai-poster_spec.py 03，不走本常量。
"""

# 文字主标/装饰线距画面贴边侧的固定像素（不随画幅宽度按比例浮动）
TEXT_EDGE_PX = 64

# 文字区遮罩黑色不透明度：0.30 = 70% 透明，能透出背后景物；
# 白字可读性靠 text-shadow / 生图模型的米白字+极淡色带，不靠压黑背景。
TEXT_MASK_ALPHA = 0.30

# 遮罩渐变各档相对浓度（乘 TEXT_MASK_ALPHA），越靠文字越浓、向外快速收干净
VEIL_STOPS = (1.00, 0.92, 0.52, 0.20, 0.00)
VEIL_POS = (0, 21, 44, 68, 86)          # 竖版 veilL  stops 位置 %
TINT_STOPS = (1.00, 0.92, 0.48, 0.20, 0.68, 1.00)
TINT_POS = (0, 30, 48, 64, 82, 100)     # 横版 tint stops 位置 %


def rgba_stops(stops, positions, alpha=None):
    """按 TEXT_MASK_ALPHA 生成 `rgba(...) N%` 列表，供 CSS 模板注入。"""
    a = TEXT_MASK_ALPHA if alpha is None else alpha
    return ", ".join("rgba(3,6,12,%.2f) %d%%" % (round(a * s, 2), p)
                     for s, p in zip(stops, positions))
