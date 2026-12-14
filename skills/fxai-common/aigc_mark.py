# -*- coding: utf-8 -*-
"""跨技能共用的 AI 生成合成标识：写入（显式角标同封装）+ 回读验收。

共用实现放在 fxai-common，产线按 ../fxai-common 相对路径 import，只调用不复写字段。
规则正文见 fxai-standard/references/01-产出铁律.md「成片品牌标识」，字段按 GB 45438-2025 §6.1＋附录 E。
所有最终交付视频必须同时具备显式画面角标与本模块写入的隐式 AIGC 元数据；
写成后强制回读校验，验收不过即停在交付前。只写进中间产物的不算。

对外函数（隐式标识）：
    embed(path, project, author=None)  写入并回读校验，返回 AIGC 字符串
    verify(path)                       只读回读校验，失败抛错，返回 tags

对外函数（显式画面角标）：
    make_mark_png(out_png=None, text=None, font_size=MARK_FONT_SIZE) -> (png, w, h)
    overlay_filter(base_label, idx, margin=MARK_MARGIN) -> 滤镜串片段
    mark_args(png, fps=None) -> 追加到 ffmpeg 输入区的参数（角标 PNG 当第二路输入）
文案唯一来源 `brand.ai_mark_text`，位置/样式见 fxai-standard/references/01「成片品牌标识」。

命令行（验收门，退出码 0=全过 / 1=有未过）：
    python -B aigc_mark.py <视频> [<视频> ...]
"""
import os, sys, re, json, subprocess, tempfile, datetime

GLOBAL_CFG = os.path.join(os.path.expanduser("~"), ".workbuddy", "fxai_global.json")
LABEL = "1"
_SUB_FIELDS = ("Label", "ContentProducer", "ProduceID", "ContentPropagator", "PropagateID")
MARK_MARGIN = 24        # 距右 / 下各 24px
MARK_FONT_SIZE = 26     # 角标字号基准（规范定的固定值，任何尺寸都用它；由调用方可显式覆盖）


def load_author():
    try:
        with open(GLOBAL_CFG, encoding="utf-8") as fh:
            g = json.load(fh)
        return ((g.get("brand") or {}).get("ai_mark_text") or "凤希AI生成").strip() or "凤希AI生成"
    except Exception:
        return "凤希AI生成"


def _font_file():
    """角标字体：优先全局配置的字体目录，回退系统字体目录。找不到即报错，不静默降级成别的字体。"""
    try:
        import global_config as gc
        d = (gc.font_dir() or "").replace("\\", "/")
    except Exception:
        d = ""
    for base in ([d] if d else []) + ["C:/Windows/Fonts"]:
        for name in ("msyh.ttc", "msyh.ttf", "msyhbd.ttc"):
            p = os.path.join(base, name).replace("\\", "/")
            if os.path.isfile(p):
                return p
    raise RuntimeError("找不到微软雅黑字体（msyh.ttc/msyh.ttf），显式角标无法生成")


def make_mark_png(out_png=None, text=None, font_size=None):
    """生成右下角品牌角标 PNG（圆角深底白字），返回 (png 路径, 宽, 高)。

    - 文案默认取 `brand.ai_mark_text`（当前 `凤希AI生成`），不得传通用文案。
    - 宽 = 实测量字宽 + 左右各 22px，高 = 字号 × 2.15，圆角 12，底 RGBA(12,14,20,175)。
    - 用带 PIL 的公共解释器起子进程生成（主解释器未必装 PIL）。
    - 不给 out_png 时落到系统临时目录，调用方负责用完删除。
    """
    text = (text or load_author()).strip() or "凤希AI生成"
    fs = int(font_size or MARK_FONT_SIZE)
    if not out_png:
        fd, out_png = tempfile.mkstemp(prefix="ai_mark_", suffix=".png")
        os.close(fd)
        os.remove(out_png)          # 删掉空占位，交给 PIL 重写
    out_png = os.path.abspath(out_png)
    code = (
        "from PIL import Image, ImageDraw, ImageFont\n"
        "import sys\n"
        "text,out,fs,fd=sys.argv[1],sys.argv[2],int(sys.argv[3]),sys.argv[4]\n"
        "font=ImageFont.truetype(fd,fs)\n"
        "p=ImageDraw.Draw(Image.new('RGBA',(1,1)))\n"
        "bb=p.textbbox((0,0),text,font=font)\n"
        "w,h=bb[2]-bb[0]+44,int(fs*2.15)\n"
        "img=Image.new('RGBA',(w,h),(0,0,0,0))\n"
        "d=ImageDraw.Draw(img)\n"
        "d.rounded_rectangle((0,0,w-1,h-1),radius=12,fill=(12,14,20,175))\n"
        "d.text((w/2,h/2),text,font=font,fill=(255,255,255,255),anchor='mm')\n"
        "img.save(out)\n"
        "print('%d %d' % (w,h))\n"
    )
    try:
        import global_config as gc
        py = gc.python_exe()
    except Exception:
        py = sys.executable
    r = subprocess.run([py, "-c", code, text, out_png, str(fs), _font_file()],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode or not os.path.isfile(out_png):
        raise RuntimeError("AI 角标 PNG 生成失败：%s" % (r.stderr or "")[-600:])
    m = re.search(r"(\d+)\s+(\d+)", r.stdout or "")
    w, h = (int(m.group(1)), int(m.group(2))) if m else (0, 0)
    return out_png, w, h


def mark_args(png, fps=None):
    """角标 PNG 当额外输入时的 ffmpeg 参数（接在已有 `-i <视频>` 之后、滤镜之前）。"""
    a = ["-loop", "1"]
    if fps:
        a += ["-framerate", str(int(fps))]
    return a + ["-i", str(png)]


def overlay_filter(base_label="v", idx=1, margin=None):
    """右下角叠加的滤镜片段（不带输出标签，调用方自己接 `[v]`）。"""
    m = MARK_MARGIN if margin is None else int(margin)
    return "[%s][%d:v]overlay=W-w-%d:H-h-%d:shortest=1" % (base_label, idx, m, m)


def probe_tags(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format_tags",
                        "-of", "json", str(path)], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    try:
        return json.loads(r.stdout).get("format", {}).get("tags", {}) or {}
    except Exception:
        return {}


def build_aigc(author, pid):
    return json.dumps({"AIGC": {"Label": LABEL, "ContentProducer": author,
                                "ProduceID": pid, "ReservedCode1": "",
                                "ContentPropagator": author, "PropagateID": pid,
                                "ReservedCode2": ""}},
                      ensure_ascii=False, separators=(",", ":"))


def verify(path):
    """只读验收：AIGC 键存在、Label=1、生成方/传播方/编号非空。失败抛错。"""
    tags = probe_tags(path)
    raw = tags.get("AIGC")
    if not raw:
        raise RuntimeError("隐式标识验收未过：%s 缺 AIGC 元数据键" % path)
    try:
        body = (json.loads(raw).get("AIGC") or {})
    except Exception:
        raise RuntimeError("隐式标识验收未过：%s 的 AIGC 非合法 JSON" % path)
    missing = [k for k in _SUB_FIELDS if not str(body.get(k) or "").strip()]
    if missing:
        raise RuntimeError("隐式标识验收未过：%s 的 AIGC 缺字段 %s" % (path, ",".join(missing)))
    if str(body.get("Label")) != LABEL:
        raise RuntimeError("隐式标识验收未过：%s 的 AIGC.Label≠1" % path)
    return tags


def embed(path, project, author=None):
    """写入隐式标识并回读校验；已有合规 AIGC 键则跳过（幂等）。-c copy 不动画面。"""
    author = author or load_author()
    tags = probe_tags(path)
    raw = tags.get("AIGC")
    if raw:
        try:
            b = json.loads(raw).get("AIGC") or {}
            if str(b.get("Label")) == LABEL and all(str(b.get(k) or "").strip() for k in _SUB_FIELDS):
                return raw
        except Exception:
            pass

    pid = "%s_%s" % (project, datetime.date.today().strftime("%Y%m%d"))
    aigc = build_aigc(author, pid)
    base, ext = os.path.splitext(str(path))
    d = os.path.dirname(os.path.abspath(str(path))) or "."
    fd, tmp = tempfile.mkstemp(prefix=".aigc_", suffix=ext or ".mp4", dir=d)
    os.close(fd)
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(path),
           "-metadata", "AIGC=" + aigc,
           "-metadata", "title=" + pid,
           "-metadata", "artist=" + author,
           "-metadata", "author=" + author,
           "-metadata", "copyright=" + author,
           "-metadata", "comment=AI生成合成内容",
           "-metadata", "description=本视频为AI生成合成内容，" + author,
           "-movflags", "+use_metadata_tags+faststart", "-c", "copy", tmp]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r.returncode:
            raise RuntimeError("写入元数据失败：%s" % (r.stderr or "")[-800:])
        verify(tmp)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    return aigc


def main(argv=None):
    argv = argv if argv is not None else sys.argv[1:]
    if not argv:
        print("用法：python -B aigc_mark.py <视频> [<视频> ...]")
        return 2
    failed = 0
    for p in argv:
        try:
            verify(p)
            print("[通过] %s" % p)
        except Exception as e:
            failed += 1
            print("[未过] %s：%s" % (p, e))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
