# -*- coding: utf-8 -*-
"""供料·广告视觉设计 —— 只声明本环节消费的物料（单一职责）。"""
KEY = "ad_visual"
LABEL = "广告视觉设计"
ROLE = "视觉设计师"
ROLE_DATA = "fxai-ai-legion/data/roles/视觉设计师.json"

FEEDS = [
    {"物料": "广告视觉知识库 + 广告图片供料层 + 封面规格与质检", "类别": "参考", "形态": "规范",
     "来源": "fxai-ad-visual-design/scripts/load_fxai-ad-visual-design_spec.py 01–03",
     "用途": "定群像主视觉、版式与三道质检门"},
    {"物料": "成片_<宽>x<高>.mp4 + 母版_<宽>x<高>.mp4 + 角色库", "类别": "内容", "形态": "媒体",
     "来源": "成片组装产出 + 全局配置 + 品牌信息.json",
     "用途": "按成片实拍帧与角色库设计视频封面与发布封面"},
]

PUBLIC_FEEDS = [
    {"layer": "ad_visual_feed", "stage": "supply", "role": "视觉设计师",
     "when": "广告视觉设计前必读：读取项目角色库、品牌信息、母版与封面规格供料包"},
]

HANDOFF_IN = "成片组装（成片 + 母版）+ 品牌信息 + 角色库"
HANDOFF_OUT = "封面_<宽>x<高>.png（视频封面 / 发布封面 → 验收交付）"
LOCKS_USED = ["brand_lock", "identity_lock", "spec_lock"]
