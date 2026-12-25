# -*- coding: utf-8 -*-
"""供料·画面混排 —— 只声明本环节消费的物料（单一职责）。"""
KEY = "visual"
LABEL = "画面混排"
ROLE = "剪辑师"
ROLE_DATA = "fxai-ai-legion/data/roles/剪辑师.json"

FEEDS = [
    {"物料": "场景图/参考图", "类别": "物料", "形态": "图",
     "来源": "上游 素材生成", "用途": "填时间线槽位，运镜（kenburns）拼接无声画面片"},
    {"物料": "配音时间码.json", "类别": "数据", "形态": "json",
     "来源": "上游 配音节拍", "用途": "按音频节拍定镜长，画面与声音对位"},
    {"物料": "时间线模板", "类别": "参考", "形态": "json",
     "来源": "load_ad_spec.py --template 时间线", "用途": "时间线结构（唯一真相源在 specs/）"},
    {"物料": "组装与交付规范 + 资源引用路径规范", "类别": "参考", "形态": "规范",
     "来源": "load_ad_spec.py 06 + fxai-standard/scripts/load_std_spec.py 10", "用途": "素材引用路径合法、拼接规格正确"},
]

HANDOFF_IN = "素材生成（画面）+ 配音节拍（时间码）"
HANDOFF_OUT = "时间线.json + 无声画面片（→ 后期包装）"
LOCKS_USED = ["identity_lock", "spec_lock"]
PUBLIC_FEEDS = []
