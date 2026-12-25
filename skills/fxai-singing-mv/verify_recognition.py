#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""人声提取验收：人声.wav 时长是否覆盖 音乐.wav 全长。程序即规则，无 MD 手册。

唯一判据：人声是从 音乐.wav 分离出来的，时长必须覆盖音乐全长。
不相等（超过容差）→ 提取被截断 → need_re_extract_vocal=true，重新提取人声即可。

不做其它判断（能量/间隙/幻觉/VAD/平均分段一律不判）——那些不是提取对错的判据，
且曾据此误判"70秒空白""时间轴断裂"。提取被截断了，重新提取就是了。
"""
import argparse
import json
import os
import sys
import wave

DURATION_TOL_SEC = 1.0  # 人声与音乐时长允许差(秒)，超过即判未覆盖


def _f(project, rel):
    return rel if os.path.isabs(rel) else os.path.join(project, rel)


def _wav_sec(path):
    """用 wave 直读帧数算时长，最准；失败返回 None。"""
    if not os.path.isfile(path):
        return None
    try:
        w = wave.open(path, "rb")
        sec = w.getnframes() / float(w.getframerate())
        w.close()
        return sec
    except Exception:
        return None


def verify(project):
    music_p = _f(project, "音乐.wav")
    vocal_p = _f(project, "人声.wav")
    music = _wav_sec(music_p)
    vocal = _wav_sec(vocal_p)

    errs = []
    if music is None:
        errs.append("缺 音乐.wav，无法比对")
    if vocal is None:
        errs.append("缺 人声.wav，需重新提取人声")

    diff = None
    if music is not None and vocal is not None:
        diff = round(music - vocal, 2)
        if diff > DURATION_TOL_SEC:
            errs.append("人声时长 %.2fs 未覆盖音乐 %.2fs，短 %.2fs(>%.1fs)——"
                        "提取被截断，需重新提取人声"
                        % (vocal, music, diff, DURATION_TOL_SEC))

    fail = bool(errs)
    return {
        "程序": "verify_recognition",
        "项目": project,
        "overall": "FAIL" if fail else "PASS",
        "need_re_extract_vocal": fail,
        "音乐时长": round(music, 2) if music is not None else None,
        "人声时长": round(vocal, 2) if vocal is not None else None,
        "时长差": diff,
        "errors": errs,
        "结论": ("；".join(errs) if fail else
                 "人声覆盖音乐全长（差 %.2fs≤%.1fs），提取正常" % (abs(diff or 0), DURATION_TOL_SEC)),
    }


def contract():
    return {
        "程序": "fxai-singing-mv/verify_recognition.py",
        "用途": "人声提取验收：人声.wav 时长是否覆盖 音乐.wav 全长；不覆盖即需重新提取人声",
        "唯一判据": "音乐时长 - 人声时长 > 容差 → need_re_extract_vocal=true（重新提取人声）",
        "不判": ["能量/波峰", "段落间隙", "歌词幻觉", "VAD", "平均分段", "歌本对账"],
        "说明": "提取对错的判据只有时长覆盖；截断了就重新提取",
        "调用": {
            "验收": "python verify_recognition.py <项目目录>  → JSON",
            "契约": "python verify_recognition.py --contract  → 本契约(JSON)",
        },
        "输入": {"必需": ["音乐.wav", "人声.wav"]},
        "输出字段": {"overall": "PASS/FAIL", "need_re_extract_vocal": "bool，true=重新提取人声",
                 "音乐时长": "秒", "人声时长": "秒", "时长差": "音乐-人声(秒)", "errors": "失败原因"},
        "退出码": {"0": "PASS", "1": "FAIL(需重新提取人声)", "2": "参数/路径错误"},
        "阈值": {"时长容差": "%.1fs，音乐-人声 超过即判截断" % DURATION_TOL_SEC},
    }


def main():
    ap = argparse.ArgumentParser(description="人声提取验收：时长覆盖（程序即规则）")
    ap.add_argument("project", nargs="?", help="项目目录")
    ap.add_argument("--contract", action="store_true", help="打印对外契约(JSON)")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    if a.contract:
        print(json.dumps(contract(), ensure_ascii=False, indent=2))
        return 0
    if not a.project or not os.path.isdir(a.project):
        print("ERROR: 需提供存在的项目目录；契约见 --contract", file=sys.stderr)
        return 2

    rep = verify(a.project)
    print(json.dumps(rep, ensure_ascii=False, indent=2))
    return 1 if rep["need_re_extract_vocal"] else 0


if __name__ == "__main__":
    sys.exit(main())
