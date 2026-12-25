#!/usr/bin/env python3
import json
import os
import sys

SKILLS_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(SKILLS_ROOT, "fxai-common"))
import global_config

COMFY_ROOT = global_config.comfy_root()
MAPS = os.path.join(COMFY_ROOT, ".workbuddy-ai", "memory", "model_maps")


def load(name):
    with open(os.path.join(MAPS, name), encoding="utf-8") as f:
        return json.load(f)


def save(name, data):
    with open(os.path.join(MAPS, name), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def volumes():
    return load("_index.json")["volumes"]


def find(volume, filename):
    doc = load(volumes()[volume])
    for item in doc.get("items", []):
        if item.get("local") == filename:
            return doc, item
        if filename in item.get("former_names", []):
            return doc, item
    return doc, None


def cmd_list():
    for key, fname in volumes().items():
        doc = load(fname)
        print("[%s] %s" % (key, fname))
        for item in doc.get("items", []):
            print("   -", item.get("local"))


def cmd_get(filename):
    for key in volumes():
        doc, item = find(key, filename)
        if item:
            print(json.dumps({"volume": key, "item": item}, ensure_ascii=False, indent=2))
            return
    print("NOT FOUND: %s" % filename, file=sys.stderr)
    sys.exit(1)


def cmd_add(volume, json_path):
    if volume not in volumes():
        print("unknown volume: %s" % volume, file=sys.stderr)
        sys.exit(2)
    with open(json_path, encoding="utf-8") as f:
        item = json.load(f)
    doc, existing = find(volume, item["local"])
    if existing:
        print("ALREADY REGISTERED: %s" % item["local"], file=sys.stderr)
        sys.exit(1)
    doc.setdefault("items", []).append(item)
    save(volumes()[volume], doc)
    print("REGISTERED %s -> %s" % (item["local"], volumes()[volume]))


def cmd_verify(filename):
    import hashlib

    for key in volumes():
        doc, item = find(key, filename)
        if not item:
            continue
        local = item.get("local")
        root = os.path.join(COMFY_ROOT, "models", doc.get("folder", key))
        path = os.path.join(root, local)
        if not os.path.isfile(path):
            print("MISSING FILE: %s" % path)
            return
        h = hashlib.sha256()
        with open(path, "rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 22), b""):
                h.update(chunk)
        sha_ok = not item.get("sha256") or h.hexdigest() == item["sha256"]
        size_ok = not item.get("size") or os.path.getsize(path) == item["size"]
        print("volume=%s local=%s sha256=%s size=%s" % (key, local, sha_ok, size_ok))
        return
    print("NOT FOUND: %s" % filename, file=sys.stderr)
    sys.exit(1)


def main():
    if len(sys.argv) < 2:
        print("commands: list | get <file> | add <volume> <item.json> | verify <file>", file=sys.stderr)
        sys.exit(2)
    cmd = sys.argv[1]
    if cmd == "list":
        cmd_list()
    elif cmd == "get" and len(sys.argv) > 2:
        cmd_get(sys.argv[2])
    elif cmd == "add" and len(sys.argv) > 3:
        cmd_add(sys.argv[2], sys.argv[3])
    elif cmd == "verify" and len(sys.argv) > 2:
        cmd_verify(sys.argv[2])
    else:
        print("bad command", file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
