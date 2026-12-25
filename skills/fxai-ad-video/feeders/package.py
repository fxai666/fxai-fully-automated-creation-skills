# -*- coding: utf-8 -*-
"""供料·后期包装 —— 只声明本环节消费的物料（单一职责）。"""
KEY = "package"
LABEL = "后期包装"
ROLE = "视觉设计师"
ROLE_DATA = "fxai-ai-legion/data/roles/视觉设计师.json"

FEEDS = [
    {"物料": "无声画面片 + 时间线.json", "类别": "物料", "形态": "视频/json",
     "来源": "上游 画面混排", "用途": "在其上叠标题卡/信息贴片/片尾卡/字幕"},
    {"物料": "后期与包装规范（标题卡/贴片/片尾卡/字幕/封面）", "类别": "参考", "形态": "规范",
     "来源": "load_ad_spec.py 05", "用途": "包装形态与避让位、字号"},
    {"物料": "品牌信息 / 信息贴片模板", "类别": "参考", "形态": "json",
     "来源": "load_ad_spec.py --template 品牌信息 / 信息贴片", "用途": "贴片结构（唯一真相源在 specs/）"},
    {"物料": "卖点证据与价格（贴片内容）", "类别": "数据", "形态": "文本",
     "来源": "立项单卖点表", "用途": "贴片只写资料明确的承诺"},
]

PUBLIC_FEEDS = [
    {"layer": "image_design", "stage": "cover", "role": "图片设计师",
     "when": "出封面前必读：图内构图/身份/主体/光影/多角色绑定/否定转正面"},
    {"layer": "image_design", "stage": "rewrite", "role": "提示词审核官",
     "when": "封面提示词提交生图前：过 --check-prompt 门"},
]

HANDOFF_IN = "画面混排（无声画面片）+ 策划/立项（卖点证据）"
HANDOFF_OUT = "品牌信息.json + 信息贴片.json + 封面.json（→ 成片组装）"
LOCKS_USED = ["brand_lock", "identity_lock", "feed_lock", "compliance_lock"]
