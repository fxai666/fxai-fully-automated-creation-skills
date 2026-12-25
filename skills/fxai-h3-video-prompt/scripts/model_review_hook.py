#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""全管线模型复核统一挂载点（2026-12-23 用户定稿）。

各管线 task_entry.py 的语义环节 gate 直接挂这一条：
  python model_review_hook.py <项目目录> <review_id> [--input <文件/目录/glob> ...]
                              [--spec-file <规范.md> ...]

机制（与短剧 drama_gate.py 同一套，程序不做语义判断）：
  1) prepare  把「规范全文 + 检查清单 + 本次输入内容」打包成复核任务包；
  2) 模型     读任务包按规范逐项判断，填写复核结论.json；
  3) verify   只验指纹/覆盖度/verdict/反模板盖章，缺结论或有 fail 即阻断门禁。

review_id 隔离不同环节的证据（如 mv_blueprint / mv_h3_prompt / ad_script），
镜头数、文件名、项目名、规则词表一律不写死。
"""
import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import model_review_gate as MRG  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser(description="全管线模型复核门禁挂载点")
    ap.add_argument("project", help="项目目录")
    ap.add_argument("review_id", help="复核证据隔离标识（如 mv_storyboard / ad_script）")
    ap.add_argument("--input", action="append", default=[], dest="inputs",
                    help="复核输入（文件/目录/glob），可重复；留空自动扫描项目根")
    ap.add_argument("--spec-file", action="append", default=[], dest="spec_files",
                    help="追加本管线规范全文（自然语言规则文档），可重复")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)

    rc = MRG.prepare(a.project, profile="general", inputs=a.inputs,
                     spec_files=a.spec_files, review_id=a.review_id)
    if rc:
        return rc
    return MRG.verify(a.project, as_json=a.json, review_id=a.review_id)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
