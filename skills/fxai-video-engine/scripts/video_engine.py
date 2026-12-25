#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""视频执行引擎（任务链内置执行体的统一黑盒签名）。

任务链不改：各产线 task_entry.py 的 TASKS[...]["run"] 调本层五个签名方法，
本层按 (model, expression, kind, stage) 分发到唯一真相源实现。

用法：
    python video_engine.py <method> <project> [选项] [-- 透传参数]
    python video_engine.py list
    python video_engine.py plan <method> <project> [选项]

方法：prompt / assets / render / audio / finish
退出码：0 通过；非 0 透传实现脚本；2 参数或注册表错误。
"""
import argparse
import glob
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILLS = os.path.dirname(os.path.dirname(HERE))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import engine_data as ED


class EngineError(Exception):
    pass


def _path(parts):
    return os.path.join(SKILLS, *parts)


def _resolve_model(model):
    m = (model or "H3").strip()
    if m not in ED.MODELS:
        raise EngineError("未知模型 %s；已注册：%s" % (m, "/".join(sorted(ED.MODELS))))
    return m, ED.MODELS[m]


def _resolve_expression(expr):
    e = (expr or "").strip()
    if e not in ED.EXPRESSIONS:
        raise EngineError("未知表达方式 %s；仅支持：%s" % (e, "/".join(ED.EXPRESSIONS)))
    return e, ED.EXPRESSIONS[e]


def _first_existing(project, patterns):
    for pat in patterns:
        hits = sorted(glob.glob(os.path.join(project, pat)))
        if hits:
            return hits[0]
    return ""


def _split_extra(argv):
    if "--" in argv:
        i = argv.index("--")
        return list(argv[:i]), list(argv[i + 1:])
    return list(argv), []


def plan(method, project, **opts):
    """返回将要执行的命令列表，不执行。供验签与迁移清单核对。"""
    project = os.path.abspath(project)
    extra = list(opts.pop("extra", None) or [])
    if method == "prompt":
        m, cfg = _resolve_model(opts.get("model"))
        cmd = [sys.executable, _path(cfg["prompt"]), project,
               "--check" if opts.get("check") else "--apply"]
        return cmd, {"model": m}

    if method == "assets":
        kind = (opts.get("kind") or "").strip()
        if kind not in ED.ASSETS:
            raise EngineError("未知素材类型 %s；已注册：%s" % (kind, "/".join(ED.ASSETS)))
        cmd = [sys.executable, _path(ED.ASSETS[kind])] + extra
        return cmd, {"kind": kind}

    if method == "render":
        m, cfg = _resolve_model(opts.get("model"))
        cmd = [sys.executable, _path(cfg["render"])] + extra
        if not extra:
            cmd.append(project)
        return cmd, {"model": m, "audio_mode": cfg["audio_mode"]}

    if method == "audio":
        e, cfg = _resolve_expression(opts.get("expression"))
        action = (opts.get("action") or ("voice" if e == "内置台词" else "auto")).strip()
        if e == "内置台词":
            if action != "voice":
                raise EngineError("内置台词仅支持 --action voice（逐镜台词音源与时间码）")
            cmd = [sys.executable, _path(cfg["audio"]), project] + extra
            return cmd, {"expression": e, "action": "voice", "audio_mode": cfg["audio_mode"]}
        if e == "外置语音" and action == "auto":
            audio = opts.get("audio") or _first_existing(project, ("音乐.wav", "音频.wav", "旁白.wav"))
            lyrics = opts.get("lyrics") or _first_existing(project, ("歌词.txt", "旁白.txt", "口播.txt", "旁白稿.md"))
            if audio and lyrics:
                return plan(method, project, expression=e, action="align", audio=audio,
                            lyrics=lyrics, out_dir=opts.get("out_dir"),
                            audio_type=opts.get("audio_type"), extra=extra)
            if lyrics:
                return plan(method, project, expression=e, action="tts", extra=extra)
            raise EngineError("外置语音需要旁白文本：请放 旁白.txt/口播.txt 或传 --lyrics；"
                              "已有音频再放 音频.wav/旁白.wav 走对齐")
        if e == "外置语音" and action == "tts":
            cmd = [sys.executable, _path(("fxai-voiceover", "voice_gen.py"))] + extra
            if not extra:
                cmd.append(project)
            return cmd, {"expression": e, "action": "tts", "kernel": "fxai-voiceover"}
        if e == "外置语音" and action == "align":
            audio = opts.get("audio") or _first_existing(project, ("音乐.wav", "音频.wav", "旁白.wav"))
            lyrics = opts.get("lyrics") or _first_existing(project, ("歌词.txt", "旁白.txt", "口播.txt"))
            if not audio or not lyrics:
                raise EngineError("外置语音对齐需要音频与文本：传 --audio/--lyrics，或在项目放 音乐.wav + 歌词.txt")
            out = opts.get("out_dir") or project
            atype = opts.get("audio_type") or "vocal"
            cmd = [sys.executable, _path(cfg["audio"]), "--audio", audio,
                   "--lyrics", lyrics, "--out-dir", out,
                   "--audio-type", atype]
            if atype == "vocal":
                cmd.append("--no-vocal-sep")
            return cmd, {"expression": e, "action": "align", "kernel": "fxai-audio-align"}
        raise EngineError("未知声音动作 %s；内置台词仅 voice，外置语音取 auto|tts|align" % action)

    if method == "finish":
        stage = (opts.get("stage") or "").strip()
        if stage not in ED.FINISH_STAGES:
            raise EngineError("未知后期阶段 %s；已注册：%s" % (stage, "/".join(ED.FINISH_STAGES)))
        cmd = [sys.executable, _path(("fxai-video-postprocess", "scripts", "post_process.py")),
               project, "--stage", stage]
        if opts.get("note"):
            cmd += ["--note", opts["note"]]
        return cmd, {"stage": stage}

    raise EngineError("未知方法 %s；可用：%s" % (method, "/".join(ED.METHODS)))


def call(method, project, **opts):
    """执行签名方法，返回子进程退出码。"""
    try:
        cmd, meta = plan(method, project, **opts)
    except EngineError as exc:
        print("[video-engine] FAIL %s" % exc, file=sys.stderr)
        return 2
    print("[video-engine] %s %s" % (method, " ".join("%s=%s" % kv for kv in sorted(meta.items()))))
    print("[video-engine] RUN %s" % " ".join(cmd))
    if opts.get("dry_run"):
        return 0
    return subprocess.call(cmd)


def _parse_known(rest):
    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument("--model", default="H3")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--kind")
    ap.add_argument("--expression")
    ap.add_argument("--action")
    ap.add_argument("--audio")
    ap.add_argument("--lyrics")
    ap.add_argument("--out-dir", dest="out_dir")
    ap.add_argument("--audio-type", dest="audio_type")
    ap.add_argument("--stage")
    ap.add_argument("--note", default="")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("positional", nargs="*")
    known, extra = _split_extra(rest)
    args, unknown = ap.parse_known_args(known)
    return vars(args), extra + unknown


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    if argv[0] == "list":
        print("方法：%s" % "/".join(ED.METHODS))
        print("模型：%s" % "/".join(sorted(ED.MODELS)))
        print("表达方式：%s" % "/".join(ED.EXPRESSIONS))
        print("素材类型：%s" % "/".join(ED.ASSETS))
        print("后期阶段：%s" % "/".join(ED.FINISH_STAGES))
        return 0
    if argv[0] == "spec":
        key = argv[1] if len(argv) > 1 else "01"
        if key not in ED.DOCS:
            print("未知规范册：%s（可用 %s）" % (key, "/".join(ED.DOCS)), file=sys.stderr)
            return 2
        print(ED.DOCS[key])
        return 0
    is_plan = argv[0] == "plan"
    if is_plan:
        argv = argv[1:]
    if len(argv) < 2:
        print("用法：video_engine.py [plan] <method> <project> [选项] [-- 透传参数]", file=sys.stderr)
        return 2
    method, project = argv[0], argv[1]
    opts, extra = _parse_known(argv[2:])
    opts["extra"] = extra
    if is_plan:
        try:
            cmd, meta = plan(method, project, **opts)
        except EngineError as exc:
            print("[video-engine] FAIL %s" % exc, file=sys.stderr)
            return 2
        print(" ".join("%s=%s" % kv for kv in sorted(meta.items())))
        print(" ".join(cmd))
        return 0
    return call(method, project, **opts)


if __name__ == "__main__":
    sys.exit(main())
