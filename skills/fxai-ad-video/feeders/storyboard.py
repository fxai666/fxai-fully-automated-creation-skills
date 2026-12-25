# -*- coding: utf-8 -*-
"""供料·分镜设计 —— 只声明本环节消费的物料（单一职责）。

把场景设计切成逐镜分镜表（镜号/时长/卖点/台词或旁白归属/动作/参考图），
不写 H3 六段式提示词正文（那是「镜头设计」环节职责）。
"""
KEY = "storyboard"
LABEL = "分镜设计"
ROLE = "分镜师"
ROLE_DATA = "fxai-ai-legion/data/roles/分镜师.json"

FEEDS = [
    {"物料": "场景设计.md + 口播稿.md + 广告策划案.md", "类别": "内容", "形态": "md",
     "来源": "上游 场景设计 + 口播脚本 + 广告策划", "用途": "按场景故事线切镜，一句配一镜，钩子首句落首镜"},
    {"物料": "分镜与提示词规范（镜数档位/一镜一动作/画面零文字）", "类别": "参考", "形态": "规范",
     "来源": "load_ad_spec.py 02", "用途": "逐镜切分、单方向动作、文字后期加"},
    {"物料": "分镜表模板", "类别": "参考", "形态": "md",
     "来源": "load_ad_spec.py --template 分镜表", "用途": "分镜表结构（唯一真相源在 specs/）"},
    {"物料": "制作.json（画幅/时长）", "类别": "数据", "形态": "json",
     "来源": "立项产出", "用途": "定镜数档位与分辨率"},
]

PUBLIC_FEEDS = [
    {"layer": "directing", "stage": "storyboard", "role": "导演",
     "when": "逐镜必读：戏的定性+冲突+跨段连续"},
    {"layer": "acting", "stage": "expression", "role": "分镜师",
     "when": "仅人物出镜路线（A）：表情命名+拆解+承接；无人物的 B/C/D 不取"},
    {"layer": "shootable", "stage": "public", "role": "执行者",
     "when": "写分镜画面描述必读：画面只写可见事实，禁文学化概括"},
]

HANDOFF_IN = "场景设计（场景清单/故事线）+ 口播脚本（稿件定句）+ 广告策划（角度）"
HANDOFF_OUT = "分镜表.md（逐镜切分 → 镜头设计）"
LOCKS_USED = ["brand_lock", "identity_lock", "spec_lock"]
