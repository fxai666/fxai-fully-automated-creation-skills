# -*- coding: utf-8 -*-
import os
import re
import sys

P_STYLE = "font-size:17px;color:#333;line-height:1.9;letter-spacing:.5px;margin:0 0 16px 0;"
H_STYLE = ("font-size:20px;font-weight:700;color:#16233b;border-left:4px solid #ff6b35;"
           "padding-left:12px;margin:34px 0 16px 0;")
LI_STYLE = "font-size:17px;color:#333;line-height:1.9;letter-spacing:.5px;margin:0 0 12px 6px;"


def strong(t):
    return re.sub(r"\*\*(.+?)\*\*", r'<strong style="color:#16233b;">\1</strong>', t)


def esc(t):
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def figure(root, path, tip):
    if not os.path.isabs(path):
        path = os.path.join(root, path)
    path = path.replace("/", "\\").replace(".png", ".jpg")
    return ('<section style="text-align:center;margin:22px 0 10px 0;">\n'
            f'<img src="{path}" style="max-width:100%;height:auto;vertical-align:top;'
            'display:block;margin:0 auto;" />\n'
            f'<div style="margin-top:8px;font-size:13px;color:#999;line-height:1.7;">{esc(tip)}</div>\n'
            "</section>\n"
            '<section style="height:1px;background:#eee;margin:28px 0;"></section>')


def pill(text):
    """仙宫云双版本模板：首屏胶囊标签。"""
    dot = ('<span style="display:inline-block;width:6px;height:6px;border-radius:3px;'
           'background-color:#ff6b35;vertical-align:middle;margin-right:8px;"></span>')
    return ('<section style="text-align:center;margin:26px 0 30px 0;">'
            '<span style="display:inline-block;padding:11px 26px 11px 22px;background-color:#fff2ec;'
            'border:1px solid #ffd2bd;border-radius:24px;font-size:15px;color:#d24a12;'
            'letter-spacing:1px;line-height:1.5;">' + dot + esc(text.rstrip("。")) + '</span></section>')


_BOX_OPEN = ('<section style="background-color:#fff7f2;border:1px solid #ffd9c4;'
             'border-radius:16px;padding:24px 22px 22px 22px;margin:32px 0 6px 0;">')
_CODE_RE = re.compile(r"^\*\*([A-Z0-9]{4,10})\*\*$")


def welfare_box(parts):
    """仙宫云双版本模板：文末纯文字福利块，邀请码进白底虚线框便于长按复制。"""
    parts = [x.strip() for x in parts if x.strip()]
    out = [_BOX_OPEN]
    for k, seg in enumerate(parts):
        m = _CODE_RE.match(seg)
        if m:
            out.append('<section style="text-align:center;font-size:23px;font-weight:700;color:#d94f1b;'
                       'letter-spacing:5px;background-color:#ffffff;border:1px dashed #ffb894;'
                       'border-radius:10px;padding:12px 0 12px 5px;margin:0 0 14px 0;">'
                       + m.group(1) + "</section>")
            continue
        m2 = re.match(r"^\*\*(.+?)\*\*$", seg)
        if m2 and k == 0:
            out.append('<section style="font-size:15px;font-weight:700;color:#d94f1b;'
                       'letter-spacing:1px;margin:0 0 14px 0;">' + esc(m2.group(1)) + "</section>")
            continue
        style = ('font-size:15px;color:#4b4b4b;line-height:1.9;margin:0 0 12px 0;'
                 if k < len(parts) - 1 else
                 'font-size:13px;color:#8a8a8a;line-height:1.8;margin:0;')
        out.append('<section style="' + style + '">'
                   + strong(esc(seg.replace("\n", "<br/>"))) + "</section>")
    out.append("</section>")
    return "\n".join(out)


def main():
    if len(sys.argv) < 2:
        sys.exit("用法: python md2html.py <项目目录> [正文文件] [标题] [输出名]")
    root = os.path.abspath(os.path.expanduser(sys.argv[1]))
    src = os.path.join(root, sys.argv[2] if len(sys.argv) > 2 else os.path.join("doc", "正文.md"))
    title = sys.argv[3] if len(sys.argv) > 3 else ""
    if len(sys.argv) > 4:
        name = sys.argv[4]
    else:
        name = "平台版.html" if "平台版" in os.path.basename(src) else "公众号版.html"
    out = os.path.join(root, "article", name)

    with open(src, encoding="utf-8") as f:
        raw = f.read().replace("\r\n", "\n")
    blocks = [b.strip() for b in raw.split("\n\n") if b.strip()]

    body = ['<section style="padding:0 20px;">']
    i = 0
    while i < len(blocks):
        b = blocks[i]
        if b.startswith("**仙友专属福利**"):
            inner = [b]
            j = i + 1
            while j < len(blocks) and blocks[j] != "---" and not blocks[j].startswith("— "):
                inner.append(blocks[j])
                j += 1
            body.append(welfare_box(inner))
            i = j
            continue
        if b == "---" and i + 1 < len(blocks) and blocks[i + 1].startswith("**仙友专属福利**"):
            i += 1
            continue
        mp = re.match(r"^::pill\s+(.+)$", b, flags=re.S)
        if mp:
            body.append(pill(mp.group(1).strip()))
            i += 1
            continue
        if b.startswith("# "):
            body.append('<section style="font-size:20px;font-weight:700;color:#16233b;'
                        'border-left:4px solid #ff6b35;padding-left:12px;margin:0 0 20px 0;">'
                        + strong(esc(b[2:].strip())) + "</section>")
            i += 1
            continue
        if b.startswith("## "):
            if b.startswith("## —"):
                body.append('<section style="font-size:15px;color:#888;line-height:1.8;'
                            'text-align:center;margin:0 0 26px 0;">'
                            + strong(esc(b[3:].strip())) + "</section>")
            else:
                body.append('<section style="' + H_STYLE + '">'
                            + strong(esc(b[3:].strip())) + "</section>")
            i += 1
            continue
        m = re.match(r'^!\[(.*?)\]\((.*?)\s+"(.*?)"\)$', b)
        if m:
            body.append(figure(root, m.group(2), m.group(3)))
            i += 1
            continue
        if b == "---":
            body.append('<section style="height:1px;background:#eee;margin:34px 0 22px 0;"></section>')
            i += 1
            continue
        if b.startswith("— "):
            body.append('<section style="text-align:center;margin:0 0 10px 0;">'
                        '<div style="font-size:13px;color:#bbb;line-height:1.7;margin-top:34px;">'
                        + esc(b) + "</div></section>")
            i += 1
            continue
        if b.startswith("- "):
            for ln in b.split("\n"):
                ln = ln.strip()
                if ln.startswith("- "):
                    body.append('<section style="' + LI_STYLE + '">• '
                                + strong(esc(ln[2:])) + "</section>")
            i += 1
            continue
        if re.match(r"^\d+\.\s", b):
            for ln in b.split("\n"):
                ln = ln.strip()
                m2 = re.match(r"^(\d+)\.\s+(.*)$", ln)
                if m2:
                    body.append('<section style="' + LI_STYLE + '">' + m2.group(1) + ". "
                                + strong(esc(m2.group(2))) + "</section>")
            i += 1
            continue
        body.append('<section style="' + P_STYLE + '">'
                    + strong(esc(b.replace("\n", "<br/>"))) + "</section>")
        i += 1

    body.append("</section>")
    html = ('<!DOCTYPE html>\n<html lang="zh-CN">\n<head>\n<meta charset="UTF-8" />\n'
            "<title>" + esc(title) + "</title>\n</head>\n"
            '<body style="margin:0;padding:0;background:#fff;">\n\n'
            + "\n\n".join(body) + "\n</body>\n</html>\n")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        f.write(html)
    print("写出", out, len(html), "字符")


if __name__ == "__main__":
    main()
