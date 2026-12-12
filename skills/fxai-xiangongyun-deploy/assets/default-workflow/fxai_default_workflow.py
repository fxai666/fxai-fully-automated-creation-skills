# -*- coding: utf-8 -*-
"""把指定的自定义工作流固化成 ComfyUI 前端的「内置默认图」（镜像层，不依赖浏览器）。

只做一件事：替换前端 bundle `workflowStore-*.js` 里硬编码的官方基础文生图
`var K={...},_e=JSON.stringify(K)` 中的 K，换成我们指定的那条工作流。

设计口径（2026-11-13 用户定）：
  * 不新建任何文件夹 —— 早期版本建的 `workflows/默认/` 会被清掉
  * 不注入首页跳转 —— 早期版本写进 index.html 的 `?workflows=默认` 会清掉
  * 不产生额外标签 —— 打开就是那一条，标签名就是工作流文件名
  * 指定方式就是「某一条现有工作流」，改哪条只改下面 SRC 一处

`_e = JSON.stringify(K)` 与 `window.comfyAPI.defaultGraph.defaultGraph`
都由 K 派生，所以一处替换，裸地址打开、`Load Default Workflow` 菜单全生效。

历史遗留清理（幂等，每次跑都做）：`workflows/默认/` 软链目录、
`.index.json` 里 `workflows/默认/` 的收藏、index.html 里的 FXAI_DF 注入。

用法（云端）：
    /root/miniconda3/envs/comfyui/bin/python /root/xgyscripts/fxai_default_workflow.py
    --check   只检查不写
    --revert  还原官方默认图（同时清理历史遗留）
"""
import argparse
import base64
import glob
import hashlib
import json
import os
import re
import shutil

WFROOT = "/root/ComfyUI/user/default/workflows"

# ← 要作为「打开即默认」的那一条，改这里就行（相对 workflows 根的路径）
SRC_REL = "千问2.1图片处理.json"
SRC = os.path.join(WFROOT, SRC_REL)

# 早期版本留下的东西，这里统一清掉
LEGACY_FOLDER = os.path.join(WFROOT, "默认")
LEGACY_FAV_PREFIX = "workflows/默认/"
IDXJSON = os.path.join(WFROOT, ".index.json")

MARK_RE = re.compile(r"/\*FXAI_DEFAULT_GRAPH_V1:([0-9a-f]{12})\*/")
ORIG_RE = re.compile(r"/\*FXAI_ORIG_K:([A-Za-z0-9+/=]+)\*/")
MARK_HTML_START = "<!--FXAI_DF_START-->"
MARK_HTML_END = "<!--FXAI_DF_END-->"

# 序列化那一句是 `,_e=JSON.stringify(G)`；变量名随前端打包重排变化（1.60 是 K，1.61 是 G），
# 所以不写死变量名，从这一句反查图对象。
SERIALIZE_RE = re.compile(r",_e=JSON\.stringify\(([A-Za-z_$][\w$]*)\)")


def locate_graph(t, start=0):
    """定位内置默认图：返回 (定义起点, 序列化逗号位置, 变量名)，找不到给 None。"""
    m = SERIALIZE_RE.search(t, start)
    if not m:
        return None
    var = m.group(1)
    # 官方 bundle 里是对象字面量 `G={last_node_id:...}`（裸键），但我们打进去的
    # 是 json.dumps 产物 `G={"last_node_id":"..."}`（带引号键）。两种都要认，
    # 否则「已打过补丁、但图变了要更新/还原」这一路会一律 FAIL 定位不到。
    pat = re.compile(r"(?<![\w$.])" + re.escape(var)
                     + r"=\{\s*[\"']?last_node_id[\"']?\s*:")
    last = None
    for mm in pat.finditer(t, start, m.start()):
        last = mm
    if not last:
        return None
    return last.start(), m.start(), var


def object_span(t, eq):
    """从 '=' 位置往后找对象字面量的 [起点, 终点)，跳过字符串里的括号。

    官方 bundle 是 `G={last_node_id:...}`（裸键、键序固定），我们写进去的是
    json.dumps 产物 `G={"last_node_id":...}`（带引号键、键序跟源文件一致）。
    所以「已打过补丁、图变了要更新」和「--revert 还原」这两路都不能靠
    `{last_node_id:` 前缀认位置，只能括号配平。
    """
    if eq < 0:
        return None
    i = t.find("{", eq)
    if i < 0:
        return None
    depth = 0
    q = None
    k, n = i, len(t)
    while k < n:
        c = t[k]
        if q:
            if c == "\\":
                k += 2
                continue
            if c == q:
                q = None
        elif c in "\"'":
            q = c
        elif c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return i, k + 1
        k += 1
    return None


def static_dirs():
    return sorted(glob.glob(
        "/root/miniconda3/envs/*/lib/python*/site-packages/"
        "comfyui_frontend_package/static"))


def load_graph_json():
    """读工作流，压成纯 ASCII 单行 JSON（中文转 unicode 转义，任意编码都安全）。"""
    d = json.load(open(SRC, encoding="utf-8"), strict=False)
    return json.dumps(d, ensure_ascii=True, separators=(",", ":"))


def assign_eq(t, pos):
    """跳过紧随其后的 /*FXAI_ORIG_K:...*/ 备份注释，再返回赋值号 '=' 的位置。

    🔴 不能直接 t.find("=", pos)：base64 备份段本身常以 '=' 补位结尾，
    第一个 '=' 会落进注释内部，切的时候把注释的收尾 `*/` 一起切掉，
    整段就成了未闭合注释，前端直接 `SyntaxError: Invalid or unexpected token`
    （2026-12-12 真事故，界面打不开）。必须先吃完 ORIG 注释再找 '='。
    """
    m = ORIG_RE.match(t, pos)
    if m:
        pos = m.end()
    return t.find("=", pos)


def write_checked(path, text):
    """写回前兜底校验：注释开闭必须配平，否则宁可不动也不要把 bundle 写成坏 JS。"""
    a, b = text.count("/*"), text.count("*/")
    if a != b:
        raise SystemExit("拒绝写入 %s：注释开闭不配平（%d 个 /* vs %d 个 */），"
                         "写下去前端会直接 SyntaxError" % (path, a, b))
    open(path, "w", encoding="utf-8").write(text)


def patch_bundle(path, graph, digest, check=False, revert=False):
    t = open(path, encoding="utf-8", errors="replace").read()
    mark = MARK_RE.search(t)
    body = mark.end() if mark else 0

    if revert:
        if not mark:
            return "OK：未打过补丁"
        m = ORIG_RE.search(t)
        if not m:
            return "FAIL：没有原始段备份，无法还原"
        orig = base64.b64decode(m.group(1)).decode("utf-8")
        eq = assign_eq(t, body)
        span = object_span(t, eq)
        if not span:
            return "FAIL：定位不到自定义默认图段"
        _a, b = span
        oeq = orig.find("=")
        t2 = t[:eq + 1] + orig[oeq + 1:] + t[b:]
        t2 = MARK_RE.sub("", t2)
        t2 = ORIG_RE.sub("", t2)
        if not check:
            write_checked(path, t2)
        return "OK：已还原官方默认图"

    if mark and mark.group(1) == digest:
        return "OK：已是自定义默认图（哈希一致，无需重打）"

    if mark:
        eq = assign_eq(t, body)
        span = object_span(t, eq)
        if not span:
            return "FAIL：找不到已打补丁的默认图段"
        _a, b = span
        t2 = (t[:mark.start()] + "/*FXAI_DEFAULT_GRAPH_V1:%s*/" % digest
              + t[mark.end():eq + 1] + graph + t[b:])
        if not check:
            write_checked(path, t2)
        return "OK：已更新自定义默认图（工作流有改动）"

    hit = locate_graph(t, 0)
    if not hit:
        return "SKIP：找不到内置默认图变量（前端版本可能变了）"
    a, b, var = hit
    eq = t.find("=", a)
    if eq < 0 or eq > b:
        return "SKIP：默认图变量结构不认识"
    span = object_span(t, eq)
    if not span:
        return "SKIP：默认图对象括号不配平"
    _sa, sb = span
    orig = t[a:sb]                      # 'K={...}' / 'G={...}' 整段
    b64 = base64.b64encode(orig.encode("utf-8")).decode("ascii")
    t2 = ("/*FXAI_DEFAULT_GRAPH_V1:%s*/" % digest
          + "/*FXAI_ORIG_K:" + b64 + "*/"
          + t[:eq + 1] + graph + t[sb:])
    if not check:
        write_checked(path, t2)
    return "OK：已替换内置默认图 %s（%d → %d 字节）" % (var, len(orig), len(graph) + len(var) + 1)


def strip_index(path, check=False):
    """清掉早期版本注入的首访重定向（保留下方所有内容）。"""
    t = open(path, encoding="utf-8", errors="replace").read()
    clean = re.sub(re.escape(MARK_HTML_START) + r".*?" + re.escape(MARK_HTML_END),
                   "", t, flags=re.S)
    if clean == t:
        return "OK：无首页注入"
    if not check:
        open(path, "w", encoding="utf-8").write(clean)
    return "OK：已移除首页跳转注入"


def cleanup_legacy(check=False):
    """删掉「默认」文件夹、「默认」收藏、首页注入，并报告实际做了啥。"""
    msgs = []

    # 1. workflows/默认/ 目录：只动软链与空目录，真文件一律保留
    if os.path.isdir(LEGACY_FOLDER):
        entries = os.listdir(LEGACY_FOLDER)
        real = [e for e in entries if not os.path.islink(os.path.join(LEGACY_FOLDER, e))]
        if real:
            msgs.append("保留 workflows/默认/：里面有真实文件 %s（不是我们建的软链）" % real[:3])
        else:
            if not check:
                for e in entries:
                    os.remove(os.path.join(LEGACY_FOLDER, e))
                shutil.rmtree(LEGACY_FOLDER, ignore_errors=True)
            msgs.append("%s 已删除 workflows/默认/（%d 个软链）"
                        % ("[预演]" if check else "[已删]", len(entries)))
    else:
        msgs.append("OK：没有 workflows/默认/ 目录")

    # 2. .index.json 里的「默认」收藏
    if os.path.isfile(IDXJSON):
        try:
            raw = json.load(open(IDXJSON, encoding="utf-8"))
        except Exception:
            raw = None
        if isinstance(raw, dict):
            fav = raw.get("favorites", [])
            left = [f for f in fav if not str(f).startswith(LEGACY_FAV_PREFIX)]
            if len(left) != len(fav):
                if not check:
                    if left or set(raw) - {"favorites"}:
                        open(IDXJSON, "w", encoding="utf-8").write(
                            json.dumps({**raw, "favorites": left}, ensure_ascii=False))
                    else:
                        os.remove(IDXJSON)
                msgs.append("%s 已从 .index.json 移除「默认」收藏（剩 %d 条%s）"
                            % ("[预演]" if check else "[已改]", len(left),
                               "，文件已删" if not left else ""))
            else:
                msgs.append("OK：.index.json 无「默认」收藏")
        else:
            msgs.append("SKIP：.index.json 格式不认识，未动")
    else:
        msgs.append("OK：没有 .index.json")
    return msgs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--revert", action="store_true")
    a = ap.parse_args()

    if not os.path.isfile(SRC):
        raise SystemExit("找不到要指定的工作流：%s" % SRC)
    graph = "" if a.revert else load_graph_json()
    digest = hashlib.sha1(graph.encode("ascii")).hexdigest()[:12]
    print("指定工作流：%s (%d 字节 ASCII JSON, sha1=%s)"
          % (SRC_REL, len(graph), digest))

    for m in cleanup_legacy(a.check):
        print("  " + m)

    dirs = static_dirs()
    print("找到 %d 个前端 static 目录" % len(dirs))
    for d in dirs:
        print("\n--- %s" % d)
        idx = os.path.join(d, "index.html")
        if os.path.isfile(idx):
            print("  index.html :", strip_index(idx, a.check))
        for w in sorted(glob.glob(os.path.join(d, "assets", "workflowStore-*.js"))):
            print("  %s : %s" % (os.path.basename(w),
                                 patch_bundle(w, graph, digest, a.check, a.revert)))
    print("\n[完成] %s" % ("（只检查，未写入）" if a.check else ""))


if __name__ == "__main__":
    main()
