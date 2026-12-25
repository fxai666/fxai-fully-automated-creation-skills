import argparse
import json
import subprocess
from pathlib import Path


def find_ffmpeg():
    from shutil import which
    p = which("ffmpeg")
    if p:
        return p
    raise RuntimeError("ffmpeg not found in PATH")


def main():
    ap = argparse.ArgumentParser(description="把透明帧序列合成为动态叠层并贴回原片")
    ap.add_argument("--video", required=True, help="原视频")
    ap.add_argument("--frames-dir", required=True, help="render_overlay 输出的帧目录")
    ap.add_argument("--out", required=True, help="输出成片")
    ap.add_argument("--start", type=float, default=0.0, help="原片裁剪起点秒")
    ap.add_argument("--duration", type=float, help="片段时长；不传=整片")
    ap.add_argument("--preview", action="store_true", help="只输出带叠层的透明 ProRes，不贴回")
    ap.add_argument("--ffmpeg", default="ffmpeg")
    ap.add_argument("--delivery", action="store_true",
                    help="用 fxai-common 统一交付码率出口（1600k）编码贴回视频；不传走 crf18")
    args = ap.parse_args()

    meta = json.loads((Path(args.frames_dir) / "_meta.json").read_text(encoding="utf-8"))
    fps = meta["fps"]
    frames = meta["frames"]
    ffmpeg = args.ffmpeg if args.ffmpeg != "ffmpeg" else find_ffmpeg()

    tmp = Path(args.frames_dir).parent / "_overlay.mov"
    pattern = str(Path(args.frames_dir) / "f%0{}d.png".format(len(str(frames - 1))))

    cmd_alpha = [
        ffmpeg, "-y", "-framerate", str(fps), "-start_number", "0",
        "-i", pattern,
        "-frames:v", str(frames),
        "-c:v", "prores_ks", "-profile:v", "4444", "-pix_fmt", "yuva444p10le",
        "-vendor", "apl0", str(tmp)
    ]
    print("->", " ".join(cmd_alpha))
    subprocess.run(cmd_alpha, check=True)

    if args.preview:
        print("PREVIEW_ONLY", tmp)
        return

    cmd_in = [ffmpeg, "-y"]
    if args.start > 0:
        cmd_in += ["-ss", str(args.start)]
    cmd_in += ["-i", args.video]

    dur_filter = "trim=duration={},setpts=PTS-STARTPTS".format(args.duration) if args.duration else "null"

    fc = (
        f"[0:v]{dur_filter}[base];[1:v]format=yuva444p10le[ov];"
        f"[base][ov]overlay=0:0:format=auto,fps={fps},format=yuv420p[out]"
    )
    if args.delivery:
        # 统一交付码率出口（视频 1408k + 音频 192k copy），避免中间产物反弹到 5000k+
        import sys as _sys
        _common = str(Path(__file__).resolve().parents[2] / "fxai-common")
        if _common not in _sys.path:
            _sys.path.insert(0, _common)
        import video_encode as venc
        venc_args = venc.delivery_venc(audio_copy=True)   # 已含 -c:a copy
    else:
        venc_args = ["-c:a", "copy", "-c:v", "libx264", "-preset", "medium",
                     "-crf", "18", "-movflags", "+faststart"]
    cmd = cmd_in + [
        "-i", str(tmp),
        "-filter_complex", fc,
        "-map", "[out]", "-map", "0:a?",
    ] + venc_args + [args.out]
    print("->", " ".join(cmd))
    subprocess.run(cmd, check=True)
    print("COMPOSITE_DONE", args.out)


if __name__ == "__main__":
    main()
