#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""剧情 MV 逐镜表演任务门禁：校验分镜剧本的表演合规（narrative 模式）。

只验表演产物：每镜 act 非空 / 每镜 head 非空 / 无对口型措辞 /
首镜写明快乐表情 / 逐镜承接上镜末态表情（转场只换景不换情绪，禁退回参考图呆脸）。
零越界：时间轴 / 总时长 / 每镜≤10s / 场景编排 / 续接链动作是 T4 场景设计门禁的职责，
本节点不复验、不代庖；分镜数不绑定音乐分段数。退出码 0=通过，1=违规，2=项目错误。

格式与门禁唯一事实源仍是 fxai-h3-video-prompt/h3_format_gate.py；
本脚本只做任务链里的快速前置校验，提示词提交前仍须过引擎 narrative 门禁。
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

import sys
import re

# 画面跟唱/对位措辞：出现在 act 即违规（只拦跟歌对位，不拦说话/张嘴）
MOUTH_WORDS = ("唇形跟随", "开口演唱", "对嘴", "口型同步", "张嘴唱", "跟唱", "对口型", "(S1)")

# === 表演基调判据（程序即规则：数据字面量可读、可调，不另写手册）===
# 用户铁律 2026-12-15：剧情 MV 默认轻快、互动强、外放快乐；表情从第一镜写明、
# 逐镜承接上镜末态；转场只换景不换情绪，退回参考图默认呆脸即拦。 # std:allow

# 正向可读表情词：命中即认定这一镜有表情，与引擎 h3_format_gate._EXPR_RE 同源。
EXPR_TOKENS = (
    "笑", "笑意", "微笑", "笑容", "含笑", "带笑", "咧嘴", "绽开", "余笑",
    "眉眼弯", "眼弯", "眼睛亮", "眼亮", "眼睛一亮", "眼睛发亮", "眼里放光", "眼睛发",
    "眼神", "目光", "对视", "相视", "迎上", "两眼看着", "双眼看着", "看着", "盯着",
    "嘴角", "颊部", "脸颊", "眼周", "眉眼", "眉梢", "挑眉", "眉峰", "扬眉", "抬眼", "眯眼", "垂眸",
    "神情", "神色", "眼睑", "瞳孔", "下颌", "喉结", "泛红", "水光", "一愣", "愣住",
)
# 呆脸词：首镜命中且无正向表情词 = 依赖参考图默认呆脸，直接拦。
BLANK_FACE_TOKENS = ("面无表情", "面无笑意", "毫无表情", "没有表情", "一脸木然", "木然", "呆呆", "面无神情")
# 纯景物空镜无人物主体，表情规则豁免。
EMPTY_SHOT_TOKENS = ("空镜", "空无一人", "画面无人", "无人物")

# === 微表情判据 ===
# 依据供料层 fxai-acting-design/scripts/load_fxai-acting-design_spec.py 09「面部表情设计」+ 公共库 17 册「景别与表情档位」：
# 表情分两层——先命名（笑/苦笑），再拆成可拍的面部微动作（单侧嘴角上提、眼睑、眉峰、眼神）。
# 远景/全景只写大动作、不写表情；近景/特写才承载微表情。全片只有笼统「笑/含笑」而无面部细节，
# 人物会像戴了同一张面具。故：近景及以下的镜头，须有足量镜头写出可拍的面部微动作。
MICRO_EXPR_TOKENS = (
    "嘴角", "单侧嘴角", "唇角", "抿唇", "唇线", "咬肌", "下颌", "喉结", "鼻翼",
    "眼睑", "眼皮", "下眼睑", "眼周", "眼角", "眉峰", "眉梢", "眉头", "眉头微蹙", "扬眉", "挑眉",
    "垂眸", "抬眼", "低眼", "垂眼", "眼神一凛", "眼神下垂", "眼神躲", "眼神跟", "目光定",
    "对视", "迎上目光", "看住不放", "先躲开", "泛红", "水光", "眼眶",
    "笑一下又收", "扬了一下又落", "笑先起", "眼后到", "嘴角扬", "嘴角提", "嘴角下压",
)
CLOSE_SHOT_SIZES = ("近景", "中近景", "特写", "大特写")
MICRO_EXPR_MIN_RATIO = 0.5

# === 物理常识判据（公共库 16 §4.7）===
# 碰火/高温/重物/灯芯要写清借助什么、怎么隔离；反常识写法按「徒手+危险物」组合拦。
# 危险物：火、灶火、明火、锅（架火上的）、热粥/烫碗、灯芯、重物、石磨、挑担。
DANGER_OBJECTS = ("灶火", "明火", "火苗", "火堆", "柴火", "锅里", "粥锅", "热粥",
                  "烫", "沸", "灯芯", "灯焰", "油灯", "石磨", "整口锅", "挑担", "担子",
                  "粗瓷碗", "粥碗", "热汤", "热气捧", "锅沿")
# 徒手/直接碰的危险动作
BARE_CONTACT = ("徒手", "用手", "直接用手", "手去", "伸手拿", "徒手端", "用手端",
                "用手拿", "手捧", "徒手捧", "直接端", "直接拿", "手拨", "用手拨",
                "拨旺", "拨亮", "捧起", "端起", "端着", "拿起")
# 合规的隔离/工具词：出现即认定写清了接触方式，放行
SAFE_TOOLS = ("火钳", "木柴", "柴刀", "布巾", "布垫", "垫着", "隔热", "抹布", "木勺",
              "勺子", "竹签", "细签", "灯草", "稍凉", "放凉", "冷却", "熄", "双手",
              "两人抬", "借助", "锅耳", "锅把", "木柄", "戴", "夹着", "垫手")   # 近景/特写镜中，至少一半要带可拍的微表情细节


def _expr_in(text):
    """文本里命中的正向表情词（可读 token 列表）。"""
    return [w for w in EXPR_TOKENS if w in (text or "")]


def _micro_in(text):
    """文本里命中的微表情词（可拍的面部细节 token）。"""
    return [w for w in MICRO_EXPR_TOKENS if w in (text or "")]


def _beats(act):
    """act 按 ；/; 分拍。"""
    return [b.strip() for b in re.split(r"[；;]", act or "") if b.strip()]


def _first_beat(act):
    """本镜表演起句——表情要写在这里（不是藏在后面拍）。"""
    beats = _beats(act)
    return beats[0] if beats else ""


def _last_beat(act):
    """上一镜表演末拍——承接判据看这里的末态表情。"""
    beats = _beats(act)
    return beats[-1] if beats else ""


def _read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def main():
    project = sys.argv[1] if len(sys.argv) > 1 else "."
    p = fi.path(project, "分镜剧本.md")
    if not os.path.isfile(p):
        print("缺少 分镜剧本.md", file=sys.stderr)
        return 2
    text = _read(p)
    blocks = re.split(r"(?m)^##\s+", text)[1:]

    # 每段解析成结构化记录，后续判据只读这份记录。
    shots = []
    for i, b in enumerate(blocks, 1):
        title = b.splitlines()[0].strip() if b.splitlines() else ""
        am = re.search(r"(?m)^-\s*act[：:]\s*(.+)$", b)
        hm = re.search(r"(?m)^-\s*head[：:]\s*(.+)$", b)
        cm = re.search(r"(?m)^-\s*cam[：:]\s*(.+)$", b)
        act = am.group(1).strip() if am and am.group(1).strip() else ""
        head = hm.group(1).strip() if hm and hm.group(1).strip() else ""
        cam = cm.group(1).strip() if cm and cm.group(1).strip() else ""
        shots.append({"i": i, "title": title, "act": act, "head": head, "cam": cam})

    errs = []

    # --- 判据一：原有表演合规（act/head 非空、无跟唱对位措辞）---
    for s in shots:
        tag = "段 %d(%s)" % (s["i"], s["title"])
        if not s["act"]:
            errs.append(tag + " act 为空")
            continue
        if not s["head"]:
            errs.append(tag + " head 为空")
        for w in MOUTH_WORDS:
            if w in s["act"]:
                errs.append("%s act 含对口型措辞「%s」" % (tag, w))

    # --- 判据二：本镜需要表情时，从首拍就写（首镜强制；其余镜见判据三的承接）---
    # 只验有人物主体的首镜；纯景物空镜（intro 常见的无人空镜）豁免。
    # 表情语义只从 act 取——head 里的「承接上镜末拍…」是动作引用，不是本镜表情。
    for s in shots[:1]:
        if any(t in s["act"] for t in EMPTY_SHOT_TOKENS):
            continue
        first = _first_beat(s["act"])
        if not _expr_in(first):
            blank = [t for t in BLANK_FACE_TOKENS if t in s["act"]]
            hint = ("，且写了呆脸词「%s」" % "、".join(blank)) if blank else ""
            errs.append("段 %d(%s) 首镜起句未写明快乐表情%s——第一镜的首拍就要写出可读的表情/眼神，"
                        "别让模型沿用参考图的默认呆脸" % (s["i"], s["title"], hint))

    # --- 判据三：本镜起句延续上镜末态表情（转场只换景、不换情绪）---
    # 通用规则，不绑定任何具体表情名：上镜末拍是什么表情（笑/挑眉/惊讶/泛红 … 任意），
    # 就从上一镜末拍实时取出来（prev_expr），本镜首拍须写出表情把它接住，表情链不断、不退回参考图呆脸。
    # 上镜末拍无表情 → 本镜不强制（由本镜剧情自行决定是否要表情）；空镜豁免。
    for prev, cur in zip(shots, shots[1:]):
        if any(t in prev["act"] for t in EMPTY_SHOT_TOKENS):
            continue
        if any(t in cur["act"] for t in EMPTY_SHOT_TOKENS):
            continue
        # 动态取上镜实际表情，写死具体表情名会被门禁拦： # std:allow
        # 优先末态（"结尾露着微笑"），末拍若是纯动作则回退到整镜任一拍的表情。
        prev_expr = _expr_in(_last_beat(prev["act"])) or _expr_in(prev["act"])
        if not prev_expr:
            continue
        if not _expr_in(_first_beat(cur["act"])):
            errs.append("段 %d(%s) 首拍未延续上镜表情「%s」——上镜带这个表情，本镜起句就要接住它，"
                        "转场只换景不换情绪" % (cur["i"], cur["title"], "、".join(prev_expr[:3])))

    # --- 判据四：近景/特写镜要有可拍的微表情细节（笼统「笑/含笑」不算）--- # std:allow
    # 依据 fxai-acting-design 09 册：表情要拆成哪几块在动；公共库 17 册：近景/特写才承载微表情。
    # 远景/全景只写大动作，不纳入统计。空镜豁免。
    close = [s for s in shots
             if any(w in s["cam"] for w in CLOSE_SHOT_SIZES)
             and not any(t in s["act"] for t in EMPTY_SHOT_TOKENS)]
    if close:
        with_micro = [s for s in close if _micro_in(s["act"])]
        ratio = len(with_micro) / float(len(close))
        if ratio < MICRO_EXPR_MIN_RATIO:
            missing = [s["i"] for s in close if not _micro_in(s["act"])]
            errs.append(
                "近景/特写共 %d 镜，仅 %d 镜（%.0f%%）写了可拍的微表情，低于 %.0f%%——"
                "缺微表情的镜：%s。近景/特写要把表情拆成面部细节（单侧嘴角上提、眼睑、眉峰、"
                "眼神躲/定、抿唇、笑一下又收），别只写笼统的「笑/含笑」，否则人物像戴同一张面具"
                % (len(close), len(with_micro), ratio * 100, MICRO_EXPR_MIN_RATIO * 100,
                   "、".join("段%d" % i for i in missing)))

    # --- 判据五：物理常识——碰火/高温/重物/灯芯须写清工具或隔离，禁徒手反常识 ---
    # 根因案例：镜1徒手拨灶火、镜2徒手端滚烫粥碗/柴上锅、镜12徒手拿烫灯芯。
    for s in shots:
        act = s["act"] or ""
        if not any(d in act for d in DANGER_OBJECTS):
            continue
        if not any(b in act for b in BARE_CONTACT):
            continue
        if any(t in act for t in SAFE_TOOLS):
            continue
        errs.append(
            "段%d(%s) 写了徒手碰危险物却没写借助什么：%s。按公共库 16 §4.7 补上接触方式——"
            "火用火钳/木柴、烫碗用布巾垫着或等稍凉、架火上的锅用木勺舀、灯芯先熄冷却后用细签挑、"
            "重物双手配合或两人抬，写清了才符合物理常识、模型才不会画出反常识画面"
            % (s["i"], s["title"], act[:60]))

    if errs:
        print("[逐镜表演门禁] 未通过：")
        for e in errs:
            print("  - " + e)
        return 1
    _close_n = sum(1 for s in shots if any(w in s["cam"] for w in CLOSE_SHOT_SIZES)
                   and not any(t in s["act"] for t in EMPTY_SHOT_TOKENS))
    _micro_n = sum(1 for s in shots if any(w in s["cam"] for w in CLOSE_SHOT_SIZES)
                   and _micro_in(s["act"]))
    print("[逐镜表演门禁] 通过：%d 镜，act/head 齐备、无跟唱对位措辞、首镜写明表情、逐镜表情承接、"
          "近景/特写微表情 %d/%d 达标" % (len(blocks), _micro_n, _close_n))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
