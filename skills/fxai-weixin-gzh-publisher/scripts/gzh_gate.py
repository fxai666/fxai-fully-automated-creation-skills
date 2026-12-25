# -*- coding: utf-8 -*-
"""公众号产线节点门禁（程序即规范）。

每个节点的判据固化在本程序里，读程序规则数据 gzh_rules.py，不读任何 MD。
用法：python gzh_gate.py <项目> <节点> [--plain]
退出码 0=通过 / 1=不过 / 2=参数错误。
"""
import argparse
import json
import os
import subprocess
import sys
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gzh_rules as R

POST = os.path.join(R.SKILLS, "fxai-poster", "qc.py")
GUARD = os.path.join(HERE, "html_guard.py")


def fail(msg):
    print("[gate] " + msg, file=sys.stderr)
    sys.exit(1)


def check(label, cond, detail=""):
    print("  %s %s%s" % ("√" if cond else "×", label, (" · " + detail) if detail else ""))
    if not cond:
        fail(label + (" · " + detail if detail else ""))


def text(root, rel):
    p = os.path.join(root, rel)
    if not os.path.exists(p):
        fail("缺 " + rel)
    with open(p, encoding="utf-8") as f:
        return f.read()


def title_of(md):
    for ln in md.splitlines():
        if ln.startswith("# "):
            return ln[2:].strip()
    return ""


def g_norm(root, plain):
    t = text(root, "rules/规范.json")
    d = json.loads(t)
    for k in ("只写真事", "第二人称敬称", "每小节一图", "不写成更新日志", "双版本"):
        check("规范数据 " + k, k in d.get("口径", {}))


def g_source(root, plain):
    t = text(root, "rules/素材来源.json")
    d = json.loads(t)
    check("素材来源非空", bool(d.get("条目")), "%d 条" % len(d.get("条目", [])))
    for e in d.get("条目", []):
        check("溯源字段 " + str(e.get("表述", ""))[:16],
              bool(e.get("表述")) and bool(e.get("来源")) and bool(e.get("口径")))
    # 双版判定固化：素材库核定了仙宫云版本 → 必须双版；判据是素材里的核定字段，不是服务器配置。
    approved = R.xgy_approved(d)
    check("素材核定仙宫云版→双版", bool(plain) >= approved,
          "核定%s / 双版%s" % ("发仙宫云版" if approved else "未核定", plain))


def g_script(root, plain):
    """2026-12-23：程序只验确定性事实（正文存在/标题长度/双版标题一致），
    开场白、素材句、禁用词、语气等语义判据全部交给模型按规范全文判断。"""
    g = text(root, "doc/正文.md")
    check("标题长度", R.title_ok(title_of(g)), "%d/%d" % (len(title_of(g)), R.TITLE_MAX))
    inputs = ["doc/正文.md"]
    if plain:
        p = text(root, "doc/正文_平台版.md")
        check("双版本 标题一致", title_of(g) == title_of(p))
        inputs.append("doc/正文_平台版.md")
    _h3 = os.path.normpath(os.path.join(HERE, "..", "..", "fxai-h3-video-prompt", "scripts"))
    if _h3 not in sys.path:
        sys.path.insert(0, _h3)
    import model_review_gate as MRG
    rc = MRG.require_model_review(
        root, "gzh_script", inputs=inputs,
        spec_files=[os.path.join(root, "rules", "规范.json"),
                    os.path.join(R.SKILLS, "fxai-weixin-gzh-publisher", "SKILL.md")])
    if rc:
        sys.exit(rc)


def g_figs(root, plain):
    n = 0
    for name in sorted(os.listdir(os.path.join(root, "image"))):
        if name.startswith("fig") and name.endswith(".png"):
            n += 1
    check("配图数量", n >= 1, "%d 张" % n)
    first = None
    for name in sorted(os.listdir(os.path.join(root, "image"))):
        if name.startswith("fig") and name.endswith(".png"):
            first = os.path.join(root, "image", name)
            break
    if first:
        r = subprocess.run([sys.executable, POST, "post", "--img", first], cwd=root,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           universal_newlines=True)
        check("配图质检 qc.py post", r.returncode == 0, (r.stdout or "").strip()[:120])


def g_html(root, plain):
    files = [R.HTML_GZH, R.HTML_PLAT] if plain else [R.HTML_GZH]
    for fn in files:
        if not os.path.exists(os.path.join(root, "article", fn)):
            fail("缺 article/" + fn)
    r = subprocess.run([sys.executable, GUARD, os.path.join(root, "article", R.HTML_GZH)],
                       cwd=root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                       universal_newlines=True)
    check("排版 html_guard", r.returncode == 0)


def g_preview(root, plain):
    # 职责与验收分离：起服务由本节点 run 调 deliver.py 完成，门禁只验收。
    uf = os.path.join(root, ".preview_url")
    url = open(uf, encoding="utf-8").read().strip() if os.path.exists(uf) else ""
    check("预览地址落盘", url.startswith("http://127.0.0.1:"), url)
    # HTTP 真探活：确认本地服务确实在跑，不是只有一个残留地址文件。
    if url.startswith("http://127.0.0.1:"):
        try:
            resp = urllib.request.urlopen(url, timeout=5)
            code = resp.getcode()
            resp.read()
        except Exception:
            code = 0
        check("预览HTTP探活", code == 200, "HTTP %s" % code)


GATES = {"norm": g_norm, "source": g_source, "script": g_script,
         "figs": g_figs, "html": g_html, "preview": g_preview}


def main():
    ap = argparse.ArgumentParser(description="公众号产线节点门禁（验收者把守）")
    ap.add_argument("root", help="项目目录")
    ap.add_argument("node", choices=list(GATES), help="节点名")
    ap.add_argument("--plain", action="store_true", help="平台版双版本模式")
    ap.add_argument("--role", default="", help="把守本门禁的验收者角色（署名输出）")
    a = ap.parse_args()
    root = os.path.abspath(a.root)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sign = "[%s] " % a.role if a.role else ""
    print(sign + "验收门禁：" + a.node)
    GATES[a.node](root, a.plain)
    print(sign + "门禁结论：通过 · " + a.node)
    return 0


if __name__ == "__main__":
    sys.exit(main())
