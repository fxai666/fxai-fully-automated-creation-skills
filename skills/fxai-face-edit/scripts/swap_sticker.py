#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""角色替换任务链 · 仙宫云信息贴片节点（薄封装，实现已归入独立技能）。

实现唯一真相源：fxai-xiangongyun-infocard/scripts/xgy_infocard.py。
输出按公共命名规范：成片_<宽>x<高>_仙宫云.mp4（MP4，AIGC 合规）。

用法（保持角色替换链原有契约）：
  python swap_sticker.py <项目目录> [--source 相对路径] [--verify] [--json]
"""
import argparse
import importlib.util
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILLS = os.path.dirname(os.path.dirname(HERE))
TOOL = os.path.join(SKILLS, "fxai-xiangongyun-infocard", "scripts", "xgy_infocard.py")


def _tool():
    s = importlib.util.spec_from_file_location("xgy_infocard", TOOL)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


def main(argv=None):
    argv = argv if argv is not None else sys.argv[1:]
    ap = argparse.ArgumentParser(description="仙宫云信息贴片节点（角色替换链按需环节）")
    ap.add_argument("project", help="项目目录")
    ap.add_argument("--source", default="", help="母版相对路径（默认按公共命名规范找成片）")
    ap.add_argument("--verify", action="store_true", help="只读验收已有贴片")
    ap.add_argument("--json", action="store_true", help="机器可读结果")
    args = ap.parse_args(argv)
    T = _tool()
    try:
        r = (T.verify(args.project, args.source) if args.verify
             else T.make(args.project, args.source))
        if args.json:
            print(json.dumps(r, ensure_ascii=False))
        else:
            print("[仙宫云贴片] 通过：%s（母版 %s → %s）" % (
                r.get("排法", "验收"), r.get("母版", ""), r["成片"]))
        return 0
    except Exception as e:
        print("[仙宫云贴片] 失败：%s" % e, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
