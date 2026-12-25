#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""广告策划案出口门禁（广告策略总监角色，单一职责）。

把广告策划规范（程序内置键 07 创意与发想 / 08 创意机制库，见 load_ad_spec.py）的硬判据程序化：
1. 主张分三档：每条主张标「资料明确/待核实/创意表达」，只有资料明确能进承诺位；
2. 一条片一个购买动机（功能/情绪/社交三选一），只允许一个主线；
3. 一条片解一个阻力（不知道/不相信/不需要/嫌麻烦/嫌贵/替代够用）；
4. 钩子就是第一句（独立成行、写进策划案首句位）；
5. 全片只用一个结构框架；
6. 每条卖点挂一条证据（参数/演示/对比/第三方）；
7. 专属性测试：品牌换同品类占位符后脚本是否仍成立，需显式给出结论。

程序即规则：判据全在本文件，策划案按模板填，退出 0=过、1=未过、2=参数错。
产物经 file_index 逻辑名读取（广告策划案.md）。
"""
import os
import sys
import json
import re
import importlib.util as _iu

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import ad_compliance as AC


def _fi_load():
    d = HERE
    for _ in range(8):
        c = os.path.join(d, "fxai-standard", "scripts", "file_index.py")
        if os.path.isfile(c):
            s = _iu.spec_from_file_location("ad_planning_fi", c)
            m = _iu.module_from_spec(s)
            s.loader.exec_module(m)
            return m
        d = os.path.dirname(d)
    return None


fi = _fi_load()
PLANNING = "广告策划案.md"

TIERS = ("资料明确", "待核实", "创意表达")
MOTIVES = ("功能", "情绪", "社交")
RESISTANCES = ("不知道", "不相信", "不需要", "嫌麻烦", "嫌贵", "替代够用")
FRAMEWORKS = ("钩子", "PAS", "AIDA", "BAB", "FAB", "4P")
EVIDENCES = ("参数", "演示", "对比", "第三方")


def _path(project):
    if fi:
        return fi.path(project, PLANNING)
    return os.path.join(project, PLANNING)


def _heading_sections(text):
    """按 ## 二级标题切段，返回 {标题: 正文}。"""
    sections, cur, buf = {}, None, []
    for line in text.splitlines():
        m = re.match(r"^##\s+(.+?)\s*$", line)
        if m:
            if cur:
                sections[cur] = "\n".join(buf)
            cur, buf = m.group(1).strip(), []
        elif cur:
            buf.append(line)
    if cur:
        sections[cur] = "\n".join(buf)
    return sections


def _find_section(sections, *keys):
    for h, body in sections.items():
        if any(k in h for k in keys):
            return body
    return ""


def audit(project):
    path = _path(project)
    if not os.path.isfile(path):
        return ["缺产物 %s" % PLANNING]
    text = open(path, encoding="utf-8").read().strip()
    if len(text) < 120:
        return ["广告策划案内容过短（<%d 字），未按模板填写" % 120]
    sec = _heading_sections(text)
    if not sec:
        return ["广告策划案缺 ## 结构段落，未按模板填写"]
    errs = []

    # 1. 主张三档
    claims = _find_section(sec, "主张", "档位")
    if not claims:
        errs.append("缺「主张档位」段：每条主张须标 资料明确/待核实/创意表达")
    else:
        rows = [l for l in claims.splitlines() if "|" in l and l.strip().startswith("|")]
        data_rows = [l for l in rows if not re.search(r"^\|[\s\-:|]+\|$", l.strip())
                     and "档位" not in l]
        if not data_rows:
            errs.append("主张档位表无数据行：至少列一条主张及其档位")
        for l in data_rows:
            if not any(t in l for t in TIERS):
                errs.append("主张未标三档之一（资料明确/待核实/创意表达）：%s" % l.strip()[:40])

    # 2. 唯一购买动机
    motive = _find_section(sec, "动机", "购买")
    if not motive:
        errs.append("缺「购买动机」段：功能/情绪/社交三选一")
    else:
        hit = [m for m in MOTIVES if re.search(r"动机[^\n]*%s|%s[^\n]*动机|主线[^\n]*%s" % (m, m, m), motive)]
        if not hit:
            errs.append("购买动机未明确取 功能/情绪/社交 之一")
        # 判据：主线只能一个（显式声明「唯一/主线」时其后不能并列第二个不同动机）
        decl = re.findall(r"(?:主线|唯一)[^\n]{0,12}(功能|情绪|社交)", motive)
        if len(set(decl)) > 1:
            errs.append("出现多个主线购买动机：%s；一条片只服务一个动机" % "、".join(set(decl)))

    # 3. 唯一阻力
    resist = _find_section(sec, "阻力")
    if not resist:
        errs.append("缺「主要阻力」段：不知道/不相信/不需要/嫌麻烦/嫌贵/替代够用 六选一")
    elif not any(r in resist for r in RESISTANCES):
        errs.append("阻力未取六类之一：%s" % "/".join(RESISTANCES))

    # 4. 钩子首句
    hook = _find_section(sec, "钩子")
    if not hook:
        errs.append("缺「钩子」段：钩子就是第一句，须独立写出")
    else:
        first = next((l.strip() for l in hook.splitlines()
                      if l.strip() and not l.strip().startswith(("|", ">"))), "")
        if not first or "首句" in first and len(first) < 6:
            errs.append("钩子句为空：须写出可删测试的第一句")

    # 5. 单一框架
    frame = _find_section(sec, "框架", "结构")
    if not frame:
        errs.append("缺「结构框架」段")
    else:
        hit = [f for f in FRAMEWORKS if f in frame]
        if not hit:
            errs.append("结构框架未选：钩子—主体—收口/PAS/AIDA/BAB/FAB/4P 选一")

    # 6. 卖点→证据链
    evidence = _find_section(sec, "证据", "卖点")
    if not evidence:
        errs.append("缺「卖点→证据链」段：每条卖点须挂一条可验证证据")
    else:
        rows = [l for l in evidence.splitlines() if l.strip().startswith("|")]
        # 跳过分隔行（|---|）与表头行（含"证据类型"），其余为数据行
        data_rows = [l for l in rows
                     if not re.search(r"^\|[\s\-:|]+\|$", l.strip())
                     and "证据类型" not in l]
        if not data_rows:
            errs.append("卖点证据表无数据行")
        for l in data_rows:
            if not any(e in l for e in EVIDENCES):
                errs.append("卖点未挂证据（参数/演示/对比/第三方）：%s" % l.strip()[:40])

    # 7. 专属性测试结论
    spec = _find_section(sec, "专属性")
    if not spec:
        errs.append("缺「专属性测试」段：品牌换占位符后是否仍成立须给结论")
    elif not re.search(r"(专属|成立|不成立|低|高|换机制|可用|通过)",
                       spec):
        errs.append("专属性测试未给结论（成立/不成立/可用/换机制）")

    # 8. 广告法合规（公用判据 ad_compliance.py，词表单一真相源）
    errs += AC.audit(text, project)

    return errs


def main():
    if len(sys.argv) < 2:
        print("用法：ad_planning_gate.py <项目目录>", file=sys.stderr)
        return 2
    project = sys.argv[1]
    errs = audit(project)
    if errs:
        print("[广告策划门禁] 未过：")
        for e in errs:
            print("  - " + e)
        return 1
    print("[广告策划门禁] PASS：三档主张/唯一动机/唯一阻力/钩子首句/单框架/证据链/专属性测试齐全")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
