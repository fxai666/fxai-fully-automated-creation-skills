# -*- coding: utf-8 -*-
"""供料·H3提示词转换 —— 只声明本环节消费的物料（单一职责）。"""
KEY = "h3_prompt"
LABEL = "H3提示词转换"
ROLE = "H3提示词工程师"
ROLE_DATA = "fxai-ai-legion/data/roles/H3提示词工程师.json"

FEEDS = [
    {"物料": "分镜表.md + 场景设计.md", "类别": "内容", "形态": "md",
     "来源": "上游 分镜设计 + 场景设计", "用途": "逐镜按共用导出程序翻成六段式；场景内故事线与视觉基调落进详细描述"},
    {"物料": "分镜与提示词规范（六段式/H3 取值/四条硬约束）", "类别": "参考", "形态": "规范",
     "来源": "load_ad_spec.py 02", "用途": "主体定义/摘要/延续分析/详细描述/整体音效/非叙事音乐"},
    {"物料": "声音三模式契约", "类别": "参考", "形态": "规范",
     "来源": "fxai-ad-visual-design/scripts/load_fxai-ad-visual-design_spec.py 01",
     "用途": "按 制作.json.sound_mode 分流：内置台词 / 外置配音 / 内置解说"},
    {"物料": "制作.json（画幅/时长/声音模式）", "类别": "数据", "形态": "json",
     "来源": "立项产出", "用途": "定画幅、声音模式与外部参考图槽"},
    {"物料": "广告法合规·禁用词清单（生成前必读）", "类别": "规范", "形态": "程序数据",
     "来源": "scripts/ad_compliance.py --list（前置 feeds 注入，唯一真相源）",
     "用途": "写文案/台词前前置避让绝对化用语/功效承诺/项目禁语，写入即命中门禁"},
]

PUBLIC_FEEDS = [
    {"layer": "h3_spec", "stage": "writing", "role": "H3提示词工程师",
     "when": "写 H3 提示词前必读：写作规范全文（距离/幅度/落点+词表转译），程序直读"},
    {"layer": "h3_spec", "stage": "camera", "role": "H3提示词工程师",
     "when": "运镜通用底座必读：按场景选运镜/一条主线/绑定动作连续过程"},
    {"layer": "directing", "stage": "h3_prompt", "role": "H3提示词工程师",
     "when": "写提示词前必读：导演设计卡强化层"},
    {"layer": "acting", "stage": "interaction", "role": "H3提示词工程师",
     "when": "人物出镜路线（A）必读：表演设计卡转六段式"},
    {"layer": "shootable", "stage": "public", "role": "执行者",
     "when": "写提示词前必读：画面只写可见事实，禁文学化概括"},
]

HANDOFF_IN = "分镜设计（分镜表定镜）+ 场景设计（场景故事线/基调）"
HANDOFF_OUT = "六段式提示词.md（H3 六段式真值 → 配音节拍 / 画面混排）"
LOCKS_USED = ["brand_lock", "identity_lock", "spec_lock", "compliance_lock"]
