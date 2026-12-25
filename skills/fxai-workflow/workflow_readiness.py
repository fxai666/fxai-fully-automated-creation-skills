#!/usr/bin/env python
# -*- coding: utf-8 -*-
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import comfy_client as C

REGISTRY = os.path.join(HERE, "readiness_models.json")
LOADER_FIELDS = (
    "unet_name", "ckpt_name", "clip_name", "vae_name", "lora_name",
    "model_name", "audio_model_name", "control_net_name", "style_model_name",
    "upscale_model_name", "gligen_name", "clip_vision_name",
)
MODEL_EXT = (".safetensors", ".ckpt", ".pt", ".pth", ".bin", ".gguf", ".onnx", ".sft")
GLOBAL_CFG = os.environ.get(
    "FXAI_GLOBAL_CONFIG",
    os.path.join(os.path.expanduser("~"), ".workbuddy", "fxai_global.json"))


def _load_registry():
    try:
        with open(REGISTRY, encoding="utf-8") as f:
            return json.load(f).get("models", [])
    except (OSError, ValueError):
        return []


def _resolve(name, rows):
    n = (name or "").lower()
    for r in rows:
        if n in set(a.lower() for a in r.get("aliases", [])) | {r.get("alias", "").lower()}:
            return r
    return None


def _cfg():
    try:
        with open(GLOBAL_CFG, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def extract_deps(wf_path):
    try:
        with open(wf_path, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        return [], []
    if not isinstance(d, dict):
        return [], []
    nodes, models = set(), []
    for nid, n in d.items():
        if not isinstance(n, dict):
            continue
        cls = n.get("class_type") or n.get("type") or ""
        if cls:
            nodes.add(cls)
        for k, v in (n.get("inputs") or {}).items():
            if k in LOADER_FIELDS and isinstance(v, str) and v.lower().endswith(MODEL_EXT):
                models.append({"node": cls, "field": k, "name": v})
    return sorted(nodes), models


def probe(wf_path, url=None, refresh=False, cfg=None):
    rows = _load_registry()
    nodes, models = extract_deps(wf_path)
    rc = cfg if cfg is not None else (_cfg().get("workflow_readiness") or {})
    overrides = rc.get("overrides") or {}

    missing_nodes, missing_models, degrade = [], [], []

    info = C.object_info(url=url, refresh=refresh)
    if info:
        for cls in nodes:
            if cls not in info:
                missing_nodes.append(cls)
    else:
        degrade.append("服务端 object_info 探不到（离线/异常）→ 节点检查放行")

    for m in models:
        name = m["name"]
        row = _resolve(name, rows)
        actual = row.get("actual", name) if row else name
        opts = C.model_options(m["node"], m["field"], url=url)
        if not opts:
            degrade.append("%s.%s 非枚举/探不到 %s → 放行" % (m["node"], m["field"], name))
            continue
        if actual not in opts:
            missing_models.append({
                "name": name, "actual": actual, "node": m["node"], "field": m["field"],
                "row": row,
            })

    force_ready = set(a for a in overrides if overrides.get(a) is True)
    force_missing = set(a for a in overrides if overrides.get(a) is False)
    for m in models:
        if m["name"] in force_missing:
            if not any(x["name"] == m["name"] for x in missing_models):
                row = _resolve(m["name"], rows)
                missing_models.append({
                    "name": m["name"], "actual": row.get("actual", m["name"]) if row else m["name"],
                    "node": m["node"], "field": m["field"], "row": row,
                })
    missing_models = [m for m in missing_models
                      if m["name"] not in force_ready and m["actual"] not in force_ready]
    missing_nodes = [n for n in missing_nodes if overrides.get(n) is not True]

    ready = not missing_nodes and not missing_models
    return {
        "ready": ready,
        "workflow": os.path.basename(wf_path),
        "node_count": len(nodes),
        "model_count": len(models),
        "missing_nodes": missing_nodes,
        "missing_models": missing_models,
        "degraded": degrade,
    }


def install_hint(missing):
    row = missing.get("row") or {}
    actual = missing.get("actual") or missing.get("name")
    if row.get("source_url"):
        return ("魔搭/镜像下载：%s\n"
                "      目标：<ComfyUI根>/models/%s/%s\n"
                "      身份核验 sha256=%s size=%s"
                % (row["source_url"], row.get("folder") or "?", actual,
                   row.get("sha256") or "未登记", row.get("size") or "未登记"))
    return ("无安装源登记：%s（工作流别名 %s）\n"
            "      该模型两张源表都未登记，需先补 model_maps 或 fxai-xiangongyun-deploy/models.json"
            % (actual, missing.get("name")))


def format_report(rep):
    out = ["[工作流就绪] %s：%s" % (rep["workflow"], "就绪" if rep["ready"] else "未就绪"),
           "  依赖：%d 节点 / %d 模型" % (rep["node_count"], rep["model_count"])]
    if rep["missing_nodes"]:
        out.append("  缺失节点：" + "、".join(rep["missing_nodes"]))
    for m in rep["missing_models"]:
        out.append("  缺失模型：%s（落盘名 %s）" % (m["name"], m["actual"]))
        out.append("      " + install_hint(m).replace("\n", "\n      "))
    if rep["degraded"]:
        out.append("  放行说明（fail-open）：")
        for d in rep["degraded"][:6]:
            out.append("      · " + d)
    return "\n".join(out)


def assert_ready(wf_path, url=None, cfg=None):
    real = os.path.realpath(wf_path)
    root = os.path.realpath(HERE) + os.sep
    if not real.startswith(root):
        return
    rc = (cfg if cfg is not None else _cfg().get("workflow_readiness")) or {}
    if rc.get("enabled") is False:
        return
    rep = probe(wf_path, url=url, cfg=rc)
    if rep["ready"]:
        return
    raise WorkflowNotReadyError(format_report(rep))


class WorkflowNotReadyError(RuntimeError):
    pass


def audit():
    """发布门禁：扫技能包全部工作流，验模型登记完整性。不连服务端、只读本地。"""
    rows = _load_registry()
    reg_names = set()
    for r in rows:
        reg_names |= set(a.lower() for a in r.get("aliases", [])) | {r["alias"].lower()}

    import glob
    skip = {"readiness_models.json", "nodeconfig.json"}
    for p in glob.glob(os.path.join(HERE, "*.json")):
        try:
            txt = open(p, encoding="utf-8").read()
        except OSError:
            continue
        if "TODO_" in txt and "_TEMPLATE_" in txt:
            skip.add(os.path.basename(p))
    workflows = [p for p in glob.glob(os.path.join(HERE, "*.json"))
                 if os.path.basename(p) not in skip]
    errors, warns = [], []
    seen_models = set()
    for p in sorted(workflows):
        nodes, models = extract_deps(p)
        base = os.path.basename(p)
        for cls in nodes:
            if cls.startswith("TODO_"):
                errors.append("%s：占位节点 %s" % (base, cls))
        for m in models:
            seen_models.add(m["name"].lower())
            row = _resolve(m["name"], rows)
            if not row:
                errors.append("%s：模型 %s 未登记" % (base, m["name"]))
                continue
            if not row.get("source_url") and not row.get("ms_repo"):
                warns.append("%s：%s 无安装源（需补 model_maps/魔搭表）" % (base, m["name"]))
            if not row.get("sha256"):
                warns.append("%s：%s 无 sha256 指纹（身份暂无法核验）" % (base, m["name"]))

    orphan = sorted(n for n in reg_names if n not in seen_models)
    return {
        "workflow_count": len(workflows),
        "model_refs": len(seen_models),
        "registry_count": len(rows),
        "errors": errors,
        "warns": warns,
        "orphan_entries": orphan,
        "pass": not errors,
    }


def format_audit(rep):
    out = ["[发布检查] 工作流 %d 个 / 引用模型 %d 种 / 登记表 %d 条"
           % (rep["workflow_count"], rep["model_refs"], rep["registry_count"])]
    if rep["errors"]:
        out.append("  ERROR（%d 项，卡发布）：" % len(rep["errors"]))
        for x in rep["errors"]:
            out.append("    · " + x)
    if rep["warns"]:
        out.append("  WARN（%d 项，不卡发布，建议补源表和指纹）：" % len(rep["warns"]))
        for x in rep["warns"][:12]:
            out.append("    · " + x)
        if len(rep["warns"]) > 12:
            out.append("    · ……另 %d 项" % (len(rep["warns"]) - 12))
    out.append("  %s：%s" % ("通过" if rep["pass"] else "未通过",
                            "所有工作流依赖均已登记" if rep["pass"] else "存在未登记/占位节点"))
    if rep["orphan_entries"]:
        out.append("  登记表未被引用的条目 %d 个（正常，属备用/历史）：%s"
                   % (len(rep["orphan_entries"]), "、".join(rep["orphan_entries"][:8])))
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser(description="工作流就绪探测 / 发布检查")
    ap.add_argument("workflow", nargs="?", help="工作流 json 路径（--audit 时不需要）")
    ap.add_argument("--url", default=None)
    ap.add_argument("--refresh", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--audit", action="store_true", help="发布门禁：本地扫全部工作流验登记完整性，不连服务端")
    a = ap.parse_args()
    if a.audit:
        rep = audit()
        print(json.dumps(rep, ensure_ascii=False, indent=2) if a.json else format_audit(rep))
        return 0 if rep["pass"] else 2
    if not a.workflow:
        ap.error("需给工作流 json 路径，或用 --audit")
    rep = probe(a.workflow, url=a.url, refresh=a.refresh)
    if a.json:
        print(json.dumps(rep, ensure_ascii=False, indent=2, default=str))
    else:
        print(format_report(rep))
    return 0 if rep["ready"] else 2


if __name__ == "__main__":
    import argparse
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
