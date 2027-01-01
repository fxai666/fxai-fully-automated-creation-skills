#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""剧情 MV 场景设计任务节点（出音乐之后执行）。

两种模式：
  默认 / --plan  读 歌词时间轴.json（真实分段与歌词），生成 场景编排表.md 事实底稿：
                 逐段列出段号 / 时间 / 段落类型 / 演唱窗 / 歌词，供创作层按叙事定场景。
                 剧情 MV 走短剧管线、音乐只是背景音乐、画面演剧情不对口型：
                 场景由叙事决定（时间轴+歌词+叙述方式），不由音乐分段数决定；
                 先定场景，再由场景取分镜，每镜时长按叙事动态分配（≤10s 硬上限）。
  --check        校验 分镜剧本.md 的场景编排合法性（场景设计任务的完成门禁）：
                 看图门禁：场景清单写实标定（元素/方位/可交互，无占位）、每镜引用场景有清单条目与场景图、
                           act/cam/head 物件须见于该场景清单、与清单保持一致；
                 续接链连贯=状态延续律（总公理，下一镜第0帧=上镜末帧）：
                         推论①承接守恒——同场景相邻续接镜 relay=true 且 head 逐字承接上一镜末拍；
                         推论②入场唯一——同一主体在同一续接链内只入场一次，二次跨界位移
                                 （进/出院门·进/出屋·回到本场景）即「又走一遍」重演，门禁拦；
                 歌词覆盖：每句歌词须完整落在唯一镜窗内，该镜「歌词意象」须含归到本镜的歌词行；
                 歌词意境对位：歌词专属意象锚点须与画面场景同类；
                 需求对位验收：总纲「需求对位验收」表逐镜核对时间窗 / 歌词时间轴主意境 /
                                规划场景 / 需求目标 / 验收判据，验证分镜仍守前期规划的一对一关系；
                 分镜时间轴连续、逐镜时长按引擎网格对齐(H3:17k+5@24fps)、合计≤音乐时长、每镜≤10s / 每段有引用场景图 /
                 连续同场景≤span / 续接段有承接句 / 每个场景首次出现有非空 img /
                 节奏多拍（导演层）：act 用「；」分 2~4 拍（≥7s 至少 3 拍），每拍一个表演节拍、
                 每拍不同内容、用动态词、每拍有可拍动作、拍密度快慢对比≥1.5 倍；
                 镜头怎么切、景别/运镜/光影/切镜连贯由摄影指导门禁 story_cinematography_gate.py
                 按 fxai-ai-legion/scripts/load_fxai-ai-legion_spec.py 02 审，镜头切法与景别归摄影指导门禁；
                 冲突与关系：按 制作.json story_genre 的类型强度档验收（不搞一刀切）。
                 分镜数、镜时长均由叙事决定，与音乐分段数无关；按戏分配。
                 退出码 0=通过，1=编排违规，2=项目错误。

创意编排（哪几段合成一场戏、场景 img 描述、表演 act）由创作层按编排表填写；
本脚本固化可程序判定的部分：事实底稿与编排规则。

创作层写场景素材.md 时，每张场景图须在 img 里写清人物落脚面（地面/路面/地板等），
相邻场景换时段须写转场桥接，供引擎 scene_audit 在生成后验收通过；这两项在出图前
由创作层保证，程序判定归 fxai-singing-mv/scene_audit.py。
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

# === 场景跨度真源：与短剧共用 fxai-common/relay_plan.RELAY_RUN_LIMIT（不写死）===
def _relay_limit():
    import os as _os, sys as _sys, importlib.util as _u
    d = _os.path.dirname(_os.path.abspath(__file__))
    for _ in range(6):
        c = _os.path.join(d, "fxai-common", "relay_plan.py")
        if _os.path.isfile(c):
            if c not in _sys.modules.values():
                s = _u.spec_from_file_location("relay_plan", c)
                m = _u.module_from_spec(s); s.loader.exec_module(m)
                return int(m.RELAY_RUN_LIMIT)
        d = _os.path.dirname(d)
    return 4
# === /场景跨度真源 ===


# === 影视规范加载器：公共库正文内置程序，经加载器取用 ===
def _film_load():
    import os as _os
    d = _os.path.dirname(_os.path.abspath(__file__))
    for _ in range(6):
        c = _os.path.join(d, "fxai-standard", "scripts", "load_film_spec.py")
        if _os.path.isfile(c):
            s = _fi_util.spec_from_file_location("load_film_spec", c)
            m = _fi_util.module_from_spec(s); s.loader.exec_module(m)
            return m
        d = _os.path.dirname(d)
    raise RuntimeError("未找到 load_film_spec.py")
film = _film_load()

# === 剧情 MV 自有规范加载器：自有册正文内置程序，经加载器取用 ===
def _story_spec_load():
    import os as _os
    p = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "load_story_spec.py")
    s = _fi_util.spec_from_file_location("load_story_spec", p)
    m = _fi_util.module_from_spec(s); s.loader.exec_module(m)
    return m
story_spec = _story_spec_load()
# === /剧情 MV 自有规范加载器 ===


def _bp_load():
    import os as _os
    p = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "story_blueprint_gate.py")
    s = _fi_util.spec_from_file_location("story_blueprint_gate", p)
    m = _fi_util.module_from_spec(s); s.loader.exec_module(m)
    return m
bp = _bp_load()


def _ed_load():
    """引擎时长规则（程序即规范）：分镜逐镜 17k+5 对齐 + 全片不超音频的唯一算法真相源。"""
    import os as _os
    p = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "engine_duration.py")
    s = _fi_util.spec_from_file_location("engine_duration", p)
    m = _fi_util.module_from_spec(s); s.loader.exec_module(m)
    return m
ed = _ed_load()


def _video_engine(project):
    """从全局配置快照读视频引擎（需求阶段已锁定，见 needs.VideoFlow.video_engine）；缺省回落注册表首项。"""
    try:
        p = fi.path(project, "全局配置快照.json")
        if os.path.isfile(p):
            return str((_read_json(p).get("video_engine") or "")).strip()
    except Exception:
        pass
    names = list(ed.SUPPORTED_ENGINES.keys())
    return names[0] if names else "MiniMax H3"

import sys
import re
import json
import argparse

CN = "零一二三四五六七八九十"

MAX_BEATS = 4
STATIC_WORDS = ("一动不动", "坐着不动", "站着不动", "并肩走", "并排走", "静坐", "保持不动")
SHOT_SIZES = ("大特写", "中近景", "中全景", "大远景", "特写", "近景", "中景", "全景", "远景")
RHYTHM_MIN_RATIO = 1.5
MIN_DURATION_RATIO = 1.3    # 镜时长最长/最短低于此值即视为平均分段（短剧管线按戏分配镜长）
MIN_SHOT_SIZES = 3
# 冲突设计（scripts/load_fxai-story-mv_spec.py 07 §七·五）：对抗/肢体动作与爆发级动作词表
CONFLICT_WORDS = ("挡", "拦", "抓", "拽", "扯", "拉", "推", "抢", "夺", "甩", "挣", "摔", "砸",
                  "拍", "扑", "追", "跑", "冲", "踢", "掀", "撞", "攥", "扣住", "按住",
                  "扶住", "抵住", "退开", "蹭", "压住", "扭")
BURST_WORDS = ("甩开", "挣脱", "抢过", "夺过", "推开", "撞开", "摔门", "拍在", "拍门",
               "踢开", "踹", "掀翻", "砸", "扑上", "追出", "追到", "跑出", "冲出", "跌坐", "瘫坐")
# 克制爆发：情绪顶点但不掉价、不拉扯、不撒泼——苦情/温情题材的爆发用它满足，不逼出扑抓甩拽
BURST_DIGNIFIED = ("相拥", "额头抵", "闭上眼", "闭了闭眼", "肩膀塌", "肩膀垮", "眼泪掉", "泪落",
                   "手停在半空", "久久没有", "久久不动", "深吸一口气", "手轻轻覆", "把门带上", "把门轻轻带上")
CAM_MOVE_WORDS = ("推", "拉", "摇", "移", "跟", "升", "降", "固定", "环绕", "手持", "变焦", "甩")
# 确定性描述（公共库 16 §4.6）：场景图/分镜里人物物件写死有或无，模棱两可词按「有」执行会多出人
VAGUE_WORDS = ("可有", "可以有", "可加", "可选", "可放置", "视情况", "酌情",
               "例如", "比如", "或许", "可能", "适当添加", "点缀几个")
# 每拍内容判据：拍里须有看得见的身体动作（字表）；相邻拍文字与动作各有不同
BEAT_VERBS = set("摸碰捏搓松低弯抬伸抓拽推拉走站坐转回看望盯举放贴垂笑哭抖退跨提握拍扑追跑冲滑靠抵扣攥捧覆拢拂迎避侧仰俯蹲跪倒躺扔摔递接拿取关开合敲扶拦挡甩抢夺挣砸掀踢撞扯压扭揉擦抹掖摆拖")
# 冲突强度按内容类型（制作.json story_genre）定档，不搞一刀切
GENRE_RULES = {
    "sad_love": {"label": "苦情/分手", "conflict": 1, "burst": 1, "gap": 5, "intimacy": 1},
    "warm": {"label": "温情/治愈", "conflict": 0, "burst": 0, "gap": 99, "intimacy": 2},
    "comedy": {"label": "喜剧/轻喜", "conflict": 0, "burst": 0, "gap": 99, "intimacy": 1},
    "action": {"label": "动作/热血", "conflict": 5, "burst": 2, "gap": 2, "intimacy": 0},
    "suspense": {"label": "悬疑/惊悚", "conflict": 2, "burst": 1, "gap": 4, "intimacy": 0},
    "inspire": {"label": "励志/成长", "conflict": 1, "burst": 1, "gap": 5, "intimacy": 1},
    "general": {"label": "通用", "conflict": 0, "burst": 0, "gap": 99, "intimacy": 0},
}


def _beats(act):
    return [b.strip() for b in re.split(r"[；;]", act or "") if b.strip()]


def _shot_size(cam):
    for s in SHOT_SIZES:
        if s in (cam or ""):
            return s
    return ""


def _split_segs(s):
    return [x.strip() for x in re.split(r"[｜|]", s or "") if x.strip()]


def load_genre(project):
    p = os.path.join(project, "制作.json")
    g = "general"
    if os.path.isfile(p):
        try:
            g = str((_read_json(p) or {}).get("story_genre") or "general").strip() or "general"
        except Exception:
            g = "general"
    if g not in GENRE_RULES:
        g = "general"
    return g, GENRE_RULES[g]


def _cn(n):
    n = int(n)
    return CN[n] if 0 <= n < len(CN) else str(n)


def _read_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _read_text(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def load_seg_info(project):
    p = os.path.join(project, "歌词时间轴.json")
    if not os.path.isfile(p):
        raise RuntimeError("缺少 歌词时间轴.json（须先跑 --phase music）：%s" % p)
    d = _read_json(p)
    segs = d.get("segments") or []
    if not segs:
        raise RuntimeError("歌词时间轴.json 无 segments")
    return d, segs


def duration_tolerance(project):
    """全片合计与音频的允许偏差（秒）：1.0s（引擎网格向上对齐后多镜累积的零头在此内放行）。"""
    p = os.path.join(project, "制作.json")
    if os.path.isfile(p):
        try:
            return float((_read_json(p).get("render") or {}).get("duration_tolerance", 1.0))
        except (ValueError, TypeError):
            pass
    return 1.0


MAX_SHOT_SECONDS = 10.0        # H3 单段硬上限；一段歌词意境须拆成多个 ≤10s 分镜

# 分镜设计规范：程序入口固定先读，读完才允许出编排表 / 跑门禁（缺文件即报错退出）。
# 公共库（镜头/表演语言）与剧情 MV 自有册正文均已内置程序，统一经加载器取用，无 md 手册。
SKILL_ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
FILM_SPEC_KEYS = (("镜头设计语言（公共库）", "16"), ("电影表演语言（公共库）", "17"))
STORY_SPEC_KEYS = (
    ("镜头节奏与多节拍设计", "07"),
    ("总纲与规划线", "08"),
    ("故事线转分镜", "02"),
    ("剧情表演提示词规范", "03"),
)

# 看图门禁：场景清单占位词 / 场景物件词表 / 缺失矛盾词
SCENE_LIST_PLACEHOLDERS = ("方位未标定", "云海与天光", "待标定", "待补", "TODO")
SCENE_OBJECTS = ("沙发", "茶几", "合影", "照片", "水杯", "茶杯", "杯口", "热气", "落地灯", "台灯",
                 "挂钟", "电视柜", "电视", "落地窗", "纱帘", "靠垫", "衣帽钩", "外套", "袖口",
                 "拖鞋", "鞋柜", "壁灯", "门把手", "门板", "门框", "门槛", "门缝", "行李箱",
                 "箱把", "箱轮", "走廊", "木地板", "扶手椅", "盆栽", "挂画", "窗", "墙根",
                 # 庭院 / 棋局实景物件（场景清单写实词表，门禁按清单对位）
                 "石桌", "石凳", "矮石凳", "棋子", "棋盘", "棋罐", "棋格", "青砖", "老槐树",
                 "影子", "树影", "长桌", "沙盘", "玻璃门", "百叶窗", "灯管", "文件", "账本",
                 "木桌", "独椅", "雨痕", "玻璃", "水面", "石阶", "远山", "棋亭")
ABSENCE_WORDS = ("空着", "不见了", "空落")
# 带人脸的物件（合影/照片/相框/画像/海报/封面/手机屏/电视画面/镜子）：镜头里只有两条合规写法 ——
# ①「照片上是 <Subject N> 与 <Subject M> …」（镜头里由 H3 动态生成，参考图随之传入）；② 不露脸（背面/朝下扣着/虚化/边角）
PHOTO_WORDS = ("合影", "照片", "相框", "画像", "海报", "封面", "手机屏", "手机屏幕", "电视画面", "镜子")
PHOTO_NOFACE = ("背面", "朝下", "扣着", "扣在", "倒扣", "反扣", "虚化", "边角", "不露脸", "侧放")
LIGHT_WORDS = ("光", "灯", "阳", "晨", "暗", "亮", "影", "灯火")
# 人物互动与关系库（16 册 §五·五）：亲密 / 温情互动词表（双人同框才算）
INTIMATE_WORDS = ("迎上", "相视", "对视", "拢", "抚", "拭", "擦", "别到耳后", "覆住", "握住", "牵",
                  "十指", "拥抱", "抱住", "抱紧", "搂", "依偎", "靠肩", "靠在他", "靠在她", "额头抵",
                  "抵额", "贴", "蹭", "吻", "亲", "拍背", "搭肩", "拂", "握手", "扶住", "搀", "拍肩")
MIN_INTIMATE_SHOTS = 1

# 歌词意境 ↔ 场景画面对位（合理性/逻辑性门禁）
# 知情 16 册 §4.5：歌词抄进「歌词意象」≠ 画面演对。专属意象锚点只属于某类场景，
# 若该镜画面场景明显是另一类，即意境错位。键=歌词专属意象词，值=该意象所属场景类别。
# 判据只收"强专属"词（只在某一类场景合理出现），泛用词（炊烟/暖光/笑/日头）排除在外。
LYRIC_SCENE_ANCHORS = {
    "灶火": "灶台", "添柴": "灶台", "柴火": "灶台", "粥锅": "灶台", "薄粥": "灶台", "灶台": "灶台",
    "溪水": "溪边", "溪边": "溪边", "溪岸": "溪边",
    "牵牛": "田垄", "春泥": "田垄", "木犁": "田垄", "扶犁": "田垄", "犁开": "田垄",
    "土壤": "田垄", "田埂": "田垄", "新翻": "田垄",
    "织机": "织布", "织梭": "织布", "织布": "织布", "布匹": "织布", "梭穿梭": "织布",
    "油灯": "灯下", "灯火": "灯下", "灯下": "灯下", "灯芯": "灯下",
    # 注意：「麦香/收成」不收——它们可在溪边归家/堂屋叙述里出现，非田野专属，收进去会误伤。
    "麦浪": "田野", "麦田": "田野", "麦穗": "田野",
}
# 场景类别判定词：从场景清单 title + 环境元素 + 每镜 sdesc 判定该镜画面属于哪类场景。
# 每个类别给"出场即锁定"的强物件词；命中即认定画面属该类。
SCENE_CATEGORY_SIGNALS = {
    "灶台": ("灶台", "粥锅", "土灶", "添柴", "柴火", "薄粥"),
    "溪边": ("溪水", "溪边", "溪岸", "溪石"),
    "田垄": ("木犁", "犁", "田垄", "田埂", "春泥", "新翻泥土", "扶犁"),
    "织布": ("织机", "织梭", "木梭", "织布", "丝线", "布面"),
    "田野": ("麦浪", "麦田", "麦穗", "田野", "麦香", "收成"),
    "灯下": ("油灯", "灯下", "灯火", "灯芯", "灯焰"),
}


def print_specs():
    """程序入口固定读规范：公共库与自有册均从程序加载，读完再设计/校验。"""
    """程序入口固定读规范：公共库与自有册均从程序加载，读完再进入设计/校验。"""
    print("=" * 68)
    print("[分镜设计规范] 入口先读规范（每次执行固定从程序加载，读完再设计/校验）")
    for title, key in FILM_SPEC_KEYS:
        print("\n" + "-" * 68)
        print("【规范·%s】(程序内置·键%s·指纹%s)" % (title, key, film.fingerprint(key)))
        print("-" * 68)
        print(film.get(key).rstrip())
    for title, key in STORY_SPEC_KEYS:
        print("\n" + "-" * 68)
        print("【规范·%s】(程序内置·键%s·指纹%s)" % (title, key, story_spec.fingerprint(key)))
        print("-" * 68)
        print(story_spec.get(key).rstrip())
    print("=" * 68 + "\n")


def _load_scene_list(project):
    """读 场景清单.md：返回 ({场景号: {title, raw, elements, layout, interactive}}, 原文)。缺文件返回 (None, "")。"""
    p = fi.path(project, "场景清单.md")
    if not os.path.isfile(p):
        return None, ""
    text = _read_text(p)
    scenes = {}
    blocks = re.split(r"(?m)^###\s+", text)[1:]
    for b in blocks:
        first = b.splitlines()[0].strip() if b.splitlines() else ""
        m = re.match(r"场景\s*(\d+)\s*[·:：]?\s*(.*)", first)
        if not m:
            continue
        n = int(m.group(1))

        def _field(key):
            mm = re.search(r"(?m)^-\s*%s[^：:]*[：:]\s*(.*)$" % key, b)
            return mm.group(1).strip() if mm else ""

        scenes[n] = {
            "title": m.group(2).strip(),
            "raw": b,
            "elements": _field("环境元素"),
            "layout": _field("空间方位"),
            "light": _field("光影"),
            "interactive": _field("可交互"),
            "looked": _field("看图核对"),
        }
    return scenes, text


def _scene_images(project):
    d = os.path.join(project, "图片")
    out = {}
    if os.path.isdir(d):
        for fn in sorted(os.listdir(d)):
            m = re.match(r"场景(\d+)\.png$", fn, re.I)
            if m:
                out[int(m.group(1))] = os.path.join(d, fn)
    return out


def print_scene_brief(project):
    """看图门禁：入口先读场景事实（场景信息清单 + 场景素材 + 场景图清单），读完才设计/校验镜头。"""
    scenes, text = _load_scene_list(project)
    imgs = _scene_images(project)
    print("=" * 68)
    print("[看图门禁] 入口先读场景事实（先看图 / 场景信息清单，再设计镜头）")
    if scenes:
        print("\n" + "-" * 68)
        print("【场景信息清单】%s" % fi.path(project, "场景清单.md"))
        print("-" * 68)
        print(text.rstrip())
    else:
        print("  （尚无 场景清单.md——场景图生成后须看图补清单，再重跑 --check 复核）")
    sp = fi.path(project, "场景素材.md")
    if os.path.isfile(sp):
        print("\n" + "-" * 68)
        print("【场景素材】%s" % sp)
        print("-" * 68)
        print(_read_text(sp).rstrip())
    print("\n" + "-" * 68)
    print("【场景图】图片/场景N.png")
    print("-" * 68)
    if imgs:
        for n in sorted(imgs):
            print("  场景%d.png  %d KB" % (n, os.path.getsize(imgs[n]) // 1024))
    else:
        print("  （尚无场景图）")
    print("=" * 68 + "\n")


def scene_span(project):
    limit = _relay_limit()
    p = os.path.join(project, "制作.json")
    span = limit
    if os.path.isfile(p):
        try:
            spec = _read_json(p)
            span = int((spec.get("scene_span") or limit))
        except (ValueError, TypeError):
            span = limit
    return max(1, min(span, limit))


def _seg_group(sg):
    t = (sg.get("type") or "").strip()
    # 相邻同段落类型归为建议同场景组；跨大段（Verse/Chorus/桥段/尾声）提示换景
    return t or "器乐"


def cmd_plan(project):
    d, segs = load_seg_info(project)
    span = scene_span(project)
    engine = ed.normalize_engine(_video_engine(project)) or list(ed.SUPPORTED_ENGINES)[0]
    total = float(d.get("duration_sec") or 0)
    _ecfg = ed.SUPPORTED_ENGINES[engine]
    _maxf = min(int(total * _ecfg["fps"]), int(_ecfg["max_seconds"] * _ecfg["fps"]))
    legal = ed.grid_frames(engine, _maxf)     # 只列单镜上限以内的合法档，引导创作层写合规镜长
    legal_secs = [round(f / float(_ecfg["fps"]), 2) for f in legal]
    lines = [
        "# 场景编排底稿 · 剧情 MV（按时间轴与歌词，供叙事定场景）",
        "",
        "- 歌曲时长：%.2f s" % total,
        "- 时间轴分段：%d 段（这是事实素材，不是分镜数）" % len(segs),
        "- 场景跨度上限：连续同场景 ≤ %d 段（真源 relay_plan.RELAY_RUN_LIMIT）" % span,
        "- 视频生成引擎：%s（分镜逐镜时长必须按该引擎网格对齐）" % engine,
        "- 合法单镜时长（秒，两位小数，与服务端边界同口径）：%s" % "、".join("%.2f" % x for x in legal_secs),
        "",
        "## 叙事编排规则（剧情 MV = 短剧管线，音乐只是背景音乐、不对口型）",
        "",
        "1. 先按「时间轴 + 歌词 + 叙述方式」确定场景：哪几段歌词讲同一场戏合并成一个场景，",
        "   换时间/地点/事件才另起场景。场景数量由叙事决定，与音乐分段数无关。",
        "2. 场景定好后，同场景的 N 个分镜要【先整场一致性设计，再拆分到各镜】：",
        "   先把这一场戏当成一条连续戏整体设计——排出完整动作链（起→保持→收）、人物/道具/空间支点、",
        "   情绪与视线的递进；再在动作完成处下切点，把这条连续戏分配到 N 个分镜。",
        "   每一镜都不是独立开场：渲染时上一镜的末帧就是下一镜的第 0 帧（relay 续接），",
        "   所以切点两侧的画面状态必须接续——续接镜从上一镜末态往下演，复用同一批人物/道具/空间支点。",
        "   同场景相邻镜登记同一个 `引用场景图` 并写 `relay` 承接句，构成续接链；",
        "   `--check` 按「状态延续律」（承接守恒 + 入场唯一）验收这条链的连贯性。",
        "3. 每镜时长按叙事动态分配（≤%.0fs 硬上限），可长可短、故意不均分；" % MAX_SHOT_SECONDS,
        "   按戏分配镜长、按动作生命周期切分——演唱对口型时代的平均分段做法本管线已废弃。",
        "4. 【逐镜对齐·硬规则】每个分镜的时长必须取上面列出的合法网格秒（换算帧=17k+5），",
        "   起止秒首尾相接；镜长取网格值（9.00s 这类非网格值引擎会向上补齐，与标称不符）。",
        "5. 【总长·硬规则】所有分镜时长之和控制在歌曲总时长 `%.2fs` 以内；" % total,
        "   按叙事选合法档位自由组合凑到 ≤ 该值，尾差由后期补；只用合法档位保持视频与音频等长。",
        "   注意：上面列的是两位小数档位，合计按这些两位值逐项相加核算，用 9.41667 这类",
        "   未取整精确值会高估总长——逐镜取整后每镜多约 0.003s，多镜累计会超出音频时长。",
        "",
        "## 逐段事实（歌词与时间的客观素材，供你判断场景边界）",
        "",
        "| 段 | 起-止(s) | 类型 | 演唱 | 歌词 |",
        "|---|---|---|---|---|",
    ]
    for i, sg in enumerate(segs, 1):
        lyrics = " / ".join(
            (x.get("lyric") or x.get("text") or "")
            for x in (sg.get("lyrics") or [])
        ) or "（无唱词）"
        lyric_cell = lyrics.replace("|", "｜")
        lines.append("| %d | %.2f-%.2f | %s | %s | %s |" % (
            i, sg.get("start", 0), sg.get("end", 0),
            _seg_group(sg), "是" if sg.get("vocal") else "否", lyric_cell[:120]))
    lines += [
        "",
        "## 场景规划（由创作层按叙事填写，程序只验不自造）",
        "",
        "- 场景数：由叙事决定（填你定的数量）",
        "- 每个场景：场景名 / 覆盖的歌词段或时间区间 / 为什么是同一场戏",
        "- 每个场景取几镜、每镜几秒：按动作生命周期定，不按音乐分段数均分",
        "",
    ]
    out = fi.path(project, "场景编排表.md")
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    print("[场景设计] 已生成叙事底稿：%s（%d 段事实素材）" % (out, len(segs)))
    return 0


def cmd_skeleton(project):
    """按 歌词时间轴.json + 场景组.json 生成唯一分镜骨架（程序即规则，禁止手写分镜）。

    场景组.json 是创作层消化创意供料后给出的意境分组（场景名 + 覆盖歌词行号），
    创意方案包/派单卡仅作供料；镜数、镜长、逐镜时间窗一律由 engine_duration.plan_scene
    按 lyric_lines 真实发声窗求得，产出 分镜骨架.json 与 分镜骨架.md。
    """
    d, _ = load_seg_info(project)
    lines = d.get("lyric_lines") or []
    gpath = os.path.join(project, "assets", "场景组.json")
    if not os.path.isfile(gpath):
        gpath = os.path.join(project, "场景组.json")
    if not os.path.isfile(gpath):
        raise RuntimeError("缺 场景组.json（创作层按歌词时间轴消化创意供料后填写意境分组）")
    g = _read_json(gpath)
    groups = g.get("scene_groups") if isinstance(g, dict) else g
    span = int(g.get("span", scene_span(project))) if isinstance(g, dict) else scene_span(project)
    engine = ed.normalize_engine(_video_engine(project)) or list(ed.SUPPORTED_ENGINES)[0]
    shots, info = ed.plan_scene(engine, groups, lines, float(d.get("duration_sec") or 0), span=span)
    out_j = os.path.join(project, "分镜骨架.json")
    with open(out_j, "w", encoding="utf-8", newline="\n") as f:
        json.dump({"info": info, "shots": shots}, f, ensure_ascii=False, indent=2)
    md = ["# 分镜骨架 · 歌词时间轴驱动（engine_duration.plan_scene 唯一生成）", "",
          "- 算法：%s（歌词单元间隙 %.1fs；%s 网格 %s）" % (
              info["algorithm"], info["lyric_unit_gap"], engine, info["grid"]),
          "- 场景 %d / 镜 %d / 合计 %.5fs（音频 %.2fs，偏差 %.5fs）" % (
              info["scenes"], info["shots"], sum(s["duration"] for s in shots),
              info["audio_seconds"], info["deviation_sec"]),
          "- 同场景连续镜数上限：%d；每句歌词完整归入唯一镜窗，禁止手写覆盖" % span,
          "", "| 镜 | 场景 | 时间窗(s) | 时长(s) | 帧 | 歌词行 |",
          "|---|---|---|---|---|---|"]
    for i, s in enumerate(shots, 1):
        md.append("| %d | %s | %.2f-%.2f | %.2f | %d | %s |" % (
            i, s["scene"], s["start"], s["end"], s["duration"], s["frames"],
            "、".join(map(str, s["lyric_ids"])) or "空镜"))
    out_m = fi.path(project, "分镜骨架.md")
    with open(out_m, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(md) + "\n")
    print("[场景设计] 已生成歌词窗口骨架：%s（%d 镜 / %d 场景 / %.2fs）"
          % (out_j, info["shots"], info["scenes"], sum(s["duration"] for s in shots)))
    return 0


def _parse_storyboard(project):
    p = fi.path(project, "分镜剧本.md")
    if not os.path.isfile(p):
        raise RuntimeError("缺少 分镜剧本.md")
    text = _read_text(p)
    blocks = re.split(r"(?m)^##\s+", text)[1:]
    shots = []
    for b in blocks:
        head_line = b.splitlines()[0].strip() if b.splitlines() else ""
        ref_m = re.search(r"(?m)^引用场景图[：:]\s*(\d+)", b)
        img_m = re.search(r"(?m)^-\s*img[：:]\s*(.+)$", b)
        sdesc_m = re.search(r"(?m)^-\s*sdesc[：:]\s*(.+)$", b)
        act_m = re.search(r"(?m)^-\s*act[：:]\s*(.+)$", b)
        cam_m = re.search(r"(?m)^-\s*cam[：:]\s*(.+)$", b)
        head_s = re.search(r"(?m)^-\s*head[：:]\s*(.+)$", b)
        camf_m = re.search(r"(?m)^-\s*camf[：:]\s*(.+)$", b)
        lyric_m = re.search(r"(?m)^歌词意象[：:]\s*(.+)$", b)
        relay_m = re.search(r"(?m)^-\s*relay[：:]\s*(\w+)", b)
        grp_m = re.search(r"(?m)^-\s*scene_group[：:]\s*(\d+)", b)
        tm = re.search(r"（\s*([\d.]+)\s*s\s*[-~]\s*([\d.]+)\s*s\s*）", head_line)
        shots.append({
            "title": head_line,
            "start": float(tm.group(1)) if tm else None,
            "end": float(tm.group(2)) if tm else None,
            "group": int(grp_m.group(1)) if grp_m else None,
            "ref": int(ref_m.group(1)) if ref_m else None,
            "img": (img_m.group(1).strip() if img_m else ""),
            "sdesc": (sdesc_m.group(1).strip() if sdesc_m else ""),
            "act": (act_m.group(1).strip() if act_m else ""),
            "cam": (cam_m.group(1).strip() if cam_m else ""),
            "head": (head_s.group(1).strip() if head_s else ""),
            "camf": (camf_m.group(1).strip() if camf_m else ""),
            "lyric": (lyric_m.group(1).strip() if lyric_m else ""),
            "relay": bool(relay_m and relay_m.group(1).lower() in ("true", "1", "yes", "是")),
        })
    return shots


def _strip_subj(s):
    s = re.sub(r"<Subject\s*\d+>", "", s or "")
    return re.sub(r"[^\u4e00-\u9fff]", "", s)


def _gram_overlap(a, b, n=4):
    A, B = _strip_subj(a), _strip_subj(b)
    if not A or not B:
        return False
    if len(A) < n or len(B) < n:
        return A in B or B in A
    return any(A[i:i + n] in B for i in range(0, len(A) - n + 1))


# ============================================================================
# 续接链连贯性 = 状态延续律（一条公理，统摄全部「上下镜头逻辑/连贯一致」要求）
# ----------------------------------------------------------------------------
# 总公理：续接链是一次「状态传递」——第 i+1 镜是第 i 镜的直接延续。
#   渲染层把 relay flag 写在接缝前一段，令「下一镜第 0 帧 = 上一镜末帧」（视频首帧续接）。
#   故续接镜的画面起点已经是「上镜结束那张图」的状态：人在哪、手里拿着什么、朝向、姿态。
#   一切描述都从这张末态图往后写，复用同一批人物 / 道具 / 空间支点——这就是上下镜
#   逻辑一致、连贯一致的物理依据，也是本技能包从一开始就有的续接要求。
#
#   注意两股信息同时在场：静态场景参考图（images 里的 场景N.png）仍是【初始态】，
#   而 relay 首帧是【上镜末态】。首拍若退回「重新入场」动作，H3 会被初始态场景图带偏，
#   照初始帧把入场动作重演一遍 → 成片出现「已经走出去了、又从屋里走一遍」。
#
# 由总公理推出两条硬判据（同源，不是两条独立规则）：
#   推论①【承接守恒】：head 逐字承接上镜末拍（head 描述的就是首帧画面）——见续接链循环。
#   推论②【入场唯一】：同一主体在链内只发生一次跨界位移。
#       公式：∀ 主体 p，在一条续接链内，CROSS(p) 出现次数 ≤ 1
#       CROSS(p) = 主体 p 的首拍含「跨界位移谓词」（进/出/跨/回到/来到…）
#       跨界位移谓词是语言学封闭类（空间边界穿越动词），是公式的运算符常量，
#       不是可无限增长的白名单——任何题材的新动作都归「跨界 / 场内」二选一。
#       场内动作（走到椅边坐下、拿起蒲扇、望向菜园）不算跨界，照常发生、不拦。
# ============================================================================
# 跨界位移谓词：封闭的空间边界穿越动词类（进/出/跨/归位），公式常量。
_CROSS_MOVE = re.compile(
    r"走出|走出院|走出屋|走出房|出门|进门|进屋|进院|进房|"
    r"跨进|跨过|踏入|迈步跨|推开.{0,4}门|推开.{0,4}院|"
    r"回到|返回|来到|进入|走进|走入院|走入屋")
_SUBJ_RE = re.compile(r"<Subject\s*(\d+)>")


def _first_beat_action(act):
    """首拍动作锚点：第一个含 <Subject N> 的逗号分句 → (主体号, 去标记动作文本)。

    剥掉「脸上带着笑」这类情绪前缀，只留带主体的动作句——锚点是动作，不是表情。
    """
    first = _beats(act)
    first = first[0] if first else ""
    for seg in re.split(r"[，,]", first):
        if "<Subject" in seg:
            m = _SUBJ_RE.search(seg)
            body = _SUBJ_RE.sub("", seg).strip()
            return (m.group(1) if m else ""), body
    return "", first


def _entry_uniqueness(shots):
    """入场唯一性：同主体在同一续接链内二次跨界位移 = 重演。返回错误说明列表。

    链划分：relay=false 或链首镜 = 新链起点；同一链 = 相邻 relay=true 且同场景组。
    """
    errs, seen = [], {}
    chain = 0
    for i, s in enumerate(shots):
        if i == 0 or not s.get("relay"):
            chain += 1
            seen = {}
        cg = s.get("group") if s.get("group") is not None else s.get("ref")
        subj, body = _first_beat_action(s.get("act") or "")
        if not subj or not body or not _CROSS_MOVE.search(body):
            continue
        key = (chain, cg, subj)
        if key in seen:
            prev_no, prev_body = seen[key]
            errs.append(
                "镜%d 首拍「%s」重演跨界位移：主体 <Subject %s> 在本续接链镜%d 已入场（「%s」），"
                "同一主体在一条续接链内只入场一次；续接镜从在场态往下演，保持连贯的空间状态"
                % (s.get("no", i + 1), body[:26], subj, prev_no, prev_body[:22]))
        else:
            seen[key] = (s.get("no", i + 1), body)
    return errs


def _norm_lyric(s):
    return re.sub(r"[\s、，,。.！!？?/／|｜·…—\-]", "", s or "")


CHECK_ITEMS = (
    ("需求对位验收（时间刻度场景 / 歌词主意境 / 前期目标一一对应）", ("需求对位", "规划场景", "需求目标", "验收判据", "时间刻度")),
    ("总纲（意图线 / 意象链 / 道具承载 / 场景规划 / 镜段规划 环环相扣）",
     ("总纲", "意图线", "意象链", "承载", "场景规划", "镜段规划", "带人脸")),
    ("场景编排（引用场景图 / 首现 img / 同场景跨度）", ("引用场景图", "首次出现", "跨度")),
    ("续接链（同场景多镜 head 逐字承接上镜末拍）", ("续接", "承接", "relay")),
    ("歌词意境对位（歌词专属意象锚点须与画面场景同类）", ("意境错位", "歌词意境")),
    ("确定性描述（画面人物物件写死有或无，无模棱两可词）", ("确定性", "模棱两可", "可有", "写死")),
    ("歌词覆盖（每句歌词完整归唯一镜且全在「歌词意象」；来源为歌词窗口 DP 骨架）", ("歌词",)),
    ("冲突与关系（按内容类型定档：对抗 / 爆发 / 断档上限 / 关系互动）", ("对抗", "爆发", "冲突", "亲密", "温情", "关系", "互动")),
    ("节奏多拍（导演层：每拍不同内容 / 用动态词 / 快慢对比；镜头视觉归摄影指导门禁）", ("拍", "静态词", "拍密度", "重复", "动作")),
    ("时间轴（首尾相接 / 合计=音乐 / 单镜≤10s）", ("时间窗", "时间轴", "时长", "合计", "起点", "上限")),
    ("看图（已看图 / 清单标定 / 物件照清单 / 光影照清单 / 每镜落到实景 / 带人照片写清是谁）",
     ("清单", "场景图", "物件", "矛盾", "看图", "光影", "camf", "act 未落到", "带人脸")),
)


def _print_checklist(errs):
    buckets = {name: [] for name, _ in CHECK_ITEMS}
    for e in errs:
        for name, keys in CHECK_ITEMS:
            if any(k in e for k in keys):
                buckets[name].append(e)
                break
    print("[场景设计门禁] 逐项打勾：")
    for name, _ in CHECK_ITEMS:
        print("  [%s] %s%s" % ("✓" if not buckets[name] else "✗", name,
                               "" if not buckets[name] else "（%d 项未过）" % len(buckets[name])))


def cmd_check(project):
    d, segs = load_seg_info(project)          # 总时长基准来自真实音乐；分镜数独立于分段数
    span = scene_span(project)
    shots = _parse_storyboard(project)
    errs = bp.check_blueprint(project, shots=shots)
    total = float(d.get("duration_sec") or 0)
    tol = duration_tolerance(project)
    prev_end = 0.0
    for i, s in enumerate(shots, 1):
        if s["start"] is None or s["end"] is None:
            errs.append("段 %d 标题缺「（X.XXs - Y.YYs）」时间窗" % i)
            continue
        dur = s["end"] - s["start"]
        if dur <= 0:
            errs.append("段 %d 时长非正：%.2f-%.2f" % (i, s["start"], s["end"]))
        if dur > MAX_SHOT_SECONDS:
            errs.append("段 %d 时长 %.2fs > H3 单镜上限 %.0fs——按歌词意境拆成多个分镜"
                        % (i, dur, MAX_SHOT_SECONDS))
        if abs(s["start"] - prev_end) > 0.02:
            errs.append("段 %d 起点 %.2fs 与上镜终点 %.2fs 不接（时间轴断档/重叠）"
                        % (i, s["start"], prev_end))
        prev_end = s["end"]
    if shots and abs(prev_end - total) > tol:
        errs.append("分镜合计 %.2fs 与音乐总时长 %.2fs 偏差 %.2fs > 容差 %.2fs"
                    % (prev_end, total, abs(prev_end - total), tol))
    # 逐镜引擎网格对齐 + 全片不超音频（硬规则，规则本体在 engine_duration.py）：
    # 每个分镜时长换算帧须落在引擎网格（H3: 17k+5 @24fps），且所有分镜合计 <= 音频时长。
    engine = ed.normalize_engine(_video_engine(project)) or list(ed.SUPPORTED_ENGINES)[0]
    shot_durs = [round(s["end"] - s["start"], 2) for s in shots
                 if s["start"] is not None and s["end"] is not None and s["end"] > s["start"]]
    if shot_durs:
        # 网格判定严格 0.02s（非网格值不放过）；合计超音频允许 0.1s（两位取整累积偏差）。
        ed_ok, ed_errs, ed_info = ed.validate(engine, shot_durs, total,
                                              grid_tol=0.02, audio_tol=tol)
        for e in ed_errs:
            errs.append("[时长对齐] " + e)
    # 时长依据（来源凭据 + 事实双重门禁）：分镜必须由 engine_duration.plan_scene 按
    # 歌词时间轴 lyric_lines 真实发声窗生成骨架，再展开成分镜剧本；禁止手写分镜或组内均分。
    # 旧版「有 分镜骨架.md 即豁免」是自证放行（骨架曾是均分算法自己的产物），已撤销。
    _sk_path = os.path.join(project, "分镜骨架.json")
    sk = _read_json(_sk_path) if os.path.isfile(_sk_path) else None
    if not isinstance(sk, dict):
        errs.append("缺 分镜骨架.json——须由 engine_duration.plan_scene 按 lyric_lines 真实发声窗生成，不得手写分镜")
    else:
        _sk_info = sk.get("info") or {}
        _sk_shots = sk.get("shots") or []
        if _sk_info.get("algorithm") != "lyric_window_dp":
            errs.append("分镜骨架.info.algorithm=%s（应为 lyric_window_dp）——非歌词时间轴驱动，拒发"
                        % _sk_info.get("algorithm"))
        if abs(float(_sk_info.get("audio_seconds") or 0) - total) > 0.02:
            errs.append("分镜骨架音频基准 %.2fs 与 歌词时间轴.json %.2fs 不一致——须重算骨架"
                        % (float(_sk_info.get("audio_seconds") or 0), total))
        if len(_sk_shots) != len(shots):
            errs.append("分镜骨架 %d 镜与 分镜剧本 %d 镜不一致——禁止手写/增删分镜" % (len(_sk_shots), len(shots)))
        else:
            for i, (sb, sk_s) in enumerate(zip(shots, _sk_shots), 1):
                if sb["start"] is None or abs(sb["start"] - float(sk_s.get("start", -1))) > 0.02 \
                        or abs(sb["end"] - float(sk_s.get("end", -1))) > 0.02:
                    errs.append("段 %d 时间窗 %.2f-%.2f 与骨架 %.2f-%.2f 不一致——禁止手写分镜覆盖骨架"
                                % (i, sb["start"] or 0, sb["end"] or 0,
                                   float(sk_s.get("start", 0)), float(sk_s.get("end", 0))))
        durs = [(s["end"] - s["start"]) for s in shots
                if s["start"] is not None and s["end"] is not None and s["end"] > s["start"]]
        if len(durs) >= 3:
            distinct = len(set(round(x, 2) for x in durs))
            maxrun = run = 0
            for k in range(1, len(durs)):
                run = run + 1 if abs(durs[k] - durs[k - 1]) < 0.005 else 1
                maxrun = max(maxrun, run)
            if distinct < 4 or maxrun > 2:
                errs.append("镜时长仅 %d 种档位 / 连续同长 %d 镜——判定为均分或套档，"
                            "须按歌词真实发声窗重算骨架（engine_duration.plan_scene）"
                            % (distinct, maxrun))
    seen_first = set()
    prev_ref = None
    run = 0
    for i, s in enumerate(shots, 1):
        if s["ref"] is None:
            errs.append("段 %d 缺「引用场景图：N」" % i)
            continue
        if s["ref"] not in seen_first:
            seen_first.add(s["ref"])
            if not s["img"] or "复用" in s["img"]:
                errs.append("段 %d 场景%s 首次出现但 img 为空/复用" % (i, _cn(s["ref"])))
        # 跨度按「引用场景图」计（程序即规则）：一张场景图连续贯穿的镜数不得 > span。
        # 关键：必须按 ref 而非 scene_group——否则把同一张场景图内部切几个 group 就能绕过上限。
        # 用户铁律：场景按歌词意境定，一张场景图最多贯穿 RELAY_RUN_LIMIT 镜，
        # 场景内相邻镜用 relay 续接（同 ref 相邻镜 relay 开关在下方续接链门禁验）。
        rkey = s["ref"]
        if rkey == prev_ref:
            run += 1
            if run > span:
                errs.append("段 %d 场景图%s 连续 %d 镜 > 跨度上限 %d（一张场景图最多贯穿 %d 镜；"
                            "须按歌词意境增拆场景图，不可用 scene_group 绕过）" % (
                                i, _cn(rkey), run + 1, span, span))
            if not s["head"]:
                errs.append("段 %d 为续接镜但缺 head 承接句" % i)
        else:
            run = 0
        prev_ref = rkey

    # 镜头节奏与多节拍门禁（scripts/load_fxai-story-mv_spec.py 07）：act 用「；」分拍、用动态词、景别/运镜换挡、快慢对比
    densities = []
    for i, s in enumerate(shots, 1):
        dur = (s["end"] - s["start"]) if (s["start"] is not None and s["end"] is not None) else 0.0
        act = s.get("act") or ""
        cam = (s.get("cam") or "").strip()
        camf = (s.get("camf") or "").strip()
        beats = _beats(act)
        cams = _split_segs(cam)
        camfs = _split_segs(camf)
        if len(beats) < 2:
            errs.append("段 %d act 只有 %d 拍——用「；」分拍，至少 2 拍（≥7s 至少 3 拍）" % (i, len(beats)))
        if len(beats) > MAX_BEATS:
            errs.append("段 %d act 有 %d 拍 > %d 拍上限——一拍一个动作，压进前 %d 拍"
                        % (i, len(beats), MAX_BEATS, MAX_BEATS))
        if dur >= 7.0 and len(beats) < 3:
            errs.append("段 %d 时长 %.2fs ≥7s，act 需 ≥3 拍（当前 %d 拍）" % (i, dur, len(beats)))
        for w in STATIC_WORDS:
            if w in act:
                errs.append("段 %d act 含静态词「%s」——改写成可拍动作或位移" % (i, w))
        # 镜头视觉层（景别/运镜/光影/切镜连贯）交摄影指导门禁，导演门禁只管表演节拍：每拍有动作、相邻拍不重复
        if len(beats) >= 2:
            for k, bt in enumerate(beats, 1):
                if not any(ch in BEAT_VERBS for ch in bt):
                    errs.append("段 %d 第%d拍没有看得见的身体动作——写成手上/脚上/脸上的具体动作" % (i, k))
            for k in range(1, len(beats)):
                a = re.sub(r"^承接上镜[^，]*[，,]", "", beats[k - 1])
                b = re.sub(r"^承接上镜[^，]*[，,]", "", beats[k])
                if _gram_overlap(a, b):
                    errs.append("段 %d 第%d拍与第%d拍内容重复——每拍演不同的事（换动作、换对象、换位置）"
                                % (i, k, k + 1))
                va = set(ch for ch in a if ch in BEAT_VERBS)
                vb = set(ch for ch in b if ch in BEAT_VERBS)
                if va and va == vb:
                    errs.append("段 %d 第%d拍与第%d拍动作一样——每拍换动作" % (i, k, k + 1))
        if dur > 0 and beats:
            densities.append((i, len(beats) / dur))
    if len(densities) >= 2:
        mx = max(d for _, d in densities)
        mn = min(d for _, d in densities)
        if mn > 0 and mx < mn * RHYTHM_MIN_RATIO:
            errs.append("全片拍密度最高 %.2f / 最低 %.2f 未达 %.1f 倍——缺快慢对比（快镜 3 拍、慢镜 2 拍）"
                        % (mx, mn, RHYTHM_MIN_RATIO))

    # 冲突与关系门禁：按内容类型（制作.json story_genre）选强度档
    genre, gr = load_genre(project)
    _acts = [(s.get("act") or "") for s in shots]
    _conf = [i for i, a in enumerate(_acts, 1) if any(w in a for w in CONFLICT_WORDS)]
    _burst = [i for i, a in enumerate(_acts, 1)
              if any(w in a for w in BURST_WORDS) or any(w in a for w in BURST_DIGNIFIED)]
    _intim = []
    for i, a in enumerate(_acts, 1):
        subs = set(re.findall(r"<Subject\s*(\d+)>", a))
        if len(subs) >= 2 and any(w in a for w in INTIMATE_WORDS):
            _intim.append(i)
    if shots and gr["conflict"] and len(_conf) < gr["conflict"]:
        errs.append("全片只有 %d 镜含对抗/肢体动作——%s 类型须 ≥%d 镜（类型强度表见 16 册 §五）"
                    % (len(_conf), gr["label"], gr["conflict"]))
    if shots and gr["burst"] and len(_burst) < gr["burst"]:
        errs.append("全片只有 %d 镜含情绪爆发（肢体爆发或相拥/闭眼/肩塌/泪落这类克制爆发）——%s 类型须 ≥%d 镜"
                    % (len(_burst), gr["label"], gr["burst"]))
    if shots and gr["intimacy"] and len(_intim) < gr["intimacy"]:
        errs.append("全片关系互动镜只有 %d 镜（双人同框 + 亲近动作）——%s 类型须 ≥%d 镜（关系—行为矩阵见 17 册 §二·六）"
                    % (len(_intim), gr["label"], gr["intimacy"]))
    if shots and gr["gap"] < 90:
        _calm = 0
        for i, a in enumerate(_acts, 1):
            if any(w in a for w in CONFLICT_WORDS):
                _calm = 0
            else:
                _calm += 1
                if _calm == gr["gap"] + 1:
                    errs.append("段 %d 起连续 %d 镜没有对抗/肢体动作——%s 类型连续上限 %d 镜，补对抗拍"
                                % (i - _calm + 1, _calm, gr["label"], gr["gap"]))

    # 看图门禁（公共库 16 §二）：场景清单须写实标定、物件须见于清单、禁与清单矛盾
    scenes, _ = _load_scene_list(project)
    imgs = _scene_images(project)
    if scenes is None:
        if imgs:
            errs.append("缺 场景清单.md——先看图/写场景信息清单，再设计镜头")
    else:
        for n in sorted(scenes):
            sc = scenes[n]
            if not sc["elements"]:
                errs.append("场景清单 场景%d 缺「环境元素」——照场景图逐件写实" % n)
            if not sc["layout"]:
                errs.append("场景清单 场景%d 缺「空间方位」——写清每件物件在画面左/右/前/后" % n)
            if not sc["light"]:
                errs.append("场景清单 场景%d 缺「光影」（光源 + 方向 + 色温）" % n)
            if not sc["interactive"]:
                errs.append("场景清单 场景%d 缺「可交互环境意象」" % n)
            if "已看图" not in sc["raw"]:
                errs.append("场景清单 场景%d 缺「看图核对：已看图」—— 先完成看图再设计镜头" % n)
            for w in SCENE_LIST_PLACEHOLDERS:
                if w in sc["raw"]:
                    errs.append("场景清单 场景%d 含占位内容「%s」——按实际场景图写实" % (n, w))
        for i, s in enumerate(shots, 1):
            if s["ref"] is None:
                continue
            if s["ref"] not in scenes:
                errs.append("段 %d 引用场景%s 在场景清单中无条目" % (i, _cn(s["ref"])))
                continue
            if imgs and s["ref"] not in imgs:
                errs.append("段 %d 引用场景%s 缺场景图 图片/场景%d.png" % (i, _cn(s["ref"]), s["ref"]))
            raw = scenes[s["ref"]]["raw"]
            body = " ".join([s["act"], s["cam"], s["head"]])
            for w in SCENE_OBJECTS:
                if w in body and w not in raw:
                    errs.append("段 %d 写了场景%s 清单外物件「%s」——照场景清单/场景图写，不臆造"
                                % (i, _cn(s["ref"]), w))
            for w in ABSENCE_WORDS:
                if w in body and w not in raw:
                    errs.append("段 %d 写「%s」与场景%s 清单矛盾——清单是事实底稿"
                                % (i, w, _cn(s["ref"])))
            scene_objs = [w for w in SCENE_OBJECTS if w in raw]
            if scene_objs and not any(w in s["act"] for w in scene_objs):
                errs.append("段 %d act 未落到场景%s 清单内物件/意象——按场景图设计动作" % (i, _cn(s["ref"])))
            if not s["camf"]:
                errs.append("段 %d 缺 camf（本场景光影变化）" % i)
            elif not any(w in s["camf"] for w in LIGHT_WORDS):
                errs.append("段 %d camf 未写本场景光影「%s」——照清单光影写"
                            % (i, (scenes[s["ref"]]["light"] or "")[:20]))
            # 带人脸的物件（合影/照片/相框/屏幕/镜子）：要么写清照片上是哪几个角色，要么不露脸
            _body = s["act"] + s["cam"] + s["head"]
            if any(w in _body for w in PHOTO_WORDS):
                _named = re.search(r"(?:照片|合影)(?:上|里)(?:是|有)[^。；]*<Subject\s*\d+>", _body)
                _noface = any(w in _body for w in PHOTO_NOFACE)
                if not (_named or _noface):
                    errs.append("段 %d 写到带人脸的物件（合影/照片/相框…）—— 三选一写清："
                                "①「照片上是 <Subject N> 与 <Subject M> 的合影，照片人物由独立道具图提供」；"
                                "②「照片上是 <Subject N> 与 <Subject M> 的合影，由镜头 H3 动态生成」；"
                                "③「照片背面朝上 / 朝下扣着 / 人像虚化」不露脸。道具承载以总纲·意象链为准" % i)

    # 续接链门禁（公共库 16 §三）：同一张场景图（ref）相邻镜必须开续接开关 relay:true，
    # head 须逐字承接上一镜末拍。按 ref 判定（非 scene_group）：同 ref 相邻镜就是一条续接链，
    # 续接开关必须打开，否则打回。
    for i in range(1, len(shots)):
        cur, prev = shots[i], shots[i - 1]
        cg = cur["ref"]
        pg = prev["ref"]
        if cg is None or cg != pg:
            continue
        if not cur["relay"]:
            errs.append("段 %d 与上镜同场景图%s 但续接开关 relay 未标 true——同场景图相邻镜必须开续接"
                        % (i + 1, _cn(cur["ref"])))
            continue
        head = cur["head"] or ""
        if "承接上镜" not in head:
            errs.append("段 %d 为续接镜但 head 未写「承接上镜末拍…」" % (i + 1))
            continue
        frag = re.split(r"[，,；;。]", head.split("承接上镜", 1)[1])[0]
        pbeats = _beats(prev["act"])
        last = pbeats[-1] if pbeats else ""
        if not _gram_overlap(frag, last):
            errs.append("段 %d head 承接「%s」对不上上镜末拍「%s」——逐字承接上一镜末拍（续接链是一条连贯剧情）"
                        % (i + 1, frag.strip("末拍"), last[:26]))
    # 入场唯一性公式：同一主体在同一续接链内二次跨界位移 = "又走一遍"重演。
    errs.extend(_entry_uniqueness(shots))

    # 歌词完整归镜 / 主意境归属门禁（公共库 16 §四）：每句歌词必须完整落在唯一镜窗内，
    # 该镜「歌词意象」必须含该句；骨架 lyric_ids 必须与真实时间窗归镜一致（禁止按中点事后回填、
    # 禁止跨场景组）。旧口径「只验中点归属」会让均分镜切碎歌词、跨组挂句，已废弃。
    lyric_lines = d.get("lyric_lines") or []
    if not lyric_lines:
        _seen_line = set()
        for sg in segs:
            for x in (sg.get("lyrics") or []):
                key = ((x.get("text") or x.get("lyric") or "").strip(),
                       x.get("start"), x.get("end"))
                if key in _seen_line or not key[0]:
                    continue
                _seen_line.add(key)
                lyric_lines.append(x)
    _cover_tol = getattr(ed, "LYRIC_COVER_TOL", 0.36)
    _need_by_shot = {}
    _cover = []
    for li, x in enumerate(lyric_lines, 1):
        try:
            st, en = float(x.get("start") or 0), float(x.get("end") or 0)
        except (TypeError, ValueError):
            continue
        if en <= st:
            continue
        hits = [i for i, s in enumerate(shots, 1)
                if s["start"] is not None and s["end"] is not None
                and s["start"] <= st + _cover_tol and s["end"] >= en - _cover_tol]
        if len(hits) != 1:
            errs.append("歌词第%d句「%s」%.2f-%.2fs 未完整归入唯一镜头（命中 %s）——"
                        "镜窗须按歌词真实发声窗切，禁止均分切断/跨镜重复"
                        % (li, (x.get("text") or "")[:20], st, en, hits))
        else:
            _cover.append((li, hits[0]))
            t = (x.get("text") or x.get("lyric") or "").strip()
            if t:
                _need_by_shot.setdefault(hits[0], []).append(t)
    for i, s in enumerate(shots, 1):
        need = _need_by_shot.get(i, [])
        have = _norm_lyric(s.get("lyric") or "")
        miss = [t for t in need if _norm_lyric(t) not in have]
        if need and not have:
            errs.append("段 %d 缺「歌词意象」行" % i)
        elif miss:
            errs.append("段 %d 归属本镜的歌词未写入「歌词意象」：%s" % (i, " / ".join(miss)))
    if isinstance(sk, dict) and len(sk.get("shots") or []) == len(shots):
        for i, sk_s in enumerate(sk["shots"], 1):
            ids = set(int(x) for x in (sk_s.get("lyric_ids") or []))
            want = set(li for li, hi in _cover if hi == i)
            if ids != want:
                errs.append("段 %d 骨架歌词归属 %s 与真实时间窗归属 %s 不一致——禁止按中点回填或跨场景组挂句"
                            % (i, sorted(ids), sorted(want)))

    # 歌词意境 ↔ 场景画面对位门禁（合理性/逻辑性，公共库 16 册 §4.5）
    # 只验"歌词专属意象锚点"与"画面场景（场景清单环境事实）"是否冲突；
    # 泛用意象（炊烟/暖光/日头/笑）不纳入。期望类别来自歌词意象，实际类别来自场景清单 raw。
    # 以场景清单为准（而非 act），歌词复述里的物件（如 act 写了"添柴"）作排除、以场景实际环境判定。
    def _cats_from_lyric(text):
        """LYRIC_SCENE_ANCHORS: {歌词意象词: 场景类别}"""
        found = set()
        for word, cat in LYRIC_SCENE_ANCHORS.items():
            if word in (text or ""):
                found.add(cat)
        return found

    def _cats_from_scene(text):
        """SCENE_CATEGORY_SIGNALS: {场景类别: (环境信号词...)}"""
        found = set()
        for cat, words in SCENE_CATEGORY_SIGNALS.items():
            if any(w in (text or "") for w in words):
                found.add(cat)
        return found
    for i, s in enumerate(shots, 1):
        want = _cats_from_lyric(s.get("lyric") or "")
        if not want or s["ref"] is None or scenes is None or s["ref"] not in scenes:
            continue
        scene_raw = scenes[s["ref"]]["raw"]
        actual = _cats_from_scene(scene_raw)
        if not actual:
            continue
        # 歌词指向的场景类别，与画面场景类别完全无交集 = 意境错位
        if not (want & actual):
            errs.append("段 %d 歌词意境与画面意境错位（歌词场景对位失败）：歌词意象「%s」讲的是【%s】类场景，"
                        "但引用场景图%s 画面是【%s】类——按新歌词重排场景归属，把这段歌词放到对应场景演"
                        % (i, (s.get("lyric") or "")[:40], "/".join(sorted(want)),
                           _cn(s["ref"]), "/".join(sorted(actual))))

    # 确定性描述（公共库 16 §4.6）：人物物件写死有或无，模棱两可词按「有」执行会多出人
    # 根因案例：场景 img 写「可有劳作的村民作为环境群演」→ 模型画出村民 → 叠上男女主参考图 = 两个女主/两个男主
    if scenes:
        for n, sc in scenes.items():
            for w in VAGUE_WORDS:
                if w in sc["raw"]:
                    errs.append("场景%s 场景清单含模棱两可词「%s」——有就是有没有就是没有，"
                                "写清「有几个村民/在哪/做什么」或写明「画面只有主角、无其他人物」"
                                % (_cn(n), w))
    for i, s in enumerate(shots, 1):
        for fld in ("sdesc", "img", "act"):
            txt = s.get(fld) or ""
            for w in VAGUE_WORDS:
                if w in txt:
                    errs.append("段 %d %s 含模棱两可词「%s」——把人物物件写实（有几个/在哪/做什么，"
                                "或写明人物数量），用确定表述替代「%s」这种留给模型自由发挥的写法"
                                % (i, fld, w, w))

    # 需求对位验收：场景设计完成后，拿前期总纲定下的需求目标逐镜验收。
    # 这是用户铁律：门禁不能只验"填没填/词齐没齐"，必须验"后期产物是否守住了前期规划"。
    bp_data = bp.read_blueprint(project) or {}
    align = (bp_data.get("tables") or {}).get("需求对位验收") or []
    if len(align) != len(shots):
        errs.append("总纲「需求对位验收」有 %d 行 ≠ 分镜 %d 镜——每镜必须有一行前期需求对位合同"
                    % (len(align), len(shots)))
    for i, s in enumerate(shots, 1):
        if i > len(align):
            break
        row = align[i - 1]
        if len(row) < 6:
            errs.append("段 %d 需求对位验收行字段不足（镜/时间窗/歌词主意境/规划场景/需求目标/验收判据）" % i)
            continue
        sn, tw, lyric_goal, scene_no, demand, criterion = row[:6]
        if str(sn).strip() != str(i):
            errs.append("段 %d 需求对位验收镜号「%s」对不上分镜序号——表按镜号顺序逐行对账" % (i, sn))
        tm = re.match(r"\s*([\d.]+)\s*s?\s*[-~]\s*([\d.]+)\s*s?", tw or "")
        if not tm:
            errs.append("段 %d 需求对位验收时间窗「%s」不可解析——须写 起-止 秒" % (i, tw))
        elif s["start"] is not None and s["end"] is not None:
            a, b = float(tm.group(1)), float(tm.group(2))
            if abs(a - s["start"]) > 0.06 or abs(b - s["end"]) > 0.06:
                errs.append("段 %d 时间刻度上的场景已挪动：需求对位验收时间窗 %.2f-%.2f ≠ 分镜 %.2f-%.2f"
                            % (i, a, b, s["start"], s["end"]))
        if not re.fullmatch(r"\d+", (scene_no or "").strip()) or int(scene_no) != s["ref"]:
            errs.append("段 %d 需求对位验收规划场景「%s」≠ 分镜引用场景图%s——场景归属已被改动，须回前期规划复核"
                        % (i, scene_no, s["ref"]))
        if _norm_lyric(lyric_goal) != _norm_lyric(s.get("lyric") or ""):
            errs.append("段 %d 需求对位验收歌词主意境「%s」与分镜「歌词意象」「%s」需一致，按本镜歌词原文书写"
                        % (i, (lyric_goal or "")[:36], (s.get("lyric") or "")[:36]))
        if not (demand or "").strip():
            errs.append("段 %d 需求对位验收缺「需求目标」——验收到期规划的目的目标，不能只验场景号" % i)
        toks = [x.strip() for x in re.split(r"[、,，/／]", criterion or "") if x.strip()]
        if not toks:
            errs.append("段 %d 需求对位验收缺「验收判据」——要写清本镜靠什么物件/意境证明目标达成" % i)
        elif s["ref"] in (scenes or {}):
            body = " ".join([s["img"], s["act"], s["cam"], s["head"]])
            if not any(x in body or x in scenes[s["ref"]]["raw"] for x in toks):
                errs.append("段 %d 需求对位验收判据「%s」需落到本镜画面/场景，与前期目标对应"
                            % (i, criterion))

    _print_checklist(errs)
    if errs:
        print("[场景设计门禁] 未通过：")
        for e in errs:
            print("  - " + e)
        return 1
    print("[场景设计门禁] 通过：%d 镜 / %.2fs（对齐音乐），内容类型=%s，总纲环环相扣，导演层节拍/续接/冲突关系/看图/歌词齐备（镜头视觉另由摄影指导门禁审）"
          % (len(shots), prev_end, gr["label"]))
    return 0


def main():
    ap = argparse.ArgumentParser(description="剧情 MV 场景设计任务节点")
    ap.add_argument("project", help="项目目录")
    ap.add_argument("--plan", action="store_true", help="生成场景编排表事实底稿（默认）")
    ap.add_argument("--skeleton", action="store_true", help="按歌词时间轴生成唯一分镜骨架")
    ap.add_argument("--check", action="store_true", help="校验分镜剧本的场景编排（完成门禁）")
    args = ap.parse_args()
    if not os.path.isdir(args.project):
        print("项目目录不存在：%s" % args.project, file=sys.stderr)
        return 2
    try:
        print_specs()
        print_scene_brief(args.project)
        if args.check:
            return cmd_check(args.project)
        if args.skeleton:
            return cmd_skeleton(args.project)
        return cmd_plan(args.project)
    except RuntimeError as e:
        print(str(e), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
