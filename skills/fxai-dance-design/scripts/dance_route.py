import argparse
import json
import os
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(BASE, "data")
DOMAINS = {"glossary": "glossary.json", "beats": "beats.json"}


def load(domain):
    if domain not in DOMAINS:
        raise ValueError("未知域: %s（可选 %s）" % (domain, ", ".join(DOMAINS)))
    with open(os.path.join(DATA, DOMAINS[domain]), encoding="utf-8") as f:
        return json.load(f)


def entries(domain):
    return load(domain)["entries"]


def score(entry, query):
    q = query.lower()
    s = 0
    for kw in entry.get("keywords", []):
        if q == kw.lower():
            s += 10
        elif q in kw.lower() or kw.lower() in q:
            s += 5
    for field in ("name", "pinyin", "en", "summary"):
        v = str(entry.get(field, "")).lower()
        if q and q in v:
            s += 3
    if q and q in entry.get("id", "").lower():
        s += 5
    return s


def search(domain, query, limit=8):
    hits = []
    for e in entries(domain):
        v = score(e, query)
        if v > 0:
            hits.append((v, e))
    hits.sort(key=lambda x: -x[0])
    weak = [e for e in entries(domain) if e.get("weak_keywords") and
            any(query.lower() in w.lower() for w in e["weak_keywords"])]
    return hits[:limit], weak


def main():
    p = argparse.ArgumentParser(description="舞蹈动作资料检索（唯一入口）")
    p.add_argument("domain", nargs="?", choices=list(DOMAINS) + ["--list", "--validate", "--about"])
    p.add_argument("--query", default="")
    p.add_argument("--read", default="")
    p.add_argument("--terms", default="")
    p.add_argument("--tier", default="")
    p.add_argument("--list", action="store_true")
    p.add_argument("--validate", action="store_true")
    p.add_argument("--about", action="store_true")
    a = p.parse_args()

    if a.about or a.domain == "--about":
        print("fxai-dance-design 检索入口。域：glossary(舞蹈动作术语) / beats(卡点链模板)。")
        print("只给动作与节奏供料，不产出 H3 提示词。")
        return

    if a.list or a.domain == "--list":
        for d, fn in DOMAINS.items():
            obj = load(d)
            print("%s: %d 条 / %d 类" % (d, len(obj["entries"]), len(obj["categories"])))
        return

    if a.validate or a.domain == "--validate":
        ok = True
        for d in DOMAINS:
            obj = load(d)
            ids = [e["id"] for e in obj["entries"]]
            cats = {c["id"] for c in obj["categories"]}
            for e in obj["entries"]:
                if e["category"] not in cats:
                    print("分类不存在:", e["id"], e["category"])
                    ok = False
            if len(ids) != len(set(ids)):
                print("ID 重复:", d)
                ok = False
        print("校验通过" if ok else "校验失败")
        return

    domain = a.domain or "glossary"
    if a.read:
        target = a.read.split("/", 1)[-1]
        for e in entries(domain):
            if e["id"] == target:
                print(json.dumps(e, ensure_ascii=False, indent=2))
                return
        print("未找到:", target)
        return

    if a.terms:
        cat = a.terms
        out = [e for e in entries(domain)
               if e["category"] == cat and (not a.tier or e["tier"] == a.tier)]
        if not out:
            print("无命中（类别 %s）" % cat)
        for e in out:
            print("%s | %s | %s | %s" % (e["id"], e["name"], e["tier"], e["summary"]))
        return

    if not a.query:
        p.print_help()
        return

    hits, weak = search(domain, a.query)
    if not hits:
        print("无强命中")
        for e in weak[:5]:
            print("  弱命中:", e["id"], e["name"])
        return
    for v, e in hits:
        print("%s | %s | %s | %s" % (e["id"], e["name"], e["tier"], e["summary"]))


if __name__ == "__main__":
    main()
