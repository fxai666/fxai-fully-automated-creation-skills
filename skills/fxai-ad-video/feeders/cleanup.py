# -*- coding: utf-8 -*-
"""供料·收尾清理 —— 只声明本环节消费的物料（单一职责）。"""
KEY = "cleanup"
LABEL = "收尾清理"
ROLE = "制片人"
ROLE_DATA = "fxai-ai-legion/data/roles/制片人.json"

FEEDS = [
    {"物料": "项目目录（成片 + 全过程文件）", "类别": "内容", "形态": "目录",
     "来源": "全链产出", "用途": "按白名单判定保留/删除"},
    {"物料": "人工判断与例外规范", "类别": "参考", "形态": "规范",
     "来源": "fxai-project-clean/scripts/load_fxai-project-clean_spec.py 01", "用途": "删白名单外过程文件，保留交付与可复用素材"},
    {"物料": "交付白名单 / 素材登记", "类别": "数据", "形态": "json",
     "来源": "ad_file_names.py + 素材登记.json", "用途": "界定哪些文件必须保留"},
]

HANDOFF_IN = "成片组装（成片定稿）"
HANDOFF_OUT = "净项目目录（→ 验收交付）"
LOCKS_USED = []
PUBLIC_FEEDS = []
