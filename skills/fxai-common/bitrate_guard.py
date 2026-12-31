# -*- coding: utf-8 -*-
"""码率守门工具（fxai-common 公共件，独立命令行：查表 / 压缩 / 验收 三合一）。

- 查表（码率获取）：按画面**短边**取档（流畅 / 标清 / 高清 / 超清 / 2K / 4K），给上限与编码目标；
- 压缩：按成片短边档位两遍定码率重编（走 video_encode.encode_delivery_2pass，不另写参数）；
- 验收：ffprobe 实测分辨率定档 + 总码率，判「实测 ≤ 本档上限」即放行；低于上限一律合规、无下界。
码率数值只在 video_encode.BITRATE_TABLE 维护，本文件不存数字。

用法：
  python -B bitrate_guard.py --table                          # 打印码率获取表
  python -B bitrate_guard.py --get 1408x2560                  # 按分辨率获取档位/上限/目标
  python -B bitrate_guard.py <成片.mp4> [<成片2.mp4> ...]      # 验收，退出码 0 全过 / 1 有超限 / 2 参数或文件错
  python -B bitrate_guard.py <成片.mp4> --compress [--out x.mp4] [--audio 128k]   # 按档位压缩并复验
  python -B bitrate_guard.py <成片.mp4> --encode-args         # 打印该片档位的编码参数
  python -B bitrate_guard.py <成片.mp4> --json                # 机器可读结果
"""
import json
import os
import sys

sys.dont_write_bytecode = True
_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import video_encode as _ve  # noqa: E402


def print_table():
    print("码率获取表（按画面短边定档；区间 = 下限–上限，推荐目标取画质拐点；验收只判上限）")
    print("%-6s %-12s %-13s %-10s %-10s  %s" % ("档位", "短边(px)", "区间kbps", "目标kbps", "上限kbps", "典型规格"))
    for name, lo, hi, floor, target, cap, note in _ve.BITRATE_TABLE:
        if hi is None:
            rng = "> %d" % lo
        elif lo <= 0:
            rng = "≤ %d" % hi
        else:
            rng = "%d–%d" % (lo + 1, hi)
        print("%-6s %-12s %-13s %-10d %-10d  %s" % (name, rng, "%d–%d" % (floor, cap), target, cap, note))


def get(width, height):
    """库调用：按分辨率获取档位与码率区间，返回 {tier, short_side, floor_kbps, target_kbps, max_kbps, note}。"""
    name, cap, target, note = _ve.tier_for(width, height)
    row = _ve.tier_row(_ve.short_side(width, height))
    return {"width": int(width), "height": int(height),
            "short_side": _ve.short_side(width, height),
            "tier": name, "floor_kbps": row[3], "target_kbps": target,
            "max_kbps": cap, "note": note}


def check(path, ffprobe=None):
    """库调用入口：返回 check_file 字典（档位 / 实测 / 上限 / 是否合规）。"""
    return _ve.check_file(path, ffprobe)


def compress(src, dst=None, audio="copy", ffmpeg=None, ffprobe=None):
    """库调用：按 src 短边档位两遍压缩到推荐目标，返回 (dst, check_file 字典)。

    原片码率已 ≤ 档位推荐目标时不再重编码（直接返回原片，保住原片质量）。
    """
    before = _ve.check_file(src, ffprobe)
    if before["tier"] and 0 < before["kbps"] <= before["tier_target_kbps"]:
        before["skipped"] = True
        return src, before
    if not dst:
        stem, ext = os.path.splitext(src)
        name, cap, _target, _note = _ve.tier_for_path(src, ffprobe)
        dst = "%s_%dk%s" % (stem, cap, ext or ".mp4")
    audio_copy = (audio == "copy")
    audio_bps = None
    if not audio_copy:
        audio_bps = int(str(audio).lower().replace("k", "")) * 1000
    _ve.encode_delivery_2pass(src, dst, ffmpeg=ffmpeg, ffprobe=ffprobe,
                              audio_copy=audio_copy, audio_bps=audio_bps)
    after = _ve.check_file(dst, ffprobe)
    after["skipped"] = False
    return dst, after


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in ("-h", "--help"):
        print(__doc__.strip())
        return 0 if args else 2
    if args[0] == "--table":
        print_table()
        return 0
    as_json = "--json" in args
    show_args = "--encode-args" in args
    do_compress = "--compress" in args
    audio = "copy"
    out = None
    rest = []
    i = 0
    while i < len(args):
        a = args[i]
        if a == "--audio" and i + 1 < len(args):
            audio = args[i + 1]
            i += 2
            continue
        if a == "--out" and i + 1 < len(args):
            out = args[i + 1]
            i += 2
            continue
        if a.startswith("--"):
            i += 1
            continue
        rest.append(a)
        i += 1
    if args[0] == "--get":
        spec = args[1] if len(args) > 1 else ""
        if "x" not in spec.lower():
            print("用法：python -B bitrate_guard.py --get 1408x2560")
            return 2
        w, h = spec.lower().split("x", 1)
        info = get(int(w), int(h))
        if as_json:
            print(json.dumps(info, ensure_ascii=False, indent=2))
        else:
            print("%s（短边 %dpx）→ 档位「%s」 区间 %d–%d kbps / 推荐目标 %d kbps ｜ %s"
                  % (spec, info["short_side"], info["tier"], info["floor_kbps"],
                     info["max_kbps"], info["target_kbps"], info["note"]))
        return 0
    paths = rest
    if not paths:
        print("用法：python -B bitrate_guard.py <成片.mp4> [--compress] [--json] [--encode-args]")
        return 2
    missing = [p for p in paths if not os.path.isfile(p)]
    if missing:
        print("文件不存在：%s" % "；".join(missing))
        return 2
    infos = []
    for p in paths:
        if do_compress:
            before = _ve.check_file(p)
            dst, after = compress(p, out if len(paths) == 1 else None, audio=audio)
            after["source"] = p
            after["source_kbps"] = before["kbps"]
            infos.append(after)
            if not as_json:
                if after.get("skipped"):
                    print("跳过 %s：原片 %.0f kbps 已在档位「%s」推荐目标 %d kbps 以内，不重编码"
                          % (os.path.basename(p), before["kbps"], after["tier"],
                             after["tier_target_kbps"]))
                    continue
                print("压缩 %s → %s" % (os.path.basename(p), os.path.basename(dst)))
                print("      %.0f kbps（%.1f MB）→ %.0f kbps（%.1f MB）｜ 档位「%s」区间 %d–%d kbps"
                      % (before["kbps"], os.path.getsize(p) / 1048576.0, after["kbps"],
                         os.path.getsize(dst) / 1048576.0, after["tier"],
                         after["tier_floor_kbps"], after["tier_max_kbps"]))
                print("      验收：%s" % ("PASS" if after["ok"] else "FAIL 超出 %.0f kbps" % after["over_kbps"]))
            continue
        info = _ve.check_file(p)
        infos.append(info)
        if show_args:
            if info["width"] and info["height"]:
                v = _ve.delivery_video_bps(192000, info["width"], info["height"])
                info["encode_args"] = ("-c:v libx264 -preset medium -b:v %dk -maxrate %dk "
                                       "-bufsize %dk -c:a aac -b:a 192k -movflags +faststart"
                                       % (v // 1000, info["tier_max_kbps"], info["tier_max_kbps"] * 2))
            else:
                info["encode_args"] = ""
    if as_json:
        print(json.dumps(infos, ensure_ascii=False, indent=2))
    elif not do_compress:
        for info in infos:
            if info["tier"]:
                head = "%s  实测 %.0f kbps ｜ 档位「%s」区间 %d–%d kbps（%dx%d，短边 %dpx）" % (
                    info["path"], info["kbps"], info["tier"], info["tier_floor_kbps"],
                    info["tier_max_kbps"], info["width"], info["height"], info["short_side"])
            else:
                head = "%s  实测 %.0f kbps ｜ 尺寸读取失败，按 1800 kbps 兜底" % (
                    info["path"], info["kbps"])
            if info["ok"] and info.get("below_floor"):
                print("OK    " + head + "，低于区间下沿（画质可能偏软，仅提示）")
            elif info["ok"]:
                print("OK    " + head + "，余量 %.0f kbps" % (info["limit_kbps"] - info["kbps"]))
            else:
                print("FAIL  " + head + "，超出 %.0f kbps" % info["over_kbps"])
            if show_args and info.get("encode_args"):
                print("      该片档位编码参数：" + info["encode_args"])
    return 0 if all(i["ok"] for i in infos) else 1


if __name__ == "__main__":
    sys.exit(main())
