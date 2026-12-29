#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""广告链供料层加载器（程序化，替代翻任何供料手册）。

供料数据按单一职责拆在 feeders/ 下：14 环节各一份（只声明本环节消费的物料），
外加一份 _common_locks.py（跨环节共用的 5 类锁）。本加载器动态扫描聚合，
是唯一对外出口，本身不含任何供料正文。

公共供料层（表演/导演/图片设计等）仍走 fxai-standard/scripts/feeder_registry.py；
环节 feeders 里的 PUBLIC_FEEDS 只登记"本环节要读该层的哪份资料"。

用法：
  python load_ad_feed.py --list                 # 列全部环节/角色/物料数
  python load_ad_feed.py --feeds-for planning   # 某环节全部供料（含公共锁+公共层引用）
  python load_ad_feed.py --locks                # 公共锁定义
  python load_ad_feed.py --role-map             # 环节→角色映射
  python load_ad_feed.py --for-stage script     # 给 chain_run 用的一行加载命令
  python load_ad_feed.py --validate             # 自检：环节齐、锁引用有效、role 与链一致
退出码：0 成功 / 1 自检失败 / 2 用法错。
"""
import argparse
import importlib.util as _iu
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_DIR = os.path.dirname(HERE)
FEED_DIR = os.path.join(SKILL_DIR, "feeders")
_STD = os.path.dirname(SKILL_DIR)
if _STD not in sys.path:
    sys.path.insert(0, os.path.join(_STD, "fxai-standard", "scripts"))
import video_chain_naming as NAMING

STAGES = list(NAMING.COMMON.keys())


def _load(path, name):
    s = _iu.spec_from_file_location(name, path)
    m = _iu.module_from_spec(s)
    s.loader.exec_module(m)
    return m


def _scan():
    stages, common = {}, None
    if not os.path.isdir(FEED_DIR):
        raise RuntimeError("供料数据目录不存在：%s" % FEED_DIR)
    for fn in sorted(os.listdir(FEED_DIR)):
        if not fn.endswith(".py") or fn.startswith("__") or fn.startswith("_py"):
            continue
        m = _load(os.path.join(FEED_DIR, fn), "_feed_" + fn[:-3])
        key = getattr(m, "KEY", None)
        if key == "_common_locks":
            common = m
        elif key:
            stages[key] = m
    return stages, common


STAGES_DATA, COMMON = _scan()
LOCKS = COMMON.LOCKS if COMMON else {}


def _j(obj):
    return json.dumps(obj, ensure_ascii=False, indent=2)


def canon(stage):
    return NAMING.standard_id(stage) or stage


def feeds_for(stage):
    stage = canon(stage)
    if stage not in STAGES_DATA:
        raise RuntimeError("环节 %r 无供料数据（可用 %s）" % (stage, ", ".join(sorted(STAGES_DATA))))
    m = STAGES_DATA[stage]
    out = {
        "环节": stage, "名称": m.LABEL, "角色": m.ROLE, "角色数据": m.ROLE_DATA,
        "本环节物料": m.FEEDS,
        "消费的公共锁": [
            {"锁id": lk, "名称": LOCKS.get(lk, {}).get("名称", lk),
             "取值来源": LOCKS.get(lk, {}).get("取值来源", "")}
            for lk in m.LOCKS_USED
        ],
        "消费的公共供料层": m.PUBLIC_FEEDS,
        "上游交接": m.HANDOFF_IN,
        "下游交接": m.HANDOFF_OUT,
    }
    return out


def role_map():
    return {s: STAGES_DATA[s].ROLE for s in STAGES if s in STAGES_DATA}


def validate():
    errs = []
    missing = [s for s in STAGES if s not in STAGES_DATA]
    if missing:
        errs.append("缺环节供料数据：%s" % ", ".join(missing))
    extra = [s for s in STAGES_DATA if s not in STAGES]
    if extra:
        errs.append("多出未登记环节：%s" % ", ".join(extra))
    for s, m in STAGES_DATA.items():
        std = NAMING.standard(s)
        if std and (m.KEY != std["id"] or m.LABEL != std["name"]):
            errs.append("%s 命名与统一真源不一致：供料层 %s/%s / 真源 %s/%s"
                        % (s, m.KEY, m.LABEL, std["id"], std["name"]))
        for fld in ("LABEL", "ROLE", "ROLE_DATA", "FEEDS", "HANDOFF_IN", "HANDOFF_OUT"):
            if not hasattr(m, fld):
                errs.append("%s 缺字段 %s" % (s, fld))
        for feed in m.FEEDS:
            for k in ("物料", "类别", "来源", "用途"):
                if k not in feed:
                    errs.append("%s 物料条目缺 %s" % (s, k))
        # 3. 锁引用有效
        for lk in m.LOCKS_USED:
            if lk not in LOCKS:
                errs.append("%s 引用了不存在的公共锁 %s" % (s, lk))
    # 4. 公共锁必须被 ≥2 环节消费（否则不该在公共层）
    if not COMMON:
        errs.append("缺 _common_locks.py")
    for lk, d in LOCKS.items():
        n = sum(1 for m in STAGES_DATA.values() if lk in m.LOCKS_USED)
        if n < 2:
            errs.append("公共锁 %s 只被 %d 个环节消费，应在环节数据而非公共层" % (lk, n))
    # 5. role 与任务链默认值一致（静态解析 ad_init.py 的 DEFAULT_ROLE 字面量，零副作用）
    import re
    src = open(os.path.join(HERE, "ad_init.py"), encoding="utf-8").read()
    m = re.search(r"DEFAULT_ROLE\s*=\s*\{(.*?)\}", src, re.S)
    default_roles = dict(re.findall(r'"(\w+)"\s*:\s*"([^"]+)"', m.group(1))) if m else {}
    if not default_roles:
        errs.append("无法从 ad_init.py 解析 DEFAULT_ROLE")
    for s, role in role_map().items():
        if s in default_roles and default_roles[s] != role:
            errs.append("%s 角色不一致：供料层 %s / 任务链 %s" % (s, role, default_roles[s]))
    return errs


def cmd_list():
    print("== 广告链供料层：%d 环节（每环节独立数据文件）==" % len(STAGES))
    for s in STAGES:
        m = STAGES_DATA.get(s)
        if not m:
            print("%-12s 缺失" % s)
            continue
        print("%-12s %-8s 角色=%-8s 物料=%d 公共锁=%d 公共层=%d"
              % (s, m.LABEL, m.ROLE, len(m.FEEDS), len(m.LOCKS_USED), len(m.PUBLIC_FEEDS)))
    print("== 公共锁（跨环节共用）==")
    for lk, d in LOCKS.items():
        print("%-18s %s" % (lk, d["名称"]))


def main():
    p = argparse.ArgumentParser(description="广告链供料层加载器（程序化）")
    p.add_argument("--list", action="store_true", help="列全部环节/角色/物料数")
    p.add_argument("--feeds-for", metavar="环节id", help="输出某环节全部供料")
    p.add_argument("--locks", action="store_true", help="输出公共锁定义")
    p.add_argument("--role-map", action="store_true", help="输出环节→角色映射")
    p.add_argument("--for-stage", metavar="环节id", help="输出给 chain_run 用的一行加载命令")
    p.add_argument("--stamp", nargs=2, metavar=("环节id", "项目根"), help="写供料加载凭据")
    p.add_argument("--check-stamp", nargs=2, metavar=("环节id", "项目根"), help="验供料加载凭据")
    p.add_argument("--validate", action="store_true", help="自检：环节齐/锁引用有效/role 与链一致")
    a = p.parse_args()
    if a.stamp or a.check_stamp:
        import hashlib
        sid, proj = (a.stamp or a.check_stamp)
        sid = canon(sid)
        if sid not in STAGES_DATA:
            print("环节 %r 无供料数据" % sid, file=sys.stderr)
            return 1
        d = os.path.join(proj, ".workbuddy")
        if not os.path.isdir(d):
            os.makedirs(d)
        path = os.path.join(d, "ad-feed-loaded-%s.json" % sid)
        payload = json.dumps(feeds_for(sid), ensure_ascii=False, sort_keys=True)
        fp = hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]
        if a.stamp:
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(json.dumps({"stage": sid, "fingerprint": fp,
                                    "source": "load_ad_feed.py"}, ensure_ascii=False, indent=2) + "\n")
            print("已写供料加载凭据：" + path)
            return 0
        if not os.path.isfile(path):
            print("FAIL 缺供料凭据 %s —— 先跑 --stamp" % path, file=sys.stderr)
            return 1
        got = json.load(open(path, encoding="utf-8")).get("fingerprint")
        if got != fp:
            print("FAIL 供料指纹不一致（重跑 --stamp）：%s / %s" % (got, fp), file=sys.stderr)
            return 1
        print("PASS 环节 %s 供料已加载，指纹 %s" % (sid, fp))
        return 0
    if a.list:
        cmd_list()
        return 0
    if a.feeds_for:
        print(_j(feeds_for(a.feeds_for)))
        return 0
    if a.locks:
        print(_j(LOCKS))
        return 0
    if a.role_map:
        print(_j(role_map()))
        return 0
    if a.for_stage:
        sid = canon(a.for_stage)
        if sid not in STAGES_DATA:
            print("环节 %r 无供料数据" % a.for_stage, file=sys.stderr)
            return 1
        print("python \"%s\" --feeds-for %s" % (os.path.join(HERE, "load_ad_feed.py"), sid))
        return 0
    if a.validate:
        errs = validate()
        if errs:
            print("FAIL 供料层自检：")
            for e in errs:
                print("  - " + e)
            return 1
        print("PASS 供料层自检：%d 环节齐全、命名与统一真源一致、物料字段完整、锁引用有效、公共锁均≥2环节共用、role 与任务链一致" % len(STAGES))
        return 0
    p.print_help()
    return 2


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
