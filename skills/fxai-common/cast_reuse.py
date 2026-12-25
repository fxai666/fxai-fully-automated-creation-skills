#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""现成套系人物图「纯引用复用」判定：全局共用，各技能在人物图环节调用。

规则（内置，调用方不复述）：
- 项目 制作.json 声明的角色，若每个角色的参考图都能在全局配置 role_pairs 登记成员的
  ref_server / ref_single_view 里对上，判为「使用现成套系」→ 人物图直接复用这些现成
  参考图的路径，不生成四视图、不在项目本地落任何新文件（纯引用）。
- 任一角色对不上 → 返回 None，调用方按「需生成四视图」的原逻辑走。
- 本规则只管人物图；场景图是否需要生成由各自环节决定，不受本模块影响。
- 复用是引用已存在的角色库图（views/*.png 等），仓库/服务端已有，不复制、不归档。

用法：
    from cast_reuse import cast_reuse_refs
    refs = cast_reuse_refs(project)      # -> [(角色名, ref路径), ...] 命中；否则 None
    python cast_reuse.py <项目>          # CLI：打印判定结论，供门禁/排查
"""
import json
import os
import sys

try:
    import global_config as gc
except ImportError:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import global_config as gc


def _norm(rel):
    return str(rel or "").strip().replace("\\", "/").lstrip("./")


def _registered_by_name(cfg=None):
    c = cfg if cfg is not None else gc.load()
    exact, aliases = {}, {}
    for pair in (c.get("role_pairs") or {}).values():
        members = pair.get("members") or []
        for m in members:
            ref = _norm(m.get("ref_server") or m.get("ref_single_view") or m.get("ref_local"))
            if m.get("key") and ref:
                exact[str(m["key"]).strip()] = ref
        for a in (pair.get("alias") or []):
            first = members[0] if members else {}
            ref = _norm(first.get("ref_server") or first.get("ref_single_view") or first.get("ref_local"))
            if a and ref:
                aliases[str(a).strip()] = ref
    av = c.get("avatars") or {}
    for pair in (av.get("pairs") or {}).values():
        if pair.get("mode") != "reuse":
            continue
        members = pair.get("members") or []
        if not members:
            continue
        m = members[0]
        ref = _norm(m.get("fourview") or m.get("avatar") or m.get("portrait"))
        for k in (m.get("key"), pair.get("name")):
            if k and ref:
                exact[str(k).strip()] = ref
        for a in (pair.get("alias") or []):
            if a and ref:
                aliases[str(a).strip()] = ref
    out = dict(aliases)
    out.update(exact)
    return out


def resolve_reuse_refs(names, cfg=None):
    reg = _registered_by_name(cfg)
    hits, missing = {}, []
    for n in names or []:
        key = str(n or "").strip()
        if not key:
            continue
        if key in reg:
            hits[key] = reg[key]
        else:
            missing.append(key)
    return hits, missing


def _registered_refs(cfg=None):
    c = cfg if cfg is not None else gc.load()
    out = set()
    for ref in _registered_by_name(c).values():
        out.add(ref)
        out.add(ref.split("/")[-1])
    pairs = c.get("role_pairs") or {}
    for pair in pairs.values():
        for m in (pair.get("members") or []):
            for k in ("ref_server", "ref_single_view", "ref_local"):
                v = _norm(m.get(k))
                if v:
                    out.add(v)
                    out.add(v.split("/")[-1])
    return out


def cast_reuse_refs(project, making=None, names=None):
    mk = making or os.path.join(project, "制作.json")
    spec = {}
    if os.path.isfile(mk):
        try:
            with open(mk, encoding="utf-8") as f:
                spec = json.load(f)
        except (OSError, ValueError):
            spec = {}
    chars = spec.get("characters") or []
    char_rels = spec.get("char_rels") or {}
    registered = _registered_refs()
    if not registered:
        return None
    if chars and isinstance(char_rels, dict):
        refs = []
        for name in chars:
            ref = _norm(char_rels.get(name))
            if not ref or ref not in registered:
                return None
            refs.append((name, ref))
        return refs
    if names:
        hits, missing = resolve_reuse_refs(names)
        if missing:
            return None
        return [(n, hits[n]) for n in names if n in hits]
    return None


def main():
    project = sys.argv[1] if len(sys.argv) > 1 else "."
    refs = cast_reuse_refs(project)
    if refs is None:
        print("[复用判定] 未命中现成套系：人物图需按原逻辑生成四视图")
        print("[复用判定] 场景图不受本判定影响，仍由场景环节按需生成")
        return 1
    print("[复用判定] 命中现成套系：人物图纯引用复用，不生成四视图、不落本地文件")
    for name, ref in refs:
        print("  %s -> %s" % (name, ref))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
