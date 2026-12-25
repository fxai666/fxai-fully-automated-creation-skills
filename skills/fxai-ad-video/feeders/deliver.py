# -*- coding: utf-8 -*-
"""供料·验收交付 —— 只声明本环节消费的物料（单一职责）。"""
KEY = "deliver"
LABEL = "验收交付"
ROLE = "交付质检官"
ROLE_DATA = "fxai-ai-legion/data/roles/交付质检官.json"

FEEDS = [
    {"物料": "成片.mp4", "类别": "物料", "形态": "视频",
     "来源": "成片组装", "用途": "验规格：画幅/时长/码率≤2000kbps/AI 标识"},
    {"物料": "全套交付文件", "类别": "内容", "形态": "目录",
     "来源": "全链产出（清理后）", "用途": "check_project_clean --strict 验交付齐全"},
    {"物料": "交付清单模板", "类别": "参考", "形态": "md",
     "来源": "load_ad_spec.py --template 交付清单", "用途": "出交付清单（唯一真相源在 specs/）"},
    {"物料": "组装与交付规范", "类别": "参考", "形态": "规范",
     "来源": "load_ad_spec.py 06", "用途": "抽帧验收、发布物料、多版本适配"},
]

HANDOFF_IN = "收尾清理（净项目）"
HANDOFF_OUT = "交付清单.md + 成片（链尾，交客户/投放）"
LOCKS_USED = ["brand_lock", "spec_lock", "compliance_lock"]
PUBLIC_FEEDS = []
