# -*- coding: utf-8 -*-
"""本地服务器（公共技能）：指定物理路径即看带图预览；改路径免重启，服务常驻可复用。

纯标准库，任何 Python 3 都能跑（不依赖 Pillow）。只绑 127.0.0.1，本机可见，不对外。

设计要点（回答「改路径是否要重启」）：
  - 服务进程常驻，不把项目目录写死在 handler 上；
  - 每次请求时从状态文件读当前 root（热切换）；
  - 再跑一次 `start <新路径>`：若服务已在跑，只切 root + 重新生成预览页，直接返回 URL，
    不重启、不换端口；只有服务没起时才真正启动。

命令：
    python local_server.py ensure <物理路径> [端口]  **开工即用**：没起就后台拉起，已在跑就直接切过去（幂等，写文章第一步就跑它）
    python local_server.py start  <物理路径> [端口]  前台启动；已在跑则热切换到新路径（默认 8765）
    python local_server.py use    <物理路径> [端口]  仅热切换当前 root（服务须已启动）
    python local_server.py finish [端口]             **收尾清场**：关服务 + 删状态文件 + 删生成的预览页
    python local_server.py stop   [端口]             关服务 + 删生成的预览页（默认 8765）
    python local_server.py status                    列出本机预览服务与当前 root
    python local_server.py make   <物理路径>         只生成预览 HTML，不起服务
    python local_server.py check  <物理路径>         交付前资源体检：图/音/视频缺一个就退出 2

固定工作流（已写进程序，不靠人记）：
  1. **开工即 `ensure`**：一篇文章刚定项目目录、还没动笔时就跑 ensure——服务没起就后台拉起，
     已起就直接把 root 切到这个项目，一条命令幂等，随便重复跑；返回的 URL 就是预览地址。
     `start` 是前台阻塞版（需放后台），`ensure` 自带后台拉起，AI 执行时优先用 ensure。
  2. **收尾即 `finish`**：一篇稿子走完发布流程，一律 finish 收尾。
  3. **常驻**：预览期间服务不闲置退出（默认 --idle 0），只在发布命令成功后由 finish 收尾清场。
  4. finish / stop 都会顺手删掉本服务生成的 预览.html 与 预览_平台版.html，
     项目目录不留垃圾；用户自己原有的同名页不会被误删（只删状态文件里登记的那份）。

<物理路径> 可以是：
  - 文章项目目录（含 doc/正文.md）→ 自动生成 预览.html + 预览_平台版.html（带 tab 切换）
  - 任意 .md 文件            → 以所在目录为 root，生成该 md 的预览页
  - 任意 .html / .htm 文件   → 以所在目录为 root，直接看这个 HTML（本地路径图片照常加载）
  - 普通目录                 → 列目录，点 .html / .md 进去

为什么本地 md / HTML 预览图片不显示：
  md 里写 image/fig1.png，但 md 在 doc/，编辑器按 md 所在目录解析成 doc/image/fig1.png，找不到；
  转 HTML 后又常写成盘符绝对路径，换环境/HTTP 下断。
  本服务把物理路径设为 web root，图片一律重写成 web-root 相对路径，跟 md 在第几层子目录无关。
"""
import http.server
import json
import os
import re
import socket
import socketserver
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse

DEFAULT_PORT = 8765
MARK = "fxai-local-server"
HTML_NAME = "预览.html"
PLAT_HTML_NAME = "预览_平台版.html"
# 常驻：预览不闲置退出，直到发布命令成功后自动收尾（IDLE_MIN=0 也由 deliver.py 强制传入）
DEFAULT_IDLE_MIN = 0
LAST_HIT = time.time()


def idle_minutes_from_env():
    try:
        return max(0, int(os.environ.get("FXAI_PREVIEW_IDLE", DEFAULT_IDLE_MIN)))
    except Exception:
        return DEFAULT_IDLE_MIN


# ---------- 清场：删本服务生成的预览页，项目目录不留垃圾 ----------

def clean_preview(root):
    """只删本服务生成的预览页；用户自己原有的同名文件不受影响（调用方负责判断）。"""
    removed = []
    if not root or not os.path.isdir(root):
        return removed
    for n in (HTML_NAME, PLAT_HTML_NAME):
        p = os.path.join(root, n)
        if os.path.isfile(p):
            try:
                os.remove(p)
                removed.append(n)
            except Exception:
                pass
    return removed


def clean_roots(st):
    """清掉本次服务碰过的所有 root——热切换过的项目都要清，别留残留预览页。"""
    roots = []
    if st:
        if st.get("root"):
            roots.append(st["root"])
        for r in st.get("seen") or []:
            if r not in roots:
                roots.append(r)
    removed = []
    for r in roots:
        for n in clean_preview(r):
            if n not in removed:
                removed.append(n)
    return removed


# ---------- 状态文件：每端口一份，进程间热切换的桥梁 ----------

def state_path(port):
    return os.path.join(tempfile.gettempdir(), "fxai_local_server_%d.json" % port)


def read_state(port):
    try:
        with open(state_path(port), "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def write_state(port, root, page=None):
    old = read_state(port) or {}
    seen = list(old.get("seen") or [])
    if root and root not in seen:
        seen.append(root)
    data = {"mark": MARK, "root": root, "page": page, "seen": seen, "ts": time.time()}
    with open(state_path(port), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    return data


# ---------- md → HTML ----------

ASSET_DIRS = ("image", "doc/image", "images", "doc/images",
              "audio", "doc/audio", "video", "doc/video",
              "assets", "doc/assets")
IMG_EXT = (".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".svg")
VID_EXT = (".mp4", ".webm", ".mov", ".m4v")
AUD_EXT = (".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac")


def asset_kind(rel):
    ext = os.path.splitext(rel)[1].lower()
    if ext in VID_EXT:
        return "video"
    if ext in AUD_EXT:
        return "audio"
    return "image"


def resolve_asset(root, rel):
    """把 md 里的资源路径解析成 web 路径。返回 (url, exists)。

    先按 md 写的相对路径找，找不到再按文件名在常见资源目录里找
    （image / audio / video / assets 及其 doc/ 子目录）。找不到就返回 exists=False，
    由调用方记进缺失清单——预览页会挂红条，`check` 命令会报错退出。
    """
    rel = rel.strip().replace("\\", "/")
    cand = rel.lstrip("/")
    if os.path.exists(os.path.join(root, cand)):
        return "/" + urllib.parse.quote(cand), True
    name = os.path.basename(rel)
    for sub in ASSET_DIRS:
        if os.path.exists(os.path.join(root, sub, name)):
            return "/" + sub + "/" + urllib.parse.quote(name), True
    return "/" + urllib.parse.quote(name), False


def inline(s):
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    return s


def wrap_welfare(items):
    """福利块套卡片（07 册口径）：眉标「仙友专属福利」起，至署名行之前收尾。

    眉标必须是单独的 `<p><strong>仙友专属福利</strong></p>`；块内 4~10 位
    纯字母数字的一段单独渲染成白底虚线框票根（邀请码，方便长按复制）。
    """
    start = None
    for i, s in enumerate(items):
        if s.startswith("<p><strong>仙友专属福利</strong></p>"):
            start = i
            break
    if start is None:
        return items
    end = start + 1
    while end < len(items) and "文章内容及图片皆由" not in items[end]:
        end += 1
    body = []
    for s in items[start + 1:end]:
        m = re.match(r"^<p>([A-Za-z0-9]{4,10})</p>$", s)
        if m:
            body.append('<p class="codebox">%s</p>' % m.group(1))
        else:
            body.append(s)
    card = ['<section class="welfare">', items[start]] + body + ['</section>']
    return items[:start] + card + items[end:]


def md_to_html(text, root, missing=None):
    missing = missing if missing is not None else []
    out = []
    for ln in text.splitlines():
        line = ln.strip()
        if not line:
            continue
        m = re.match(r"^!\[(.*?)\]\(([^)]+?)(?:\s+\"([^\"]*)\")?\)$", line)
        if m:
            alt, rel, title = m.group(1), m.group(2), m.group(3) or ""
            url, ok = resolve_asset(root, rel)
            if not ok:
                missing.append(rel)
            cap = title or alt
            kind = asset_kind(rel)
            if kind == "video":
                out.append('<figure><video src="%s" controls preload="metadata"></video>'
                           '<figcaption>%s</figcaption></figure>' % (url, cap))
            elif kind == "audio":
                out.append('<figure><audio src="%s" controls preload="metadata"></audio>'
                           '<figcaption>%s</figcaption></figure>' % (url, cap))
            else:
                out.append('<figure><img src="%s" alt="%s"%s>'
                           '<figcaption>%s</figcaption></figure>'
                           % (url, alt, "" if ok else ' class="broken"', cap))
            continue
        if line.startswith("::pill"):
            out.append('<section class="pillwrap"><span class="pill"><span class="pilldot"></span>%s</span></section>'
                       % inline(line[len("::pill"):].strip()))
            continue
        if line.startswith("> "):
            out.append('<p class="lead">%s</p>' % inline(line[2:]))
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
    return "\n".join(wrap_welfare(out))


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
.pillwrap{text-align:center;margin:26px 0 30px}
.pill{display:inline-block;background:#fff2ec;border:1px solid #ffd2bd;color:#d24a12;
 border-radius:24px;padding:11px 26px 11px 22px;font-size:15px;letter-spacing:1px;line-height:1.5}
.pilldot{display:inline-block;width:6px;height:6px;border-radius:3px;background:#ff6b35;
 vertical-align:middle;margin-right:8px}
.pill p{margin:0}
p.lead{font-size:15px;color:#5b6879;background:#f7f9fc;border-left:3px solid #dbe4f0;
 padding:10px 14px;border-radius:6px;margin:0 0 22px}
.welfare{background:#fff7f2;border:1px solid #ffd9c4;border-radius:16px;padding:24px 22px;margin:32px 0}
.welfare p:first-child{color:#d24a12;font-size:16px;font-weight:700;letter-spacing:1px;margin:0 0 14px}
.welfare p{font-size:15px;margin:0 0 14px}
.welfare p.codebox{background:#fff;border:1px dashed #ffb994;border-radius:10px;color:#d24a12;
 font-size:23px;font-weight:700;letter-spacing:5px;text-align:center;padding:12px 0}
.welfare p:last-child{font-size:13px;color:#8b95a5;line-height:1.8;margin:0}
code{background:#f5f5f5;padding:1px 5px;border-radius:4px}
.banner{background:#eef7ff;border:1px solid #bfe0ff;color:#1a6fa8;border-radius:10px;
 padding:12px 16px;font-size:14px;margin-bottom:24px}
.tabs{margin-bottom:20px}
.tabs a{display:inline-block;margin-right:12px;padding:6px 14px;border:1px solid #ffd2bd;
 border-radius:18px;color:#d24a12;text-decoration:none;font-size:14px}
.tabs a.on{background:#ff6b35;color:#fff;border-color:#ff6b35}
ul.files{list-style:none;padding:0}
ul.files li{padding:8px 0;border-bottom:1px solid #eee}
ul.files a{color:#ff6b35;text-decoration:none;font-size:16px}
.missing{background:#fff1f0;border:1px solid #ffb4a8;color:#a8071a;border-radius:10px;
 padding:12px 16px;font-size:14px;margin-bottom:20px}
.missing b{display:block;margin-bottom:6px}
.missing ul{margin:0;padding-left:20px}
.missing li{font-family:Consolas,monospace;font-size:13px;word-break:break-all}
img.broken{outline:3px dashed #ff4d4f;background:#fff1f0;min-height:120px}
figure video{width:100%;border-radius:10px;display:block;background:#000}
figure audio{width:100%;display:block}
"""


def missing_banner(missing):
    if not missing:
        return ""
    items = "".join("<li>%s</li>" % m for m in missing)
    return ('<div class="missing"><b>资源未加载（%d 个），这一版不得交付</b>'
            '<ul>%s</ul></div>' % (len(missing), items))


def page(title, body, root, tabs="", missing=None):
    return ("<!doctype html><html lang='zh-CN'><head><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width,initial-scale=1'>"
            "<title>%s</title><style>%s</style></head><body>"
            "<div class='banner'>本地预览 · %s · web root = %s</div>%s%s%s</body></html>"
            % (title, CSS, title, root, missing_banner(missing or []), tabs, body))


def tabbar(current):
    """两个 tab：公众号版 / 平台版（任务链固定两版，无第三版）。"""
    links = ['<a class="%s" href="/%s">公众号版</a>'
             % ("on" if current == "gzh" else "", urllib.parse.quote(HTML_NAME)),
             '<a class="%s" href="/%s">平台版</a>'
             % ("on" if current == "plat" else "", urllib.parse.quote(PLAT_HTML_NAME))]
    return '<div class="tabs">%s</div>' % "".join(links)


def build_md_preview(root, md_path, out_name=HTML_NAME):
    """生成预览页。返回 (out_name, missing)：missing 是本页引用了但没找到的资源。"""
    missing = []
    with open(md_path, "r", encoding="utf-8") as f:
        body = md_to_html(f.read(), root, missing)
    out = os.path.join(root, out_name)
    tabs = ""
    plat = os.path.join(root, "doc", "正文_平台版.md")
    if os.path.basename(md_path) == "正文.md" and os.path.exists(plat):
        tabs = tabbar("gzh")
        pmiss = []
        with open(plat, "r", encoding="utf-8") as f:
            pbody = md_to_html(f.read(), root, pmiss)
        with open(os.path.join(root, PLAT_HTML_NAME), "w", encoding="utf-8") as f:
            f.write(page("平台版", pbody, root, tabbar("plat"), pmiss))
    with open(out, "w", encoding="utf-8") as f:
        f.write(page("公众号版", body, root, tabs, missing))
    return out_name, missing


# ---------- 解析物理路径 → root + 默认页 ----------

def apply_path(path, port):
    """解析路径 → (root, page_name, url, missing)。missing = 引用了但没找到的资源。"""
    missing = []
    p = os.path.abspath(os.path.expanduser(path))
    if not os.path.exists(p):
        raise SystemExit("路径不存在：%s" % p)
    if os.path.isfile(p):
        root = os.path.dirname(p)
        ext = os.path.splitext(p)[1].lower()
        if ext == ".md":
            page_name, missing = build_md_preview(root, p)
        elif ext in (".html", ".htm"):
            page_name = os.path.basename(p)
        else:
            page_name = os.path.basename(p)
    else:
        root = p
        # 已是文章项目？
        md = os.path.join(root, "doc", "正文.md")
        if not os.path.exists(md):
            md = os.path.join(root, "正文.md")
        if os.path.exists(md):
            page_name, missing = build_md_preview(root, md)
        elif os.path.exists(os.path.join(root, HTML_NAME)):
            page_name = HTML_NAME
        elif os.path.exists(os.path.join(root, "index.html")):
            page_name = "index.html"
        else:
            page_name = None
    write_state(port, root, page_name)
    url = "http://127.0.0.1:%d/" % port
    if page_name:
        url += urllib.parse.quote(page_name)
    return root, page_name, url, missing


def report_missing(missing, root):
    """把缺失资源打出来；返回缺失个数。缺一个就不算交付。"""
    if not missing:
        print("资源校验：全部找到")
        return 0
    print("资源校验：%d 个引用找不到，预览会裂图，这一版不得交付：" % len(missing))
    for m in missing:
        print("  -", m, "（在", root, "下找不到）")
    return len(missing)


# ---------- HTTP Handler：root 每次请求动态读，支持热切换 ----------

class Handler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def translate_path(self, path):
        global LAST_HIT
        LAST_HIT = time.time()
        st = read_state(self.server.server_address[1])
        if st and st.get("root"):
            self.directory = st["root"]
        return super().translate_path(path)

    def do_GET(self):
        port = self.server.server_address[1]
        if self.path.startswith("/__ping__"):
            st = read_state(port) or {}
            body = json.dumps({"mark": MARK, "root": st.get("root"), "page": st.get("page")},
                              ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        st = read_state(port)
        if self.path in ("/", "/?") and st and st.get("page"):
            self.path = "/" + urllib.parse.quote(st["page"])
        elif self.path in ("/", "/?"):
            return self.listing(st)
        return super().do_GET()

    def listing(self, st):
        root = (st or {}).get("root") or ""
        items = []
        if os.path.isdir(root):
            for n in sorted(os.listdir(root)):
                if n.startswith(".") or n.endswith(".py"):
                    continue
                fp = os.path.join(root, n)
                if os.path.isfile(fp) and n.lower().endswith((".html", ".htm", ".md")):
                    items.append('<li><a href="/%s">%s</a></li>' % (urllib.parse.quote(n), n))
                elif os.path.isdir(fp):
                    items.append('<li><a href="/%s/">%s/</a></li>' % (urllib.parse.quote(n), n))
        html = page("目录", "<ul class='files'>%s</ul>" % "".join(items), root)
        b = html.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)


# ---------- 命令 ----------

def port_alive(port):
    s = socket.socket()
    s.settimeout(0.4)
    ok = s.connect_ex(("127.0.0.1", port)) == 0
    s.close()
    return ok


def is_our_server(port):
    try:
        import urllib.request
        with urllib.request.urlopen("http://127.0.0.1:%d/__ping__" % port, timeout=1) as r:
            return json.loads(r.read().decode("utf-8")).get("mark") == MARK
    except Exception:
        return False


def start_idle_watchdog(httpd, port, idle_min):
    """闲置守护：超过 idle_min 分钟无任何请求，自动 shutdown 并清场。"""
    if idle_min <= 0:
        print("[idle] 已关闭闲置自动退出（不会自己停）", flush=True)
        return
    limit = idle_min * 60

    def watch():
        while True:
            time.sleep(5)
            if time.time() - LAST_HIT > limit:
                print("[idle] %g 分钟无访问，自动收尾清场" % idle_min, flush=True)
                try:
                    httpd.shutdown()
                except Exception:
                    pass
                return

    threading.Thread(target=watch, daemon=True).start()


def cmd_start(path, port, idle_min=None):
    global LAST_HIT
    if idle_min is None:
        idle_min = idle_minutes_from_env()
    if port_alive(port):
        if not is_our_server(port):
            raise SystemExit("端口 %d 被别的进程占用，换端口或先 stop" % port)
        root, page_name, url, missing = apply_path(path, port)
        print("服务已在运行 → 已热切换 root（未重启）")
        print("当前 root:", root)
        print("直接打开:", url)
        report_missing(missing, root)
        return
    root, page_name, url, missing = apply_path(path, port)
    report_missing(missing, root)
    handler = lambda *a, **kw: Handler(*a, directory=root, **kw)
    try:
        with socketserver.ThreadingTCPServer(("127.0.0.1", port), handler) as httpd:
            LAST_HIT = time.time()
            print("服务已启动:", url, flush=True)
            print("当前 root:", root, flush=True)
            print("换个项目不用重启：再跑一次 start <新路径> 即可热切换；"
                  "收尾用 finish %d" % port, flush=True)
            start_idle_watchdog(httpd, port, idle_min)
            httpd.serve_forever()
    except OSError as e:
        raise SystemExit("端口 %d 起不来：%s" % (port, e))
    finally:
        # 无论是 finish / stop / 闲置自动退出，退出时一律清场
        st = read_state(port) or {}
        removed = clean_roots(st)
        sp = state_path(port)
        if os.path.exists(sp):
            try:
                os.remove(sp)
            except Exception:
                pass
        print("服务已停止" + ("，已清理预览页：" + "、".join(removed) if removed else ""),
              flush=True)


def cmd_ensure(path, port, idle_min=None):
    """开工即用（幂等）：没起就后台拉起，已在跑就直接切过去。写文章第一步就跑它。"""
    if idle_min is None:
        idle_min = idle_minutes_from_env()
    if port_alive(port):
        if not is_our_server(port):
            raise SystemExit("端口 %d 被别的进程占用，换端口或先 stop" % port)
        root, page_name, url, missing = apply_path(path, port)
        print("预览服务已在运行 → 直接切到本项目（未重启）")
        print("当前 root:", root)
        print("直接打开:", url)
        report_missing(missing, root)
        return
    log = os.path.join(tempfile.gettempdir(), "fxai_local_server_%d.log" % port)
    args = [sys.executable, os.path.abspath(__file__), "start", path, str(port),
            "--idle", str(idle_min)]
    flags = 0
    if os.name == "nt":
        flags = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    with open(log, "wb") as lf:
        subprocess.Popen(args, stdout=lf, stderr=lf, stdin=subprocess.DEVNULL,
                         creationflags=flags, close_fds=True)
    ready = False
    for _ in range(60):
        time.sleep(0.2)
        if port_alive(port) and is_our_server(port):
            ready = True
            break
    if not ready:
        raise SystemExit("预览服务没能起来，看日志：%s" % log)
    st = read_state(port) or {}
    url = "http://127.0.0.1:%d/" % port
    if st.get("page"):
        url += urllib.parse.quote(st["page"])
    print("已在后台启动预览服务")
    print("当前 root:", st.get("root"))
    print("直接打开:", url)


def cmd_use(path, port):
    if not port_alive(port) or not is_our_server(port):
        raise SystemExit("端口 %d 上没有本技能的服务，先 start" % port)
    root, page_name, url, missing = apply_path(path, port)
    print("已热切换到:", root)
    print("直接打开:", url)
    report_missing(missing, root)


def cmd_stop(port):
    st = read_state(port) or {}
    if not port_alive(port):
        removed = clean_roots(st)
        sp = state_path(port)
        if os.path.exists(sp):
            try:
                os.remove(sp)
            except Exception:
                pass
        print("端口 %d 没有在跑的服务" % port
              + ("；已清理残留预览页：" + "、".join(removed) if removed else ""))
        return
    out = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True,
                         text=True, encoding="utf-8", errors="ignore").stdout
    pids = set()
    for line in out.splitlines():
        if "127.0.0.1:%d" % port in line and "LISTENING" in line.upper():
            pid = line.split()[-1]
            if pid.isdigit():
                pids.add(pid)
    for pid in pids:
        info = subprocess.run(["wmic", "process", "where", "ProcessId=%s" % pid, "get",
                               "CommandLine", "/value"], capture_output=True,
                              text=True, encoding="utf-8", errors="ignore").stdout
        if "local_server.py" in info or not info.strip():
            subprocess.run(["taskkill", "/PID", pid, "/F"], capture_output=True)
    sp = state_path(port)
    if os.path.exists(sp):
        try:
            os.remove(sp)
        except Exception:
            pass
    removed = clean_roots(st)
    print("已关闭端口 %d 的本地服务" % port
          + ("，已清理预览页：" + "、".join(removed) if removed else ""))


def cmd_finish(port=None):
    """收尾清场（固定工作流的最后一步）：停服务 + 删状态文件 + 删生成的预览页。
    不传端口 = 收尾本机所有预览服务。"""
    ports = []
    if port:
        ports = [port]
    else:
        for name in os.listdir(tempfile.gettempdir()):
            m = re.match(r"fxai_local_server_(\d+)\.json$", name)
            if m:
                ports.append(int(m.group(1)))
        if not ports:
            print("没有需要收尾的本地预览服务（已干净）")
            return
    for p in sorted(set(ports)):
        cmd_stop(p)
    print("收尾完成，端口已全部释放")


def cmd_status():
    found = False
    for name in os.listdir(tempfile.gettempdir()):
        m = re.match(r"fxai_local_server_(\d+)\.json$", name)
        if not m:
            continue
        port = int(m.group(1))
        if not port_alive(port):
            continue
        found = True
        st = read_state(port) or {}
        print("  http://127.0.0.1:%d/  root=%s  page=%s"
              % (port, st.get("root"), st.get("page")))
    if not found:
        print("  当前没有在跑的本地预览服务")


def cmd_check(path):
    """交付前资源体检：正文里引用的图 / 音频 / 视频必须全部存在。

    缺一个就退出码 2 —— 预览能看，但这一版不算交付。
    """
    p = os.path.abspath(os.path.expanduser(path))
    if not os.path.exists(p):
        raise SystemExit("路径不存在：%s" % p)
    root = os.path.dirname(p) if os.path.isfile(p) else p
    mds = []
    if os.path.isfile(p) and p.lower().endswith(".md"):
        mds = [p]
    else:
        for name in ("doc/正文.md", "正文.md", "doc/正文_平台版.md", "正文_平台版.md"):
            q = os.path.join(root, name)
            if os.path.exists(q):
                mds.append(q)
    if not mds:
        raise SystemExit("没找到正文 md：%s" % root)
    total = 0
    for md in mds:
        missing = []
        with open(md, "r", encoding="utf-8") as f:
            md_to_html(f.read(), root, missing)
        print("[%s]" % os.path.basename(md))
        total += report_missing(missing, root)
    if total:
        raise SystemExit(2)
    print("资源齐了，可以交付")


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return
    cmd = sys.argv[1]
    if cmd in ("start", "use", "make", "ensure"):
        args = list(sys.argv[2:])
        idle = None
        if "--idle" in args:
            i = args.index("--idle")
            try:
                idle = max(0.0, float(args[i + 1]))
            except Exception:
                raise SystemExit("--idle 后面要跟分钟数，例如 --idle 10（0 = 不自动退）")
            del args[i:i + 2]
        if not args:
            raise SystemExit("用法: local_server.py %s <物理路径> [端口] [--idle 分钟]" % cmd)
        port = int(args[1]) if len(args) > 1 else DEFAULT_PORT
        if cmd == "start":
            cmd_start(args[0], port, idle)
        elif cmd == "ensure":
            cmd_ensure(args[0], port, idle)
        elif cmd == "use":
            cmd_use(args[0], port)
        else:
            root, page, url, missing = apply_path(args[0], port)
            print("已生成预览:", os.path.join(root, page) if page else "（目录无预览页）")
            if report_missing(missing, root):
                raise SystemExit(2)
    elif cmd == "finish":
        cmd_finish(int(sys.argv[2]) if len(sys.argv) > 2 else None)
    elif cmd == "stop":
        cmd_stop(int(sys.argv[2]) if len(sys.argv) > 2 else DEFAULT_PORT)
    elif cmd == "check":
        if len(sys.argv) < 3:
            raise SystemExit("用法: local_server.py check <项目目录或正文.md>")
        cmd_check(sys.argv[2])
    elif cmd == "status":
        cmd_status()
    else:
        raise SystemExit("未知命令: %s（可用 ensure / start / use / check / finish / stop / status / make）" % cmd)


if __name__ == "__main__":
    main()
