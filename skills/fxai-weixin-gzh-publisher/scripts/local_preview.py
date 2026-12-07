# -*- coding: utf-8 -*-
"""本地预览服务：指定项目物理路径即可起服务，在浏览器里看带图文章；看完 stop 关掉给下一个项目用。

纯标准库实现，任何 Python 3 都能跑（不依赖 Pillow）。

用法：
    python local_preview.py start <项目目录> [端口]     起服务（默认 8765）
    python local_preview.py stop  [端口]                关服务（默认 8765，按端口杀）
    python local_preview.py status                      列出在跑的预览服务
    python local_preview.py make  <项目目录>            只生成 预览.html 不起服务

起服务后浏览器打开：http://127.0.0.1:<端口>/预览.html

为什么需要它（解决本地预览图片不显示）：
  - md 里写 `image/fig1.png`，但 md 在 doc/ 子目录，编辑器按 md 所在目录解析成
    doc/image/fig1.png，找不到，图片空白。
  - 本服务把项目目录设为 web root，md 转 HTML 时把图片路径重写成
    `/<图所在目录>/<文件名>` 的 web-root 绝对路径，浏览器一定能加载，
    跟 md 在哪个子目录、图在哪个子目录都无关。
  - 生成的 HTML 里图片不会写成 Windows 绝对路径（file:// 或换环境会断）。
"""
import http.server
import os
import re
import socketserver
import sys
import urllib.parse

DEFAULT_PORT = 8765
HTML_NAME = "预览.html"


def find_image(root, rel):
    """给定 md 里的图片相对路径，返回相对 web root 的绝对路径（正斜杠）。"""
    name = os.path.basename(rel)
    for sub in ("image", "doc/image", "images", "doc/images"):
        p = os.path.join(root, sub, name)
        if os.path.exists(p):
            return "/" + sub + "/" + urllib.parse.quote(name)
    return "/" + name


def inline(s):
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    return s


def md_to_html(text, root):
    out = []
    for ln in text.splitlines():
        line = ln.strip()
        if not line:
            continue
        m = re.match(r"^!\[(.*?)\]\(([^)]+?)(?:\s+\"([^\"]*)\")?\)$", line)
        if m:
            alt, rel, title = m.group(1), m.group(2), m.group(3) or ""
            src = find_image(root, rel)
            out.append('<figure><img src="%s" alt="%s"><figcaption>%s</figcaption></figure>'
                       % (src, alt, title or alt))
            continue
        if line.startswith("::pill"):
            out.append('<div class="pill">%s</div>' % inline(line[len("::pill"):].strip()))
            continue
        m = re.match(r"^(#{1,3})\s+(.*)$", line)
        if m:
            lv = len(m.group(1))
            out.append("<h%d>%s</h%d>" % (lv, inline(m.group(2)), lv))
            continue
        if line == "---":
            out.append("<hr>")
            continue
        out.append("<p>%s</p>" % inline(line))
    return "\n".join(out)


CSS = """
body{max-width:760px;margin:0 auto;padding:28px 22px 60px;font-family:'Microsoft YaHei',sans-serif;
 color:#333;background:#fff;line-height:1.9}
h1{font-size:28px;color:#16233b;line-height:1.4}
h2{font-size:20px;color:#16233b;border-left:4px solid #ff6b35;padding-left:12px;margin-top:34px}
h3{font-size:18px;color:#16233b;margin-top:26px}
p{font-size:17px;margin:0 0 16px}
strong{color:#ff6b35}
img{width:100%;height:auto;border-radius:10px;display:block}
figure{margin:26px 0;text-align:center}
figcaption{font-size:13px;color:#999;margin-top:8px}
hr{height:1px;background:#eee;border:0;margin:28px 0}
.pill{display:inline-block;background:#fff2ec;border:1px solid #ffd2bd;color:#d24a12;
 border-radius:24px;padding:6px 16px;font-size:15px;margin:8px 0 20px}
code{background:#f5f5f5;padding:1px 5px;border-radius:4px}
.banner{background:#eef7ff;border:1px solid #bfe0ff;color:#1a6fa8;border-radius:10px;
 padding:12px 16px;font-size:14px;margin-bottom:24px}
.tabs{margin-bottom:20px}
.tabs a{display:inline-block;margin-right:12px;padding:6px 14px;border:1px solid #ffd2bd;
 border-radius:18px;color:#d24a12;text-decoration:none;font-size:14px}
.tabs a.on{background:#ff6b35;color:#fff;border-color:#ff6b35}
"""


def build_html(root, banner_note=""):
    """在项目根目录生成 预览.html，返回路径。"""
    md = os.path.join(root, "doc", "正文.md")
    if not os.path.exists(md):
        md = os.path.join(root, "正文.md")
    if not os.path.exists(md):
        raise SystemExit("找不到正文.md：%s" % md)
    with open(md, "r", encoding="utf-8") as f:
        body = md_to_html(f.read(), root)

    tabs = ""
    if os.path.exists(os.path.join(root, "doc", "正文_平台版.md")):
        tabs = ('<div class="tabs"><a class="on" href="/预览.html">公众号版</a>'
                '<a href="/预览_平台版.html">平台版</a></div>')
        with open(os.path.join(root, "doc", "正文_平台版.md"), "r", encoding="utf-8") as f:
            pbody = md_to_html(f.read(), root)
        with open(os.path.join(root, "预览_平台版.html"), "w", encoding="utf-8") as f:
            f.write(page(CSS, root, pbody, banner_note, tabs_platform(), "平台版"))

    out = os.path.join(root, HTML_NAME)
    with open(out, "w", encoding="utf-8") as f:
        f.write(page(CSS, root, body, banner_note, tabs, "公众号版"))
    return out


def tabs_platform():
    return ('<div class="tabs"><a href="/预览.html">公众号版</a>'
            '<a class="on" href="/预览_平台版.html">平台版</a></div>')


def page(css, root, body, note, tabs, label):
    return ("<!doctype html><html lang='zh-CN'><head><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width,initial-scale=1'>"
            "<title>%s · 本地预览</title><style>%s</style></head><body>"
            "<div class='banner'>本地预览 · %s · web root = %s%s</div>%s%s</body></html>"
            % (label, css, label, root, note, tabs, body))


class Silent(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def cmd_start(root, port):
    root = os.path.abspath(root)
    out = build_html(root)
    print("项目目录:", root)
    print("已生成:", out)
    handler = lambda *a, **kw: Silent(*a, directory=root, **kw)
    try:
        with socketserver.TCPServer(("127.0.0.1", port), handler) as httpd:
            print("服务已启动: http://127.0.0.1:%d/%s" % (port, urllib.parse.quote(HTML_NAME)), flush=True)
            print("看完按 Ctrl+C 关闭，或另开终端跑: local_preview.py stop %d" % port, flush=True)
            httpd.serve_forever()
    except OSError as e:
        raise SystemExit("端口 %d 起不来（可能被占用）：%s\n先跑 stop %d 或用别的端口" % (port, e, port))


def cmd_stop(port):
    """按端口找到并结束预览服务进程（只匹配 local_preview.py，不误杀别的）。"""
    import subprocess
    pat = "local_preview.py"
    try:
        out = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True,
                             text=True, encoding="utf-8", errors="ignore").stdout
    except Exception as e:
        raise SystemExit("netstat 失败：%s" % e)
    pids = set()
    for line in out.splitlines():
        if "127.0.0.1:%d" % port in line and "LISTENING" in line.upper():
            pid = line.split()[-1]
            if pid.isdigit():
                pids.add(pid)
    if not pids:
        print("端口 %d 上没有在跑的预览服务" % port)
        return
    killed = []
    for pid in pids:
        try:
            info = subprocess.run(["wmic", "process", "where", "ProcessId=%s" % pid, "get",
                                   "CommandLine", "/value"], capture_output=True,
                                  text=True, encoding="utf-8", errors="ignore").stdout
        except Exception:
            info = ""
        if pat in info or not info.strip():
            subprocess.run(["taskkill", "/PID", pid, "/F"], capture_output=True)
            killed.append(pid)
    print("已关闭端口 %d 上的预览服务进程: %s" % (port, ", ".join(killed) or "无"))


def cmd_status():
    import subprocess
    out = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True,
                         text=True, encoding="utf-8", errors="ignore").stdout
    seen = set()
    for line in out.splitlines():
        if "LISTENING" in line.upper() and re.search(r"127\.0\.0\.1:\d{4,5}\b", line):
            addr = re.search(r"127\.0\.0\.1:(\d{4,5})\b", line).group(0)
            if addr not in seen:
                seen.add(addr)
                print("  http://%s/" % addr)
    if not seen:
        print("  当前没有本机监听的预览服务")


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return
    cmd = sys.argv[1]
    if cmd == "start":
        if len(sys.argv) < 3:
            raise SystemExit("用法: local_preview.py start <项目目录> [端口]")
        cmd_start(sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else DEFAULT_PORT)
    elif cmd == "stop":
        cmd_stop(int(sys.argv[2]) if len(sys.argv) > 2 else DEFAULT_PORT)
    elif cmd == "status":
        cmd_status()
    elif cmd == "make":
        if len(sys.argv) < 3:
            raise SystemExit("用法: local_preview.py make <项目目录>")
        print("已生成:", build_html(os.path.abspath(sys.argv[2])))
    else:
        raise SystemExit("未知命令: %s（可用 start / stop / status / make）" % cmd)


if __name__ == "__main__":
    main()
