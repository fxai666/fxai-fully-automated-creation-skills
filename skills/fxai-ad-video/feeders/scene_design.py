# -*- coding: utf-8 -*-
"""供料·场景设计 —— 只声明本环节消费的物料（单一职责）。"""
KEY = "scene_design"
LABEL = "场景设计"
ROLE = "摄影指导"
ROLE_DATA = "fxai-ai-legion/data/roles/摄影指导.json"

FEEDS = [
    {"物料": "广告策划案.md + 口播稿.md", "类别": "内容", "形态": "md",
     "来源": "上游 广告策划 + 口播脚本", "用途": "按动机/证据链与台词定场景与场景内故事线"},
    {"物料": "分镜与提示词规范（场景规划/视觉基调/场景图提示词）", "类别": "参考", "形态": "规范",
     "来源": "load_ad_spec.py 02", "用途": "定场景清单、场景内故事线、视觉基调"},
    {"物料": "场景设计模板", "类别": "参考", "形态": "md",
     "来源": "load_ad_spec.py --template 场景设计", "用途": "场景设计结构（唯一真相源在 specs/）"},
    {"物料": "制作.json（画幅/时长/叙事模式）", "类别": "数据", "形态": "json",
     "来源": "立项产出", "用途": "定场景数量与视觉规格，叙事模式决定台词或外置音频侧重"},
]

PUBLIC_FEEDS = [
    {"layer": "directing", "stage": "scene", "role": "导演",
     "when": "场景设计必读：题材语法+画面硬指标+场景规划"},
    {"layer": "image_design", "stage": "scene", "role": "图片设计师",
     "when": "定场景视觉基调与场景图提示词：构图/景别/主体/光影/质感要点"},
    {"layer": "shootable", "stage": "public", "role": "执行者",
     "when": "写场景描述必读：画面只写可见事实，禁文学化概括"},
]

HANDOFF_IN = "广告策划（角度）+ 口播脚本（定句）"
HANDOFF_OUT = "场景设计.md（场景清单/场景内故事线/视觉基调 → 分镜设计）"
LOCKS_USED = ["brand_lock", "identity_lock", "spec_lock"]
