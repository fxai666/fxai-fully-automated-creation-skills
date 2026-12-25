# -*- coding: utf-8 -*-
"""通用「一首歌 → 完整版 MV」生产脚本（fxai-singing-mv 技能内置，可复用）。

链路：音乐(YuE2，按歌词自动决定时长) -> 四视图人物 -> 多张纯场景图(横屏/竖屏依尺寸配置) -> 多参考完整 MV
      （每场景一套重写的 Ref2VA 六段式运镜提示词）-> 自动加标准字幕。

★★★ 创作时序（必守 · Lyric-First）★★★
1) 先生成音乐 → 拿到「真实音频时长」；
2) 【歌词先行对齐】立刻用 whisper 对整首音乐出时间轴，与我们写的歌词强制对齐：
   - 产出 字幕.srt / 字幕.ass（最终烧录用，**全流程只识别这一次**）
   - 产出 歌词时间轴.json（每句歌词的真实起止秒）
3) 用 H3 精确公式算「音频分段」（真实每段 9.41667s），再拿**真实分段时长**与字幕时间做严格交集：
   → 判定每个分段「有没有人在唱、段内第几秒唱到第几秒」→ 前奏/主歌/副歌/间奏/尾奏。
   用时间规则算出「场景图数 N」（短歌≤120s：N=分段数；长歌：N=分段数//2+1）。
4) 【关键】拿到分段表之后，才**逐段**写提示词（第 i 个分段 ↔ 第 i 条分镜，一一对应）：
   - 演唱段：写清切点时刻开口（`At 00:03.500, …`）、唇形与音频同步，歌词意象用该段真实唱到的词；
   - 前奏/间奏/尾奏：只写肢体表演与随拍律动，演唱/歌声/对口型一律不写（否则人物嘴巴乱动穿帮）。
   → 落盘为项目目录的「分镜剧本.md」（创作类文本一律 .md）。
5) 最后才生成 N 张场景图、逐段构建运镜提示词、渲染 MV、烧字幕（直接复用第 2 步的字幕）。

用法：
  python produce_song.py --song=<歌名> --phase music    # 只出音乐 + 歌词对齐 + 分镜剧本草稿，停下等逐条创作
  python produce_song.py --song=<歌名> --phase render   # 读已创作好的分镜剧本 → 出图 → MV → 烧字幕
  python produce_song.py --song=<歌名>                  # auto：有匹配剧本就渲染，否则自动铺草稿并一次跑完
  python produce_song.py --song=<歌名> --regen-subtitle # 人工发现字幕偏移/错字时，重跑识别并重合成
  （歌名也可由环境变量 SONG 提供；不用 --song 会直接报错，脚本内不写死任何歌）

★★★ 每首歌的数据都在「项目目录」里，脚本不内嵌任何歌曲内容（必守）★★★
歌再多脚本体积也不增长；加新歌 = 建项目目录 + 写这几个文件，**不改代码**。
  项目目录 {WORKSPACE}/{歌名}/
  ├ 歌曲.md      【输入·创作源】## 创作思路 / ## 曲风 / ## 穿搭 / ## 歌词
  │              （多语种歌另写 ## 中文对照，与歌词逐行对应；见 references/11）
  ├ 场景素材.md  【输入】创意素材池：`## 素材 N｜名称` + img/sdesc/cam/camf/act
  │             （只提供场景氛围 + 各自运镜，**数量不由它决定**，由时间规则算）
  ├ 分镜剧本.md  【输入/输出】N 条最终分镜（唯一创作档，脚本回读解析）
  └ 制作.json    【输入·技术参数】characters / size(尺寸覆盖) / tags(输出子目录)

★★★ 项目目录与产出物归档约定（语义化命名 · 必守）★★★
每首歌一个以「歌名」命名的项目文件夹：{WORKSPACE}/{歌名}/
- 歌曲.md            ← 「## 创作思路」+「## 曲风」(style) +「## 穿搭」+「## 歌词」
- 音乐.wav           ← 生成的音乐成品（根目录，中文名）
- 母版_{W}x{H}.mp4    ← 干净原片（无字幕无封面），根目录；最终成片由它一步成型覆盖
- 成片_{W}x{H}.mp4    ← 最终 MV（带封面+字幕），根目录，中文名+分辨率后缀（如 成片_1280x768.mp4 / 成片_768x1280.mp4）
- 字幕.ass / 字幕.srt ← 歌词字幕，根目录，中文名（不带分辨率后缀；音频相同可跨尺寸复用，单一文件）
- 图片（唯一子文件夹）：所有产出图备份
    ├── 人物1.png     （人物四视图/参考图，多人物顺延 人物2…）
    └── 场景1.png … 场景N.png（各场景图，按分镜顺序，统一阿拉伯数字编号：人物1~N、场景1~N）
- 这是「从 ComfyUI 下载/复制」的额外归档层，不改动 ComfyUI 任何参数

加新歌：① 建 {WORKSPACE}/{歌名}/；② 写 歌曲.md（曲风/穿搭/歌词，可加创作思路）+ 场景素材.md；
③ 需要时写 制作.json 指定 characters/size/tags；④ 在 {workspace}/config.json 的 characters 里配好人物参考图
（如 女主→avatar/000.png）；⑤ 跑 `python produce_song.py --song={歌名} --phase music`。
人物参考图、默认尺寸一律从配置读，不写死在代码里。
"""
# 运行时覆盖（临时、不落盘）：对话中临时要求改默认值/换人物时，由对话期改这里，不写回 config.json。
# 正常为空 {}；例：RUN_OVERRIDES = {"defaults": {"mv_width": 1080}, "characters": ["男主"]}
RUN_OVERRIDES = {}

import sys, os, json, shutil, wave, subprocess, datetime, math, re, hashlib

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


SKILL = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SKILL)
# H3 精确分段公式的单一真相源在公共件 fxai-audio-video（mv_pipeline 已把它加进 sys.path）
sys.path.insert(0, os.path.join(os.path.dirname(SKILL), "fxai-audio-video"))
# 六段式提交门禁的唯一事实源（与短剧共用同一条，见 h3_format_gate.audit_ref2va_six_segment）
sys.path.insert(0, os.path.join(os.path.dirname(SKILL), "fxai-h3-video-prompt"))
sys.path.insert(0, os.path.join(os.path.dirname(SKILL), "fxai-common"))
sys.path.insert(0, os.path.join(os.path.dirname(SKILL), "fxai-standard", "scripts"))
from cast_reuse import cast_reuse_refs
from h3_format_gate import summary_scene_phrase as _summary_scene_phrase
import project_assets
import bilingual_guard as _bi
import audio_video as _av
from mv_pipeline import (gen_music, gen_char_view, gen_scene_image, gen_mv,
                         url_to_rel, cleanup_song_tmp)
from comfy_client import upload_image as _upload_image
from mv_config import (load_config, get_character,
                       resolve_ref, cn, normalize_scene_size)
# ★ 场景验收（设计期 + 生成后）：场景图尺寸/视角/落脚面/衔接耦合，程序硬判
import scene_audit
# ★ 歌词精确对齐（Lyric-First）：音乐之后立刻对齐，供分镜创作判定「哪段在唱」
import lyrics_align
from lyrics_align import (run_align, classify_segments, write_timeline,
                          parse_transcript, filter_vocal_segments,
                          load_timeline, burn_subtitle, ffmpeg_path,
                          write_subtitles, reheader_ass_to_video)


def _probe_out_size(video, expect=None):
    """成片分辨率的**唯一来源：实测文件**（2026-12-12 用户定，程序写死）。

    🔴 为什么不得用配置值：`制作.json` 的 `size.mv_width/mv_height` 是人填的标称值，
    只当「方向提示」用。模型侧按最大边长（single/multi）或固定档（multiref 1280×768 /
    768×1280）出片，真实落盘尺寸只有 ffprobe 说得准。事故：《云上清欢》配置写 768×432
    （432 不是 32 的倍数，模型根本出不了），实际 1280×768，文件名却按 768×432 落。

    规则：探测失败直接抛错停线，绝不回退标称值/预估值；expect 只用来核对并告警。
    """
    import video_meta
    return video_meta.probe_video_size(video, expect=expect)


def _deliver_size(w, h, ratio=None):
    """交付尺寸：默认**原样返回实测尺寸**——视频尺寸不动（2026-12-12 用户定）。

    🔴 口径：模型出 1280×768（5:3）/ 768×1280，封面母版是 1920×1080（16:9）。
    两者比例不同，**迁就的方向是封面**：封面一律由母版派生成片实测尺寸
    （`poster.derive_head_from_cover`），所以成片既不裁高、也不缩边，
    只把封面按成片尺寸贴上去（用户原话：「视频尺寸别动，封面贴上去就完事」）。

    🔴 另一种做法是裁片迁就封面（裁成 16:9/9:16），已否：等于为贴图重剪内容。
    平台硬卡比例时才显式传 ratio="16:9"/"9:16"，裁切保留底部（人物脚与字幕区不切）。
    """
    if not ratio:
        return int(w), int(h)
    _a, _b = [float(x) for x in str(ratio).replace("：", ":")
              .replace("×", ":").split(":")[:2]]
    if int(w) >= int(h):
        return int(w), max(2, int(round(int(w) * _b / _a)) // 2 * 2)
    return max(2, int(round(int(h) * _a / _b)) // 2 * 2), int(h)


def _crop_to_deliver(src, w, h, keep="bottom"):
    """把渲染片裁到交付尺寸：默认保留**底部**（人物脚与字幕区不切），裁掉顶部多余天空。"""
    import audio_video as _avv
    ffmpeg = _avv.ffmpeg_libass()
    base, _ext = os.path.splitext(src)
    out = "%s_%dx%d.mp4" % (base, w, h)
    y = ("ih-%d" % h) if keep == "bottom" else ("(ih-%d)/2" % h)
    r = subprocess.run([ffmpeg, "-y", "-v", "error", "-i", src,
                        "-vf", "crop=%d:%d:0:%s" % (w, h, y),
                        "-c:v", "libx264", "-preset", "medium", "-crf", "16",
                        "-pix_fmt", "yuv420p", "-movflags", "+faststart", out],
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError("裁到交付尺寸失败：%s" % (r.stderr or "")[-400:])
    print("[mv] 已裁为交付比例 %dx%d（保留底部）：%s" % (w, h, os.path.basename(out)))
    return out


def _mv_out_size(w, h):
    """**渲染前的预估**尺寸：只按方向归一（横 1280×768 / 竖 768×1280）。

    仅用于「视频还没落盘、但要先给 ASS 写 PlayRes」这一小段；single/multi 模式按最大
    边长出片，本函数连档位都不准。**真值一律由 `_probe_out_size()` 在落盘后实测覆盖**，
    命名/画布/报告都吃实测值。
    """
    return (1280, 768) if int(w) > int(h) else (768, 1280)

# 音乐工作区根：优先读环境变量 MUSIC_WORKSPACE（跨机器/换盘通用化），缺省回退默认
WORKSPACE = os.environ.get("MUSIC_WORKSPACE") or os.getcwd()

# ---------------------------------------------------------------------------
# ★★ 每首歌的创意数据一律放在「项目目录」里，脚本只放通用逻辑，不内嵌任何歌曲内容★★
# 歌再多，脚本体积也不增长；加新歌 = 建项目目录 + 写这几个文件，不改代码。
#
# 项目目录 = {WORKSPACE}/{歌名}/：
# 歌曲.md → ## 创作思路 / ## 曲风 / ## 穿搭 / ## 歌词 （创作源）
# 场景素材.md → 创意素材池：只提供「场景氛围 + 各自运镜」，数量不由它决定
# 分镜剧本.md → N 条最终分镜（唯一创作档，脚本回读）
# 制作.json → 技术参数：characters / size(尺寸覆盖) / tags(输出子目录)
# ---------------------------------------------------------------------------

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


def _effective_span(spec, seg_count, n_scenes):
    """实际编排跨度：min(配置上限3, ceil(段数/场景图数))，与 build_storyboard 同源。"""
    return max(1, min(_scene_span(spec), max(1, math.ceil(seg_count / max(1, n_scenes)))))


def _scene_span(spec):
    """同场景连续贯穿的段数上限（真源 fxai-common/relay_plan.RELAY_RUN_LIMIT，不写死）。

    一张场景图最多连着贯穿 RELAY_RUN_LIMIT 个分镜段，下一段强制换图断续接，
    杜绝人物姿态长链漂移（悬浮/串位）。项目可用 制作.json 的 scene_span 覆盖；
    设 1 = 退回逐段轮换、不续接。编排(scope=build_storyboard) 与续接判定共用同一值。
    """
    try:
        import relay_plan as _rp
        limit = int(_rp.RELAY_RUN_LIMIT)
    except (ImportError, AttributeError, TypeError, ValueError):
        limit = 4
    try:
        v = int((spec or {}).get("scene_span", limit))
    except (TypeError, ValueError):
        v = limit
    return max(1, min(v, limit))




# ★ 道具规划（2026-12-12 用户定两种模式，判定看「使用范围」而不是道具种类）：
#   ① 贯穿 ≥2 个场景（多段多景都要用同一件）→ mode="ref"：单独生成纯白静物参考图，
#      按段作为额外参考图传入 multiref，保跨场景形制一致；
#   ② 只在本场景自己要用、下一个场景不用 → mode="embed"：描述直接拼进该场景 img 提示词，
#      随场景图一起画进去，省一张参考图，人物直接沿用场景。
#   唱词意象（未进动作）只登记候选、不生图，防比喻被做成实物。手写 prop 项可用
#   "mode": "ref"/"embed" 强制指定；手写列表整体优先，程序不覆盖人的决定。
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


# ★ 设计前置（固化 fxai-acting-design + fxai-storyboard-previz，2026-12-12）：
#   在写提示词之前把抽象情绪编译成可拍动作、把场景编排编译成镜号表（含衔接对+运镜动机）。
#   规范约束不到，故固化进程序：产物落项目目录、逐段表演写进 prompt_rules 供提示词消费。
_DESIRE_WORDS = ("清欢", "淡", "静", "远", "安", "云", "光", "空")
_STRONG_WORDS = ("争", "澜", "难", "辗转", "困", "扰", "卷", "翻涌")

# 表演强度→具象动作（acting 04 册：2级=中景受控手部/视线；3级=情绪稍外显；无叠词/状态词/外观复述）
_ACTING_FACE = {
    # 每条都必须同时给出「可拍的面部/视线动作」与「表情词」（嘴角/眉/眼），
    # 否则 h3_format_gate 判「一脸空白」——素材库本身就得满足门禁，不靠写词的人兜。
    2: [
        "眼睫垂下再抬起，嘴角向上拉开一点，两眼看着镜头前方",
        "眉梢随乐句抬起，把一个手势停在胸前，两眼看着镜头前方",
        "嘴角上扬，下巴抬起，两眼看着镜头正前方",
        "眉眼低下、随后抬眼望向前方，两眼看着远处的山脊",
    ],
    3: [
        "眉眼收拢、眼睛闭上再睁开，两眼看着远处的山脊，双手在胸前交握",
        "两眼看着远处、再收回看镜头，嘴角向上带一下，肩线随乐句移动",
        "抿嘴、嘴角向上带一下，转头，两眼看着镜头正前方",
        "眯起眼、随后嘴角向上带一下，两眼看着镜头前方",
    ],
}
# 手被占用：act 已占了手（提裙/压发/贴胸/抱着），表情卡不得再让它「双手向两侧张开」
_HANDS_BUSY = ("提起裙角", "提裙", "压住", "按住", "贴在", "抱", "握着", "托着", "拎着", "捧着", "交握")

# ★ 剧情 MV 双人对手戏库（2026-12-14 用户定：互动感/神情目光不足）。
#   与 _ACTING_FACE（演唱 MV「看镜头/看远山」）分家：剧情双人戏的表情必须对着**对方**、
#   有反应时延与目光戏，否则模型画成两张各演各的「镜头脸」。固化 fxai-acting-design
#   02（潜台词/权力）/03（刺激-反应五部曲）/08（视线匹配）/09（表情命名+拆解），
#   每条 = 主动方目光戏 + 接收方延迟反应（一处泄露），相邻条不重复。
_STORY_DUET_BEATS = [
    "<Subject 1> 抬起眼迎上 <Subject 2> 的目光、眼睫颤了一下，<Subject 2> 低头抿住唇、停半拍再抬起眼接住这道目光",
    "<Subject 1> 迎上 <Subject 2> 的目光、眉心收拢，<Subject 2> 侧过脸避开、咬住下唇、再把脸转回来迎上这道目光",
    "<Subject 2> 先转头迎向 <Subject 1> 的目光、嘴唇动了动又闭住，<Subject 1> 目光跟过去、喉结滚动一下、停住等",
    "<Subject 1> 把目光移到两人中间的地面、睫毛落下，<Subject 2> 转头盯住 <Subject 1> 的侧脸、眼白泛起水光",
    "<Subject 2> 伸手替 <Subject 1> 拂开贴在脸侧的头发、指尖停在耳后，两人目光相接、<Subject 1> 眼睫颤了颤、肩线松下来",
    "<Subject 1> 向前迈半步、低头迎向 <Subject 2> 的目光，<Subject 2> 后退小半步抬起脸接住目光、手指攥住袖口",
]


def _pick_face(bank, act, i):
    """按 act 的手部占用状态选表情动作：手已提裙/压发时不得再写「双手向两侧张开」。"""
    busy = any(w in str(act or "") for w in _HANDS_BUSY)
    idxs = [k for k in range(len(bank))
            if not (busy and ("张开" in bank[k] or "打开" in bank[k]))]
    if not idxs:
        idxs = list(range(len(bank)))
    return bank[idxs[(i - 1) % len(idxs)]]


_CAM_MOTIVE = {
    "推": "镜头向前推，把注意力从云海收束到演唱者面部，动机=情绪内收",
    "拉": "镜头向后拉，把人物放回群山之间，动机=情绪外放、尺度拉开",
    "摇": "镜头横向摇，跟随人物移步，动机=保持人物在画面中心",
    "升": "镜头向上抬升，露出更高处的天光，动机=呼应远方意象",
    "降": "镜头向下压，压低地平线，动机=呼应沉静的情绪",
    "固": "机位保持固定，由人物走位制造变化，动机=稳定叙事、突出演唱",
}


def _cam_motive(cam_text):
    """按运镜字段的动作字给一个动机话术（previz 07册：运镜必须给动机）。"""
    s = str(cam_text or "")
    for key in ("推", "拉", "摇", "升", "降"):
        if key in s:
            return _CAM_MOTIVE[key]
    return _CAM_MOTIVE["固"]


# ★ 续接承接句（2026-12-12 固化）：续接段的首帧句**由程序生成**，不留给手写。
#   因果：续接 = 一个长动作链被切到多段，上一镜收尾动作必须在下一镜开头延续。
#   门禁要求每段都有 head_by_seg（规范 §3.6），程序不产出就是死锁（新项目首跑必被拦）。
#   生成规则：续接段把**上段末拍**原文写进首帧句（可被门禁逐字核对）；换场景段写本段起手拍。
_BEAT_SPLIT = re.compile(r"[，,；;。]")

# 动作词（白名单）：用于判断「承接句是不是动作态、有没有接住上一镜」
ACTION_WORDS = ("迈", "走", "步", "踏步", "抬手", "举手", "伸手", "抬臂", "张臂", "展臂", "垂落",
                "提起", "提裙", "拎", "托", "按", "压", "接住", "拂", "挥", "抚", "拢", "握",
                "松开", "放下", "贴在", "抱", "撑", "站定", "站立", "立于", "坐", "盘坐", "跪坐",
                "转身", "侧身", "回身", "仰头", "低头", "俯身", "抬眼", "垂眼", "闭眼", "睁眼",
                "睁开", "望向", "看向", "回眸", "点头", "摇头", "前倾", "后仰", "停住", "走近")


def _strip_subj(text):
    """去掉 <Subject N> 标记：承接句里的人物由模板统一写，末拍只留动作本身。"""
    return re.sub(r"<Subject \d+>\s*", "", str(text or "")).strip()


def _beats(act):
    """把一段 act 切成动作拍（按逗号/分号/句号）。"""
    s = _strip_subj(act).strip().rstrip("。；，,;")
    return [x.strip() for x in _BEAT_SPLIT.split(s) if x.strip()]


def last_beat(act, limit=40):
    """上镜末拍：续接段首帧必须接住的最后一个动作。"""
    b = _beats(act)
    return (b[-1] if b else _strip_subj(act))[:limit]


def first_beat(act, limit=40):
    """本段起手拍：换场景段的首帧动作起点。"""
    b = _beats(act)
    return (b[0] if b else _strip_subj(act))[:limit]


def build_seg_head(scene_name, act_self, act_prev="", relay=False, scene_subj=2, char_subj=1):
    """生成该段的首帧钉死句（head）：续接段接上镜末拍，换场景段写本段起手。"""
    name = str(scene_name or "场景").strip()
    if relay:
        tail = last_beat(act_prev)
        return ("画面第一帧就是 <Subject %d> 的%s实景：<Subject %d> 身处其中，%s的姿态仍在延续；"
                "画面由上一镜顺接而来；" % (scene_subj, name, char_subj, tail))
    return ("画面第一帧就是 <Subject %d> 的%s实景：<Subject %d> 身处其中，%s；镜头自此重建本场；"
            % (scene_subj, name, char_subj, first_beat(act_self)))



# 对齐短剧「场景清单」口径：写提示词前先登记图上有什么、在画面哪一侧，杜绝臆造与悬空交互。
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


def build_design_preflight(SCENES, spec, song_dir):
    """提交提示词前的两道设计前置工序（acting + previz）。

    产出：
    - 表演设计卡.md：逐段强度(2–3)+具象动作+反应链，全部可拍动作，不写形容词当动作；
    - 镜号表.md：逐段场景/景别/机位/运镜动机/衔接对（同场景连段=续接，换场景=断开）。
    同时把逐段表情写进 prompt_rules 的 face_by_seg，让 build_segment_prompt 真消费。
    """
    n = len(SCENES)
    face_by_seg = {}
    _story = bool((spec.get("prompt_rules") or {}).get("story_mode"))
    _duet = len(spec.get("characters") or []) >= 2
    card_lines = ["# 表演设计卡 · 逐段\n",
                  "> 固化 fxai-acting-design：抽象情绪→可拍动作；强度2–3，特写压级。"
                  "本卡为中间产物，供 H3 逐段提示词消费。\n\n"
                  + ("> 剧情双人戏：目光有方向、接收方有延迟反应；固化 02 潜台词 / "
                     "03 刺激-反应五部曲 / 08 视线匹配 / 09 表情命名+拆解。\n\n"
                     if (_story and _duet) else "")]
    shot_lines = ["# 镜号表 · 逐段\n",
                  "> 固化 fxai-storyboard-previz（multiref：多图整合/镜号表/同场景衔接对/运镜动机；宫格图不取）。"
                  "一段=一镜号；衔接对只在同场景连段范围内有效。\n\n"]
    # span 必须与 build_storyboard 编排同源：真实场景图数取自分镜的 scene_ref 最大值，
    # 不用 素材池条数（池可能少于按时长算出的出图张数，会把 span 算大、文案写错）。
    _n_real = max([int(sc.get("scene_ref") or 1) for sc in SCENES] or [0]) \
        or len(spec.get("scenes") or [])
    span = _effective_span(spec, n, _n_real)
    for i, sc in enumerate(SCENES, 1):
        lyric = str(sc.get("lyric") or "")
        vocal = bool(sc.get("vocal"))
        # 强度：有强烈意象→3，其余→2；无人声段（器乐）压到2并走肢体动作
        level = 3 if (any(w in lyric for w in _STRONG_WORDS) and
                      not any(w in lyric for w in _DESIRE_WORDS)) else 2
        if not vocal:
            level = 2
        act = str(sc.get("act") or "").rstrip("。；，,;")
        # ★ 剧情双人戏：设计卡的 face / 反应链走对手戏写法（面向对方、有延迟反应），
        #   演唱 MV 仍用 _ACTING_FACE（看镜头/看远山）。两套库分开，勿互相污染。
        if _story and _duet:
            face = _STORY_DUET_BEATS[(i - 1) % len(_STORY_DUET_BEATS)]
            react = ("对方动作刺激 → 理解 0.2–0.5s → 生理泄露(喉结/眼睑/呼吸) "
                     "→ 社会化过滤 → 延迟回应（错开半拍、只漏一处）")
        else:
            bank = _ACTING_FACE[level]
            face = _pick_face(bank, act, i)
            react = "歌词刺激 → 理解 → 生理(呼吸/肩线) → 外部动作"
        face_by_seg[str(i)] = face
        # acting 设计卡：欲求/目标/策略/反应链/强度/具象动作（中间产物，措辞可拍）
        card_lines.append("## 段%d · %s\n\n" % (i, "演唱" if vocal else "器乐"))
        card_lines.append("- 歌词意象：%s\n" % (lyric or "（无唱词）"))
        card_lines.append("- 表演强度：%d（%s）\n" % (level, "情绪外显" if level == 3 else "克制内收"))
        card_lines.append("- 反应链：%s\n" % react)
        card_lines.append("- 具象动作：%s；%s\n\n" % (act or "身姿保持端正", face))
        # previz 镜号表：场景/机位/景别/衔接对/运镜动机
        prev_ref = SCENES[i - 2].get("scene_ref") if i > 1 else None
        cur_ref = sc.get("scene_ref")
        relay = "续接（同场景连段，末帧钉下段首帧）" if prev_ref == cur_ref else "断开（换场景/首镜，重建场）"
        shot_lines.append("## 镜号%d · %.1fs–%.1fs · %s\n\n" % (
            i, sc.get("start", 0), sc.get("end", 0), "演唱段" if vocal else "器乐段"))
        shot_lines.append("- 场景图：场景%s（贯穿≤%d段）\n" % (cur_ref, span))
        shot_lines.append("- 机位/景别：%s\n" % str(sc.get("cam") or "中景固定"))
        shot_lines.append("- 运镜动机：%s\n" % _cam_motive(sc.get("cam")))
        # 该段用到的道具：ref=独立参考图（提示词按 <Picture N> 引用），embed=已画进场景图
        _p_ref = [str(p.get("name")) for p in (spec.get("prop") or [])
                  if p.get("mode") == "ref" and p.get("name") and str(p.get("name")) in act]
        _p_emb = [str(p.get("name")) for p in (spec.get("prop") or [])
                  if p.get("mode") == "embed" and p.get("name") and str(p.get("name")) in act]
        if _p_ref or _p_emb:
            _pt = []
            if _p_ref:
                _pt.append("%s（独立参考图，按道具参考引用）" % "、".join(_p_ref))
            if _p_emb:
                _pt.append("%s（已画在场景图内，沿用场景）" % "、".join(_p_emb))
            shot_lines.append("- 道具：%s\n" % "；".join(_pt))
        shot_lines.append("- 衔接对（与前镜）：%s\n\n" % relay)
    with open(fi.path(song_dir, "表演设计卡.md"), "w", encoding="utf-8") as f:
        f.write("".join(card_lines))
    with open(fi.path(song_dir, "镜号表.md"), "w", encoding="utf-8") as f:
        f.write("".join(shot_lines))
    print("[设计前置] 表演设计卡.md + 镜号表.md 已落盘（%d 段，强度2–3，同场景≤%d段续接）"
          % (n, span))
    return face_by_seg




# ★ 续接连续性硬门禁（固化用户 2026-12-12 口径：续接段=一个长动作链切到多段，
#   上一镜收尾动作必须在下一镜开头延续；衔接度必须严格检查）。
# 判据（只查勾了续接的接缝，不续接=新场景新动作链，不查）：
#   ① 续接段必须有 head_by_seg 承接句（否则无连续性锚点）；
#   ② 承接句不得含进场/切镜词（与 K 帧钉子打架，会多演一遍进场）；
#   ③ 相邻续接段的具象动作(act)首拍不得完全相同——完全相同=动作链停滞（该合并成一段）。
_ENTER_WORDS = ("走进来", "走进画面", "推门", "从画外", "入场", "进场", "上场",
                "跑到", "飞入", "飘进来", "出现于", "突然出现")
_STAGNANT_WORDS = ("站定不动", "保持不动", "原地不动")


def audit_mv_continuity(SCENES, spec, face_by_seg=None):
    """续接段前后镜动作链连续性硬门禁。返回违规列表，空=通过。"""
    bad = []
    n = len(SCENES)
    hbs = (spec.get("prompt_rules") or {}).get("head_by_seg") or {}
    # ★ 续接接缝直接从 scene_ref 序列推断（相邻两段同场景=续接），不依赖 span 公式重算——
    #   这样无论分镜是旧编排还是新编排、场景图数是否与素材池一致，门禁都能正确识别接缝。
    for i in range(1, n):  # i 为前镜段号(1起)，检查它到下一镜的续接
        cur, nxt = SCENES[i - 1], SCENES[i]
        same_scene = cur.get("scene_ref") == nxt.get("scene_ref")
        if not same_scene:  # 换场景=有意切镜，不属续接、不查连续性
            continue
        tag = "镜%d→镜%d" % (i, i + 1)
        # ① 续接段必须有承接句（钉子会强制首帧，必须有文字层承接配合）
        #   来源优先级：剧本 `- head:`（程序生成）> 制作.json 的 head_by_seg（手写）
        head_sb = str(nxt.get("head") or "").strip()
        head = head_sb or str(hbs.get(str(i + 1)) or hbs.get(i + 1) or "").strip()
        if not head:
            bad.append("%s 续接但下镜缺承接句（head_by_seg / - head 皆空，首帧无动作链锚点）" % tag)
        else:
            # ② 承接句不得含进场词
            hit = [w for w in _ENTER_WORDS if w in head]
            if hit:
                bad.append("%s 承接句含进场词%s（与K帧钉子打架，会多演一遍进场）" % (tag, hit))
            # ②之二 动作链接续度：程序生成的承接句必须逐字含上镜末拍；
            #      手写承接句须含承接声明，或至少接住上镜的一个动作词——否则只是换了个景、动作断了。
            _prev_act = _strip_subj(cur.get("act") or "")
            if head_sb:
                _tail = last_beat(cur.get("act"))
                if _tail and _tail[:6] not in head_sb:
                    bad.append("%s 程序承接句未含上镜末拍「%s」——动作链不是接出来的" % (tag, _tail))
            else:
                _ap = [w for w in ACTION_WORDS if w in _prev_act]
                _decl = any(k in head for k in ("承接", "顺接", "延续", "接住", "接着"))
                if _ap and not _decl and not any(w in head for w in _ap):
                    bad.append("%s 手写承接句既无承接声明、也没接住上镜动作词 %s —— 动作链断裂"
                               % (tag, _ap[:4]))
        # ②之三 续接段表情不得与上段完全相同（表情不推进 = 这一镜白演）
        _fb = face_by_seg or {}
        _f1 = str(_fb.get(str(i)) or "").strip()
        _f2 = str(_fb.get(str(i + 1)) or "").strip()
        if _f1 and _f1 == _f2:
            bad.append("%s 相邻续接段表情完全相同（表演未推进，续接等于原地重演）" % tag)
        # ③ 相邻续接段动作链不得停滞（首拍完全相同且是静止态）
        a1 = str(cur.get("act") or "").strip().rstrip("。；")
        a2 = str(nxt.get("act") or "").strip().rstrip("。；")
        if a1 and a1 == a2 and any(w in a1 for w in _STAGNANT_WORDS):
            bad.append("%s 相邻续接段动作完全相同且静止（动作链停滞，应合并成一段）" % tag)
    return bad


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
        #   故单独一段承载；缺省时回退用「## 曲风」。见 references/09-音乐生成-MiniMaxMusic3.md。
        "music_prompt": sec.get("音乐描述", "").strip(),
        "char_desc": sec.get("穿搭", "").strip(),
        # ★ 多人物各自穿搭：制作.json 的 char_outfits = {角色名: 穿搭}，优先于歌曲.md 的 ## 穿搭。
        #   双人/多人对戏时，每个角色各自写自己的穿搭。
        "char_outfits": prod.get("char_outfits") or {},
        # ★ 每首歌自定义「器乐段（前奏/间奏/尾奏）三段式表演」：制作.json 的 instrumental_beats
        #   = [[起,承,合], ...]；缺省回退内置 INSTRUMENTAL_BEATS（通用·户外自然主题）。
        #   室内/特定场景的歌（如棋室、书房）需自带一套贴合场景的动作，否则会套用山风/山脊等不搭的描述。
        "instrumental_beats": prod.get("instrumental_beats") or [],
        # ★ 音乐生成模型：制作.json 的 music_model = "yue2"（默认）/ "minimax3"（MiniMax Music 3）。
        #   minimax3 支持男女对唱（人声性别写在 Caption 的 Vocal Details），lyrics 用英文结构标签；
        #   yue2 无男女声标签，对唱只能靠风格描述碰运气。两套写法差异见
        #   references/08-音乐生成-Yue2.md 与 references/09-音乐生成-MiniMaxMusic3.md。
        "music_model": prod.get("music_model") or "",
        # ★ 音乐最长时长（秒）：仅 minimax3 生效（占位符 fxai_music_duration，模型可提前结束）。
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


PHASE_WORDS = ("music", "render", "auto")
STAGE_WORDS = ("music", "char_image", "prop_image", "scene_image", "render")
_VALUED_OPTS = ("--song", "--phase", "--mv-segment", "--stage")


def cli_scan(argv=None):
    """拆参数为 (opts, bare)：`--k=v` 与 `--k v` 两种写法都认。

    存在的理由（2026-12-12）：SKILL.md 与用户惯用写成 `--phase render`（空格），
    而解析只认 `--phase=render`，于是 "render" 落进位置参数被当成歌名，
    报「项目目录不存在 <项目根>/render」——文档写法跑不通，是解析与自己文档不一致。
    """
    opts, bare = {}, []
    args = list(sys.argv[1:] if argv is None else argv)
    i = 0
    while i < len(args):
        a = args[i]
        if a.startswith("--"):
            if "=" in a:
                k, v = a.split("=", 1)
                opts[k] = v
            elif a in _VALUED_OPTS and i + 1 < len(args):
                opts[a] = args[i + 1]
                i += 1
            else:
                opts[a] = True
        else:
            bare.append(a)
        i += 1
    return opts, bare


def resolve_song():
    """当前要生产的歌：--song=<名> / 位置参数 > 环境变量 SONG（不写死在脚本里）。

    位置参数里排除阶段词（music/render/auto）——否则 `--phase render` 的 render 会被当歌名。
    """
    opts, bare = cli_scan()
    if isinstance(opts.get("--song"), str) and opts["--song"].strip():
        return opts["--song"].strip()
    pos = [a for a in bare if a not in PHASE_WORDS]
    if pos:
        return pos[0]
    s = os.environ.get("SONG", "").strip()
    if s:
        return s
    raise RuntimeError("未指定歌曲：用 --song=<歌名> 或环境变量 SONG；"
                       "项目目录 {WORKSPACE}/<歌名>/ 需含 歌曲.md 与 场景素材.md")


ACTIVE_SONG = resolve_song()

# 横屏：图片长边 1920（宽 1920 高 1080，16:9）
LAND_W, LAND_H = 1920, 1080

# ---------------------------------------------------------------------------
# 运镜库 / 构图变化库（供「按时间规则算出的 N 条分镜」逐条取用）
# 场景素材池被循环复用时，保证每条分镜的「运镜 + 画面构图」都不一样。
# 项目 制作.json 可用 camera_library / compose_variants 覆盖。
# ---------------------------------------------------------------------------
CAMERA_LIBRARY = [
    ("镜头从人物侧后方缓慢推近", "构图稳定，画面带轻微呼吸感"),
    ("镜头自左向右匀速平移", "横移中保持人物处于三分线"),
    ("镜头由低处缓缓抬升", "从地面植被升到人物半身"),
    ("镜头跟随人物缓慢前行跟拍", "步伐与镜头同步，轻微手持感"),
    ("镜头绕人物平稳环绕半圈", "环绕半径稳定，背景连续流动"),
    ("镜头从高处缓缓下摇", "由天空树冠落到人物身上"),
    ("镜头先快速推近再缓慢拉远", "推拉节奏贴合乐句起伏"),
    ("镜头固定，人物缓步走入画面", "静态机位，靠人物走位产生动感"),
    ("镜头贴近前景枝叶向前穿行", "前景虚化掠过，主体渐清晰"),
    ("镜头横向缓慢移动并带轻微仰角", "保持天空占比，人物略高"),
    ("镜头从人物背后绕行至正面", "绕行半圈，落定正面中景"),
    ("镜头缓慢后退拉远", "人物渐小，环境层次渐展"),
]

# 同一素材池场景被复用时追加的构图变化（只变取景/光线，不改场景本体语义）
COMPOSE_VARIANTS = [
    "广角全景构图", "低角度仰拍构图", "前景枝叶虚化构图",
    "高角度俯瞰构图", "侧逆光轮廓构图", "三分法留白构图", "近景细节构图",
]


# ---------------------------------------------------------------------------
# ★★★ 逐段提示词：演唱段 vs 器乐段（前奏/间奏/尾奏）必须分流 ★★★
# 由「歌词对齐」给出每段是否有人声、段内第几秒唱到第几秒，提示词据此写死时间轴。
# ---------------------------------------------------------------------------
# 器乐段禁用词：出现即会让模型生成张嘴/演唱动作
_SING_WORDS = ("演唱", "歌唱", "歌声", "对口型", "开口唱", "哼唱", "唱出", "清唱", "开口演唱")

# 器乐段（无人声）的人物动作库：靠肢体表演与随拍律动把画面做活，全程闭唇安静
# ★ 器乐段（无人声）人物动作库：走动（向镜头/左/右）+ 手部动作 + 比心等动态，
# 靠身体动作与随拍律动把画面做活。
# 🔴 不写负向禁令（「不点头 / 不歪头 / 不晃身」），负向词等于把该动作喂给模型，反而诱发点头。
INSTRUMENTAL_ACTS = [
    "她缓步向镜头方向走来，双手自然垂落身侧，发丝随山风轻扬，神情舒展安静",
    "她向画面左侧走出几步，衣角与发丝随风扬起，神情松弛",
    "她抬手轻轻拨开眼前垂落的枝叶，侧身让开，动作舒缓",
    "她侧身而立，任风把长发与裙摆吹起，双手在身前交叠，呼吸般轻微起伏",
    "她闭上双眼像在感受风与光，肩线随呼吸舒展，随后睁开眼，嘴角浮起一丝笑意",
    "她蹲下身拾起一片落叶举到胸前停留片刻，再轻轻摊开掌心让它飘走，动作细致温柔",
    "她背对镜头站定，随后缓缓转过身来，向镜头走出两步，神情沉静",
    "她伸手接住飘落的细碎光点，指尖轻转，向前轻迈半步，神情专注",
]

# ★ 器乐段「三段式表演序列」
# 每套写成 **起 / 承 / 合** 三个节拍，每段带：动作 + 表情 + 神态 + 与环境的互动，
# 让 9.4 秒里有层次、有呼吸、有情绪变化，而不是一个姿势撑到底。
# 走动（向镜头/左/右）+ 手部动作 + 比心等动态，靠身体动作撑满每个节拍；
# 保持「动作+表情+神态+环境互动」层次。头部动作与眼神描写一律不写（h3 册 01）。
INSTRUMENTAL_BEATS = [
    [  # 1 风·发丝
        "她立在风中，抬手将一缕被吹乱的长发别到耳后，肩线松弛，神情安静出神",
        "她缓步向镜头方向走来几步，衣角与发丝随山风扬起，双手自然垂落身侧，呼吸与风同频",
        "她停下脚步，双手交叠在身前、指尖轻轻相触，身体正对镜头，安静地定住",
    ],
    [  # 2 侧步·回望
        "她向画面左侧迈出一步，一只手轻提裙角、另一手自然垂着，神情专注柔和",
        "她俯身让指尖在身前虚虚一点又收回，肩背被天光映亮，嘴角放松、眼尾微弯",
        "她收回手抱在身前，换重心到另一只脚，身体转正对镜头，神情沉静温婉",
    ],
    [  # 3 张开双臂·接风
        "她向画面右侧走出两三步，抬手压了压被风吹起的发，长发与裙摆一起扬起，神情舒展",
        "她张开双臂像要把风接住，胸口随呼吸起伏，脸上是彻底放松的神情，脚步在原地轻轻踏节",
        "她慢慢放下手臂交叠在身前，风小下去，转过身面向镜头，安静地笑了笑",
    ],
    [  # 4 帽檐·横走
        "她向右侧挪了半步，草帽压低半张脸，指尖在身前轻轻交握",
        "她直起身，抬手扶了扶帽檐，迈步沿画面横向走去，衣角随步子轻摆",
        "她把手收回身前交握，身体转正对镜头，呼吸放缓，整个人安静地静下来",
    ],
    [  # 5 迎光·舒展
        "她慢慢向前走，天光把她的轮廓染亮，眉眼弯起",
        "她停下来迎着光闭上眼，深深吸气，双臂随呼吸缓缓打开又收回，脸上是舒展的神情",
        "她睁开眼转过身，发丝被风吹得扬起，眼里带着笑，然后拢住衣角继续向前走",
    ],
    [  # 6 举臂·接光
        "她双手不自觉地举到胸前、指尖轻触，像接住坠落的光，神情渐沉静",
        "她向画面左侧缓步走开几步，闭上眼，睫毛在脸上投下浅影，嘴角浮起很轻的笑",
        "她睁开眼转过身面向镜头，手从胸前放下垂在身侧，整个人融进天光里，安静地定格",
    ],
    [  # 7 转身·走来
        "她背对镜头站定，肩线随呼吸缓慢起伏，一只手轻轻搭在身侧，站姿松弛",
        "她像听见了什么，缓缓转过身来，向镜头走出两三步，发丝随转身扬起，神情从茫然渐定",
        "她完全转过来面对镜头，双手自然垂落，眉眼放松，最后安静停在这个姿势",
    ],
    [  # 8 指尖光点·比心
        "她伸出手接住飘过的细碎光点，指尖轻轻一转，神情专注又有点孩子气",
        "她把手举到胸前停留片刻，再松开让光点落下去，向前轻跳半步，笑意从眼底漫到嘴角",
        "她把手放下，向前走了一步，神情安静下来，最后轻轻合了下眼又睁开",
    ],
]


def has_singing_word(text):
    t = text or ""
    return any(w in t for w in _SING_WORDS)


# 🔴 首尾安全区常量固定为 0：开口与收音一律按该段真实 vocal_windows（见 references/10-提示词写作规范.md §3.3），
# 有歌声的第一帧即开口、唱到人声窗口终点自然收，唇形全程贴音频；第一个事件不写时间戳
# （官方 full-reference-en.txt §5.1：Shot 1 has no timestamp）。
# 两个变量仅为兼容旧调用保留（0 = 不插入任何人为闭唇区）。
HEAD_GUARD = 0.0
TAIL_GUARD = 0.0


# —— 道具参考图生成规范（硬规则，所有歌曲统一，勿在 per-song 提示词里另写背景/承托物）——
# 纯白摄影棚背景 + 画面只有「道具本身」：承托物/台座/桌子/人物/场景/杂物一律不入画。
# 唯一例外：道具本身为白色或浅色（prop["light_prop"]=true）时，背景改用有对比度的
# 纯色（深灰/墨色），保证道具在图上可见。两条规则（背景 + 仅道具本身）都不可破。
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
        return (base + PROP_BG_PHOTO).strip()
    bg = PROP_BG_CONTRAST if prop.get("light_prop") else PROP_BG_WHITE
    return (base + bg).strip()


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
    rels = list(existing)
    for _i, p in enumerate(props[len(rels):], len(rels) + 1):
        _tag = p.get("tag") or ("prop_%d" % abs(hash(p.get("name", "prop"))))
        _sub = p.get("subdir") or "song_ref_prop"
        _num = int(p.get("num", 0))
        _role = str(p.get("role") or "").strip() or None
        _pr = build_prop_render_prompt(p)
        if not _pr:
            rels.append("")
            continue
        if _role:
            from comfy_client import check_image_refs as _check_image_refs
            _check_image_refs(_pr, _role)
        _dst, _rel = gen_scene_image(_pr, role=_role, w=1080, h=1920,
                                     tag=_tag, subdir=_sub, num=_num, force=False)
        rels.append(_rel)
        try:
            import shutil as _shutil
            _local = os.path.join(song_dir, "图片", "道具%d.png" % _i)
            _shutil.copyfile(_dst, _local)
        except Exception:
            pass
    if len(rels) > len(existing):
        project_assets.save(song_dir, "prop_rels", rels)
    descs = [p.get("desc", "") for p in props]
    return [(rels[i], descs[i]) for i in range(len(props))]


def resolve_existing_assets(song_dir, n_scenes, log_names=None):
    """--mv-only 用：复用已生成好的人物图/场景图，跳过生图。

    优先级：① 读 制作.json.assets 登记；② 从运行日志里的 prompt_id 反查 fxai 结果（最准）；
    ③ 兜底：列服务端目录取最后 N 个文件。
    返回 (char_rels, [scene_rel, ...], [prop_rel, ...])；char_rels 为人物图相对路径列表（支持多人物），找不到返回 ([], [], [])。

⚠️ 默认扫描目录下所有 *.log 并按修改时间倒序（最新优先），确保任何命名约定下都能复用已生成的图。
"""
    if log_names is None:
        import glob as _g
        log_names = [os.path.basename(p) for p in
                     sorted(_g.glob(os.path.join(song_dir, "*.log")),
                            key=os.path.getmtime, reverse=True)]
    assets = project_assets.load(song_dir)
    if assets.get("char_rels") and len(assets.get("scene_rels") or []) >= n_scenes:
        return list(assets["char_rels"]), list(assets["scene_rels"])[:n_scenes], list(assets.get("prop_rels") or [])
    import urllib.request
    pids = {"char": [], "scene": []}
    for name in log_names:
        p = os.path.join(song_dir, name)
        if not os.path.isfile(p):
            continue
        try:
            txt = open(p, encoding="utf-8", errors="replace").read()
        except Exception:
            continue
        for line in txt.splitlines():
            m = re.search(r"\[(charview\d+|scene):[^\]]+\] queued ([0-9a-f\-]{8,})", line)
            if not m:
                continue
            pids["char" if m.group(1).startswith("charview") else "scene"].append(m.group(2))
    if not (pids["char"] and pids["scene"]):
        return None, [], []
    base = json.load(open(os.path.join(os.path.expanduser("~"), ".workbuddy",
                                       "fxai_global.json"), encoding="utf-8")).get("comfy_url",
                                                                                   "http://127.0.0.1:8188")
    def query(ids):
        out = []
        for i in ids:
            try:
                req = urllib.request.Request(
                    base.rstrip("/") + "/fxai/tasks/result",
                    data=json.dumps({"prompt_ids": i}).encode("utf-8"),
                    headers={"Content-Type": "application/json"}, method="POST")
                with urllib.request.urlopen(req, timeout=15) as r:
                    d = json.loads(r.read().decode("utf-8"))
                u = (d.get(i) or {}).get("url")
                if u:
                    out.append(url_to_rel(u))
            except Exception:
                pass
        return out
    char_rels = query(pids["char"])  # 所有 charview 任务的产物（多人物时多个）
    _seen_c, _uniq_c = set(), []
    for r in char_rels:  # 去重并保持顺序
        if r and r not in _seen_c:
            _seen_c.add(r)
            _uniq_c.append(r)
    char_rels = _uniq_c
    scene_rels = query(pids["scene"])
    seen, uniq = set(), []
    for r in scene_rels:  # 去重并保持顺序
        if r and r not in seen:
            seen.add(r)
            uniq.append(r)
    scene_rels = uniq[:n_scenes]
    prop_rels = project_assets.get(song_dir, "prop_rels")
    if char_rels and len(scene_rels) >= n_scenes:
        project_assets.save(song_dir, "char_rels", char_rels)
        project_assets.save(song_dir, "scene_rels", scene_rels)
    return char_rels, scene_rels, prop_rels


def _parse_sing_plan(sing, k, L):
    """解析「演唱者计划」→ [(subject_idx, start, end), ...]（相对秒，演唱区）。

★ 双人对唱用：写在 分镜剧本.md 的 `- sing:` 行。调用点已把「角色名」转成 Subject 序号。
  "2"                        → 整段 <Subject 2> 开口唱
  "2(0.00-4.50) 1(4.50-9.42)" → 段内切换：前 4.5s S2 唱、后段 S1 唱（精确到秒）
  "1 2"（都不带时间）          → 演唱区内两人依次均分
  ""（空）                     → 默认 <Subject 1> 整段（向后兼容单人物歌）
"""
    da, db = HEAD_GUARD, max(HEAD_GUARD + 0.5, round(L - TAIL_GUARD, 2))
    s = (sing or "").strip()
    if not s:
        return [(1, da, db)]
    toks = re.findall(r"(\d+)\s*(?:\(\s*([\d.]+)\s*-\s*([\d.]+)\s*\))?", s)
    toks = [(int(a), b, c) for (a, b, c) in toks]
    if not toks:
        return [(1, da, db)]
    timed = [(a, float(b), float(c)) for (a, b, c) in toks if b]
    if not timed:  # 都没带时间 → 在演唱区内均分
        n = len(toks)
        span = (db - da) / n
        return [(max(1, min(k, t[0])), round(da + i * span, 2), round(da + (i + 1) * span, 2))
                for i, t in enumerate(toks)]
    out = []
    for a, b, c in timed:
        out.append((max(1, min(k, a)), max(da, b), min(db, c)))
    return out or [(1, da, db)]


def build_story_segment_prompt(char_descs, sdesc, cam, camf, act, seg, next_seg=None,
                               prop_descs=None, prompt_rules=None, face_by_seg=None):
    """★ 剧情 MV（story_mode=true）专用六段式：画面人物全程不张嘴、不对口型、只演剧情。

    歌声是画外原声（<Audio 1> 整条复用），与画面人物无关；时间轴按分镜 act 的剧情动作
    拆【起/承/合】，不用 vocal_windows，不写唇形/开口/收音。格式其余同 build_segment_prompt，
    门禁走 profile='narrative'（见 references/10 / fxai-story-mv references/03）。
    """
    import audio_video as _av
    if not isinstance(char_descs, list):
        char_descs = [char_descs]
    k = len(char_descs)
    scene_idx = k + 1
    _rules = prompt_rules or {}
    _idx = int(seg.get("index", 1) or 1)
    _hbs = _rules.get("head_by_seg") or {}
    head = str(_hbs.get(str(_idx)) or _hbs.get(_idx)
               or _rules.get("head_text") or "").strip()

    # 主体定义：按人物/动物/道具/场景四类取身份词（动物取具体动物名），统一出口 subject_identity_kind
    subj_defs = []
    _char_kinds = []
    for i, cd in enumerate(char_descs, 1):
        _k, _ident = _av.subject_identity_kind(cd)
        _char_kinds.append(_k)
        subj_defs.append("<Subject %d> 是 <Picture %d> 中的%s。" % (i, i, _ident))
    # ★ 场景/道具主体定义一律用白名单身份词「场景 / 道具」（h3_format_gate._IDENT_WHITELIST），
    #   从描述取首词（如「一盏纸灯笼」「黄昏旧街转角」）会被门禁判成场景类，与道具模板冲突。
    subj_defs.append("<Subject %d> 是 <Picture %d> 中的场景。"
                     % (scene_idx, scene_idx))
    _prop_descs = prop_descs or []
    for _j, _pd in enumerate(_prop_descs, 1):
        _p = scene_idx + _j
        subj_defs.append("<Subject %d> 是 <Picture %d> 中的道具。"
                         % (_p, _p))
    subj_defs.append("<Audio 1> 是本段原声（含人声演唱与伴奏），作为目标视频完整最终音轨直接复用，"
                     "歌声是画外演唱，画面人物全程不张嘴、不对口型。")

    retain = []
    for i, _k in enumerate(_char_kinds, 1):
        _tpl = (_av.KEEP_ANIMAL_TPL if _k == "动物" else
                _av.KEEP_PROP_TPL if _k == "道具" else
                _av.KEEP_SCENE_TPL if _k == "场景" else
                _av.keep_person_tpl(_av.subject_identity_kind(char_descs[i - 1])[1]))
        retain.append("<Subject %d> (appears in [Shot 1]): fully_preserved - %s"
                      % (i, _av.fill_keep(_tpl, i)))
    retain.append("<Subject %d> (appears in [Shot 1]): fully_preserved - %s"
                  % (scene_idx, _av.fill_keep(_av.KEEP_SCENE_TPL, scene_idx)))
    for _j, _pd in enumerate(_prop_descs, 1):
        _p = scene_idx + _j
        retain.append("<Subject %d> (appears in [Shot 1]): fully_preserved - %s"
                      % (_p, _av.fill_keep(_av.KEEP_PROP_TPL, _p)))

    people = "、".join("<Subject %d>" % i for i in range(1, k + 1))
    # 剧情表演：把该段 act 拆【起/承/合】三段动作，不写唇形/开口/收音
    _act_clean = (act or "").strip().rstrip("。；，,;")
    beats = [x.strip() for x in re.split("[；;]", _act_clean) if x.strip()] if _act_clean else []
    while len(beats) < 3:
        beats.append("站在原地，两眼看着前方，双唇自然闭合")
    beats = beats[:3]
    # ★ 双人对手戏（2026-12-14 升级）：从「只补一句两人目光相接」升级为把有方向的
    #   目光戏 + 接收方延迟反应拍融进【合】拍，形成「施压→屏住→回应」的对手戏小三角。
    #   素材优先级：分镜 act 已写的 gaze 戏 > 设计卡 face_by_seg > 内置轮换库；
    #   相邻段用不同 beat（按段号轮换），使各段目光戏保持差异。
    _gaze_re = re.compile("对视|相视|视线|看向他|看向她|看他|看她|目光|迎上|抬眼|盯")
    if k >= 2 and not _gaze_re.search(_act_clean + head):
        _duet = ""
        # 设计卡表情（若含目光戏）优先取来当对手戏素材
        _fb = (face_by_seg or {}).get(str(_idx)) or (face_by_seg or {}).get(_idx) or ""
        _fb = str(_fb).strip()
        if _fb and _gaze_re.search(_fb):
            _duet = _fb
        else:
            _duet = _STORY_DUET_BEATS[(_idx - 1) % len(_STORY_DUET_BEATS)]
        beats[2] = beats[2].rstrip("，。；,;") + "；" + _duet
    _b = round(max(HEAD_GUARD + 0.5, float(seg.get("len") or 8) - 0.4), 2)
    _span = max(0.6, _b - HEAD_GUARD)
    _t1, _t2 = round(HEAD_GUARD + _span * 0.36, 2), round(HEAD_GUARD + _span * 0.70, 2)
    no_mouth = "画面人物全程不张嘴、不对口型，歌声是画外原声，双唇保持自然闭合"
    summary = ("[reference generation + audio reuse] %s"
               "歌声为画外演唱，%s。<Audio 1> 作为原声音频。"
               % (_summary_scene_phrase("narrative", people, scene_idx), no_mouth))
    # 首帧钉死句：head 已含「画面第一帧」则不重复补（承接句自带首帧锚点）
    _first = "" if "画面第一帧" in head else (
        "画面第一帧就是 %s 站在 <Subject %d> 的实景，双唇自然闭合；\n" % (people, scene_idx))
    timeline = (
        (head + "\n" if head else "")
        + _first
        + "（%s）——【起】%s；\n" % (no_mouth, beats[0])
        + "%s ——【承】%s；\n" % (_av.fmt_at(_t1), beats[1])
        + "%s ——【合】%s；\n" % (_av.fmt_at(_t2), beats[2])
        + "%s 动作渐停，画面安静定格，双唇始终闭合。" % _av.fmt_at(_b)
    )
    _frame_tail = _rules.get("frame_rule", "").strip() or "人物处于画面构图合理位置，构图随运镜自然变化。"
    if k >= 2:
        _frame_tail = ("构图全程保持人物同框：%s 始终同时出现在同一画面内，" % people) + _frame_tail
    return (
        "主体定义:\n" + "\n".join(subj_defs) + "\n"
        "\n摘要:\n" + summary + "\n"
        "\n延续分析:\n" + "\n".join(retain)
        + "\n<Audio 1>: fully_copy - <Audio 1> 作为目标视频的完整最终音轨直接复用。\n"
        "\n详细描述:\ncamera motion\n目标视频采用电影感、自然主义的音乐视频风格。\n"
        + "[Shot 1] 本段共 %.2f 秒，严格按以下时间轴表演：\n%s\n" % (float(seg.get("len") or 8), timeline)
        + cam + "，" + camf + "，" + _frame_tail + "\n"
        + "\n整体音效:\n来自 <Audio 1> 的画外人声演唱与伴奏贯穿全程，画面人物不张嘴。\n"
        "\n非叙事音乐:\n无"
    )


def build_segment_prompt(char_descs, sdesc, cam, camf, act, seg, next_seg=None, prop_descs=None,
                         inst_beats=None, prompt_rules=None):
    """★ 按「该音频分段的真实人声状态」生成 Ref2VA 六段式提示词，支持多人物。

char_descs: list[str]，每元素 = 一个人物的**身份词**（`人物` / `年轻女子`），
            🔴 不传外观类目、不传具体颜色款式（铁律 17：类目归延续分析）；
            与多参考图片列表（人物图在前、场景图在后）一一对应：
            <Picture 1>~<Picture K> = 人物1~K，<Picture K+1> = 场景。
seg: 来自 lyrics_align.classify_segments 的分段信息
     {index, start, end, len, type, vocal, vocal_windows, lyrics}
- vocal=True  ：第一事件从第一帧开口（不写时间戳），后续事件用 `At MM:SS.mmm, …`；
                唇形与音频同步，起止按该段真实 vocal_windows（不设首尾闭唇安全区）。
- vocal=False ：全段无人声 → 明确「不演唱、不开口、双唇闭合」，改靠肢体表演做画面动感。
"""
    if not isinstance(char_descs, list):
        char_descs = [char_descs]
    # ★ 剧情 MV：全局 story_mode 开关 → 所有段走「不张嘴、演剧情」路径
    if (prompt_rules or {}).get("story_mode"):
        return build_story_segment_prompt(char_descs, sdesc, cam, camf, act, seg,
                                          prop_descs=prop_descs, prompt_rules=prompt_rules,
                                          face_by_seg=(prompt_rules or {}).get("face_by_seg"))
    k = len(char_descs)
    scene_idx = k + 1
    L = float(seg.get("len") or 0)
    wins = seg.get("vocal_windows") or []
    stype = seg.get("type") or ("演唱" if seg.get("vocal") else "间奏")
    act = (act or "").strip()
    # 🔴 段首无「闭唇过渡」句（见 references/10 §3.2）：音频整段已存在，第一帧声音就在响。
    # ★ 逐段首帧句（2026-11-24）：项目可用 prompt_rules.head_by_seg = {段号: 首帧句} 为每段
    #   写「承接上一段动作/姿态/神情」的延续句，保证镜头连贯；缺该段则回退 head_text。
    _rules = prompt_rules or {}
    _idx = int(seg.get("index", 1) or 1)
    _hbs = _rules.get("head_by_seg") or {}
    head = (str(_hbs.get(str(_idx)) or _hbs.get(_idx)
                or _rules.get("head_text") or "")).strip()

    # —— subject_definitions（人物/动物1~K + 场景K+1）——
    # 🔴 铁律 17：主体定义只写「<Picture N> 中的<身份词>。」，类目清单归下面的延续分析。
    #    身份词按人物/动物/道具/场景四类，动物取具体动物名（统一出口 subject_identity_kind）。
    subj_defs = []
    _char_kinds = []
    for i, cd in enumerate(char_descs, 1):
        _k, _ident = _av.subject_identity_kind(cd)
        _char_kinds.append(_k)
        subj_defs.append("<Subject %d> 是 <Picture %d> 中的%s。" % (i, i, _ident))
    subj_defs.append("<Subject %d> 是 <Picture %d> 中的%s。"
                     % (scene_idx, scene_idx, _av.subject_identity(sdesc, default="场景")))
    # ★ 道具参考（某件道具）：恒定追加在场景之后，<Picture/Subject> 编号 = scene_idx+1 起，
    #   与 audio_video.build_multiref_lines._row_imgs 把 prop_rels 追加在每行图片列表末尾保持一致。
    _prop_descs = prop_descs or []
    for _j, _pd in enumerate(_prop_descs, 1):
        _p = scene_idx + _j
        subj_defs.append("<Subject %d> 是 <Picture %d> 中的%s。"
                         % (_p, _p, _av.subject_identity(_pd, default="道具")))
    # —— retention_analysis（通用型白名单模板写在这里）——
    # 🔴 用 audio_video 的 KEEP_*_TPL 整行模板（与短剧同一套），门禁逐字校验：
    #    人物 / 场景 / 道具各一句「完全保留 <Picture N>。」
    retain = []
    for i, _k in enumerate(_char_kinds, 1):
        _tpl = (_av.KEEP_ANIMAL_TPL if _k == "动物" else
                _av.KEEP_PROP_TPL if _k == "道具" else
                _av.KEEP_SCENE_TPL if _k == "场景" else
                _av.keep_person_tpl(_av.subject_identity_kind(char_descs[i - 1])[1]))
        retain.append("<Subject %d> (appears in [Shot 1]): fully_preserved - %s"
                      % (i, _av.fill_keep(_tpl, i)))
    retain.append("<Subject %d> (appears in [Shot 1]): fully_preserved - %s"
                  % (scene_idx, _av.fill_keep(_av.KEEP_SCENE_TPL, scene_idx)))
    for _j, _pd in enumerate(_prop_descs, 1):
        _p = scene_idx + _j
        retain.append("<Subject %d> (appears in [Shot 1]): fully_preserved - %s"
                      % (_p, _av.fill_keep(_av.KEEP_PROP_TPL, _p)))

    people = "、".join("<Subject %d>" % i for i in range(1, k + 1))
    pics = "、".join("<Picture %d>" % i for i in range(1, k + 1))
    _prop_pics = "、".join("<Picture %d>" % (scene_idx + _j) for _j in range(1, len(_prop_descs) + 1))
    _prop_note = (" %s 作为道具参考，需完整保留其形制与质感。" % _prop_pics) if _prop_descs else ""

    if seg.get("vocal"):
        # ★ 演唱者计划：默认 <Subject 1>；双人对唱时按 seg["sing"] 指定（支持段内秒级切换）
        plan = _parse_sing_plan(seg.get("sing"), k, L)
        _singers = []
        for _sj, _a, _b in plan:
            if _sj not in _singers:
                _singers.append(_sj)
        _sing_ref = "、".join("<Subject %d> (S%d)" % (sj, sj) for sj in _singers)
        _sing_ref_sum = "、".join("<Subject %d>" % sj for sj in _singers)  # 摘要不带 (Sx)
        audio_desc = ("<Audio 1> 是本段对应的原声音轨（含清晰人声演唱与伴奏），"
                      "作为 %s 的音色参考和目标视频的完整最终音轨。" % _sing_ref)
        _duet = "（本段为对唱，%s 分别开口）" % _sing_ref_sum if len(_singers) > 1 else ""
        # 演唱段：人物开口唱歌并带表演，摘要动作短语按实际行为写「演唱并演绎剧情」
        # （纯唱不演可由项目 prompt_rules.summary_action 改 singing=演唱），与公共门禁同源。
        _act_key = ((_rules.get("summary_action") if isinstance(_rules, dict) else None)
                    or "singing_story")
        summary = ("[reference generation + audio reuse] %s"
                   "本段为「%s」，音频中有人声演唱%s。"
                   "<Audio 1> 作为原声音频。%s" % (
                       _summary_scene_phrase(_act_key, people, scene_idx),
                       stype, _duet, _prop_note))
        # ★ 内置模板是「站唱」表演（轻步移动 / 原地轻踏 / 中景做手势），会把骑乘、飞行等
        #   特殊 act 覆盖成步行。项目可用 prompt_rules 覆盖；缺省完全保持原文，其它项目不受影响。
        _pre_tail = ((_rules.get("pre_sing_text") or "").strip()
                     or "双唇仍保持闭合，只调整呼吸、肩线随乐句轻移，双脚在原地踏节；")
        _perf_tail = ((_rules.get("sing_tail") or "").strip()
                      or ("身形随乐句在画面中移步（向镜头 / 向侧方 / 原地踏步），"
                          "双手随乐句在身前做出柔和而富有表现力的手势，肩线与重心随乐句换向；"))
        # ★ 表情编排：每段一句专属表情 + 双人眼神互动，各段不重复。
        #   项目可用 prompt_rules.face_override 覆盖（群像/特殊表演用；缺省完全走内置模板）。
        # ★ 表演设计卡逐段表情（acting 固化）：face_by_seg 优先，其次 face_override，最后内置库。
        _fbs = _rules.get("face_by_seg") or {}
        _face_seg = str(_fbs.get(str(_idx)) or _fbs.get(_idx) or "").strip()
        _face_ov = (_rules.get("face_override") or "").strip()
        _face = _face_seg or _face_ov or sing_expression(seg.get("index", 1), k)
        _act_txt = (act.strip().rstrip("。；，,;") + "，") if (act or "").strip() else ""

        # ============ full_sing：Ref2VA 音频复用演唱写法（2026-11-24）============
        # ★ 音频驱动 = fully_copy 原音频全曲复用，人物跟着音频对口型——**没有台词/对白，不写 <d> 块**。
        #   唇形由「(Sx) 演唱 + <Audio 1> 原声波形」驱动，H3 直接把音频唇形贴到这个人脸上。
        # 音频驱动对口型三要点：
        #   ① 只留女主一人 → 唇形驱动目标唯一（双人同框时 H3 分不清谁唱）；
        #   ② [Shot 1] 第一事件不写时刻 → 从第一帧 0.000 起开口；
        #   ③ 唱到音频人声结束；段内静音按 vocal_windows 自然闭唇。
        if _rules.get("full_sing"):
            _wins = [(float(a), float(b)) for a, b in (wins or []) if float(b) - float(a) > 0.1]
            _parts = []
            if not _wins:
                # 无窗口数据兜底：整段开口唱
                _parts.append(
                    "<Subject 1> (S1) 从第一帧起面向镜头持续开口演唱，唇形全程严格跟随 <Audio 1> 的歌声波形开合，"
                    "只有 <Subject 1> 一人开口、唇形与歌声完整同步，唱到音频最后一个音符自然收音，%s%s，%s"
                    % (_act_txt, _face, _perf_tail))
            else:
                for _wi, (_a, _b) in enumerate(_wins):
                    if _wi == 0:
                        # 第一个事件=第一帧开口，不加时间戳（官方 §5.1）
                        _parts.append(
                            "<Subject 1> (S1) 从第一帧起面向镜头开口演唱，唇形全程严格跟随 <Audio 1> 的歌声波形逐字开合，"
                            "只有 <Subject 1> 一人开口、唇形与歌声完整同步，%s%s，%s"
                            % (_act_txt, _face, _perf_tail))
                    else:
                        _parts.append(
                            "%s 继续开口演唱，唇形继续严格跟随 <Audio 1> 的歌声波形开合，%s"
                            % (_av.fmt_at(_a), _perf_tail))
                    # 人声窗口之间 = 静音/间奏，自然闭唇换气（唇形仍跟音频，静音即闭唇）
                    if _wi + 1 < len(_wins):
                        _nxt_a = _wins[_wi + 1][0]
                        if _nxt_a - _b > 0.15:
                            _parts.append(
                                "%s 乐句间音频静音，双唇自然闭合换气、随伴奏呼吸；"
                                % _av.fmt_at(_b))
            timeline = (head + "\n" if head else "") + "\n".join(_parts)
            soundscape = "来自 <Audio 1> 的复制人声演唱与伴奏贯穿全程。"
        else:
            # 双人版默认路径（2026-11-24 同步修正，与 full_sing 同一口径）：
            # 第一事件不写时间戳（官方 §5.1），从第一帧开口；只有后续切点才用 At MM:SS。
            _parts = []
            _cur = HEAD_GUARD
            _first = True
            _lip = ("嘴唇正对镜头、口型随 <Audio 1> 的每一句歌词逐字精准开合，全程只有 <Subject 1> 一人开口、唇形与歌声严格同步；"
                    if k < 2 else "唇形与 <Audio 1> 中的人声精准同步开合，")
            # ★ 合唱：同一时间窗里的多名歌手合并成一个事件（2026-12-06）。
            #   不合并的话，后一个人的事件时间戳会回退到已经唱过的时间点，时间轴乱序，
            #   H3 会把两个声部当成"轮流唱"，合唱段就唱成了接唱。
            _grp = []
            for _sj, _a, _b in plan:
                if _grp and abs(_grp[-1][0] - _a) < 0.02 and abs(_grp[-1][1] - _b) < 0.02:
                    _grp[-1][2].append(_sj)
                else:
                    _grp.append((_a, _b, [_sj]))
            for _a, _b, _sjs in _grp:
                if _a > _cur + 0.05:
                    _parts.append(("%s （起唱前）：%s" % (_av.fmt_at(_cur), _pre_tail))
                                  if not _first else
                                  ("（起唱前）：%s" % _pre_tail))
                _lead = "" if _first else (_av.fmt_at(_a) + " ")
                if len(_sjs) > 1:
                    _who = "、".join("<Subject %d> (S%d)" % (x, x) for x in _sjs)
                    _parts.append(
                        "%s（合唱）：%s 同时开口演唱，两人的唇形各自与 <Audio 1> 中自己的声部同步开合，"
                        "一个唱低声部、一个唱高声部、口型不必完全一致，%s%s%s"
                        % (_lead, _who, _act_txt, _face, _perf_tail))
                else:
                    _sj = _sjs[0]
                    _parts.append(
                        "%s（演唱）：<Subject %d> (S%d) 开口演唱，%s%s%s，%s"
                        % (_lead, _sj, _sj, _lip, _act_txt, _face, _perf_tail))
                _first = False
                _cur = _b
            # 人声窗口终点 = 该段真实收音点；到点才收，不提前 1 秒闭唇
            if _cur < round(L, 2) - 0.05:
                _parts.append("%s （人声结束）：最后一个音符落下后双唇自然闭合，动作放缓，定格为柔和宁静的神情。"
                              % _av.fmt_at(_cur))
            timeline = (head + "\n" if head else "") + "\n".join(_parts)
            soundscape = "来自 <Audio 1> 的复制人声演唱与伴奏贯穿全程。"
    else:
        audio_desc = ("<Audio 1> 是本段对应的原声伴奏音轨（纯器乐，**没有人声演唱**），"
                      "作为目标视频的完整最终音轨直接复用。")
        # 纯器乐段：没有演唱，按实际行为写「肢体表演」
        summary = ("[reference generation + audio reuse] %s"
                   "本段为「%s」，音频是纯器乐、没有人声，人物全程不演唱。"
                   "<Audio 1> 作为原声音频。%s" % (
                       _summary_scene_phrase("instrumental", people, scene_idx),
                       stype, _prop_note))
        # 器乐段：只出现肢体表演与口型闭合状态。整段拆成【起/承/合】三段表演，每段都写动作+表情+神态。
        _idx = int(seg.get("index", 1)) - 1
        _beats_lib = inst_beats or INSTRUMENTAL_BEATS  # ★ 优先用本歌自带器乐段动作（制作.json instrumental_beats）
        beats = _beats_lib[_idx % len(_beats_lib)]
        # ★ 不开口也要有脸上的戏：分镜 beats 里没写表情时，自动补该段专属表情 + 眼神互动，
        #   否则前奏 / 间奏 / 尾奏只剩动作、人物一脸空白（2026-11-24 用户定）。
        _iface = inst_expression(seg.get("index", 1), k)
        beats = [b if _has_expr(b) else (b.rstrip("。；，,;") + "，" + _iface) for b in beats]
        _a = HEAD_GUARD
        _b = round(max(HEAD_GUARD + 0.5, L - TAIL_GUARD), 2)
        _span = max(0.6, _b - _a)
        _t1 = round(_a + _span * 0.36, 2)
        _t2 = round(_a + _span * 0.70, 2)
        tail = ("%s （段尾过渡）：动作渐停、双唇保持闭合，安静定格，把画面交给下一段。"
                % _av.fmt_at(_b))
        # 第一事件不带时间戳（官方 §5.1 `[Shot 1]` 首事件无时间戳，门禁硬拦 At 00:00.000）：
        # 器乐段第一帧即从【起】动作开始，后续【承/合】才用 At MM:SS.mmm。
        timeline = (
            (head + "\n" if head else "")
            + ("（全段无人声，不演唱、不开口、不做口型，双唇始终自然闭合）——【起】%s；\n"
               % beats[0])
            + ("%s ——【承】%s；\n" % (_av.fmt_at(_t1), beats[1]))
            + ("%s ——【合】%s，动作随乐句渐缓；\n" % (_av.fmt_at(_t2), beats[2]))
            + tail
        )
        soundscape = "来自 <Audio 1> 的复制纯器乐伴奏与环境声音贯穿全程，没有人声。"

    # ★ 双人段眼神互动兜底：门禁硬拦「同框却零互动 / 全程严肃」
    timeline = _ensure_gaze(timeline, k)

    # ★ 同框锁（2026-11-24，规范 §3.5.1）：光在场景描述里说「双人同框」压不住模型——唇形句反复出现时
    #   它仍会把镜头推成单人特写（林间信段 6/7/10 实测）。这里在**首帧句之后紧跟**一条可执行的构图锁定，
    #   与文末构图句里的同框约束前后呼应。项目可 pair_lock=false 关掉（该段刻意要单人特写时）。
    _pair_lock = _rules.get("pair_lock")
    if _pair_lock is None:
        _pair_lock = (k >= 2)
    if _pair_lock and k >= 2:
        _pl = ("（构图锁定）镜头始终保持在能同时容纳 %s 的距离，两人全程同时出现在同一画面内，"
               "不得把镜头收窄成单人特写、不得切到只拍一个人；" % people)
        if head and timeline.startswith(head):
            timeline = head + "\n" + _pl + "\n" + timeline[len(head):].lstrip("\n")
        else:
            timeline = _pl + "\n" + timeline

    # ★ 项目级覆盖：主体/坐骑数量锁定 + 取景规则。缺省 = 原「中景构图」文案。
    _scene_line = (((_rules.get("scene_rules") or "").strip() + "\n")
                   if (_rules.get("scene_rules") or "").strip() else "")
    # frame_rule 是项目级可选项（景别按镜头需要）；缺省给中性兜底，不写死具体景别。
    _frame_tail = ((_rules.get("frame_rule") or "").strip()
                   or "人物处于画面构图合理位置，构图随运镜自然变化。")
    # ★ 同框锁（2026-11-24，规范 §3.5.1）：画面 ≥2 人时默认把「两人始终同框」写进构图句。
    #   模型在「面向镜头演唱 + 唇形逐字跟随」重复出现时会把镜头推成单人特写（林间信段 6/7/10 实测），
    #   构图句给出同框硬约束可压住这个漂移。项目可 pair_lock=false 关掉（该段刻意要单人特写时）。
    _pair_lock = _rules.get("pair_lock")
    if _pair_lock is None:
        _pair_lock = (k >= 2)
    if _pair_lock and k >= 2:
        _frame_tail = ("构图全程保持人物同框：%s 始终同时出现在同一画面内，"
                       "镜头不得收窄成单人特写、不得推成只拍一个人；" % people) + _frame_tail
    # 🔴 六段小标题一律中文（2026-11-24 用户定，规范见 references/10 §1）：
    # 门禁已支持中英段名归一化（实测中文段名 PASS），MV 与短剧都用中文小标题。
    # ★ 裸代词归一（2026-12-06）：双人段把 act / 首帧句 / 器乐拍里的「她、他」换成
    #   <Subject N> 全称——H3 靠主体名判断动作落到哪张脸上，裸代词会让它押错人。
    if k >= 2:
        _wi = next((i for i, d in enumerate(char_descs, 1) if "女" in d), None)
        _mi = next((i for i, d in enumerate(char_descs, 1) if "男" in d), None)
        if _wi and _mi:
            timeline = timeline.replace("他们", "两人").replace("她们", "两人")
            timeline = re.sub(r"(?<!其)她", "<Subject %d>" % _wi, timeline)
            timeline = re.sub(r"(?<!其)他", "<Subject %d>" % _mi, timeline)
    return (
        "主体定义:\n"
        + "\n".join(subj_defs) + "\n" + audio_desc + "\n"
        "\n摘要:\n" + summary + "\n"
        "\n延续分析:\n"
        + "\n".join(retain)
        + "\n<Audio 1>: fully_copy - <Audio 1> 作为目标视频的完整最终音轨直接复用。\n"
        "\n详细描述:\n"
        "camera motion\n"
        "目标视频采用电影感、自然主义的音乐视频风格。\n"
        + _scene_line
        + ("[Shot 1] 本段共 %.2f 秒，严格按以下时间轴表演：\n%s\n" % (L, timeline))
        + cam + "，" + camf + "，" + _frame_tail + "\n"
        + (("视频中出现的道具须严格参照 %s 等道具参考图，形制与质感保持一致，不可凭空改动。\n"
            % _prop_pics) if _prop_descs else "")
        + "\n整体音效:\n" + soundscape + "\n"
        "\n非叙事音乐:\n"
        "无"
    )


def audit_ref2va_prompts(prompts, prompt_rules=None, seg_meta=None):
    """★ 六段式提示词提交前门禁 —— **调用公共唯一事实源**，本文件不另立格式规则。

    公共唯一事实源 = `fxai-h3-video-prompt/h3_format_gate.py`，短剧 / MV / 数字人口播
    共用同一校验器：逐段校验主体定义白名单、摘要（`<Picture N>` 首帧污染源）、
    延续分析白名单、详细描述（触发词 / `[Shot 1]` / 首帧钉死）、整体音效、非叙事音乐，
    外加跨段主体一致性。任一条不过直接抛错，不进入渲染。

    本函数在公共门禁之上补一层 MV 音频驱动的语义格式断言（规范见 references/10）：
    ① 原音频无台词 ② 第一帧开口 ③ 首事件无时间戳 ④ 无提前收唇
    ⑤ 首帧钉死实景句存在（只防白底首帧，不查景别——景别按镜头需要选，规范 §3.4.1）
    ⑥ 多段跨镜头延续覆盖 ⑦ full_sing 配置与段内人声窗口一致。
    prompt_rules / seg_meta 由调用点传入，用于校验配置类规则 ⑥⑦。
    """
    from h3_format_gate import enforce_h3_conversion
    rules = prompt_rules or {}
    metas = seg_meta or []
    story = bool(rules.get("story_mode"))
    # MV / 口播是「原音频驱动」写法：时间轴按【起/承/合】与（人声结束）走，正文自然叙述，
    # 不套短剧对白镜头的「建场句 → 时间轴拍 / 禁裸代词」范式（2026-12-06）。
    # 剧情 MV（story_mode）走 narrative profile：画面人物不张嘴、不对口型、只演剧情。
    # 🔴 统一走 H3 公共门禁出口（规则全文加载 + 确定性门禁；节点层再叠加模型复核）。
    bad = enforce_h3_conversion(prompts, profile=("narrative" if story else "audio_driven"),
                                require_review=False)
    for i, p in enumerate(prompts or [], 1):
        txt = p if isinstance(p, str) else str(p.get("prompt") or "")
        if "<d>" in txt or "<d[" in txt:
            bad.append("第%d段 原音频 fully_copy 驱动 = 没有台词，不得有 `<d>` 台词块（规范 §3.1）" % i)
        # 演唱专属断言（段首闭唇过渡 / 第一帧开口 / 提前收唇）仅 audio_driven 模式判；
        # 剧情 MV 本就全程闭唇、不开口，这些断言不适用。
        if not story:
            if re.search(r"段首过渡[（(]承接上一段尾帧|双唇自然闭合[、，]安静站定", txt):
                bad.append("第%d段 出现「段首 1 秒闭唇过渡」——第一帧声音已在响，须第一帧开口（规范 §3.2）" % i)
            if re.search(r"^At 00:00\.000", txt, re.M) or re.search(r"0\.00s[–\-]1\.00s", txt):
                bad.append("第%d段 第一事件写了 0 秒时间戳/闭唇区——官方 §5.1 `[Shot 1]` 首事件无时间戳（规范 §3.2）" % i)
            if re.search(r"（收束）[：:]最后一个音符落下后双唇轻轻闭合", txt):
                bad.append("第%d段 出现提前「收束闭唇」——按真实 vocal_windows 收音，不写提前收唇（规范 §3.3）" % i)
        # ⑤ 首帧钉死实景句存在（规范 §2.4）：只防「白底参考图顶成第一帧」，不查景别。
        #   景别（全身/半身/中景/近景/特写/远景）是创作判断，按本镜需要选，门禁一律放行（规范 §3.4.1）。
        if not any("画面第一帧就是" in _ln for _ln in txt.splitlines()):
            bad.append("第%d段 缺「画面第一帧就是…实景」首帧钉死句——会从白底参考图起手（规范 §2.4）" % i)
    # ⑥ 跨镜头延续（规范 §3.6）：多段项目须配齐 head_by_seg，覆盖全部段号
    _n = len(prompts or [])
    if _n >= 2:
        _hbs = rules.get("head_by_seg") or {}
        _covered = {int(x) for x in _hbs.keys() if str(x).isdigit() or isinstance(x, int)}
        _missing = [i for i in range(1, _n + 1) if i not in _covered]
        if _missing:
            bad.append("跨镜头延续：head_by_seg 未覆盖全部段号，缺 %s——每段须承接上一段收尾（规范 §3.6）"
                       % _missing[:8])
    # ⑦ full_sing 一致性（规范 §3.7）：演唱段有段内人声断档时须开 full_sing
    #   ★ 对唱例外（2026-12-06）：写了 `- sing:` 的双人段，断档由「演唱者计划」逐窗驱动
    #     （换人/换气时自然闭唇，见 _parse_sing_plan 的（起唱前）句），不需要 full_sing；
    #     full_sing 是单人音频驱动的写法，套到对唱上会强制「只有她一人开口」。
    _has_gap = any((m.get("vocal") and len(m.get("vocal_windows") or []) > 1)
                   for m in metas)
    _duet_plan = any((m.get("sing") or "").strip() for m in metas)
    if not story and _has_gap and not rules.get("full_sing") and not _duet_plan:
        bad.append("演唱段存在段内人声断档（多 vocal_windows）却未开 full_sing——段内静音不被处理（规范 §3.7）")
    # ⑧ 同框锁（规范 §3.5.1）：主体定义里 ≥3 个主体（≥2 人 + 1 场景）时，构图句须写同框约束，
    #   否则模型在唇形句重复出现时会把镜头推成单人特写（林间信段 6/7/10 实测漂移）。
    if any(len(re.findall(r"^<Subject \d+> 是 ", txt, re.M)) >= 3 for txt in
           [(p if isinstance(p, str) else str(p.get("prompt") or "")) for p in (prompts or [])]):
        for i, p in enumerate(prompts or [], 1):
            txt = p if isinstance(p, str) else str(p.get("prompt") or "")
            _n_sub = len(re.findall(r"^<Subject \d+> 是 ", txt, re.M))
            if _n_sub >= 3 and "始终同时出现在同一画面内" not in txt:
                bad.append("第%d段 画面 ≥2 人却未写同框锁——模型会把镜头推成单人特写（规范 §3.5.1）" % i)
    for msg in bad:
        print("[格式门禁] ✗ %s" % msg)
    if bad:
        raise RuntimeError(
            "Ref2VA 六段式门禁未通过（%d 处违规，不得提交）。门禁唯一事实源："
            "fxai-h3-video-prompt/h3_format_gate.py，模板见 fxai-short-drama/load_drama_spec.py 01：\n- %s"
            % (len(bad), "\n- ".join(bad[:12])))
    print("[gate] ✅ Ref2VA 六段式门禁通过：%d 条 × 六段逐段校验（公共门禁 h3_format_gate）"
          % len(prompts))
    return True


def render_ref2va_md(p):
    """人读版 `运镜提示词.md` 的六块渲染 —— 转发公共门禁，本技能不另立规则。

    提交给 ComfyUI 的 lines_data 仍用原始 p，排版不污染出片真值。
    """
    from h3_format_gate import render_six_segment_md
    txt = p if isinstance(p, str) else str(p.get("prompt") or "")
    return render_six_segment_md(txt, "运镜提示词")


# ★ 演唱表情编排队列（2026-11-24 用户定）：
#   「不同的歌词、不同的歌曲段，人物之间的表情互动都要做到位，别弄得太严肃」。
#   此前演唱行固定一句「表情安静专注」——20 段 188 秒里"笑"只出现 3 次、
#   "眼神 / 对视 / 眉眼 / 嘴角"是 0，人物看着木讷、像在念稿。
#   每条 = 演唱者面部表情 + 双人眼神互动，按段序号轮换，保证相邻段不重复。
SING_EXPRESSIONS = [
    "<Subject 1> 眉眼放松、嘴角带着一点没完全醒的笑意，唱到长音时眼睫垂下再抬起，句尾 <Subject 1> 侧头看 <Subject 2> 一眼，<Subject 2> 也在看 <Subject 1>",
    "<Subject 1> 眼睛里带着暖意、眉梢随乐句抬起，像在说一件只有两个人知道的事，唱完一句 <Subject 1> 抬眼正撞上 <Subject 2> 的视线，<Subject 1> 与 <Subject 2> 一起笑了",
    "<Subject 1> 神情温柔而专注，唱到高处时把脸抬起来望向远处、嘴角上扬，<Subject 2> 抬眼看 <Subject 1>、跟着 <Subject 1> 的节奏点头",
    "<Subject 1> 唇边一直挂着浅笑，唱到动情处眉眼低下来、声音放轻，<Subject 1> 再抬眼看 <Subject 2>，<Subject 2> 的手就停在 <Subject 1> 手边没挪开",
    "<Subject 1> 眼睛发亮、笑意一直没从脸上退下去，唱到欢快的句子 <Subject 1> 转向 <Subject 2>，<Subject 2> 挑眉配合 <Subject 1>，两人对视着笑",
    "<Subject 1> 神情认真，眼睛却含着笑，唱到某一句时抬眼看 <Subject 2>，<Subject 2> 愣了一下，随即也笑了",
    "<Subject 1> 眉眼弯起来、嘴角控制不住地上扬，<Subject 1> 看 <Subject 2> 一眼，<Subject 2> 也不躲，就这么看着 <Subject 1> 笑",
    "<Subject 1> 安静地笑，眼神柔下来望向远处，唱完一句 <Subject 1> 才转向 <Subject 2>，<Subject 2> 也不说话，只把肩膀往 <Subject 1> 那边靠了靠",
    "<Subject 1> 唱得投入时眉心蹙起、眼睛半闭，音落之后睁开眼，正好看见 <Subject 2> 在笑 <Subject 1>，<Subject 1> 也绷不住笑了",
    "<Subject 1> 神情里带一点舍不得，眼里有水光却没落下来，唱到最后一句 <Subject 1> 看向 <Subject 2>，<Subject 2> 把视线迎上去，两人都没开口",
]

# ★ 器乐段（不开口）的表情兜底：分镜 beats 里没写表情时自动补一句，
#   使前奏 / 间奏 / 尾奏有表情、脸上不空。
INST_EXPRESSIONS = [
    "<Subject 1> 神情安静，两眼看着远处，偶尔侧头看 <Subject 2> 一下",
    "<Subject 1> 嘴角带着一点笑意，眼神跟着 <Subject 2> 的手走，看完再抬起来看 <Subject 2> 的脸",
    "<Subject 1> 眉眼舒展，像是在听公园里的声音，听到什么就抬眼跟 <Subject 2> 交换一下眼神",
    "<Subject 1> 眼睛眯起来享受光，笑的时候先看光再看 <Subject 2>，两人一起眯眼笑",
    "<Subject 1> 神情松弛而温柔，<Subject 1> 与 <Subject 2> 视线碰一下就分开，各自又忍不住笑了一下",
]

# ★ 单人（纯女主）表情库：不得出现「他 / 两个人 / 对视」等词——单人画面里没有第二个人，
#   写进去会让模型凭空生成一个不存在的对象（2026-11-24「纯女主版」定）。
# 🔴 2026-12-11 同步门禁新口径：只写可拍的脸上/眼睛动作，不写叠词（轻轻/微微/缓缓）、
#    不写书面状态词（神情专注/宁静）、不用「视线落在」这类书面视线落点。
SING_EXPRESSIONS_SOLO = [
    "眼睫垂下再抬起，嘴角向上拉开一点",
    "眉梢随乐句抬起，把一个手势停在胸前",
    "嘴角上扬，两眼看着镜头前方",
    "眉眼低下、随后抬眼望向前方",
    "眉眼弯起，笑脸保持住",
    "眯起眼、随后嘴角向上带一下",
    "下巴抬起，双手向两侧张开",
    "两眼看着远处、再收回看镜头",
    "眉心收拢、眼睛闭上、再睁开",
    "抿嘴、嘴角向上带一下，两眼看着镜头",
]

INST_EXPRESSIONS_SOLO = [
    "两眼看着前方，眨一下眼，嘴角带一点笑",
    "嘴角带着笑意，两眼随着移动的手势看过去",
    "眉眼舒展，两眼看着远处，抬起一只手停在半空",
    "眯起眼迎着光，两眼看着天光，嘴角向上带一下",
    "呼出一口气，两眼看着前方笑了一下",
]

# 表情类词（用于判断分镜 beats 里有没有写「脸」上的戏）
_EXPR_WORDS = ("笑", "笑意", "眼神", "目光", "神情", "眉眼", "嘴角", "眼眶",
               "抿唇", "挑眉", "抬眼", "垂眼", "对视", "相视", "眯眼", " eyes")


# 门禁要的是「表情词 + 可拍视线动作」两样俱全：只有表情词（眉眼舒展）会被判一脸空白，
# 故自检判据与门禁同口径——两样都命中才算写过表情，否则自动补一条完整表情。
_GAZE_ACTION = ("两眼看着", "两眼看", "看向", "望着", "望向", "盯着", "转头")


def _has_expr(text):
    s = str(text or "")
    return any(w in s for w in _EXPR_WORDS) and any(w in s for w in _GAZE_ACTION)


def sing_expression(seg_index, k_people=2):
    """取该段的演唱表情。双人=含眼神互动；单人=纯自我表情（不出现「他」，否则单人画面写出不存在的人）。"""
    if int(k_people or 1) < 2:
        return SING_EXPRESSIONS_SOLO[(int(seg_index or 1) - 1) % len(SING_EXPRESSIONS_SOLO)]
    return SING_EXPRESSIONS[(int(seg_index or 1) - 1) % len(SING_EXPRESSIONS)]


def inst_expression(seg_index, k_people=2):
    """取该段的器乐段表情兜底（不开口也要有脸上的戏）。单人版同上，不写「他」。"""
    if int(k_people or 1) < 2:
        return INST_EXPRESSIONS_SOLO[(int(seg_index or 1) - 1) % len(INST_EXPRESSIONS_SOLO)]
    return INST_EXPRESSIONS[(int(seg_index or 1) - 1) % len(INST_EXPRESSIONS)]


# 眼神互动词（门禁 `_GAZE_RE` 同口径）：双人段必须至少命中一个
_GAZE_WORDS = ("对视", "相视", "视线", "看他", "看她", "目光", "迎上")


def _ensure_gaze(timeline, k_people):
    """★ 兜底：双人同框但整段没有一处眼神互动时，补一句。

    门禁会硬拦「两个人各看各的像陌生人 / 全程严肃」，这里保证任何写法都不会漏。
    """
    if int(k_people or 1) < 2:
        return timeline
    if any(w in (timeline or "") for w in _GAZE_WORDS):
        return timeline
    return (timeline or "") + (
        "\n（眼神互动）：<Subject 1> 的目光在句末转向 <Subject 2>，<Subject 2> 抬眼迎上，两人都没说话，只一起笑了一下。")


def build_scene_prompt(char_descs, sdesc, cam, camf, act, seg=None):
    """兼容旧调用：未传分段信息时按「演唱段」处理。char_descs 可传 list 或单值。"""
    if not isinstance(char_descs, list):
        char_descs = [char_descs]
    if seg is None:
        seg = {"index": 1, "len": 10.0, "type": "演唱", "vocal": True,
               "vocal_windows": [(1.0, 10.0)]}
    return build_segment_prompt(char_descs, sdesc, cam, camf, act, seg)


def audio_duration(wav_path):
    try:
        with wave.open(wav_path, "rb") as w:
            return w.getnframes() / float(w.getframerate())
    except Exception:
        return None


# ---------------------------------------------------------------------------
# ★★★ MiniMax / H3 精确分段算法（公共件 fxai-audio-video，本文件只做转发）★★★
# 与节点 FxAiAudioSegmenterV2.select_segment(目标模型="MiniMax") 逐行同构。
# 传「平均分段时长 = 10」时节点先向下对齐到 17k+5 网格：240 帧 → 226 帧 → 9.41667 s/段。
# **分段数一律用本公式算，`ceil(时长/10)` 估算会差 1 段**，场景数/时间窗/歌词对位会全错。
# 公式本体见 fxai-audio-video/audio_video.py：h3_align_down / h3_segments / h3_segment_count。
# ---------------------------------------------------------------------------
H3_FPS = 24


def h3_align_down(frames):
    """最大的 17k+5 <= frames（转调公共件）。"""
    return _av.h3_align_down(frames)


def h3_segments(duration, avg_seg=10.0, fps=H3_FPS):
    """一条音频按 H3 规则切段 → (每段秒数 list, 每段 (start,end) 边界 list)（转调公共件）。"""
    return _av.h3_segments(duration, avg_seg, fps)


def h3_segment_count(duration, avg_seg=10.0):
    """只要分段数（转调公共件）。"""
    return _av.h3_segment_count(duration, avg_seg)


def split_lyrics_by_windows(lyrics, n, weights=None):
    """把歌词按权重近似分配到 n 个时间窗，返回每窗的歌词文本。

weights=None → 按字数权重；传入窗长列表 → 按「时间占比」分配（更准，推荐）。
★ 用途：写完音乐、算出场景数 N 之后，给每一条分镜提供「这段时间大概唱到哪句」，
  以便逐段对照歌词意境写场景与运镜（真实时间戳由后面 whisper 字幕阶段给出）。
"""
    lines = [l.strip() for l in lyrics.splitlines()
             if l.strip() and not l.strip().startswith("[")]
    if not lines:
        return [""] * n
    if weights and len(weights) == n and sum(float(x) for x in weights) > 0:
        w = [max(1e-6, float(x)) for x in weights]  # 按真实窗长占比分配（推荐）
    else:
        w = [1.0] * n  # 退化：均分
    total = float(sum(w))
    out, buf, acc, idx = [], [], 0.0, 0
    # 歌词侧累计权重（按字数）
    lw = [max(1, len(l)) for l in lines]
    ltot = float(sum(lw))
    cum = 0.0
    for i in range(n):
        cum += w[i]
        target = (cum / total) * ltot  # 该窗结束时应唱到的字数位置
        while idx < len(lines) and (acc + lw[idx]) <= target + 1e-6 and (len(buf) == 0 or acc < target):
            buf.append(lines[idx])
            acc += lw[idx]
            idx += 1
        if not buf and idx < len(lines):  # 该窗至少分到一句
            buf.append(lines[idx])
            acc += lw[idx]
            idx += 1
        out.append(" / ".join(buf))
        buf = []
    # 余下未分配的歌词并入最后一窗
    if idx < len(lines):
        out[-1] = (out[-1] + " / " + " / ".join(lines[idx:])).strip(" /")
    return out


def build_storyboard(spec, n_scenes, seg_info, duration=None, scene_overrides=None, span=None,
                    n_chars=1):
    """★ 核心：**第 i 条分镜 ↔ 第 i 个音频分段，一一对应**。

场景图仍按时间规则只出 n_scenes 张，但 **提示词逐段独立**（行数 = 分段数），
使「前奏/间奏不演唱」「某段从切点时刻开唱」能精确写进每一段。

seg_info: lyrics_align.classify_segments 的结果（含 type / vocal / vocal_windows / lyrics）
- 前 n_scenes 条：带 img（要真正生成场景图），可加构图变体让画面条条不同。
- 之后的条：img 标为「复用场景X」，只写该段自己的运镜与动作。
- 无人声段（前奏/间奏/尾奏）：act 一律换成器乐动作库的肢体表演，演唱类描写不写进 act。
"""
    pool = spec["scenes"]
    cam_lib = spec.get("camera_library") or CAMERA_LIBRARY
    variants = spec.get("compose_variants") or COMPOSE_VARIANTS

    # 场景图索引 j(0起) → 该图的 (img, sdesc, name)：前 n_scenes 张按素材池循环铺
    # scene_overrides：旧剧本（按场景创作的 N 条）传进来，直接继承已创作内容，不浪费创作
    scene_table = []
    for j in range(n_scenes):
        base = pool[j % len(pool)]
        img = base["img"]
        if j >= len(pool):  # 素材池被循环复用 → 追加构图变体，防止雷同
            img = img + "，" + variants[(j - len(pool)) % len(variants)]
        item = {"img": img, "sdesc": base["sdesc"], "name": base["name"],
                "cam": base["cam"], "camf": base["camf"], "act": base["act"]}
        o = scene_overrides[j] if (scene_overrides and j < len(scene_overrides)) else None
        if o:
            for k in ("img", "sdesc", "cam", "camf", "act", "name"):
                v = (o.get(k) or "").strip()
                if v and not v.startswith("复用场景"):
                    item[k] = v
        scene_table.append(item)

    # ★ 歌词感知场景图：有真实歌词的片段，场景图提示词贴近该段歌词的
    # 环境意象；纯器乐段 / 无唱词段（歌词意象为空）→ 保持素材池主题自由发挥。
    # 多参考铁律：场景图必须空镜，故明确「只取自然/环境意象、不出现人物」。
    if not scene_overrides:  # 仅自动生成时注入；人工已创作的 img 尊重其原意
        _seg_by_scene = {}
        for _i, _sg in enumerate(seg_info, 1):
            _j = (_i - 1) % n_scenes
            if _sg.get("vocal") and _sg.get("lyrics"):
                _seg_by_scene.setdefault(_j, _sg)  # 每个场景图取首个有歌词的演唱段
        for _j, _sg in _seg_by_scene.items():
            _lyr = " / ".join(x.get("lyric", "") for x in _sg.get("lyrics", [])).strip()
            if _lyr and 0 <= _j < len(scene_table):
                scene_table[_j]["img"] = (
                    scene_table[_j]["img"]
                    + "；画面环境呼应此段歌词意境：「" + _lyr
                    + "」，但只表现其中的自然与环境意象（光线、天气、天空、地面与空气里的细节），"
                    + "保持无主角场景；群演 / NPC / 其他角色 / 路人 / 生活气息元素按剧情需要允许")

    # ★ 场景续接编排（固化 previz「同场景衔接对」+ 续接≤3段，2026-12-12）：
    #   全程每张场景图连续贯穿 span 段（默认 3，硬上限 3）：段1-3=场景1、段4-6=场景2……
    #   相邻同场景段由 relay_plan 自动勾「场景续接」，满 span 换下一张自动断 → 杜绝长链漂移。
    #   ——这是 MV 多参考「相同场景可续接、一个场景最多贯穿 3 段」的程序固化。
    #   生图解耦：scene_table 仍含 n_scenes 张各不相同的图（render 阶段按 i 逐张生成），
    #   本编排只改「哪段引用哪张图」，不改生图内容 → 无重复生图。
    #   span=1 退回旧的逐段轮换（不续接），便于需要全程切镜的项目。
    if span is None:
        # 实际跨度 = min(项目配置, ceil(段数/场景图数))：既≤3段上限，又正好铺满全部场景图，
        # 保证每张图都被用到、全程都有续接，且不增减生图数量。
        span = _effective_span(spec, len(seg_info), n_scenes)
    span = max(1, min(int(span), 3))
    out = []
    prev_ref = None      # 上一段引用的场景图（判续接：同图=续接）
    prev_act = ""        # 上一段动作（续接段首帧接住它的末拍）
    for i, sg in enumerate(seg_info, 1):
        ref = ((i - 1) // span) % n_scenes  # 连续 span 段引用同一张图
        tb = scene_table[ref]
        # img 字段：仅「该图第一次被引用」的那段写真实 img（render 阶段据此生图），
        # 后续引用段标「复用」。保证 n_scenes 张图各只生成一次、内容各不相同。
        if (i - 1) < n_scenes * span and (i - 1) % span == 0:
            img = tb["img"]
        else:
            img = "复用场景%s（无需修改）" % cn(ref + 1)
        if i <= len(pool):
            cam, camf = tb["cam"], tb["camf"]  # 素材自带的原创运镜
        else:
            cam, camf = cam_lib[(i - 1) % len(cam_lib)]
        if sg.get("vocal"):
            act = tb["act"]
        else:
            # ★ 器乐段草稿动作：优先用本歌自带 instrumental_beats（双人/贴合场景），
            #   缺省才回退内置单人动作库（通用·户外自然主题）。
            #   取该组「起」拍作为草稿 act；完整【起/承/合】在提示词层展开。
            _ib = spec.get("instrumental_beats") or []
            if _ib:
                _grp = _ib[(i - 1) % len(_ib)]
                if isinstance(_grp, (list, tuple)) and _grp:
                    act = _grp[0]
                elif isinstance(_grp, str) and _grp.strip():
                    act = _grp
                else:
                    act = INSTRUMENTAL_ACTS[(i - 1) % len(INSTRUMENTAL_ACTS)]
            else:
                act = INSTRUMENTAL_ACTS[(i - 1) % len(INSTRUMENTAL_ACTS)]
        lyric = " / ".join(x["lyric"] for x in sg.get("lyrics", [])) \
            or ("（%s·无唱词）" % (sg.get("type") or "器乐"))
        relay = (prev_ref is not None and ref == prev_ref)
        head = build_seg_head(tb["name"], act, prev_act, relay=relay,
                              scene_subj=n_chars + 1, char_subj=1)
        prev_ref = ref
        prev_act = act
        out.append({
            "index": i,
            "start": sg.get("start", 0),
            "end": sg.get("end", 0),
            "len": sg.get("len", 0),
            "type": sg.get("type", ""),
            "vocal": bool(sg.get("vocal")),
            "vocal_windows": sg.get("vocal_windows") or [],
            "scene_ref": ref + 1,  # 引用的场景图序号（1 起）
            "lyric": lyric,
            "name": tb["name"],
            "img": img,  # 场景图提示词（前 N 条用于生图）
            "sdesc": tb["sdesc"],
            "cam": cam,  # 该段运镜（主）
            "camf": camf,  # 该段运镜细化
            "act": act,  # 该段人物动态（器乐段已换为肢体表演）
            "head": head,  # 首帧钉死句：续接段接上镜末拍，换场景段写本段起手（门禁逐字核对）
        })
    return out


def relay_span_of(plan):
    """从 scene_ref 序列反推「同图连续贯穿」的实际跨度（最长连续 run）。1=逐段轮换，无续接。"""
    best, run = 1, 1
    for a, b in zip(plan, plan[1:]):
        if int(a.get("scene_ref") or 0) == int(b.get("scene_ref") or 0) and int(a.get("scene_ref") or 0):
            run += 1
            best = max(best, run)
        else:
            run = 1
    return best


def rearrange_storyboard(old_plan, n_scenes, seg_info, span, n_chars=1, base=None):
    """把旧「逐段轮换」分镜重排成「同场景贯穿 span 段」，人工创作一条不丢。

    存在的理由：续接编排写在 build_storyboard 里，但 main 只要发现剧本条数=分段数就整份复用，
    新编排永远进不去——编排代码会成孤岛。这里按新 scene_ref 重排，搬运规则分两类：
      - img / sdesc / 场景名：属于**场景图**，按图搬运（同图各段共用一份，不重复生图）；
      - act / cam / camf / sing：属于**段**（那一段时间点的表演），按段号原位保留；
      - head：按新编排全部重算（续接段接上段末拍，换场景段写本段起手）。
    """
    base = base or []
    img_by, sd_by, nm_by = {}, {}, {}
    for sc in old_plan:
        r = int(sc.get("scene_ref") or sc.get("index") or 1)
        img = str(sc.get("img") or "")
        if r not in img_by and img and not img.startswith("复用场景"):
            img_by[r] = img
            sd_by[r] = sc.get("sdesc", "")
            nm_by[r] = sc.get("name", "")
    out, prev_ref, prev_act = [], None, ""
    for i, sg in enumerate(seg_info, 1):
        ref = ((i - 1) // span) % n_scenes + 1
        old = old_plan[i - 1] if (i - 1) < len(old_plan) else {}
        b = base[i - 1] if (i - 1) < len(base) else {}
        name = nm_by.get(ref) or b.get("name") or ("场景%d" % ref)
        act = str(old.get("act") or b.get("act") or "")
        first = ((i - 1) % span == 0)
        relay = (prev_ref is not None and ref == prev_ref)
        item = dict(b)
        item.update({
            "index": i,
            "start": sg.get("start", 0), "end": sg.get("end", 0),
            "len": sg.get("len", 0), "type": sg.get("type", ""),
            "vocal": bool(sg.get("vocal")),
            "vocal_windows": sg.get("vocal_windows") or [],
            "scene_ref": ref,
            "name": name,
            "img": ((img_by.get(ref) or b.get("img", "")) if first
                    else "复用场景%s（无需修改）" % cn(ref)),
            "sdesc": sd_by.get(ref) or b.get("sdesc", ""),
            "cam": old.get("cam") or b.get("cam", ""),
            "camf": old.get("camf") or b.get("camf", ""),
            "act": act,
            "sing": old.get("sing", ""),
            "lyric": b.get("lyric") or old.get("lyric", ""),
            "head": build_seg_head(name, act, prev_act, relay=relay,
                                   scene_subj=n_chars + 1, char_subj=1),
        })
        out.append(item)
        prev_ref, prev_act = ref, act
    return out


def render_storyboard_md(scenes, song, duration, seg, seg_sec, seg_secs=None, n_scenes=None, n_chars=1):
    """把 N 条分镜渲染成 Markdown 创作档（★ 2026-09-29：创作类文本一律 .md）。

★ 两套模板，按角色数自动切换（互不干扰）：
  - 单人（n_chars≤1）：基础字段 img/sdesc/cam/camf/act —— 与旧版完全一致。
  - 双人/多人（n_chars>1）：额外输出 `- sing:` 演唱者字段 + 对唱规范说明（见 references/07-双人对唱.md）。

结构（脚本可回读解析）：
  ## 分镜 <i>｜<场景名>（<start>s - <end>s）
  歌词意象：…
  - img / sdesc / cam / camf / act [ / sing（双人模板）]：…
"""
    per_seg = h3_align_down(round(seg_sec * H3_FPS)) / float(H3_FPS) if seg_sec else 0.0
    n_scenes = n_scenes or len(scenes)
    lines = [
        "# 分镜剧本 · %s" % song,
        "",
        "- 歌曲时长：%.2f s" % (duration or 0),
        "- 音频分段（H3 精确）：%d 段｜请求每段 %ss，服务端向下对齐为 **%.5fs**（%d 帧 @ %dfps，17k+5 网格）" % (
            seg, seg_sec, per_seg, h3_align_down(round(seg_sec * H3_FPS)), H3_FPS),
        "- 分段时长序列：%s" % (", ".join("%.2f" % x for x in (seg_secs or [])) or "-"),
        "- 场景图：%d 张（时间规则下限 与 场景素材.md 规划数 取大 → max(下限, 规划)，已是规划上限）→ 逐段循环引用" % n_scenes,
        "- 歌词对齐：字幕.ass / 歌词时间轴.json（whisper 强制对齐，音乐出来即生成，成片直接复用）",
        "",
        "> 铁律：第 i 条分镜 = 第 i 个音频分段，**一一对应**（lines_data 行数 = 分段数）。",
        "> 「是否演唱」由该段内是否命中字幕决定：前奏/间奏/尾奏只写肢体表演与随拍律动，演唱、歌声、对口型都不写。",
        "> 每段的首 1s 与尾 1s 是过渡安全区（实际切片会漂移），提示词里已自动处理，创作时不必再写。",
    ]
    if n_chars > 1:
        lines += [
            "> ★ 本档为【对唱模板】（%d 人）：`- sing:` 指定谁开口 —— 写角色名（如 `女主`/`男主`）表示整段由他唱；" % n_chars,
            ">   段内切换写 `男主(0.00-4.50) 女主(4.50-9.42)`（秒为**段内相对秒**，可精确到 0.01s）。留空则默认第一个角色整段唱。",
            ">   完整规范见 references/07-双人对唱.md。",
        ]
    else:
        lines.append("> 本档为【独唱模板】（1 人）：演唱段默认由该角色开口，无需 sing 字段。")
    lines.append("")
    for sc in scenes:
        lines.append("## 分镜 %d｜%s（%.2fs - %.2fs）" % (
            sc.get("index", 0), sc.get("name", ""),
            sc.get("start", 0), sc.get("end", 0)))
        lines.append("段落类型：%s（%s）" % (sc.get("type", ""), "有人声" if sc.get("vocal") else "无人声"))
        _w = sc.get("vocal_windows") or []
        lines.append("段内人声：%s" % (
            "、".join("%.2fs-%.2fs" % (a, b) for a, b in _w) if _w else "无"))
        lines.append("引用场景图：%s" % sc.get("scene_ref", ""))
        lines.append("歌词意象：%s" % sc.get("lyric", ""))
        lines.append("")
        for key in ("img", "sdesc", "cam", "camf", "act"):
            lines.append("- %s: %s" % (key, sc.get(key, "")))
        if sc.get("head"):   # 续接承接句由程序生成，落纸便于回读与复核（不靠人补）
            lines.append("- head: %s" % sc["head"])
        if n_chars > 1:  # ★ 对唱模板才输出演唱者字段（独唱模板与旧版完全一致）
            lines.append("- sing: %s" % sc.get("sing", ""))
        lines.append("")
    return "\n".join(lines) + "\n"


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


# 多角色四视图穿搭独立性门禁（2026-12-13 固化）
# 根因：char_outfits 留空时 _char_desc 回退到整首歌的「## 穿搭」段，该段把多个角色写在同一句里，
#       每个角色四视图拿到同一段合写提示词，参考图虽各自独立，文字却令两人串成同一套造型。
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


def step(msg):
    print("\n========== %s ==========" % msg, flush=True)


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    # 运行阶段：music=只出音乐+分镜草稿后停下（等逐段创作）；render=读已创作分镜出图+MV+字幕；
    # auto（默认）=有匹配剧本就渲染，否则一次性跑完（草稿自动铺）。
    _opts, _bare = cli_scan()
    PHASE = str(_opts.get("--phase") or "auto")
    for _a in _bare:      # 裸写法 `produce_song.py 云上清欢 render` 也认
        if _a in PHASE_WORDS:
            PHASE = _a
    if PHASE not in PHASE_WORDS:
        raise RuntimeError("--phase 只认 %s，收到 %r" % (" / ".join(PHASE_WORDS), PHASE))
    # ★ 任务链分段：--stage=<节点> 只跑该节点职责并落盘退出；前序产物一律复用，不重新生成。
    #   与 --phase 的区别：phase 是粗粒度两阶段（music/render），stage 对齐任务链的 4 个生产节点。
    STAGE = str(_opts.get("--stage") or "").strip()
    if STAGE and STAGE not in STAGE_WORDS:
        raise RuntimeError("--stage 只认 %s，收到 %r" % (" / ".join(STAGE_WORDS), STAGE))
    if STAGE == "render":
        raise RuntimeError(
            "--stage render 已隔离：剧情 MV 渲染走 fxai-story-mv/story_render_shortdrama.py"
            "（短剧工作流，音频后期混入）；演唱对口型 MV 走 produce_song.py --phase render。")
    if STAGE == "music":
        PHASE = "music"
    MV_SEGMENT = None  # 0 起索引；非 None = 只重渲该段（隐含 --mv-only，跳过全曲字幕烧录）
    _mvs = _opts.get("--mv-segment")
    if _mvs not in (None, True):
        try:
            MV_SEGMENT = int(_mvs)
        except ValueError:
            raise RuntimeError("--mv-segment 需要整数（0 起段索引，故事板第 N 段 → N-1）")
    SONG_DIR = os.path.join(WORKSPACE, ACTIVE_SONG)
    # 兼容两种工作目录：① WORKSPACE 是工作区根（手工跑：MUSIC_WORKSPACE=根，SONG_DIR=根/歌名）；
    #   ② cwd 就是项目目录（任务链执行器 cwd=项目根）——此时 WORKSPACE/歌名 会拼成 项目/项目，
    #   若项目根本身含 歌曲.md 且目录名=歌名，直接取 WORKSPACE，避免歌名重复拼一层。
    _ws_is_project = (not os.path.isdir(SONG_DIR)
                      and os.path.basename(os.path.normpath(WORKSPACE)) == ACTIVE_SONG
                      and (os.path.isfile(os.path.join(WORKSPACE, "歌曲.md"))
                           or os.path.isfile(os.path.join(WORKSPACE, "任务链.json"))))
    CFG_WORKSPACE = WORKSPACE
    if _ws_is_project:
        SONG_DIR = WORKSPACE
        # 任务链 cwd=项目目录：config.json 在工作区根（父目录），配置读取目录上抬一层。
        CFG_WORKSPACE = os.path.dirname(os.path.normpath(WORKSPACE))
    if not os.path.isdir(SONG_DIR):
        raise RuntimeError("项目目录不存在：%s（需含 歌曲.md 与 场景素材.md）" % SONG_DIR)
    # 音乐节点此刻还没有场景素材（那是下游场景设计阶段产物），不要求；其余阶段照常要求。
    spec = load_song_project(SONG_DIR, ACTIVE_SONG, require_scenes=(STAGE != "music"))  # ★ 一切歌曲数据都从项目目录读
    T = spec["tags"]
    # ★ 项目级提示词覆盖：只有列进 segments 的分镜才套用骑乘/特殊表演规则（1 起镜号）
    _PR = spec.get("prompt_rules") or {}
    RULE_SEGMENTS = set()
    for _x in (_PR.get("segments") or []):
        try:
            RULE_SEGMENTS.add(int(_x))
        except (TypeError, ValueError):
            pass
    IMG_DIR = os.path.join(SONG_DIR, "图片")  # ★ 唯一子文件夹：所有产出图
    os.makedirs(IMG_DIR, exist_ok=True)

    if STAGE == "prop_image":
        _props = plan_props([], spec, SONG_DIR)
        _refs = [p for p in _props if p.get("mode") == "ref"]
        _pairs = resolve_prop_rels(SONG_DIR, _refs)
        print("\n[STOP] --stage prop_image：道具清单 + 道具图已落盘（%d 件），本节点职责完成退出；下一步 scene_image。"
              % len([r for r, _ in _pairs if r]), flush=True)
        return

    # ★ 从工作区配置 config.json 读取人物与尺寸（用户/UI 维护，不写死）
    cfg = load_config(CFG_WORKSPACE)
    # 本项目尺寸覆盖（制作.json 的 size：竖屏/横屏差异属于项目数据，不写死在脚本里）
    if spec.get("size"):
        cfg["defaults"].update(spec["size"])
        # ★ 项目覆盖也要过「模型出得来吗」校验：768×432 这种（432 不整除 32）模型侧做不出，
        #   只作方向提示；命名/画布仍以落盘后实测为准。不校验的话错值会静默一路走到文件名。
        from mv_config import check_mv_size as _chk_mv
        _chk_mv(cfg["defaults"])
    # 合并运行时覆盖（仅内存，不写回配置；对话临时要求才填 RUN_OVERRIDES）
    if RUN_OVERRIDES.get("defaults"):
        cfg["defaults"].update(RUN_OVERRIDES["defaults"])
    # 人物：运行时覆盖 > 项目 制作.json 指定 > 配置首个启用人物
    song_chars = (RUN_OVERRIDES.get("characters")
                  or spec.get("characters")
                  or [n for n, c in cfg["characters"].items() if c.get("enabled", True)])
    if not song_chars:
        raise RuntimeError("未配置《%s》的人物：请在 config.json 的 characters 配好，或在项目的 制作.json 指定 characters" % ACTIVE_SONG)
    lead = song_chars[0]
    lead_char = get_character(cfg, lead)
    REF = resolve_ref(lead_char.get("ref_image")) if lead_char else None
    if not REF:
        raise RuntimeError("人物「%s」未配置 ref_image（参考图相对路径，如 avatar/000.png）" % lead)
    # 人物参考图（type=face 面部特征参考图）：面貌五官由参考图本身复刻，配置 desc 只作标记、不进提示词
    FACE_MARK = (lead_char.get("desc") if lead_char else "") or ""
    # 当歌穿搭（每歌不同，来自 歌曲.md 的「## 穿搭」）：发型/妆容/服装
    OUTFIT_DESC = spec.get("char_desc", "")
    # ★ 多人物各自穿搭（制作.json 的 char_outfits）：{角色名: 穿搭}。缺省则回退 config.char_desc / OUTFIT_DESC。
    CHAR_OUTFITS = spec.get("char_outfits") or {}
    # ★ 本歌自带「器乐段三段式表演」（制作.json instrumental_beats）；空则用内置通用库。
    INST_BEATS = spec.get("instrumental_beats") or []
    # 四视图 / 场景运镜 / MV 合成：文字只描述穿搭，面貌由参考图锁定（不写任何五官脸型，防止污染形象）
    CHAR_DESC = OUTFIT_DESC
    CHAR_FULL = OUTFIT_DESC
    print("[config] 人物面貌以参考图为准（%s），提示词只写当歌穿搭" % FACE_MARK)
    # 多人物定义：每个 enabled 角色 → (name, cfg, ref, 当歌穿搭 desc)；文件名由配置给出，
    # 归档时按 人物1.png / 人物2.png … 动态编号（与场景图规则一致）。
    char_defs = []
    for _cn in song_chars:
        _cc = get_character(cfg, _cn)
        if not _cc:
            print("[warn] 人物「%s」在 config.json 中不存在，跳过" % _cn)
            continue
        _ref = resolve_ref(_cc.get("ref_image"))
        if not _ref:
            raise RuntimeError("人物「%s」未配置 ref_image（参考图相对路径，如 avatar/000.png）" % _cn)
        # 每人各自的当歌穿搭：优先用配置里的 char_desc，否则共用整首歌的 OUTFIT_DESC（歌曲.md ## 穿搭）。
        # ★ 配置里的 desc 只是「面貌以参考图为准」的标记（SKILL.md:318），提示词只从 char_desc / OUTFIT_DESC 取值——
        # 它与生成四视图时用的提示词（当歌穿搭）是两回事。所以这里只取 char_desc / OUTFIT_DESC，
        # 不取 _cc.get("desc")。并加防御：万一 char_desc 误写成标记文案，直接回退 OUTFIT_DESC。
        # 这是 MV / 多参考全局铁律，详见 SKILL.md 经验速查 #13（人物描述必须写实际穿搭）。
        _char_desc = (CHAR_OUTFITS.get(_cn) or _cc.get("char_desc") or OUTFIT_DESC)
        if _char_desc and ("仅标记" in _char_desc or "以参考图为准" in _char_desc or "复刻五官" in _char_desc):
            _char_desc = OUTFIT_DESC
        char_defs.append((_cn, _cc, _ref, _char_desc))
    if not char_defs:
        raise RuntimeError("未解析到任何有效人物（请检查 config.json characters 的 ref_image）")

    # ★ 现成套系复用判定前置（全局规范，所有人物图相关门禁共用同一份结论）：
    #   命中复用时角色形象由 views 参考图锁定——不生成四视图、不写穿搭/形制描述。
    #   必须在一切「四视图生图门禁」之前判定，否则复用模式会被生图门禁误拦
    #   （穿搭留空本是复用模式的正确状态，不是缺陷）。
    _CAST_REUSE = cast_reuse_refs(SONG_DIR)

    # ★ 穿搭独立性门禁已移到真正生成四视图的分支（下方 else 分支 gen_char_view 之前）。
    #   穿搭是「生成人物四视图」环节的校验，与本处通用初始化无关；音乐/复用等不生成四视图的
    #   阶段根本不该触及此校验（曾因门禁放此处误拦音乐节点，2026-12-16 修正）。
    # ★ 场景图尺寸与成片尺寸彻底解耦（2026-12-12 用户定）：只认 1920×1080 / 1080×1920。
    #   这里再归一一次，防止 RUN_OVERRIDES 或直接构造的 cfg 绕过 mv_config 的加载期归一。
    LAND_W, LAND_H, _size_fixed = normalize_scene_size(cfg["defaults"])
    if _size_fixed:
        print("[config] ⚠ 项目配置的场景图尺寸非标准画幅，已按方向归一到 %dx%d"
              "（场景图与成片尺寸无关）" % (LAND_W, LAND_H))
    MV_W = cfg["defaults"]["mv_width"]
    MV_H = cfg["defaults"]["mv_height"]
    # ★ 字幕画布 = 实际出片尺寸（不是项目标称尺寸），见 _mv_out_size 注释
    MV_OUT_W, MV_OUT_H = _mv_out_size(MV_W, MV_H)

    # 方向文案按实际尺寸自动判定（竖屏/横屏/正方），写死「横屏」会误导
    def _orient(w, h):
        if h > w:
            return "竖屏"
        if w > h:
            return "横屏"
        return "正方"
    LAND_ORIENT = _orient(LAND_W, LAND_H)
    MV_ORIENT = _orient(MV_W, MV_H)
    print("[config] 尺寸：场景图 %dx%d(%s)，MV %dx%d(%s)" % (
        LAND_W, LAND_H, LAND_ORIENT, MV_W, MV_H, MV_ORIENT))
    print("[config] 歌曲《%s》使用人物：%s (ref=%s)" % (ACTIVE_SONG, "、".join(song_chars), REF))

    # ★ 歌曲.md 现在是「输入源」（创作思路/曲风/穿搭/歌词都从这里读），脚本只读不写。
    lyrics_path_root = fi.path(SONG_DIR, "歌曲.md")
    print("[lyrics] 读取项目歌曲文件 ->", lyrics_path_root)

    LYRICS = spec["lyrics"]
    TRANS = spec.get("lyric_translations") or []
    MAIN_SCRIPT = spec.get("main_script") or ""
    STYLE = spec["style"]
    # ★ 实际喂给音乐模型的提示词：优先用「## 音乐描述」（M3 的结构化 Caption），否则回退「## 曲风」。
    MUSIC_PROMPT = spec.get("music_prompt") or STYLE
    # SCENES 在音乐生成后、按时长计算场景数时赋值（见下方「场景图数量按音乐时长定」）

    results = {}
    started = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    # 1) 音乐（Yue2 按歌词自动决定时长，工作流锁 360s 上限，本管线不传任何时长参数）→ 根目录 音乐.wav
    # ★★ 单一职责铁律（2026-12-16 用户定）★★
    #   音乐**只由 music 节点生成**。任何带 --stage 的下游节点（char_image/prop_image/scene_image/render）
    #   执行到此处时，绝不提交 gen_music、绝不写 _music_ref、绝不覆盖 音乐.wav——
    #   连「复用音乐」「验证音乐」的动作都不做，只从 music 节点已落盘的 歌词时间轴.json 静默读一个时长，
    #   供下面按时间规则算场景数。音乐那份产物归 music 节点全权负责，下游不碰。
    MUSIC_REF_PATH = os.path.join(SONG_DIR, "_music_ref.json")
    _music_wav = os.path.join(SONG_DIR, "音乐.wav")
    # 是否由本阶段负责生成音乐：只有「无 stage 的完整流程」或「--stage music」才生成；
    # 一切显式 --stage 的下游节点都不生成音乐。
    _owns_music = (not STAGE) or (STAGE == "music")
    if not _owns_music:
        # 下游节点：静默读时长（唯一用途=算场景数），不读 music_ref、不碰音乐文件、不打印音乐日志
        music = _music_wav
        aud_rel = None
        _tl = None
        try:
            with open(os.path.join(SONG_DIR, "歌词时间轴.json"), encoding="utf-8") as _f:
                _tl = json.load(_f)
        except Exception:
            _tl = None
        dur = float(_tl.get("duration_sec") or 0) if _tl else 0.0
    elif (PHASE == "render") or ("--reuse-music" in sys.argv):
        # 显式要求复用（完整流程的渲染阶段/手动 --reuse-music）
        _ref = None
        try:
            with open(MUSIC_REF_PATH, encoding="utf-8") as f:
                _ref = json.load(f)
        except Exception:
            _ref = None
        music = _music_wav
        aud_rel = _ref.get("aud_rel") if _ref else None
        dur = audio_duration(music) or (_ref.get("duration") if _ref else 0)
        step("1/6 复用已有音乐（不重新生成，保证时长与分镜剧本一致）")
        print("[music] 复用 %s（服务端相对路径 %s，时长 %.1f s）" % (music, aud_rel, dur or 0))
    else:
        # ★ 音乐模型默认规则（用户定，与分镜模板同步）：
        #   独唱（单人）→ 默认 Yue2；对唱（多人）→ 默认 MiniMax Music 3（M3 才支持可控对唱）。
        #   制作.json 的 music_model 显式指定时优先生效（可覆盖本默认）。
        _explicit_model = spec.get("music_model") or ""
        _music_model = _explicit_model or ("minimax3" if len(song_chars) > 1 else "yue2")
        step("1/6 生成音乐（%s%s）" % (
            _music_model, "" if _explicit_model else "·按%s默认" % ("对唱" if len(song_chars) > 1 else "独唱")))
        music, aud_rel = gen_music(MUSIC_PROMPT, LYRICS, mode="full", model=_music_model,
                                   duration=int(spec.get("music_duration") or 300),
                                   tag=T["music"], subdir="音乐生成", timeout=3600)
        dur = audio_duration(music)
        try:
            with open(MUSIC_REF_PATH, "w", encoding="utf-8") as f:
                json.dump({"aud_rel": aud_rel, "local": music, "duration": dur},
                          f, ensure_ascii=False, indent=2)
        except Exception:
            pass
        archive(music, SONG_DIR, "音乐.wav")  # ★ 归档：音乐 -> 根目录
        results["music"] = music
        results["aud_rel"] = aud_rel
        results["actual_duration"] = dur
        print("[music] 实际时长 ≈ %.1f s" % (dur or 0))

    # ★★★ 场景图数量：时间规则是「下限」，场景素材.md 里实际规划了 N 个场景就按 N 张生成 ★★★
    # 短歌（≤2分钟）→ 每段一张零重复；长歌（>2分钟）→ 至少「一半+1」张。
    # 若 场景素材.md 规划了更多场景（N ≥ 下限），按 N 张出，用户已规划的镜头一个都不压缩。
    # 即 n_total = max(时间规则下限, len(场景素材))。
    SEG_SEC = cfg["defaults"].get("audio_segment_seconds", 10)
    song_dur = dur or 0.0
    # ★ 分段数必须用「MiniMax/H3 精确算法」算，`ceil(时长/10)` 会差 1 段：
    # 传 10s → 节点向下对齐成 226 帧 = 9.41667s，尾段不足阈值并回上一段，段数与服务端一致。
    seg_secs, seg_bounds = h3_segments(song_dur, SEG_SEC)
    seg = len(seg_secs) if seg_secs else max(1, math.ceil(song_dur / SEG_SEC))
    if song_dur <= 120:
        min_scenes = seg  # 短歌：每段一张，零重复
    else:
        min_scenes = seg // 2 + 1  # 长歌：一半加一张，前面场景最多循环一次
    SCENES_SRC = spec["scenes"]
    # ★ 时间规则只是下限，规划了 N 个场景就出 N 张（max 取大，规划镜头一个都不压缩）
    n_total = max(min_scenes, len(SCENES_SRC))
    if "--lock-storyboard" in sys.argv:
        # 任务链已按 场景素材.md 定稿分镜：场景图数量以链上规划为准，
        # 不再按音频时长下限多生成无人使用的场景（多出来会触发场景验收数量不匹配）。
        n_total = len(SCENES_SRC)
    _real = ("%.5fs" % seg_secs[0]) if seg_secs else "?"
    print("[segments] 音乐≈%.2fs → H3精确分段 %d 段（请求%gs，实际每段%s/%d帧@%dfps）" % (
        song_dur, seg, SEG_SEC, _real, h3_align_down(round(SEG_SEC * H3_FPS)), H3_FPS))
    print("[scenes] 下限%d 张（时间规则）→ 取 max(下限, 规划%d) = 生成 %d 张场景图" % (min_scenes, len(SCENES_SRC), n_total))

    # ★★★ 1.4/6 人声分离 + 神经网络去噪（Lyric-First 前置）★★★
    # 音乐出来后、歌词识别之前：先用服务端模型工作流分离出纯净人声 → 下载 →
    # ffmpeg arnndn（RNNoise）去噪 → 拿「去噪人声」去喂 whisper。
    # 任一环节失败（技能未装 / ComfyUI 离线 / 分离报错）则回退用原音乐，不阻断主流程。
    def _vocal_for_align(audio_rel, song_dir):
        """分离+去噪，返回用于 whisper 对齐的本地音频；分离/去噪失败返回 None（调用方回退用原音乐）。"""
        _dn = os.path.join(song_dir, "人声.wav")
        if os.path.isfile(_dn):  # 已跑过就复用（省一次服务端算力）
            print("[vocal] 复用已有去噪人声：%s" % _dn)
            return _dn
        try:
            _sk = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                "..", "fxai-vocal-separate"))
            if _sk not in sys.path:
                sys.path.insert(0, _sk)
            import importlib
            m = importlib.import_module("separate_vocals")
        except Exception as e:
            print("[vocal] 跳过人声分离（未安装 fxai-vocal-separate 技能）：%s" % e)
            return None
        try:
            # 分离出来的原始人声是中间件（_ 开头，收尾清理）；去噪后的就是交付物「人声.wav」
            r = m.separate_vocals(audio_rel, song_dir,
                                  vocal_name="_人声.wav", denoise_name="人声.wav")
        except Exception as e:
            print("[vocal] 人声分离失败，回退用原音乐对齐：%s" % e)
            return None
        p = r.get("denoised") or r.get("vocal")
        if p and os.path.isfile(p):
            print("[vocal] 歌词识别改用：%s" % p)
            return p
        return None

    ALIGN_AUDIO = music
    if lyrics_align._G.get("vocal_separation", True):
        step("1.4/6 人声分离 + 神经网络去噪（为歌词识别准备纯净人声）")
        ALIGN_AUDIO = _vocal_for_align(aud_rel, SONG_DIR) or music
    # ★ 人声纯度门禁：识别必须跑在分离去噪后的纯人声上。
    #   回退原混音时 whisper 会被伴奏带出一堆台标幻觉，整段真歌词被顶掉（2026-12-12 实测）。
    _ALLOW_MIXED = ("--allow-mixed-audio" in sys.argv)
    if (lyrics_align._G.get("vocal_separation", True) and ALIGN_AUDIO == music
            and not _ALLOW_MIXED):
        raise RuntimeError(
            "[字幕门禁] 人声未分离：歌词识别将回退到原混音，准确率不可用。\n"
            "  请先装/修 fxai-vocal-separate（人声分离 → 人声.wav），"
            "确需用混音跑一遍加 --allow-mixed-audio（会在 _字幕核定.json 记明）。")

    def _sync_lyrics_with_items(lyrics_text, items):
        out = [ln for ln in (lyrics_text or "").splitlines()]
        for it in items or []:
            if "repeat" not in str(it.get("_src") or ""):
                continue
            lyric = it.get("lyric") or it.get("text") or ""
            if not lyric or lyric in out:
                continue
            pos = None
            for j in range(int(it.get("index") or 0) - 2, -1, -1):
                if j >= len(items):
                    continue
                prev = items[j].get("lyric") or items[j].get("text") or ""
                if prev and prev in out:
                    pos = out.index(prev) + 1
                    break
            if pos is None:
                out.append(lyric)
            else:
                out.insert(pos, lyric)
        return "\n".join(out)

    # ★★★ 1.5/6 歌词先行对齐（Lyric-First）★★★
    # 音乐一出来就跑 whisper：出真实时间轴 → 与歌词强制对齐 → 判定每个分段「有没有人在唱、
    # 段内第几秒唱到第几秒」→ 前奏/间奏/尾奏只写肢体表演，演唱类描写不写（否则人物跟着音乐张嘴，穿帮）。
    # ★ 字幕全流程只识别这一次：成片阶段直接烧录这里的 字幕.ass，whisper 只识别这一次。
    SUB_ASS = os.path.join(SONG_DIR, "字幕.ass")
    TL_PATH = os.path.join(SONG_DIR, "歌词时间轴.json")
    REGEN_SUB = ("--regen-subtitle" in sys.argv)
    tl = None if REGEN_SUB else load_timeline(TL_PATH)
    if tl and tl.get("segments") and len(tl["segments"]) == seg and os.path.isfile(SUB_ASS):
        seg_info = tl["segments"]
        for _s in seg_info:  # 回读时统一字段名（text → lyric）
            _s["lyrics"] = [dict(x, lyric=x.get("text", "")) for x in _s.get("lyrics", [])]
        lyric_items = tl.get("lyric_lines") or []
        step("1.5/6 复用已有歌词对齐（字幕.ass + 歌词时间轴.json）")
        if TRANS:
            try:
                _bi.verify_ass(SUB_ASS)   # 复用旧字幕也要过双语门
            except RuntimeError:
                step("1.5/6 旧字幕未双显示 → 复用时间轴重建双语字幕（不重跑 whisper）")
                _items = [dict(x, lyric=x.get("text", x.get("lyric", "")))
                          for x in lyric_items]
                write_subtitles(_items, SONG_DIR, out_name="字幕",
                                video_size=(MV_OUT_W, MV_OUT_H),
                                translations=TRANS, main_script=MAIN_SCRIPT)
    else:
        step("1.5/6 歌词精确对齐（whisper 时间轴 → 与歌词强制对齐）")
        # 已有转写就复用，不重跑 whisper（whisper 没变，重跑纯浪费时间）
        _trs0 = os.path.join(SONG_DIR, "_transcript.txt")
        # ★ video_size 传**实际出片尺寸**：ASS 的 PlayResX/Y 必须等于视频真实像素，
        # 按项目标称值（如 768×432）写会被 libass 放大 1.78 倍烧成等效 68 号字。
        lyric_items = run_align(ALIGN_AUDIO, LYRICS, SONG_DIR, out_name="字幕",
                                transcript=_trs0 if os.path.isfile(_trs0) else None,
                                video_size=(MV_OUT_W, MV_OUT_H),
                                translations=TRANS, main_script=MAIN_SCRIPT)
        # ★ 人声判定用「whisper 原始时间刻度」做交集：
        # 不用歌词强制对齐结果（后者会把真唱段当幻觉丢掉，误判成无人声）。
        _trs = os.path.join(SONG_DIR, "_transcript.txt")
        _vsj = os.path.join(SONG_DIR, "_vocal_spans.json")
        _vocal_spans = None
        if os.path.isfile(_vsj):
            try:
                _vocal_spans = [tuple(x) for x in json.load(open(_vsj, encoding="utf-8"))]
            except Exception:
                _vocal_spans = None
        if _vocal_spans is None and os.path.isfile(_trs):
            _raw = parse_transcript(_trs)
            _lyr_lines = [it.get("lyric") or it.get("text") or "" for it in lyric_items]
            _keep, _drop = filter_vocal_segments(_raw, _lyr_lines, duration=song_dur)
            _vocal_spans = [(a, b) for a, b, _ in _keep]
            print("[align] whisper 原始 %d 段 → 人声 %d 段（剔除幻觉 %d：%s）" % (
                len(_raw), len(_keep), len(_drop),
                "、".join("%.0fs %s" % (d[0], d[2][:12]) for d in _drop[:4]) or "-"))
        seg_info = classify_segments(seg_bounds, lyric_items, vocal_spans=_vocal_spans)
        # ★ VAD 交叉验证：纯人声段内能量 vs whisper 人声窗（自动降级伪人声窗段）
        _vw = os.path.join(SONG_DIR, "人声.wav")
        if os.path.isfile(_vw):
            seg_info, _vad_rep = lyrics_align.cross_validate_segments_with_vad(
                seg_info, _vw, auto_fix=True)
            for _l in _vad_rep:
                print("[VAD] " + _l)
            if _vad_rep:
                json.dump({"reports": _vad_rep},
                          open(os.path.join(SONG_DIR, "_vad_xcheck.json"), "w",
                               encoding="utf-8"), ensure_ascii=False, indent=2)
        write_timeline(TL_PATH, ACTIVE_SONG, song_dur, seg_bounds, lyric_items, seg_info)
        if _vocal_spans:  # 存原始人声段，便于排查/复算
            try:
                _tl = json.load(open(TL_PATH, encoding="utf-8"))
                _tl["vocal_spans"] = [list(x) for x in _vocal_spans]
                json.dump(_tl, open(TL_PATH, "w", encoding="utf-8"),
                          ensure_ascii=False, indent=2)
            except Exception:
                pass
    LYRICS = _sync_lyrics_with_items(LYRICS, lyric_items)

    # ★ 字幕核定门禁（场景设计之前）：三道核定 + 人声纯度 + 画布，FAIL 不许进分镜/生图。
    #   调用点只打印报告时 FAIL 也照跑到底，问题要等成片才暴露。
    _ALLOW_SUB_FAIL = ("--allow-sub-fail" in sys.argv)
    try:
        import subtitle_gate as _sg
        _wv = None
        for _f in ("_transcript_s1.md", "_transcript_s2.md", "_transcript_s3.md",
                   "_transcript.md", "_transcript.txt"):
            _p = os.path.join(SONG_DIR, _f)
            if os.path.isfile(_p):
                _wv = lyrics_align.parse_transcript(_p)
                break
        _srep = _sg.evaluate(lyric_items, LYRICS, duration=song_dur,
                             transcript_words=_wv,
                             audio_is_vocal=(ALIGN_AUDIO != music),
                             ass_path=SUB_ASS)
        _sg.dump(_srep, os.path.join(SONG_DIR, "_字幕核定.json"))
        print(_srep["report"])
        _sg.assert_pass(_srep, allow=_ALLOW_SUB_FAIL, where="MV 字幕（场景设计前）")
    except RuntimeError:
        raise
    except Exception as _e:
        print("[warn] 字幕核定执行异常（已跳过）：%s" % _e)

    _v = [s for s in seg_info if s.get("vocal")]
    print("[align] 字幕 %d 句｜分段 %d 段：演唱 %d 段 / 器乐 %d 段" % (
        len(lyric_items), len(seg_info), len(_v), len(seg_info) - len(_v)))
    for s in seg_info:
        print('   [%02d] %6.2f-%6.2f %-8s %s | %s' % (
            s["index"], s["start"], s["end"], s.get("type", ""),
            ("唱 " + "、".join("%.1f-%.1f" % tuple(w) for w in (s.get("vocal_windows") or [])))
            if s.get("vocal") else "无人声",
            ("｜".join(x.get("lyric", "") for x in s.get("lyrics", [])) or "-")))

    # ★ 独立歌词交付档 歌词.md（用户要求：交付清单里单独存一份歌词，后缀 .md）
    #   文本来自歌曲.md 的「## 歌词」，附真实时间轴（来自本次对齐结果），便于交付/查阅。
    try:
        _ly_md = fi.path(SONG_DIR, "歌词.md", writing=True)
        _buf = ["# 《%s》歌词" % ACTIVE_SONG, "",
                "- **时长**：%.2fs" % song_dur,
                "- **说明**：时间轴见 `歌词时间轴.json`，字幕见 `字幕.srt` / `字幕.ass`。",
                "", "## 歌词全文", "", "```", (LYRICS or "").strip(), "```", ""]
        if lyric_items:
            _buf += ["## 时间轴", "", "| # | 起 | 止 | 歌词 |", "|---|----|----|------|"]
            for _i, _it in enumerate(lyric_items, 1):
                _buf.append("| %d | %.2fs | %.2fs | %s |" % (
                    _i, _it.get("start", 0.0), _it.get("end", 0.0),
                    _it.get("lyric") or _it.get("text") or ""))
            _buf.append("")
        with open(_ly_md, "w", encoding="utf-8", newline="\n") as _f:
            _f.write("\n".join(_buf))
        print("[lyrics] 已写出独立歌词档：%s" % _ly_md)
    except Exception as _e:
        print("[warn] 写出 歌词.md 失败（不影响主流程）：%s" % _e)

    # ★★ 音乐节点职责边界（--stage music）★★
    # 音乐节点只负责「音乐 + 逐字对齐」：音乐.wav / 歌词时间轴.json / 字幕.ass / 歌词.md
    # 到这里都齐了，立即退出。分镜剧本、场景素材、出图是下游场景设计节点的职责——
    # 音乐阶段若继续往下跑，既要读场景素材（此时还没产出）又替下游干活，
    # 与场景设计阶段互为前置、形成循环。守住这条边界，链条才能顺序推进。
    if STAGE == "music":
        print("\n[STOP] --stage music：音乐 + 逐字对齐完成（音乐.wav / 歌词时间轴.json / 字幕.ass），"
              "本节点职责完成退出；下一步 总纲规划 → 场景设计。")
        return

    # ★★ 分镜剧本（Lyric-First：第 i 条 ↔ 第 i 个音频分段，一一对应）★★
    # 剧本条数 = 分段数 seg；场景图仍只有 n_total 张，按「引用场景图」循环复用。
    # ★ 创作类文本一律 .md：分镜剧本.md 为唯一创作档，脚本回读解析。
    STORYBOARD_PATH = fi.path(SONG_DIR, "分镜剧本.md", writing=True)
    old_plan = load_storyboard(STORYBOARD_PATH)
    # ★ 续接编排必须是活的（2026-12-12）：剧本条数=分段数时整份复用会把新编排短路，
    #   编排代码成了没人调用的孤岛。故先比一次「实际跨度」：期望 span≥2 而剧本仍是逐段轮换
    #   （run=1）→ 按续接重排，创作按「图跟图、段跟段」原样搬运，一条不丢。
    _span_want = _effective_span(spec, seg, n_total)
    _span_have = relay_span_of(old_plan) if old_plan else 1
    # ★ 任务链锁定：分镜剧本由剧情 MV 任务链的「场景设计 / 逐镜表演门禁」产出后，
    #   出图阶段只读不重建。锁定时即便镜数≠音频分段数，也按链上剧本执行，
    #   避免 produce_song 的内部草稿生成器覆盖已过门禁的创作档。
    if "--lock-storyboard" in sys.argv and old_plan:
        scenes_plan = old_plan
        print("[storyboard] 任务链已锁定分镜剧本（%d 条），produce_song 只读复用、不重建：%s"
              % (len(old_plan), STORYBOARD_PATH), flush=True)
    elif (old_plan and len(old_plan) == seg and PHASE != "music"
            and not (_span_want > 1 and _span_have < 2)):
        scenes_plan = old_plan
        print("[storyboard] 使用已创作的逐段分镜剧本（%d 条 = 分段数，同图连续 %d 段）：%s" % (
            len(scenes_plan), _span_have, STORYBOARD_PATH))
    elif old_plan and len(old_plan) == seg and PHASE != "music":
        _base = build_storyboard(spec, n_total, seg_info, duration=song_dur, n_chars=len(char_defs))
        scenes_plan = rearrange_storyboard(old_plan, n_total, seg_info, _span_want,
                                           n_chars=len(char_defs), base=_base)
        _bak = os.path.join(SONG_DIR, "分镜剧本_逐段轮换_备份.md")
        try:
            shutil.copy2(STORYBOARD_PATH, _bak)
        except Exception:
            pass
        with open(STORYBOARD_PATH, "w", encoding="utf-8") as f:
            f.write(render_storyboard_md(scenes_plan, ACTIVE_SONG, song_dur, seg, SEG_SEC,
                                         seg_secs=seg_secs, n_scenes=n_total,
                                         n_chars=len(char_defs)))
        print("[storyboard] 剧本原为逐段轮换（run=1）→ 按续接重排为「同图连续 %d 段」，"
              "原档备份 %s；img/sdesc 按图搬运，act/cam 按段保留，head 全部重算"
              % (_span_want, os.path.basename(_bak)))
    else:
        # 旧剧本若按「场景数」创作（N 条），其 img/cam/camf/act 直接继承为场景表，创作一点不丢
        overrides = None
        if old_plan and len(old_plan) == n_total:
            overrides = old_plan
            _bak = os.path.join(SONG_DIR, "分镜剧本_按场景%d条_备份.md" % n_total)
            try:
                shutil.copy2(STORYBOARD_PATH, _bak)
            except Exception:
                pass
            print("[storyboard] 旧剧本按场景创作（%d 条）→ 备份为 %s，其内容复用为 %d 张场景图的 img/cam" % (
                n_total, os.path.basename(_bak), n_total))
        elif old_plan:
            print("[warn] 分镜剧本 %d 条 ≠ 分段数 %d → 按分段重建" % (len(old_plan), seg))
        scenes_plan = build_storyboard(spec, n_total, seg_info, duration=song_dur,
                                       scene_overrides=overrides, n_chars=len(char_defs))
        with open(STORYBOARD_PATH, "w", encoding="utf-8") as f:
            f.write(render_storyboard_md(scenes_plan, ACTIVE_SONG, song_dur, seg, SEG_SEC,
                                         seg_secs=seg_secs, n_scenes=n_total,
                                         n_chars=len(char_defs)))  # ★ >1 走【对唱模板】
        print("[storyboard] 已生成逐段分镜剧本草稿（%d 条 = 分段数）：%s" % (
            len(scenes_plan), STORYBOARD_PATH))
        if PHASE == "music":
            print("\n[STOP] 音乐 + 歌词对齐完成。请打开 分镜剧本.md，逐条改写 img / cam / camf / act，")
            print('       （无人声段的 act 必须是不开口的肢体表演）')
            print("""       改完后再运行：python produce_song.py --phase render
""", flush=True)
            return
    SCENES = scenes_plan

    # 复用已生成图：--mv-only / --mv-segment 全复用；任务链分段里 scene_image 复用人物图、render 全复用。
    # ★ scene_image 是「生成场景图」的节点，不能因为要复用人物图就走「全素材复用」分支
    #   （那条分支要求 scene_rels 已齐，会直接 return，导致本节点什么也不生成）。
    #   人物图仍由下面的 cast_reuse 分支按现成套系引用复用。
    _REUSE_CHAR = ("--mv-only" in sys.argv) or (MV_SEGMENT is not None) or STAGE == "render"
    _REUSE_SCENE = ("--mv-only" in sys.argv) or (MV_SEGMENT is not None) or STAGE == "render"
    MV_ONLY = ("--mv-only" in sys.argv) or (MV_SEGMENT is not None) or STAGE == "render"
    # _CAST_REUSE 已在穿搭门禁前统一算出（单一真相源），此处直接复用，不重复判定。

    # 2) 四视图纯人物 → 图片/人物1.png
    if _REUSE_CHAR:
        step("2/6 复用已有人物图（不重新生图；人物图质检是独立节点，图已就位）")
        char_rels, _srels, _ = resolve_existing_assets(SONG_DIR, n_total)
        scene_rels = list(_srels)
        scene_descs = [sc["sdesc"] for sc in SCENES[:n_total]]
        if not char_rels or len(scene_rels) < n_total:
            print("[error] --mv-only 但未找到足够素材（人物 %s / 场景 %d，需要 %d）" % (
                char_rels, len(scene_rels), n_total))
            return
        # ★ 多人物 MV 角色图数量硬门禁：声明几个人就必须有几张角色参考图。
        # 少一张那位角色在渲染时没有参考，会被自由发挥画错形象（《风过长椅》封面坑同型）。
        if len(char_defs) > 1 and len(char_rels) < len(char_defs):
            raise RuntimeError(
                "角色参考图数量不足：歌曲声明 %d 位人物（%s），实际只找到 %d 张角色图（%s）。\n"
                "  缺的那位在渲染时没有参考图，会被模型自由发挥、与正片形象对不上。\n"
                "  补齐 制作.json.assets.char_rels（每人一张，顺序与 characters 一致）后重跑。"
                % (len(char_defs), "、".join(x[0] for x in char_defs),
                   len(char_rels), "、".join(char_rels)))
        print("[assets] 人物 %s ｜场景 %d 张：%s" % (", ".join(char_rels), len(scene_rels),
                                                ", ".join(x.split("/")[-1] for x in scene_rels)))
        results["char_rels"] = char_rels
        char_rel = char_rels[0] if char_rels else None  # 兼容旧字段：lead 人物图
        results["char_rel"] = char_rel
        results["scene_rels"] = scene_rels
    elif _CAST_REUSE is not None:
        # ★ 现成套系纯引用：人物图复用全局配置登记的 views/*.png，不生成四视图、
        #   不在项目本地落任何新文件（避免服务端重复垃圾）。规则在 fxai-common/cast_reuse.py。
        #   场景图不受影响，仍由后续 scene_image 环节按需生成。
        _reuse = _CAST_REUSE
        step("2/6 现成套系人物图纯引用复用（%d 个角色，不生成四视图、不落本地文件）" % len(_reuse))
        char_rels = [ref for _name, ref in _reuse]
        for _i, (_name, _ref) in enumerate(_reuse, 1):
            print("[char] 人物%d %s = 复用现成套系 %s（纯引用）" % (_i, _name, _ref), flush=True)
        results["char_rels"] = char_rels
        char_rel = char_rels[0] if char_rels else None  # 兼容旧字段：lead 人物图
        results["char_rel"] = char_rel
        project_assets.save(SONG_DIR, "char_rels", char_rels)
    else:
        # ★ 穿搭独立性门禁（2026-12-13 串图事故固化）：只在这里——真正要从头生成四视图之前——校验。
        #   多角色各自的当歌穿搭须相互独立（不得合写段/带身份标签/混入他人名字/完全相同），
        #   否则 H3 会把一个人物的参考图复制成多个来「凑」重复动作。命中现成套系复用的分支
        #   不生成四视图，无需穿搭，故不经过本门禁；音乐/道具/场景等阶段也走不到这里。
        _bad_outfit = audit_char_outfit_independence(char_defs)
        if _bad_outfit:
            raise RuntimeError(
                "多角色四视图穿搭独立性门禁未通过，已停止提交生图：\n  - %s\n"
                "  修复：在项目 制作.json 的 char_outfits 里为每个角色分别写一套穿搭（发型+服装+配饰），"
                "各角色之间须互不相同、不得共用一段，且描述里不得出现「男主：/女主：」标签或他人名字。"
                % "\n  - ".join(_bad_outfit))
        step("2/6 四视图纯人物（%d 个角色）" % len(char_defs))  # → 图片/人物1.png … 人物N.png
        # ★ 服务端落盘目录一律语义化、不带序号：目录 song_charview，角色序号写在文件名上
        # （节点 fxai_filename_index → num，启用文件名覆盖=True，num=0/1 → 000.png/001.png），
        # 与场景图 song_ref_scene + num=i-1 同一套范式。本地归档再按 人物1.png / 人物2.png 编号。
        char_rels = []
        for _idx, (_cn, _cc, _ref, _desc) in enumerate(char_defs, 1):
            _char, _rel = gen_char_view(_desc, ref=_ref, views=4,
                                        tag="%s_%d" % (T["char"], _idx),
                                        subdir="song_charview", num=_idx - 1)
            archive(_char, IMG_DIR, "人物%d.png" % _idx)  # ★ 归档：四视图 -> 图片/人物N.png
            # 参考图 = 四视图原图（`char_rel` 即 Ref2VA 的 <Subject 1>）；不做任何裁剪/覆盖。
            char_rels.append(_rel)
            print("[char] 人物%d 参考图 = 四视图原图（%s）" % (_idx, _rel), flush=True)
        results["char_rels"] = char_rels
        char_rel = char_rels[0] if char_rels else None  # 兼容旧字段：lead 人物图
        results["char_rel"] = char_rel

    if STAGE == "char_image":
        print("\n[STOP] --stage char_image：人物图已落盘（图片/人物N.png），本节点职责完成退出；"
              "下一步 scene_image。", flush=True)
        return

    # 3) 纯场景图（数量按时长标准算，循环到 n_total）→ 图片/场景1.png … 场景N.png
    # ★★★ 3/6 前置：道具规划必须先于生图（2026-12-12）——
    #   ① 贯穿多场景的道具要单独出参考图；② 只本场景用的道具要拼进该场景 img 一起画，
    #   规划放在生图之后就永远拼不进去，故提前到这里。
    PROPS = plan_props(SCENES, spec, SONG_DIR)
    spec = dict(spec)
    spec["prop"] = PROPS
    _PROPS_REF = [p for p in PROPS if p.get("mode") == "ref"]
    _embed_by_scene = {}
    for p in PROPS:
        if p.get("mode") == "embed" and p.get("scene_ref"):
            _embed_by_scene.setdefault(int(p["scene_ref"]), []).append(p["desc"])
    # ★ 场景清单必须在生图前落盘（2026-12-12）：清单是 img 提示词的依据，放到生图之后，
    #   清单约束不到出图、只能事后追认，因果是倒的。
    if "--lock-storyboard" in sys.argv and os.path.isfile(os.path.join(SONG_DIR, "场景清单.md")):
        print("[场景清单] 任务链锁定：复用已核定的 场景清单.md，不自动覆盖", flush=True)
        _n_inv = len(SCENES)
    else:
        _n_inv = build_scene_inventory(SCENES, SONG_DIR, _embed_by_scene)
        print("[场景清单] %d 张场景图的元素/方位/可交互意象已登记（生图前）→ 场景清单.md" % _n_inv)
    # ★ 生图前先做「场景设计期验收」（2026-12-12 固化）：比例/视角冲突/落脚面/时段跳变，
    #   不过直接拦——否则错图进了 MV 阶段才发现人物悬空、透视打架，返工成本高一个量级。
    _df, _dw, _ = scene_audit.run(SONG_DIR, design=True, generated=False)
    if _df:
        raise RuntimeError("场景设计期验收不通过（%d 项，详见 场景验收表.md）：\n  - %s\n"
                           "请先修 场景素材.md 的 img/act 或 制作.json 的 size（场景图必须 %dx%d）"
                           % (len(_df), "\n  - ".join(_df[:8]), LAND_W, LAND_H))
    step("3/6 %s纯场景图 %dx%d (%d 张)" % (LAND_ORIENT, LAND_W, LAND_H, n_total))
    if _REUSE_SCENE:
        print('       复用已有 %d 张场景图，跳过生图（场景图质检是独立节点，图已就位）' % len(scene_rels))
    else:
        scene_rels, scene_descs, scene_prompts = [], [], []
        # 防呆：场景图提示词里写死的构图方向（横屏宽幅/竖屏构图）必须与本次生图尺寸一致，
        # 否则会出现「竖屏尺寸 + 横屏构图描述」的自相矛盾，画面会被裁切变形。
        _wrong = ("横屏" if LAND_ORIENT == "竖屏" else "竖屏")
        # ★ 场景续接编排后，同一张图贯穿多段、img 真值只在「首次引用段」上。
        #   生图按「每张场景图首次出现的分镜」取 img，保证 n_total 张各不相同、不重复生成。
        _first_seg = {}
        for _i, _sc in enumerate(SCENES, 1):
            _r = int(_sc.get("scene_ref", 1)) - 1  # 场景图索引（0起）
            if _r not in _first_seg and not str(_sc.get("img", "")).startswith("复用场景"):
                _first_seg[_r] = _sc
        # ★ 复用前判尺寸（2026-12-12）：旧图不是标准画幅就强制重出、同名覆盖。
        #   `--regen-images` 则是整批无条件重出——「覆盖」有明确入口，不靠人手删文件。
        _regen_all = ("--regen-images" in sys.argv)
        _stale = stale_scene_images(IMG_DIR, n_total, LAND_W, LAND_H)
        if _regen_all:
            print("       --regen-images：%d 张场景图整批重出，同名覆盖旧图" % n_total)
        elif _stale:
            print("       %d 张旧图不是标准画幅 %dx%d → 强制重出并同名覆盖：%s"
                  % (len(_stale), LAND_W, LAND_H,
                     "，".join("场景%s(%s)" % (k, v) for k, v in sorted(_stale.items())[:6])))
        for i in range(1, n_total + 1):
            sc = _first_seg.get(i - 1)
            if sc is None:  # 兜底：该图没被任何段首引用（异常），取场景表对应段
                sc = next((s for s in SCENES if int(s.get("scene_ref", 1)) - 1 == i - 1), SCENES[min(i - 1, len(SCENES) - 1)])
            if _wrong in sc.get("img", ""):
                print("[warn] 场景%d 提示词含「%s」但与本次%s尺寸 %dx%d 不符，请改提示词" % (
                    i, _wrong, LAND_ORIENT, LAND_W, LAND_H), flush=True)
            # ★ embed 道具（只本场景用）拼进本场景提示词，随场景图一起画——不作为额外参考图。
            _img_p = sc["img"]
            _emb = _embed_by_scene.get(i, [])
            if _emb:
                _img_p = _img_p.rstrip("。. ") + "。画面中还有：" + "；".join(_emb) + "。"
                print("       场景%d 内嵌道具：%s" % (i, "、".join(_emb)))
            # num=i-1：第 i 张场景图固定写死为 <序号>.png，重跑同名覆盖，目录里永远只有 n_total 张
            _force = bool(_regen_all or (i in _stale))
            src, rel = gen_scene_image(_img_p, role=None, w=LAND_W, h=LAND_H,
                                       tag=T["scene"] % i,
                                       subdir="song_ref_scene", num=i - 1,
                                       force=_force)
            archive(src, IMG_DIR, "场景%s.png" % cn(i))  # ★ 归档：场景图 -> 图片/场景N.png
            scene_rels.append(rel)
            scene_descs.append(sc["sdesc"])
            scene_prompts.append((i, sc.get("name", ""), _img_p, sc.get("sdesc", "")))
        results["scene_rels"] = scene_rels

        # ★ 场景提示词落盘
        # 记录每张场景图「实际送入 ComfyUI」的提示词（= sc["img"]），multiref 下为「无主角场景·群演可入」；
        # 有歌词的演唱段已含「画面环境呼应此段歌词意境」，器乐/无词段为「主题自由发挥」。
        _sp_path = fi.path(SONG_DIR, "场景提示词.md", writing=True)
        with open(_sp_path, "w", encoding="utf-8") as f:
            f.write("# 场景提示词 · %s\n\n" % ACTIVE_SONG)
            f.write("> 每张场景图生图时**实际送入 ComfyUI** 的提示词（共 %d 张，与 `图片/场景1~%d.png` 一一对应）。\n" % (len(scene_prompts), len(scene_prompts)))
            f.write("> multiref 模式：场景图为「无主角场景图」，主角由参考图在 MV 阶段注入；群演 / NPC / 其他角色 / 路人 / 生活气息元素按剧情需要允许。\n")
            f.write("> 有歌词的演唱段已追加「画面环境呼应此段歌词意境」，器乐/无词段按主题自由发挥。\n\n")
            for _i, (_n, _name, _img, _sdesc) in enumerate(scene_prompts, 1):
                _tag = "（歌词呼应）" if "画面环境呼应" in _img else "（主题自由）"
                f.write("## 场景%d · %s %s\n\n" % (_i, _name, _tag))
                if _sdesc:
                    f.write("环境概述：%s\n\n" % _sdesc)
                f.write("**生图提示词：**\n\n> %s\n\n" % _img)
        print("[场景提示词] 已落盘：%s（%d 张）" % (_sp_path, len(scene_prompts)))

    # ★ 生图后场景验收（2026-12-12 固化）：尺寸比例、规格齐全、相邻场景衔接耦合。
    #   客观项不过直接拦（图尺寸错=人物与地面错位，无落脚面=必悬浮）；
    #   "未看图核对"只警告——程序看不了图，核对结论写在规格 image_audit，渲染前用严格模式复核。
    _gf, _gw, _gspecs = scene_audit.run(SONG_DIR, design=False, generated=True)
    if _gf:
        raise RuntimeError("场景生成后验收不通过（%d 项，详见 场景验收表.md）：\n  - %s"
                           % (len(_gf), "\n  - ".join(_gf[:8])))
    _unverified = [s for s in _gspecs
                   if not ((s.get("image_audit") or {}).get("verified_at"))]
    if _unverified:
        print("[场景验收] ⚠ %d 张场景图尚未视觉核对（image_audit 未填）——"
              "渲染前必须逐张看图补 true/false，清单见 场景验收表.md" % len(_unverified))

    # ★ 道具参考图：只对「贯穿多场景」的道具（mode=ref）单独生成纯白静物图，登记 制作.json.assets.prop_rels，
    #   供 multiref 作为额外参考图按段传入。embed 的道具已随场景图画进场景图，此处不出图。
    _prop_pairs = resolve_prop_rels(SONG_DIR, _PROPS_REF)
    prop_rels = [r for r, _ in _prop_pairs if r]
    results["prop_rels"] = prop_rels
    if prop_rels:
        print("[assets] 道具参考图 %d 张（贯穿多场景，单独生成）：%s" % (
            len(prop_rels), ", ".join(x.split("/")[-1] for x in prop_rels)))
    if any(p.get("mode") == "embed" for p in PROPS):
        print("[assets] 另有 %d 件道具已内嵌进场景图（只单场景用，不单独出图）：%s"
              % (len([p for p in PROPS if p.get("mode") == "embed"]),
                 "、".join(p["name"] for p in PROPS if p.get("mode") == "embed")))

    if STAGE == "scene_image":
        print("\n[STOP] --stage scene_image：场景图 + 道具已落盘（图片/场景N.png），本节点职责完成退出；"
              "下一步 scene_qc（scene_audit 验收）。", flush=True)
        return

    # ★★★ 3.5/6 设计前置（固化 acting + previz，提交提示词之前必做）★★★
    #   表演设计卡(强度2-3/具象动作) + 镜号表(同场景衔接对/运镜动机) 落盘，
    #   逐段表情注入 _PR.face_by_seg 供 build_segment_prompt 消费——资料落纸也落程序，程序真读。
    # ★ 提交提示词前的最后一道关（2026-12-12）：看图三项未核对就拦。
    #   生成后验收用非严格模式（程序看不了图，只警告），到这里必须严格——没看过成图不得进提示词。
    _sf, _sw, _ = scene_audit.run(SONG_DIR, design=False, generated=True,
                                  require_verified=True, sheet=False)
    if _sf:
        raise RuntimeError("提交提示词前复核不通过（%d 项）：\n  - %s\n"
                           "看图补 assets/场景规格/<NNN>.json 的 image_audit 后重跑"
                           % (len(_sf), "\n  - ".join(_sf[:8])))
    _face_by_seg = build_design_preflight(SCENES, spec, SONG_DIR)
    _PR = dict(_PR)  # 不写回制作.json，仅本次运行内存生效
    _PR["face_by_seg"] = _face_by_seg
    # ★ 承接句以剧本为准（2026-12-12）：程序按编排生成 `- head:`，这里覆盖手写 head_by_seg，
    #   让「续接段接上镜末拍」与真实 scene_ref 序列同源；剧本缺 head 的段才回退手写。
    _hb = dict((_PR.get("head_by_seg") or {}))
    _hb_sb = 0
    for _sc in SCENES:
        _h = str(_sc.get("head") or "").strip()
        if _h:
            _hb[str(_sc.get("index") or 1)] = _h
            _hb_sb += 1
    if _hb:
        _PR["head_by_seg"] = _hb
    if _hb_sb:
        print("[承接句] %d/%d 段用剧本生成的首帧句（%d 段回退手写）"
              % (_hb_sb, len(SCENES), len(SCENES) - _hb_sb))

    # 4) 逐段一套 Ref2VA 六段式运镜提示词（★ 按该段有没有人声分流：演唱段 vs 器乐段）
    step("4/6 逐段构建 Ref2VA 运镜提示词（%d 段）" % len(SCENES))
    # 多人物：每人穿搭描述列表（与图片列表顺序一致：人物1~K + 场景）。单人物时为 [OUTFIT_DESC]。
    char_descs_all = [d for (_, _, _, d) in char_defs]
    # ★ 对唱：角色名 → Subject 序号（第 1 个角色=1、第 2 个=2…）。
    #   把 分镜剧本.md 的 `- sing: 男主(0.00-4.50) 女主(4.50-9.42)` 转成 `2(0.00-4.50) 1(4.50-9.42)`。
    _name2subj = {}
    for _i2, (_cn2, _cc2, _ref2, _d2) in enumerate(char_defs, 1):
        _name2subj[_cn2] = _i2

    def _norm_sing(_s):
        _s = (_s or "").strip()
        for _nm, _sj in _name2subj.items():
            _s = _s.replace(_nm, str(_sj))
        return _s

    ref2va = []
    _seg_meta = []  # ★ 门禁用：段的 vocal / vocal_windows（校验 full_sing 一致性，规范 §3.7）
    # ★ 道具按段精确传递（2026-12-12）：道具是独立生成的静物参考图，只在该段 act 真用到时
    #   才放进该段参考图列表 + 该段提示词 Subject 定义，其余段不带——防模型看到本段用不到的道具。
    _prop_rel_by_name = {}
    for _pp, (_r, _d) in zip(_PROPS_REF, _prop_pairs):
        if _r and _pp.get("name"):
            _prop_rel_by_name[str(_pp.get("name"))] = _r
    _prop_rels_by_seg = []
    for _i, sc in enumerate(SCENES):
        _nxt = SCENES[_i + 1] if (_i + 1) < len(SCENES) else None
        _act_s = str(sc.get("act") or "")
        # 只按「独立参考图」道具筛段：embed 道具已在场景图里，勿重复引用
        _props_here = [p for p in _PROPS_REF if p.get("name") and str(p.get("name")) in _act_s]
        _pdesc_here = [p.get("desc", "") for p in _props_here]
        _prop_rels_by_seg.append([_prop_rel_by_name[str(p.get("name"))]
                                  for p in _props_here
                                  if str(p.get("name")) in _prop_rel_by_name])
        _seg = {
            "index": sc.get("index", _i + 1),
            "len": sc.get("len") or round(sc.get("end", 0) - sc.get("start", 0), 2),
            "type": sc.get("type", ""),
            "vocal": sc.get("vocal", True),
            "vocal_windows": sc.get("vocal_windows") or [],
            "sing": _norm_sing(sc.get("sing")),  # ★ 演唱者（角色名→Subject 序号）
            "lyrics": [],
            "sing_lyrics": sc.get("lyric") or "",  # ★ 该段真实唱词（full_sing 官方 <d> 写法用）
        }
        _nseg = None
        if _nxt is not None:
            _nseg = {"vocal": _nxt.get("vocal", True)}
        _hit = int(sc.get("index", _i + 1)) in RULE_SEGMENTS
        _seg_meta.append({"index": _seg["index"], "vocal": _seg["vocal"],
                          "vocal_windows": _seg["vocal_windows"],
                          "sing": _seg["sing"]})
        # ★ face_by_seg（acting 表演卡）对所有段全局生效，独立于 RULE_SEGMENTS 的特殊表演规则；
        #   其余 prompt_rules 仍只给命中段用，防特殊规则误伤普通段。
        _seg_rules = (dict(_PR) if _hit else {})
        _seg_rules["face_by_seg"] = _PR.get("face_by_seg") or {}
        # ★ story_mode 全局生效（不受 RULE_SEGMENTS 限制）：所有段都走剧情表演路径
        if _PR.get("story_mode"):
            _seg_rules["story_mode"] = True
        ref2va.append(build_segment_prompt(char_descs_all, sc["sdesc"], sc["cam"], sc["camf"],
                                           sc["act"], _seg, next_seg=_nseg, prop_descs=_pdesc_here,
                                           inst_beats=INST_BEATS,
                                           prompt_rules=_seg_rules))
    # ★ 提交前门禁：不过直接抛错，不进入 5/6。传配置与段元数据以校验规范 §3.4.1/§3.6/§3.7
    audit_ref2va_prompts(ref2va, prompt_rules=_PR, seg_meta=_seg_meta)
    # ★ 续接连续性硬门禁（用户 2026-12-12：续接段动作链必须跨镜延续、衔接度严格查）
    _cont = audit_mv_continuity(SCENES, spec, face_by_seg=_face_by_seg)
    if _cont:
        raise RuntimeError("续接连续性门禁未过（%d 处）：\n  - %s\n请修 分镜剧本.md 的承接句/动作链后重跑。"
                           % (len(_cont), "\n  - ".join(_cont[:12])))
    with open(fi.path(SONG_DIR, "运镜提示词.md", writing=True), "w", encoding="utf-8") as f:
        f.write("# 运镜提示词 · %s\n\n" % ACTIVE_SONG)
        f.write("> 每个音频分段一套 H3 Ref2VA 六段式提示词（行数 = 分段数，一一对应）。\n")
        f.write("> 无人声段（前奏/间奏/尾奏）已强制「不演唱、不开口、双唇闭合」，改为肢体表演。\n")
        f.write("> 六段各有独立代码块，与短剧 `六段式提示词.md` 同款；"
                "提交给 ComfyUI 的 `lines_data` 仍是下面的原始真值。\n\n")
        for i, (sc, p) in enumerate(zip(SCENES, ref2va), 1):
            f.write("## 分镜 %d：%s（%.1fs - %.1fs）｜%s（%s）\n\n" % (
                i, sc.get("name", ""), sc.get("start", 0), sc.get("end", 0),
                sc.get("type", ""), "有人声" if sc.get("vocal") else "无人声"))
            if sc.get("lyric"):
                f.write("歌词意象：%s\n\n" % sc["lyric"])
            f.write(render_ref2va_md(p) + "\n")

    # 5) 多参考完整 MV（分辨率 = MV_W×MV_H）
    # ★ seg_prompts：行数 = 分段数，第 i 个音频分段精确命中第 i 条提示词（不再循环复用同一条）
    step("5/6 多参考完整 MV（%s %dx%d + 逐段运镜提示词 %d 条）" % (
        MV_ORIENT, MV_W, MV_H, len(ref2va)))
    mv, mv_rel = gen_mv("multiref", aud_rel,
                        char_rel=results.get("char_rels") or [char_rel], scene_ref=scene_rels,
                        char_descs=char_descs_all, scene_desc=scene_descs,
                        seg_prompts=ref2va,
                        prompt_out=os.path.join(SONG_DIR, "MV提交提示词.json"),
                        size=(MV_W, MV_H),
                        tag=T["mv"], timeout=21600,
                        start_index=MV_SEGMENT, end_index=MV_SEGMENT,
                        prop_rel=prop_rels,
                        # ★ 续接固化：逐段场景引用 = 分镜 scene_ref(1起→0起)，与编排同源；
                        #   relay_run_limit = span+1 → 一张图最多贯穿 span 段、第 span+1 段强制断。
                        scene_indices=[int(sc.get("scene_ref", 1)) - 1 for sc in SCENES],
                        relay_run_limit=_effective_span(spec, len(SCENES), len(scene_rels)) + 1,
                        prop_rels_by_seg=_prop_rels_by_seg)
    results["mv"] = mv

    # ★★ 分辨率唯一口径（2026-12-12 用户定，程序写死）：
    #   视频一旦落盘，立刻实测宽高，**用它覆盖下游一切**（文件名后缀 / 合并片名 /
    #   字幕画布 / 报告 / 封面尺寸）。配置里的 mv_width/mv_height 只是方向提示，
    #   模型按最大边长或固定档出片，只有 ffprobe 说得准。探测失败抛错停线，不回退。
    MV_OUT_W, MV_OUT_H = _probe_out_size(mv, (MV_OUT_W, MV_OUT_H))
    print("[mv] 实测出片分辨率：%dx%d（配置标称 %dx%d 仅作方向参考）"
          % (MV_OUT_W, MV_OUT_H, MV_W, MV_H))
    # ★★ 交付比例（2026-12-12 用户定）：**默认不动视频尺寸**，封面派生成片实测尺寸去贴。
    #   只有平台硬卡比例时才显式 --deliver-ratio 16:9 / 9:16（保留底部裁切）。
    _D_RATIO = _opts.get("--deliver-ratio")
    if _D_RATIO in (None, True, ""):
        _D_RATIO = None
    _dw, _dh = _deliver_size(MV_OUT_W, MV_OUT_H, _D_RATIO)
    if (_dw, _dh) != (MV_OUT_W, MV_OUT_H):
        mv = _crop_to_deliver(mv, _dw, _dh)
        MV_OUT_W, MV_OUT_H = _dw, _dh

    # 6) 烧字幕 → 根目录 成片_{W}x{H}.mp4
    # ★★ 字幕只识别一次：直接用 1.5 步生成的 字幕.ass 烧录，
    # whisper 只跑一次（音乐没变，时间戳必然一致）。
    # 只有人工检查发现字幕偏移/错字时，才加 --regen-subtitle 重跑识别并重合成。
    # ★ 命名铁律：成片带分辨率后缀（成片_{W}x{H}.mp4），字幕不带后缀（跨尺寸复用）。
    # ★ --mv-segment 模式：只重渲了单段，mv 是该段裸片（时间从 0 起），全曲字幕跳过不烧
    # （烧了时间错位）。直接存为 成片_段N_{W}x{H}.mp4，由用户按 SKILL #14 归位流程拼回整曲。
    if MV_SEGMENT is not None:
        _res_tag = "%dx%d" % (MV_OUT_W, MV_OUT_H)
        _seg_name = "成片_段%d_%s" % (MV_SEGMENT, _res_tag)
        _seg_mp4 = os.path.join(SONG_DIR, "%s.mp4" % _seg_name)
        try:
            shutil.copy2(mv, _seg_mp4)
        except Exception as _e:
            print("[warn] 复制单段成片失败，源文件留于：%s（%s）" % (mv, _e))
            _seg_mp4 = mv
        print("[mv-segment] 已重渲第 %d 段（0 起索引）-> %s" % (MV_SEGMENT, _seg_mp4))
        print("[mv-segment] 归位：用 ffmpeg 按分段边界替换 成片_%s.mp4 对应时段，再对整曲烧 字幕.ass" % _res_tag)
        results["mv_segment"] = _seg_mp4
        return
    # ★ 保留干净原片为母版 母版_<W>x<H>.mp4：日后只重烧字幕时直接复用，无需重渲 MV。
    # （清理中间件 _SONG_KEEP_PREFIX 已含「母版_」前缀，此文件会被保留；但前提是先生成它。）
    _merge_path = os.path.join(SONG_DIR, "母版_%dx%d.mp4" % (MV_OUT_W, MV_OUT_H))
    try:
        shutil.copy2(mv, _merge_path)
        print("[mv] 已保留干净原片（母版）：%s" % _merge_path)
    except Exception as _e:
        print("[warn] 保留原片失败（不影响成片）：%s" % _e)

    step("6/6 烧字幕（复用已生成的 字幕.ass）")
    _res_tag = "%dx%d" % (MV_OUT_W, MV_OUT_H)
    _mv_name = "成片_%s" % _res_tag
    _out_mp4 = os.path.join(SONG_DIR, "%s.mp4" % _mv_name)
    if not os.path.isfile(SUB_ASS):
        raise RuntimeError("缺少字幕文件 %s：请先跑 --phase music（或加 --regen-subtitle）生成歌词对齐" % SUB_ASS)
    # ★ 复用旧字幕也要过画布门禁：表头分辨率与成片不符就按实测重写（PlayRes/字号/下边距）
    reheader_ass_to_video(SUB_ASS, mv)
    # ★ 烧录这一步自带 AI 显式角标（右下角品牌文案）+ 隐式 AIGC 元数据，与成片同一次编码落地
    burn_subtitle(SUB_ASS, mv, _out_mp4, project=ACTIVE_SONG)
    # ★ 烧完再验一次画布：成片真实分辨率必须等于 ASS PlayRes、字号必须等于固定档
    try:
        import subtitle_gate as _sg2
        _crep = _sg2.evaluate(lyric_items, LYRICS, duration=song_dur,
                              ass_path=SUB_ASS, video_path=_out_mp4)
        _sg2.dump(_crep, os.path.join(SONG_DIR, "_字幕核定.json"))
        _sg2.assert_pass(_crep, allow=("--allow-sub-fail" in sys.argv), where="烧录后画布")
    except RuntimeError:
        raise
    except Exception as _e:
        print("[warn] 烧录后画布核定异常（已跳过）：%s" % _e)
    print("[subtitle] 已烧录：%s（字幕来源 字幕.ass）" % _out_mp4)
    results["mv_sub"] = _out_mp4
    results["ass"] = SUB_ASS
    results["srt"] = os.path.join(SONG_DIR, "字幕.srt")

    # 整理成品 meta（根目录）
    step("整理成品 -> " + SONG_DIR)
    meta = {
        "song": ACTIVE_SONG,
        "style": STYLE,
        "lyrics_file": os.path.relpath(lyrics_path_root, WORKSPACE),
        "lyrics": LYRICS,
        "mode": "full",
        "actual_duration_sec": dur,
        "orientation": "%s (%s)" % (
            "portrait" if MV_H > MV_W else ("landscape" if MV_W > MV_H else "square"), MV_ORIENT),
        "video_resolution": "%dx%d (多参考 925 节点)" % (MV_OUT_W, MV_OUT_H),
        "image_resolution": "%dx%d (%s)" % (LAND_W, LAND_H, LAND_ORIENT),
        "mv_mode": "multiref (Ref2VA 全参考 + 原音频)",
        "characters": song_chars,
        "storyboard": "分镜剧本.md",
        "scenes": [{"index": sc.get("index", i), "name": sc.get("name", ""),
                    "start": sc.get("start", 0), "end": sc.get("end", 0),
                    "lyric": sc.get("lyric", "")}
                   for i, sc in enumerate(SCENES, 1)],
        "subtitle": "标准 ASS 字幕（whisper 强制对齐，音乐阶段生成一次，成片直接烧录）",
        "lyrics_align": {
            "timeline": "歌词时间轴.json",
            "segments": len(SCENES),
            "vocal_segments": len([s for s in SCENES if s.get("vocal")]),
            "instrumental_segments": len([s for s in SCENES if not s.get("vocal")]),
            "note": "是否演唱由该分段内是否命中字幕决定；器乐段提示词强制不写演唱/口型",
        },
        "outputs": {
            "歌曲": "歌曲.md",
            "音乐": "音乐.wav",
            "人声": "人声.wav",
            # 只留两个视频成品：母版（干净原片）+ 成片（带封面+字幕，一步成型覆盖无封面中间片）。
            "母版": "母版_%dx%d.mp4" % (MV_OUT_W, MV_OUT_H),
            "成片": "成片_%dx%d.mp4" % (MV_OUT_W, MV_OUT_H),
            # 封面固定两种（不同平台按需取用：横版/竖版/两者都要）：
            #   横版封面 = 视频实测尺寸、上传封面与视频首帧同一张；命名带分辨率后缀。
            #   竖版封面 = 3:5 平台发布专用（fxai-poster 的 vert_3x5 固定规格 720×1200）。
            "封面": "封面_%dx%d.png" % (MV_OUT_W, MV_OUT_H),
            "竖版封面": "封面_720x1200.png",
            "字幕": ["字幕.ass", "字幕.srt"],
            "图片": ["人物%d.png" % (i + 1) for i in range(len(char_defs))] + ["场景%s.png" % cn(i) for i in range(1, len(SCENES) + 1)],
            "运镜提示词": "运镜提示词.md",
            "歌词": "歌词.md",
            "歌词时间轴": "歌词时间轴.json",
        },
    }
    with open(os.path.join(SONG_DIR, "meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)

    print("\n========== 全部完成 ==========", flush=True)
    print("歌曲目录：" + SONG_DIR, flush=True)
    print("歌词文件：" + lyrics_path_root, flush=True)
    print("实际时长 ≈ %.1f s" % (dur or 0), flush=True)

    # 生成完成后清理中间件/临时件：只保留约定交付物（SKILL.md「产出物归档与清理」约定）
    _rem, _kept = cleanup_song_tmp(SONG_DIR)
    if _rem:
        print("已清理临时件(%d)：%s" % (len(_rem), "、".join(_rem)), flush=True)
    else:
        print("无需清理（目录已是纯交付物）", flush=True)


def run_pipeline(project, song, phase="render", stage=""):
    """演唱式 MV 任务链函数库入口：供独立节点脚本 import 调用，不再以本文件为主入口。

    - project: 项目根目录（cwd 会切到这里）
    - song: 歌名
    - phase: music / render / auto
    - stage: 可选 music/char_image/prop_image/scene_image（单节点职责）
    返回 main() 的退出语义（正常返回即成功，异常向上抛）。
    """
    _cwd = os.getcwd()
    _argv = sys.argv[:]
    try:
        os.chdir(project)
        sys.argv = [sys.argv[0], "--song=%s" % song, "--phase=%s" % phase]
        if stage:
            sys.argv.append("--stage=%s" % stage)
        return main()
    finally:
        sys.argv = _argv
        os.chdir(_cwd)


if __name__ == "__main__":
    main()
