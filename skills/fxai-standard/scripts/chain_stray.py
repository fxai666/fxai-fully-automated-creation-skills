#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""越权落盘门禁：项目根目录的每个文件都必须是任务链程序承认的产物，否则一票否决。

用法：
  python chain_stray.py <项目>            # 扫描，越权退出 1，干净退出 0
  python chain_stray.py <项目> --json     # 机器可读结果

判定来源（合法集合）：
  - 立项证据：任务链.json + 文件索引.json 必须存在；缺任一即判「未经立项程序生成」
  - 文件索引.json 的值（物理名）：逻辑名一旦映射，只认物理名，裸逻辑名文件判越权
  - 任务链各节点 outputs（最终交付物）与 intermediates（程序中间产物）声明的文件（取 basename，经同一映射转物理名）
  - 锚点白名单：程序自身写入的配置/状态 json
  - 交付验收：<序号>_<任务名>_交付验收.md
子目录（图片/音乐/video/doc/_tmp 等）内部不查，只查项目根一级文件。
退出码：0 干净 / 1 有越权文件 / 2 项目错误。
"""
import json
import os
import re
import sys

import file_index as fi

ANCHOR_JSON = {
    "任务链.json", "返修链.json", "制作.json", "project_def.json",
    "文件索引.json", "meta.json", "交付清单.json", "需求确认.json",
    "音频审核确认.json", "上报记录.json", "封面.json", "歌词时间轴.json",
    "全局配置快照.json", "项目档案.json", "字幕.json", "配乐规格.json", "lines_data.json",
    # fxai_project.py 生成的清单与项目记忆（交付门禁要求，程序产物非裸落盘）
    "_fxai_project.json", "_fxai_memory.md",
    "需求.md", "runtime.生成服务地址", "runtime.fxai_outputdir",
}
# 本地预览服务生成的临时预览页（服务 start 生成、finish 清理），是合法产物。
PREVIEW_PAGES = {"预览.html", "预览_平台版.html", "公众号版.html", "平台版.html", "编排总览.html"}
# 创意层＝上游通用供料层 → 各产线任务链的正式交接物（全管线通用，经 需求.md 注入）
# creative_entry.render 生成、creative_launch 随行注入；四管线同目录或按歌名另建目录均收录
CREATIVE_HANDOFF = {"创意方案包.md", "产线派单卡.md", "创意开发.json"}
# 商品供料层（fxai-ecommerce-video/ecommerce_feed.py build）落项目根的带货交接物
ECOMMERCE_HANDOFF = {"商品档案.json", "商品供料包.json"}
DANCE_HANDOFF = {"舞蹈供料包.json"}
# 短剧门禁从项目根自动加载 run_ep*.py；渲染提交回执 epNN_pid.txt 也是程序锚点。
RUN_SCRIPT_RE = re.compile(r"^run_ep\d+\.py$")
PID_RE = re.compile(r"^ep\d+_pid\.txt$")
DELIVERY_RE = re.compile(r"^\d+_.*_交付验收\.md$")
ORIGINAL_VIDEO_RE = re.compile(r"^原版_\d+x\d+\.mp4$")
OS_FILES = {"Thumbs.db", "desktop.ini"}


def _load_chain(project):
    p = os.path.join(project, "任务链.json")
    if not os.path.isfile(p):
        return None
    try:
        return json.load(open(p, encoding="utf-8"))
    except (OSError, ValueError):
        return None


def scan(project):
    """返回 (越权条目列表, 结构性问题列表)。"""
    problems = []
    chain = _load_chain(project)
    idx_path = os.path.join(project, "文件索引.json")
    if chain is None:
        problems.append("缺 任务链.json：项目未经 story_init 立项程序生成")
    if not os.path.isfile(idx_path):
        problems.append("缺 文件索引.json：产物未按命名规范登记")
    if problems:
        return [], problems

    idx = fi.load(project)
    # 唯一判据：逻辑名 → 物理名映射后的物理名。逻辑名已映射时只认物理名，
    # 裸落盘的逻辑名文件（如手工导出的 六段式提示词.md）必须判越权。
    legal = (set(fi.legal_physical_names(project)) | set(ANCHOR_JSON)
             | set(CREATIVE_HANDOFF) | set(ECOMMERCE_HANDOFF) | set(DANCE_HANDOFF))
    for t in chain.get("tasks") or []:
        # 最终交付物与程序中间产物都算「程序承认的产物」，都进越权白名单；
        # 区别在交付清单只列 outputs（见 chain_run._write_delivery_manifest）。
        # 任务链里写的是逻辑名，必须经同一映射转物理名后才进白名单。
        for key in ("outputs", "intermediates"):
            for o in t.get(key) or []:
                base = os.path.basename(str(o))
                legal.add(os.path.basename(fi.resolve(project, base)))
    try:
        mk = json.load(open(os.path.join(project, "制作.json"), encoding="utf-8"))
        vs = mk.get("video_size") or []
        if len(vs) == 2:
            w, h = str(vs[0]), str(vs[1])
            legal = {x.replace("<宽>", w).replace("<高>", h) for x in legal}
    except Exception:
        pass

    strays = []
    for name in sorted(os.listdir(project)):
        p = os.path.join(project, name)
        if not os.path.isfile(p):
            continue
        if ORIGINAL_VIDEO_RE.match(name):
            continue
        if name in legal:
            continue
        if name in PREVIEW_PAGES or name in OS_FILES:
            continue
        if RUN_SCRIPT_RE.match(name) or PID_RE.match(name):
            continue
        if DELIVERY_RE.match(name):
            continue
        strays.append(name)
    return strays, problems


def main():
    argv = list(sys.argv[1:])
    as_json = "--json" in argv
    argv = [a for a in argv if a != "--json"]
    if len(argv) < 1 or not os.path.isdir(argv[0]):
        print("用法：chain_stray.py <项目> [--json]", file=sys.stderr)
        return 2
    project = argv[0]
    strays, problems = scan(project)
    if as_json:
        print(json.dumps({"strays": strays, "problems": problems,
                          "ok": not strays and not problems}, ensure_ascii=False))
    else:
        for x in problems:
            print("[越权] %s" % x, file=sys.stderr)
        for name in strays:
            print("[越权] 根目录裸落盘文件：%s（不在文件索引/任务链产物/锚点白名单）"
                  % name, file=sys.stderr)
        if strays or problems:
            print("[越权] 一票否决：共 %d 个越权文件、%d 个结构问题；"
                  "删掉手工文件或用立项/产物程序重新生成" % (len(strays), len(problems)),
                  file=sys.stderr)
        else:
            print("[越权] 通过：根目录 %d 个文件均为任务链承认的产物"
                  % len([f for f in os.listdir(project)
                         if os.path.isfile(os.path.join(project, f))]))
    return 1 if (strays or problems) else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
