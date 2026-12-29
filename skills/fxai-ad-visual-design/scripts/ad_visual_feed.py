import argparse
import glob
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ad_visual_data as D
import video_chain_naming as NAMING

GLOBAL_CFG = os.path.expanduser("~/.workbuddy/fxai_global.json")


def _load_json(path, default=None):
    if not os.path.isfile(path):
        return default if default is not None else {}
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return default if default is not None else {}


def _characters(project):
    registry = _load_json(os.path.join(project, "assets", "人物清单.json"), {})
    out = []
    if isinstance(registry, dict):
        for key, item in registry.items():
            if not isinstance(item, dict):
                continue
            ref = item.get("ref") or ""
            if not ref:
                continue
            out.append({
                "name": item.get("name") or key,
                "ref": ref.replace("\\", "/"),
                "shared": bool(item.get("shared")),
            })
    if not out:
        g = _load_json(GLOBAL_CFG, {})
        pairs = ((g.get("avatars") or {}).get("pairs")) or []
        items = list(pairs.values()) if isinstance(pairs, dict) else pairs
        for i, item in enumerate(items):
            if not isinstance(item, dict):
                continue
            name = item.get("name") or ("角色%d" % (i + 1))
            ref = item.get("ref") or item.get("fourview") or item.get("ref_server") or ""
            if not ref:
                for m in item.get("members") or []:
                    if isinstance(m, dict):
                        ref = (m.get("fourview") or m.get("ref_server") or m.get("avatar") or "")
                        if ref:
                            break
            if not ref:
                continue
            out.append({"name": name, "ref": ref.replace("\\", "/"), "shared": True})
    base = [c for c in out if c["ref"] == "avatar/000.png"]
    rest = [c for c in out if c["ref"] != "avatar/000.png"]
    return base + rest


def _scenes(project):
    folder = os.path.join(project, "图片")
    if not os.path.isdir(folder):
        return []
    files = sorted(glob.glob(os.path.join(folder, "*")))
    return [os.path.relpath(f, project).replace("\\", "/") for f in files
            if os.path.isfile(f) and f.lower().endswith((".png", ".jpg", ".jpeg", ".webp"))]


def _sound_mode(project, prod, voice):
    route = str(voice.get("voice_route") or "")
    if route:
        return "外置配音"
    if prod.get("voice") or prod.get("narrative_mode") == "解说式":
        return "内置解说"
    return "未声明"


def collect(project, ref_limit=None):
    project = os.path.abspath(project)
    prod = _load_json(os.path.join(project, "制作.json"))
    brand = _load_json(os.path.join(project, "品牌信息.json"))
    cover = _load_json(os.path.join(project, "封面.json"))
    voice = _load_json(os.path.join(project, "配音时间码.json"))
    video_size = prod.get("video_size") or [1280, 720]
    w, h = int(video_size[0]), int(video_size[1])
    chars = _characters(project)
    scenes = _scenes(project)
    limit = int(ref_limit or D.DEFAULT_REF_LIMIT)
    picked = chars[:limit]
    refs = [c["ref"] for c in picked]
    ratios = cover.get("ratios") or {"landscape": [w, h]}
    entries = voice.get("entries") or []
    lines = []
    for e in entries:
        if isinstance(e, dict):
            t = e.get("text") or ""
            if t:
                lines.append(t)
    return {
        "project": project,
        "name": os.path.basename(project),
        "video_size": [w, h],
        "orientation": prod.get("orientation") or ("landscape" if w >= h else "portrait"),
        "pipeline": prod.get("pipeline") or "",
        "narrative_mode": prod.get("narrative_mode") or "",
        "sound_mode": _sound_mode(project, prod, voice),
        "title": cover.get("main") or os.path.basename(project),
        "sub": cover.get("sub") or brand.get("slogan") or "",
        "brand": cover.get("brand") or brand.get("brand_cn") or "凤希AI",
        "slogan": brand.get("slogan") or "",
        "brand_en": brand.get("brand_en") or "",
        "accent": brand.get("accent") or "#D9B36C",
        "ratios": ratios,
        "source_frame": cover.get("source_frame") or (scenes[0] if scenes else ""),
        "font": cover.get("font") or {"title": "得意黑", "body": "Noto Sans SC"},
        "master": os.path.join(project, NAMING.master_video(w, h)),
        "characters": chars,
        "picked_characters": picked,
        "ref_string": ",".join(refs),
        "ref_count": len(refs),
        "scenes": scenes,
        "voice_lines": lines,
        "cover_config": cover,
    }


def main():
    ap = argparse.ArgumentParser(description="广告图片供料层")
    ap.add_argument("project", help="项目目录")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--max-refs", type=int, default=D.DEFAULT_REF_LIMIT)
    ap.add_argument("--out", help="写出供料包 JSON 的路径")
    a = ap.parse_args()
    feed = collect(a.project, a.max_refs)
    text = json.dumps(feed, ensure_ascii=False, indent=2)
    if a.out:
        with open(a.out, "w", encoding="utf-8") as fh:
            fh.write(text + "\n")
        print("供料包已写入：" + a.out)
    else:
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
