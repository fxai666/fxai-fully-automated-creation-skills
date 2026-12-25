# -*- coding: utf-8 -*-
"""广告链跨环节共用判据（单一职责：只放多个环节都要用的）。

本模块只登记"口播脚本 + 设计三段"都要用的档位判断与边界。
单环节专属数据不进这里：
- 档位字数区间 → ad_script_gate.py（只有口播脚本环节用）
- 档位镜数区间 / 画面文字指令 → ad_design_gate.py（设计三段共用一份参数化门禁）
- 主张/动机/阻力/框架/证据词表 → ad_planning_gate.py（只有广告策划环节用）

真正跨技能共用时才进 fxai-common；本模块只服务广告链内部。
"""

HOOK_MAX_S = 12
STANDARD_MAX_S = 22


def tier_of(target):
    """按目标时长推档位：≤12s 钩子片 / ≤22s 标准片 / 其余完整片。"""
    if not target:
        return None
    t = float(target)
    if t <= HOOK_MAX_S:
        return "钩子片"
    if t <= STANDARD_MAX_S:
        return "标准片"
    return "完整片"
