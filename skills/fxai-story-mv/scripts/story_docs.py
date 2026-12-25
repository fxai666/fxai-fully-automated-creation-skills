# -*- coding: utf-8 -*-
"""剧情 MV 前期文档合成器（程序即规则，通用入口）。

输入（唯一真相源）：
  · 分镜骨架.json        —— engine_duration.plan_scene 按 歌词时间轴.json 真实发声窗生成，
                            决定镜数、逐镜时间窗、歌词归镜与场景组，禁止手写覆盖；
  · assets/分镜设计.json —— 创作层消化创意供料（创意方案包/产线派单卡）后的逐镜表演/镜头/
                            光影/承接设计，按骨架镜序一一对应，数量不等即拒发。

输出：总纲.md / 故事线.md / 场景素材.md / 分镜剧本.md（经 file_index 映射）。
用法：python story_docs.py <项目目录>
"""
import json
import os
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
_HERE = os.path.dirname(os.path.abspath(__file__))
_STD = os.path.normpath(os.path.join(_HERE, "..", "..", "fxai-standard", "scripts"))
for _p in (_HERE, _STD):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import file_index as fi


def _read(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _write(project, name, text):
    p = fi.path(project, name, writing=True)
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(text.rstrip() + "\n")
    return p


def _ids(xs):
    return "、".join(str(x) for x in sorted(set(xs)))


def _tw(a, b):
    return "%.2f-%.2f" % (a, b)


def _lyrics_for(shot, lines):
    """严格按骨架 lyric_ids 取歌词，不按中点回填。"""
    ids = shot.get("lyric_ids") or []
    return " / ".join(str(lines[i - 1]["text"]).strip() for i in ids
                      if 1 <= i <= len(lines)) or "（无唱词）"


def run(project):
    sk_path = os.path.join(project, "分镜骨架.json")
    ds_path = os.path.join(project, "assets", "分镜设计.json")
    tl_path = os.path.join(project, "歌词时间轴.json")
    for p in (sk_path, ds_path, tl_path):
        if not os.path.isfile(p):
            raise RuntimeError("缺必需输入：%s" % p)
    sk = _read(sk_path)
    ds = _read(ds_path)
    tl = _read(tl_path)
    shots = sk.get("shots") or []
    lines = tl.get("lyric_lines") or []
    design = ds.get("shots") or []
    if len(shots) != len(design):
        raise RuntimeError("分镜设计 %d 镜 ≠ 分镜骨架 %d 镜——须按骨架逐镜对齐，禁止手写覆盖"
                           % (len(design), len(shots)))
    if (sk.get("info") or {}).get("algorithm") != "lyric_window_dp":
        raise RuntimeError("分镜骨架非 lyric_window_dp 产物——须先跑 story_scene_design.py --skeleton")
    n = len(shots)
    lyrics = [_lyrics_for(s, lines) for s in shots]
    intent = ds["intent"]
    line_by_id = {x["id"]: x["name"] for x in intent}
    scenes = ds["scenes"]
    group_ref = {int(k): int(v) for k, v in ds["scene_ref_of_group"].items()}
    for i, (s, d) in enumerate(zip(shots, design), 1):
        ref = d["ref"]
        if str(ref) not in scenes:
            raise RuntimeError("段 %d 引用场景%d 不在分镜设计 scenes 中" % (i, ref))
        if s["start"] is None or s["end"] is None:
            raise RuntimeError("骨架段 %d 缺时间窗" % i)
        for k in ("act", "cam", "camf", "img", "sdesc", "carry"):
            if not str(d.get(k) or "").strip():
                raise RuntimeError("段 %d 分镜设计缺 %s" % (i, k))
        for nm in d["carry"]:
            if nm not in [x["name"] for x in ds["imagery"]]:
                raise RuntimeError("段 %d 承载意象「%s」未在意象链登记" % (i, nm))
        if d["line"] not in line_by_id:
            raise RuntimeError("段 %d 意图线 %s 未在 intent 登记" % (i, d["line"]))
        if "；" not in d["act"]:
            raise RuntimeError("段 %d act 未按「；」分拍" % i)

    # 1. 总纲
    bp = ["# 总纲 · %s" % ds["song"], "",
          "- 内容类型：%s" % ds["genre"],
          "- 主题意图：%s" % ds["theme"],
          "- 一句话故事：%s" % ds["one_liner"],
          "- 情绪弧：%s" % ds["emotion_arc"],
          "- 主角动机：%s" % ds["motivation"], "",
          "## 意图线", "| 线号 | 名称 | 情绪 | 承载意象 | 落到镜 |", "|---|---|---|---|---|"]
    for x in intent:
        hit = [i for i, d in enumerate(design, 1) if d["line"] == x["id"]]
        if not hit:
            raise RuntimeError("意图线 %s 未落到任何镜" % x["id"])
        bp.append("| %s | %s | %s | %s | %s |" % (
            x["id"], x["name"], x["emotion"], x["imagery"], _ids(hit)))
    bp += ["", "## 意象链", "| 意象 | 承载方式 | 场景图怎么画 | 镜头里怎么演 | 落到镜 |", "|---|---|---|---|---|"]
    for x in ds["imagery"]:
        hit = [i for i, d in enumerate(design, 1) if x["name"] in d["carry"]]
        if not hit:
            raise RuntimeError("意象「%s」未落到任何镜" % x["name"])
        bp.append("| %s | %s | %s | %s | %s |" % (
            x["name"], x["carrier"], x["scene_draw"], x["shot_act"], _ids(hit)))
    bp += ["", "## 场景规划", "| 场景号 | 场景 | 落到镜 | 时段 | 主光 | 关键物件 |", "|---|---|---|---|---|---|"]
    for no in sorted(scenes, key=lambda x: int(x)):
        sc = scenes[no]
        hit = [i for i, d in enumerate(design, 1) if str(d["ref"]) == str(no)]
        if not hit:
            raise RuntimeError("场景%s 未落到任何镜" % no)
        bp.append("| %s | %s | %s | %s | %s | %s |" % (
            no, sc["name"], _ids(hit), sc["when"], sc["light"], sc["objects"]))
    bp += ["", "## 镜段规划", "| 镜 | 时间窗 | 场景号 | 意图线 | 承载意象 | 拍数 |", "|---|---|---|---|---|---|"]
    for i, (s, d) in enumerate(zip(shots, design), 1):
        bp.append("| %d | %s | %d | %s | %s | %d |" % (
            i, _tw(s["start"], s["end"]), d["ref"], d["line"], "、".join(d["carry"]),
            len([b for b in d["act"].split("；") if b.strip()])))
    bp += ["", "## 需求对位验收", "| 镜 | 时间窗 | 歌词时间轴主意境 | 规划场景 | 需求目标 | 验收判据 |", "|---|---|---|---|---|---|"]
    for i, (s, d) in enumerate(zip(shots, design), 1):
        bp.append("| %d | %s | %s | %d | %s | %s |" % (
            i, _tw(s["start"], s["end"]), lyrics[i - 1], d["ref"],
            line_by_id[d["line"]], "、".join(x.strip() for x in d["imgs"].split("、"))))
    _write(project, "总纲.md", "\n".join(bp))

    # 2. 故事线
    sl = ["# 故事线 · %s" % ds["song"], "",
          "- 主场景：%s" % ds["main_scene"],
          "- 人物：%s" % ds["cast"],
          "- 情绪弧：%s" % ds["emotion_arc"], "",
          "## 叙事推进"]
    for i, line in enumerate(ds["storyline"], 1):
        sl.append("%d. %s" % (i, line))
    sl += ["", "## 轴线与连续性", "- %s" % ds["axis"],
           "- 每段场景组内的相邻镜开 relay 续接，head 逐字承接上镜末拍；同一主体在一条续接链内只入场一次。"]
    _write(project, "故事线.md", "\n".join(sl))

    # 3. 场景素材（英文冒号字段供 gen_scene / load_storyboard 解析）
    mat = ["# 场景素材 · %s" % ds["song"], ""]
    for no in sorted(scenes, key=lambda x: int(x)):
        sc = scenes[no]
        mat += ["## 素材 %s · %s" % (no, sc["name"]), "",
                "- img: %s" % sc["img"], "- cam: %s" % sc["cam"], ""]
    _write(project, "场景素材.md", "\n".join(mat))

    # 4. 分镜剧本
    sb = ["# 分镜剧本 · %s" % ds["song"], ""]
    for i, (s, d) in enumerate(zip(shots, design), 1):
        tw = _tw(s["start"], s["end"])
        crit = "、".join(x.strip() for x in d["imgs"].split("、"))
        sb += [
            "## 分镜%d｜%s（%ss - %ss）" % (i, scenes[str(d["ref"])]["name"],
                                        "%.2f" % s["start"], "%.2f" % s["end"]),
            "引用场景图：%d" % d["ref"],
            "- scene_group: %d" % s["scene_index"],
            "- img: %s" % d["img"],
            "- sdesc: %s" % d["sdesc"],
            "- act: %s" % d["act"],
            "- cam: %s" % d["cam"],
            "- camf: %s" % d["camf"],
            "- head: %s" % (d.get("head") or "开场建场，无上镜承接"),
            "- relay: %s" % ("true" if d.get("relay") else "false"),
            "歌词意象：%s" % lyrics[i - 1],
            "### 需求对位验收",
            "| 镜 | 时间窗 | 歌词主意境 | 规划场景 | 需求目标 | 验收判据 |",
            "|---|---|---|---|---|---|",
            "| %d | %s | %s | %d | %s | %s |" % (
                i, tw, lyrics[i - 1], d["ref"], line_by_id[d["line"]], crit),
            ""]
    _write(project, "分镜剧本.md", "\n".join(sb))
    print("[文档合成] 已按骨架 %d 镜生成 总纲/故事线/场景素材/分镜剧本" % n)
    return 0


if __name__ == "__main__":
    sys.exit(run(sys.argv[1] if len(sys.argv) > 1 else os.getcwd()))
