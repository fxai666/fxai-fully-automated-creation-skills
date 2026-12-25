# -*- coding: utf-8 -*-
"""广告链公共供料锁 —— 跨多个环节共用，才提公共层（单一职责）。

只登记"锁的定义/取值来源/被哪些环节消费"，不执行、不改产物。
环节专属供料放各自 feeders/<环节id>.py；公共供料层（表演/导演/美术等）
仍走 fxai-standard/scripts/feeder_registry.py，本文件不重复登记它们。
"""
KEY = "_common_locks"
LABEL = "公共供料锁"

LOCKS = {
    "brand_lock": {
        "名称": "品牌锁",
        "为什么": "品牌资产的一致性靠数据强制，不靠运气；每镜/每版都喂同一批品牌规则，防止 logo 变形、色偏、调性漂移。",
        "取值来源": "立项环节 广告立项单.md（客户/品牌、调性） + fxai-poster/cover_sizes.json（尺寸真相源）",
        "字段": ["品牌主体名", "logo", "主色/色板", "标准字体", "调性三词", "必现元素", "禁语清单"],
        "被消费环节": ["init", "planning", "script", "scene_design", "storyboard", "shot_design",
                   "material", "package", "deliver"],
    },
    "identity_lock": {
        "名称": "身份锁（角色/产品）",
        "为什么": "AI 视频广告最大技术障碍是一致性——脸漂移、产品变形、场景变形会击穿信任；多图参考锚定 + 每镜喂同一批参考图是行业解法。",
        "取值来源": "素材生成环节产出的角色三视图/产品渲染/参考图，登记进 素材登记.json",
        "字段": ["角色三视图(正/3-4侧/侧)", "服装/光位", "产品渲染/包装/logo特写", "场景静帧", "情绪板"],
        "被消费环节": ["scene_design", "storyboard", "shot_design", "material", "visual", "package"],
    },
    "feed_lock": {
        "名称": "商品数据锁",
        "为什么": "卖点/参数/证据是脚本与贴片的唯一可承诺来源（主张三档：只有资料明确能进承诺位）；过期价格、缺图会产出破损或误导的组合。",
        "取值来源": "立项单卖点表（≤3 条，参数+证据+档位）；可由结构化商品 Feed 实时同步",
        "字段": ["品名", "卖点(≤3)", "可验证证据", "证据档位", "价格/库存(如适用)", "落地页"],
        "被消费环节": ["planning", "script", "package"],
    },
    "spec_lock": {
        "名称": "规格锁（媒介/交付）",
        "为什么": "交付物能否投出去取决于规格层；时长差 0.5 秒就赢不了竞价，画幅/码率/响度/黑边按投放位定死。",
        "取值来源": "制作.json.video_size / 时长 / 帧率 + fxai-common/video_encode.py 的 2000kbps 上限",
        "字段": ["画幅(横/竖)", "分辨率", "帧率", "时长档位", "码率上限(2000kbps)", "响度", "交付版本"],
        "被消费环节": ["init", "script", "scene_design", "storyboard", "shot_design",
                   "material", "visual", "assemble", "deliver"],
    },
    "compliance_lock": {
        "名称": "合规锁（AI 标识/品类禁语）",
        "为什么": "2025-2026 国内已强制 AI 生成内容显著标识、数字虚拟人声明、肖像声音授权；医疗器械/保健等品类禁代言式推荐，责任落广告主与运营方。",
        "取值来源": "fxai-common/aigc_mark.py（AI 标识）+ 立项单禁语清单（制作.json.banned_words）+ scripts/ad_compliance.py（禁用词清单前置 feeds 注入 + 文案/台词两处复用判据）",
        "字段": ["AI 生成显著标识位", "数字虚拟人声明", "肖像/声音授权链", "品类禁语表", "剧本双审留档"],
        "被消费环节": ["script", "shot_design", "package", "assemble", "deliver"],
    },
}

CONTRACT = {
    "职责": "只登记公共供料锁的定义、取值来源、消费环节；不执行、不改产物",
    "真相源": "本文件 LOCKS（程序数据）",
    "为何公共": "被 ≥2 个环节共用的供料才提这里；单环节专属供料在各环节 feeders 文件",
    "与公共供料层的关系": "表演/导演/打斗/舞蹈/图片设计等公共供料层走 fxai-standard/scripts/feeder_registry.py，本文件不重复",
}
