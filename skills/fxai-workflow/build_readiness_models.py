#!/usr/bin/env python
# -*- coding: utf-8 -*-
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
HOME = os.path.expanduser("~")
SKILLS = os.path.join(HOME, ".workbuddy", "skills")
OUT = os.path.join(HERE, "readiness_models.json")


def _comfy_maps():
    p = os.environ.get("FXAI_COMFY_ROOT") or ""
    if not p:
        cfg_path = os.path.join(HOME, ".workbuddy", "fxai_global.json")
        try:
            with open(cfg_path, encoding="utf-8") as f:
                p = (json.load(f).get("comfyui") or {}).get("root") or ""
        except (OSError, ValueError):
            p = ""
    return os.path.join(p, ".workbuddy-ai", "memory", "model_maps") if p else ""


MODELS_JSON = os.path.join(SKILLS, "fxai-xiangongyun-deploy", "assets", "models.json")

LOADER_FIELDS = (
    "unet_name", "ckpt_name", "clip_name", "vae_name", "lora_name",
    "model_name", "audio_model_name", "control_net_name", "style_model_name",
    "upscale_model_name", "gligen_name", "clip_vision_name",
)
MODEL_EXT = (".safetensors", ".ckpt", ".pt", ".pth", ".bin", ".gguf", ".onnx", ".sft")


def _load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _dl_sources():
    out = {}
    if not os.path.isfile(MODELS_JSON):
        return out
    doc = _load(MODELS_JSON)
    for m in doc.get("models", []):
        name = m.get("target_name")
        if not name:
            p = m.get("path") or ""
            name = p.split("/")[-1] if p else ""
        if not name:
            continue
        out.setdefault(name.lower(), []).append({
            "source": m.get("source") or "",
            "ms_repo": m.get("ms_repo") or "",
            "source_url": m.get("source_url") or "",
            "min_bytes": m.get("min_bytes") or 0,
            "dl_id": m.get("id") or "",
        })
    return out


def _from_maps():
    rows = []
    maps = _comfy_maps()
    if not maps or not os.path.isdir(maps):
        return rows
    idx = _load(os.path.join(maps, "_index.json"))
    folder_field = {}
    for vol, fname in (idx.get("volumes") or {}).items():
        doc = _load(os.path.join(maps, fname))
        folder_field[fname] = doc.get("folder") or vol
        for it in doc.get("items", []):
            local = it.get("local") or ""
            if not local:
                continue
            aliases = []
            for k in ("workflow_names", "former_names"):
                v = it.get(k) or []
                if isinstance(v, str):
                    v = [v]
                aliases += [x for x in v if x]
            rows.append({
                "alias": local,
                "aliases": sorted(set([local] + aliases)),
                "actual": local,
                "folder": doc.get("folder") or vol,
                "identity": it.get("identity") or "",
                "sha256": it.get("sha256") or "",
                "size": it.get("size") or 0,
                "arch": it.get("arch") or {},
            })
    return rows


def _from_download_table():
    rows = []
    if not os.path.isfile(MODELS_JSON):
        return rows
    doc = _load(MODELS_JSON)
    for m in doc.get("models", []):
        alias = m.get("target_name") or ""
        if not alias:
            p = m.get("path") or ""
            alias = p.split("/")[-1] if p else ""
        if not alias:
            continue
        rows.append({
            "alias": alias,
            "aliases": sorted(set([x for x in (
                m.get("target_name"), (m.get("path") or "").split("/")[-1]) if x])),
            "actual": alias,
            "folder": m.get("target_dir") or "",
            "identity": m.get("note") or "",
            "sha256": "",
            "size": m.get("min_bytes") or 0,
            "arch": {},
            "source": m.get("source") or "",
            "ms_repo": m.get("ms_repo") or "",
            "source_url": (m.get("source_url") or "").replace(
                "https://huggingface.co", "https://www.modelscope.cn/models")
            if m.get("source") == "ms" and not m.get("source_url") else (m.get("source_url") or ""),
            "min_bytes": m.get("min_bytes") or 0,
            "dl_id": m.get("id") or "",
            "sources_all": [],
        })
    return rows


def _scan_workflow_models():
    names = set()
    import glob
    for p in glob.glob(os.path.join(HERE, "*.json")):
        if os.path.basename(p) in ("readiness_models.json", "nodeconfig.json"):
            continue
        try:
            d = _load(p)
        except (OSError, ValueError):
            continue
        if not isinstance(d, dict):
            continue
        for n in d.values():
            if not isinstance(n, dict):
                continue
            for k, v in (n.get("inputs") or {}).items():
                if k in LOADER_FIELDS and isinstance(v, str) and v.lower().endswith(MODEL_EXT):
                    names.add(v)
    return names


def _key(r):
    return set(a.lower() for a in r.get("aliases", [])) | {r["alias"].lower()}


def merge():
    dl = _dl_sources()
    rows = _from_maps() + _from_download_table()

    merged = []
    seen = set()
    for r in rows:
        keys = _key(r)
        dup = next((m for m in merged if keys & _key(m)), None)
        if dup:
            for a in keys:
                if a not in _key(dup):
                    dup.setdefault("aliases", []).append(a)
            if not dup.get("sha256") and r.get("sha256"):
                dup["sha256"] = r["sha256"]
            if not dup.get("identity") and r.get("identity"):
                dup["identity"] = r["identity"]
            if not dup.get("ms_repo") and r.get("ms_repo"):
                dup["ms_repo"] = r["ms_repo"]
            if not dup.get("source_url") and r.get("source_url"):
                dup["source_url"] = r["source_url"]
            continue

        hits = dl.get(r["actual"].lower(), [])
        if not hits:
            for a in r["aliases"]:
                hits = dl.get(a.lower(), [])
                if hits:
                    break
        ms = [h for h in hits if h.get("ms_repo") or h.get("source_url")]
        pick = ms[0] if ms else (hits[0] if hits else {})
        r.update({
            "source": pick.get("source") or r.get("source") or "",
            "ms_repo": pick.get("ms_repo") or r.get("ms_repo") or "",
            "source_url": pick.get("source_url") or r.get("source_url") or "",
            "min_bytes": pick.get("min_bytes") or r.get("min_bytes") or 0,
            "dl_id": pick.get("dl_id") or r.get("dl_id") or "",
            "sources_all": hits,
            "aliases": sorted(keys),
        })
        merged.append(r)
        seen |= keys

    for name in sorted(_scan_workflow_models()):
        if name.lower() not in seen:
            merged.append({
                "alias": name, "aliases": [name], "actual": name,
                "folder": "", "identity": "", "sha256": "", "size": 0, "arch": {},
                "source": "", "ms_repo": "", "source_url": "", "min_bytes": 0,
                "dl_id": "", "sources_all": [], "note": "工作流引用但两源未登记——需补 model_maps 或魔搭表",
            })

    rows = merged
    doc = {
        "schema": 1,
        "generated_by": "build_readiness_models.py",
        "sources": {
            "identity_maps": "<ComfyUI根>/.workbuddy-ai/memory/model_maps",
            "download_table": "fxai-xiangongyun-deploy/assets/models.json",
        },
        "note": (
            "工作流就绪探测统一登记表。alias/aliases=工作流里写的统一名(改名后的逻辑名)；"
            "actual=服务端落盘真名；sha256+size+identity=真实身份指纹，核身份只看指纹不看名字；"
            "ms_repo/source_url=魔搭安装地址。由 build_readiness_models.py 从 model_maps + models.json 自动合并，"
            "两个源表不动。新增模型先登记到源表再重新生成。"
        ),
        "models": rows,
    }
    return doc


def main():
    doc = merge()
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=2)
    print("已生成 %s（%d 条）" % (OUT.replace("\\", "/"), len(doc["models"])))
    for r in doc["models"]:
        dl = "魔搭" if r.get("ms_repo") else ("源" if r.get("source_url") else "无源")
        print("  %-52s -> %-40s [%s]" % (r["alias"], r["folder"], dl))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
