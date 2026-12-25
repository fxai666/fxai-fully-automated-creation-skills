"""打戏分镜审片 · 程序入口

判据/流程/对照/结构全部是本技能自己的程序数据（data/doctor_data.py），
由本文件直接读取——不依赖对方技能包、不跨包软引用、不以 MD 手册承载。

命令：
    python doctor_route.py --list                 列出可查判据/数据块
    python doctor_route.py show <判据名>          查判据正文（程序数据）
    python doctor_route.py flow                   打印审片 5 步流程
    python doctor_route.py audit <wording|impact|vfx>  打印三类审计对照
    python doctor_route.py schema                 打印 diagnosis.json 结构骨架
    python doctor_route.py rules                  打印铁律速查
    python doctor_route.py check <diagnosis.json> 校验诊断 JSON
    python doctor_route.py render <json> [-o <html>] 渲染审片建议单 HTML

纯标准库，Python 3.8+；不联网、不写盘（除 render 输出 HTML）。
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent
DATA_DIR = SKILL / "data"
RENDER = HERE / "render_report_html.py"

# 直接读自己的程序数据（不跨包引用）
sys.path.insert(0, str(DATA_DIR))
import doctor_data as D  # noqa: E402


def _fmt_table(rows, headers):
    out = [" | ".join(headers), "| " + " | ".join("---" for _ in headers) + " |"]
    for r in rows:
        if isinstance(r, dict):
            out.append(" | ".join(str(r.get(h, "")) for h in headers))
        else:
            out.append(" | ".join(str(x) for x in r))
    return "\n".join(out)


def _fmt_dict_table(rows):
    if not rows or not isinstance(rows[0], dict):
        return None
    headers = list(rows[0].keys())
    return _fmt_table(rows, headers)


def cmd_list():
    print("审片判据（本技能程序数据 data/doctor_data.py，非外部引用）：")
    for name in D.all_rule_names():
        v = D.RULES[name]
        print("  %-6s %-8s %s" % (v["id"], name, v["summary"][:40]))
    print("\n其他数据块：flow / audit wording|impact|vfx / schema / rules")
    print("用法：doctor_route.py show <判据名或ID>  查判据全文")


def cmd_show(query):
    name, rule = D.get_rule(query)
    if not rule:
        print("未命中判据：%s（--list 看可用）" % query)
        return 1
    print("=" * 64)
    print("%s %s" % (rule["id"], name))
    print("=" * 64)
    print("要点：" + rule["summary"])
    for k, v in rule.items():
        if k in ("id", "summary"):
            continue
        print("\n-- %s --" % k)
        if isinstance(v, list) and v and isinstance(v[0], dict):
            print(_fmt_dict_table(v))
        elif isinstance(v, list) and v and isinstance(v[0], list):
            print(_fmt_table(v, ["项", "说明"]))
        elif isinstance(v, list):
            for x in v:
                print("  - %s" % x)
        elif isinstance(v, dict):
            for kk, vv in v.items():
                print("  %s: %s" % (kk, vv))
        else:
            print("  %s" % v)
    return 0


def cmd_flow():
    print("=" * 64)
    print("审片流程（程序数据）")
    print("=" * 64)
    print("角色：" + D.FLOW["role"])
    print("\n-- 边界 --")
    for b in D.FLOW["boundaries"]:
        print("  - " + b)
    print("\n-- 输入形态 --")
    print(_fmt_table([[m["mode"], m["input"], m["focus"]] for m in D.FLOW["modes"]],
                     ["模式", "输入", "审查重点"]))
    print("\n-- 5 步 --")
    for s in D.FLOW["steps"]:
        print("  " + s)
    print("\n-- 二轮复诊 --")
    print("  " + D.FLOW["recheck"])
    return 0


def cmd_audit(which):
    if which == "wording":
        print("动作写大白话对照（程序数据）：")
        print(_fmt_table(D.WORDING, ["AI看不懂", "直白写法"]))
    elif which == "impact":
        print("攻防反馈（程序数据）：")
        print(D.IMPACT["principle"])
        print("\n-- 六种结果 --")
        print(_fmt_table(D.IMPACT["results"], ["结果", "画面至少看到"]))
        print("\n-- 对照 --")
        print(_fmt_table(D.IMPACT["pairs"], ["只有热闹", "看得出轻重"]))
        print("\n-- 严重度 --")
        for k, v in D.IMPACT["severity"].items():
            print("  %s: %s" % (k, v))
    elif which == "vfx":
        print("特效精细度六检查点（程序数据）：")
        print(_fmt_table(D.VFX["checks"], ["检查点", "合格样子"]))
        print("\n-- 等级 --")
        for k, v in D.VFX["levels"].items():
            print("  %s: %s" % (k, v))
        print("\n-- 按角色定目标 --")
        for k, v in D.VFX["targets"].items():
            print("  %s: %s" % (k, v))
    else:
        print("用法：doctor_route.py audit <wording|impact|vfx>")
        return 1
    return 0


def cmd_schema():
    print("diagnosis.json 结构骨架（* = 必填；程序数据 data/doctor_data.py）：")
    print(json.dumps(D.SCHEMA, ensure_ascii=False, indent=2))
    print("\n-- 字段要点 --")
    for k, v in D.FIELD_NOTES.items():
        print("  %s: %s" % (k, v))
    print("\n-- 校验分级 --")
    for lv, items in D.CHECK_LEVELS.items():
        print("  %s: %s" % (lv, "；".join(items[:4]) + ("…" if len(items) > 4 else "")))
    return 0


def cmd_rules():
    print("铁律速查（程序数据）：")
    for i, r in enumerate(D.HARD_RULES, 1):
        print("  %2d. %s" % (i, r))
    return 0


def _run_render(json_path, out, check_only):
    p = Path(json_path).resolve()
    if not p.exists():
        print("找不到诊断 JSON：%s" % p, file=sys.stderr)
        return 1
    cmd = [sys.executable, str(RENDER), str(p)]
    out_tmp = None
    if out:
        cmd += ["-o", str(Path(out).resolve())]
    elif check_only:
        import tempfile
        out_tmp = Path(tempfile.gettempdir()) / ("_doctor_check_%d.html" % os.getpid())
        cmd += ["-o", str(out_tmp)]
    rc = subprocess.run(cmd).returncode
    if check_only:
        print("校验通过（diagnosis.json 合规，可 render）" if rc == 0 else "校验未通过")
        try:
            if out_tmp:
                out_tmp.unlink(missing_ok=True)
        except Exception:
            pass
    return rc


def main():
    ap = argparse.ArgumentParser(description="打戏分镜审片 · 程序入口（判据全部出自本技能程序数据）")
    ap.add_argument("--list", action="store_true", help="列出可查判据/数据块")
    ap.add_argument("cmd", nargs="?", help="show / flow / audit / schema / rules / check / render")
    ap.add_argument("arg", nargs="?", help="判据名 / audit类型 / JSON 路径")
    ap.add_argument("-o", "--output", help="render 输出 HTML 路径")
    a = ap.parse_args()
    if a.list:
        return cmd_list()
    c = a.cmd
    if c == "show":
        return cmd_show(a.arg or "")
    if c == "flow":
        return cmd_flow()
    if c == "audit":
        return cmd_audit(a.arg or "")
    if c == "schema":
        return cmd_schema()
    if c == "rules":
        return cmd_rules()
    if c == "check":
        return _run_render(a.arg, None, True)
    if c == "render":
        return _run_render(a.arg, a.output, False)
    ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
