# -*- coding: utf-8 -*-
"""音乐生成节点独立入口（任务链专用）：只生成音乐，产 音乐.wav。

本节点唯一职责：调音乐生成技能（ComfyUI 音乐工作流）→ 落盘 音乐.wav + _music_ref.json → 退出。

严格不含（都是别的环节的活，一步都不碰）：
    人声分离 / 音频字幕对齐 / 字幕 / 歌词档（→ fxai-audio-align 公共技能）
    角色生成 / 场景生成 / 道具生成 / 分镜规划 / MV 视频渲染 / 封面 / 成片
本入口不经过任何一站式编排层，只调音乐生成技能本身。

用法：
    python gen_music.py --song=<歌名>
"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_STD = os.path.dirname(_HERE)
for _p in (_HERE, os.path.join(_STD, "fxai-common"),
           os.path.join(_STD, "fxai-workflow")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import json
import wave

import comfy_client as _C
from pipeline_ctx import load_ctx
import render_tools as _RT

archive = _RT.archive


def audio_duration(wav_path):
    try:
        with wave.open(wav_path, "rb") as w:
            return w.getnframes() / float(w.getframerate())
    except Exception:
        return None


def _gen_music(style, lyrics, duration, model, tag, timeout=3600):
    """音乐生成唯一落点：ComfyUI 音乐工作流原语，不经过任何管线编排层。

    model 支持 yue2 / minimax3 / ace；ace 按 MUSIC_MODEL_SPEC["ace"] 做送模前独立校验。
    """
    _C.validate_music_calling(model, style, lyrics, duration)
    _C.require_comfyui()
    params = {
        "fxai_prompt": style,
        "fxai_lyrics": lyrics,
        "fxai_seed": _C._seed_rand(),
        "fxai_music_duration": int(duration),
    }
    url = _C.submit_workflow(_C.resolve_wf("music", model), params,
                             tag="music:" + tag, kind="music", timeout=timeout)
    dst = os.path.join(_C.OUT_DIR, tag + ".wav")
    _C._download(url, dst)
    print("[music] DONE ->", dst)
    return dst, _C.url_to_rel(url)


def run(song=None):
    ctx = load_ctx(song=song, require_scenes=False)
    song_dir = ctx["song_dir"]
    spec = ctx["spec"]
    T = ctx["tags"]
    song_chars = spec.get("characters") or [d[0] for d in ctx["char_defs"]]

    lyrics = spec["lyrics"]
    style = spec["style"]
    music_prompt = spec.get("music_prompt") or style

    explicit = spec.get("music_model") or ""
    model = explicit or ("minimax3" if len(song_chars) > 1 else "yue2")
    print("\n========== 生成音乐（%s%s）==========" % (
        model, "" if explicit else "·按%s默认" % (
            "对唱" if len(song_chars) > 1 else "独唱")), flush=True)

    music, aud_rel = _gen_music(
        music_prompt, lyrics, model=model,
        duration=int(spec.get("music_duration") or 300),
        tag=T["music"], timeout=3600)
    dur = audio_duration(music)
    ref_path = os.path.join(song_dir, "_music_ref.json")
    json.dump({"aud_rel": aud_rel, "local": music, "duration": dur},
              open(ref_path, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    archive(music, song_dir, "音乐.wav")
    print("[music] 实际时长 ≈ %.1f s" % (dur or 0))

    print("\n[STOP] 音乐生成节点完成：仅产出 音乐.wav（+ _music_ref.json）。"
          "音频字幕对齐 / 字幕 / 歌词档由 fxai-audio-align 公共技能负责；"
          "本节点不碰人声分离、不碰对齐、不碰任何其它环节。")
    return {"music": music, "aud_rel": aud_rel, "actual_duration": dur}


if __name__ == "__main__":
    song = None
    args = sys.argv[1:]
    for i, a in enumerate(args):
        if a == "--song" and i + 1 < len(args):
            song = args[i + 1]
            break
        if a.startswith("--song="):
            song = a.split("=", 1)[1]
            break
    run(song=song)
