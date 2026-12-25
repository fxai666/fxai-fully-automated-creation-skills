#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""AI军团通用审计引擎：启动时加载角色能力数据文件，按数据里的专业能力对产物审查。

程序即文档：角色的职责/边界/判据全部在 data/roles/<角色名>.json，
本程序不读、也不产任何 MD 手册。对外取数一律走下面的公开接口：
  --contract                       打印本程序的输入/输出/退出码规范（JSON）
  --describe --role <角色名>        打印该角色完整职责数据（JSON）
  --capabilities --role <角色名>    打印已装载的专业能力（人读）
  --profile --role <角色名>         打印该角色的能力画像（能力/经验/工具/知识/软技能/分级，JSON）
  --audit-spec --role <角色名>      打印该角色的审核规范（审什么/判据/通过拒发/放行交接，JSON）
  --list                           列出已建档角色
  <项目目录> --role <角色名>        执行审查，以角色署名出结论
职责单一：只读产物与能力数据，按数据判据审查，只出结论；不改任何产物。
"""
import os
import re
import sys
import io
import json
import argparse

# 程序对外公开的输入/输出契约——调用方据此取数，不读任何 MD 文档。
CONTRACT = {
    "程序": "role_audit.py",
    "职责": "AI军团通用审计引擎：加载角色能力数据，按数据判据审产物，只出结论不改产物",
    "对外方法": {
        "契约自述": "python role_audit.py --contract",
        "角色完整数据": "python role_audit.py --describe --role <角色名>",
        "已装载能力": "python role_audit.py --capabilities --role <角色名>",
        "能力画像": "python role_audit.py --profile --role <角色名>（JSON：能力/经验/工具/行业知识/软技能/分级）",
        "审核规范": "python role_audit.py --audit-spec --role <角色名>（JSON：门禁类型/审核对象/清单判据/三级结论/拒发/放行交接）",
        "角色清单": "python role_audit.py --list",
        "执行审查": "python role_audit.py <项目目录> --role <角色名>"
    },
    "输入": {
        "角色数据": "data/roles/<角色名>.json（程序强制加载，缺文件拒绝运行）",
        "产物": "由角色数据的 审查产物 字段定位（需求理解.md / 分镜剧本.md / 六段式提示词.md 等）",
        "项目目录": "位置参数，含产物的项目根目录"
    },
    "输出": {
        "--contract/--describe": "stdout 输出 JSON（UTF-8 / indent=2），供程序直接解析",
        "--list/--capabilities/审查": "stdout 人类可读结论，以角色署名为前缀",
        "退出码": {
            "0": "通过或查询成功",
            "1": "程序判据命中错误（必须修改）",
            "2": "配置错误或用法错误"
        }
    },
    "真相源": "角色职责/边界/判据全在 data/roles/<角色名>.json；本程序即文档，不产 MD",
}

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, ".."))
DATA = os.path.join(ROOT, "data", "roles")

# 待建档角色：当前 AI军团已覆盖剧情 MV 与广告片全链各环节，无待建角色。
# 广告链具名角色：广告需求分析师 / 广告策略总监 / 广告文案（见广告程序规范键 09：load_ad_spec.py 09）。
# 新增产线环节时在此登记尚未落 data/roles/*.json 的岗位名。
PENDING = ()


class ConfigError(Exception):
    pass


def list_roles():
    if not os.path.isdir(DATA):
        return {}
    return {fn[:-5]: os.path.join(DATA, fn)
            for fn in sorted(os.listdir(DATA)) if fn.endswith(".json")}


def load_role(role):
    roles = list_roles()
    if role not in roles:
        raise ConfigError("角色「%s」未建档；已建档：%s；待建档：%s"
                          % (role, "、".join(roles) or "无", "、".join(PENDING)))
    path = roles[role]
    try:
        with io.open(path, encoding="utf-8") as f:
            cfg = json.load(f)
    except (IOError, ValueError) as e:
        raise ConfigError("角色能力数据读取失败「%s」：%s" % (path, e))
    need = ("角色", "署名", "产物类型", "审查产物", "专业能力", "词表", "规则")
    missing = [k for k in need if k not in cfg]
    if missing:
        raise ConfigError("角色能力数据「%s」缺键：%s" % (role, "、".join(missing)))
    ids = [c.get("id") for c in cfg["专业能力"]]
    for r in cfg["规则"]:
        if r.get("能力") not in ids:
            raise ConfigError("规则「%s」引用了未定义能力「%s」" % (r.get("id"), r.get("能力")))
    return cfg


def _read(p):
    with io.open(p, encoding="utf-8") as f:
        return f.read()


def find_artifact(project, cfg):
    name = cfg["审查产物"]
    if os.path.isfile(os.path.join(project, name)):
        return os.path.join(project, name)
    candidates = []
    for root, dirs, files in os.walk(project):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for fn in files:
            # 备份/临时稿不是正式产物：门禁读 .bak 会拿旧稿假审，属断链，必须跳过。
            low = fn.lower()
            if ".bak" in low or "备份" in fn or low.endswith((".tmp", ".old")):
                continue
            if name in fn or (name.endswith(".md") and name[:-3] in fn):
                candidates.append(os.path.join(root, fn))
    if not candidates:
        return None
    # 同名命中取文件名最短的（正式产物通常比带序号/说明的副本短），据此排除历史稿。 # std:allow
    candidates.sort(key=lambda p: (len(os.path.basename(p)), p))
    return candidates[0]


def parse_shots(path, cfg):
    if cfg["产物类型"] != "storyboard":
        raise ConfigError("暂不支持的产物类型：%s" % cfg["产物类型"])
    shots = []
    for block in re.split(r"(?m)^##\s+", _read(path))[1:]:
        def g(key):
            m = re.search(r"(?m)^-\s*%s[：:]\s*(.+)$" % key, block)
            return m.group(1).strip() if m else ""
        shot = {f: g(f) for f in cfg["字段"]}
        shot["title"] = block.splitlines()[0].strip() if block.splitlines() else ""
        # 场景分组：供「同场戏运镜不重复」判据用。分镜剧本里「引用场景图：N」标识同一场戏。
        # 与 cfg["字段"] 解耦（不写进角色数据字段表），多解析一个内部键不影响其它角色。
        _ref = re.search(r"(?m)^引用场景图[：:]\s*(\d+)", block)
        shot["_ref"] = int(_ref.group(1)) if _ref else None
        shots.append(shot)
    return shots


def _has_en(text, words):
    t = text or ""
    for phrase in words.get("英文例外", []):
        if phrase in ("<Subject N>", "<Picture N>"):
            t = re.sub(r"<(?:Subject|Picture)\s*\d+>", "", t)
        elif phrase == "At MM:SS.mmm":
            t = re.sub(r"At\s+\d{2}:\d{2}\.\d{3}", "", t)
        elif phrase == "[Shot N]":
            t = re.sub(r"\[Shot\s*\d+\]", "", t)
        else:
            t = t.replace(phrase, "")
    return bool(re.search(r"[A-Za-z]{2,}", t))


def _primary_move(cam, words):
    """从一条 cam 里提取主运镜，归一到语义类。

    一条 cam 形如「中景，镜头沿田垄向前平移」——取其中出现的运镜词，
    归一到「推/拉/横移/升降/环绕/跟随/摇/固定」类；同类近义词（平移/横移/侧移）
    归到同一类，供「同场戏相邻镜运镜同类即拦」判据比对。 # std:allow
    返回 (归一类, 原词)；无可识别运镜返回 ("", "")。
    """
    groups = words.get("运镜归一", {})   # {归一类: [近义词...]}
    for cat, synonyms in groups.items():
        for w in synonyms:
            if w in (cam or ""):
                return cat, w
    # 词表未配置时回落到「主运镜」逐词
    for w in words.get("主运镜", []):
        if w in (cam or ""):
            return w, w
    return "", ""


def check_rule(rule, shots, words):
    rid = rule["id"]
    fields = rule.get("字段", [])
    opinion = rule.get("意见", "")
    hits = []

    if rid == "no_multi_segment":
        for i, s in enumerate(shots, 1):
            for f in fields:
                if "｜" in s.get(f, "") or "|" in s.get(f, ""):
                    hits.append("镜%d %s 把一镜切成多段——%s" % (i, f, opinion))

    elif rid == "no_consecutive_closeup":
        cu = words.get("特写", [])
        for i in range(1, len(shots)):
            if (any(w in shots[i]["cam"] for w in cu)
                    and any(w in shots[i - 1]["cam"] for w in cu)):
                hits.append("镜%d 与上一镜连续特写——%s" % (i + 1, opinion))

    elif rid == "closeup_ratio":
        cu = words.get("特写", [])
        n = sum(1 for s in shots if any(w in s["cam"] for w in cu))
        if shots and n / len(shots) > float(rule.get("上限", 0.34)):
            hits.append("全片 %d/%d 镜是特写——%s" % (n, len(shots), opinion))

    elif rid == "camera_move":
        moves = words.get("运镜", [])
        primary = words.get("主运镜", [w for w in moves if w not in ("手持", "变焦", "甩", "固定")])
        for i, s in enumerate(shots, 1):
            cam = s.get("cam", "")
            if cam and not any(w in cam for w in moves):
                hits.append("镜%d cam 没写运镜——%s" % (i, opinion))
            if len([w for w in primary if w in cam]) >= 3:
                hits.append("镜%d cam 堆了多个主运镜——%s" % (i, opinion))

    elif rid == "adjacent_move_variety":
        # 同一场戏（同一引用场景图）内的相邻镜，主运镜相同/相近即拦。 # std:allow
        # 依据 fxai-directing-design/rules_data.py 02 册「相邻镜头避免同机位同景别硬切；
        # 只换距离或角度优先用运镜而非切镜」+ 摄影指导「运镜有动机、一镜一主运镜」。
        # 一场戏本来就是同一空间切开演，连着两镜用同一/相近运镜＝镜头语言没换挡，
        # 观众会觉得是同一个镜头被截断（用户 2026-12-17 反馈「一个场景里运镜用了好几个相同的」）。
        groups = {}   # 场景图号 -> [(镜号, 归一类, 原词)]
        for i, s in enumerate(shots, 1):
            ref = s.get("_ref")
            if ref is None:
                continue
            cat, w = _primary_move(s.get("cam", ""), words)
            groups.setdefault(ref, []).append((i, cat, w))
        seen = set()
        for ref, members in groups.items():
            by_cat = {}
            for no, cat, w in members:
                if cat:
                    by_cat.setdefault(cat, []).append((no, w))
            for cat, uses in by_cat.items():
                if len(uses) < 2:
                    continue
                nos = "、".join("镜%d「%s」" % (no, w) for no, w in uses)
                key = (ref, cat)
                if key in seen:
                    continue
                seen.add(key)
                hits.append("场景图%s 内 %s 用了同类运镜「%s」——%s"
                            % (ref, nos, cat, opinion))

    elif rid == "light_words":
        for i, s in enumerate(shots, 1):
            camf = s.get("camf", "")
            if camf and not any(w in camf for w in words.get("光影", [])):
                hits.append("镜%d camf 没写可见光影——%s" % (i, opinion))

    elif rid == "degradation_ban":
        for i, s in enumerate(shots, 1):
            body = " ".join(s.get(f, "") for f in fields)
            for w in words.get("姿态词", []):
                if w in body:
                    hits.append("镜%d 出现姿态词「%s」——%s" % (i, w, opinion))
                    break

    elif rid == "chinese_only":
        for i, s in enumerate(shots, 1):
            for f in fields:
                if _has_en(s.get(f, ""), words):
                    hits.append("镜%d %s 出现英文叙述——%s" % (i, f, opinion))

    elif rid == "title_act_mismatch":
        table = words.get("标题动作词表", {})
        for i, s in enumerate(shots, 1):
            title, act = s.get("title", ""), s.get("act", "")
            for kw, expected in table.items():
                if kw in title and not any(w in act for w in expected):
                    hits.append("镜%d 标题「%s」与画面动作不符——%s" % (i, kw, opinion))
                    break

    else:
        raise ConfigError("能力数据登记了未知判据 id：%s（引擎无对应实现）" % rid)

    return hits


def audit(project, cfg):
    path = find_artifact(project, cfg)
    if not path:
        return cfg, ["缺 %s——%s无产物可审" % (cfg["审查产物"], cfg["角色"])], [], [], []
    shots = parse_shots(path, cfg)
    if not shots:
        return cfg, ["%s 没解析到任何镜头" % cfg["审查产物"]], [], [], []
    errs, review, escalate, by_cap = [], [], [], {}
    for rule in cfg["规则"]:
        hits = check_rule(rule, shots, cfg["词表"])
        if not hits:
            continue
        by_cap.setdefault(rule["能力"], []).extend(hits)
        errs.extend(hits)
    for item in cfg.get("人工复核项", []):
        for h in check_rule(item, shots, cfg["词表"]):
            review.append((item["能力"], h))
    for item in cfg.get("上报项", []):
        for h in check_rule(item, shots, cfg["词表"]):
            escalate.append((item["目标角色"], h))
    return cfg, errs, review, escalate, by_cap


def main():
    ap = argparse.ArgumentParser(description="AI军团角色评审引擎（能力数据驱动）")
    ap.add_argument("project", nargs="?", help="项目目录")
    ap.add_argument("--role", help="要用哪个角色审（角色名）")
    ap.add_argument("--list", action="store_true", help="列出已建档角色")
    ap.add_argument("--capabilities", action="store_true", help="列出该角色已装载的专业能力")
    ap.add_argument("--contract", action="store_true", help="打印本程序对外输入/输出契约（JSON）")
    ap.add_argument("--describe", action="store_true", help="打印指定角色的完整职责规范数据（JSON）")
    ap.add_argument("--profile", action="store_true", help="打印指定角色的能力画像（JSON）")
    ap.add_argument("--audit-spec", action="store_true", help="打印指定角色的审核规范（JSON）")
    args = ap.parse_args()

    try:
        # --contract 自述：调用方据此取数，不读任何 MD 文档
        if args.contract:
            print(json.dumps(CONTRACT, ensure_ascii=False, indent=2))
            return 0

        roles = list_roles()
        if args.list:
            print("[AI军团] 已加载角色能力数据：")
            for r, path in roles.items():
                c = load_role(r)
                print("  - %s：%d 项专业能力 / %d 条判据（%s）"
                      % (r, len(c["专业能力"]), len(c["规则"]), c["署名"]))
            print("[AI军团] 待建档：%s" % "、".join(PENDING))
            return 0

        role = (args.role or "").strip()
        if not role:
            print("必须 --role 指定角色；用 --list 查看已建档角色", file=sys.stderr)
            return 2
        cfg = load_role(role)

        # --describe：吐出该角色完整职责规范（原本写在 MD 手册里的内容全在这里）
        if args.describe:
            print(json.dumps(cfg, ensure_ascii=False, indent=2))
            return 0

        # --profile：能力画像（全网查证的现实岗位能力/经验/工具/知识/软技能/分级）
        if args.profile:
            print(json.dumps(cfg.get("能力画像", {}), ensure_ascii=False, indent=2))
            return 0

        # --audit-spec：审核规范（门禁岗审什么/按什么判据/通过拒发/放行交接）
        if args.audit_spec:
            print(json.dumps(cfg.get("审核规范", {}), ensure_ascii=False, indent=2))
            return 0

        if args.capabilities:
            print("%s %s · 已装载 %d 项专业能力"
                  % (cfg["署名"], cfg["角色"], len(cfg["专业能力"])))
            for c in cfg["专业能力"]:
                print("  [%s] %s" % (c["id"], c["名称"]))
                print("      依据：%s" % c["专业依据"])
                print("      审什么：%s" % c["审什么"])
                print("      怎么查：%s" % c["怎么查"])
            return 0

        if not args.project or not os.path.isdir(args.project):
            print("用法：role_audit.py <项目目录> --role <角色名>", file=sys.stderr)
            return 2

        cfg, errs, review, escalate, by_cap = audit(args.project, cfg)
        sign = cfg["署名"]
        active = "、".join(c["名称"] for c in cfg["专业能力"] if c["id"] in by_cap) or "无命中"
        print("%s 已装载 %d 项专业能力，本次程序判据命中：%s"
              % (sign, len(cfg["专业能力"]), active))
        manual = [c for c in cfg["专业能力"] if c["怎么查"].startswith("人工审片项")]
        if manual:
            print("%s 人工审片项（按专业口径逐条核，判定不达标即错误）：" % sign)
            for c in manual:
                print("  · %s：%s" % (c["名称"], c["审什么"]))
        if review:
            print("%s 人工复核项（程序扫描交人判定，判定不成立即错误）：" % sign)
            for cap_id, text in review:
                print("  · " + text)
        if escalate:
            chain = " → ".join(x["角色"] for x in cfg.get("上报链", []))
            print("%s 上报项 %d 条（不属本职，程序透传上级审核，本角色不代改）：" % (sign, len(escalate)))
            for target, text in escalate:
                print("  ↗ 交【%s】审核：%s" % (target, text))
            if chain:
                print("     上报链：%s → %s" % (cfg["角色"], chain))
        if errs:
            print("%s 错误 %d 条（必须修改）：" % (sign, len(errs)))
            for e in errs:
                print("  - " + e)
            return 1
        print("%s 程序判据全部合格；人工项由评审人按上述口径判定后结论生效" % sign)
        return 0

    except ConfigError as e:
        print("[AI军团] %s" % e, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
