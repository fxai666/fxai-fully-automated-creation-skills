# -*- coding: utf-8 -*-
"""供料·理解需求 —— 只声明本环节消费的物料（单一职责）。"""
KEY = "intent"
LABEL = "理解需求"
ROLE = "广告需求分析师"
ROLE_DATA = "fxai-ai-legion/data/roles/广告需求分析师.json"

FEEDS = [
    {"物料": "用户原始需求 brief", "类别": "内容", "形态": "文本",
     "来源": "客户/用户口述（ad_init --brief 落 需求.md）",
     "用途": "转译成结构化需求，澄清受众/目的/约束/缺口/方向"},
    {"物料": "创意方案包.md + 产线派单卡.md", "类别": "内容", "形态": "md",
     "来源": "通用创意层 fxai-creative-dev（creative_launch 注入 需求.md；创意层＝供料层）",
     "用途": "承接故事/意象/人物/道具/轴线指导性供料；场景数/镜数/镜长/资产/门禁按广告链自身真相源消化"},
    {"物料": "全局能力快照", "类别": "数据", "形态": "json",
     "来源": "fxai-understand-needs needs.py config → 全局配置快照.json",
     "用途": "盘点可用能力、登记视频引擎，判能力缺口"},
    {"物料": "Show Bible 模板（音乐基调/场景蓝图）", "类别": "参考", "形态": "规范",
     "来源": "fxai-understand-needs 需求理解模板",
     "用途": "需求理解.md 必填支柱，供后续场景/配乐派生"},
]

HANDOFF_IN = "链首（输入即用户 brief；经创意层接续时含方案包+派单卡，走 需求.md 注入）"
HANDOFF_OUT = "需求理解.md + 需求确认.json（→ 立项）"
LOCKS_USED = []
PUBLIC_FEEDS = []
