# -*- coding: utf-8 -*-
"""第二人称敬称门禁：稿件正文里的「你 / 妳 / 你们」必须改用敬称「您」。

规范源（2026-12-07 用户确认）：fxai-voiceover-script/references/02-流程与参数.md
「硬约束」节——阿拉伯数字转中文，第二人称改敬称（你 → 您）。
原口径只管口播稿，用户 2026-12-07 明确扩到全部文章写作，并要求做成程序门禁。

调用方：
  · fxai-weixin-gzh-publisher/scripts/html_guard.py  check()  —— 建草稿 / check-html 都过它
  · fxai-voiceover-script/script_gen.py                     —— 生成口播稿时默认转敬称 + 提交前拦一道

管辖范围与豁免（避免误拦引用与代码）：
  · 只查正文可见文字；HTML 标签、属性、<style>/<script>/<!--注释--> 不查
  · Markdown 的引用行（行首 >）、围栏代码块、行内代码 `...` 不查（他人原话 / 代码）
  · 标题不归本门禁管——发布规范 13 册明确「第二人称」是 mass 档合法标题钩子

CLI：
  python second_person_guard.py check <file> [--kind md|html|auto]
  python second_person_guard.py fix   <file> [--out <path>] [--kind md|html|auto]
  python second_person_guard.py --selftest
"""
import io
import json
import re
import sys

SECOND_PERSON = re.compile(r"[你妳]")
PAIRS = (("妳们", "您们"), ("你们", "您们"), ("妳", "您"), ("你", "您"))

FENCE = re.compile(r"^\s*(```|~~~)")
BLOCKQUOTE = re.compile(r"^\s*>")
# 这些片段里的「你」不算正文：代码块 / 行内代码 / HTML 标签与属性 / 注释 / style / script
KEEP_RE = re.compile(
    r"(```.*?```|~~~.*?~~~|`[^`\n]*`|"
    r"<(?:script|style)\b[^>]*>.*?</(?:script|style)\s*>|<!--.*?-->|<[^>]+>)",
    re.I | re.S,
)
TAG_RE = re.compile(r"<[^>]+>")
BLOCK_RE = re.compile(
    r"<(?:script|style)\b[^>]*>.*?</(?:script|style)\s*>|<!--.*?-->", re.I | re.S
)
HTML_HINT = re.compile(r"<\s*(html|body|section|div|p|span|br|img|article)\b", re.I)


def _kind(text, kind):
    if kind in ("md", "html"):
        return kind
    return "html" if HTML_HINT.search(text or "") else "md"


def _blank(m):
    return "\n" * m.group(0).count("\n")


def visible_lines(text, kind="auto"):
    """产出 (行号, 去掉标签后的可见正文)；引用行与代码行产出空串。"""
    kind = _kind(text, kind)
    if kind == "html":
        t = BLOCK_RE.sub(_blank, text or "")
        for i, line in enumerate(t.splitlines(), 1):
            yield i, TAG_RE.sub("", line)
        return
    in_fence = False
    for i, line in enumerate((text or "").splitlines(), 1):
        if FENCE.match(line):
            in_fence = not in_fence
            yield i, ""
            continue
        if in_fence or BLOCKQUOTE.match(line):
            yield i, ""
            continue
        yield i, re.sub(r"`[^`\n]*`", "", TAG_RE.sub("", line))


def scan(text, kind="auto"):
    """返回命中列表：[{line, char, context}]。"""
    hits = []
    for line_no, visible in visible_lines(text, kind):
        for m in SECOND_PERSON.finditer(visible):
            a = max(0, m.start() - 16)
            b = min(len(visible), m.end() + 16)
            hits.append({"line": line_no, "char": m.group(0),
                         "context": visible[a:b].strip()})
    return hits


def check(text, kind="auto"):
    """返回违规列表，形状与 html_guard.check() 一致；空列表 = 通过。"""
    hits = scan(text, kind)
    if not hits:
        return []
    lines = sorted({h["line"] for h in hits})
    sample = "；".join("第%d行「%s」" % (h["line"], h["context"]) for h in hits[:3])
    more = " 等 %d 处" % len(hits) if len(hits) > 3 else ""
    return [{
        "problem": "正文第二人称未改敬称：%s%s（命中 %d 行：%s）"
                   % (sample, more, len(lines), ",".join(map(str, lines[:12]))),
        "fix": "把「你 / 妳 / 你们」改成「您 / 您们」；引用他人原话请放到行首 > 引用块或代码块内。",
        "count": len(hits),
    }]


def _sub_pairs(text):
    for a, b in PAIRS:
        text = text.replace(a, b)
    return text


def fix(text, kind="auto"):
    """自动改敬称，返回 (新文本, 替换数)。标签/属性/代码/引用块原样保留。"""
    kind = _kind(text, kind)
    src = text or ""

    def outside(s):
        parts = KEEP_RE.split(s)
        for i in range(0, len(parts), 2):
            parts[i] = _sub_pairs(parts[i])
        return "".join(parts)

    if kind == "html":
        out = outside(src)
    else:
        buf, in_fence = [], False
        for line in src.splitlines(True):
            if FENCE.match(line):
                in_fence = not in_fence
                buf.append(line)
            elif in_fence or BLOCKQUOTE.match(line):
                buf.append(line)
            else:
                buf.append(outside(line))
        out = "".join(buf)

    # 替换数按改动前的可见正文命中数算（标签/属性/代码/引用不计）
    n = sum(len(SECOND_PERSON.findall(v)) for _, v in visible_lines(src, kind))
    return out, n


def _selftest():
    md = "一、点给你看。\n你的图好了。\n> 他问我：你能教我吗\n```\n你的代码\n```\n用 `你的变量` 举例。"
    hits = scan(md, "md")
    assert len(hits) == 2, "md 命中数不对：%d" % len(hits)
    v = check(md, "md")
    assert v and v[0]["count"] == 2, "md 违规汇总不对"
    fixed, n = fix(md, "md")
    assert n == 2 and not scan(fixed, "md"), "md 自动修失败"
    assert "> 他问我：你能教我吗" in fixed and "你的代码" in fixed and "`你的变量`" in fixed, \
        "引用/代码被误改"

    html = '<section title="你的封面" style="color:red">你的图好了，点给你看。<!-- 你 --></section>'
    h = scan(html, "html")
    assert len(h) == 2, "html 命中数不对：%d" % len(h)
    fh, nh = fix(html, "html")
    assert nh == 2 and not scan(fh, "html"), "html 自动修失败"
    assert 'title="你的封面"' in fh and "<!-- 你 -->" in fh, "html 属性/注释被误改"
    assert "您的图好了，点给您看" in fh, "html 正文未改"

    assert not check("教程给您备好了。\n> 引用里的你", "md"), "合规稿被误拦"
    print("自测通过：md 命中/豁免/修、html 命中/属性注释豁免/修、合规稿放行")


def _main(argv):
    if "--selftest" in argv:
        _selftest()
        return 0
    if len(argv) < 2 or argv[0] not in ("check", "fix"):
        print("用法: second_person_guard.py check|fix <file> [--out path] [--kind md|html|auto] "
              "或 --selftest", file=sys.stderr)
        return 2
    cmd, path = argv[0], argv[1]
    rest = argv[2:]
    out_path = None
    kind = "auto"
    if "--out" in rest:
        out_path = rest[rest.index("--out") + 1]
    if "--kind" in rest:
        kind = rest[rest.index("--kind") + 1]
    text = io.open(path, encoding="utf-8-sig").read()
    if cmd == "check":
        payload = {"file": path, "ok": not check(text, kind),
                   "violations": check(text, kind), "hits": scan(text, kind)}
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0 if payload["ok"] else 1
    fixed, n = fix(text, kind)
    target = out_path or path
    io.open(target, "w", encoding="utf-8").write(fixed)
    print(json.dumps({"file": path, "out": target, "replaced": n,
                      "remaining": len(scan(fixed, kind))}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(_main(sys.argv[1:]))
