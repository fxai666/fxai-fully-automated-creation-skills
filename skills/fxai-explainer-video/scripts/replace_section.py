#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""后期按节号替换展示形式，完整保留整片原生音频与时间码。

输入项目根、节号与替换素材（静态图或视频），输出替换后成片；
视频轨仅替换该节时间区间，音频轨整段原样拷贝。
"""
import argparse
import json
import os
import subprocess
import sys


def probe(path, entries):
    cmd = ['ffprobe', '-v', 'error', '-show_entries', entries,
           '-of', 'default=nw=1:nk=1', path]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
    if r.returncode:
        raise RuntimeError(r.stderr[-1000:])
    return [x.strip() for x in r.stdout.splitlines() if x.strip()]


def audio_md5(path):
    r = subprocess.run(['ffmpeg', '-v', 'error', '-i', path, '-map', '0:a:0',
                        '-f', 'md5', '-'], capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(r.stderr[-800:])
    return r.stdout.strip().replace('MD5=', '')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('project')
    ap.add_argument('--section', type=int, required=True)
    ap.add_argument('--media', required=True)
    ap.add_argument('--base', default='')
    ap.add_argument('--out', default='')
    a = ap.parse_args()
    P = os.path.abspath(a.project)
    media = os.path.abspath(a.media)
    if not os.path.isfile(media):
        raise FileNotFoundError(media)
    tl = json.load(open(os.path.join(P, '时间线.json'), encoding='utf-8'))
    segs = tl['segments']
    if not 1 <= a.section <= len(segs):
        raise ValueError('节号超出范围 1..%d' % len(segs))
    seg = segs[a.section - 1]
    start, end = float(seg['start']), float(seg['end'])
    dur = end - start

    canvas = tl.get('canvas') or {}
    w, h, fps = int(canvas.get('w') or 720), int(canvas.get('h') or 1280), int(canvas.get('fps') or 24)
    total = float(probe(tl['merged'] if os.path.isabs(tl.get('merged', ''))
                        else os.path.join(P, tl.get('merged', '母版_720x1280.mp4')),
                        'format=duration')[0])
    base = os.path.abspath(a.base) if a.base else os.path.join(P, '成片_%dx%d.mp4' % (w, h))
    if not os.path.isfile(base):
        base = os.path.join(P, tl.get('merged') or '母版_720x1280.mp4')
    out = os.path.abspath(a.out) if a.out else os.path.join(P, '成片_%dx%d.mp4' % (w, h))

    is_img = media.lower().endswith(('.png', '.jpg', '.jpeg', '.webp', '.bmp'))
    frames = max(1, int(round(dur * fps)))
    if is_img:
        rep = ("[1:v]scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d,"
               "zoompan=z='min(zoom+0.0006,1.06)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
               "d=%d:s=%dx%d:fps=%d,trim=duration=%.3f,setpts=PTS-STARTPTS[rep]"
               % (int(w * 1.08), int(h * 1.08), int(w * 1.08), int(h * 1.08),
                  frames, w, h, fps, dur))
        inputs = ['-i', base, '-i', media]
    else:
        rep = ("[1:v]scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d,fps=%d,"
               "trim=duration=%.3f,setpts=PTS-STARTPTS[rep]" % (w, h, w, h, fps, dur))
        inputs = ['-i', base, '-stream_loop', '-1', '-i', media]
    vf = ("[0:v]trim=start=0:end=%.3f,setpts=PTS-STARTPTS,format=yuv420p[v0];%s;"
          "[0:v]trim=start=%.3f:end=%.3f,setpts=PTS-STARTPTS,format=yuv420p[v2];"
          "[v0][rep][v2]concat=n=3:v=1:a=0,format=yuv420p[v]"
          % (start, rep, end, total))
    cmd = (['ffmpeg', '-y', '-v', 'error'] + inputs +
           ['-filter_complex', vf, '-map', '[v]', '-map', '0:a:0',
            '-c:v', 'libx264', '-preset', 'medium', '-crf', '19', '-pix_fmt', 'yuv420p',
            '-r', str(fps), '-c:a', 'copy', '-t', '%.3f' % total, out])
    r = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
    if r.returncode:
        raise RuntimeError(r.stderr[-2000:])
    same = audio_md5(base) == audio_md5(out)
    got = float(probe(out, 'format=duration')[0])
    if not same or abs(got - total) > 0.05:
        raise RuntimeError('音频或时长校验未过：audio_same=%s duration=%.3f/%.3f'
                           % (same, got, total))
    print('[替换] 第 %d 节 %.3f–%.3fs 画面已替换；音频原样保留，总时长 %.3fs PASS'
          % (a.section, start, end, got), flush=True)


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    main()
