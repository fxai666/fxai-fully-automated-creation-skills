#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""供料层资料注册表（程序即规范 · 唯一事实源）。

各层供料资料（表演/导演/打斗/舞蹈/图片设计/商品等）的程序入口、产出资料、被哪些任务链环节消费，
全部固化在本文件的程序数据 REGISTRY 与 STAGE_FEEDS 里。任务链每个环节据此直接
读取"本环节要消费的供料资料"——程序接入程序，不读、不产任何 MD 手册。

对外接口（调用方一律经此取数）：
  python feeder_registry.py --contract                  输入/输出契约（JSON）
  python feeder_registry.py --list                      供料层资料清单（JSON）
  python feeder_registry.py --stages                     环节 -> 供料资料映射（JSON）
  python feeder_registry.py --feeds-for <环节id>         某环节要读的全部资料读取命令（JSON）
  python feeder_registry.py --validate                   自检：入口文件齐全、环节引用有效

职责单一：只登记"哪层资料、从哪个程序入口读、哪个环节消费"，不执行资料内容、
不改任何产物；读取命令由调用方（任务链 gate/run）直接执行。
"""
from __future__ import print_function
import argparse
import io
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))          # fxai-standard/scripts
SKILLS = os.path.dirname(os.path.dirname(HERE))            # skills 根（fxai-standard 的上一级）
PY = sys.executable


def _q(path):
    return '"%s"' % path.replace('"', '\\"')


def _cmd(rel, *args):
    return " ".join([_q(PY), _q(os.path.join(SKILLS, rel))] + list(args))


# ============================================================
# 程序数据：各层供料层资料的程序入口（唯一事实源）
# 每层：资料数据文件、加载/检索入口、产出资料、取数命令、判据
# ============================================================
REGISTRY = {
    "acting": {
        "层名": "表演供料层",
        "技能": "fxai-acting-design",
        "资料数据": "fxai-acting-design/scripts/acting_data.py::ACTING",
        "入口": "fxai-acting-design/scripts/load_acting.py",
        "产出资料": "表演设计卡（欲求/潜台词/反应链/强度/调度/表情）",
        "取数命令": {
            "interaction": _cmd("fxai-acting-design/scripts/load_acting.py", "interaction"),
            "expression": _cmd("fxai-acting-design/scripts/load_acting.py", "expression"),
            "duo": _cmd("fxai-acting-design/scripts/load_acting.py", "duo"),
            "single": _cmd("fxai-acting-design/scripts/load_acting.py", "single"),
            "continuity": _cmd("fxai-acting-design/scripts/load_acting.py", "continuity"),
            "review": _cmd("fxai-acting-design/scripts/load_acting.py", "review"),
        },
        "验资料命令": lambda stage, proj: _cmd(
            "fxai-acting-design/scripts/load_acting.py", "--check-stamp", stage, _q(proj)),
        "加载凭据命令": lambda stage, proj: _cmd(
            "fxai-acting-design/scripts/load_acting.py", "--stamp", stage, _q(proj)),
        "判据": "资料来自 acting_data.py 程序数据（非 MD）；指纹由 load_acting.py 验真",
    },
    "directing": {
        "层名": "导演设计供料层",
        "技能": "fxai-directing-design",
        "资料数据": "fxai-directing-design/scripts/rules_data.py::RULES",
        "入口": "fxai-directing-design/scripts/load_rules.py",
        "产出资料": "导演设计卡（跨段状态/题材镜头语法/画面硬指标/视觉锚点表/状态账本）",
        "取数命令": {
            "scene": _cmd("fxai-directing-design/scripts/load_rules.py", "scene"),
            "storyboard": _cmd("fxai-directing-design/scripts/load_rules.py", "storyboard"),
            "continuity": _cmd("fxai-directing-design/scripts/load_rules.py", "continuity"),
            "prompt": _cmd("fxai-directing-design/scripts/load_rules.py", "prompt"),
            "h3_prompt": _cmd("fxai-directing-design/scripts/load_rules.py", "h3_prompt"),
            "decompose": _cmd("fxai-directing-design/scripts/load_rules.py", "decompose"),
        },
        "验资料命令": lambda stage, proj: _cmd(
            "fxai-directing-design/scripts/load_rules.py", "--check-stamp", stage, _q(proj)),
        "加载凭据命令": lambda stage, proj: _cmd(
            "fxai-directing-design/scripts/load_rules.py", "--stamp", stage, _q(proj)),
        "判据": "资料来自 rules_data.py 程序数据（非 MD）；指纹由 load_rules.py 验真",
    },
    "combat": {
        "层名": "打斗设计供料层",
        "技能": "fxai-combat-design",
        "资料数据": "fxai-combat-design/data/*.json（scenes/designs/moves/skills/scripts/glossary/rules）",
        "入口": "fxai-combat-design/scripts/combat_route.py",
        "产出资料": "打斗动作方案（招式/受力链/场景空间/打戏密度）+ 通用写作范式（general）+ 打斗专用规则（rules）",
        "取数命令": {
            "general": _cmd("fxai-combat-design/scripts/combat_route.py", "--dump", "rules", "--scope", "general"),
            "rules": _cmd("fxai-combat-design/scripts/combat_route.py", "--dump", "rules", "--scope", "combat"),
            "query": _cmd("fxai-combat-design/scripts/combat_route.py", "moves", "--query", '"<关键词>"'),
            "list": _cmd("fxai-combat-design/scripts/combat_route.py", "--list"),
            "validate": _cmd("fxai-combat-design/scripts/combat_route.py", "--validate"),
        },
        "判据": "资料来自 data/*.json 程序数据（非 MD）；--dump rules --scope general 取通用写作范式（全产线无条件）、"
                "--scope combat 取打斗专用规则（按镜触发）；combat_route.py --validate 自检",
    },
    "h3_spec": {
        "层名": "H3 写作规范供料层",
        "技能": "fxai-h3-video-prompt",
        "资料数据": "fxai-h3-video-prompt/load_h3_spec.py（主规范+转译表 / 10 运镜册，程序即规范）",
        "入口": "fxai-h3-video-prompt/load_h3_spec.py",
        "产出资料": "H3 提示词写作规范（距离/幅度/落点+创作层→模型词表转译）+ 运镜通用范式（10 册：按场景选运镜/一条主线/绑定动作连续过程/词表）——所有写 H3 提示词的环节无条件必读",
        "取数命令": {
            "writing": _cmd("fxai-h3-video-prompt/load_h3_spec.py"),
            "camera": _cmd("fxai-h3-video-prompt/load_h3_spec.py", "10"),
            "lexicon": _cmd("fxai-h3-video-prompt/load_h3_spec.py", "06"),
        },
        "判据": "资料由 load_h3_spec.py 程序直读（非 MD）；缺省输出主规范+转译表，10 输出运镜册；"
                "运镜是通用底座，不因片型/题材而删减；--list 列册、--stamp/--check-stamp 验加载凭据",
    },
    "dance": {
        "层名": "舞蹈编排公共供料层（全管线通用）",
        "技能": "fxai-dance-design",
        "资料数据": "fxai-dance-design/scripts/load_fxai-dance-design_spec.py 01–11.md + data/glossary,beats,styles,choreography,camera.json",
        "入口": "fxai-dance-design/scripts/load_dance_feed.py",
        "产出资料": "舞蹈动作方案与镜头设计（三段骨架/舞种风格与节奏/编舞技法/八拍卡点/队形调度/多镜头切镜/结尾定格/逐拍术语）",
        "取数命令": {
            "plan": _cmd("fxai-dance-design/scripts/load_dance_feed.py", "plan"),
            "style": _cmd("fxai-dance-design/scripts/load_dance_feed.py", "style"),
            "choreography": _cmd("fxai-dance-design/scripts/load_dance_feed.py", "choreography"),
            "technique": _cmd("fxai-dance-design/scripts/load_dance_feed.py", "technique"),
            "beat": _cmd("fxai-dance-design/scripts/load_dance_feed.py", "beat"),
            "formation": _cmd("fxai-dance-design/scripts/load_dance_feed.py", "formation"),
            "camera": _cmd("fxai-dance-design/scripts/load_dance_feed.py", "camera"),
            "storyboard": _cmd("fxai-dance-design/scripts/load_dance_feed.py", "storyboard"),
            "h3_prompt": _cmd("fxai-dance-design/scripts/load_dance_feed.py", "h3_prompt"),
            "terms": _cmd("fxai-dance-design/scripts/load_dance_feed.py", "terms"),
            "query": _cmd("fxai-dance-design/scripts/load_dance_feed.py", "query", "--query", '"<关键词>"'),
            "public": _cmd("fxai-dance-design/scripts/load_dance_feed.py", "public"),
            "full": _cmd("fxai-dance-design/scripts/load_dance_feed.py", "full"),
        },
        "验资料命令": lambda stage, proj: _cmd(
            "fxai-dance-design/scripts/load_dance_feed.py", "--check-stamp", stage, _q(proj)),
        "加载凭据命令": lambda stage, proj: _cmd(
            "fxai-dance-design/scripts/load_dance_feed.py", "--stamp", stage, _q(proj)),
        "判据": "12 册正文 + 5 份程序数据为唯一真源；load_dance_feed.py 按供料方式直读并验指纹；"
                "dance_route.py 保留术语检索入口；"
                "when_dance 判定覆盖 styles.json 全部舞种名，由 dance_scope.py --validate-styles 校验（FAIL 即漏判定）",
    },
    "image_design": {
        "层名": "图片设计供料层",
        "技能": "fxai-image-design",
        "资料数据": "fxai-image-design/scripts/image_design_data.py::DESIGN",
        "入口": "fxai-image-design/scripts/load_image_design.py",
        "产出资料": "图片设计要点（身份锚定/构图景别/主体/场景/光影/质感/多角色绑定/负面门禁）",
        "取数命令": {
            "cover": _cmd("fxai-image-design/scripts/load_image_design.py", "cover"),
            "scene": _cmd("fxai-image-design/scripts/load_image_design.py", "scene"),
            "character": _cmd("fxai-image-design/scripts/load_image_design.py", "character"),
            "layout": _cmd("fxai-image-design/scripts/load_image_design.py", "layout"),
            "rewrite": _cmd("fxai-image-design/scripts/load_image_design.py", "rewrite"),
            "gate": _cmd("fxai-image-design/scripts/load_image_design.py", "gate"),
        },
        "验资料命令": lambda stage, proj: _cmd(
            "fxai-image-design/scripts/load_image_design.py", "--check-stamp", stage, _q(proj)),
        "加载凭据命令": lambda stage, proj: _cmd(
            "fxai-image-design/scripts/load_image_design.py", "--stamp", stage, _q(proj)),
        "判据": "资料来自 image_design_data.py 程序数据（非 MD）；指纹由 load_image_design.py 验真；"
                "--check-prompt 生图前拦缺陷否定描述",
    },
    "film_spec": {
        "层名": "影视拍摄与组接手法资料层（公共）",
        "技能": "fxai-standard",
        "资料数据": "fxai-standard/scripts/film_spec_data.py::SPEC['16']（§6 景别 8 / 机位视角 8 / 运镜 38 / 转场 25，含可拍判据与 A/B/C 落地分级）",
        "入口": "fxai-standard/scripts/load_film_spec.py",
        "产出资料": "拍摄与组接手法全目（分镜设计与 H3 提示词生成共用：选运镜、选切镜 / 转场方式、按 A/B/C 分级落到生成或后期）",
        "取数命令": {
            "catalog": _cmd("fxai-standard/scripts/load_film_spec.py", "16"),
        },
        "验资料命令": lambda stage, proj: _cmd(
            "fxai-standard/scripts/load_film_spec.py", "--check-stamp", "16", _q(proj)),
        "加载凭据命令": lambda stage, proj: _cmd(
            "fxai-standard/scripts/load_film_spec.py", "--stamp", "16", _q(proj)),
        "判据": "资料来自 film_spec_data.py::SPEC['16'] 程序数据（非 MD）；指纹由 load_film_spec.py 验真；"
                "分镜 / 场景设计与 H3 提示词生成两处环节无条件直读同一份真源",
    },
    "shootable": {
        "层名": "画面描述可拍规范层（公共）",
        "技能": "fxai-standard",
        "资料数据": "fxai-standard/scripts/shootable_data.py::SPEC/RULES",
        "入口": "fxai-standard/scripts/load_shootable.py",
        "产出资料": "画面描述可拍规范（任何画面描述场景通用：分镜/提示词/场景图/封面/小说改编/MV/口播）",
        "取数命令": {
            "public": _cmd("fxai-standard/scripts/load_shootable.py", "public"),
        },
        "验资料命令": lambda stage, proj: _cmd(
            "fxai-standard/scripts/load_shootable.py", "--check-stamp", _q(proj)),
        "加载凭据命令": lambda stage, proj: _cmd(
            "fxai-standard/scripts/load_shootable.py", "--stamp", _q(proj)),
        "判据": "资料来自 shootable_data.py 程序数据（非 MD）；指纹由 load_shootable.py 验真；"
                "--check-text 拦文学化概括（尺度/氛围/评价）",
    },
    "ecommerce": {
        "层名": "商品供料层",
        "技能": "fxai-ecommerce-video",
        "资料数据": "fxai-ecommerce-video/scripts/product_feed_data.py::FEED",
        "入口": "fxai-ecommerce-video/scripts/load_product_feed.py",
        "产出资料": "商品供料包（商品身份锚定/卖点证据链/主播与出镜形态/场景素材/带货场景分镜骨架/合规口径/创意层集成）",
        "取数命令": {
            "product": _cmd("fxai-ecommerce-video/scripts/load_product_feed.py", "product"),
            "selling_points": _cmd("fxai-ecommerce-video/scripts/load_product_feed.py", "selling_points"),
            "cast": _cmd("fxai-ecommerce-video/scripts/load_product_feed.py", "cast"),
            "scene": _cmd("fxai-ecommerce-video/scripts/load_product_feed.py", "scene"),
            "storyboard": _cmd("fxai-ecommerce-video/scripts/load_product_feed.py", "storyboard"),
            "compliance": _cmd("fxai-ecommerce-video/scripts/load_product_feed.py", "compliance"),
            "routing": _cmd("fxai-ecommerce-video/scripts/load_product_feed.py", "routing"),
            "full": _cmd("fxai-ecommerce-video/scripts/load_product_feed.py", "full"),
        },
        "验资料命令": lambda stage, proj: _cmd(
            "fxai-ecommerce-video/scripts/load_product_feed.py", "--check-stamp", stage, _q(proj)),
        "加载凭据命令": lambda stage, proj: _cmd(
            "fxai-ecommerce-video/scripts/load_product_feed.py", "--stamp", stage, _q(proj)),
        "判据": "资料来自 product_feed_data.py 程序数据（非 MD）；指纹由 load_product_feed.py 验真；"
                "--check-product 校验商品档案必填字段、卖点档位与证据链",
    },
    "score": {
        "层名": "通用配乐单点工具层（全管线按需挂载）",
        "技能": "fxai-score-compose",
        "资料数据": "fxai-score-compose/scripts/score_data.py::SPEC['00'-'07']",
        "入口": "fxai-score-compose/scripts/score_compose.py",
        "产出资料": "配乐规格.json 与纯器乐 WAV（场景/曲风/BPM/曲式能量/配器分层/cue 表/收尾）",
        "取数命令": {
            "spec": _cmd("fxai-score-compose/scripts/score_compose.py", '"<项目根>"', "--scene", '"舞蹈成片"', "--spec-only"),
            "compose": _cmd("fxai-score-compose/scripts/score_compose.py", '"<项目根>"', "--scene", '"舞蹈成片"', "--out", '"dance_bgm.wav"'),
            "validate": _cmd("fxai-score-compose/scripts/load_score_spec.py", "--validate"),
        },
        "验资料命令": lambda stage, proj: _cmd(
            "fxai-score-compose/scripts/load_score_spec.py", "--check-stamp", "01", _q(proj)),
        "加载凭据命令": lambda stage, proj: _cmd(
            "fxai-score-compose/scripts/load_score_spec.py", "--stamp", "01", _q(proj)),
        "判据": "单点生成工具，按场景传参复用；规格与音频时长偏差 <=0.2 秒、44100 Hz、无削波；"
                "各主任务链在自身配乐环节挂载",
    },
}


# 环节 -> 该环节要读的供料资料（layer=哪层, stage=该层的哪个环节, role=具名角色, 触发条件）
# 任务链环节 id 与 story_init.write_chain 一致。
STAGE_FEEDS = {
    "scene": [
        {"layer": "directing", "stage": "scene", "role": "导演",
         "when": "场景设计必读：题材语法+画面硬指标+场景规划+场景调度（轴线180°/机位/站位）"},
        {"layer": "acting", "stage": "interaction", "role": "分镜师",
         "when": "六人主角团互动镜必读：互动调度+表情"},
        {"layer": "shootable", "stage": "public", "role": "执行者",
         "when": "写场景描述必读：画面只写可见事实，禁文学化概括"},
        {"layer": "film_spec", "stage": "catalog", "role": "摄影指导",
         "when": "拍摄与组接手法全目必读：16 册 §6 景别 8 / 机位 8 / 运镜 38 / 转场 25 + 可拍判据与 A/B/C 落地分级"},
        {"layer": "ecommerce", "stage": "scene", "role": "商品策划",
         "when": "带货场景设计必读：商品身份锚定、场景三类与卖点功能位"},
        {"layer": "dance", "stage": "plan", "role": "编舞师", "when_dance": True,
         "when": "含舞蹈镜必读：舞种风格与节奏、三段骨架、队形与取词用法"},
    ],
    "storyboard": [
        {"layer": "h3_spec", "stage": "writing", "role": "分镜师",
         "when": "写分镜必读：H3 写作规范（距离/幅度/落点+词表转译），程序直读全文"},
        {"layer": "h3_spec", "stage": "camera", "role": "分镜师",
         "when": "运镜通用底座必读：按场景选运镜/一条主线/绑定动作连续过程——分镜写运镜就用，不因片型删减"},
        {"layer": "h3_spec", "stage": "lexicon", "role": "分镜师",
         "when": "运镜词表必读：06 册 9 类运镜类型词表（slow push-in/orbit/航拍…）+ LoRA 挂载规范——10 册引用它选词"},
        {"layer": "acting", "stage": "expression", "role": "分镜师",
         "when": "每镜必读：表情命名+拆解+承接"},
        {"layer": "directing", "stage": "storyboard", "role": "导演",
         "when": "逐镜必读：戏的定性+冲突+跨段连续+场景调度（轴线/30°/必拍四镜头/双人站位/越轴）"},
        {"layer": "combat", "stage": "general", "role": "执行者",
         "when": "全产线通用必读：镜头写作范式（慢感三招/慢镜特写投放/镜头时长动作数/特效精细度/动作大白话）——任何视频镜头都适用，无打斗镜也读"},
        {"layer": "combat", "stage": "rules", "role": "动作设计师", "when_fight": True,
         "when": "打斗专用·仅含打斗镜触发：打斗设计规则（五层层次/每击结果/五段受力/武器首现/变身/无伤控制/战局六格局/环境利用/战术智商/五维体检/载体路由/最小轮廓对手/无停顿与短时长收束）；本片无打斗镜则整条跳过"},
        {"layer": "shootable", "stage": "public", "role": "执行者",
         "when": "写分镜画面描述必读：画面只写可见事实，禁文学化概括"},
        {"layer": "film_spec", "stage": "catalog", "role": "分镜师",
         "when": "拍摄与组接手法全目必读：16 册 §6 景别 8 / 机位 8 / 运镜 38 / 转场 25 + 可拍判据与 A/B/C 落地分级"},
        {"layer": "ecommerce", "stage": "storyboard", "role": "分镜师",
         "when": "带货分镜必读：商品焦点位、七功能位顺序与分镜表最小字段集"},
        {"layer": "dance", "stage": "storyboard", "role": "分镜师", "when_dance": True,
         "when": "含舞蹈镜必读：骨架/卡点/队形/执行术语与上层调用契约"},
    ],
    "h3_prompt": [
        {"layer": "h3_spec", "stage": "writing", "role": "H3提示词工程师",
         "when": "写 H3 提示词前必读：写作规范全文（距离/幅度/落点+创作层→模型词表转译），程序直读"},
        {"layer": "h3_spec", "stage": "camera", "role": "H3提示词工程师",
         "when": "运镜通用底座必读：10 册按场景选运镜/一条主线/绑定动作连续过程——所有写 H3 提示词的环节无条件读，不因片型删减"},
        {"layer": "h3_spec", "stage": "lexicon", "role": "H3提示词工程师",
         "when": "运镜词表必读：06 册 9 类运镜类型词表（slow push-in/orbit/航拍…）+ LoRA 挂载规范——10 册引用它选词"},
        {"layer": "directing", "stage": "prompt", "role": "H3提示词工程师",
         "when": "写提示词前必读：导演设计卡强化层+场景调度（轴线/机位/站位/越轴）"},
        {"layer": "acting", "stage": "interaction", "role": "H3提示词工程师",
         "when": "写提示词前必读：表演设计卡转六段式"},
        {"layer": "combat", "stage": "general", "role": "执行者",
         "when": "全产线通用必读：镜头写作范式（慢感/慢镜特写/时长动作数/特效精细度/动作大白话）——写任何镜头提示词都适用"},
        {"layer": "combat", "stage": "rules", "role": "H3提示词工程师", "when_fight": True,
         "when": "打斗专用·仅含打斗镜触发：打斗规则（每击五段受力/每击必有结果/战局格局/环境利用/战术智商/五维体检/载体路由/最小轮廓对手/无停顿与短时长收束）；本片无打斗镜则整条跳过"},
        {"layer": "shootable", "stage": "public", "role": "执行者",
         "when": "写提示词前必读：画面只写可见事实，禁文学化概括"},
        {"layer": "film_spec", "stage": "catalog", "role": "H3提示词工程师",
         "when": "拍摄与组接手法全目必读：16 册 §6 手册全目 + 可拍判据；A/B/C 落地映射见 h3_spec·camera（10 册 §七）"},
        {"layer": "ecommerce", "stage": "storyboard", "role": "H3提示词工程师",
         "when": "带货提示词必读：商品外观锚点与焦点位、包装文字口径指针"},
        {"layer": "dance", "stage": "h3_prompt", "role": "H3提示词工程师", "when_dance": True,
         "when": "含舞蹈镜必读：动作术语、卡点链、队形连续性与落点口径"},
    ],
    "render": [
        {"layer": "combat", "stage": "rules", "role": "H3提示词工程师", "when_fight": True,
         "when": "打斗专用·仅含打斗镜参考：打斗设计规则全文（确定性直读，不依赖动态关键词）；本片无打斗镜则整条跳过"},
        {"layer": "dance", "stage": "terms", "role": "H3提示词工程师", "when_dance": True,
         "when": "仅舞蹈镜触发：舞步术语、卡点链与风格数据（本片无舞蹈镜则不取）"},
    ],
    "cover": [
        {"layer": "image_design", "stage": "cover", "role": "图片设计师",
         "when": "生成封面前必读：图内构图画面要点（身份/构图/主体/场景/光影/质感/多角色绑定/否定转正面）"},
        {"layer": "image_design", "stage": "rewrite", "role": "提示词审核官",
         "when": "提交生图前必读：把缺陷否定描述翻成正面写法，过 --check-prompt 门"},
        {"layer": "shootable", "stage": "public", "role": "执行者",
         "when": "写封面画面描述必读：画面只写可见事实，禁文学化概括"},
        {"layer": "ecommerce", "stage": "product", "role": "图片设计师",
         "when": "带货封面必读：商品身份锚定与外观一致性、素材路径口径"},
    ],
}

CONTRACT = {
    "程序": "feeder_registry.py",
    "职责": "供料层资料注册表：登记各层程序入口与环节消费映射，供任务链环节程序化直读",
    "真相源": "本文件 REGISTRY + STAGE_FEEDS（程序数据，不读 MD 手册）",
    "对外方法": {
        "契约": "python feeder_registry.py --contract",
        "资料清单": "python feeder_registry.py --list",
        "环节映射": "python feeder_registry.py --stages",
        "环节取数": "python feeder_registry.py --feeds-for <环节id>",
        "自检": "python feeder_registry.py --validate",
    },
    "环节id": sorted(STAGE_FEEDS.keys()),
    "供料来源": "环节 feeds 可来自本注册表公共供料层，也可由技能按自身规范数据派生（如短剧 spec→drama_spec）；chain_run run 对两者一视同仁程序直读喂模型，非公共层的供料不必登记在本表",
    "退出码": {"0": "查询/自检成功", "1": "自检失败", "2": "用法错误"},
}


def public_registry():
    """去掉不可序列化的 lambda，给 --list 用。"""
    out = {}
    for k, v in REGISTRY.items():
        row = {kk: vv for kk, vv in v.items() if kk not in ("验资料命令", "加载凭据命令")}
        first = next(iter(v["取数命令"]))
        row["验资料命令"] = v["验资料命令"](first, "<项目根>")
        row["加载凭据命令"] = v["加载凭据命令"](first, "<项目根>") if "加载凭据命令" in v else ""
        out[k] = row
    return out


def public_feed(layer="shootable"):
    """给非注册表管线（如短剧）取一条公共供料 feed，判据与取数命令仍只从 REGISTRY 派生。"""
    if layer not in REGISTRY:
        return None
    reg = REGISTRY[layer]
    row = {"layer": layer, "stage": "public", "role": "执行者",
           "when": reg["产出资料"],
           "读取命令": reg["取数命令"]["public"],
           "资料数据": reg["资料数据"], "入口": reg["入口"]}
    if "验资料命令" in reg:
        row["验资料命令"] = reg["验资料命令"]("public", "<项目根>")
        row["加载凭据命令"] = reg["加载凭据命令"]("public", "<项目根>")
    return row


def feeds_for(stage):
    rows = []
    for f in STAGE_FEEDS.get(stage, []):
        rows.append(_build_feed(f))
    return rows


def _build_feed(f):
    """把一条环节 feed 定义（layer/stage/role/when）补成完整读取命令。"""
    layer = f["layer"]
    reg = REGISTRY[layer]
    cmd = reg["取数命令"][f["stage"]]
    row = dict(f)
    row["资料数据"] = reg["资料数据"]
    row["入口"] = reg["入口"]
    row["读取命令"] = cmd
    if "验资料命令" in reg:
        row["验资料命令"] = reg["验资料命令"](f["stage"], "<项目根>")
        row["加载凭据命令"] = reg["加载凭据命令"](f["stage"], "<项目根>")
    return row


def layer_feed(layer, stage, role="", when=""):
    """给非注册表环节（如短剧）取一条指定层的 feed，判据/命令仍只从 REGISTRY 派生。"""
    if layer not in REGISTRY or stage not in REGISTRY[layer]["取数命令"]:
        return None
    return _build_feed({"layer": layer, "stage": stage, "role": role, "when": when})


def validate():
    problems = []
    for layer, reg in REGISTRY.items():
        rel = reg["入口"].replace("\\", "/")
        full = os.path.join(SKILLS, rel)
        if not os.path.isfile(full):
            problems.append("缺入口文件：%s（层 %s）" % (full, layer))
    for stage, feeds in STAGE_FEEDS.items():
        for f in feeds:
            if f["layer"] not in REGISTRY:
                problems.append("环节 %s 引用未登记层：%s" % (stage, f["layer"]))
            elif f["stage"] not in REGISTRY[f["layer"]]["取数命令"]:
                problems.append("环节 %s 引用层 %s 未定义的取数键：%s"
                                % (stage, f["layer"], f["stage"]))
    if problems:
        print("注册表自检失败，共 %d 处：" % len(problems))
        for p in problems:
            print("  - " + p)
        return 1
    print("注册表自检通过：%d 层供料资料，%d 个环节映射。"
          % (len(REGISTRY), len(STAGE_FEEDS)))
    return 0


def main():
    ap = argparse.ArgumentParser(description="供料层资料注册表（程序即规范）")
    ap.add_argument("--contract", action="store_true")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--stages", action="store_true")
    ap.add_argument("--feeds-for", metavar="环节id")
    ap.add_argument("--layer-feed", nargs=3, metavar=("层名", "阶段", "角色"),
                    help="取指定层某阶段的 feed（如 combat rules 动作设计师）")
    ap.add_argument("--public-feed", metavar="层名", nargs="?", const="shootable")
    ap.add_argument("--validate", action="store_true")
    a = ap.parse_args()
    if a.contract:
        print(json.dumps(CONTRACT, ensure_ascii=False, indent=2))
        return 0
    if a.list:
        print(json.dumps(public_registry(), ensure_ascii=False, indent=2))
        return 0
    if a.stages:
        print(json.dumps(STAGE_FEEDS, ensure_ascii=False, indent=2))
        return 0
    if a.feeds_for:
        print(json.dumps(feeds_for(a.feeds_for), ensure_ascii=False, indent=2))
        return 0
    if a.layer_feed:
        layer, stage, role = a.layer_feed
        row = layer_feed(layer, stage, role, "按本层程序数据直读")
        print(json.dumps([row] if row else [], ensure_ascii=False, indent=2))
        return 0 if row else 1
    if a.public_feed:
        row = public_feed(a.public_feed)
        print(json.dumps([row] if row else [], ensure_ascii=False, indent=2))
        return 0 if row else 1
    if a.validate:
        return validate()
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
