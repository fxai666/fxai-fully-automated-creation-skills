#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""剧情 MV 逐镜表演任务门禁：校验分镜剧本的表演合规（narrative 模式）。

只验表演产物：每镜 act 非空 / 每镜 head 非空 / 无对口型措辞。
零越界：时间轴 / 总时长 / 每镜≤10s / 场景编排 / 续接链是 T4 场景设计门禁的职责，
本节点不复验、不代庖；分镜数不绑定音乐分段数。退出码 0=通过，1=违规，2=项目错误。

格式与门禁唯一事实源仍是 fxai-h3-video-prompt/h3_format_gate.py；
本脚本只做任务链里的快速前置校验，提示词提交前仍须过引擎 narrative 门禁。
"""
import os

# === 文件索引适配器：读写统一走 文件索引.json 映射（一次接线，改名只动字典）===
import importlib.util as _fi_util

def _fi_load():
    import os as _os
    d = _os.path.dirname(_os.path.abspath(__file__))
    for _ in range(6):
        c = _os.path.join(d, "fxai-standard", "scripts", "file_index.py")
        if _os.path.isfile(c):
            s = _fi_util.spec_from_file_location("file_index", c)
            m = _fi_util.module_from_spec(s); s.loader.exec_module(m)
            return m
        d = _os.path.dirname(d)
    raise RuntimeError("未找到 file_index.py")
fi = _fi_load()
# === /文件索引适配器 ===

import sys
import re

# 画面人物不对口型的措辞：出现在 act 即违规
MOUTH_WORDS = ("唇形跟随", "开口演唱", "对嘴", "口型同步", "张嘴唱", "(S1)")


def _read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def main():
    project = sys.argv[1] if len(sys.argv) > 1 else "."
    p = fi.path(project, "分镜剧本.md")
    if not os.path.isfile(p):
        print("缺少 分镜剧本.md", file=sys.stderr)
        return 2
    text = _read(p)
    blocks = re.split(r"(?m)^##\s+", text)[1:]
    errs = []
    for i, b in enumerate(blocks, 1):
        title = b.splitlines()[0].strip() if b.splitlines() else ""
        am = re.search(r"(?m)^-\s*act[：:]\s*(.+)$", b)
        hm = re.search(r"(?m)^-\s*head[：:]\s*(.+)$", b)
        if not am or not am.group(1).strip():
            errs.append("段 %d(%s) act 为空" % (i, title))
            continue
        act = am.group(1)
        if not hm or not hm.group(1).strip():
            errs.append("段 %d(%s) head 为空" % (i, title))
        for w in MOUTH_WORDS:
            if w in act:
                errs.append("段 %d(%s) act 含对口型措辞「%s」" % (i, title, w))
    if errs:
        print("[逐镜表演门禁] 未通过：")
        for e in errs:
            print("  - " + e)
        return 1
    print("[逐镜表演门禁] 通过：%d 镜，act/head 齐备、无对口型措辞" % len(blocks))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
