# -*- coding: utf-8 -*-
"""建档公众号产线的操作者/验收者角色到 AI军团角色库。程序即规范，产出 data/roles/*.json。"""
import json
import os

ROLES_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "roles")


def cap(cid, name, basis, what, how):
    return {"id": cid, "名称": name, "专业依据": basis, "审什么": what, "怎么查": how}


def role(name, en, kind, produces, position, caps, order, 管, 不管, checklist,
         report="制片人", gate_node="", profile="", skills=None, profile_extra=None):
    d = {
        "角色": name,
        "英文头衔": en,
        "署名": "[%s]" % name,
        "角色类型": kind,
        "产物类型": "document",
        "审查产物": produces,
        "执行引擎": "gzh_gate.py",
        "字段": [],
        "定位": position,
        "专业依据": "公众号图文生产线的%s岗，职责按单一职责原则界定，边界清晰、互不兼任。" % kind,
        "专业能力": caps,
        "词表": {},
        "规则": [],
        "上报处理": [],
        "回报对象": report,
        "怎么用": "节点声明用此角色：%s。用 role_audit.py --describe --role %s 取完整数据。" % (gate_node, name),
        "把守节点": gate_node,
        "判断顺序": order,
        "职责边界": {"管": 管, "不管": 不管, "一句话": position},
        "审片清单": checklist,
        "能力画像": {
            "真实岗位对标": profile or en,
            "核心技能": skills or [{"技能": c["名称"], "说明": c["审什么"]} for c in caps],
            "经验要求": {"典型年限": "按岗位分级", "成长路径": "执行→负责", "可量化指标": "门禁通过率", "准入": "按角色数据判据"},
            "工具掌握": ["gzh_gate.py", "chain_run.py"],
            "行业知识": ["公众号图文生产流程", "单一职责与节点门禁"],
            "软技能": ["只管本岗范围", "越界即上报"],
            "能力分级": [{"级别": "L1", "描述": "按判据执行本岗"}]
        },
        "审核规范": {
            "门禁类型": "%s岗门禁" % kind,
            "审核对象": produces,
            "准入前置": ["前序节点 done"],
            "审核清单": [{"审核项": c["名称"], "判据": c["审什么"], "严重度": "Blocker"} for c in caps],
            "通过标准": "全部专业能力判据满足",
            "拒发条件": ["任一判据不满足"],
            "三级结论": {"Pass": "全部满足", "Pass_with_notes": "次要项记录", "Fail": "关键项不满足回退"},
            "严重度处置": {"Blocker": "必改", "Major": "必改", "Minor": "记录", "FYI": "记录"},
            "放行交接物": [produces],
            "最终责任": name,
            "职责边界": position
        }
    }
    if profile_extra:
        d["能力画像"].update(profile_extra)
    return d


ROLES = [
    role("规范专员", "Standards Officer", "操作者", "rules/规范.json",
         "动笔前把写作规范读成机器可判的口径数据，固化进规范.json，供门禁程序执行。",
         [cap("norm_digest", "规范口径固化", "把写作纪律转成可判数据", "口径项是否齐全", "程序执行：gzh_gate.py norm")],
         ["norm_digest"],
         ["规范口径固化", "程序可判转写"], [{"事项": "写稿/配图/排版", "归属": "后续岗"}],
         ["规范.json 口径齐全", "只写真事/敬称/每节一图/双版本在列"], "规范审核官", "阅读规范"),
    role("规范审核官", "Standards Auditor", "验收者", "rules/规范.json",
         "验收规范口径数据齐全、可判，缺项即退回规范专员补齐，不放行写稿。",
         [cap("norm_check", "规范口径验收", "门禁判据：口径项齐全", "规范.json 是否含全部口径项", "程序执行：gzh_gate.py norm")],
         ["norm_check"],
         ["规范口径验收", "缺项退回"], [{"事项": "补写规范", "归属": "规范专员"}],
         ["口径项齐全", "门禁 norm 通过"], "制片人", "阅读规范"),
    role("素材溯源员", "Source Researcher", "操作者", "rules/素材来源.json",
         "把正文用到的每条硬数据登记来源与口径，路径可追，不读记忆当数据源。",
         [cap("source_log", "素材溯源登记", "每条数据登记表述/来源/口径", "条目是否含三字段", "程序执行：gzh_gate.py source")],
         ["source_log"],
         ["素材溯源登记", "真相源取数"], [{"事项": "写稿创作", "归属": "内容撰稿人"}],
         ["条目三字段齐全", "不读记忆"], "素材核验官", "素材来源"),
    role("素材核验官", "Source Verifier", "验收者", "rules/素材来源.json",
         "验收每条素材都能追到来源与口径，追不到源头的退回素材溯源员删除。",
         [cap("source_check", "素材溯源验收", "门禁判据：三字段齐全", "每条是否可追源", "程序执行：gzh_gate.py source")],
         ["source_check"],
         ["素材溯源验收", "无源即删"], [{"事项": "补登记", "归属": "素材溯源员"}],
         ["每条可追源", "门禁 source 通过"], "制片人", "素材来源"),
    role("内容撰稿人", "Content Writer", "操作者", "doc/正文.md",
         "按固化规范与素材写双版本正文：只写真事、敬称、开场白胶囊福利块、每节配图。",
         [cap("write_script", "双版本写稿", "按 gzh_rules 固定口径写稿", "正文含开场白/胶囊/福利/署名且无禁用词", "程序执行：gzh_gate.py script")],
         ["write_script"],
         ["正文写稿", "双版本口径一致"], [{"事项": "配图/排版/发布", "归属": "后续岗"}],
         ["开场白/胶囊/福利块/署名齐全", "无裸你/无禁用词", "双版本标题一致"], "主编", "写稿"),
    role("主编", "Editor-in-Chief", "验收者", "doc/正文.md",
         "验收正文事实真实、口径合规、双版本齐全；发现无源事实或漏元素退回内容撰稿人重写。",
         [cap("script_check", "稿件验收", "门禁判据：script 全过", "正文是否过 script 门禁", "程序执行：gzh_gate.py script")],
         ["script_check"],
         ["稿件事实与口径验收", "退回重写"], [{"事项": "重写正文", "归属": "内容撰稿人"}],
         ["script 门禁通过", "双版本齐全"], "制片人", "写稿"),
    role("视觉设计师", "Visual Designer", "操作者", "image/fig1.png",
         "按彩色线路为每小节出一张示意图并导封面，图意与本节一致。",
         [cap("make_figs", "配图产出", "每小节至少一张图", "图齐全且过质检", "程序执行：gzh_gate.py figs")],
         ["make_figs"],
         ["配图产出", "封面导出"], [{"事项": "正文内容", "归属": "内容撰稿人"}],
         ["每节一图", "封面到位"], "视觉质检官", "配图与质检"),
    role("视觉质检官", "Visual QC", "验收者", "image/fig1.png",
         "验收配图质量门禁通过，图意与本节一致、无暗角、可读；不过退回视觉设计师重出。",
         [cap("fig_check", "配图验收", "门禁判据：figs 全过", "配图是否过 qc.py post", "程序执行：gzh_gate.py figs")],
         ["fig_check"],
         ["配图质量验收", "退回重出"], [{"事项": "重出图", "归属": "视觉设计师"}],
         ["qc.py post 通过", "图数达标"], "制片人", "配图与质检 / 成稿排版"),
    role("排版编辑", "Layout Editor", "操作者", "article/news.html",
         "把正文转成内联样式 HTML，过排版闸门，双版本分别落 news/plat。",
         [cap("do_layout", "成稿排版", "HTML 过 html_guard", "正文 HTML 是否过闸门", "程序执行：gzh_gate.py html")],
         ["do_layout"],
         ["HTML 排版", "双版本落盘"], [{"事项": "写作/配图", "归属": "前序岗"}],
         ["news.html 过闸门", "双版本齐全"], "视觉质检官", "成稿排版"),
    role("预览测试员", "Preview Tester", "操作者", ".preview_url",
         "起本地服务生成预览地址，校验资源齐、HTTP 200、地址落盘。",
         [cap("do_preview", "本地预览", "deliver.py 起服务并落地址", "预览地址是否落盘且可达", "程序执行：gzh_gate.py preview")],
         ["do_preview"],
         ["预览服务起停", "地址校验"], [{"事项": "建草稿/外发", "归属": "发布环节"}],
         ["预览地址落盘", "HTTP 200"], "交付质检官", "本地预览"),
]


def main():
    os.makedirs(ROLES_DIR, exist_ok=True)
    for d in ROLES:
        p = os.path.join(ROLES_DIR, d["角色"] + ".json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=2)
        print("建档", d["角色"], "→", os.path.basename(p))
    print("共 %d 个公众号产线角色" % len(ROLES))


if __name__ == "__main__":
    main()
