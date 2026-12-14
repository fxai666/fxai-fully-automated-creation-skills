#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""短剧成片立项：建分集骨架 + 生成 任务链.json。

用法：
  python drama_init.py <新集目录> --ep <集号> [--name <集名>] [--width 704 --height 1280]

立项落盘用户原始需求（需求.md）+ 任务链骨架（任务链.json），其余任务由创作层按序列逐项完成：
  理解意图 → 立项 → 剧本分镜 → 角色图(生成/复用) → 角色图质检 → 场景图(生成/复用) →
  场景图质检 → 对白提示词 → 逐镜渲染与合并 → 字幕封面 → 收尾清理 → 验收交付
首步「理解意图」由执行器把 需求.md 拼进系统提示词递给模型，理解透意图/目标/注意事项/技能缺口才进创作。

任务序列与单一职责范式见 fxai-standard 14 册第六节。本脚本只做「立项」这一件事：
建目录、写任务链登记，不写分镜、不出图、不渲染。

🔴 全部环节挂出口门禁、零裸奔——每个任务「入口（来源入）→ 本环节职责
→ 出口（门禁出）」，门禁只验本环节产物、来源无关；init 门禁做零裸奔自检。
"""
import os
import sys
import json
import argparse
import importlib.util as _mod_util

HERE = os.path.dirname(os.path.abspath(__file__))
GATE = os.path.join(HERE, "drama_gate.py")
SKILLS = os.path.dirname(os.path.dirname(HERE))
PURGE = os.path.join(SKILLS, "fxai-project-clean", "scripts", "clean_project.py")
CHAIN_GATE = os.path.join(SKILLS, "fxai-standard", "scripts", "chain_gate.py")
NEEDS = os.path.join(os.path.dirname(HERE), "fxai-understand-needs", "scripts", "needs.py")


def _needs_load():
    s = _mod_util.spec_from_file_location("needs_flow", NEEDS)
    m = _mod_util.module_from_spec(s)
    s.loader.exec_module(m)
    return m.NeedsFlow


NeedsFlow = _needs_load()


def _q(s):
    return '"%s"' % s.replace('"', '\\"')


def build_tasks(ep_dir, width=704, height=1280):
    """环节契约唯一真源：id/name/source/outputs/gate/run，供任务链与交付清单共用。

    - 全部环节挂门禁、零裸奔，统一范式「来源入 → 职责 → 门禁出」；
    - 出图拆成「图到位」与「图质检」两个独立环节，各有自己的门禁，职责单一；
    - source=generate|reuse|mixed 登记在任务上，逐对象来源另见 project_def / scenes_manifest；
    - 项目＝集目录；角色/场景图是系列级共享资产，通过 ../assets/ 引用。
    """
    py = sys.executable
    g = _q(GATE)
    p = _q(py)
    d = _q(ep_dir)
    master = "母版_%dx%d.mp4" % (width, height)
    # 链首「理解需求」由通用类 NeedsFlow 生成，gate 走 needs.py：对话澄清 + 用户确认才放行。
    intent = NeedsFlow(ep_dir).first_node(
        name="理解需求",
        spec=["fxai-understand-needs/references/01-对话澄清与确认.md"],
        gate_cmd="%s %s . gate" % (p, _q(NEEDS)),
    )
    return [
        intent,
        {"id": "init", "name": "立项", "source": "generate",
         "outputs": ["任务链.json"],
         "gate": "%s %s %s init" % (p, g, d)},
        {"id": "storyboard", "name": "剧本分镜", "source": "generate",
         "outputs": ["完整分镜脚本.md"],
         "gate": "%s %s %s storyboard" % (p, g, d)},
        {"id": "char_image", "name": "角色图（生成或指定复用）", "source": "mixed",
         "outputs": ["../assets/角色四视图"],
         "gate": "%s %s %s char_image" % (p, g, d)},
        {"id": "char_qc", "name": "角色图质检（验最终图，来源无关）", "source": "generate",
         "outputs": ["../assets/角色四视图"],
         "gate": "%s %s %s char_qc" % (p, g, d)},
        {"id": "scene_image", "name": "场景图（生成或指定复用）", "source": "mixed",
         "outputs": ["../assets/场景图"],
         "gate": "%s %s %s scene_image" % (p, g, d)},
        {"id": "scene_qc", "name": "场景图质检（验最终图，来源无关）", "source": "generate",
         "outputs": ["../assets/场景规格"],
         "gate": "%s %s %s scene_qc" % (p, g, d)},
        {"id": "prompt", "name": "对白提示词", "source": "generate",
         "outputs": ["镜头六段式提示词.md"],
         "gate": "%s %s %s prompt" % (p, g, d)},
        {"id": "render", "name": "逐镜渲染与合并", "source": "generate",
         "outputs": [master],
         "gate": "%s %s %s render" % (p, g, d)},
        {"id": "post", "name": "字幕封面", "source": "generate",
         "outputs": ["发布"],
         "gate": "%s %s %s post" % (p, g, d)},
        {"id": "cleanup", "name": "收尾清理", "source": "generate",
         "run": "%s %s %s --apply" % (p, _q(PURGE), d),
         "outputs": [],
         "gate": "%s %s %s --verify" % (p, _q(PURGE), d)},
        {"id": "deliver", "name": "验收交付", "source": "generate",
         "outputs": ["发布"],
         "gate": "%s %s %s deliver" % (p, g, d)},
    ]


def write_chain(path, ep_dir, width=704, height=1280):
    """立项写 任务链.json：环节契约取自 build_tasks（唯一真源），不重复定义。"""
    tasks = build_tasks(ep_dir, width, height)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump({"pipeline": "short-drama", "tasks": tasks}, f,
                  ensure_ascii=False, indent=2)
        f.write("\n")


def main():
    ap = argparse.ArgumentParser(description="短剧成片立项")
    ap.add_argument("ep_dir", help="新集目录（相对系列根或绝对路径）")
    ap.add_argument("--ep", type=int, required=True, help="集号")
    ap.add_argument("--name", default="", help="集名")
    ap.add_argument("--brief", default="",
                    help="用户原始需求文本（首步理解意图的输入源；原样落盘 需求.md）")
    ap.add_argument("--width", type=int, default=704)
    ap.add_argument("--height", type=int, default=1280)
    a = ap.parse_args()

    ep_dir = os.path.abspath(a.ep_dir)
    os.makedirs(ep_dir, exist_ok=True)
    NeedsFlow(ep_dir).write(a.brief, a.name, [])   # 落盘 需求.md + 初始化确认状态
    chain = os.path.join(ep_dir, "任务链.json")
    write_chain(chain, ep_dir, a.width, a.height)

    chain_rel = os.path.join(os.path.basename(ep_dir), "任务链.json")
    print("[drama_init] 立项完成：第%d集 %s" % (a.ep, a.name or "（未命名）"))
    print("[drama_init] 任务链：%s" % chain)
    print("[drama_init] 下一步：python <fxai-standard>/scripts/chain_run.py <项目> next")
    print("[drama_init] 序列：理解意图→立项→剧本分镜→角色图→角色图质检→场景图→场景图质检→"
          "对白提示词→逐镜渲染与合并→字幕封面→收尾清理→验收交付")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
