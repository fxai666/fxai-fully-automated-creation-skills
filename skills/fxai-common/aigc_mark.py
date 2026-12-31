# -*- coding: utf-8 -*-
"""跨技能共用的 AI 生成合成标识：写入（显式角标同封装）+ 回读验收。

共用实现放在 fxai-common，产线按 ../fxai-common 相对路径 import，只调用不复写字段。
规则正文见 fxai-standard/scripts/load_std_spec.py 01 GB 45438-2025 §6.1＋附录 E。
所有最终交付视频必须写入本模块的隐式 AIGC 元数据并强制回读校验，验收不过即停在交付前；
右下角显式画面角标仅在全局配置 brand.ai_mark_text 有值时叠加，未配置不叠。只写进中间产物的不算。

对外函数（隐式标识）：
    embed(path, project, author=None)  写入并回读校验，返回 AIGC 字符串
    verify(path)                       只读回读校验，失败抛错，返回 tags

对外函数（显式画面角标：配置读写 + 叠加）：
    mark_text()                        从全局配置读角标文案；未设置返回 ""（＝不叠加）
    mark_enabled()                     全局配置已设角标文案则返回 True
    set_mark_text(text)                把角标文案写入全局配置（覆盖写）；text 为空＝清除
    clear_mark_text()                  从全局配置移除角标文案（关闭右下角叠加）
    make_mark_png(out_png=None, text=None, font_size=MARK_FONT_SIZE) -> (png, w, h)
        未设置时返回 (None, 0, 0)，调用方据此跳过叠加
    overlay_filter(base_label, idx, margin=MARK_MARGIN) -> 滤镜串片段
    mark_args(png, fps=None) -> 追加到 ffmpeg 输入区的参数（角标 PNG 当第二路输入）
文案唯一来源 `brand.ai_mark_text`，位置/样式见 fxai-standard/scripts/load_std_spec.py 01「成片品牌标识」；
有配置才叠加、没配置就不叠加，由本模块程序判定，不做默认兜底。

命令行：
    python -B aigc_mark.py --get                 读取当前角标设置
    python -B aigc_mark.py --set <角标文案>        设置角标文案（写入全局配置）
    python -B aigc_mark.py --clear               清除角标设置（关闭右下角叠加）
    python -B aigc_mark.py <视频> [<视频> ...]    隐式标识验收门（0=全过 / 1=有未过）
"""
import os, sys, re, json, subprocess, tempfile, datetime

try:
    import global_config as _gc
    GLOBAL_CFG = _gc.config_path()
except Exception:
    _gc = None
    GLOBAL_CFG = os.path.join(os.path.expanduser("~"), ".workbuddy", "fxai_global.json")
MARK_TEXT_KEY = "brand.ai_mark_text"
DEFAULT_AUTHOR = "凤希AI生成"
LABEL = "1"
_SUB_FIELDS = ("Label", "ContentProducer", "ProduceID", "ContentPropagator", "PropagateID")
MARK_MARGIN = 24        # 距右 / 下各 24px
MARK_FONT_SIZE = 26     # 角标字号基准（规范定的固定值，任何尺寸都用它；由调用方可显式覆盖）


def _load_cfg():
    if _gc is not None:
        return _gc.load()
    try:
        with open(GLOBAL_CFG, encoding="utf-8-sig") as fh:
            c = json.load(fh)
        return c if isinstance(c, dict) else {}
    except Exception:
        return {}


def _save_cfg(cfg):
    if _gc is not None:
        return _gc._save(cfg)
    os.makedirs(os.path.dirname(GLOBAL_CFG), exist_ok=True)
    with open(GLOBAL_CFG, "w", encoding="utf-8") as fh:
        json.dump(cfg, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    return GLOBAL_CFG


def mark_text(cfg=None):
    """严格读显式角标文案：全局配置 brand.ai_mark_text 有值才返回，否则 ""（不叠加）。"""
    c = cfg if cfg is not None else _load_cfg()
    val = ((c.get("brand") or {}).get("ai_mark_text") or "")
    return str(val).strip() if not isinstance(val, (int, float)) else str(val).strip()


def mark_enabled(cfg=None):
    """右下角叠加开关：全局配置设了角标文案才启用，不设就不叠。"""
    return bool(mark_text(cfg))


def set_mark_text(text):
    """设置右下角角标文案并写入全局配置（覆盖写）。传空串 / None 等同清除。返回生效文案。"""
    text = ("" if text is None else str(text)).strip()
    if not text:
        clear_mark_text()
        return ""
    cfg = _load_cfg()
    brand = cfg.get("brand")
    if not isinstance(brand, dict):
        brand = {}
        cfg["brand"] = brand
    brand["ai_mark_text"] = text
    _save_cfg(cfg)
    return text


def clear_mark_text():
    """从全局配置移除 brand.ai_mark_text（关闭右下角叠加）。返回是否原本有值。"""
    cfg = _load_cfg()
    brand = cfg.get("brand")
    if isinstance(brand, dict) and brand.get("ai_mark_text") not in ("", None):
        del brand["ai_mark_text"]
        _save_cfg(cfg)
        return True
    return False


def load_author():
    """隐式 AIGC 元数据的署名；缺配置时仍兜底品牌名，保证合规字段完整。"""
    return mark_text() or DEFAULT_AUTHOR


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

    - 文案默认严格取 `brand.ai_mark_text`；未设置时返回 (None, 0, 0)，调用方跳过叠加。
    - 宽 = 实测量字宽 + 左右各 22px，高 = 字号 × 2.15，圆角 12，底 RGBA(12,14,20,175)。
    - 用带 PIL 的公共解释器起子进程生成（主解释器未必装 PIL）。
    - 不给 out_png 时落到系统临时目录，调用方负责用完删除。
    """
    text = (mark_text() if text is None else str(text)).strip()
    if not text:
        return None, 0, 0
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


def _replace_or_overwrite(src, dst):
    """原子替换目标；目标被预览/索引进程占用（WinError 5/32）时退化为原地覆盖。

    交付物路径不变、不产生备份/残留；占用方释放后内容即为新版。
    """
    try:
        os.replace(src, dst)
    except PermissionError:
        with open(src, "rb") as fsrc, open(dst, "r+b") as fdst:
            while True:
                chunk = fsrc.read(1024 * 1024)
                if not chunk:
                    break
                fdst.write(chunk)
            fdst.truncate()
        os.remove(src)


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
        _replace_or_overwrite(tmp, path)
        verify(path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    return aigc


def main(argv=None):
    argv = list(argv if argv is not None else sys.argv[1:])
    if argv:
        cmd = argv[0]
        if cmd == "--get":
            t = mark_text()
            print("AI 角标：%s" % ("已设置「%s」，右下角叠加" % t if t else "未设置，不叠加"))
            print("配置：%s（%s）" % (GLOBAL_CFG, MARK_TEXT_KEY))
            return 0
        if cmd == "--set" or cmd.startswith("--set="):
            text = cmd[6:] if cmd.startswith("--set=") else (argv[1] if len(argv) > 1 else "")
            text = text.strip()
            if not text:
                print("用法：python -B aigc_mark.py --set <角标文案>；--clear 关闭叠加")
                return 2
            t = set_mark_text(text)
            print("已设置 AI 角标「%s」→ %s（右下角叠加）" % (t, GLOBAL_CFG))
            return 0
        if cmd == "--clear":
            old = mark_text()
            clear_mark_text()
            print("已清除 AI 角标设置%s，右下角不再叠加" % ("（原「%s」）" % old if old else ""))
            return 0
    if not argv:
        print("用法：python -B aigc_mark.py --get | --set <文案> | --clear | <视频> [<视频> ...]")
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
