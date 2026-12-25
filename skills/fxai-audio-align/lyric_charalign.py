# -*- coding: utf-8 -*-
"""按字校准（MV 版）：三版 whisper 逐字时间戳各校一次 → 逐行投票 → 出时间轴。

为什么单独一个模块（2026-12-12 用户定）：
  字幕校准的唯一算法在 `fxai-lyric-subtitle`（`align_chars_monotonic`：全局单调编辑
  逐字对齐）。MV 管线原先自己写了一套「行→短语→按字数切窗」的对句对齐，唱段里
  whisper 只认到半句（「一颗」），切窗就把一句压成 1.5 秒、下一句提前 5 秒上屏
  （实测 58s 提前收字、1:07 与 1:05 提前出现）。**这里直接复用同一个按字实现**，
  统一调用这一份实现，各管线不另写算法。

三版校准 = 同一音频硬切 9/11/13s 各跑一版 whisper（切点不同、边界效应不同），
每版独立按字对齐，再逐行投票：命中字比例最高的一版胜出；并列取起始时间中位数。
整行没有锚点的行按前后已定行线性插值，绝不硬给错时间。

用法：
  python lyric_charalign.py --song-dir <项目目录>            # 只算并打印
  python lyric_charalign.py --song-dir <项目目录> --apply    # 回写 歌词时间轴.json + 字幕
"""

import os

# === 文件索引适配器：读写统一走 文件索引.json 映射（一次接线，改名只动字典）===
import importlib.util as _fi_util

def _fi_load():
    import os as _os
    d = _os.path.dirname(_os.path.abspath(__file__))
    for _ in range(6):
        c = _os.path.join(d, "fxai-standard", "scripts", "file_index.py")
        if _os.path.isfile(c):
            s = _fi_util.spec_from_file_location("file_index", c)
            m = _fi_util.module_from_spec(s); s.loader.exec_module(m)
            return m
        d = _os.path.dirname(d)
    raise RuntimeError("未找到 file_index.py")
fi = _fi_load()
# === /文件索引适配器 ===

import re
import sys
import json
import statistics
import difflib

_HERE = os.path.dirname(os.path.abspath(__file__))
_SUB_SCRIPTS = os.path.normpath(os.path.join(_HERE, "../fxai-lyric-subtitle/scripts"))
if _SUB_SCRIPTS not in sys.path:
    sys.path.insert(0, _SUB_SCRIPTS)
import gen_lyric_subtitle as _gls          # 按字对齐唯一实现
import subtitle_gate as _gate              # 幻觉词表 / 歌词行 / 核定

PASS_FILES = ("_transcript_s1.md", "_transcript_s2.md", "_transcript_s3.md")
LEGACY_PASS_FILES = ("_transcript_s1.txt", "_transcript_s2.txt", "_transcript_s3.txt",
                     "_transcript_9s.txt", "_transcript_11s.txt", "_transcript_13s.txt")


# ===========================================================================
# 输入
# ===========================================================================
def parse_transcript(path):
    out = []
    try:
        with open(path, encoding="utf-8") as f:
            for ln in f:
                m = re.match(r"\[([\d.]+)\s*->\s*([\d.]+)\]\s*(.*)", ln.strip())
                if m:
                    out.append((float(m.group(1)), float(m.group(2)), m.group(3).strip()))
    except Exception:
        pass
    return out


def load_passes(song_dir, files=None):
    """→ {文件名: [(start,end,text)]}；缺的版本自动跳过（旧「按秒硬切」结果仍可复用）。"""
    out = {}
    for fn in (files or PASS_FILES) + (LEGACY_PASS_FILES if files is None else ()):
        p = os.path.join(song_dir, fn)
        if os.path.isfile(p):
            w = parse_transcript(p)
            if w:
                out[fn] = w
    if not out:
        for fn in ("_transcript.md", "_transcript.txt"):
            p = os.path.join(song_dir, fn)
            w = parse_transcript(p) if os.path.isfile(p) else []
            if w:
                out[fn] = w
                break
    return out


def lyrics_of(song_dir):
    try:
        with open(fi.path(song_dir, "歌曲.md"), encoding="utf-8") as f:
            md = f.read()
    except Exception:
        return ""
    m = re.search(r"^##\s*歌词\s*$", md, re.M)
    return md[m.end():].strip() if m else ""


# ===========================================================================
# 一版：逐字流 → 全局单调按字对齐 → 每行时间
# ===========================================================================
def char_stream(words):
    """[(start,end,text)] → [(ch, start, end)]，字按词内线性分配时间。"""
    out = []
    for a, b, t in words:
        norm = _gls.norm_for_match(t)
        if not norm:
            continue
        n = len(norm)
        if b < a:
            b = a
        for i, ch in enumerate(norm):
            out.append((ch, a + (b - a) * i / n, a + (b - a) * (i + 1) / n))
    return out


def _line_spans(lines, mapping, stream):
    """mapping → 每行 (start, end, 命中字比例, 命中文本)。无锚点行给 None。"""
    bounds, cum = [0], 0
    for ln in lines:
        cum += len(_gls.norm_for_match(ln))
        bounds.append(cum)
    out = []
    for i in range(len(lines)):
        a, b = bounds[i], bounds[i + 1]
        nch = max(1, b - a)
        norm_line = _gls.norm_for_match(lines[i])
        # ★ 只认**字相同**的命中：DP 的编辑对齐会给出「替换」映射（优优series →
        #   万般纷扰），旧口径把替换也算命中，幻觉段因此拿到 100% 锚点，真歌词被挤死。
        hits = [mapping[k] for k in range(a, b)
                if mapping[k] is not None and stream[mapping[k]][0] == norm_line[k - a]]
        if not hits:
            out.append(None)
            continue
        s, e = stream[hits[0]][1], stream[hits[-1]][2]
        rate = (e - s) / max(1, len(hits))
        lead = 0
        for k in range(a, b):
            if mapping[k] is None:
                lead += 1
            else:
                break
        trail = 0
        for k in range(b - 1, a - 1, -1):
            if mapping[k] is None:
                trail += 1
            else:
                break
        txt = "".join(stream[h][0] for h in hits)
        out.append((max(0.0, s - lead * rate), e + trail * rate,
                    len(hits) / nch, txt))
    return out


def align_pass(words, lines):
    """一版 → (quality, [每行 (start,end,ratio,text) 或 None])"""
    words, _ = _gate.strip_halluc_words(list(words))
    stream = char_stream(words)
    target = "".join(_gls.norm_for_match(l) for l in lines)
    mapping, quality = _gls.align_chars_monotonic(target, "".join(c for c, _, _ in stream))
    return quality, _line_spans(lines, mapping, stream)


def vote(passes, lines):
    """逐行投票：命中比例最高的一版胜出；并列取起始时间中位数。

    → [(start, end, ratio, whisper)]；整行无锚点的保持 None。
    """
    per_line = []
    for i in range(len(lines)):
        cands = []
        for fn, spans in passes.items():
            sp = spans[i] if i < len(spans) else None
            if sp:
                cands.append((fn,) + tuple(sp))
        if not cands:
            per_line.append(None)
            continue
        best = max(c[3] for c in cands)
        top = [c for c in cands if c[3] >= best - 0.02]
        s = statistics.median([c[1] for c in top])
        e = statistics.median([c[2] for c in top])
        per_line.append((s, e, best, top[0][4], len(top)))
    return per_line


def _sing_rate(per_line, lines, default=2.8):
    """从有锚点行反推全曲演唱速率（字/秒）：字数 / 实际时长，夹到合理区间。"""
    tot_c = tot_t = 0.0
    for sp, ln in zip(per_line, lines):
        if sp and sp[2] >= 0.6:
            n = len(_gls.norm_for_match(ln))
            tot_c += n
            tot_t += max(0.2, sp[1] - sp[0])
    if tot_t <= 0 or tot_c <= 0:
        return default
    return min(5.0, max(1.5, tot_c / tot_t))


def _fill_missing(spans, lines, duration=None, vocal_spans=None, rate=2.8):
    """无锚点行 → 按**纯人声能量段**分配（不猜死点、不整段拉长）。

    旧写法把无锚点行在 [上一句末, 下一句首] 里线性均分，遇到「演唱块 + 器乐间奏」
    的长缺口就把一句拉成 19 秒（实测 2:56 那句 175.6→195.0），看起来像歌词消失。
    现在：先看该缺口里 人声.wav 到底哪几段有人在唱，把行按字数顺序填进**有声段**；
    没有可用能量信息时才退化为「贴着上一句紧凑排」——演唱通常紧接上一句，
    器乐空隙留在块尾。
    """
    n = len(lines)
    i = 0
    while i < n:
        if spans[i] is not None:
            i += 1
            continue
        j = i
        while j < n and spans[j] is None:
            j += 1
        prev_end = spans[i - 1][1] if i > 0 and spans[i - 1] else 0.0
        next_start = spans[j][0] if j < n and spans[j] else (
            float(duration) if duration else prev_end + 60.0)
        block = list(range(i, j))
        chars = [max(1, len(_gls.norm_for_match(lines[k]))) for k in block]
        W = float(sum(chars)) or 1.0
        need_total = W / max(0.5, rate)

        act = [(max(a, prev_end), min(b, next_start)) for a, b in (vocal_spans or [])]
        act = [x for x in act if x[1] - x[0] >= 0.3]
        act_total = sum(b - a for a, b in act)

        if act and act_total >= need_total * 0.6:
            # 按字数把行顺序填进有声段（跨段顺延），每行时长随字数
            k, cur_span = 0, 0
            cursor = act[0][0]
            for idx, k_line in enumerate(block):
                dur = max(0.3, chars[idx] / max(0.5, rate))
                while cur_span < len(act) and cursor + dur > act[cur_span][1]:
                    if cursor >= act[cur_span][1] - 0.15:
                        cur_span += 1
                        if cur_span < len(act):
                            cursor = act[cur_span][0]
                    else:
                        break
                if cur_span >= len(act):
                    cursor = min(next_start - dur, cursor)
                spans[k_line] = (cursor, cursor + dur, 0.0, "", 0)
                cursor += dur
        else:
            start = prev_end + 0.05
            if start + need_total > next_start - 0.05:
                start = max(prev_end, next_start - need_total - 0.05)
            cur = start
            for idx, k_line in enumerate(block):
                dur = max(0.3, chars[idx] / max(0.5, rate))
                if cur + dur > next_start - 0.02:
                    dur = max(0.2, (next_start - 0.02) - cur)
                spans[k_line] = (cur, cur + dur, 0.0, "", 0)
                cur += dur
        i = j
    return spans


def vocal_spans_of(song_dir):
    """纯人声（去噪）能量段：给无锚点行分配用，判定「这段到底有没有人在唱」。"""
    wav = os.path.join(song_dir or "", "人声.wav")
    if not song_dir or not os.path.isfile(wav):
        return None
    try:
        import lyrics_align as _la
        r = _la.estimate_vocal_activity(wav)
        return (r or {}).get("vocal_spans")
    except Exception as e:
        print("[charalign] 人声能量检测不可用（%s），无锚点行按紧凑排布" % e)
        return None


def _clamp_gaps(spans, words, max_gap=1.2, min_len=0.6):
    """一行不得跨越 >max_gap 的无词间隙：唱到那里就断了，后面是间奏或幻觉。

    实测 2026-12-12：前路漫漫自有光点 真唱到 88.39s，之后 9 秒无人声，尾随幻觉
    「明镜及点点」把「点」顶到 100.25 → 一行挂屏 15.41s（门禁 line_max=10.5 会 FAIL）。
    按词间隙截断即回到 88.4。
    """
    if not words:
        return spans
    out = []
    for (s, e, r, t, v) in spans:
        prev = s
        for (a, b, _txt) in words:
            if b <= s:
                continue
            if a >= e:
                break
            if a - prev > max_gap and a > s + min_len:
                e = min(e, round(prev + 0.4, 2))
                break
            prev = max(prev, b)
        out.append((s, e, r, t, v))
    return out


def _extend_heads(spans, words, lines):
    """句首没命中时把起点前移到紧邻的未认领词（真唱从那里起，别晚 1 秒上屏）。

    实测：2:57 那行只认出「心看遍人间」（以悲悯被吞），起点落在 180.37，
    真唱 179.35（一 辈 母 心 看…）；前移后与后两句连成一片。
    只在「命中字数 < 歌词字数」时前移，且不越过上一行结尾。
    """
    if not words:
        return spans
    out = []
    for i, (s, e, r, t, v) in enumerate(spans):
        prev_end = out[-1][1] if out else 0.0
        need = len(_gls.norm_for_match(lines[i])) if i < len(lines) else 0
        got = len(_gls.norm_for_match(t or ""))
        if need and got < need:
            # 只补「少掉的那几个字」对应的时长，绝不越过它去吞上一句
            limit = max(1.0, (need - got) * 0.7)
            cands = [w for w in words
                     if max(prev_end + 0.15, s - limit) <= w[0] < s - 0.05]
            if cands and s - cands[-1][1] <= 0.6:
                ns = max(prev_end + 0.05, cands[0][0])
                if ns < s:
                    s = round(ns, 2)
        out.append((s, e, r, t, v))
    return out


def _balance_durations(spans, lines, duration=None, gap=0.06):
    """按**同词句已唱时长**校正异常行：同一句歌词在一首歌里会反复出现，
    前面唱了多少秒，后面就该是多少秒（歌词是现成的，识别只提供时间）。

    判据（只在证据弱的行上动，命中比例 ≥0.95 视为可信、不改）：
      · 偏短：cur < 基准 ×0.65 → 延到基准时长（不越过下一行起点）
      · 偏长：cur > 基准 ×1.60 → 收到基准 ×1.15（不切掉别人）
    基准取「同一句歌词其他次出现的中位时长」；只出现一次的句子用
    「全曲每字秒数中位数 × 字数」推断。实测 2026-12-12：#27「以悲悯心看遍人间」
    只认出后半句、被压成 380ms，同句在 165/203 秒处都有 3.0–4.5 秒。
    """
    import statistics
    n = len(spans)
    if not n:
        return spans
    norm = [_gls.norm_for_match(l) for l in lines]
    durs = [max(0.0, e - s) for s, e, _r, _t, _v in spans]
    same = {}
    for i in range(n):
        if spans[i][2] >= 0.6 and durs[i] > 0:
            same.setdefault(norm[i], []).append(durs[i])
    med_same = {t: statistics.median(v) for t, v in same.items() if len(v) >= 2}
    per_c = [durs[i] / max(1, len(norm[i])) for i in range(n)
             if spans[i][2] >= 0.8 and durs[i] > 0]
    med_c = statistics.median(per_c) if per_c else 0.42

    out = []
    for i, (s, e, r, t, v) in enumerate(spans):
        want = med_same.get(norm[i]) or med_c * max(1, len(norm[i]))
        cur = e - s
        if want and cur > 0 and r < 0.95:
            nxt = spans[i + 1][0] if i + 1 < n else (duration or e)
            room = nxt - gap - s
            if cur < want * 0.65 and room > cur + 0.15:
                e = round(min(s + want, nxt - gap), 2)
            elif cur > want * 1.60:
                e = round(max(s + want * 1.15, s + 0.6), 2)
        out.append((s, e, r, t, v))
    return out


def _clean_words(words):
    ws, _ = _gate.strip_halluc_words(list(words or []))
    out = []
    for a, b, t in ws:
        a, b = float(a), float(b)
        t = str(t or "").strip()
        if t and b > a:
            out.append((a, b, t))
    return sorted(out, key=lambda x: x[0])


def _cluster_word_phrases(passes, gap=0.6):
    raw = []
    for words in (passes or {}).values():
        cur = None
        for a, b, t in _clean_words(words):
            if cur is not None and a - cur[1] <= gap:
                cur = (cur[0], b, cur[2] + t)
            else:
                if cur is not None:
                    raw.append(cur)
                cur = (a, b, t)
        if cur is not None:
            raw.append(cur)
    raw.sort(key=lambda x: (x[0], x[1]))
    out = []
    for a, b, t in raw:
        if out and a <= out[-1][1] + 0.2:
            pa, pb, pt = out[-1]
            na, nb = _gls.norm_for_match(t), _gls.norm_for_match(pt)
            sim = difflib.SequenceMatcher(None, na, nb, autojunk=False).ratio() if na and nb else 0.0
            if sim >= 0.55:
                out[-1] = (min(pa, a), max(pb, b), pt if len(pt) >= len(t) else t)
                continue
        out.append((a, b, t))
    return out


def _best_fragment(anchor, witness):
    w = _gls.norm_for_match(witness or "")
    if len(w) < 2:
        return "", 0.0
    anchor = anchor or ""
    best = ("", 0.0)
    for i in range(len(anchor)):
        for j in range(i + 2, len(anchor) + 1):
            frag = anchor[i:j]
            nfrag = _gls.norm_for_match(frag)
            if len(nfrag) < 2:
                continue
            score = difflib.SequenceMatcher(None, nfrag, w, autojunk=False).ratio()
            if score > best[1]:
                best = (frag, score)
    return best


def _span_covered(a, b, rows):
    for it in rows:
        if min(b, float(it["end"])) - max(a, float(it["start"])) > 0.1:
            return True
    return False


def _insert_sung_repeats(items, passes, duration=None, min_sec=0.7):
    rows = sorted(items, key=lambda x: float(x["start"]))
    phrases = _cluster_word_phrases(passes)
    added = []
    for k, it in enumerate(rows):
        if k + 1 >= len(rows):
            continue
        ae = float(it["end"])
        nxt = float(rows[k + 1]["start"])
        if nxt - ae < min_sec * 2 + 0.1:
            continue
        best = None
        for a, b, t in phrases:
            if b <= ae + 0.05 or a >= nxt - 0.05 or b - a < min_sec:
                continue
            if _span_covered(a, b, rows):
                continue
            frag, score = _best_fragment(it.get("lyric", ""), t)
            if score < 0.82:
                continue
            s, e = max(ae + 0.05, a), min(nxt - 0.05, b)
            if e - s < min_sec:
                continue
            if any(_gls.norm_for_match(x.get("lyric", "")) == _gls.norm_for_match(frag)
                   and abs(float(x["start"]) - s) < 0.6 for x in rows + added):
                continue
            if best is None or score > best[0]:
                best = (score, s, e, frag, t, it.get("section", ""))
        if best:
            _score, s, e, frag, t, sec = best
            added.append({
                "index": 0,
                "start": round(s, 2),
                "end": round(e, 2),
                "lyric": frag,
                "whisper": t[:24],
                "section": sec,
                "_ratio": 0.9,
                "_votes": 1,
                "_src": "repeat",
            })
    if not added:
        return rows, 0
    out = sorted(rows + added, key=lambda x: float(x["start"]))
    for i, row in enumerate(out, 1):
        row["index"] = i
    return out, len(added)


def _word_runs(passes, lo, hi, before=False, run_gap=0.35):
    raw = []
    for words in (passes or {}).values():
        raw += _clean_words(words)
    raw.sort(key=lambda x: x[0])
    runs = []
    for a, b, t in raw:
        if before:
            if b > hi or a < lo:
                continue
        else:
            if a < lo or b > hi:
                continue
        if runs and a - runs[-1][1] <= run_gap:
            runs[-1] = (runs[-1][0], max(runs[-1][1], b), runs[-1][2] + t)
        else:
            runs.append((a, b, t))
    return runs


def _split_long_repeats(items, passes, duration=None):
    rows = sorted(items, key=lambda x: float(x["start"]))
    rates = []
    for it in rows:
        if float(it.get("_ratio") or 0) < 0.6:
            continue
        n = len(_gls.norm_for_match(it.get("lyric", "")))
        d = float(it["end"]) - float(it["start"])
        if n and d > 0:
            rates.append(d / n)
    sec_per_char = statistics.median(rates) if rates else 0.42
    added = []
    for k, it in enumerate(rows):
        if k + 1 >= len(rows) or "repeat" in str(it.get("_src") or ""):
            continue
        s, e = float(it["start"]), float(it["end"])
        n = len(_gls.norm_for_match(it.get("lyric", "")))
        expect = max(0.8, n * sec_per_char)
        if e - s < expect * 1.35:
            continue
        best = None
        for a, b, t in _word_runs(passes, s + expect * 0.8, e):
            if b - a < 0.6 or a - s < expect * 0.6:
                continue
            frag, score = _best_fragment(it.get("lyric", ""), t)
            if score < 0.82:
                continue
            cut = round(max(s + 0.6, a - 0.05), 2)
            if cut - s < 0.6:
                continue
            if best is None or score > best[0]:
                best = (score, cut, a, b, frag, t, it.get("section", ""))
        if best:
            _score, cut, a, b, frag, t, sec = best
            if b - cut < 0.6:
                continue
            it["end"] = cut
            added.append({
                "index": 0,
                "start": round(a, 2),
                "end": round(b, 2),
                "lyric": frag,
                "whisper": t[:24],
                "section": sec,
                "_ratio": 0.9,
                "_votes": 1,
                "_src": "repeat+split",
            })
    if not added:
        return rows, 0
    out = sorted(rows + added, key=lambda x: float(x["start"]))
    for i, row in enumerate(out, 1):
        row["index"] = i
    return out, len(added)


def _extend_heads_by_vocal(items, vocal_spans, duration=None, passes=None, max_head=2.2):
    rows = sorted(items, key=lambda x: float(x["start"]))
    for i, it in enumerate(rows):
        if "repeat" in str(it.get("_src") or ""):
            continue
        s = float(it["start"])
        prev_end = float(rows[i - 1]["end"]) if i > 0 else 0.0
        ns = None
        runs = _word_runs(passes, prev_end - 0.05, s - 0.05, before=True)
        scored = []
        for a, _b, t in runs:
            _frag, score = _best_fragment(it.get("lyric", ""), t)
            if s - a <= max_head and score >= 0.5:
                scored.append((a, score))
        if scored:
            ns = max(scored, key=lambda x: (x[0], x[1]))[0]
        else:
            cands = [(float(a), float(b)) for a, b in (vocal_spans or [])
                     if float(a) <= s - 0.1 and float(b) > s + 0.1
                     and float(a) >= prev_end - 0.05]
            if cands:
                a = max(cands, key=lambda x: x[0])[0]
                if s - a <= max_head:
                    ns = a
        if ns is not None:
            ns = max(prev_end + 0.05, ns)
            if ns < s:
                it["start"] = round(ns, 2)
                it["_src"] = ((it.get("_src") or "") + "+vhead")[:24]
    return rows


def _extend_tails_by_vocal(items, vocal_spans, duration=None, passes=None,
                           tail_gap=3.5, tail_total=4.0):
    rows = sorted(items, key=lambda x: float(x["start"]))
    for i, it in enumerate(rows):
        e0 = float(it["end"])
        limit = float(rows[i + 1]["start"]) - 0.05 if i + 1 < len(rows) else (
            float(duration) if duration else e0 + tail_total)
        cur = e0
        runs = _word_runs(passes, e0 - 0.05, min(limit, e0 + tail_gap))
        scored = []
        for _a, b, t in runs:
            _frag, score = _best_fragment(it.get("lyric", ""), t)
            if b > cur + 0.05 and score >= 0.5:
                scored.append((b, score))
        if scored:
            cur = max(scored, key=lambda x: (x[0], x[1]))[0]
        elif i + 1 >= len(rows):
            while True:
                cands = [(float(a), float(b)) for a, b in (vocal_spans or [])
                         if float(b) > cur + 0.05
                         and float(a) <= cur + tail_gap
                         and float(b) <= limit + 1e-6]
                if not cands:
                    break
                b = max(cands, key=lambda x: x[1])[1]
                if b - e0 > tail_total + 1e-6:
                    break
                cur = b
        if cur > e0 + 0.05:
            it["end"] = round(min(cur, limit), 2)
            it["_src"] = ((it.get("_src") or "") + "+vtail")[:24]
    return rows


def align(lyrics_text, passes, duration=None, vocal_spans=None):
    """多版 → items（逐行，按歌词原序）。返回 (items, report)。"""
    struct = _gate.lyric_lines(lyrics_text)
    lines = [l for l, _ in struct]
    sections = [s for _, s in struct]
    if not lines or not passes:
        return [], {"error": "歌词或识别版本为空"}

    results, qualities = {}, {}
    for fn, words in passes.items():
        q, spans = align_pass(words, lines)
        results[fn] = spans
        qualities[fn] = q
    voted = vote(results, lines)
    # ★ 弱锚点且时长塞不下的行 → 退回「无锚点」，交给人声能量分配；
    #   否则一行 8 字只给 0.26 秒，等于没显示（2:38 之后整段就是这么没的）。
    for i, v in enumerate(voted):
        if not v:
            continue
        nch = len(_gls.norm_for_match(lines[i]))
        need = max(0.6, nch * 0.16)
        if v[2] < 0.5 and (v[1] - v[0]) < need:
            voted[i] = None
    rate = _sing_rate(voted, lines)
    voted = _fill_missing(voted, lines, duration=duration,
                          vocal_spans=vocal_spans, rate=rate)
    voted = _snap_backward(voted, [None if not v else v[2] for v in voted], lines, rate)
    allw = sorted({w for ws in passes.values() for w in ws})
    voted = _clamp_gaps(voted, allw)
    voted = _extend_heads(voted, allw, lines)
    voted = _enforce(voted, lines, duration)
    voted = _balance_durations(voted, lines, duration)
    voted = _cascade_min(voted, lines, duration)

    items = []
    for i, (s, e, ratio, wh, npass) in enumerate(voted):
        items.append({"index": i + 1, "start": round(s, 2), "end": round(e, 2),
                      "lyric": lines[i], "whisper": wh[:24], "section": sections[i],
                      "_ratio": round(ratio, 3), "_votes": npass})

    items, nsplit = _split_long_repeats(items, passes, duration=duration)
    items, nrep = _insert_sung_repeats(items, passes, duration=duration)
    nrep += nsplit
    if vocal_spans:
        items = _extend_heads_by_vocal(items, vocal_spans, duration=duration, passes=passes)
        items = _extend_tails_by_vocal(items, vocal_spans, duration=duration, passes=passes)
    items = sorted(items, key=lambda x: (float(x["start"]), x["index"]))
    for i, it in enumerate(items, 1):
        it["index"] = i

    rep = {
        "passes": {fn: round(q, 4) for fn, q in qualities.items()},
        "lines": len(items),
        "source_lines": len(lines),
        "repeats": nrep,
        "anchored": sum(1 for it in items if float(it.get("_ratio") or 0) > 0),
        "interpolated": [it["index"] for it in items if float(it.get("_ratio") or 0) <= 0],
        "weak": [it["index"] for it in items
                 if 0 < float(it.get("_ratio") or 0) < 0.5],
        "max_votes": max((v[4] for v in voted), default=0),
    }
    return items, rep


def _enforce(spans, lines, duration=None, min_sec=0.6, per_char=0.16, gap=0.04):
    """单调不重叠 + 可读下限（与 lyrics_align._enforce_min_sec 同口径）。

    ★ 不排序：spans 下标=歌词行号，排序会把行序打乱（曾出现 #27/#28 互换）。
    """
    for i in range(len(spans) - 1):
        s, e, r, t, v = spans[i]
        ns = spans[i + 1][0]
        if e > ns - gap:
            spans[i] = (s, max(s + 0.12, ns - gap), r, t, v)
    out = []
    for i, (s, e, r, t, v) in enumerate(spans):
        nch = len(_gls.norm_for_match(lines[i])) if i < len(lines) else 0
        need = max(min_sec, nch * per_char) if nch else min_sec
        if e - s < need:
            nxt = spans[i + 1][0] if i + 1 < len(spans) else (
                duration if duration else e + need)
            if nxt - gap > s:
                e = min(max(e, s + need), nxt - gap)
        if duration:
            e = min(e, duration)
        out.append((s, e, r, t, v))
    return out


# ===========================================================================
# 回写项目（只改字幕与时间轴，不重跑 whisper、不重渲视频）
# ===========================================================================
def apply_to_project(song_dir, items, video_path=None):
    import lyrics_align as _la

    tl_path = os.path.join(song_dir, "歌词时间轴.json")
    tl = {}
    if os.path.isfile(tl_path):
        with open(tl_path, encoding="utf-8") as f:
            tl = json.load(f)
    old = {int(x.get("index", i + 1)): x for i, x in enumerate(tl.get("lyric_lines", []))}
    tl["lyric_lines"] = [{
        "index": it["index"], "text": it["lyric"],
        "whisper": it.get("whisper") or old.get(it["index"], {}).get("whisper", ""),
        "start": it["start"], "end": it["end"],
        "section": it.get("section") or old.get(it["index"], {}).get("section", ""),
    } for it in items]
    # 分段内的歌词小块同步换时间（按文本顺序取最近一条），否则下次复用时间轴会带错
    queue = {}
    for it in tl["lyric_lines"]:
        queue.setdefault(_gls.norm_for_match(it["text"]), []).append(it)
    for seg in tl.get("segments", []) or []:
        for ly in seg.get("lyrics", []) or []:
            k = _gls.norm_for_match(ly.get("text", ""))
            if queue.get(k):
                it = queue[k].pop(0)
                ly["start"], ly["end"] = it["start"], it["end"]
    with open(tl_path, "w", encoding="utf-8") as f:
        json.dump(tl, f, ensure_ascii=False, indent=2)

    w = h = None
    if video_path and os.path.isfile(video_path):
        w, h = _la._probe_video_size(video_path)
    _la.write_subtitles([dict(x, lyric=x["lyric"]) for x in items], song_dir,
                        out_name="字幕", video_size=(w, h) if w else None)
    return tl_path


def _cut_audio(src, a, b, out):
    """从纯人声切 [a,b) 窗口（16k 单声道，whisper 最快路径）。"""
    import subprocess
    try:
        import lyrics_align as _la
        ff = _la.ffmpeg_path()
    except Exception:
        ff = "ffmpeg"
    subprocess.run([ff, "-y", "-v", "error", "-ss", "%.3f" % a,
                    "-t", "%.3f" % max(0.5, b - a), "-i", src,
                    "-ac", "1", "-ar", "16000", out],
                   check=True, capture_output=True)
    return out


def _snap(t, cuts, direction):
    """把窗口边界挪到最近的静音切点上（direction -1 往前、+1 往后）。"""
    import bisect
    k = bisect.bisect_left(cuts, t)
    if direction < 0:
        return cuts[k - 1] if k > 0 else 0.0
    return cuts[k] if k < len(cuts) else t


def refine_regions(items, song_dir, lyrics_text, duration=None, weak=0.5,
                   log=True):
    """弱区局部重识别（流程里此前缺失的一节）。

    全曲一次识别，遇到连续伴奏/长间奏，whisper 会用台标幻觉顶掉整段真歌词；
    这些行于是没有锚点，对齐只能按字数猜 —— 表现为「整段歌词没显示」或
    「一句 19 秒」。这里把弱区单独切出来**再识别一次**：窗口越短，幻觉越少，
    真歌词就出来了（实测 2:38–2:56 一段由 0 锚点恢复为 3 行满锚点）。

    只在纯人声（人声.wav）上做；窗口边界**卡在静音切点**上，窗内整段一次识别
    （片内不硬切——硬切会把字音尾切断，反而不出字）。时间按窗口起点回推，
    且夹在原窗口内，保证整首仍然单调。
    """
    wav = os.path.join(song_dir, "人声.wav")
    if not os.path.isfile(wav):
        return items, {"refined": 0, "regions": [], "note": "无 人声.wav，跳过局部重识别"}
    try:
        import lyrics_align as _la
        wc = _la.whisper_client()
    except Exception as e:
        return items, {"refined": 0, "regions": [], "note": "whisper 不可用：%s" % e}

    n = len(items)
    runs, i = [], 0
    while i < n:
        if float(items[i].get("_ratio") or 0) >= weak:
            i += 1
            continue
        j = i
        while j < n and float(items[j].get("_ratio") or 0) < weak:
            j += 1
        runs.append((i, j))
        i = j
    if not runs:
        return items, {"refined": 0, "regions": [], "note": "无弱区"}

    import tempfile
    tmpdir = tempfile.mkdtemp(prefix="fxai_refine_")
    cuts = [x[1] for x in _la.silence_cuts(wav)]  # 全曲静音切点（只在静音里切）
    regions = []
    try:
        for (i, j) in runs:
            a0 = float(items[i - 1]["end"]) - 0.2 if i > 0 else 0.0
            b0 = float(items[j]["start"]) + 0.2 if j < n else float(duration or items[-1]["end"])
            a = _snap(a0, cuts, -1)
            b = _snap(b0, cuts, +1)
            a = max(0.0, a)
            b = min(float(duration or b), max(a + 1.0, b))
            if b - a < 1.2:
                continue
            lines = [it["lyric"] for it in items[i:j]]
            before = sum(1 for it in items[i:j] if float(it.get("_ratio") or 0) >= weak)
            wpath = os.path.join(tmpdir, "r%05d.wav" % int(a * 100))
            try:
                _cut_audio(wav, a, b, wpath)
                # 窗口已卡在静音上 → 整窗一次识别，**片内只做整窗识别**（硬切会截断字）
                passes = {}
                for k, cond in enumerate((False, True)):
                    out = os.path.join(tmpdir, "r%05d_%d.txt" % (int(a * 100), k))
                    words = _la.transcribe_sliced(wav, out, [(a, b)], tmpdir,
                                                  label="rf%05d_%d" % (int(a * 100), k),
                                                  condition=cond)
                    if words:
                        passes["win%d" % k] = words
                if not passes:
                    continue
                sub_lyrics = "\n".join(lines)
                sub_vocal = None
                try:
                    r = _la.estimate_vocal_activity(wpath)
                    sub_vocal = [(x + a, y + a) for x, y in (r or {}).get("vocal_spans", [])]
                except Exception:
                    sub_vocal = None
                sub_items, _rep = align(sub_lyrics, passes, duration=b, vocal_spans=sub_vocal)
                if len(sub_items) != len(lines):
                    continue
                after = sum(1 for x in sub_items if float(x.get("_ratio") or 0) >= weak)
                if after <= before:
                    if log:
                        print("[charalign] 弱区 %.1f–%.1f 重识别未改善（%d→%d），保留原值"
                              % (a, b, before, after))
                    continue
                for k, x in enumerate(sub_items):
                    s2 = min(max(float(x["start"]), a), b)
                    e2 = min(max(float(x["end"]), s2 + 0.2), b)
                    items[i + k]["start"], items[i + k]["end"] = round(s2, 2), round(e2, 2)
                    items[i + k]["whisper"] = x.get("whisper", "")
                    items[i + k]["_ratio"] = x.get("_ratio", 0)
                regions.append({"from": round(a, 2), "to": round(b, 2),
                                "lines": [i + 1, j], "before": before, "after": after})
                if log:
                    print("[charalign] 弱区 %.1f–%.1f 重识别：锚点 %d→%d（第 %d–%d 行）"
                          % (a, b, before, after, i + 1, j))
            except Exception as e:
                if log:
                    print("[charalign] 弱区 %.1f–%.1f 重识别失败（跳过）：%s" % (a, b, e))
    finally:
        import shutil as _sh
        _sh.rmtree(tmpdir, ignore_errors=True)
    # 重识别后可能顶到邻居，再收一次单调
    spans = [(float(it["start"]), float(it["end"]),
              float(it.get("_ratio") or 0), it.get("whisper", ""), 0) for it in items]
    lines = [it["lyric"] for it in items]
    spans = _fill_missing([None if s[2] < weak else s for s in spans], lines,
                          duration=duration, rate=_sing_rate(
                              [s if s[2] >= weak else None for s in spans], lines))
    spans = _snap_backward(spans, [None if s[2] < weak else s[2] for s in spans],
                           lines, _sing_rate([s if s[2] >= weak else None
                                              for s in spans], lines))
    spans = _enforce(spans, lines, duration)
    spans = _cascade_min(spans, lines, duration)
    for k, (s, e, r, _t, _v) in enumerate(spans):
        items[k]["start"], items[k]["end"] = round(s, 2), round(e, 2)
        items[k]["_ratio"] = round(float(items[k].get("_ratio") or 0), 3)
    return items, {"refined": len(regions), "regions": regions}


def _snap_backward(spans, ratios, lines, rate):
    """无锚点块紧跟强锚点、且缺口远大于需要的时长时，**贴着后一个锚点**排。

    器乐间奏通常出现在「一段唱完 → 下一段起」之间，所以缺口属于块尾；
    若按前一句紧凑排，块会早 10 秒出现（实测 3:05 那句被排在 181s，
    真唱在 192s，「站在云端」提前整整 10 秒）。
    """
    n = len(lines)
    i = 0
    while i < n:
        if ratios[i] is not None and ratios[i] >= 0.6:
            i += 1
            continue
        j = i
        while j < n and not (ratios[j] is not None and ratios[j] >= 0.6):
            j += 1
        if j < n:
            prev_end = spans[i - 1][1] if i > 0 and spans[i - 1] else (
                spans[i][0] if spans[i] else 0.0)
            need = sum(max(1, len(_gls.norm_for_match(lines[k])))
                       for k in range(i, j)) / max(0.5, rate)
            gap = spans[j][0] - prev_end
            if gap > need * 1.6:
                cur = spans[j][0] - 0.05
                for k in range(j - 1, i - 1, -1):
                    d = max(0.4, len(_gls.norm_for_match(lines[k])) / max(0.5, rate))
                    spans[k] = (cur - d, cur, 0.0, "", 0)
                    cur -= d
        i = j
    return spans


def _cascade_min(spans, lines, duration=None, min_sec=0.6, per_char=0.16, gap=0.04):
    """可读下限**级联**兜底：本条太短就把下一条往后推，而不是把本条压成闪字。

    与 `_enforce` 的区别：_enforce 只「本行往前收」，遇到两条贴在一起就都变 0.1 秒；
    这里保证每行至少 max(0.6s, 字数×0.16s)，代价是后续行顺延（顺延到超过锚点为止）。
    """
    n = len(spans)
    for i in range(n):
        s, e, r, t, v = spans[i]
        nch = len(_gls.norm_for_match(lines[i])) if i < len(lines) else 0
        need = max(min_sec, nch * per_char)
        if e - s >= need - 1e-6:
            continue
        e = s + need
        spans[i] = (s, e, r, t, v)
        cur = e
        for j in range(i + 1, n):
            sj, ej, rj, tj, vj = spans[j]
            if sj < cur + gap:
                shift = (cur + gap) - sj
                sj, ej = sj + shift, ej + shift
                spans[j] = (sj, ej, rj, tj, vj)
            cur = ej
            if cur > (duration or 1e9):
                break
    return spans


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description="MV 按字校准（三版逐字各校一次 → 投票）")
    ap.add_argument("--song-dir", required=True)
    ap.add_argument("--apply", action="store_true", help="回写 歌词时间轴.json 与 字幕")
    ap.add_argument("--no-refine", action="store_true", help="跳过弱区局部重识别")
    ap.add_argument("--video", default="", help="字幕画布参照视频（默认 母版_*.mp4，兼容老项目 合并_）")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args(argv)

    lyrics = lyrics_of(a.song_dir)
    passes = load_passes(a.song_dir)
    dur = None
    tl = os.path.join(a.song_dir, "歌词时间轴.json")
    if os.path.isfile(tl):
        try:
            with open(tl, encoding="utf-8") as f:
                dur = json.load(f).get("duration_sec")
        except Exception:
            pass
    items, rep = align(lyrics, passes, duration=dur,
                       vocal_spans=vocal_spans_of(a.song_dir))
    if not items:
        print("[charalign] 失败：%s" % rep.get("error"))
        return 2
    if not a.no_refine:
        items, rrep = refine_regions(items, a.song_dir, lyrics, duration=dur,
                                     log=not a.quiet)
        rep["refine"] = rrep
    if not a.quiet:
        print("[charalign] 三版按字校准匹配率：" + "｜".join(
            "%s %.1f%%" % (fn.replace("_transcript_", "").replace(".txt", ""), q * 100)
            for fn, q in rep["passes"].items()))
        print("[charalign] %d 行：有锚点 %d｜插值 %d｜弱锚点 %d" % (
            rep["lines"], rep["anchored"], len(rep["interpolated"]), len(rep["weak"])))
        for it in items:
            flag = "" if it["_ratio"] >= 0.5 else "  <弱>"
            print("  %2d %7.2f-%7.2f %5.2fs %.0f%% %s%s" % (
                it["index"], it["start"], it["end"], it["end"] - it["start"],
                it["_ratio"] * 100, it["lyric"], flag))
    if a.apply:
        vp = a.video or ""
        if not vp:
            for f in os.listdir(a.song_dir):
                if (f.startswith("母版_") or f.startswith("合并_")) and f.endswith(".mp4"):
                    vp = os.path.join(a.song_dir, f)
                    break
        apply_to_project(a.song_dir, items, vp)
        print("[charalign] 已回写 歌词时间轴.json / 字幕.srt / 字幕.ass")
    return 0


if __name__ == "__main__":
    sys.exit(main())
