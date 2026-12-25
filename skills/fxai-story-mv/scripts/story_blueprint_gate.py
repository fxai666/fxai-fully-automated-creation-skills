#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""剧情 MV 总纲（总导演 / 规划线）门禁。

出音乐之后、场景设计之前落一份 总纲.md：意图线 / 意象链（含道具承载）/ 场景规划 / 镜段规划。
本脚本校验总纲齐备，并与 场景素材.md、分镜剧本.md、制作.json 逐项对账（环环相扣）：
  - 内容类型与 制作.json story_genre 一致；
  - 意图线 ≥3 条，落到镜覆盖全片每一镜；
  - 意象链 ≥2 条，承载方式四选一（场景图实景 / 场景图不露脸 / H3动态生成 / 单独生图），
    承载与落点对得上（照片级道具在前期定死由谁承载）；
  - 场景规划与场景素材一一对应，落到镜 = 分镜里引用该场景的镜号集合；
  - 镜段规划与分镜逐镜对账（镜号 / 时间窗 / 场景号 / 意图线 / 承载意象 / 拍数）；
  - 需求对位验收表逐镜锁定时间窗 / 歌词主意境 / 规划场景 / 需求目标 / 验收判据，
    场景设计完成后据此验收"时间刻度上的场景是否仍是前期规划的一对一关系"；
  - 场景素材 img 里每件带人脸的物件都在意象链登记。
退出码 0=通过，1=违规，2=项目错误。
"""
import os
import sys
import re
import json
import argparse
import importlib.util as _fi_util

def _fi_load():
    d = os.path.dirname(os.path.abspath(__file__))
    for _ in range(6):
        c = os.path.join(d, "fxai-standard", "scripts", "file_index.py")
        if os.path.isfile(c):
            s = _fi_util.spec_from_file_location("file_index", c)
            m = _fi_util.module_from_spec(s); s.loader.exec_module(m)
            return m
        d = os.path.dirname(d)
    raise RuntimeError("未找到 file_index.py")
fi = _fi_load()
_STD_SCRIPTS = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                             "..", "..", "fxai-standard", "scripts"))
if _STD_SCRIPTS not in sys.path:
    sys.path.insert(0, _STD_SCRIPTS)
import project_assets

# === 剧情 MV 自有规范加载器：总纲规范正文内置程序，经加载器取用 ===
def _story_spec_load():
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "load_story_spec.py")
    s = _fi_util.spec_from_file_location("load_story_spec", p)
    m = _fi_util.module_from_spec(s); s.loader.exec_module(m)
    return m
story_spec = _story_spec_load()

SKILL_ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

CARRIERS = ("场景图实景", "场景图不露脸", "H3动态生成", "单独生图")
PHOTO_WORDS = ("合影", "照片", "相框", "画像", "海报", "封面", "手机屏", "手机屏幕", "电视画面", "镜子")
PHOTO_NOFACE = ("背面", "朝下", "扣着", "扣在", "倒扣", "反扣", "虚化", "边角", "不露脸", "侧放")
GENRE_KEYS = ("sad_love", "warm", "comedy", "action", "suspense", "inspire", "general")

TABLE_HEADS = {
    "意图线": ("线号", "名称", "情绪", "承载意象", "落到镜"),
    "意象链": ("意象", "承载方式", "场景图怎么画", "镜头里怎么演", "落到镜"),
    "场景规划": ("场景号", "场景", "落到镜", "时段", "主光", "关键物件"),
    "镜段规划": ("镜", "时间窗", "场景号", "意图线", "承载意象", "拍数"),
    # 前期需求 → 时间刻度场景的一对一合同：场景设计完成后必须按这张表验收，
    # 防止"歌词换了/场景换了/时间轴挪了"却仍被旧规划放行。
    "需求对位验收": ("镜", "时间窗", "歌词时间轴主意境", "规划场景", "需求目标", "验收判据"),
}
OPT_TABLE_HEADS = {
    "人物时间线": ("阶段", "人物", "年龄", "同一人标识", "外形与服装", "参考图来源"),
}
HEAD_FIELDS = ("内容类型", "主题意图", "一句话故事", "情绪弧", "主角动机")


def _read(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


def _read_json(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def _beats(act):
    return [b.strip() for b in re.split(r"[；;]", act or "") if b.strip()]


def _split_items(s):
    return [x.strip() for x in re.split(r"[、,，/／\s]+", s or "") if x.strip()]


def _ids(s):
    """落到镜：解析 1、4、12 与区间 5-7。"""
    out = set()
    for tok in re.split(r"[、,，\s]+", (s or "").strip()):
        tok = tok.strip()
        if not tok:
            continue
        m = re.fullmatch(r"(\d+)\s*[-~—]\s*(\d+)", tok)
        if m:
            a, b = int(m.group(1)), int(m.group(2))
            out.update(range(min(a, b), max(a, b) + 1))
            continue
        m = re.fullmatch(r"(\d+)", tok)
        if m:
            out.add(int(m.group(1)))
            continue
        return None
    return out


def _table(body, head):
    rows = []
    for ln in (body or "").splitlines():
        ln = ln.strip()
        if not ln.startswith("|"):
            continue
        cells = [c.strip() for c in ln.strip("|").split("|")]
        if not cells or all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
            continue
        rows.append(cells)
    if not rows:
        return None, []
    got = tuple(rows[0][:len(head)])
    return got, [r for r in rows[1:] if any(r)]


def read_blueprint(project):
    """读 总纲.md：返回 {raw, fields, tables, heads}；缺文件返回 None。"""
    p = fi.path(project, "总纲.md")
    if not os.path.isfile(p):
        return None
    text = _read(p)
    fields = {}
    for k in HEAD_FIELDS:
        m = re.search(r"(?m)^-\s*%s[^：:]*[：:]\s*(.+)$" % k, text)
        fields[k] = m.group(1).strip() if m else ""
    secs = {}
    all_heads = dict(TABLE_HEADS)
    all_heads.update(OPT_TABLE_HEADS)
    for b in re.split(r"(?m)^##\s+", text)[1:]:
        first = b.splitlines()[0].strip() if b.splitlines() else ""
        key = next((k for k in all_heads if first.startswith(k)), "")
        if key and key not in secs:
            secs[key] = "\n".join(b.splitlines()[1:])
    tables, heads = {}, {}
    for k, head in all_heads.items():
        heads[k], tables[k] = _table(secs.get(k, ""), head)
    return {"path": p, "raw": text, "fields": fields, "tables": tables, "heads": heads}


def _scene_materials(project):
    """读 场景素材.md：{场景号: img}。"""
    p = fi.path(project, "场景素材.md")
    out = {}
    if not os.path.isfile(p):
        return out
    for b in re.split(r"(?m)^##\s+", _read(p))[1:]:
        first = b.splitlines()[0].strip() if b.splitlines() else ""
        m = re.match(r"素材\s*(\d+)", first)
        if not m:
            continue
        im = re.search(r"(?m)^-\s*img[：:]\s*(.+)$", b)
        out[int(m.group(1))] = im.group(1).strip() if im else ""
    return out


def _scene_list_raw(project):
    p = fi.path(project, "场景清单.md")
    out = {}
    if not os.path.isfile(p):
        return out
    for b in re.split(r"(?m)^###\s+", _read(p))[1:]:
        first = b.splitlines()[0].strip() if b.splitlines() else ""
        m = re.match(r"场景\s*(\d+)", first)
        if m:
            out[int(m.group(1))] = b
    return out


def _parse_shots(project):
    p = fi.path(project, "分镜剧本.md")
    if not os.path.isfile(p):
        return []
    text = _read(p)
    shots = []
    for b in re.split(r"(?m)^##\s+", text)[1:]:
        head_line = b.splitlines()[0].strip() if b.splitlines() else ""
        ref_m = re.search(r"(?m)^引用场景图[：:]\s*(\d+)", b)
        act_m = re.search(r"(?m)^-\s*act[：:]\s*(.+)$", b)
        cam_m = re.search(r"(?m)^-\s*cam[：:]\s*(.+)$", b)
        head_s = re.search(r"(?m)^-\s*head[：:]\s*(.+)$", b)
        img_m = re.search(r"(?m)^-\s*img[：:]\s*(.+)$", b)
        tm = re.search(r"（\s*([\d.]+)\s*s\s*[-~]\s*([\d.]+)\s*s\s*）", head_line)
        shots.append({
            "title": head_line,
            "start": float(tm.group(1)) if tm else None,
            "end": float(tm.group(2)) if tm else None,
            "ref": int(ref_m.group(1)) if ref_m else None,
            "act": act_m.group(1).strip() if act_m else "",
            "cam": cam_m.group(1).strip() if cam_m else "",
            "head": head_s.group(1).strip() if head_s else "",
            "img": img_m.group(1).strip() if img_m else "",
        })
    return shots


def _genre(project):
    p = os.path.join(project, "制作.json")
    if not os.path.isfile(p):
        return "general", {}
    try:
        spec = _read_json(p)
    except Exception:
        return "general", {}
    return (str(spec.get("story_genre") or "general").strip() or "general"), spec


def _timeline(spec):
    """读同一人物跨年龄阶段契约：enabled/person/stages；非时间线叙事返回 None。"""
    t = (spec or {}).get("timeline") or {}
    if not isinstance(t, dict) or not t.get("enabled"):
        return None
    person = str(t.get("person") or "").strip()
    stages = [str(x).strip() for x in (t.get("stages") or []) if str(x).strip()]
    return {"person": person, "stages": stages}


def _print_spec():
    print("=" * 68)
    print("[总纲规划规范] 入口先读规范（每次执行固定从程序加载）")
    print("-" * 68)
    print(story_spec.get("08").rstrip())
    print("=" * 68 + "\n")


def check_blueprint(project, shots=None, materials=None, require_generated=False):
    """返回违规列表；空列表=通过。"""
    errs = []
    bp = read_blueprint(project)
    if bp is None:
        return ["缺 总纲.md——出音乐后先落总导演规划（意图线 / 意象链 / 道具承载 / 场景规划 / 镜段规划），再写场景素材与分镜"]
    if shots is None:
        shots = _parse_shots(project)
    if materials is None:
        materials = _scene_materials(project)
    if not shots:
        return ["总纲对账缺 分镜剧本.md（或分镜为空）"]
    n = len(shots)
    genre, spec = _genre(project)
    f = bp["fields"]

    for k in HEAD_FIELDS:
        if not f.get(k):
            errs.append("总纲 缺抬头字段「%s」" % k)
    gv = f.get("内容类型") or ""
    gm = re.match(r"\s*([A-Za-z_]+)", gv)
    if gv and (not gm or gm.group(1) != genre):
        errs.append("总纲 内容类型「%s」≠ 制作.json story_genre「%s」" % (gv, genre))
    if genre not in GENRE_KEYS:
        errs.append("制作.json story_genre「%s」不在类型表（%s）" % (genre, "/".join(GENRE_KEYS)))
    arc = [x.strip() for x in re.split(r"→|->|=>", f.get("情绪弧") or "") if x.strip()]
    if f.get("情绪弧") and len(arc) < 3:
        errs.append("总纲 情绪弧只有 %d 段——用「→」串起 ≥3 段情绪" % len(arc))

    for k, head in TABLE_HEADS.items():
        got = bp["heads"].get(k)
        if got is None:
            errs.append("总纲 缺「## %s」表" % k)
        elif tuple(got) != head:
            errs.append("总纲「%s」表头应为 | %s |" % (k, " | ".join(head)))

    # 人物时间线：仅同一人物跨年龄阶段叙事（制作.json timeline.enabled）时强制。
    tl = _timeline(spec)
    if tl is not None:
        t_head = bp["heads"].get("人物时间线")
        if t_head is None:
            errs.append("总纲 缺「## 人物时间线」表——制作.json timeline.enabled=true 须逐年龄阶段登记")
        elif tuple(t_head) != OPT_TABLE_HEADS["人物时间线"]:
            errs.append("总纲「人物时间线」表头应为 | %s |" % " | ".join(OPT_TABLE_HEADS["人物时间线"]))
        else:
            rows = bp["tables"].get("人物时间线") or []
            if len(rows) < 2:
                errs.append("总纲 人物时间线只有 %d 个阶段——同一人物跨年龄阶段至少 2 段" % len(rows))
            seen_stage = set()
            for r in rows:
                if len(r) < 6:
                    errs.append("总纲 人物时间线行字段不足：%s" % "｜".join(r))
                    continue
                stage, who, age, same, look, refsrc = r[:6]
                if not stage or not who or not age or not same or not look:
                    errs.append("总纲 人物时间线「%s」阶段/人物/年龄/同一人标识/外形与服装须齐备" % (stage or "?"))
                if stage in seen_stage:
                    errs.append("总纲 人物时间线阶段「%s」重复" % stage)
                seen_stage.add(stage)
                if tl["person"] and same != tl["person"]:
                    errs.append("总纲 人物时间线「%s」同一人标识「%s」≠ 制作.json timeline.person「%s」"
                                % (stage, same, tl["person"]))
                if tl["stages"] and stage not in tl["stages"]:
                    errs.append("总纲 人物时间线阶段「%s」未在 制作.json timeline.stages 登记" % stage)
                if refsrc and not re.search(r"[/\\]|\.(png|jpg|jpeg|webp)$", refsrc, re.I):
                    errs.append("总纲 人物时间线「%s」参考图来源「%s」须为服务端相对路径或留空（留空=直接生成）"
                                % (stage, refsrc))
            if tl["stages"] and seen_stage != set(tl["stages"]):
                miss = sorted(set(tl["stages"]) - seen_stage)
                if miss:
                    errs.append("总纲 人物时间线缺阶段 %s（制作.json timeline.stages 已登记）" % "、".join(miss))

    # 意象链
    names = {}
    for r in bp["tables"].get("意象链") or []:
        if len(r) < 5:
            errs.append("总纲 意象链行字段不足：%s" % "｜".join(r))
            continue
        nm, carrier, how_scene, how_shot, to_shots = r[0], r[1], r[2], r[3], r[4]
        if not nm:
            errs.append("总纲 意象链有一行缺意象名")
            continue
        if nm in names:
            errs.append("总纲 意象链「%s」重复登记" % nm)
        if carrier not in CARRIERS:
            errs.append("总纲 意象链「%s」承载方式「%s」不在四选一（%s）" % (nm, carrier, " / ".join(CARRIERS)))
        if not how_scene:
            errs.append("总纲 意象链「%s」缺「场景图怎么画」" % nm)
        if not how_shot:
            errs.append("总纲 意象链「%s」缺「镜头里怎么演」" % nm)
        ids = _ids(to_shots)
        if not ids:
            errs.append("总纲 意象链「%s」缺「落到镜」" % nm)
            ids = set()
        bad = sorted(i for i in ids if i < 1 or i > n)
        if bad:
            errs.append("总纲 意象链「%s」落到镜 %s 超出分镜范围 1..%d" % (nm, bad, n))
        names[nm] = {"carrier": carrier, "shots": ids, "how_scene": how_scene, "how_shot": how_shot}
    if len(names) < 2:
        errs.append("总纲 意象链只有 %d 条——贯穿全片的关键物件 ≥2 条" % len(names))

    # 意图线
    lines = {}
    for r in bp["tables"].get("意图线") or []:
        if len(r) < 5:
            errs.append("总纲 意图线行字段不足：%s" % "｜".join(r))
            continue
        lid, nm, emo, imgs, to_shots = r[0], r[1], r[2], r[3], r[4]
        if not re.fullmatch(r"[A-Za-z]{1,2}\d+", lid or ""):
            errs.append("总纲 意图线线号「%s」形如 I1" % lid)
        if lid in lines:
            errs.append("总纲 意图线线号「%s」重复" % lid)
        if not nm or not emo:
            errs.append("总纲 意图线「%s」缺名称或情绪" % lid)
        for it in _split_items(imgs):
            if names and it not in names:
                errs.append("总纲 意图线「%s」承载意象「%s」未在意象链登记" % (lid, it))
        if not _split_items(imgs):
            errs.append("总纲 意图线「%s」缺承载意象" % lid)
        ids = _ids(to_shots)
        if not ids:
            errs.append("总纲 意图线「%s」缺落到镜" % lid)
            ids = set()
        bad = sorted(i for i in ids if i < 1 or i > n)
        if bad:
            errs.append("总纲 意图线「%s」落到镜 %s 超出分镜范围 1..%d" % (lid, bad, n))
        lines[lid] = {"name": nm, "shots": ids}
    if len(lines) < 3:
        errs.append("总纲 意图线只有 %d 条——全片意图 ≥3 条" % len(lines))

    # 场景规划
    plan_scenes = {}
    for r in bp["tables"].get("场景规划") or []:
        if len(r) < 6:
            errs.append("总纲 场景规划行字段不足：%s" % "｜".join(r))
            continue
        sid, sname, to_shots, when, light, objs = r[0], r[1], r[2], r[3], r[4], r[5]
        if not re.fullmatch(r"\d+", sid or ""):
            errs.append("总纲 场景规划场景号「%s」须为数字" % sid)
            continue
        sid = int(sid)
        if sid in plan_scenes:
            errs.append("总纲 场景规划 场景%d 重复" % sid)
        if not sname or not when or not light or not objs:
            errs.append("总纲 场景规划 场景%d 缺场景名 / 时段 / 主光 / 关键物件" % sid)
        plan_scenes[sid] = _ids(to_shots) or set()
    if set(plan_scenes) != set(materials):
        miss = sorted(set(materials) - set(plan_scenes))
        extra = sorted(set(plan_scenes) - set(materials))
        if miss:
            errs.append("总纲 场景规划 缺场景%s（场景素材里有）" % "、".join(str(x) for x in miss))
        if extra:
            errs.append("总纲 场景规划 场景%s 在场景素材里没有对应素材" % "、".join(str(x) for x in extra))
    for sid, ids in plan_scenes.items():
        real = set(i for i, s in enumerate(shots, 1) if s["ref"] == sid)
        if ids != real:
            errs.append("总纲 场景规划 场景%d 落到镜 %s ≠ 分镜实际引用 %s"
                        % (sid, sorted(ids), sorted(real)))

    # 镜段规划（与分镜逐镜对账）
    plan_shots = {}
    for r in bp["tables"].get("镜段规划") or []:
        if len(r) < 6:
            errs.append("总纲 镜段规划行字段不足：%s" % "｜".join(r))
            continue
        sn, tw, ref, lid, imgs, beats = r[0], r[1], r[2], r[3], r[4], r[5]
        if not re.fullmatch(r"\d+", sn or ""):
            errs.append("总纲 镜段规划镜号「%s」须为数字" % sn)
            continue
        sn = int(sn)
        if sn in plan_shots:
            errs.append("总纲 镜段规划 镜%d 重复" % sn)
        plan_shots[sn] = {"tw": tw, "ref": ref, "line": lid, "imgs": _split_items(imgs), "beats": beats}
    if len(plan_shots) != n:
        errs.append("总纲 镜段规划有 %d 镜 ≠ 分镜剧本 %d 镜——逐镜对账，镜数须一致" % (len(plan_shots), n))
    scene_raw = _scene_list_raw(project)
    for i, s in enumerate(shots, 1):
        ps = plan_shots.get(i)
        if ps is None:
            errs.append("总纲 镜段规划缺 镜%d" % i)
            continue
        tm = re.match(r"\s*([\d.]+)\s*s?\s*[-~]\s*([\d.]+)\s*s?\s*$", ps["tw"] or "")
        if not tm:
            errs.append("总纲 镜段规划 镜%d 时间窗「%s」须写 起-止 秒" % (i, ps["tw"]))
        elif s["start"] is not None and s["end"] is not None:
            a, b = float(tm.group(1)), float(tm.group(2))
            if abs(a - s["start"]) > 0.06 or abs(b - s["end"]) > 0.06:
                errs.append("总纲 镜段规划 镜%d 时间窗 %.2f-%.2f ≠ 分镜 %.2f-%.2f"
                            % (i, a, b, s["start"], s["end"]))
        if not re.fullmatch(r"\d+", ps["ref"] or "") or int(ps["ref"]) != (s["ref"] or -1):
            errs.append("总纲 镜段规划 镜%d 场景号「%s」≠ 分镜引用场景图 %s" % (i, ps["ref"], s["ref"]))
        ln = lines.get(ps["line"])
        if ln is None:
            errs.append("总纲 镜段规划 镜%d 意图线「%s」未在意图线表登记" % (i, ps["line"]))
        elif i not in ln["shots"]:
            errs.append("总纲 镜段规划 镜%d 意图线「%s」的落到镜未含本镜" % (i, ps["line"]))
        if not ps["imgs"]:
            errs.append("总纲 镜段规划 镜%d 缺承载意象" % i)
        body = " ".join([s["act"], s["cam"], s["head"], s["img"]])
        scene_text = (materials.get(s["ref"]) or "") + " " + (scene_raw.get(s["ref"]) or "")
        for it in ps["imgs"]:
            ent = names.get(it)
            if ent is None:
                errs.append("总纲 镜段规划 镜%d 承载意象「%s」未在意象链登记" % (i, it))
                continue
            if i not in ent["shots"]:
                errs.append("总纲 镜段规划 镜%d 承载意象「%s」的落到镜未含本镜" % (i, it))
            if it not in body and it not in scene_text:
                errs.append("总纲 镜段规划 镜%d 承载意象「%s」在本镜画面与场景里都找不到——落到实景" % (i, it))
        if not re.fullmatch(r"\d+", ps["beats"] or ""):
            errs.append("总纲 镜段规划 镜%d 拍数「%s」须为数字" % (i, ps["beats"]))
        elif int(ps["beats"]) != len(_beats(s["act"])):
            errs.append("总纲 镜段规划 镜%d 拍数 %s ≠ 分镜 act 实际 %d 拍"
                        % (i, ps["beats"], len(_beats(s["act"]))))

    # 需求对位验收：前期规划的需求目标/歌词意境/场景，必须在时间刻度上逐镜锁定。
    # 这条不是文档要求：总纲门禁与场景设计门禁都读同一张表执行，缺表/错行即拒发。
    align = bp["tables"].get("需求对位验收") or []
    if len(align) != n:
        errs.append("总纲 需求对位验收有 %d 行 ≠ 分镜 %d 镜——每镜必须有一行前期需求对位合同"
                    % (len(align), n))
    seen_align = set()
    for r in align:
        if len(r) < 6:
            errs.append("总纲 需求对位验收行字段不足：%s" % "｜".join(r))
            continue
        sn, tw, lyric_goal, scene_no, demand, criterion = r[:6]
        if not re.fullmatch(r"\d+", sn or ""):
            errs.append("总纲 需求对位验收镜号「%s」须为数字" % sn)
            continue
        sn = int(sn)
        if sn in seen_align:
            errs.append("总纲 需求对位验收 镜%d 重复" % sn)
        seen_align.add(sn)
        if sn < 1 or sn > n:
            errs.append("总纲 需求对位验收 镜%d 超出分镜范围 1..%d" % (sn, n))
            continue
        s = shots[sn - 1]
        ps = plan_shots.get(sn) or {}
        tm = re.match(r"\s*([\d.]+)\s*s?\s*[-~]\s*([\d.]+)\s*s?\s*$", tw or "")
        if not tm:
            errs.append("总纲 需求对位验收 镜%d 时间窗「%s」须写 起-止 秒" % (sn, tw))
        else:
            a, b = float(tm.group(1)), float(tm.group(2))
            sa = s["start"] if s["start"] is not None else -1.0
            sb = s["end"] if s["end"] is not None else -1.0
            if abs(a - sa) > 0.06 or abs(b - sb) > 0.06:
                errs.append("总纲 需求对位验收 镜%d 时间窗 %s ≠ 分镜 %.2f-%.2f"
                            % (sn, tw, sa, sb))
            if ps.get("tw") and tw.replace(" ", "") != ps["tw"].replace(" ", ""):
                errs.append("总纲 需求对位验收 镜%d 时间窗「%s」≠ 镜段规划「%s」"
                            % (sn, tw, ps["tw"]))
        if not re.fullmatch(r"\d+", scene_no or "") or int(scene_no) != (s["ref"] or -1):
            errs.append("总纲 需求对位验收 镜%d 规划场景「%s」≠ 分镜实际场景%s"
                        % (sn, scene_no, s["ref"]))
        if not lyric_goal:
            errs.append("总纲 需求对位验收 镜%d 缺「歌词时间轴主意境」" % sn)
        if not demand:
            errs.append("总纲 需求对位验收 镜%d 缺「需求目标」" % sn)
        elif demand not in {v["name"] for v in lines.values()}:
            errs.append("总纲 需求对位验收 镜%d 需求目标「%s」未在意图线名称登记——"
                        "验收必须回到前期规划的目标" % (sn, demand))
        if not criterion:
            errs.append("总纲 需求对位验收 镜%d 缺「验收判据」" % sn)
        else:
            body = " ".join([s["act"], s["cam"], s["head"], s["img"]])
            scene_text = (materials.get(s["ref"]) or "") + " " + (scene_raw.get(s["ref"]) or "")
            toks = [x for x in _split_items(criterion) if x]
            if toks and not any(x in body or x in scene_text for x in toks):
                errs.append("总纲 需求对位验收 镜%d 判据「%s」未落在本镜画面/场景里——"
                            "前期目标不能只写在表里" % (sn, criterion))

    # 意图线落到镜并集覆盖全片
    if lines:
        cov = set()
        for v in lines.values():
            cov |= v["shots"]
        lack = sorted(set(range(1, n + 1)) - cov)
        if lack:
            errs.append("总纲 意图线落到镜未覆盖 镜%s——每镜挂一条意图线" % lack)

    # 承载与落点对账（照片级道具前期定死由谁承载）
    for nm, ent in names.items():
        carrier, ids = ent["carrier"], ent["shots"]
        if not ids:
            continue
        first = min(ids)
        if first < 1 or first > n:
            continue
        ref = shots[first - 1]["ref"]
        img = materials.get(ref, "")
        if carrier == "场景图实景":
            if any(w in nm for w in PHOTO_WORDS):
                errs.append("总纲 意象链「%s」是带人脸的物件，承载写「场景图实景」会画出陌生人脸——改「场景图不露脸」「H3动态生成」或「单独生图」"
                            % nm)
            elif nm not in img:
                errs.append("总纲 意象链「%s」承载=场景图实景，但场景%d 素材 img 没写这件物件" % (nm, ref))
        elif carrier == "场景图不露脸":
            if nm not in img:
                errs.append("总纲 意象链「%s」承载=场景图不露脸，但场景%d 素材 img 没写这件物件" % (nm, ref))
            elif not any(w in img for w in PHOTO_NOFACE):
                errs.append("总纲 意象链「%s」承载=场景图不露脸，但场景%d 素材 img 缺不露脸写法（背面/朝下扣着/虚化/边角）"
                            % (nm, ref))
        elif carrier == "H3动态生成":
            if nm not in img:
                errs.append("总纲 意象链「%s」承载=H3动态生成，场景%d 素材 img 仍须画到这件道具（不露脸）" % (nm, ref))
            elif not any(w in img for w in PHOTO_NOFACE):
                errs.append("总纲 意象链「%s」承载=H3动态生成，场景%d 素材 img 须不露脸（背面/朝下扣着/虚化）"
                            % (nm, ref))
            pat = re.compile(r"(?:%s|照片|合影)(?:上|里)(?:是|有)[^。；]*<Subject\s*\d+>" % re.escape(nm))
            hit = [i for i in sorted(ids)
                   if 1 <= i <= n and pat.search(" ".join([shots[i - 1]["act"], shots[i - 1]["cam"], shots[i - 1]["head"]]))]
            if not hit:
                errs.append("总纲 意象链「%s」承载=H3动态生成，但落到镜 %s 没有一镜写清「%s上是 <Subject N> 与 <Subject M>…」"
                            % (nm, sorted(ids), nm))
        elif carrier == "单独生图":
            decls = [p for p in (spec.get("prop") or [])
                     if isinstance(p, dict) and (p.get("blueprint") == nm
                         or nm in str(p.get("name") or "") or str(p.get("name") or "") in nm)]
            if not decls:
                errs.append("总纲 意象链「%s」承载=单独生图，但 制作.json prop 未登记该道具——道具图节点前必须先登记 name/blueprint/mode"
                            % nm)
            if any(w in nm for w in PHOTO_WORDS):
                for p in decls:
                    if not p.get("photo_prop"):
                        errs.append("总纲 意象链「%s」是照片级道具，制作.json prop「%s」须写 photo_prop=true"
                                    % (nm, p.get("name")))
                    refs = [x for x in str(p.get("role") or "").split(",") if x.strip()]
                    if len(refs) < 2:
                        errs.append("总纲 意象链「%s」是带男女主身份的照片道具，制作.json prop「%s」的 role 须登记两张人物参考图（按 <image1>/<image2> 顺序）"
                                    % (nm, p.get("name")))
            if require_generated:
                props = spec.get("prop_rels") or {}
                keys = list(props) if isinstance(props, dict) else [str(x) for x in props]
                has_prop = any(nm in k or k in nm or any(
                    p.get("name") and str(p.get("name")) in k for p in decls) for k in keys if k)
                cached = project_assets.get(project, "prop_rels")
                imgdir = os.path.join(project, "图片")
                has_png = os.path.isdir(imgdir) and any(
                    fn.lower().endswith((".png", ".jpg")) and ("道具" in fn or nm in fn) for fn in os.listdir(imgdir))
                if not (has_prop or cached or has_png):
                    errs.append("总纲 意象链「%s」承载=单独生图，但道具图节点未生成：prop_rels 未登记且 图片/ 无该道具图" % nm)

    # 场景素材 img 里每件带人脸的物件都在意象链登记
    for sid in sorted(materials):
        img = materials[sid] or ""
        for w in PHOTO_WORDS:
            if w in img:
                registered = any(w in nm or nm in w for nm in names)
                if not registered:
                    registered = any(
                        w in str(p.get("name") or "") or w in str(p.get("blueprint") or "")
                        for p in (spec.get("prop") or []) if isinstance(p, dict))
                if not registered:
                    errs.append("场景素材 场景%d img 含带人脸的物件「%s」——先在总纲·意象链或 制作.json prop 登记它的承载方式" % (sid, w))
                break
    return errs


def main():
    ap = argparse.ArgumentParser(description="剧情 MV 总纲（总导演 / 规划线）门禁")
    ap.add_argument("project", help="项目目录")
    ap.add_argument("--no-spec", action="store_true", help="跳过规范原文输出")
    args = ap.parse_args()
    if not os.path.isdir(args.project):
        print("项目目录不存在：%s" % args.project, file=sys.stderr)
        return 2
    try:
        if not args.no_spec:
            _print_spec()
        errs = check_blueprint(args.project)
    except RuntimeError as e:
        print(str(e), file=sys.stderr)
        return 2
    if errs:
        print("[总纲门禁] 未通过：")
        for e in errs:
            print("  - " + e)
        return 1
    bp = read_blueprint(args.project)
    print("[总纲门禁] 通过：意图线 %d 条 / 意象链 %d 条 / 场景 %d 个 / 镜段 %d 镜；内容类型=%s；承载落点一致，分镜逐镜对账一致"
          % (len(bp["tables"].get("意图线") or []), len(bp["tables"].get("意象链") or []),
             len(bp["tables"].get("场景规划") or []), len(bp["tables"].get("镜段规划") or []),
             _genre(args.project)[0]))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
