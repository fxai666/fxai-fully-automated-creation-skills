# -*- coding: utf-8 -*-
"""渲染期纯工具函数（从 produce_song.py 原样抽取，零改动）。
仅含：项目文件解析、道具规划/落盘、场景清单、场景验收、归档、穿搭门禁、分镜读取等纯工具。
不含任何音乐/角色/场景/渲染的生成行为，也不 import 含音乐的 produce_song——
供角色生成/道具生成/场景生成三个独立入口安全复用。
"""
import os
import sys
import re
import json
import shutil
import hashlib
import datetime
import importlib.util as _fi_util

_HERE = os.path.dirname(os.path.abspath(__file__))
_STD = os.path.dirname(_HERE)
for _p in (_HERE, os.path.join(_STD, "fxai-common"),
           os.path.join(_STD, "fxai-standard", "scripts")):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import bilingual_guard as _bi
import project_assets

def cn(n):
    """场景/镜号转文件名序号：本包统一用阿拉伯数字（与 mv_config.cn 一致）。"""
    return str(int(n))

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

def _md_slug(s):
    """歌名 → 适合做 ComfyUI 子目录名的 ASCII slug（中文名自动退化为稳定短哈希）。"""
    t = re.sub(r"[^0-9A-Za-z_-]", "", s)
    return t or ("s" + hashlib.md5(s.encode("utf-8")).hexdigest()[:6])


def parse_md_sections(md):
    """解析 Markdown 的 ## 段落 → {段名: 正文}"""
    out, cur, buf = {}, None, []
    for line in md.splitlines():
        if line.startswith("## "):
            if cur is not None:
                out[cur] = "\n".join(buf).strip()
            cur = line[3:].strip()
            buf = []
        elif cur is not None:
            buf.append(line)
    if cur is not None:
        out[cur] = "\n".join(buf).strip()
    return out


def parse_md_blocks(md, heading):
    """解析 `## <heading> N｜名称` 块 → [{index, name, lyric, img, sdesc, cam, camf, act}]"""
    blocks, cur = [], None
    for line in md.splitlines():
        if line.startswith("## " + heading):
            cur = {"_h": line}
            blocks.append(cur)
            continue
        if cur is None:
            continue
        s = line.strip()
        if s.startswith("歌词意象："):
            cur["lyric"] = s[len("歌词意象："):].strip()
        elif s.startswith("- ") and ":" in s:
            k, v = s[2:].split(":", 1)
            cur[k.strip()] = v.strip()
    out = []
    for i, b in enumerate(blocks, 1):
        name = b["_h"].split("｜", 1)[1].split("（")[0].strip() if "｜" in b["_h"] else ""
        item = {"index": i, "name": name, "lyric": b.get("lyric", "")}
        for k in ("img", "sdesc", "cam", "camf", "act"):
            if k in b:
                item[k] = b[k]
        out.append(item)
    return out


def _read_text(path):
    raw = open(path, "rb").read()
    return raw.decode("utf-8-sig", errors="replace")


_PROP_LEX = {
    "剑": "一柄窄刃长剑，剑身有云纹浮雕，木质剑柄缠麻绳",
    "箫": "一支竹制洞箫，管身素净，尾端有流苏",
    "笛": "一支横笛，竹管本色，无漆",
    "琴": "一张七弦古琴，木胎深褐，弦色微白",
    "伞": "一把油纸伞，伞面米白带淡墨纹",
    "灯": "一盏纸灯笼，竹骨糊纸，内里透暖光",
    "烛": "一支白烛，烛身微融，铜台承托",
    "酒盏": "一只青瓷酒盏，釉色青灰，盏口微侈",
    "杯": "一只素白瓷杯，器形简洁",
    "扇": "一柄折扇，扇面素绢",
    "纸笺": "一张素色纸笺，边缘微卷，墨迹未干",
    "书卷": "一卷线装书卷，纸色泛黄",
    "舟": "一叶小舟，木壳素色，无帆",
    "棋盘": "一方木制棋盘，格线深墨",
    "玉佩": "一块白玉佩，形制温润，系朱绳",
    "铃": "一只铜铃，表皮有旧痕",
    "花枝": "一枝带露花枝，花色浅淡",
}


_PROP_MODES = ("ref", "embed")


def _write_prop_md(song_dir, props, cands=None, hand=False, cap_ref=3, cap_embed=2):
    """道具清单落盘（两种模式都走这里，手写配置也出清单，不留「程序不产文档」的孤岛）。"""
    cands = cands or {}
    props = props or []
    n_ref = len([p for p in props if p.get("mode") == "ref"])
    n_emb = len([p for p in props if p.get("mode") == "embed"])
    lines = ["# 道具清单 · 两种模式\n",
             "> 按**使用范围**分流，不按道具种类：\n"
             "> - **贯穿多场景**（≥2 个场景都要用同一件）→ 单独生成纯白静物参考图，"
             "按段作为额外参考图传入 multiref，保形制跨场景一致；\n"
             "> - **只本场景用**（下一个场景不用）→ 描述拼进该场景 img 提示词，随场景图一起画进去。\n"
             "> 上限：独立参考图 %d 件、嵌入场景 %d 件；唱词意象只登记不生图；"
             "%s。\n\n" % (cap_ref, cap_embed,
                          "本清单来自 制作.json 手写配置（手写优先，程序不覆盖）" if hand
                          else "手写 制作.json 的 prop 优先")]
    if props:
        lines.append("| 模式 | 道具 | 段号 | 所属场景 | 依据 | 描述 |\n|---|---|---|---|---|---|\n")
        for p in props:
            lines.append("| %s | %s | %s | %s | %s | %s |\n" % (
                "独立参考图" if p.get("mode") == "ref" else "画进场景图",
                p.get("name", ""),
                "、".join(str(x) for x in (p.get("segs") or [])) or "-",
                p.get("scene_ref") or "跨场景",
                p.get("why", "-") or "-", p.get("desc", "") or ""))
    else:
        lines.append("（本片无需道具：动作与场景描述里都没有实体道具。）\n")
    if cands:
        lines.append("\n## 仅唱词提及（不采纳，仅记录）\n\n")
        for name, segs in sorted(cands.items()):
            lines.append("- %s：段%s —— 歌词意象，未进动作，不生图\n"
                         % (name, "、".join(str(x) for x in segs)))
    with open(fi.path(song_dir, "道具清单.md"), "w", encoding="utf-8") as f:
        f.write("".join(lines))
    return n_ref, n_emb


def plan_props(SCENES, spec, song_dir):
    """设计期道具规划：产出 道具清单.md，返回 props 列表（含 mode / scene_ref / segs）。

    mode="ref"   → 独立生成参考图（跨场景贯穿，按段传入 multiref）
    mode="embed" → 拼进所属场景的 img 提示词，随场景图生成
    返回项在 制作.json 的 prop 结构上扩展 mode/scene_ref/segs，其余字段供 resolve_prop_rels 用。
    """
    hand = spec.get("prop") or []
    if hand:
        # 手写项缺 mode 时按 scene_ref 是否给出推断：给了场景 → embed，没给 → ref
        fixed = []
        for p in hand:
            q = dict(p)
            q.setdefault("mode", "embed" if q.get("scene_ref") else "ref")
            # 白名单：道具只有两种存在方式，写别的值不静默兜底（否则该件既不出图也不进场景）
            if q["mode"] not in _PROP_MODES:
                raise RuntimeError("道具「%s」的 mode=%r 不在白名单 %s 内（制作.json 的 prop）"
                                   % (q.get("name"), q["mode"], " / ".join(_PROP_MODES)))
            if q["mode"] == "embed" and not q.get("scene_ref"):
                raise RuntimeError("道具「%s」mode=embed 必须给 scene_ref（画进哪张场景图）" % q.get("name"))
            if q["mode"] == "ref":
                q["subdir"] = "song_ref_prop"     # 服务端目录白名单内的固定用途目录
            q.setdefault("segs", [])
            fixed.append(q)
        _n_ref, _n_emb = _write_prop_md(song_dir, fixed, hand=True)
        print("[道具规划] 手写配置：独立参考图 %d 件 / 画进场景图 %d 件 → 道具清单.md"
              % (_n_ref, _n_emb))
        return fixed
    try:
        cap_ref = max(0, int(spec.get("prop_max", 3)))
    except (TypeError, ValueError):
        cap_ref = 3
    try:
        cap_embed = max(0, int(spec.get("prop_max_embed", 2)))
    except (TypeError, ValueError):
        cap_embed = 2
    hits = {}    # 道具名 -> {"segs":[], "scenes":[], "desc":..., "why":...}
    bed = {}     # 场景自带陈设（只在 img/sdesc 出现）：name -> {"scene":int, "desc":...}
    cands = {}   # 仅唱词提及
    for sc in SCENES:
        i = int(sc.get("index") or 1)
        ref = int(sc.get("scene_ref") or 1)
        act = str(sc.get("act") or "")
        img = str(sc.get("img") or "")
        sdesc = str(sc.get("sdesc") or "")
        lyric = str(sc.get("lyric") or "")
        for name, desc in _PROP_LEX.items():
            if name in act:                      # 动作里用到 = 真的要这件道具
                rec = hits.setdefault(name, {"segs": [], "scenes": [],
                                             "desc": desc, "why": ""})
                if i not in rec["segs"]:
                    rec["segs"].append(i)
                if ref not in rec["scenes"]:
                    rec["scenes"].append(ref)
                rec["why"] = "act「%s」" % act
            elif name in img or name in sdesc:   # 只在场景描述里 = 场景自带陈设
                if name not in hits:
                    bed.setdefault(name, {"scene": ref, "desc": desc,
                                          "why": "场景%d描述" % ref})
            elif name in lyric:
                cs = cands.setdefault(name, [])
                if i not in cs:
                    cs.append(i)
    order = sorted(hits.items(), key=lambda kv: kv[1]["segs"][0])
    refs = [(n, r) for n, r in order if len(r["scenes"]) >= 2][:cap_ref]
    embeds = [(n, r) for n, r in order if len(r["scenes"]) == 1]
    # 单场景但被多处用到、且场景描述里也出现过 → 拼场景图足够，仍按 embed 处理
    embeds += [(n, {"segs": [], "scenes": [v["scene"]], "desc": v["desc"], "why": v["why"]})
               for n, v in bed.items() if n not in hits][:cap_embed]
    embeds = embeds[:cap_embed]
    props = []
    for n, (name, rec) in enumerate(refs):
        props.append({"name": name, "desc": rec["desc"], "prompt": rec["desc"],
                      "tag": "prop_%s" % name, "subdir": "song_ref_prop", "num": n,
                      "light_prop": False, "mode": "ref",
                      "scene_ref": None, "segs": rec["segs"], "why": rec["why"]})
    for name, rec in embeds:
        props.append({"name": name, "desc": rec["desc"], "prompt": rec["desc"],
                      "tag": "prop_%s" % name, "subdir": "", "num": 0,
                      "light_prop": False, "mode": "embed",
                      "scene_ref": rec["scenes"][0], "segs": rec["segs"],
                      "why": rec["why"]})
    _write_prop_md(song_dir, props, cands, cap_ref=cap_ref, cap_embed=cap_embed)
    print("[道具规划] 独立参考图 %d 件 / 画进场景图 %d 件 / 候选 %d 件 → 道具清单.md"
          % (len(refs), len(embeds), len(cands)))
    return props


_SCENE_ELEMENTS = ("云海", "云浪", "云层", "山峦", "山脊", "山尖", "远山", "山谷", "星光",
                   "银河", "星空", "天光", "金光", "晨雾", "薄雾", "云带", "城郭", "河流", "小径")


_ZONE_WORDS = ("画面左侧", "画面右侧", "画面正中", "画面上方", "画面下方", "远方", "天边", "近景")


def _scene_inventory(scene_item, idx):
    """给一张场景图生成清单条目：元素 + 方位 + 可交互动作 + 移动后的变化。"""
    img = str(scene_item.get("img") or "")
    sdesc = str(scene_item.get("sdesc") or "")
    cam = str(scene_item.get("cam") or "")
    found = [e for e in _SCENE_ELEMENTS if e in img or e in sdesc]
    zones = [z for z in _ZONE_WORDS if z in img]
    if not zones:
        zones = ["（方位未标定）"]  # 不作缺省臆造：清单只登记图上写明的方位
    lines = ["### 场景%d · %s\n\n" % (idx, scene_item.get("name", "场景%d" % idx))]
    lines.append("- 环境元素（图上实有，提示词只写这些）：%s\n" % ("、".join(found) if found else "云海与天光"))
    lines.append("- 空间方位：%s\n" % "、".join(zones))
    lines.append("- 可交互环境意象：%s（人物可承接风、光、云气；不臆造家具/道具）\n" %
                 ("、".join(found[:4]) if found else "晨风、天光"))
    _cam_txt = str(cam or "保持机位").strip()
    if _cam_txt.startswith("镜头"):
        _cam_txt = _cam_txt[2:]
    lines.append("- 场景移动后变化：%s → 环境随之变化（云浪翻卷/光线明暗/视野开合），"
                 "承接段首帧须写明新方位下的姿态\n" % _cam_txt)
    return "".join(lines)


def build_scene_inventory(SCENES, song_dir, embed_by_scene=None):
    """场景清单（**生图之前**必须落盘）。

    对齐短剧「场景里有什么/空间方位/交互」口径：每张场景图登记环境元素 + 画面方位 +
    可交互意象 + 场景移动后的变化。清单是 img 提示词的依据——放在生图之后，
    清单约束不到出图，只能事后追认，因果是倒的。故 main 在 3/6 生图前调用。
    返回实际登记的图数。
    """
    inv = ["# 场景清单 · 逐张规格\n",
           "> 每张场景图登记「图上实有的环境元素 + 画面方位 + 可交互意象 + 场景移动后的变化」。"
           "逐段写提示词前先读本清单：只写清单内元素、方位照清单、场景移动后交代新方位，"
           "不得臆造场景里没有的物件，不得写悬空交互。\n\n"]
    seen = {}
    for sc in SCENES:
        r = int(sc.get("scene_ref", 1))
        if r not in seen and not str(sc.get("img", "")).startswith("复用场景"):
            seen[r] = sc
    _emb = embed_by_scene or {}
    for r in sorted(seen):
        inv.append(_scene_inventory(seen[r], r))
        if _emb.get(r):
            inv.append("- 内嵌道具（随本图一起生成，不作独立参考图）：%s\n\n"
                       % "；".join(_emb[r]))
    with open(fi.path(song_dir, "场景清单.md"), "w", encoding="utf-8") as f:
        f.write("".join(inv))
    return len(seen)


def load_song_project(song_dir, song, require_scenes=True):
    """从项目目录读取这首歌的全部创意 + 技术参数。缺什么报什么，不静默兜底。

    require_scenes：音乐节点（--stage music）传 False——它只产出音乐与逐字对齐，
    场景素材.md 是下游场景设计阶段才产出的生成指引，此刻本就不该存在。
    """
    song_md = fi.path(song_dir, "歌曲.md")
    if not os.path.isfile(song_md):
        raise RuntimeError("项目缺少 歌曲.md（应含 ## 曲风 / ## 穿搭 / ## 歌词）：%s" % song_md)
    sec = parse_md_sections(_read_text(song_md))
    lyrics = sec.get("歌词", "").strip()
    if not lyrics:
        raise RuntimeError("歌曲.md 缺少「## 歌词」段：%s" % song_md)
    style = sec.get("曲风", "").strip()
    if not style:
        raise RuntimeError("歌曲.md 缺少「## 曲风」段：%s" % song_md)
    # ★ 多语种铁律：含非中文语种时，必须有逐句中文对照，否则整条管线直接拦下。
    bi = _bi.check_lyrics(song_dir, lyrics)

    pool_path = fi.path(song_dir, "场景素材.md")
    scenes = []
    if os.path.isfile(pool_path):
        scenes = [s for s in parse_md_blocks(_read_text(pool_path), "素材")
                  if "img" in s and "cam" in s]
    if not scenes and require_scenes:
        raise RuntimeError("项目缺少可用的 场景素材.md（至少 1 条含 img + cam 的素材）：%s" % pool_path)

    prod = {}
    prod_path = os.path.join(song_dir, "制作.json")
    if os.path.isfile(prod_path):
        try:
            prod = json.load(open(prod_path, encoding="utf-8")) or {}
        except Exception as e:
            raise RuntimeError("制作.json 解析失败：%s (%s)" % (prod_path, e))

    _t = prod.get("tags") or {}
    _slug = _md_slug(song)
    tags = {
        "music": _t.get("music") or ("song_music_%s" % _slug),
        "char": _t.get("char") or ("song_char_%s" % _slug),
        "scene": _t.get("scene") or ("song_scene_%s_%%d" % _slug),
        "mv": _t.get("mv") or ("song_mv_%s" % _slug),
    }
    return {
        "song": song,
        "concept": sec.get("创作思路", "").strip(),
        "style": style,
        # ★ 「## 音乐描述」= 直接喂给音乐模型的那段文本（可选）。
        #   M3 需要结构化 Caption（基本属性/人声/编曲三段），与给人读的「## 曲风」职责不同，
        #   故单独一段承载；缺省时回退用「## 曲风」。见 scripts/load_fxai-singing-mv_spec.py 09
        "music_prompt": sec.get("音乐描述", "").strip(),
        "char_desc": sec.get("穿搭", "").strip(),
        # ★ 多人物各自穿搭：制作.json 的 char_outfits = {角色名: 穿搭}，优先于歌曲.md 的 ## 穿搭。
        #   双人/多人对戏时，每个角色各自写自己的穿搭。
        "char_outfits": prod.get("char_outfits") or {},
        # ★ 每首歌自定义「器乐段（前奏/间奏/尾奏）三段式表演」：制作.json 的 instrumental_beats
        #   = [[起,承,合], ...]；缺省回退内置 INSTRUMENTAL_BEATS（通用·户外自然主题）。
        #   室内/特定场景的歌（如棋室、书房）需自带一套贴合场景的动作，否则会套用山风/山脊等不搭的描述。
        "instrumental_beats": prod.get("instrumental_beats") or [],
        # ★ 音乐生成模型：制作.json 的 music_model = "yue2"（默认）/ "minimax3" / "ace"。
        #   minimax3 支持男女对唱（人声性别写在 Caption 的 Vocal Details），lyrics 用英文结构标签；
        #   ace 为 ACE 音乐生成（两段式 plan+ABC，Caption+英文标签歌词，4096 字符预算）；
        #   yue2 无男女声标签，对唱只能靠风格描述碰运气。三套写法差异见
        #   scripts/load_fxai-singing-mv_spec.py 08 / 09 / 14 与 comfy_client.MUSIC_MODEL_SPEC。
        "music_model": prod.get("music_model") or "",
        # ★ 音乐最长时长（秒）：minimax3 / ace 生效（占位符 fxai_music_duration，模型可提前结束）。
        "music_duration": int(prod.get("music_duration") or 300),
        "lyrics": lyrics,
        # ★ 多语种双语：None=纯中文歌；dict=translations / main_script 等，字幕必须双行上屏
        "bilingual": bi,
        "lyric_translations": (bi or {}).get("translations") or [],
        "main_script": (bi or {}).get("main_script") or "",
        "scenes": scenes,
        "camera_library": prod.get("camera_library") or [],
        "compose_variants": prod.get("compose_variants") or [],
        # ★ 项目级提示词覆盖点（可选）：让指定分镜跳过内置「站唱 / 中景特写」通用模板，
        #   用于骑乘、飞行动作等特殊表演。缺省 {} = 完全走原逻辑，不影响其它项目。
        "prompt_rules": prod.get("prompt_rules") or {},
        "characters": prod.get("characters") or [],
        "size": prod.get("size") or {},
        "tags": tags,
        "prop": prod.get("prop") or [],
    }


PROP_BG_WHITE = (
    "背景为绝对的纯白色（摄影棚级纯白背景，无任何渐变、阴影、光斑或杂物，纯白到边缘）；"
    "画面中仅有这一件道具本身，无承托物、无台座、无桌子、无人物、无山水、无任何其他物体或元素；"
    "专业产品静物摄影质感，构图居中，道具清晰呈现于纯白之上。"
)


PROP_BG_CONTRAST = (
    "背景为与道具形成明显对比的纯色（深灰或墨色纯色背景，无任何渐变、阴影、光斑或杂物）；"
    "画面中仅有这一件道具本身，无承托物、无台座、无桌子、无人物、无山水、无任何其他物体或元素；"
    "专业产品静物摄影质感，构图居中，道具清晰呈现。"
)


PROP_BG_PHOTO = (
    "画面中仅有一张完整平铺的写实照片道具，照片四边完整入画；"
    "照片外是纯白摄影棚背景，无桌子、无承托物、无手、无其他物体；"
    "照片内两位人物按 <image1> / <image2> 的身份一致呈现，面部清晰可辨，表情自然；"
    "专业照片道具质感，无文字、无水印。"
)


def build_prop_render_prompt(prop):
    """按【道具参考图规范】构造生图提示词：纯白背景 + 仅道具本身（light_prop 时改对比背景）。

    prop：制作.json 的 prop 单项（name/desc 必填，prompt/light_prop 可选）。
    - prompt 写了也只作「道具本体描述」用；背景与「仅道具本身」由本函数强制追加，
      作者不必（也不应）在提示词里写背景/琴案/场景——写了也会被规范后缀覆盖语义。
    """
    base = (prop.get("prompt") or prop.get("desc") or "").strip()
    if prop.get("photo_prop"):
        _role = str(prop.get("role") or "").strip()
        _n = len([x for x in _role.split(",") if x.strip()]) if _role else 2
        if _n > 2:
            _bg = ("画面中仅有一张完整平铺的写实照片道具，照片四边完整入画；"
                   "照片外是纯白摄影棚背景，无桌子、无承托物、无手、无其他物体；"
                   "照片内 %d 位人物按标签顺序入画，面部清晰可辨，表情自然；"
                   "专业照片道具质感，无文字、无水印。" % _n)
            return (base + _bg).strip()
        return (base + PROP_BG_PHOTO).strip()
    bg = PROP_BG_CONTRAST if prop.get("light_prop") else PROP_BG_WHITE
    return (base + bg).strip()


def _prop_size(prop):
    """道具图尺寸：按【道具参考图规范】动态算（长兵器横长条/短兵器竖条/圆物方图）。
    唯一真源 fxai-scene-gen/scripts/prop_spec_data.py；读不到时回退旧固定尺寸，保证不中断。"""
    try:
        _sg = os.path.join(_STD, "fxai-scene-gen", "scripts")
        if _sg not in sys.path:
            sys.path.insert(0, _sg)
        from prop_spec_data import prop_size as _ps
        _name = prop.get("name", "") + " " + (prop.get("desc", "") or "")
        return _ps(_name, override=(prop.get("width"), prop.get("height"))
                   if prop.get("width") and prop.get("height") else None)
    except Exception:
        return (1080, 1920)


def resolve_prop_rels(song_dir, props):
    """取/生成「道具参考图」（如某首歌里用到的某件道具），返回 [(rel, desc), ...]（与 props 顺序一致）。

    - props：制作.json 的 prop 列表，每项为 {name, desc(提示词里声明的道具描述),
      prompt(可选·仅道具本体描述), tag, subdir, num, light_prop(可选)}；
      subdir/num 决定服务端落盘目录与固定文件名（同名覆盖）。
    - 生图提示词由 build_prop_render_prompt 按【道具参考图规范】统一构造
      （纯白背景 + 仅道具本身，light_prop 时改对比背景），不依赖 per-song 手写的背景描述。
    - 优先读 制作.json.assets.prop_rels（道具生成环节已登记）；
      缺失的才按 props 现生成，并登记回 制作.json.assets.prop_rels，供 --mv-only 复用。
    - rel 格式 = "subdir/NNN.png"（与 scene_rels/char_rels 一致），直接进 multiref 图片列表。
    """
    existing = project_assets.get(song_dir, "prop_rels")

    # 需生成的 ref 道具（缓存里还没有的）：走批量生图（升级后的循环工作流一次提交出全部）。
    # 条件批量：num 连续 + role 一致 → gen_scene_batch 一次提交；否则逐张 gen_scene_image
    # 回退（手写道具可能 num 重复/role 各异，批量在连续落盘模型下会串位）。
    pending = list(props[len(existing):])
    # 先给每件待生成道具算好提示词/目录/序号/角色；提示词空的占 "" 位（不生成）
    _tasks = []
    for _off, p in enumerate(pending):
        _pr = build_prop_render_prompt(p)
        if not _pr:
            _tasks.append(None)
            continue
        _tasks.append({
            "prompt": _pr,
            "tag": p.get("tag") or ("prop_%d" % abs(hash(p.get("name", "prop")))),
            "subdir": p.get("subdir") or "song_ref_prop",
            "num": int(p.get("num", 0)),
            "role": str(p.get("role") or "").strip() or None,
            "size": _prop_size(p),  # 按道具形态动态算尺寸（唯一真源 prop_spec_data）
            "outfit_in_ref": bool(p.get("photo_prop")),  # 合影道具按多张已含穿搭的四视图参考图出图
            "local_i": len(existing) + _off + 1,  # 图片/道具N.png 的 N（1 起，接着已有件数）
        })

    _gen_tasks = [t for t in _tasks if t]   # 真正要生图的（排除空提示词占位）

    _pending_rels = [""] * len(pending)   # 与 pending 同序，逐件回填 rel

    def _archive(_dst, _local_i):
        try:
            shutil.copyfile(_dst, os.path.join(song_dir, "图片", "道具%d.png" % _local_i))
        except Exception:
            pass

    # 按 (尺寸, subdir, role) 分组批量：gen_scene_batch 一次提交只有统一 w/h 与全局 role，
    # 不同尺寸/目录/角色的道具必须分批，否则串位。组内 num 连续才走批量。
    _groups = {}
    for _t in _gen_tasks:
        _key = (_t["size"], _t["subdir"], str(_t["role"]))
        _groups.setdefault(_key, []).append(_t)

    _batch_fail = False
    _STD = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if _STD not in sys.path:
        sys.path.insert(0, _STD)
    from scene_gen import gen_scene_batch, gen_scene_image

    for _key, _grp in _groups.items():
        (_w, _h), _sub, _role_s = _key
        _nums = [t["num"] for t in _grp]
        _can_batch = (_nums == list(range(_nums[0], _nums[0] + len(_nums))))
        _done = False
        if _can_batch:
            try:
                _res = gen_scene_batch(
                    [{"prompt": t["prompt"], "tag": t["tag"], "num": t["num"], "role": t["role"]}
                     for t in _grp],
                    w=_w, h=_h, subdir=_sub, timeout=3600,
                    outfit_in_ref=bool(_grp[0].get("outfit_in_ref")))
                for t, (_dst, _rel) in zip(_grp, _res):
                    _pending_rels[t["local_i"] - len(existing) - 1] = _rel
                    _archive(_dst, t["local_i"])
                print("[道具] 批量出图完成：%dx%d 一次提交 %d 件" % (_w, _h, len(_grp)), flush=True)
                _done = True
            except Exception as _e:
                # 批量链路异常（门禁拦截/服务不可达/回卷）→ 该组逐张重来，保持原行为不中断
                print("[道具] 批量出图回退逐张：%s" % _e, flush=True)
        if not _done:
            for t in _grp:
                _role = t["role"]
                if _role:
                    from comfy_client import check_image_refs as _check_image_refs
                    _check_image_refs(t["prompt"], _role)
                _dst, _rel = gen_scene_image(t["prompt"], role=_role, w=_w, h=_h,
                                             tag=t["tag"], subdir=t["subdir"], num=t["num"], force=False,
                                             outfit_in_ref=bool(t.get("outfit_in_ref")))
                _pending_rels[t["local_i"] - len(existing) - 1] = _rel
                _archive_local = os.path.join(song_dir, "图片", "道具%d.png" % t["local_i"])
                try:
                    shutil.copyfile(_dst, _archive_local)
                except Exception:
                    pass

    rels = existing + _pending_rels
    if len(rels) > len(existing):
        project_assets.save(song_dir, "prop_rels", rels)
    descs = [p.get("desc", "") for p in props]
    return [(rels[i], descs[i]) for i in range(len(props))]


def load_storyboard(path):
    """读取已写好的分镜剧本（Markdown 创作档，Agent/人工逐条创作后回读解析）。"""
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
    except Exception:
        return None
    blocks, cur = [], None
    for line in text.splitlines():
        if line.startswith("## 分镜"):
            cur = {"_heading": line}
            blocks.append(cur)
            continue
        if cur is None:
            continue
        s = line.strip()
        if s.startswith("歌词意象："):
            cur["lyric"] = s[len("歌词意象："):].strip()
        elif s.startswith("段落类型："):
            _t = s[len("段落类型："):].strip()
            cur["type"] = _t.split("（")[0].strip()
            cur["vocal"] = ("无人声" not in _t)
        elif s.startswith("段内人声："):
            _w = s[len("段内人声："):].strip()
            cur["vocal_windows"] = []
            if _w and _w != "无":
                for part in _w.replace("，", "、").split("、"):
                    try:
                        a, bb = part.split("-")
                        cur["vocal_windows"].append(
                            (float(a.rstrip("s")), float(bb.rstrip("s"))))
                    except Exception:
                        pass
        elif s.startswith("引用场景图："):
            try:
                cur["scene_ref"] = int(s[len("引用场景图："):].strip())
            except Exception:
                pass
        elif s.startswith("- ") and ":" in s:
            k, v = s[2:].split(":", 1)
            cur[k.strip()] = v.strip()
    out = []
    for i, b in enumerate(blocks, 1):
        try:
            idx = int(b["_heading"].replace("## 分镜", "").split("｜")[0].strip())
        except Exception:
            idx = i
        name, start, end = "", 0.0, 0.0
        if "｜" in b["_heading"]:
            tail = b["_heading"].split("｜", 1)[1]
            name = tail.split("（")[0].strip()
            try:
                se = tail.split("（", 1)[1].rstrip("）").split(" - ")
                start = float(se[0].rstrip("s"))
                end = float(se[1].rstrip("s"))
            except Exception:
                pass
        if not all(k in b for k in ("img", "sdesc", "cam", "camf", "act")):
            continue  # 字段不全视为未创作完，跳过（上层会重建）
        out.append({
            "index": idx, "start": start, "end": end,
            "len": round(end - start, 2),
            "type": b.get("type", ""), "vocal": bool(b.get("vocal", True)),
            "vocal_windows": b.get("vocal_windows") or [],
            "scene_ref": b.get("scene_ref") or idx,
            "lyric": b.get("lyric", ""), "name": name,
            "img": b["img"], "sdesc": b["sdesc"],
            "cam": b["cam"], "camf": b["camf"], "act": b["act"],
            "head": b.get("head", ""),   # 程序生成的首帧承接句（门禁据此逐字核对动作链）
            "sing": b.get("sing", ""),  # ★ 演唱者标注（双人对唱）：如「男主」或「男主(0.00-4.50) 女主(4.50-9.42)」
        })
    return out or None


def sanitize(name):
    for ch in '/\\:*?"<>|':
        name = name.replace(ch, "_")
    return name


def stale_scene_images(img_dir, n_total, w, h, tol=16):
    """复用前先判尺寸：旧图不是标准画幅 → 该张强制重出（同名覆盖）。

    存在的理由（2026-12-12）：3/6 生图默认 `force=False`，本地缓存 PNG 在就直接复用；
    而生成后验收会因「宽高比 ≠ 标准画幅」硬拦 → 复用过图 + 门禁拦 = 死锁，
    只能靠人手工删文件才能继续，规则漏洞又转嫁成操作。故判定放在复用之前，
    由程序自己认出「这是张错图」并重出，覆盖旧图。
    返回 {序号(1起): 说明}。
    """
    bad = {}
    try:
        from PIL import Image, ImageStat
    except ImportError:
        return bad
    for i in range(1, n_total + 1):
        p = os.path.join(img_dir, "场景%s.png" % cn(i))
        if not os.path.isfile(p):
            continue
        try:
            im = Image.open(p).convert("RGB")
            iw, ih = im.size
        except Exception:
            bad[i] = "旧图无法读取"
            continue
        if max(ImageStat.Stat(im).stddev) < 1.0:
            bad[i] = "纯色/全黑废图"
            continue
        if abs(iw - w) > tol or abs(ih - h) > tol:
            bad[i] = "旧图 %dx%d" % (iw, ih)
    return bad


def archive(src, dst_dir, name):
    """把 ComfyUI 本地成品（下载/复制来源）归档进项目文件夹。源不存在则跳过。"""
    os.makedirs(dst_dir, exist_ok=True)
    dst = os.path.join(dst_dir, name)
    if src and os.path.exists(src):
        shutil.copy2(src, dst)
        print("[archive] %s -> %s" % (os.path.basename(src), dst))
        return dst
    print("[archive] 跳过（源不存在）: %s" % src)
    return None


_ROLE_LABEL_RE = re.compile(r"(?:男主|女主|男生|女生|男人|女人|男子|女子|男孩|女孩|女方|男方)\s*[:：]")


def audit_char_outfit_independence(char_defs):
    """校验多角色四视图穿搭须各自独立；角色数 < 2 时放行（单人回退整段属正常）。

    char_defs: [(角色名, cfg, ref, 穿搭desc), ...]
    返回问题描述列表，空列表 = 通过；调用方据此在提交生图前硬拦。
    判据：
      ① 每个角色穿搭须非空；
      ② 各角色穿搭须两两不同；
      ③ 穿搭里不得出现「男主：/女主：」一类带冒号的身份标签（多人合写段的标志）；
      ④ 某角色穿搭里不得出现其他角色的完整名字。
    """
    if not char_defs or len(char_defs) < 2:
        return []
    bad = []
    descs = [(c[0], (c[3] or "").strip()) for c in char_defs]
    names = [c[0] for c in char_defs]
    for name, desc in descs:
        if not desc:
            bad.append("角色「%s」的穿搭提示词为空，提交时会回退到整首歌的合写穿搭段" % name)
    for name, desc in descs:
        labels = _ROLE_LABEL_RE.findall(desc)
        if labels:
            bad.append("角色「%s」的穿搭含身份标签 %s，属多人合写段回退，须改成只描述该角色自己的穿搭"
                       % (name, "/".join(labels)))
    for name, desc in descs:
        for other in names:
            if other != name and other in desc:
                bad.append("角色「%s」的穿搭里混入了另一角色「%s」的名字，须拆成各自独立的一句"
                           % (name, other))
    for i in range(len(descs)):
        for j in range(i + 1, len(descs)):
            if descs[i][1] and descs[i][1] == descs[j][1]:
                bad.append("角色「%s」与「%s」的穿搭完全相同，须为每人分别写一套造型"
                           % (descs[i][0], descs[j][0]))
    return bad

