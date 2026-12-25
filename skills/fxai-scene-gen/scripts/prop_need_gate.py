# -*- coding: utf-8 -*-
"""道具需求门禁：设计用到、但场景白名单里没有的道具，必须单独出道具图并挂链。

判定链（用户 2026-12-22 定）：
  设计层扫出「必须用的道具」→ 对照场景规格白名单 →
    · 场景里已写进去的（如断剑残碑）→ 随场景图走，不单独出图；
    · 场景里没有的（如人物手持剑）→ 必须单独生成道具参考图 + 挂进 H3 多参考。

这样从根上杜绝「道具只靠文字描述 → 打斗中途武器消失」。

用法（CLI）：
  python prop_need_gate.py --series-root <系列根> --shots <shots.py或json> \
      [--prop-index <道具清单.json>] [--strict]
  --strict 时缺道具图即退出码 1（门禁拦）；默认只打印判定供人工看。
"""
from __future__ import print_function

import argparse
import ast
import io
import json
import os
import re
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
for _p in (_HERE, os.path.join(os.path.dirname(_HERE), "fxai-short-drama"),
           os.path.join(os.path.dirname(_HERE), "fxai-standard", "scripts")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

try:
    import prop_spec_data as _PSD
except ImportError:
    _PSD = None

# 判据全部来自 prop_spec_data（唯一真源），门禁不另抄一套。
def _p(attr, default=()):
    return getattr(_PSD, attr, default) if _PSD else default

PROP_ACTION_WORDS = tuple(_p("INTERACTION_VERBS")) + tuple(_p("INTERACTION_CONTACTS"))
STATIC_SIGNALS = tuple(_p("STATIC_SCENE_SIGNALS"))
PROP_CANON = _p("PROP_CANON", {})
MIN_SHOTS = _p("STANDALONE_MIN_SHOTS", 2)
MIN_SCENES = _p("STANDALONE_MIN_SCENES", 2)


def _load_shots(path):
    """从 .py（SHOTS 真值源）或 .json 读镜头列表。"""
    ext = os.path.splitext(path)[1].lower()
    if ext == ".json":
        with io.open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else data.get("shots", [])
    # SHOTS 真值源里带函数调用（seg/defs/summary 等），literal_eval 解析不了；
    # 用 exec 在隔离命名空间执行取 SHOTS（__name__ 设为非 __main__，不触发提交入口）。
    with io.open(path, encoding="utf-8") as f:
        src = f.read()
    ns = {"__name__": "_prop_need_gate_shots", "__file__": path}
    try:
        exec(compile(src, path, "exec"), ns)
    except SystemExit:
        pass
    return ns.get("SHOTS", [])


def _scene_object_names(series_root, shot):
    """该镜场景图白名单里的所有物件名/别名（含该场景规格）。"""
    try:
        import scene_spec as SS
    except ImportError:
        return set()
    imgs = shot.get("images") or []
    if isinstance(imgs, str):
        imgs = [x.strip() for x in imgs.split(",") if x.strip()]
    scene_ref = shot.get("scene") or (imgs[-1] if imgs else None)
    spec = SS.load_spec_by_ref(series_root, scene_ref) if scene_ref else None
    if not spec:
        return set()
    names = set()
    for e in spec.get("elements") or []:
        if e.get("name"):
            names.add(e["name"])
        for a in e.get("aliases") or []:
            names.add(a)
    return names


def _prop_names_from_text(text):
    """从提示词里抽道具，按 PROP_CANON 归一到基准类（细剑/长剑/佩剑→剑），一类只算一件。

    排除：① 比喻式用法（「回马枪式」后跟「式」）；② 场景静态陈设信号句
    （「断剑残碑斜插石中」「剑台静立」带 STATIC_SIGNALS）——这些随场景图走，不单独出图。
    """
    names = set()
    # 按句处理：含静态信号的句子整体跳过（场景固定陈设）
    sents = re.split(r"[。；\n]", text or "")
    for sent in sents:
        if any(sig in sent for sig in STATIC_SIGNALS):
            continue
        for canon, aliases in PROP_CANON.items():
            for alias in aliases:
                for m in re.finditer(re.escape(alias), sent):
                    if sent[m.end():m.end() + 1] == "式":  # 回马枪式等比喻
                        continue
                    names.add(canon)
                    break
                else:
                    continue
                break
    return names


def audit(series_root, shots, prop_index=None):
    """返回 (issues, needed)：issues=缺道具图的违规列表；needed=判定出的道具需求明细。"""
    issues = []
    needed = {}
    # 已出道具图清单：优先读统一资产清单 `assets/道具清单.json`（asset_registry 的 prop 区块）。
    # 老配置（制作.json prop_registry / 独立 manifest）作兼容回退。
    have = set()
    registry = None
    try:
        _std_scripts = os.path.join(os.path.dirname(os.path.dirname(_HERE)), "fxai-standard", "scripts")
        if _std_scripts not in sys.path:
            sys.path.insert(0, _std_scripts)
        import asset_registry as AR
        registry = list(AR.load(series_root, 'prop').values())
    except ImportError:
        registry = None
    if not registry:
        try:
            import prop_assets as PA
            _cfgroot = series_root if os.path.isfile(os.path.join(series_root, "制作.json")) \
                else os.path.dirname(series_root)
            registry = PA.load(_cfgroot)
        except ImportError:
            registry = None
    if registry:
        for item in registry:
            have.add(item.get("name", ""))
            for alias in (item.get("aliases") or []):
                have.add(alias)
            for kw in _prop_names_from_text(item.get("name", "") + " " + item.get("usage", "")):
                have.add(kw)
    elif prop_index and os.path.isfile(prop_index):
        with io.open(prop_index, encoding="utf-8") as f:
            idx = json.load(f)
        for item in (idx if isinstance(idx, list) else idx.get("props", [])):
            have.add(item.get("name", ""))
            for kw in _prop_names_from_text(item.get("name", "") + " " + item.get("desc", "")):
                have.add(kw)

    # 第一遍：逐镜识别「人在用」的道具（归一到基准类），记录每件出现在哪些镜、哪些场景。
    usage = {}   # prop -> {"shots": set(), "scenes": set(), "in_scene": bool}
    for i, s in enumerate(shots, 1):
        prompt = s.get("prompt", "") if isinstance(s, dict) else ""
        if not prompt.strip():
            continue
        if not any(w in prompt for w in PROP_ACTION_WORDS):
            continue
        imgs = s.get("images") or []
        if isinstance(imgs, str):
            imgs = [x.strip() for x in imgs.split(",") if x.strip()]
        scene_ref = s.get("scene") or (imgs[-1] if imgs else None)
        scene_names = _scene_object_names(series_root, s)
        for prop in _prop_names_from_text(prompt):
            # 场景白名单里已点名（含别名）→ 随场景图走，不单独出图
            if any(prop in sn or sn in prop for sn in scene_names if sn):
                continue
            u = usage.setdefault(prop, {"shots": set(), "scenes": set()})
            u["shots"].add(i)
            u["scenes"].add(str(scene_ref))

    # 第二遍：按 scope 分流——调用 prop_spec_data.decide_scope（唯一真源）。
    # scene_local（单场景）随场景图生成，不报；global（跨场景/整集通用）必须单独出道具图。
    for prop, u in sorted(usage.items()):
        n_shots, n_scenes = len(u["shots"]), len(u["scenes"])
        if _PSD and hasattr(_PSD, "decide_scope"):
            scope, route = _PSD.decide_scope(n_scenes)
        else:  # 老版兜底
            scope = "global" if n_scenes >= MIN_SCENES else "scene_local"
            route = "公共道具图单独生成" if scope == "global" else "场景图内生成"
        info = {
            "shots": sorted(u["shots"]), "scenes": sorted(u["scenes"]),
            "size": _PSD.prop_size(prop) if _PSD else None,
            "scope": scope, "route": route, "standalone": (scope == "global"),
            "have": prop in have,
        }
        needed[prop] = info
        if scope == "global" and not info["have"]:
            issues.append("道具「%s」跨 %d 场景（第 %s 镜）使用，属贯穿整集/多场景的公共道具，"
                          "但没生成道具参考图——按规范必须在公共层单独出一张（建议尺寸 %s）并挂进 H3 多参考，"
                          "否则打斗中途会丢武器" % (prop, n_scenes, info["shots"], info["size"]))
    return issues, needed


def main():
    p = argparse.ArgumentParser(description="道具需求门禁（场景里没有的道具必须单独出图）")
    p.add_argument("--series-root", required=True)
    p.add_argument("--shots", required=True)
    p.add_argument("--prop-index", default=None)
    p.add_argument("--strict", action="store_true")
    a = p.parse_args()
    shots = _load_shots(a.shots)
    issues, needed = audit(a.series_root, shots, a.prop_index)
    print("=== 道具需求判定（scope 分流：scene_local 场景内生成 / global 公共道具图）===")
    for prop, info in sorted(needed.items()):
        state = "已出图" if info["have"] else ("缺图" if info["standalone"] else "OK")
        print("  %s: 镜%s 场景%s 尺寸%s → %s(%s) [%s]"
              % (prop, info["shots"], info["scenes"], info["size"],
                 info["scope"], info["route"], state))
    if issues:
        print("\n=== 缺图违规 %d 条 ===" % len(issues))
        for x in issues:
            print("  - " + x)
        return 1 if a.strict else 0
    print("\nPASS 用到的道具都有归属（场景内嵌或已出独立道具图）")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
