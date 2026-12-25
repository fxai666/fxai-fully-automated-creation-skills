#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import os
import json

MANIFEST = "制作.json"
KEYS = ("char_rels", "scene_rels", "prop_rels")


def _read(path):
    if not os.path.isfile(path):
        return {}
    try:
        with open(path, encoding="utf-8") as fp:
            obj = json.load(fp)
        return obj if isinstance(obj, dict) else {}
    except (OSError, ValueError):
        return {}


def _norm(value):
    if isinstance(value, dict):
        value = list(value.values())
    return [str(x).replace("\\", "/") for x in (value or []) if x]


def load(root):
    cfg = _read(os.path.join(root, MANIFEST))
    assets = cfg.get("assets") or {}
    return {key: _norm(assets[key]) for key in KEYS if assets.get(key) is not None}


def get(root, key):
    return load(root).get(key) or []


# 三类资产统一登记路由（与 asset_registry.FILE_OF 同源）
_REGISTRY_KIND = {"char_rels": "character", "scene_rels": "scene", "prop_rels": "prop"}


def _sync_registry(root, key, rels):
    """把资产路径同步登记到统一清单（幂等，不覆盖已有结构化属性）。

    2026-12-24：所有产线的任务链在写 `制作.json.assets.*` 时，必须同时落实
    `assets/人物清单.json` / `场景清单.json` / `道具清单.json` 三份独立清单，
    统一走 asset_registry 公共 CRUD，避免「任务链调用了资产注册但清单没更新」。
    """
    kind = _REGISTRY_KIND.get(key)
    if not kind:
        return
    try:
        import asset_registry as AR
    except ImportError:
        return
    bucket = AR.load(root, kind)
    known = set()
    for item in bucket.values():
        if isinstance(item, dict):
            for f in ("ref", "server_rel"):
                if item.get(f):
                    known.add(str(item[f]).replace("\\", "/"))
    base = os.path.splitext(os.path.basename(key.replace("_rels", "")))[0]
    for i, rel in enumerate(rels):
        if rel in known:
            continue
        name = "%s%d" % (base, i + 1)
        # 名字冲突时加后缀，避免覆盖已登记的同名角色/场景
        while name in bucket:
            name = "%s_%d" % (name, i + 1)
        AR.add(root, kind, {"name": name, "ref": rel, "shared": True})
        known.add(rel)


def save(root, key, rels):
    if key not in KEYS:
        raise ValueError("未知资产登记字段：%s" % key)
    path = os.path.join(root, MANIFEST)
    cfg = _read(path)
    if not cfg:
        raise RuntimeError("缺项目配置文件：%s" % path)
    assets = cfg.get("assets") or {}
    assets[key] = _norm(rels)
    cfg["assets"] = assets
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as fp:
        json.dump(cfg, fp, ensure_ascii=False, indent=2)
        fp.write("\n")
    os.replace(tmp, path)
    _sync_registry(root, key, assets[key])
    return assets[key]
