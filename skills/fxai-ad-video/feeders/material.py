# -*- coding: utf-8 -*-
"""供料·素材生成 —— 只声明本环节消费的物料（单一职责）。

mixed 节点：生成 vs 复用同口径；最终图到位且非空才放行。
"""
KEY = "material"
LABEL = "素材生成"
ROLE = "美术指导"
ROLE_DATA = "fxai-ai-legion/data/roles/美术指导.json"

FEEDS = [
    {"物料": "分镜表.md + 场景设计.md", "类别": "内容", "形态": "md",
     "来源": "上游 分镜设计 + 场景设计", "用途": "逐镜生成场景图/参考图（或按 scene_sources 复用）；不依赖 H3 提示词结构"},
    {"物料": "素材与画面规范（路线/画幅/帧率/一致性）", "类别": "参考", "形态": "规范",
     "来源": "load_ad_spec.py 03", "用途": "选 A/B/C/D 路线、锁身份一致性、定画幅帧率"},
    {"物料": "scene_sources 登记", "类别": "数据", "形态": "json",
     "来源": "制作.json.scene_sources", "用途": "判定每镜 generate 还是 reuse"},
    {"物料": "可复用素材", "类别": "物料", "形态": "图/视频",
     "来源": "素材库 fxai-asset-library / 项目 素材登记.json", "用途": "复用路线取既有素材，避免重复生成"},
]

PUBLIC_FEEDS = [
    {"layer": "image_design", "stage": "scene", "role": "图片设计师",
     "when": "生成场景图前必读：身份锚定/构图/主体/场景/光影/质感/负面门禁"},
    {"layer": "image_design", "stage": "gate", "role": "提示词审核官",
     "when": "提交生图前：把缺陷否定描述翻正面写法，过 --check-prompt 门"},
]

HANDOFF_IN = "分镜设计（分镜表定镜）+ 场景设计（场景基调）+ 立项（画面规格）"
HANDOFF_OUT = "场景图/参考图（→ 画面混排 / 后期包装）"
LOCKS_USED = ["identity_lock", "spec_lock", "brand_lock"]
