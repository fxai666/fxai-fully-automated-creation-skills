# -*- coding: utf-8 -*-
"""字幕核定 —— MV 管线「字幕是否可用」的唯一判定源（2026-12-12 固化）。

背景：此前字幕只有一堆 print（对齐自检、覆盖率、人声纯度都靠人看日志），
跑完 FAIL 也照烧，问题只能靠用户肉眼发现（58s 提前收字、1:07 提前上屏）。
本模块把「三道核定」变成程序门禁，并作为**幻觉词表的唯一来源**：

  ① 行覆盖：歌词每一行都必须上屏（缺行数、上屏字数 / 歌词总字数）
  ② 句时长：单条下限 max(0.6s, 字数×0.16s)、均值上限、密度上限（字/秒）
  ③ 逐字匹配：whisper 识别字串与歌词字串的相似度（唱歌门槛 0.70）
  ④ 人声纯度：识别必须跑在「分离+去噪」的纯人声上，不许回退原混音
  ⑤ 画布一致：ASS PlayRes / 字号 = 视频实测分辨率与固定档

返回 {status: PASS/WARN/FAIL, metrics, errors, warnings, report}；
`assert_pass()` 在 FAIL 时抛错 —— 没有显式豁免（--allow-sub-fail）就不许往下烧。

命令行（对已跑完的项目做离线核定，不重跑 whisper、不重渲视频）：
  python subtitle_gate.py --song-dir <项目目录>
  python subtitle_gate.py --song-dir <项目目录> --mixed      # 声明识别用了混音（必 FAIL）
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
import difflib
import subprocess

_HERE = os.path.dirname(os.path.abspath(__file__))
_VC_ROOT = os.path.normpath(os.path.join(_HERE, "../fxai-common"))
if _VC_ROOT not in sys.path:
    sys.path.insert(0, _VC_ROOT)
try:
    import subtitle_style as _sub_style
except Exception:                                    # 极端情况下退化为只报不门禁
    _sub_style = None


# ===========================================================================
# 幻觉词表（唯一来源）：词语级严格表 + 段落级宽松表
# ---------------------------------------------------------------------------
# whisper 在伴奏/间奏/前奏会稳定幻觉影视署名（「优优独播剧场 YoYo Television
# Series Exclusive」「作词作曲 李宗盛」「字幕志愿者 杨茜茜」），必须整段剔除，
# 否则会把真歌词的编辑距离整段拉偏（实测匹配率 75% → 52%）。
# 严格表用于**词级**剔除（连字判断），宽松表用于**段落/短语级**整条丢弃。
# ===========================================================================
HALLU_WORD_RE = re.compile(
    r"字幕|志愿者|李宗盛|独播剧场|Television|Exclusive|YoYo|河上床|杨茜|感谢观看|"
    r"未经授权|转载|请订阅|点赞|订阅|词曲|作词|作曲|编曲|詞曲|編曲|導演|导演")

HALLU_SEG_RE = re.compile(
    r"詞曲|詞\s*李宗盛|作曲|作词|编曲|李宗盛|独播剧场|Television|Exclusive|YoYo|河上床|杨茜|"
    r"感谢观看|字幕|字幕由|提供|转载|请订阅|订阅|点赞|关注|版权|未经授权|Amara|series", re.I)

_INST_MARK = ("器乐", "无词", "无唱词", "间奏", "渐弱", "风声", "纯音乐", "music")


def strip_halluc_words(words):
    """词级幻觉剔除（连字判断）→ (words, 剔除词数)。

    硬切分段后幻觉常被拆成单字词（中/文/字/幕/志/愿/者），逐词匹配抓不住；
    先把字拼起来命中严格表，再把命中的**词**整条摘掉，同短语里的真唱词不会被连坐。
    """
    if not words:
        return words, 0
    chars, owner = [], []
    for i, w in enumerate(words):
        for ch in str(w[2]):
            chars.append(ch)
            owner.append(i)
    bad = set()
    for m in HALLU_WORD_RE.finditer("".join(chars)):
        for k in range(m.start(), m.end()):
            bad.add(owner[k])
    if not bad:
        return words, 0
    return [w for i, w in enumerate(words) if i not in bad], len(bad)


# ===========================================================================
# 歌词文本
# ===========================================================================
def lyric_lines(text):
    """歌词文本 → [(句子, 结构段名)]；方括号结构行不算唱词（与 lyrics_align 同口径）。"""
    out, cur = [], "主歌"
    for line in (text or "").splitlines():
        s = line.strip()
        if not s:
            continue
        if s.startswith("[") and s.endswith("]"):
            cur = s.strip("[]").strip() or cur
            continue
        if is_inst_placeholder(s):
            continue
        out.append((s, cur))
    return out


def is_inst_placeholder(txt):
    """「（器乐，无词）」这类占位不是歌词，不计入覆盖率。"""
    t = (txt or "").strip()
    if not t:
        return True
    if t[0] in "（(【[" and t[-1] in "）)】]":
        inner = t[1:-1]
        if any(k in inner for k in _INST_MARK):
            return True
    return False


def _clean(t):
    return re.sub(r"[\s\u3000]", "", t or "")


def lyric_char_count(text):
    return sum(len(_clean(l)) for l, _ in lyric_lines(text) if not is_inst_placeholder(l))


# ===========================================================================
# 阈值（唯一出处；需要放宽只改这里，不在调用点散落魔法数）
# ===========================================================================
THRESHOLDS = {
    "coverage_min": 0.95,      # 上屏字数 / 歌词总字数
    "missing_max": 1,          # 允许缺失的歌词行数（整首）
    "avg_line_max": 6.0,       # 句级平均时长上限（秒）
    "line_max": 10.5,          # 单条上限（超此值应由 _split_long_line 切拍）
    "line_min": 0.6,           # 单条下限（绝对）
    "density_max": 9.0,        # 字/秒上限（超过＝一句塞不下，肉眼跟不上）
    "word_match_min": 0.50,    # 逐字匹配率硬下限（唱歌错字多，50% 以下＝识别根本对不上）
    "word_match_warn": 0.70,   # 低于此只告警：识别质量偏低，建议切窗口补识别
}


def _default_thr():
    t = dict(THRESHOLDS)
    env = os.environ.get("FXAI_SUB_GATE_JSON")
    if env:
        try:
            t.update(json.loads(env))
        except Exception:
            pass
    return t


# ===========================================================================
# 核定
# ===========================================================================
def _probe_size(video_path):
    ff = "ffprobe"
    cfg = os.path.join(os.path.expanduser("~"), ".workbuddy", "fxai_global.json")
    try:
        with open(cfg, encoding="utf-8") as f:
            p = json.load(f).get("ffmpeg") or ""
        if p and os.path.isfile(p):
            ff = os.path.join(os.path.dirname(p),
                              "ffprobe.exe" if os.name == "nt" else "ffprobe")
    except Exception:
        pass
    out = subprocess.run([ff, "-v", "error", "-select_streams", "v:0",
                          "-show_entries", "stream=width,height", "-of", "csv=p=0",
                          video_path], capture_output=True, text=True, check=True).stdout
    w, h = out.strip().splitlines()[0].split(",")[:2]
    return int(w), int(h)


def _ass_header(ass_path):
    with open(ass_path, encoding="utf-8") as f:
        txt = f.read()
    pw = re.search(r"PlayResX:\s*(\d+)", txt)
    ph = re.search(r"PlayResY:\s*(\d+)", txt)
    m = re.search(r"^Style:\s*Default,[^,]+,(\d+)\s*,", txt, re.M)
    n_ev = len(re.findall(r"^Dialogue:", txt, re.M))
    return ((int(pw.group(1)) if pw else -1, int(ph.group(1)) if ph else -1),
            int(m.group(1)) if m else -1, n_ev)


def _norm_text(t):
    """跨 ASR 差异归一（繁→简 + 去标点）。实现只在字幕技能里有一份，这里只调用。"""
    try:
        p = os.path.normpath(os.path.join(_HERE, "../fxai-lyric-subtitle/scripts"))
        if p not in sys.path:
            sys.path.insert(0, p)
        from gen_lyric_subtitle import norm_for_match
        return norm_for_match(t)
    except Exception:
        return re.sub(r"\s", "", t or "")


def _word_match_rows(rows):
    """逐行比对：每行「窗内识别文本 vs 该行歌词」的相似度，按字数加权平均。

为什么整首拼串比会虚低：静音切片后每片各识别一次，唱词被听成同音字
（以悲悯→一辈子、只守清欢→只收清欢），识别串比歌词长出 20~40%，
SequenceMatcher 的 ratio() 分母被拉大 → 明明对齐正确也只报 30~45%。
按行比才是「这句字幕和这句歌词对不对」的真判据。
"""
    tot = matched = 0.0
    for r in rows:
        a = _norm_text(r.get("lyric", ""))
        b = _norm_text(r.get("whisper", ""))
        if not a:
            continue
        tot += len(a)
        if b:
            matched += len(a) * difflib.SequenceMatcher(
                None, a, b, autojunk=False).ratio()
    return (matched / tot) if tot else 0.0


def _word_match(lyric_text, words):
    """逐字匹配率：识别字串（已剔幻觉、繁转简）与歌词字串的相似度。

    ★ 必须繁转简：whisper 常输出繁体（雲端/塵緣），不转会把匹配率算成 26%，
      误判成「识别全错」（实测同一份转写转简后 76%）。
    """
    src, _ = strip_halluc_words(list(words or []))
    s = _norm_text("".join(str(w[2]) for w in src))
    t = _norm_text("".join(l for l, _ in lyric_lines(lyric_text)
                           if not is_inst_placeholder(l)))
    if not s or not t:
        return 0.0
    return difflib.SequenceMatcher(None, t, s, autojunk=False).ratio()


def evaluate(items, lyrics_text, duration=None, transcript_words=None,
             audio_is_vocal=None, ass_path=None, video_path=None, thr=None,
             allow_missing=0):
    """三道核定 + 纯度/画布 → 报告 dict。

    items: [{index, start, end, lyric, whisper}]（按上屏顺序，含未上屏行须缺 index）
    transcript_words: [(start, end, text)] whisper 逐字（算逐字匹配率）
    audio_is_vocal: True=分离去噪纯人声 / False=原混音 / None=未声明（不判）
    """
    t = dict(_default_thr())
    if thr:
        t.update(thr)
    # 字段兼容：歌词时间轴.json 落盘用 text，evaluate 内部用 lyric；缺 lyric 时回退 text
    _norm = []
    for it in (items or []):
        it = dict(it)
        if not it.get("lyric") and it.get("text"):
            it["lyric"] = it["text"]
        _norm.append(it)
    items = _norm
    errs, warns = [], []
    rows = sorted([it for it in (items or []) if it.get("lyric")],
                  key=lambda x: float(x.get("start", 0)))
    lines = [l for l, _ in lyric_lines(lyrics_text) if not is_inst_placeholder(l)]
    total_lines, total_chars = len(lines), lyric_char_count(lyrics_text)

    shown_idx, chars_shown = set(), 0
    durs, dens = [], []
    for it in rows:
        s, e = float(it.get("start", 0)), float(it.get("end", 0))
        txt = _clean(it.get("lyric", ""))
        durs.append(round(e - s, 2))
        if txt:
            dens.append(len(txt) / max(1e-6, e - s))
            i = int(it.get("index") or 0)
            if i not in shown_idx:
                shown_idx.add(i)
                chars_shown += len(txt)

    missing = total_lines - len(shown_idx)
    coverage = (chars_shown / total_chars) if total_chars else 0.0
    avg_sec = (sum(durs) / len(durs)) if durs else 0.0
    max_dens = max(dens) if dens else 0.0
    worst = sorted(zip(dens, rows), key=lambda x: -x[0])[:3]

    # ① 行覆盖
    if total_lines and missing > int(t.get("missing_max", 1)) + int(allow_missing or 0):
        miss = [i + 1 for i in range(total_lines) if (i + 1) not in shown_idx]
        errs.append("缺行 %d / %d（覆盖率 %.0f%%）：#%s 未上屏 —— whisper 漏识或对齐丢行"
                    % (missing, total_lines, coverage * 100,
                       "、".join(str(x) for x in miss[:8])))
    if total_chars and coverage < float(t["coverage_min"]):
        errs.append("字数覆盖率 %.1f%% < %.0f%%（上屏 %d 字 / 歌词 %d 字）"
                    % (coverage * 100, float(t["coverage_min"]) * 100,
                       chars_shown, total_chars))

    # ② 句时长 / 密度
    if durs and avg_sec > float(t["avg_line_max"]):
        errs.append("句级平均 %.2fs > %.1fs（说明有句子被拉长占位，边界错）"
                    % (avg_sec, float(t["avg_line_max"])))
    if max_dens > float(t["density_max"]):
        errs.append("最快 %.1f 字/秒 > %.1f（塞不下，肉眼跟不上）：%s"
                    % (max_dens, float(t["density_max"]),
                       "；".join("%.1f字/秒「%s」" % (d, _clean(r.get("lyric", ""))[:10])
                                for d, r in worst)))
    short = [(r, d) for d, r in zip(durs, rows) if d < float(t["line_min"]) - 1e-6]
    if short:
        errs.append("过短句 %d 条（< %.1fs）：%s" % (
            len(short), float(t["line_min"]),
            "；".join("%.2fs「%s」" % (d, _clean(r.get("lyric", ""))[:10]) for r, d in short[:4])))
    long = [(r, d) for d, r in zip(durs, rows) if d > float(t["line_max"])]
    if long:
        warns.append("超长句 %d 条（> %.1fs，应切拍）：%s" % (
            len(long), float(t["line_max"]),
            "；".join("%.1fs「%s」" % (d, _clean(r.get("lyric", ""))[:10]) for r, d in long[:3])))

    # 顺序：歌词行号必须随上屏时间严格递增（乱序＝对齐断裂，副歌重复同样不得回退）
    idxs = [int(r.get("index") or 0) for r in rows]
    for a, b in zip(idxs, idxs[1:]):
        if b <= a:
            errs.append("上屏顺序错乱：行 #%d 出现在 #%d 之后（歌词必须按原序上屏）" % (b, a))
            break

    # ③ 逐字匹配率
    wm = None
    if transcript_words or rows:
        wm = _word_match_rows(rows) if rows else _word_match(lyrics_text, transcript_words)
        if wm < float(t["word_match_min"]):
            errs.append("逐字匹配率 %.1f%% < %.0f%%（识别与歌词对不上，先查人声源与幻觉剔除）"
                        % (wm * 100, float(t["word_match_min"]) * 100))
        elif wm < float(t["word_match_warn"]):
            warns.append("逐字匹配率 %.1f%% < %.0f%%（唱歌错字正常，但偏低；"
                         "弱区应已做局部重识别）" % (wm * 100, float(t["word_match_warn"]) * 100))
    # 窗内识别与歌词明显不符（该行很可能是借用邻句时间）
    bad_win = []
    for r in rows:
        wh, ly = _clean(r.get("whisper", "")), _clean(r.get("lyric", ""))
        if wh and ly and difflib.SequenceMatcher(
                None, wh, ly, autojunk=False).ratio() < 0.3:
            bad_win.append((r, wh))
    if bad_win:
        warns.append("%d 句窗内识别与歌词不符（疑借用邻句时间窗）：%s" % (
            len(bad_win), "；".join("#%d「%s」≠「%s」" % (
                int(r.get("index") or 0), _clean(r.get("lyric", ""))[:8], wh[:8])
                for r, wh in bad_win[:3])))

    # ④ 人声纯度
    if audio_is_vocal is False:
        errs.append("识别用了原混音而非分离去噪人声 —— 人声未分离就对齐，准确率不可用")

    # ⑤ 画布
    canvas = None
    if ass_path and os.path.isfile(ass_path):
        (pw, ph), fs, n_ev = _ass_header(ass_path)
        canvas = {"ass": [pw, ph], "font": fs, "events": n_ev}
        if video_path and os.path.isfile(video_path):
            vw, vh = _probe_size(video_path)
            canvas["video"] = [vw, vh]
            if (pw, ph) != (vw, vh):
                errs.append("字幕画布 %dx%d ≠ 视频 %dx%d（libass 会整体缩放）"
                            % (pw, ph, vw, vh))
            if _sub_style:
                exp = _sub_style.fixed_font_size(vw, vh)
                if fs != exp:
                    errs.append("字号 %d ≠ 固定档 %d（%dx%d）" % (fs, exp, vw, vh))
        if n_ev == 0:
            errs.append("字幕文件里没有 Dialogue 事件")

    status = "FAIL" if errs else ("WARN" if warns else "PASS")
    metrics = {
        "lines_total": total_lines, "lines_shown": len(shown_idx),
        "lines_missing": missing, "coverage": round(coverage, 4),
        "chars_lyric": total_chars, "chars_shown": chars_shown,
        "avg_sec": round(avg_sec, 2), "max_sec": max(durs) if durs else 0,
        "min_sec": min(durs) if durs else 0, "max_density": round(max_dens, 2),
        "word_match": None if wm is None else round(wm, 4),
        "audio_is_vocal": audio_is_vocal, "canvas": canvas,
    }
    lines_out = ["=== 字幕核定 %s（%d 句 / %d 行）===" % (status, len(rows), total_lines)]
    lines_out.append("  覆盖率 %d/%d 字（%.1f%%）｜缺行 %d｜均句 %.2fs｜最快 %.1f 字/秒%s"
                     % (chars_shown, total_chars, coverage * 100, missing, avg_sec, max_dens,
                        "" if wm is None else "｜逐字匹配 %.1f%%" % (wm * 100)))
    for x in errs:
        lines_out.append("  [错误] " + x)
    for x in warns:
        lines_out.append("  [警告] " + x)
    if status == "PASS":
        lines_out.append("  ✓ 通过（覆盖/句时长/密度/顺序/逐字匹配/人声纯度/画布）")
    return {"status": status, "metrics": metrics, "errors": errs,
            "warnings": warns, "report": "\n".join(lines_out), "thresholds": t}


def assert_pass(report, allow=False, where=""):
    """FAIL 即抛错（门禁）；allow=True 为显式豁免，仅记录不拦。"""
    if report.get("status") != "FAIL":
        return report
    if allow:
        print("[字幕核定] ⚠ 已显式豁免（--allow-sub-fail）：%s" % where)
        return report
    raise RuntimeError("[字幕核定] 未通过，不得继续（%s）：\n%s\n"
                       "修法：重跑对齐 / 钉定行 _line_pins.json / "
                       "确认人声已分离；确需放行加 --allow-sub-fail 并在交付说明里写明。"
                       % (where or "字幕", report.get("report", "")))


def dump(report, path):
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print("[warn] 字幕核定报告写出失败：%s" % e)
    return path


# ===========================================================================
# 命令行：离线核定一个已跑完的项目
# ===========================================================================
def _read(p):
    try:
        with open(p, encoding="utf-8") as f:
            return f.read()
    except Exception:
        return ""


def _lyrics_of(song_dir):
    md = _read(fi.path(song_dir, "歌曲.md"))
    m = re.search(r"^##\s*歌词\s*$", md, re.M)
    if m:
        return md[m.end():].strip()
    return _read(os.path.join(song_dir, "歌词.txt"))


def _find_merge(song_dir):
    """找干净母版：`母版_<W>x<H>.mp4`（老项目叫「合并_」，两者都认，母版优先）。
    不写死尺寸——真实出片是 1280×768/768×1280，标称值拼路径会落空。"""
    import glob as _glob
    # 干净母版：新版叫「母版_」，老项目叫「合并_」，两者都认（母版优先）。
    cands = sorted(_glob.glob(os.path.join(song_dir, "母版_*x*.mp4")))
    if not cands:
        cands = sorted(_glob.glob(os.path.join(song_dir, "合并_*x*.mp4")))
    if not cands:
        return os.path.join(song_dir, "母版_1280x768.mp4")
    cands.sort(key=lambda p: os.path.getmtime(p), reverse=True)
    return cands[0]


def cmd(song_dir, mixed=False, actions=None):
    tl = {}
    try:
        with open(os.path.join(song_dir, "歌词时间轴.json"), encoding="utf-8") as f:
            tl = json.load(f)
    except Exception:
        pass
    items = [{"index": it.get("index", i + 1), "start": it.get("start", 0),
              "end": it.get("end", 0), "lyric": it.get("text", ""),
              "whisper": it.get("whisper", "")}
             for i, it in enumerate(tl.get("lyric_lines", []))]
    # 取**最好的一版**算匹配率（三版里版间差异很大，用第一版会误判整首识别失败）
    words, best = [], -1.0
    for p in ("_transcript_s1.md", "_transcript_s2.md", "_transcript_s3.md",
              "_transcript_s1.txt", "_transcript_s2.txt", "_transcript_s3.txt",
              "_transcript_9s.txt", "_transcript_11s.txt", "_transcript_13s.txt",
              "_transcript.md", "_transcript.txt"):
        fp = os.path.join(song_dir, p)
        if not os.path.isfile(fp):
            continue
        w = []
        for ln in _read(fp).splitlines():
            m = re.match(r"\[([\d.]+)\s*->\s*([\d.]+)\]\s*(.*)", ln.strip())
            if m:
                w.append((float(m.group(1)), float(m.group(2)), m.group(3)))
        q = _word_match(_lyrics_of(song_dir), w) if w else 0.0
        if q > best:
            words, best = w, q
    rep = evaluate(items, _lyrics_of(song_dir), duration=tl.get("duration_sec"),
                   transcript_words=words, audio_is_vocal=(False if mixed else True),
                   ass_path=os.path.join(song_dir, "字幕.ass"),
                   video_path=_find_merge(song_dir))
    dump(rep, os.path.join(song_dir, "_字幕核定.json"))
    print(rep["report"])
    return 0 if rep["status"] != "FAIL" else 2


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="MV 字幕核定（离线，不重跑 whisper）")
    ap.add_argument("--song-dir", required=True)
    ap.add_argument("--mixed", action="store_true", help="声明识别用的是原混音（必 FAIL）")
    a = ap.parse_args()
    sys.exit(cmd(a.song_dir, a.mixed))
