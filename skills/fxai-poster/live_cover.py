# -*- coding: utf-8 -*-
"""直播封面模板（程序固化）· 只出视频号 3:4 + B站 4:3 两张 JPG。

用法：
    python live_cover.py --out-dir <项目目录> [--content <文案.json>]
换文案：改 CONTENT 字典，或用 --content 传一个同结构的 JSON 覆盖（不必改脚本）。
规格真源：cover_sizes.json 的 live_cover_set = vert_3x4(1080x1440) + horiz_4x3(1440x1080)。
不出 1920x1080（直播封面场景该尺寸是错的）。单格式 JPG，不留 PNG。
"""
import sys, json, shutil, tempfile, argparse, pathlib

SKILLS = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILLS / "fxai-slide-video"))
import slides

# ============ 换文案只改这里（或 --content 传同结构 JSON） ============
CONTENT = dict(
    pill="超级个体 · 直播",
    t1="全自动化创作",
    t2="AI应用技术实操",
    t2_size=156,          # 竖版主标第二行字号；🔴 不收号，直接向右压过去
    t3="从想法到成片",
    t4="现场实操 · 全流程直播",
    list_head="这场直播讲什么",
    rows=[
        ("01", "全自动创作体系", "从一句需求到成片，一条链跑通"),
        ("02", "AI 应用生成技术", "文案、图片、视频、配音都能生成"),
        ("03", "现场实操演示", "真实界面边讲边跑，照着就能做"),
        ("04", "本地 + 云端", "本机跑，或用仙宫云在线算力"),
    ],
    cards=[("WorkBuddy", "AI 工作台"), ("仙宫云", "云端 GPU 算力"), ("凤希AI技能包", "全流程自动化")],
    foot_l="直播实操", foot_r="边讲边跑",
)

BASE = """
*{margin:0;padding:0;box-sizing:border-box}
html,body{overflow:hidden;font-family:"Microsoft YaHei",sans-serif;color:#101828}
.stage{position:relative;overflow:hidden;display:flex;flex-direction:column;
 background:linear-gradient(135deg,#FFF8F0 0%%,#FFEAD8 42%%,#EEF2FF 100%%)}
.blob{position:absolute;border-radius:50%%;filter:blur(90px);opacity:.5}
.b1{background:#FFB07A}.b2{background:#A9BEFF}.b3{background:#FFD9C2}
.dots{position:absolute;inset:0;background-image:radial-gradient(#1018281f 1.7px,transparent 1.7px);
 background-size:42px 42px;-webkit-mask-image:radial-gradient(circle at 34%% 32%%,#000 18%%,transparent 72%%)}
.top{position:relative;z-index:3}
.pill{display:inline-flex;align-items:center;gap:14px;border-radius:999px;background:#101828;color:#FFE8D6;
 font-weight:800;letter-spacing:6px}
.pill i{display:block;border-radius:50%%;background:#FF7A33}
.h1{position:relative;z-index:3;font-family:"Smiley Sans","Microsoft YaHei";font-weight:400}
.h1 span{display:block;line-height:.95}
.h1 .t1{color:#101828}.h1 .t2{color:#FF5A1F}.h1 .t3{color:#101828;letter-spacing:10px}
.model{position:relative;z-index:3;display:inline-flex;align-items:center;gap:12px;align-self:flex-start;
 border-radius:999px;background:rgba(255,255,255,.78);border:2px solid rgba(16,24,40,.14);
 color:#101828;font-weight:800;letter-spacing:3px}
.model i{display:block;border-radius:50%%;background:#FF5A1F}
.list{position:relative;z-index:3}
.lhead{display:flex;align-items:center;gap:12px;font-weight:800;color:#101828}
.lhead i{display:block;background:#FF5A1F;border-radius:4px}
.row{display:flex;align-items:flex-start;border-top:1px solid rgba(16,24,40,.13)}
.num{font-family:"Smiley Sans","Microsoft YaHei";color:#FF5A1F;line-height:1;flex:none}
.rtxt b{display:block;font-weight:800;color:#101828;line-height:1.15}
.rtxt span{display:block;color:#5A6577;line-height:1.3}
.tools{display:flex;position:relative;z-index:3}
.tool{background:rgba(255,255,255,.95);border-radius:26px;box-shadow:0 16px 36px rgba(16,24,40,.10);
 border-bottom:8px solid #FF7A33;display:flex;flex-direction:column;justify-content:center;flex:1}
.tool:nth-child(2){border-bottom-color:#3B6FF5}.tool:nth-child(3){border-bottom-color:#12B981}
.tool b{font-weight:800;line-height:1.1;display:block;white-space:nowrap}
.tool span{color:#5A6577;display:block;white-space:nowrap}
.foot{position:relative;z-index:3;color:#3A4356;font-weight:600;letter-spacing:5px}
.foot em{font-style:normal;color:#FF5A1F}
"""

# 视频号 3:4 竖版 1080x1440：主标第二行不收字号，向右压过去
V = """<!doctype html><html><head><meta charset="utf-8"><style>
%(face)s%(base)s
html,body{width:1080px;height:1440px}
.stage{width:1080px;height:1440px;padding:62px 72px 50px}
.b1{width:680px;height:680px;left:-300px;top:-360px}
.b2{width:680px;height:680px;right:-280px;top:120px}
.b3{width:660px;height:560px;left:-160px;bottom:-240px}
.pill{font-size:26px;letter-spacing:5px;padding:13px 28px}
.pill i{width:11px;height:11px}
.h1{margin-top:34px}
.h1 .t1{font-size:112px;letter-spacing:1px}
.h1 .t2{font-size:%(t2_size)dpx;letter-spacing:1px;margin-top:10px;white-space:nowrap;position:relative;z-index:4}
.h1 .t3{font-size:54px;letter-spacing:8px;margin-top:20px}
.model{font-size:28px;padding:9px 22px;margin-top:18px}
.model i{width:10px;height:10px}
.list{margin-top:auto;padding-top:34px}
.lhead{font-size:25px;letter-spacing:2px;margin-bottom:4px}
.lhead i{width:7px;height:25px}
.row{padding:16px 0}
.num{font-size:36px;width:64px}
.rtxt b{font-size:30px}.rtxt span{font-size:20px;margin-top:5px}
.tools{gap:16px;margin-top:auto}
.tool{height:112px;padding:0 18px;border-radius:20px;border-bottom-width:6px}
.tool b{font-size:29px}.tool span{font-size:18px;margin-top:6px;letter-spacing:1px}
.foot{margin-top:18px;font-size:23px;text-align:left}
</style></head><body><div class="stage">
<div class="blob b1"></div><div class="blob b2"></div><div class="blob b3"></div><div class="dots"></div>
<div class="top"><div class="pill"><i></i>%(pill)s</div></div>
<div class="h1"><span class="t1">%(t1)s</span><span class="t2">%(t2)s</span><span class="t3">%(t3)s</span></div>
<div class="model"><i></i>%(t4)s</div>
<div class="list"><div class="lhead"><i></i>%(list_head)s</div>%(rows)s</div>
<div class="tools">%(cards)s</div>
<div class="foot">%(foot_l)s · <em>%(foot_r)s</em></div>
</div></body></html>"""

# B站 4:3 横版 1440x1080：关键文字居中，避个人空间 16:10 二次裁切
H = """<!doctype html><html><head><meta charset="utf-8"><style>
%(face)s%(base)s
html,body{width:1440px;height:1080px}
.stage{width:1440px;height:1080px;padding:76px 72px 62px}
.b1{width:640px;height:640px;left:-240px;top:-290px}
.b2{width:600px;height:600px;right:-220px;top:-240px}
.b3{width:560px;height:440px;left:30%%;bottom:-260px}
.pill{font-size:26px;padding:14px 30px}
.pill i{width:11px;height:11px}
.mid{display:flex;gap:38px;flex:1;margin-top:38px}
.left{width:740px}.right{flex:1;padding-top:4px}
.h1 .t1{font-size:100px;letter-spacing:1px}
.h1 .t2{font-size:116px;letter-spacing:1px;margin-top:12px}
.h1 .t3{font-size:56px;margin-top:28px}
.model{font-size:27px;padding:10px 24px;margin-top:26px}
.model i{width:10px;height:10px}
.lhead{font-size:24px;letter-spacing:2px;margin-bottom:6px}
.lhead i{width:7px;height:24px}
.row{padding:18px 0}
.num{font-size:36px;width:62px}
.rtxt b{font-size:28px}.rtxt span{font-size:19px;margin-top:6px}
.tools{gap:20px;margin-top:24px}
.tool{height:138px;padding:0 22px}
.tool b{font-size:34px}.tool span{font-size:19px;margin-top:7px;letter-spacing:1px}
.foot{margin-top:22px;font-size:23px;text-align:left}
</style></head><body><div class="stage">
<div class="blob b1"></div><div class="blob b2"></div><div class="blob b3"></div><div class="dots"></div>
<div class="top"><div class="pill"><i></i>%(pill)s</div></div>
<div class="mid">
  <div class="left">
    <div class="h1"><span class="t1">%(t1)s</span><span class="t2">%(t2)s</span><span class="t3">%(t3)s</span></div>
    <div class="model"><i></i>%(t4)s</div>
  </div>
  <div class="right"><div class="list"><div class="lhead"><i></i>%(list_head)s</div>%(rows)s</div></div>
</div>
<div class="tools">%(cards)s</div>
<div class="foot">%(foot_l)s · <em>%(foot_r)s</em></div>
</div></body></html>"""


def main():
    ap = argparse.ArgumentParser(description="直播封面模板：视频号 3:4 + B站 4:3，双 JPG")
    ap.add_argument("--out-dir", required=True, help="输出项目目录")
    ap.add_argument("--content", help="可选：覆盖 CONTENT 的 JSON 文件")
    args = ap.parse_args()

    c = dict(CONTENT)
    if args.content:
        c.update(json.loads(pathlib.Path(args.content).read_text(encoding="utf-8")))
    rows, cards = c.pop("rows"), c.pop("cards")
    kw = dict(face=slides._font_face_css(), base=BASE,
              rows="".join(f'<div class="row"><div class="num">{n}</div>'
                           f'<div class="rtxt"><b">{t}</b><span>{d}</span></div></div>' for n, t, d in rows),
              cards="".join(f'<div class="tool"><b>{b}</b><span>{s}</span></div>' for b, s in cards),
              **c)

    out = pathlib.Path(args.out_dir).resolve()
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="fxai_live_cover_") as td:
        tmp = pathlib.Path(td)
        pngs = [
            ("封面_视频号_1080x1440", slides.render("live_v34", V % kw, tmp, tmp, w=1080, h=1440)),
            ("封面_B站_1440x1080", slides.render("live_h43", H % kw, tmp, tmp, w=1440, h=1080)),
        ]
        ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg:
            raise RuntimeError("未找到 ffmpeg，无法转 JPG；请先配置 PATH")
        import subprocess
        for name, png in pngs:
            jpg = out / (name + ".jpg")
            subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-i", str(png), "-q:v", "2", str(jpg)], check=True)
            print("%s  %d bytes" % (jpg, jpg.stat().st_size))


if __name__ == "__main__":
    main()
