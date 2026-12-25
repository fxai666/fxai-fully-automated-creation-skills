#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""AI军团协商引擎：上报项在角色间双向流转，上报→处理→回传→复核形成闭环。

用法：
  python negotiate.py <项目目录> [--from 摄影指导] [--apply]
职责单一：只读产物与角色能力数据，驱动角色间协商，出协商记录；不写规范、不写记忆。
"""
import os
import sys
import io
import json
import argparse
import importlib.util as _iu

HERE = os.path.dirname(os.path.abspath(__file__))


def _engine():
    spec = _iu.spec_from_file_location("role_audit", os.path.join(HERE, "role_audit.py"))
    mod = _iu.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _report(project, eng, who):
    cfg = eng.load_role(who)
    path = eng.find_artifact(project, cfg)
    if not path:
        return cfg, None, []
    shots = eng.parse_shots(path, cfg)
    escalations = []
    for item in cfg.get("上报项", []):
        for h in eng.check_rule(item, shots, cfg["词表"]):
            escalations.append({
                "上报角色": who,
                "目标角色": item["目标角色"],
                "id": item["id"],
                "能力": item["能力"],
                "问题": h,
            })
    return cfg, path, escalations


def _handle(cfg_b, esc):
    for h in cfg_b.get("上报处理", []):
        if h["id"] == esc["id"]:
            return {
                "处理角色": cfg_b["角色"],
                "问题": esc["问题"],
                "处理方案": h["处理"],
                "回执": h["回执"],
                "回传对象": cfg_b.get("回报对象", esc["上报角色"]),
            }
    return None


def _apply(project, cfg_a, cfg_b, report):
    path = report["path"]
    if not path or not os.path.isfile(path):
        return []
    eng = _engine()
    shots = eng.parse_shots(path, cfg_a)
    table_a = cfg_a["词表"].get("标题动作词表", {})
    table_b = cfg_b["词表"].get("标题动作词表", {})
    lines = eng._read(path).splitlines()
    changed = []
    for s in shots:
        title = s.get("title", "")
        act = s.get("act", "")
        for kw, expected in table_a.items():
            if kw not in title or any(w in act for w in expected):
                continue
            actual = next((w for w in table_b.get(kw, expected) if w in act), None)
            if not actual:
                continue
            new_title = title.replace(kw, actual)
            for i, ln in enumerate(lines):
                if ln.startswith("## ") and ln.strip()[3:].strip() == title:
                    lines[i] = "## " + new_title
                    changed.append("镜「%s」标题改「%s」" % (kw, actual))
                    break
            break
    if changed:
        with io.open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(lines).rstrip() + "\n")
    return changed


def main():
    ap = argparse.ArgumentParser(description="AI军团角色协商引擎")
    ap.add_argument("project", help="项目目录")
    ap.add_argument("--from", dest="sender", default="摄影指导", help="发起协商的角色")
    ap.add_argument("--apply", action="store_true", help="按导演处理方案落地改产物")
    args = ap.parse_args()
    if not os.path.isdir(args.project):
        print("项目目录不存在：%s" % args.project, file=sys.stderr)
        return 2

    eng = _engine()
    try:
        cfg_a, path, escalations = _report(args.project, eng, args.sender)
    except eng.ConfigError as e:
        print("[协商] %s" % e, file=sys.stderr)
        return 2

    if not escalations:
        print("[协商] %s 无上报项，协商无需启动" % args.sender)
        return 0

    chain = " → ".join(x["角色"] for x in cfg_a.get("上报链", []))
    handles = []
    for esc in escalations:
        cfg_b = eng.load_role(esc["目标角色"])
        h = _handle(cfg_b, esc)
        if h:
            handles.append((cfg_b, h))

    print("[协商] 第一轮 · %s 上报 %d 项" % (args.sender, len(escalations)))
    for esc in escalations:
        print("  ↗ 交【%s】· %s" % (esc["目标角色"], esc["问题"]))
    if chain:
        print("  上报链：%s → %s" % (args.sender, chain))

    print("[协商] 第二轮 · 上级接手处理")
    for cfg_b, h in handles:
        print("  [%s] 处理：%s" % (h["处理角色"], h["处理方案"]))
        print("      回执：%s" % h["回执"])
        print("      ↙ 回传【%s】复核" % h["回传对象"])

    print("[协商] 第三轮 · %s 复核回传" % args.sender)
    applied = []
    if args.apply:
        for cfg_b, h in handles:
            applied.extend(_apply(args.project, cfg_a, cfg_b, {"path": path}))
        for line in applied:
            print("  ✓ %s" % line)
        _, _, left = _report(args.project, eng, args.sender)
        if left:
            print("  ✗ 复核未清：仍剩 %d 项上报，闭环未达成" % len(left))
            for esc in left:
                print("     · " + esc["问题"])
        else:
            print("  ✓ 复核通过：上报项清零，协商闭环达成")
    else:
        print("  （未加 --apply，产物未改；处理方案已就位）")

    result = {
        "发起角色": args.sender,
        "上报": escalations,
        "处理": [h for _, h in handles],
        "落地改动": applied,
    }
    print("[协商] 闭环记录：")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
