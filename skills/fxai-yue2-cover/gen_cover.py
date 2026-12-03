# -*- coding: utf-8 -*-
"""fxai-yue2-cover —— 参考音频 + 新风格/歌词 → 一首翻唱（Yue2 + SheetSage2）。

链路在 fxai-workflow/music-yue2-cover-api.json：参考音频经 FxAiAudioSelector →
SheetSage2AudioToABC(mode=melody) 抽出 ABC 旋律，再交给 YuE2GenerateMusic 按新
Style/Lyrics 重唱。ABC 来自音频，不来自文本规划；这是「翻唱」和「写歌」的分界。

提交走公共客户端 fxai-workflow/comfy_client.py，产物一律 HTTP 下载，不猜本机目录。

用法：
  python gen_cover.py --audio "音乐生成/一个人的队伍.wav" --style-file s.md --lyrics-file l.md \
      --ref-lyrics 原歌词.md --strict --tag 中秋翻唱 --out-dir <本机输出目录>/中秋翻唱

--ref-lyrics 给原曲自带的歌词：提交前逐句比字数，超 ±1 字（--tolerance 可调）就告警，
加 --strict 直接拒绝提交。旋律骨架由参考曲锁死，字塞不下必吞字/串字。

stdout 最后一行 RESULT {json}，前面打中文日志；--no-desc 只留 JSON。
"""
import argparse
import json
import os
import sys
import time
import wave

HERE = os.path.dirname(os.path.abspath(__file__))
WF_DIR = os.path.join(HERE, "fxai-workflow")
if not os.path.isdir(WF_DIR):
    WF_DIR = os.path.join(os.path.dirname(HERE), "fxai-workflow")
if not os.path.isdir(WF_DIR):
    WF_DIR = os.path.join(os.path.expanduser("~"), ".workbuddy", "skills", "fxai-workflow")
if WF_DIR not in sys.path:
    sys.path.insert(0, WF_DIR)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import comfy_client as cc  # noqa: E402
import check_lyrics as cl  # noqa: E402


def read_text(arg):
    if not arg:
        return ""
    if os.path.isfile(arg):
        with open(arg, encoding="utf-8") as f:
            return f.read()
    return arg


def check_wav(path):
    with open(path, "rb") as f:
        head = f.read(12)
    if len(head) < 12 or head[:4] != b"RIFF" or head[8:12] != b"WAVE":
        raise SystemExit("✗ 产物不是有效 wav（文件头 %r）：%s —— 下载不完整，重跑一次" % (head[:8], path))
    if os.path.getsize(path) < 1024:
        raise SystemExit("✗ 产物过小：%s —— 下载不完整，重跑一次" % path)


def wav_seconds(path):
    try:
        with wave.open(path, "rb") as w:
            return round(w.getnframes() / float(w.getframerate()), 2)
    except Exception:
        return 0.0


def parse_sections(lyrics):
    tags = []
    for line in (lyrics or "").splitlines():
        s = line.strip()
        if s.startswith("[") and s.endswith("]") and s not in tags:
            tags.append(s)
    return tags


def lyrics_align(ref_text, new_text, tol=1):
    """原词 vs 新词逐句字数校验。返回 (摘要 dict, 是否超差)。"""
    ref_sec, ref_lines = cl.parse_text(ref_text)
    new_sec, new_lines = cl.parse_text(new_text)
    if not ref_lines or not new_lines:
        return None, False

    rows = cl.compare(ref_lines, new_lines)
    bad = [r for r in rows if r["missing"] or r["extra"] or abs(r["delta"]) > tol]
    ref_total = sum(r[2] for r in ref_lines)
    new_total = sum(n[2] for n in new_lines)

    print("[字数校验] 原词 %d 句 / %d 字　新词 %d 句 / %d 字　总差 %+d（容差 ±%d）"
          % (len(ref_lines), ref_total, len(new_lines), new_total, new_total - ref_total, tol), flush=True)
    if ref_sec or new_sec:
        print("           分段：%s" % ("一致" if ref_sec == new_sec else "不一致！原 %s / 新 %s" % (ref_sec, new_sec)),
              flush=True)
    for r in rows:
        flag = ""
        if r["missing"]:
            flag = " ← 新词缺这句"
        elif r["extra"]:
            flag = " ← 原词没这句"
        elif abs(r["delta"]) > tol:
            flag = " ← 超差"
        print("           #%-2d 原%2d字 → 新%2d字 %+d%s"
              % (r["no"], r["ref_n"], r["new_n"], r["delta"], flag), flush=True)

    summary = {
        "ok": not bad,
        "tol": tol,
        "ref_lines": len(ref_lines),
        "new_lines": len(new_lines),
        "ref_total": ref_total,
        "new_total": new_total,
        "total_delta": new_total - ref_total,
        "sections_match": ref_sec == new_sec,
        "bad_lines": [
            {"no": r["no"], "ref_n": r["ref_n"], "new_n": r["new_n"], "delta": r["delta"],
             "missing": r["missing"], "extra": r["extra"]}
            for r in bad
        ],
    }
    return summary, bool(bad)


def main():
    ap = argparse.ArgumentParser(description="fxai-yue2-cover：参考音频 + 风格 + 歌词 → 翻唱")
    ap.add_argument("--audio", required=True,
                    help="参考音频（服务端相对路径，如 音乐生成/一个人的队伍.wav），本机绝对路径服务端读不到")
    ap.add_argument("--style", help="风格描述；可用 \\n 或多行")
    ap.add_argument("--lyrics", help="歌词（含 [Verse]/[Chorus] 段落标签）")
    ap.add_argument("--style-file", help="风格从文件读（UTF-8）")
    ap.add_argument("--lyrics-file", help="歌词从文件读（UTF-8）")
    ap.add_argument("--ref-lyrics", help="原曲自带的原歌词（文件路径或文本）；给了就在提交前做逐句字数校验")
    ap.add_argument("--tolerance", type=int, default=1, help="每句允许的字数差，默认 ±1 字")
    ap.add_argument("--strict", action="store_true", help="字数超差时拒绝提交（不传则只警告）")
    ap.add_argument("--seed", type=int, default=0, help="随机种子；0/负数=随机")
    ap.add_argument("--server-dir", default="音乐翻唱",
                    help="服务端输出子目录（白名单内），默认 音乐翻唱")
    ap.add_argument("--out-dir", default="", help="本地下载目录，默认 fxai-workflow/output；由调用方给")
    ap.add_argument("--tag", default="", help="结果文件名前缀，默认时间戳")
    ap.add_argument("--timeout", type=int, default=3600, help="等待 ComfyUI 的最长秒数")
    ap.add_argument("--no-desc", action="store_true", help="只输出 JSON")
    args = ap.parse_args()

    audio = args.audio.strip()
    if os.path.isabs(audio) or ":\\" in audio:
        ap.error("--audio 必须是服务端相对路径（如 音乐生成/一个人的队伍.wav），不是本机绝对路径")

    server_dir = args.server_dir.strip()
    if not cc.is_valid_server_subdir(server_dir):
        ap.error("--server-dir %r 不在服务端目录白名单内；新增用途先登记到 "
                 "fxai-workflow/comfy_client.py 的 SERVER_SUBDIR_WHITELIST" % server_dir)

    style = read_text(args.style or args.style_file)
    lyrics = read_text(args.lyrics or args.lyrics_file)
    if not style.strip() or not lyrics.strip():
        ap.error("Style 与 Lyrics 都必填（--style/--style-file 与 --lyrics/--lyrics-file）")

    align = None
    if args.ref_lyrics:
        ref_text = read_text(args.ref_lyrics)
        align, over = lyrics_align(ref_text, lyrics, args.tolerance)
        if align is None:
            print("[字数校验] 原词或新词没有正文行，跳过校验", flush=True)
        elif over:
            detail = "；".join(
                ("第 %d 句新词缺失" % b["no"]) if b["missing"] else
                ("第 %d 句原词没有（新词多写）" % b["no"]) if b["extra"] else
                ("第 %d 句差 %+d 字" % (b["no"], b["delta"]))
                for b in align["bad_lines"]
            )
            if args.strict:
                raise SystemExit("✗ 字数超差（容差 ±%d 字）：%s\n"
                                 "  旋律骨架已锁死，字塞不下会吞字/串字。按原句字数改写后再跑，"
                                 "或去掉 --strict 强行提交。" % (args.tolerance, detail))
            print("[字数校验] ⚠ 超差：%s —— 仍提交，但成片可能吞字/串字，建议先改词" % detail, flush=True)

    seed = args.seed if args.seed > 0 else cc._seed_rand()
    tag = args.tag or ("cover_%s" % time.strftime("%Y%m%d_%H%M%S"))
    out_dir = args.out_dir or cc.OUT_DIR
    os.makedirs(out_dir, exist_ok=True)

    wf = cc.resolve_wf("songcover", "yue2")
    cc.require_comfyui()

    params = {
        "fxai_audioinput": audio,
        "fxai_prompt": style,
        "fxai_lyrics": lyrics,
        "fxai_seed": seed,
        "fxai_outputdir": server_dir,
    }
    print("[yue2-cover] 提交任务 %s（参考=%s, seed=%s）" % (tag, audio, seed), flush=True)
    url = cc.submit_workflow(wf, params, tag="yue2-cover:" + tag,
                             kind="songcover", timeout=args.timeout)

    dst = os.path.join(out_dir, tag + ".wav")
    cc._download(url, dst)
    check_wav(dst)
    seconds = wav_seconds(dst)
    print("[yue2-cover] DONE -> %s（%.1fs）" % (dst, seconds), flush=True)

    sections = parse_sections(lyrics)
    result = {
        "ok": True,
        "tag": tag,
        "wav": dst,
        "remote": cc.url_to_rel(url),
        "via": "download",
        "seed": seed,
        "cover_audio": audio,
        "server_dir": server_dir,
        "duration": seconds,
        "style": style.strip(),
        "lyrics_chars": len(lyrics),
        "sections": sections,
        "lyrics_align": align,
    }
    print("RESULT " + json.dumps(result, ensure_ascii=False))
    if not args.no_desc:
        parts = ["沿用参考曲 «%s» 的旋律走向" % audio]
        if style:
            parts.append("风格：%s" % style.strip().replace("\n", " "))
        if sections:
            parts.append("结构：%s" % " → ".join(sections))
        parts.append("实际时长约 %.1f 秒" % seconds)
        print("[描述] " + "；".join(parts) + "。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
