# -*- coding: utf-8 -*-
"""公众号产线：立项建链（程序即规范）。

生成标准任务链.json，全部节点门禁指向 gzh_gate.py；规则数据落 rules/*.json。
产物齐全且门禁通过才进下一节点，状态由 fxai-standard/scripts/chain_run.py 写。

用法：python gzh_chain_init.py <项目目录> [--plain] [--title 标题]
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gzh_rules as R

STD = os.path.join(R.SKILLS, "fxai-standard", "scripts")


def gate(node, plain, role):
    flag = " --plain" if plain else ""
    return 'python "%s" . %s%s --role "%s"' % (
        os.path.join(HERE, "gzh_gate.py"), node, flag, role)


# 每环节：执行者做完 → 提交出口门禁 → 把守门禁的验收者审核 → 过了进下一环节。
# 角色名定义在 AI军团全局角色库 fxai-ai-legion/data/roles/，此处只声明"用谁做/用谁验"。
# run = 执行者真正调用的工具命令（职责）；gate = 验收者复核命令（验收）。两者分离。
DELIVER = os.path.join(HERE, "deliver.py")


def preview_run():
    """本地预览职责：用程序调用本地服务预览脚本起服务 + 探活 + 落 .preview_url。"""
    return 'python "%s" . 8765' % DELIVER


# 规范加载器（程序即规范：环节该读什么由链上 spec 指定，程序直读全文给执行者，不再翻 MD）
LOADER = os.path.join(HERE, "load_gzh_spec.py")


def spec_cmd(*keys):
    """把一个环节要读的规范键变成程序加载命令（chain_run 会直读全文并落凭据）。"""
    return ['python "%s" %s' % (LOADER, k) for k in keys]


# 每环节按职责声明要读的规范：读什么、做什么，全部由程序在 next/run 时喂给执行者。
ROLES = [
    ("1", "阅读规范", "规范专员", "规范审核官", "norm", ["rules/规范.json"], "",
     spec_cmd("setup", "05")),
    ("2", "素材来源", "素材溯源员", "素材核验官", "source", ["rules/素材来源.json"], "1",
     spec_cmd("06")),
    ("3", "立项建档", "制片人", "制片人", "norm", ["任务链.json"], "2",
     spec_cmd("05")),
    ("4", "写稿", "内容撰稿人", "主编", "script", ["doc/正文.md"], "2",
     spec_cmd("10", "11", "07", "04", "16", "17", "06")),
    ("5", "配图与质检", "视觉设计师", "视觉质检官", "figs", ["image/fig1.png"], "4",
     spec_cmd("01", "04")),
    ("6", "成稿排版", "排版编辑", "视觉质检官", "html", ["article/" + R.HTML_GZH], "5",
     spec_cmd("11", "18")),
    ("7", "本地预览", "预览测试员", "交付质检官", "preview", [".preview_url"], "6",
     spec_cmd("18")),
]


def resolve_plain(explicit, src_path):
    """公众号文章必然走仙宫云版本 → 强制双版（程序级别固化，无单版分支）。

    写公众号就是执行仙宫云那套程序环节；不再读素材核定字段判定命中与否，
    也不再有「未命中→单版」这条岔路。
    """
    plain = True
    print("公众号产线：必然走仙宫云版本 → 强制双版（公众号版 + 平台版）")
    return plain


def build(plain, title):
    tasks = []
    for tid, name, operator, verifier, node, outputs, upstream, spec in ROLES:
        if plain and tid == "4":
            outputs = outputs + ["doc/正文_平台版.md"]
        if plain and tid == "6":
            outputs = outputs + ["article/" + R.HTML_PLAT]
        run_cmd = preview_run() if node == "preview" else ""
        tasks.append({
            "id": tid, "name": name, "source": "generate", "run": run_cmd,
            "执行角色": operator, "role": verifier,
            "outputs": outputs, "gate": gate(node, plain, verifier),
            "上报目标": upstream, "spec": spec,
        })
    for t in tasks:
        t["status"] = "pending"
        t["started_at"] = ""
        t["finished_at"] = ""
        t["gate_result"] = ""
    # 链尾规则：本链到「本地预览」为止，发布不进链。
    # 发布须人工审核、由用户明确说「发布」才执行，程序不得自行群发/发表。
    tail_rule = {
        "终点节点": "7",
        "发布环节": "链外·人工",
        "发布前人工审核": True,
        "触发条件": "用户明确指示发布后才执行，程序不得自行发布",
    }
    return {"pipeline": "wechat-article", "title": title, "plain": plain,
            "链尾规则": tail_rule, "tasks": tasks}


def main():
    ap = argparse.ArgumentParser(description="公众号产线立项建链")
    ap.add_argument("root", help="项目目录")
    ap.add_argument("--plain", action="store_true", help="平台版双版本模式")
    ap.add_argument("--title", default="", help="文章标题")
    a = ap.parse_args()
    root = os.path.abspath(a.root)
    os.makedirs(os.path.join(root, "rules"), exist_ok=True)
    os.makedirs(os.path.join(root, "doc"), exist_ok=True)
    os.makedirs(os.path.join(root, "image"), exist_ok=True)
    os.makedirs(os.path.join(root, "article"), exist_ok=True)

    src_path = os.path.join(root, "rules", "素材来源.json")
    plain = resolve_plain(a.plain, src_path)
    chain = build(plain, a.title)
    with open(os.path.join(root, "任务链.json"), "w", encoding="utf-8") as f:
        json.dump(chain, f, ensure_ascii=False, indent=2)

    if not os.path.exists(os.path.join(root, "rules", "规范.json")):
        json.dump({"口径": {"只写真事": True, "第二人称敬称": True,
                             "每小节一图": True, "不写成更新日志": True,
                             "双版本": plain}},
                  open(os.path.join(root, "rules", "规范.json"), "w", encoding="utf-8"),
                  ensure_ascii=False, indent=2)
    if not os.path.exists(src_path):
        json.dump({"条目": []}, open(src_path, "w", encoding="utf-8"),
                  ensure_ascii=False, indent=2)

    sys.path.insert(0, STD)
    import file_index
    file_index.build(root)

    print("已建链：%s（%d 节点，门禁全指向 gzh_gate.py）" %
          (os.path.join(root, "任务链.json"), len(chain["tasks"])))
    print("执行：python \"%s\" \"%s\" status" % (os.path.join(STD, "chain_run.py"), root))
    return 0


if __name__ == "__main__":
    sys.exit(main())
