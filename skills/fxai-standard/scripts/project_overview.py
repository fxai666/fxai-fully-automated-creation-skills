#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""统一「编排总览.html」生成器（公共层，所有任务链可接入）。

用法：
  python project_overview.py "<项目目录>"          # 生成 编排总览.html
  python project_overview.py "<项目目录>" --verify # 门禁校验
"""
import argparse
import glob
import html
import io
import json
import os
import re
import sys

STD = os.path.dirname(os.path.abspath(__file__))
if STD not in sys.path:
    sys.path.insert(0, STD)
import file_index as FI  # noqa: E402

NAME = "编排总览.html"

CAPABILITIES = [
    ("fxai-dance-video", "舞蹈成片产线：13 节点任务链、卡点音轨、H3 提示词、合规封装与验收交付"),
    ("fxai-dance-design", "编舞与镜头公共供料层：舞种节奏档案、三段式骨架、逐拍动作与队形调度"),
    ("fxai-h3-video-prompt", "MiniMax H3 六段式提示词写作规范与格式门禁"),
    ("fxai-audio-video", "H3 多参考 Ref2VA + 音频原声复用；ACE 纯器乐配乐与分段网格"),
    ("fxai-comfyui-image-gen", "本地 ComfyUI 场景图与三类封面生成"),
    ("fxai-standard", "文件索引、任务链状态、越权落盘门禁与项目记忆"),
    ("project_overview.py", "编排总览页面：把成片、角色、编排、封面与能力口径汇成一页"),
]


def _read(path):
    try:
        return io.open(path, encoding="utf-8").read()
    except (OSError, UnicodeDecodeError):
        return ""


def _j(path, default=None):
    try:
        return json.load(io.open(path, encoding="utf-8"))
    except (OSError, ValueError):
        return default if default is not None else {}


def _esc(s):
    return html.escape(str(s or ""), quote=True)


def _find_one(root, pattern):
    hits = sorted(glob.glob(os.path.join(root, pattern)))
    return os.path.basename(hits[-1]) if hits else ""


def _find_all(root, pattern):
    return [os.path.basename(x) for x in sorted(glob.glob(os.path.join(root, pattern)))]


def _parse_choreography(text):
    segs = []
    for blk in re.split(r"(?m)^###\s+", text)[1:]:
        m = re.match(r"第\s*\d+\s*段\s*·\s*([^\n]+)", blk)
        if not m:
            continue
        title = m.group(1).strip()
        acts = [ln.strip() for ln in blk.splitlines() if ln.strip().startswith("- At ")]
        form = ""
        fm = re.search(r"(?m)^站位：([^\n]+)", blk)
        if fm:
            form = fm.group(1).strip()
        if acts or form:
            segs.append((title, form, acts))
    return segs


def _section(text, title):
    m = re.search(r"(?ms)^##\s+[^\n]*" + re.escape(title) + r"[^\n]*\n+(.*?)(?=^##\s+|\Z)", text)
    return m.group(1).strip() if m else ""


def build(root):
    root = os.path.abspath(root)
    making = _j(os.path.join(root, "制作.json"))
    name = making.get("项目名") or os.path.basename(root)
    orient = making.get("orientation") or ("portrait" if "竖屏" in _read(os.path.join(root, "需求理解.md")) else "landscape")
    portrait = str(orient) in ("portrait", "vertical", "竖屏")
    orient_cn = "竖屏" if portrait else "横屏"
    style = making.get("style") or "Disco"
    bpm = making.get("bpm") or ""
    dur = making.get("duration") or ""
    count = making.get("count") or ""
    fps = making.get("fps") or 24
    segs_plan = making.get("segments") or []
    rp = making.get("render_params") or {}
    vw, vh = (making.get("video_size") or [0, 0])[:2]
    final = _find_one(root, "成片_*.mp4")
    master = _find_one(root, "母版_*.mp4")
    cover_main = ("封面_%dx%d.png" % (vw, vh)) if vw and vh and os.path.isfile(os.path.join(root, "封面_%dx%d.png" % (vw, vh))) else _find_one(root, "封面_*.png")
    covers = _find_all(root, "封面_*.png")
    chars = _find_all(root, "image/人物*.png")
    scene = _find_one(root, "image/场景*.png")
    cover_cfg = _j(os.path.join(root, "封面.json"))
    cast_names = cover_cfg.get("cast") or []
    ch_text = _read(FI.path(root, "编舞方案.md"))
    segs = _parse_choreography(ch_text)
    skeleton = _section(ch_text, "三段式骨架")
    beat = _section(ch_text, "卡点链")
    camera = _section(ch_text, "镜头设计")
    cont = _section(ch_text, "连续性约束")
    needs = _read(FI.path(root, "需求理解.md"))

    def _lines(txt, limit=12):
        out = []
        for ln in txt.splitlines():
            ln = ln.strip()
            if not ln:
                continue
            ln = re.sub(r"^\d+\.\s*", "", ln)
            out.append(ln)
            if len(out) >= limit:
                break
        return out

    stats = [
        ("画幅", orient_cn + ("（长边按 max_edge 自动计算）" if rp.get("fxai_width") else "")),
        ("分辨率", ("%d×%d" % (vw, vh)) if vw and vh else ("按工作流实测" if not final else final.rsplit("_", 1)[-1].rsplit(".", 1)[0])),
        ("帧率", "%s fps" % fps),
        ("节拍", ("%s BPM" % bpm) if bpm else "-"),
        ("时长", ("%.3f 秒" % float(dur)) if dur else "-"),
        ("人数", "%s 位" % count if count else "-"),
        ("分段", ("%d 段 × %.3f 秒" % (len(segs_plan), float(segs_plan[0]))) if segs_plan else "-"),
        ("配乐", "ACE 纯器乐" if making.get("bgm_engine") == "ace" else (making.get("bgm_engine") or "-")),
        ("生产管线", making.get("render_pipeline") or "mv-minimax-multiref.json"),
        ("横竖屏参数", "fxai_landscape=%s，fxai_width=%s" % (bool(rp.get("fxai_landscape", portrait is False)), rp.get("fxai_width", "-"))),
    ]

    P = []
    A = P.append
    A('<!DOCTYPE html><html lang="zh-CN"><head><meta charset="UTF-8">')
    A('<meta name="viewport" content="width=device-width,initial-scale=1.0">')
    A('<title>%s · 编排总览</title>' % _esc(name))
    A('''<style>
:root{--bg:#f4f2ea;--card:#fffdf7;--ink:#222a23;--muted:#6f776c;--line:#e2e2d5;--jade:#3f6b56;--gold:#b08a4c;--sage:#dce6da;--blush:#e8c9bf}
*{box-sizing:border-box;margin:0;padding:0}
body{background:var(--bg);color:var(--ink);font-family:"Microsoft YaHei","PingFang SC",sans-serif;line-height:1.65;padding:28px 20px 56px}
.wrap{max-width:1120px;margin:0 auto}
.hero{background:linear-gradient(135deg,#1f3b2f,#315442 62%,#4b6b52);color:#f6f4ea;border-radius:18px;padding:30px 36px;position:relative;overflow:hidden}
.hero:after{content:"";position:absolute;right:-50px;top:-60px;width:260px;height:260px;border:1px solid rgba(226,202,149,.22);border-radius:50%;box-shadow:0 0 0 32px rgba(216,196,147,.06),0 0 0 64px rgba(216,196,147,.04)}
.kicker{font-size:11px;letter-spacing:.28em;color:#d8c493;margin-bottom:8px}
h1{font-family:"Songti SC","SimSun",serif;font-size:30px;font-weight:600;letter-spacing:.05em;margin-bottom:10px}
.hero p{color:#d9e4d8;font-size:13.5px;max-width:760px}
.stats{display:flex;flex-wrap:wrap;gap:8px;margin-top:18px}
.stat{background:rgba(255,255,255,.09);border:1px solid rgba(216,196,147,.28);border-radius:8px;padding:6px 12px;font-size:12px}
.stat b{color:#e9cf98;font-weight:600}
h2{font-family:"Songti SC","SimSun",serif;font-size:20px;font-weight:600;margin:32px 0 6px;display:flex;align-items:center;gap:9px}
h2 .num{font-family:Georgia,serif;font-size:12px;color:var(--gold);border:1px solid var(--gold);width:24px;height:24px;border-radius:50%;display:inline-flex;align-items:center;justify-content:center}
.sub{color:var(--muted);font-size:12.5px;margin-bottom:16px}
.main{display:grid;grid-template-columns:minmax(280px,380px) 1fr;gap:24px;align-items:start}
.phone{background:#1c241e;border-radius:26px;padding:12px;box-shadow:0 14px 36px rgba(31,59,47,.18)}
.phone .screen{border-radius:17px;overflow:hidden;background:#0e1510;aspect-ratio:9/16;position:relative}
.phone.land .screen{aspect-ratio:16/9}
.phone video{width:100%;height:100%;object-fit:contain;display:block;background:#0e1510}
.phone .badge{position:absolute;left:12px;top:12px;background:rgba(20,32,24,.72);color:#e9cf98;font-size:11px;padding:3px 9px;border-radius:20px;letter-spacing:.08em}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:18px 20px;margin-bottom:16px}
.card h3{font-size:15px;margin-bottom:10px;color:var(--jade)}
.cast{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}
.person{background:var(--card);border:1px solid var(--line);border-radius:12px;overflow:hidden}
.photo{height:180px;overflow:hidden;background:#eee}
.photo img{width:100%;height:100%;object-fit:cover;object-position:center 15%}
.person .body{padding:10px 12px 12px}
.person h4{font-size:13.5px;margin-bottom:3px}
.person p{font-size:11.5px;color:var(--muted)}
.tag{display:inline-block;margin-top:6px;font-size:10.5px;padding:2px 7px;border-radius:20px;background:var(--sage);color:var(--jade)}
.segs{display:grid;grid-template-columns:repeat(2,1fr);gap:14px}
.seg{background:var(--card);border:1px solid var(--line);border-radius:14px;overflow:hidden}
.seghead{padding:12px 16px;background:linear-gradient(90deg,rgba(63,107,86,.08),transparent);border-bottom:1px solid var(--line);display:flex;align-items:center;gap:10px}
.seghead .idx{font-family:Georgia,serif;color:var(--gold);font-size:16px;font-weight:600}
.seghead h4{font-size:14.5px;font-family:"Songti SC",serif}
.seg .body{padding:10px 16px 14px;font-size:12.5px;color:#454e44}
.seg .body p{padding:5px 0;border-bottom:1px dashed #eef0e8}
.seg .body p:last-child{border:0}
.covers{display:grid;grid-template-columns:1fr 1fr;gap:14px;align-items:start}
.cover{background:var(--card);border:1px solid var(--line);border-radius:12px;overflow:hidden}
.cover img{width:100%;display:block}
.cover .cap{padding:8px 12px;border-top:1px solid var(--line);font-size:11.5px;color:var(--muted)}
ul.clean{list-style:none;font-size:12.5px;color:#454e44}
ul.clean li{padding:5px 0;border-bottom:1px dashed var(--line)}
ul.clean li:last-child{border:0}
code{background:#ecefe7;padding:1px 5px;border-radius:4px;font-size:11px}
.capgrid{display:grid;grid-template-columns:repeat(2,1fr);gap:10px}
.capitem{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:10px 14px}
.capitem b{color:var(--jade);font-size:13px}
.capitem p{font-size:11.5px;color:var(--muted);margin-top:3px}
.note{font-size:12px;color:var(--muted)}
@media(max-width:820px){.main,.form,.segs,.covers,.capgrid{grid-template-columns:1fr}.cast{grid-template-columns:1fr}}
</style></head><body><div class="wrap">''')
    A('<div class="hero"><div class="kicker">FENGXI AI · CHOREOGRAPHY OVERVIEW</div>')
    A('<h1>%s · %s编排总览</h1>' % (_esc(name), orient_cn))
    A('<p>舞种：%s ｜ %s位特色女主 ｜ %s BPM ｜ 长边按全局 max_edge 由工作流自动计算，横竖屏由 <code>fxai_landscape</code> 参数切换。本页为项目编排、镜头、封面与能力口径的统一总览。</p>'
      % (_esc(style), _esc(count), _esc(bpm)))
    A('<div class="stats">' + ''.join('<span class="stat">%s：<b>%s</b></span>' % (_esc(k), _esc(v)) for k, v in stats) + '</div></div>')

    A('<h2><span class="num">01</span>%s成片预览</h2>' % orient_cn)
    A('<div class="main">')
    if final:
        A('<div class="phone%s"><div class="screen"><video src="%s" controls playsinline preload="metadata"></video><div class="badge">%s · %s</div></div></div>'
          % ('' if portrait else ' land', _esc(final), orient_cn, _esc(final)))
    else:
        A('<div class="card"><p class="note">成片尚未生成；本页随任务链「编排总览」节点自动刷新。</p></div>')
    A('<div>')
    A('<div class="card"><h3>创作方向</h3><ul class="clean">')
    for ln in _lines(needs, 8):
        if ln.startswith("#") or ln.startswith("用户明确要求") or "Disco" in ln or "竖版" in ln or "音乐基调" in ln:
            A('<li>%s</li>' % _esc(ln[:220]))
    A('</ul></div>')
    A('<div class="card"><h3>三段式骨架与卡点链</h3>')
    for ln in _lines(skeleton, 4) + _lines(beat, 4):
        A('<p class="note" style="padding:4px 0">%s</p>' % _esc(ln[:220]))
    A('</div></div></div>')

    A('<h2><span class="num">02</span>出镜角色</h2>')
    A('<div class="cast">')
    if chars:
        for i, fn in enumerate(chars):
            cname = cast_names[i] if i < len(cast_names) else ('角色 %d' % (i + 1))
            A('<div class="person"><div class="photo"><img src="%s" alt="%s"></div><div class="body"><h4>%s</h4><p>四视图参考：%s</p><span class="tag">定稿复用</span></div></div>'
              % (_esc('image/' + fn), _esc(cname), _esc(cname), _esc(fn)))
    else:
        A('<div class="card note">未登记人物图</div>')
    A('</div>')
    if scene:
        A('<div class="card" style="margin-top:14px"><h3>场景基底</h3><p class="note"><code>image/%s</code> ｜ %s</p></div>'
          % (_esc(scene), _esc(cover_cfg.get("scene_desc", ""))))

    A('<h2><span class="num">03</span>分段编排与逐拍动作链</h2>')
    A('<div class="segs">')
    for i, (title, form, acts) in enumerate(segs, 1):
        A('<div class="seg"><div class="seghead"><span class="idx">%02d</span><h4>%s</h4></div><div class="body">'
          % (i, _esc(title)))
        if form:
            A('<p><b>站位：</b>%s</p>' % _esc(form[:220]))
        for act in acts[:8]:
            txt = act[5:].strip() if act.startswith("- At ") else act
            A('<p>%s</p>' % _esc(txt[:260]))
        A('</div></div>')
    if not segs:
        A('<div class="card note">未找到编舞方案逐拍动作</div>')
    A('</div>')

    A('<h2><span class="num">04</span>镜头设计与连续性约束</h2>')
    A('<div class="card"><h3>镜头设计</h3><ul class="clean">')
    for ln in _lines(camera.replace("###", ""), 16):
        A('<li>%s</li>' % _esc(ln[:220]))
    A('</ul></div>')
    A('<div class="card"><h3>连续性约束</h3><ul class="clean">')
    for ln in _lines(cont, 8):
        A('<li>%s</li>' % _esc(ln[:220]))
    A('</ul></div>')

    A('<h2><span class="num">05</span>三类封面</h2><div class="covers">')
    for fn in covers:
        A('<div class="cover"><img src="%s" alt="%s"><div class="cap">%s</div></div>' % (_esc(fn), _esc(fn), _esc(fn)))
    if not covers:
        A('<div class="card note">封面待生成</div>')
    A('</div>')

    A('<h2><span class="num">06</span>本项目调用了哪些能力</h2>')
    A('<p class="sub">统一命名 <code>编排总览.html</code>，由公共层 <code>fxai-standard/scripts/project_overview.py</code> 生成，可挂到任意任务链的「编排总览」环节。</p>')
    A('<div class="capgrid">')
    for skill, desc in CAPABILITIES:
        A('<div class="capitem"><b>%s</b><p>%s</p></div>' % (_esc(skill), _esc(desc)))
    A('</div>')
    A('<div class="card" style="margin-top:16px"><h3>本次管线与参数口径</h3><ul class="clean">')
    A('<li>任务链：<code>%s</code> ｜ 生产管线：<code>%s</code></li>'
      % (_esc(making.get("pipeline", "fxai-dance-video")), _esc(making.get("render_pipeline", "mv-minimax-multiref.json"))))
    A('<li>只传最大边长 <code>fxai_width=%s</code> 与横竖屏参数 <code>fxai_landscape=%s</code>（false=竖屏 9:16 / true=横屏 16:9），宽高由工作流 <code>FxAiMaxRatioSize</code> 自动计算，不自行推导分辨率。</li>'
      % (_esc(rp.get("fxai_width", "-")), 'true' if rp.get("fxai_landscape", not portrait) else 'false'))
    if master:
        A('<li>母版：<code>%s</code> ｜ 成片：<code>%s</code></li>' % (_esc(master), _esc(final)))
    A('</ul></div>')
    A('<p class="note" style="margin-top:24px">生成自项目 <code>%s/编排总览.html</code>；视频与图片均使用项目内相对路径，可离线打开。</p></div></body></html>'
      % _esc(name))
    return '\n'.join(P) + '\n'


def verify(root, content):
    errs = []
    p = os.path.join(root, NAME)
    if not os.path.isfile(p):
        errs.append("缺 %s" % NAME)
    if "编排总览" not in content or "本项目调用了哪些能力" not in content:
        errs.append("页面缺标题或能力说明节")
    for rel in set(re.findall(r'(?:src|href)="([^"]+)"', content)):
        if rel.startswith(("http:", "https:", "#")):
            continue
        if not os.path.isfile(os.path.join(root, rel)):
            errs.append("页面引用不存在：%s" % rel)
    if errs:
        for e in errs:
            print("FAIL " + e, file=sys.stderr)
        return 1
    print("PASS 编排总览：统一命名、能力说明与相对资源校验通过")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project", nargs="?", default=".")
    ap.add_argument("--verify", action="store_true")
    a = ap.parse_args()
    root = os.path.abspath(a.project)
    if a.verify:
        return verify(root, _read(os.path.join(root, NAME)))
    content = build(root)
    with io.open(os.path.join(root, NAME), "w", encoding="utf-8", newline="\n") as f:
        f.write(content)
    print("[overview] %s (%d bytes)" % (os.path.join(root, NAME), os.path.getsize(os.path.join(root, NAME))))
    return verify(root, content)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
