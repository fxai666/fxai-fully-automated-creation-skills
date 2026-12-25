#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""分镜时长 · 生成引擎对齐规则（程序即规则：本文件是引擎-时长算法的唯一真相源）。

规则（固化在程序里，调用方只读）：
  · 每个生成引擎有自己的帧网格。MiniMax H3：24fps、合法帧 = 17k+5（k>=0）。
  · 每个分镜的时长必须落在网格上：秒数换算成帧后满足 帧 = 17k+5。
  · 单镜时长有上限（H3 10s → 最大合法帧 226 = 9.41667s）。
  · 秒数对外保留五位小数；网格判定按整数帧。
  · 时长分配由 design() 按叙事基准重新设计：非均分、全网格、合计与音频偏差 <= AUDIO_TOL。

对外程序接口（import 即用，CLI 亦可查）：
  SUPPORTED_ENGINES                   引擎注册表 {名: {fps, base, offset, max_seconds}}
  normalize_engine(name) -> str       归一化引擎名（别名→标准名）；未知返回 ""
  grid_frames(engine, max_frames)     列出 <=max_frames 的全部合法帧
  align_frames(engine, frames)        请求帧 → 向上对齐到>=它的最小合法帧
  align_seconds(engine, sec)          请求秒 → 对齐后实际生成的秒数（五位小数）
  is_grid_seconds(engine, sec, tol)   该秒数是否落在合法网格（分镜逐镜判据）
  design(engine, base_seconds, audio_seconds, tol, min_ratio, decimals)
                                      按叙事基准重新设计每镜时长（返回 durations, frames, info）
  validate(engine, durations, audio_seconds, grid_tol, audio_tol)
                                      逐镜网格 + 合计偏差校验（返回 ok, errs, info）

CLI：
  python engine_duration.py --contract
  python engine_duration.py --list
  python engine_duration.py --align "MiniMax H3" 9.0
  python engine_duration.py --design "MiniMax H3" 207.16 9.0 9.8 6.0 ...
  python engine_duration.py --check "MiniMax H3" 207.16 9.41667 8.70833 ...
"""
from __future__ import print_function
import json
import sys

DECIMALS = 5
GRID_TOL = 0.02
AUDIO_TOL = 1.0
MIN_RATIO = 1.3

def _default_span():
    """场景跨度默认值：真源 fxai-common/relay_plan.RELAY_RUN_LIMIT（不写死）。"""
    import os as _os, importlib.util as _u
    d = _os.path.dirname(_os.path.abspath(__file__))
    for _ in range(6):
        c = _os.path.join(d, "fxai-common", "relay_plan.py")
        if _os.path.isfile(c):
            try:
                s = _u.spec_from_file_location("relay_plan_span", c)
                m = _u.module_from_spec(s); s.loader.exec_module(m)
                return int(m.RELAY_RUN_LIMIT)
            except Exception:
                break
        d = _os.path.dirname(d)
    return 4

SPAN_DEFAULT = _default_span()

SUPPORTED_ENGINES = {
    "MiniMax H3": {"aliases": ["H3", "minimax-h3", "MiniMax-H3", "海螺", "minimax_h3"],
                   "fps": 24, "base": 17, "offset": 5, "max_seconds": 10.0},
}

_ALIAS = {}
for _name, _cfg in SUPPORTED_ENGINES.items():
    _ALIAS[_name] = _name
    for _a in _cfg.get("aliases", []):
        _ALIAS[_a] = _name


def normalize_engine(name):
    """归一化引擎名；别名认到标准名，未知返回空串。"""
    return _ALIAS.get(str(name or "").strip(), "")


def _cfg(engine):
    e = normalize_engine(engine)
    return SUPPORTED_ENGINES.get(e), e


def _align_up(frames, base, offset):
    """>=frames 的最小 (base*k+offset)；offset 本身也是合法值（k=0）。"""
    frames = int(frames)
    if frames <= offset:
        return offset
    k = (frames - offset + base - 1) // base
    return base * k + offset


def grid_frames(engine, max_frames):
    """列出 0<帧<=max_frames 的全部合法帧。"""
    c, _ = _cfg(engine)
    if not c:
        return []
    out, f = [], c["offset"]
    while f <= int(max_frames):
        if f > 0:
            out.append(f)
        f += c["base"]
    return out


def align_frames(engine, frames):
    """请求帧 → 向上对齐到合法帧；未知引擎返回原帧。"""
    c, _ = _cfg(engine)
    if not c:
        return int(frames)
    return _align_up(frames, c["base"], c["offset"])


def align_seconds(engine, sec):
    """请求秒 → H3 实际生成秒数（向上对齐帧网格后 /fps，五位小数）。"""
    c, _ = _cfg(engine)
    if not c:
        return round(float(sec), DECIMALS)
    frames = int(round(float(sec) * c["fps"]))
    return round(_align_up(frames, c["base"], c["offset"]) / float(c["fps"]), DECIMALS)


def is_grid_seconds(engine, sec, tol=GRID_TOL):
    """该秒数是否落在合法网格：换算帧必须是 17k+5 且与标称秒一致。"""
    c, _ = _cfg(engine)
    if not c:
        return True
    s = float(sec)
    frames = round(s * c["fps"])
    if frames < c["offset"] or (frames - c["offset"]) % c["base"] != 0:
        return False
    return abs(s - frames / float(c["fps"])) <= tol


def design(engine, base_seconds, audio_seconds, tol=None, min_ratio=None, decimals=None):
    """按叙事基准时长重新设计每镜时长：全网格、非均分、合计贴音频。

    base_seconds: 每镜叙事基准时长（秒）——决定镜数 N 与长短倾向。
    返回 (durations, frames, info)：durations 为五位小数的每镜秒数，首尾相接由调用方累加。
    """
    c, ename = _cfg(engine)
    tol = AUDIO_TOL if tol is None else float(tol)
    min_ratio = MIN_RATIO if min_ratio is None else float(min_ratio)
    decimals = DECIMALS if decimals is None else int(decimals)
    if not c:
        ds = [round(float(x), decimals) for x in base_seconds]
        return ds, [], {"engine": engine or "", "registered": False}
    fps, base, offset = c["fps"], c["base"], c["offset"]
    legal = grid_frames(engine, int(c["max_seconds"] * fps))
    maxf = legal[-1]
    kmax = (maxf - offset) // base
    n = len(base_seconds)
    au = float(audio_seconds)
    target = au * fps
    rem = (offset * n) % base

    total = None
    lo = max(n * offset, int(target) - int(tol * fps) - base)
    hi = min(n * maxf, int(target) + int(tol * fps) + base)
    for t in range(lo, hi + 1):
        if t % base != rem:
            continue
        if abs(t / float(fps) - au) <= tol + 1e-9:
            if total is None or abs(t / float(fps) - au) < abs(total / float(fps) - au):
                total = t
    if total is None:
        t = lo + ((rem - lo) % base)
        total = min(range(t, hi + 1, base), key=lambda x: abs(x / float(fps) - au))

    ksum = (total - offset * n) // base
    bs = [max(0.1, float(x)) for x in base_seconds]
    kshort = max(0, int((maxf / min_ratio - offset) // base))
    j = min(range(n), key=lambda i: bs[i])
    ks = [0] * n
    ks[j] = kshort
    rest = ksum - kshort
    others = [i for i in range(n) if i != j]
    bsum = sum(bs[i] for i in others) or 1.0
    raw = dict((i, rest * bs[i] / bsum) for i in others)
    for i in others:
        ks[i] = min(kmax, int(raw[i]))
    guard = 0
    while sum(ks) < ksum and guard < 10000:
        guard += 1
        cand = max((i for i in others if ks[i] < kmax),
                   key=lambda i: raw[i] - ks[i], default=None)
        if cand is None:
            break
        ks[cand] += 1
    while sum(ks) > ksum and guard < 10000:
        guard += 1
        cand = max((i for i in others if ks[i] > 0),
                   key=lambda i: ks[i] - raw[i], default=None)
        if cand is None:
            break
        ks[cand] -= 1

    frames = [offset + k * base for k in ks]
    durations = [round(f / float(fps), decimals) for f in frames]
    spread = max(durations) / min(durations) if min(durations) > 0 else 1.0
    info = {"engine": ename, "registered": True, "fps": fps, "shots": n,
            "total_frames": sum(frames), "target_frames": round(target),
            "video_seconds": round(sum(durations), decimals),
            "audio_seconds": round(au, decimals),
            "margin": round(au - sum(durations), decimals),
            "spread": round(spread, 3), "min_ratio": min_ratio,
            "audio_tolerance": tol, "decimals": decimals}
    return durations, frames, info


LYRIC_UNIT_GAP = 0.8          # 相邻歌词句间隙 <= 该值且合并后不超单镜上限，则并入同一歌词单元
LYRIC_COVER_TOL = 0.36        # 镜窗对歌词真实发声窗的覆盖容差（秒，H3 网格步长 17/24≈0.708s，容差取半格）


def plan_scene(engine, scene_groups, lyric_lines, audio_seconds, span=SPAN_DEFAULT, decimals=DECIMALS):
    """三步设计的第③步（程序即规则）：按「歌词时间轴真实发声窗 → 意境场景组 → 分镜」产出全片骨架。

    三步顺序（前两步由创作层完成，本函数固化第③步的可程序判定部分）：
      ① 创作层按歌词意境把歌词行分成若干场景组（scene_groups，程序不自造意境；
         创意方案包/派单卡仅是供料，场景划分与镜长由本管线自主消化）；
      ② 程序量出每组在音频里的时间窗（相邻场景边界取「上组末句end / 下组首句start」中点，
         首组从 0、末组到 audio_seconds）——覆盖全曲、不丢前奏/间奏/尾奏；
      ③ 在每组窗口内，按 lyric_lines 真实发声窗聚合成「歌词单元」（间隙小且合并后
         <= 单镜上限的相邻句并入同单元，绝不切断任何一句），空白段单独拆空镜单元；
         用动态规划在全片合法帧网格（H3:17k+5）上求最优逐镜帧组合：
         硬约束＝每句歌词完整落在所属镜窗内、不跨场景组、同场景连续镜数 <= span、
         单镜 <= 引擎上限、全片合计帧贴近音频；软目标＝镜窗贴合歌词真实起止（非均分）。

    输入：
      engine         生成引擎名
      scene_groups   [{"name":场景名, "lyrics":[歌词行下标列表(1-based)]}, ...]，按时间顺序
      lyric_lines    歌词行 [{start,end,text}, ...]
      audio_seconds  音频总长
      span           同场景最多连续镜头数（默认取 relay_plan.RELAY_RUN_LIMIT）
    返回 (shots, info)；若给定分组在约束下无解，抛 RuntimeError 要求创作层按歌词时间轴重分场景组。
    """
    c, ename = _cfg(engine)
    fps = c["fps"] if c else 24
    base = c["base"] if c else 17
    offset = c["offset"] if c else 5
    maxf = int((c["max_seconds"] if c else 10.0) * fps)
    legal = grid_frames(engine, maxf) or [offset + k * base for k in range(14)
                                          if offset + k * base <= maxf]
    span = max(1, int(span))

    def _line(i):
        return lyric_lines[i - 1]

    # ② 场景边界：相邻取中点，覆盖全曲；空镜场景（如前奏/尾奏）可显式给 window=[起,止]
    bounds = [0.0]
    for i in range(len(scene_groups) - 1):
        cur, nxt = scene_groups[i], scene_groups[i + 1]
        if cur.get("window"):
            bounds.append(round(float(cur["window"][1]), 3))
        elif nxt.get("window"):
            bounds.append(round(float(nxt["window"][0]), 3))
        else:
            pe = float(_line(cur["lyrics"][-1])["end"])
            ns = float(_line(nxt["lyrics"][0])["start"])
            bounds.append(round((pe + ns) / 2.0, 3))
    bounds.append(float(audio_seconds))

    # ③-1 组内按真实发声窗聚合歌词单元（绝不切断歌词句）
    units = []

    def _blank_units(a, b, gi, name):
        """大段空白（前奏/间奏/尾奏）拆成最少个空镜目标窗；短间隙由相邻歌词镜窗吸收。

        空镜自身按递减权重拆，避免等分；短间隙不单独成镜，否则会挤占同场景镜数且拉长空镜。
        """
        if b - a <= 4.0:
            return
        cap_sec = maxf / float(fps) - 0.1
        k = max(1, int(-(-(b - a) // cap_sec)))
        ws = [1.0 + 0.15 * (k - j) for j in range(k)]
        sw = sum(ws)
        cur = a
        for j, w in enumerate(ws):
            nxt = b if j == k - 1 else a + (b - a) * w / sw
            units.append({"group": gi, "name": name, "start": cur, "end": nxt,
                          "lyric_ids": [], "blank": True})
            cur = nxt

    for gi, sg in enumerate(scene_groups):
        ids = list(sg.get("lyrics") or [])
        a, b = bounds[gi], bounds[gi + 1]
        name = sg.get("name", "")
        if not ids:                       # 纯空镜场景（前奏/间奏/尾奏）
            _blank_units(a, b, gi, name)
            continue
        _blank_units(a, float(_line(ids[0])["start"]), gi, name)
        cur = None
        for idx in ids:
            l = _line(idx)
            st, en = float(l["start"]), float(l["end"])
            if (cur is not None and st - cur["end"] <= LYRIC_UNIT_GAP
                    and en - cur["start"] <= maxf / float(fps) - 0.2):
                cur["end"] = en
                cur["lyric_ids"].append(idx)
            else:
                if cur:
                    units.append(cur)
                cur = {"group": gi, "name": name, "start": st, "end": en,
                       "lyric_ids": [idx], "blank": False}
        if cur:
            units.append(cur)
        _blank_units(float(_line(ids[-1])["end"]), b, gi, name)

    # 单元顺序必须与时间顺序一致，否则场景组划分与歌词时间轴错位
    for i in range(1, len(units)):
        if units[i]["start"] < units[i - 1]["start"] - 1e-6:
            raise RuntimeError("场景组划分与歌词时间轴顺序冲突（组 %s 早于组 %s）——按歌词时间轴重排场景组"
                               % (units[i]["name"], units[i - 1]["name"]))

    # 目标窗：相邻单元切点取「上单元 end / 下单元 start」中点
    targets = []
    for i, u in enumerate(units):
        ta = u["start"] if i == 0 else (units[i - 1]["end"] + u["start"]) / 2.0
        tb = u["end"] if i == len(units) - 1 else (u["end"] + units[i + 1]["start"]) / 2.0
        targets.append((ta, tb))

    # ③-2 全片 DP：状态 (累积帧, 同场景连续镜数) -> (代价, 路径)
    total_frames = int(round(float(audio_seconds) * fps))
    states = {(0, 0): (0.0, ())}
    for i, u in enumerate(units):
        ta, tb = targets[i]
        nxt = {}
        for (fr, run), (cost, path) in states.items():
            a = fr / float(fps)
            for f in legal:
                nr = run + 1 if (path and units[path[-1][3]]["group"] == u["group"]) else 1
                if nr > span:
                    continue
                end = (fr + f) / float(fps)
                if not u["blank"] and (a > u["start"] + LYRIC_COVER_TOL
                                       or end < u["end"] - LYRIC_COVER_TOL):
                    continue
                if fr + f > total_frames:
                    continue
                c2 = cost + (a - ta) ** 2 + (end - tb) ** 2
                if path and path[-1][1] == f:   # 相邻同长微罚：避免空镜/连续镜落进同一档
                    c2 += 0.08
                key = (fr + f, nr)
                if key not in nxt or c2 < nxt[key][0]:
                    nxt[key] = (c2, path + ((fr, f, nr, i),))
        states = nxt
        if not states:
            raise RuntimeError("按歌词时间轴无可行分镜：单元 %d（%s %.2f-%.2fs，%s）——"
                               "须按歌词重分场景组或放宽同场景镜数（当前 span=%d）"
                               % (i + 1, u["name"], u["start"], u["end"],
                                  "歌词 " + ",".join(map(str, u["lyric_ids"])) if u["lyric_ids"] else "空镜", span))

    best = None
    for (fr, run), (cost, path) in states.items():
        score = cost + 1000.0 * ((fr - total_frames) / float(fps)) ** 2
        if best is None or score < best[0]:
            best = (score, path)
    _, path = best

    # 展开为逐镜骨架：歌词严格按所属单元归镜（完整归镜，不按中点事后回填）
    shots, cur = [], 0.0
    scene_counts = {}
    for k, (sf, f, nr, ui) in enumerate(path, 1):
        u = units[ui]
        a, b = round(cur, decimals), round((sf + f) / float(fps), decimals)
        dur = round(b - a, decimals)
        gi = u["group"]
        scene_counts[gi] = scene_counts.get(gi, 0) + 1
        shots.append({"scene": u["name"], "scene_index": gi + 1,
                      "shot_in_scene": scene_counts[gi], "start": a, "end": b,
                      "duration": dur, "frames": int(f),
                      "lyric_ids": list(u["lyric_ids"]),
                      "lyrics": [str(_line(x).get("text") or "") for x in u["lyric_ids"]],
                      "scene_boundary": [round(bounds[gi], decimals),
                                         round(bounds[gi + 1], decimals)]})
        cur = b
    info = {"engine": ename, "grid": "%d*k+%d" % (base, offset), "fps": fps,
            "algorithm": "lyric_window_dp", "lyric_unit_gap": LYRIC_UNIT_GAP,
            "total_frames": int(round(cur * fps)), "audio_frames": total_frames,
            "deviation_sec": round(cur - float(audio_seconds), decimals),
            "scenes": len(set(x["scene_index"] for x in shots)), "shots": len(shots),
            "span": span, "audio_seconds": round(float(audio_seconds), decimals)}
    return shots, info


def validate(engine, durations, audio_seconds, grid_tol=None, audio_tol=None):
    """逐镜网格对齐（严格） + 全片合计与音频的偏差 <= AUDIO_TOL。返回 (ok, errs, info)。"""
    c, ename = _cfg(engine)
    grid_tol = GRID_TOL if grid_tol is None else float(grid_tol)
    audio_tol = AUDIO_TOL if audio_tol is None else float(audio_tol)
    errs, info = [], {}
    if not c:
        return True, [], {"engine": engine or "", "registered": False,
                          "note": "引擎未登记，跳过帧网格判定"}
    ds = [float(x) for x in durations]
    fps = c["fps"]
    bad_shots = []
    for i, d in enumerate(ds, 1):
        if not is_grid_seconds(ename, d, grid_tol):
            f = round(d * fps)
            up = align_seconds(ename, d)
            bad_shots.append("镜%d %.5fs（%d帧，非 17k+5；应取 %.5fs）" % (i, d, f, up))
        if d > c["max_seconds"] + grid_tol:
            bad_shots.append("镜%d %.5fs 超过引擎单镜上限 %.1fs" % (i, d, c["max_seconds"]))
    if bad_shots:
        errs.append("分镜时长未按 %s 的 17k+5 网格对齐：" % ename + "；".join(bad_shots))
    total = sum(ds)
    au = float(audio_seconds)
    info.update({"engine": ename, "registered": True, "fps": fps,
                 "shots": len(ds), "video_seconds": round(total, DECIMALS),
                 "audio_seconds": round(au, DECIMALS), "margin": round(au - total, DECIMALS),
                 "audio_tolerance": audio_tol})
    if au > 0 and abs(total - au) > audio_tol:
        errs.append("分镜合计 %.5fs 与音频 %.5fs 偏差 %.5fs 超过允许 %.2fs——"
                    "须重设各镜时长" % (total, au, abs(total - au), audio_tol))
    return (not errs), errs, info


CONTRACT = {
    "程序": "engine_duration.py",
    "职责": "分镜时长的生成引擎对齐规则（plan_scene 三步规划 + validate 门禁），唯一算法真相源",
    "引擎注册": SUPPORTED_ENGINES,
    "常数": {"decimals": DECIMALS, "grid_tol": GRID_TOL,
             "audio_tol": AUDIO_TOL, "min_ratio": MIN_RATIO},
    "判据": ["每镜秒数换算帧后满足 帧=base*k+offset（H3: 17k+5 @24fps）",
             "单镜秒数 <= 引擎 max_seconds", "合计与音频偏差 <= 1s",
             "同场景连续镜头 <= span（默认取 relay_plan.RELAY_RUN_LIMIT）",
             "一句歌词完整归一个镜（不切断、不跨镜重复）",
             "时长由歌词意境场景组的真实音频窗口决定，不做平均分段",
             "秒数保留五位小数"],
    "三步设计顺序": ["①创作层按歌词意境把歌词行分成场景组（创意层仅作供料，程序不自造意境）",
                 "②程序按 lyric_lines 真实发声窗聚合歌词单元、量出每组时间窗（相邻取中点，覆盖全曲）",
                 "③DP 在全片合法帧网格上求逐镜时长：每句歌词完整归唯一镜、不跨组、同场景<=span镜、全片<=音频"],
    "接口": ["normalize_engine", "grid_frames", "align_frames", "align_seconds",
             "is_grid_seconds", "design", "plan_scene", "validate"],
    "退出码": {"0": "通过/成功", "1": "校验未过", "2": "参数错误"},
}


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    if not a or a[0] == "--contract":
        print(json.dumps(CONTRACT, ensure_ascii=False, indent=2))
        return 0
    if a[0] == "--list":
        print(json.dumps(SUPPORTED_ENGINES, ensure_ascii=False, indent=2))
        return 0
    if a[0] == "--align" and len(a) >= 3:
        print(("%." + str(DECIMALS) + "f") % align_seconds(a[1], float(a[2])))
        return 0
    if a[0] == "--design" and len(a) >= 4:
        durations, frames, info = design(a[1], [float(x) for x in a[3:]], float(a[2]))
        print(json.dumps({"durations": durations, "frames": frames, "info": info},
                         ensure_ascii=False, indent=2))
        return 0
    if a[0] == "--check" and len(a) >= 3:
        ok, errs, info = validate(a[1], [float(x) for x in a[3:]], float(a[2]))
        print(json.dumps({"ok": ok, "errors": errs, "info": info}, ensure_ascii=False, indent=2))
        return 0 if ok else 1
    if a[0] == "--plan" and len(a) >= 3:
        # --plan <引擎> <歌词时间轴.json> <场景组定义.json>
        tl = json.load(open(a[2], encoding="utf-8"))
        sg = json.load(open(a[3], encoding="utf-8"))
        groups = sg["scene_groups"] if isinstance(sg, dict) else sg
        shots, info = plan_scene(a[1], groups, tl.get("lyric_lines") or [],
                                 tl.get("duration_sec") or 0, span=int(sg.get("span", SPAN_DEFAULT))
                                 if isinstance(sg, dict) else SPAN_DEFAULT)
        print(json.dumps({"shots": shots, "info": info}, ensure_ascii=False, indent=2))
        return 0
    print(json.dumps(CONTRACT, ensure_ascii=False, indent=2))
    return 2


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
