# -*- coding: utf-8 -*-
"""视频尺寸适配 = 只动画布，不动内容与时长。

要解决的场景：模型出片档位、封面母版、平台要求三者比例经常不一致。
MV 多参考固定 1280×768（5:3），封面母版 1920×1080（16:9），抖音竖版 1080×1920（9:16）。
遇到不一致时，要么裁内容、要么补黑边、要么另生一张封面 —— 三种做法都出过事故
（裁掉人物脚、上下黑杠、封面成了另一张海报）。

本工具把「只改画布 + 封面按目标尺寸派生贴合」做成一条命令：

    fill    等比放大到填满目标尺寸，再裁掉超出部分（默认）。
            出片永远没有黑边，代价是可能切掉边缘少量画面。
    contain 等比缩到完整可见，空余部分补黑边。素材边缘带信息（字幕、角标）时用。
    stretch 直接拉伸到目标尺寸。比例会失真，只在已知观看端会二次校正时用。

🔴 尺寸真值只有一个来源：`fxai-common/video_meta.probe_video_size()`（ffprobe 实测）。
   不读 config、不读项目配置里的 mv_width/mv_height —— 那些值只用于判横竖方向。

🔴 贴封面不另生图：`--cover` 传入封面母版，按目标视频尺寸派生片头卡
   （`fxai-poster/poster.derive_head_from_cover`：同比例纯缩放、异比例填满裁切），
   排版与母版保持一致。

用法：
    python video_fit.py 源.mp4 --print
    python video_fit.py 源.mp4 --size 1080x1920 --fit fill --align center
    python video_fit.py 源.mp4 --size 1280x768 --cover 横版_1920x1080.png
    python video_fit.py 源.mp4 --max-edge 1920 --out 成片_1920x1152_适配版.mp4
    python video_fit.py 源.mp4 --size 1280x720 --dry-run
"""
import argparse
import os
import subprocess
import sys

_SKILLS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for _d in ("fxai-common", "fxai-poster", "fxai-audio-video"):
    _p = os.path.join(_SKILLS, _d)
    if _p not in sys.path:
        sys.path.insert(0, _p)

import video_meta as _vmeta          # 尺寸唯一口径（ffprobe 实测）
import video_encode as _venc         # 交付编码 + 码率验收
import audio_video as _av            # ffmpeg 路径解析

FIT_MODES = ("fill", "contain", "stretch")
ALIGNS = ("top", "center", "bottom")


def parse_size(txt):
    """'1080x1920' / '1080×1920' / '1080:1920' -> (1080, 1920)，偶数对齐。"""
    s = str(txt).lower().replace("×", "x").replace("：", ":").replace(":", "x")
    if "x" not in s:
        raise SystemExit("FAIL --size 需要「宽x高」写法，例如 1080x1920（收到 %r）" % txt)
    a, b = s.split("x")[:2]
    w, h = int(a), int(b)
    if w <= 0 or h <= 0:
        raise SystemExit("FAIL --size 宽高必须为正（收到 %r）" % txt)
    if w % 2 or h % 2:
        _w, _h = w + w % 2, h + h % 2
        print("[fit] 宽高补到偶数 %dx%d（yuv420p 要求偶数）" % (_w, _h))
        w, h = _w, _h
    return w, h


def target_by_max_edge(w, h, edge):
    """按最大边长等比缩：最长边 = edge，另一边按比例（偶数对齐）。"""
    edge = int(edge)
    if max(w, h) <= edge:
        print("[fit] 源片最长边 %d ≤ %d，无需缩小（要强制改造就显式给 --size）"
              % (max(w, h), edge))
        return w, h
    s = float(edge) / max(w, h)
    return max(2, int(round(w * s)) // 2 * 2), max(2, int(round(h * s)) // 2 * 2)


def build_vf(w, h, tw, th, fit="fill", align="center"):
    """构造缩放/裁切滤镜链（不含字幕）。返回 (vf, 说明)。"""
    if fit not in FIT_MODES:
        raise SystemExit("FAIL --fit 只认 %s（收到 %r）" % ("/".join(FIT_MODES), fit))
    if fit == "stretch":
        return "scale=%d:%d,setsar=1" % (tw, th), "拉伸到 %dx%d（比例失真）" % (tw, th)
    if fit == "contain":
        return ("scale=%d:%d:force_original_aspect_ratio=decrease,"
                "pad=%d:%d:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1"
                % (tw, th, tw, th)), "等比完整可见 + 补黑边到 %dx%d" % (tw, th)
    if align not in ALIGNS:
        raise SystemExit("FAIL --align 只认 %s（收到 %r）" % ("/".join(ALIGNS), align))
    y = {"top": "0", "center": "(ih-oh)/2", "bottom": "ih-oh"}[align]
    return ("scale=%d:%d:force_original_aspect_ratio=increase,"
            "crop=%d:%d:(iw-ow)/2:%s,setsar=1"
            % (tw, th, tw, th, y)), "等比填满 + 裁到 %dx%d（%s 对齐）" % (tw, th, align)


def print_meta(path):
    m = _vmeta.probe_video_meta(path)
    w, h = int(m["w"]), int(m["h"])
    print("源片：%s" % path)
    print("  实测尺寸：%dx%d  比例 %.4f（%.2f:1）"
          % (w, h, w / float(h) if h else 0, w / float(h) if h else 0))
    print("  帧数 / 帧率 / 时长：%s / %s / %.3fs"
          % (m.get("frames") or "?", m.get("fps") or "?",
             float(m.get("duration") or 0)))
    r = subprocess.run([_vmeta.ffprobe_bin(), "-v", "error", "-select_streams", "a:0",
                        "-show_entries", "stream=codec_name,sample_rate,channels",
                        "-of", "csv=s=x:p=0", str(path)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    a = (r.stdout or "").strip()
    print("  音频：%s" % (a if a else "无音轨（成片需带音轨）"))
    return w, h


def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(
        description="视频尺寸适配：只改画布，不动内容与时长（fill/contain/stretch）")
    ap.add_argument("src", help="源视频")
    ap.add_argument("--print", dest="pmeta", action="store_true",
                    help="只打印源片实测尺寸/比例/帧率/时长，不转码")
    ap.add_argument("--size", help="目标尺寸，如 1080x1920 / 1280x768")
    ap.add_argument("--max-edge", dest="max_edge", type=int,
                    help="按最大边长等比缩（不指定 --size 时生效）")
    ap.add_argument("--fit", default="fill", choices=FIT_MODES,
                    help="适配方式：fill 填满裁切（默认）/ contain 补边 / stretch 拉伸")
    ap.add_argument("--align", default="center", choices=ALIGNS,
                    help="fill 裁切锚点：top / center（默认）/ bottom")
    ap.add_argument("--cover", help="封面母版 png：按目标尺寸派生后铺到首帧")
    ap.add_argument("--frames", type=int, default=10,
                    help="片头封面帧数（默认 10，25fps 下 0.4s）")
    ap.add_argument("--out", help="输出路径（默认 成片_<宽>x<高>_适配版.mp4）")
    ap.add_argument("--no-mark", dest="no_mark", action="store_true",
                    help="不叠 AI 角标（源片已带角标时用，重叠会发虚）")
    ap.add_argument("--aigc-project", dest="aigc_project", default="",
                    help="隐式 AIGC 标识的项目名；留空取输出文件名主干")
    ap.add_argument("--dry-run", dest="dry", action="store_true",
                    help="只打印滤镜与命令，不转码")
    a = ap.parse_args(argv)

    if not os.path.isfile(a.src):
        raise SystemExit("FAIL 源视频不存在：%s" % a.src)
    w, h = print_meta(a.src)
    if a.pmeta:
        return 0
    if not (a.size or a.max_edge):
        raise SystemExit("FAIL 需要 --size 或 --max-edge（只想看尺寸就加 --print）")

    tw, th = parse_size(a.size) if a.size else target_by_max_edge(w, h, a.max_edge)
    vf, why = build_vf(w, h, tw, th, a.fit, a.align)
    print("[fit] %s" % why)

    out = a.out or os.path.join(os.path.dirname(os.path.abspath(a.src)),
                                "成片_%dx%d_适配版.mp4" % (tw, th))
    ff = _av.ffmpeg_libass()
    if a.dry:
        print("[fit] 滤镜：%s" % vf)
        print("[fit] 命令：ffmpeg -i %s -vf \"%s\" ... %s" % (a.src, vf, out))
        if a.cover:
            print("[fit] 封面：%s → 派生成 %dx%d 后铺前 %d 帧" % (a.cover, tw, th, a.frames))
        return 0

    tmp = None
    if a.cover:
        # 先出中间片（近无损），再贴封面一次性编码，交付编码只跑一遍。
        tmp = os.path.join(os.environ.get("TEMP", "/tmp"),
                           "fxai_fit_%d.mp4" % os.getpid())
        r = subprocess.run([ff, "-y", "-v", "error", "-i", a.src, "-vf", vf,
                            "-c:v", "libx264", "-preset", "medium", "-crf", "14",
                            "-pix_fmt", "yuv420p", "-c:a", "copy",
                            "-movflags", "+faststart", tmp],
                           capture_output=True, text=True, encoding="utf-8",
                           errors="replace")
        if r.returncode != 0:
            raise SystemExit("FAIL 尺寸适配失败：\n%s" % (r.stderr or "")[-1500:])
        import poster as _poster
        # 派生卡落系统临时区，不进项目目录（它是派生物，不占交付位）
        _tmpd = os.environ.get("TEMP") or os.environ.get("TMPDIR") or "/tmp"
        card = _poster.derive_head_from_cover(
            a.cover, tmp, out=os.path.join(_tmpd, "fxai_head_%d_%dx%d.png"
                                           % (os.getpid(), tw, th)))
        # 一次成型：拼封面段 + 右下角 AI 角标 + 1600k 交付编码 + 隐式标识
        # （ass=None → 不烧字幕，尺寸改完的片通常已烧过；角标按全局配置决定，源片已带时传 --no-mark）
        proj = a.aigc_project or os.path.splitext(os.path.basename(out))[0]
        _poster.finish_with_cover(card, tmp, None, out, frames=max(1, int(a.frames)),
                                  mark=not a.no_mark, project=proj)
        try:
            os.remove(card)
        except OSError:
            pass
    else:
        _venc.encode_delivery_2pass(a.src, out, vf=vf, ffmpeg=ff)
        proj = a.aigc_project or os.path.splitext(os.path.basename(out))[0]
        import aigc_mark as _amark
        _amark.embed(out, proj)
        print("[fit] 隐式 AI 标识已写入并回读通过（%s）" % proj)

    if tmp:
        try:
            os.remove(tmp)
        except OSError:
            pass

    fw, fh = _vmeta.probe_video_size(out)
    kb = _venc.decoded_bitrate(out) // 1000
    print("[fit] 完成：%s" % out)
    print("[fit] 实测 %dx%d（目标 %dx%d）  码率 %dkbps" % (fw, fh, tw, th, kb))
    if (fw, fh) != (tw, th):
        print("[fit] ⚠ 实测尺寸与目标不符 —— 以实测为准，检查滤镜链")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
