import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comfy_client

SKILLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLACEHOLDER_PREFIX = "TODO_"


def fetch_object_info(url):
    return comfy_client.object_info(url=url, refresh=True)


def is_api_workflow(d):
    return isinstance(d, dict) and any(
        isinstance(v, dict) and "class_type" in v for v in d.values())


def audit(root, oi):
    issues = []
    count = 0
    for dp, dn, fn in os.walk(root):
        for f in fn:
            if not f.endswith(".json"):
                continue
            p = os.path.join(dp, f)
            try:
                d = json.load(open(p, encoding="utf-8"))
            except Exception:
                continue
            if not is_api_workflow(d):
                continue
            count += 1
            rel = os.path.relpath(p, root)
            for nid, node in d.items():
                if not isinstance(node, dict) or "class_type" not in node:
                    continue
                ct = node["class_type"]
                if ct.startswith(PLACEHOLDER_PREFIX):
                    continue
                if ct not in oi:
                    issues.append((rel, nid, "未知节点类型", ct))
                    continue
                spec = oi[ct]
                req = spec.get("input", {}).get("required", {})
                ins = node.get("inputs", {})
                for k in req:
                    if k not in ins and not any(i.startswith(k + ".") for i in ins):
                        issues.append((rel, nid, "缺必填输入", ct + "." + k))
                for inp, val in ins.items():
                    if not (isinstance(val, list) and len(val) == 2
                            and isinstance(val[0], str) and isinstance(val[1], int)):
                        continue
                    src = d.get(val[0])
                    if not src or "class_type" not in src:
                        issues.append((rel, nid, "悬空连线", "%s<-%s" % (inp, val)))
                        continue
                    sct = src["class_type"]
                    if sct in oi:
                        nout = len(oi[sct].get("output", []))
                        if val[1] >= nout:
                            issues.append((rel, nid, "输出槽越界",
                                           "%s<-%s[%d], 共%d槽" % (inp, sct, val[1], nout)))
                    if sct == "FxAiForLoopEnd":
                        need = "initial_value%d" % (val[1] + 1)
                        if need not in src.get("inputs", {}):
                            issues.append((rel, nid, "循环值未接线",
                                           "%s<-%s[%d] 缺 %s.%s" % (inp, sct, val[1], val[0], need)))
                    elif sct == "FxAiForLoopStart" and val[1] >= 2:
                        need = "initial_value%d" % (val[1] - 1)
                        if need not in src.get("inputs", {}):
                            req = oi.get(node["class_type"], {}).get("input", {}).get("required", {})
                            if inp in req:
                                issues.append((rel, nid, "循环值未接线",
                                               "%s<-%s[%d] 缺 %s.%s" % (inp, sct, val[1], val[0], need)))
    return count, issues


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--comfy", default="http://127.0.0.1:8188")
    ap.add_argument("--root", default=SKILLS)
    a = ap.parse_args()
    oi = fetch_object_info(a.comfy)
    count, issues = audit(a.root, oi)
    print("[API接线体检] 节点类型 %d，模板 %d，问题 %d" % (len(oi), count, len(issues)))
    for x in issues:
        print("  %s | %s | %s | %s" % x)
    return 1 if issues else 0


if __name__ == "__main__":
    sys.exit(main())
