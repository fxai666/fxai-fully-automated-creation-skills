# -*- coding: utf-8 -*-
"""场景规格说明（Scene Spec）—— 每张场景图配一份 JSON，登记「图上到底有什么、各在哪一侧」。

为什么要有它（2026-12-05 用户定）：
    分镜写动作时最容易犯的错是「凭印象补家具」——场景图里只有转椅和职员桌，
    提示词却写「坐在大班台后」，H3 就凭空造一张大班台出来（EP06 镜4 / 镜3 / 镜9 同一根因）。
    光靠人记不住每张图有什么，所以把「图里有什么、在哪」固化成规格文件：
      · 写提示词前先读规格 → 只写规格里有的物件、方位照规格写；
      · 门禁拿提示词去比对规格 → 清单外的物件（臆造）、方位写反（错位）都拦下来；
      · 交付时随集登记进清单 → 下一集复用同一张场景图时，直接有据可依。

两条获取路径（用户指定，可组合）：
    ① 从场景生成提示词解析：`scene_spec.py init --from-prompt`，先把提示词里点名的物件与方位抽出来做草稿；
    ② 生成后看图核对：人（或视觉模型）对着成图逐项确认/补正，`scene_spec.py verify` 落盘。
    规格的 `provenance.method` 记录用了哪条路，`verified_at` 记录核对时间——**没看过图的规格不算数**。

规格文件位置：`<系列根>/assets/场景规格/<server_index>.json`（按服务端序号命名，与场景图一一对应）。
人读版：`<系列根>/assets/场景规格/场景规格说明.md`（由 `md` 子命令生成）。

命令行：
    python -X utf8 scene_spec.py init   --index 106 --title "办公室·白天" --prompt-file scenes/office.txt
    python -X utf8 scene_spec.py verify --index 106 --patch patch.json      # 看图后补正
    python -X utf8 scene_spec.py show   --index 106
    python -X utf8 scene_spec.py md     --root <系列根>
    python -X utf8 scene_spec.py check  --index 106 --text "坐在画面左侧大班台后的办公椅上"
    python -X utf8 scene_spec.py register --root <系列根> --manifest <系列根>/scenes_manifest.json
"""
import argparse
import datetime
import glob
import json
import os
import re
import sys

SPEC_VERSION = 1
SPEC_DIRNAME = os.path.join("assets", "场景规格")

# 方位：只认这三类（「偏中」并入左右，防把「画面左侧偏中」和「画面左侧」判成冲突）
# 🔴 只认带「画面」前缀的绝对方位：`<Subject 1> 右侧的办公桌` 是**相对位置**，不是画面方位，
#    拿它当锚点等于没写——模型照样不知道桌子在画面哪边。
ZONE_LEFT = ("画面左侧偏中", "画面左侧", "画面左前方", "画面左后方")
ZONE_CENTER = ("画面正中", "画面中央", "画面中间", "正中", "中央")
ZONE_RIGHT = ("画面右侧偏中", "画面右侧", "画面右前方", "画面右后方")
ZONE_WORDS = ZONE_LEFT + ZONE_CENTER + ZONE_RIGHT

DEPTHS = ("前景", "中景", "后景")
CATEGORIES = ("家具", "陈设", "道具", "结构", "光源")

# zone_covered 边缘擦边判据：非登记区重叠须达主区这个比例才算真横跨（106 大班台右侧 0.033/0.333=0.099 被拦；107 右侧 0.183/0.333=0.55 放行）
DOMINANT_RATIO = 0.35

# 家具/陈设名词表：用来在提示词里找「被提到的物件」。规范里允许出现的物件都在这里。
FURNITURE_NOUNS = (
    "大班台", "前台桌", "办公桌", "写字台", "餐桌", "圆桌", "方桌", "长桌", "桌子", "桌",
    "办公椅", "转椅", "餐椅", "椅子", "椅",
    "沙发", "茶几", "矮几",
    "书柜", "书架", "文件柜", "矮柜", "衣柜", "柜子", "柜",
    "床", "钢琴", "柜台", "吧台", "屏风", "隔断",
    "落地窗", "窗",
    "台灯", "落地灯", "吊灯", "顶灯",
    "鱼缸", "绿植", "花盆", "冰箱", "电视", "监控屏", "屏墙", "监控墙",
    "地毯", "挂画",
    # 桌面小件（2026-12-05 补，EP06 镜22「从笔筒抽出笔」而 106 场景图无笔筒）
    "笔筒", "水杯", "茶杯", "咖啡杯", "烟灰缸", "相框", "奖杯", "摆件",
    # 🔴 挂放/收纳类固定陈设（2026-12-07 补，EP08 镜5「从衣架上取下外套」而 106 无衣架、门禁漏检）。
    #    只收「场景自带、固定在墙上/地上」的家具陈设；外套/手机/伞/纸等随身道具不进此表，
    #    否则「主角掏出手机」会被误判成臆造（随身物本就不写在场景清单里）。
    "衣架", "衣服架", "衣帽架", "挂衣架", "挂钩", "衣钩", "衣帽钩",
    "衣柜", "衣橱", "鞋柜", "玄关柜", "展示柜", "酒柜", "货架",
    "花架", "花瓶", "鱼缸架", "饮水机", "茶水柜", "水吧",
    "垃圾桶", "纸篓", "镜子", "穿衣镜", "落地镜",
    "时钟", "挂钟", "窗帘", "百叶窗", "白板", "公告栏", "保险柜",
)
# 说明：**门 / 墙 / 天花 / 地板** 不在清单内。它们是背景结构，画外有门、近景带不到墙都是常态，
# 写「走到门口」不会像「凭空多一张大班台」那样破坏人物调度与遮挡关系。
# 只查「家具 / 陈设 / 光源」这三类——它们一旦凭空出现，会实实在在挤占人物站位。

# 参与动作的动词：物件后面跟这些词，才算「家具参与了动作」，才强制要方位锚点
ACTION_VERBS = ("坐在", "坐着", "坐", "靠在", "靠着", "靠", "伏在", "趴在", "趴",
                "按住", "按在", "按", "拍在", "拍", "点在", "点住", "点",
                "放到", "放在", "搁到", "搁在", "摊在", "摔在", "放在", "推在",
                "拿起", "拿", "取出", "抽出", "递到", "递", "接到", "接过",
                "站在", "站", "走到", "走近", "绕过", "拉开", "推开", "挪到")

_ZONE_RE = re.compile("|".join(sorted(ZONE_WORDS, key=len, reverse=True)))
_NOUN_RE = re.compile("|".join(sorted(FURNITURE_NOUNS, key=len, reverse=True)))


# ------------------------------------------------------------------ 基础读写

def spec_root(series_root):
    return os.path.join(series_root, SPEC_DIRNAME)


def spec_path(series_root, index):
    return os.path.join(spec_root(series_root), "%03d.json" % int(index))


def load_spec(series_root, index):
    """按服务端序号读规格；不存在返回 None（门禁据此提示「先做规格」）。"""
    p = spec_path(series_root, index)
    if not os.path.exists(p):
        return None
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def load_spec_by_ref(series_root, ref):
    """`ref` 可以是 106 / "106" / "shortdrama_cssj/106.png" / 场景图绝对路径。"""
    idx = index_of_ref(ref)
    return load_spec(series_root, idx) if idx else None


def index_of_ref(ref):
    if isinstance(ref, int):
        return ref
    s = str(ref or "")
    m = re.search(r"(\d{3})\.png", s) or re.search(r"(\d{3})$", s)
    return int(m.group(1)) if m else None


def save_spec(series_root, spec):
    d = spec_root(series_root)
    os.makedirs(d, exist_ok=True)
    p = spec_path(series_root, spec["server_index"])
    with open(p, "w", encoding="utf-8") as f:
        json.dump(spec, f, ensure_ascii=False, indent=2)
    return p


# ------------------------------------------------------------------ 规格骨架

def blank_spec(index, title="", image="", server_rel=""):
    return {
        "spec_version": SPEC_VERSION,
        "scene_id": title or ("scene_%03d" % int(index)),
        "server_index": int(index),
        "server_rel": server_rel or ("shortdrama_cssj/%03d.png" % int(index)),
        "image": image,
        "title": title,
        "light": {},
        "view": {},
        "elements": [],
        "empty_areas": [],
        "notes": "",
        "provenance": {
            "method": "prompt",          # prompt / vision / prompt+vision
            "prompt_excerpt": "",
            "verified_at": "",           # 看过图并确认的时间；空 = 还没核对，不算数
            "verified_by": "",
        },
    }


def make_element(name, zone, depth="中景", category="家具", aliases=None,
                 facing="", extent="", state="", supports=None,
                 bbox=None, anchor=None, occluded_by=None):
    return {
        "id": _slug(name),
        "name": name,
        "aliases": list(aliases or []),
        "category": category,
        "zone": zone,
        "depth": depth,
        "facing": facing,
        "extent": extent,
        "state": state,
        "supports": list(supports or []),
        # 🔴 归一化坐标（2026-12-05 用户定）：看图读出，原点左上角，x 右增 y 下增，取值 0~1。
        # 用途是「算」不是「写」——H3 不吃坐标，坐标只给分镜作者与门禁做客观判断：
        #   ① 自动反推 zone（bbox 中心 x 落在哪一侧），由 bbox 实测方位，与人工登记互相校验；
        #   ② 算占地比例与是否出画（判断该镜能否带全这件家具）；
        #   ③ 配合 occluded_by 判遮挡（透视场景里椅子下沿常被桌面挡掉，外接框≠真实轮廓）。
        "bbox": list(bbox) if bbox else None,
        "anchor": list(anchor) if anchor else None,
        "occluded_by": list(occluded_by or []),
    }


def _slug(name):
    table = {"大班台": "desk", "办公桌": "desk", "桌": "desk", "办公椅": "chair", "转椅": "chair",
             "椅": "chair", "沙发": "sofa", "茶几": "tea_table", "柜": "cabinet",
             "书柜": "bookshelf", "落地窗": "window", "窗": "window", "台灯": "lamp",
             "监控屏": "monitor_wall", "屏墙": "monitor_wall", "地毯": "carpet"}
    return table.get(name, "el_%d" % (abs(hash(name)) % 1000))


# ------------------------------------------------------------------ 归一化坐标

def _valid_bbox(b):
    """归一化包围盒是否合法：[x0,y0,x1,y1]，全部 0~1，且左上在右下之前。"""
    if not isinstance(b, (list, tuple)) or len(b) != 4:
        return False
    try:
        v = [float(x) for x in b]
    except (TypeError, ValueError):
        return False
    if any(x < 0.0 or x > 1.0 for x in v):
        return False
    return v[0] < v[2] and v[1] < v[3]


def zone_of_bbox(bbox, margin=0.08):
    """由包围盒反推画面方位。

    🔴 用「横向区间与三分位重叠最多」判，不用中心点——横跨左中两区的大家具（大班台）
       中心点常落在 0.34 附近，用中心点会判成「正中」，与事实相反。
    🔴 两区重叠差小于 margin 时判不出，返回空串：判不出就留空（台灯这类小物件常压线）。
    """
    if not _valid_bbox(bbox):
        return ""
    x0, x1 = float(bbox[0]), float(bbox[2])
    ov = [("画面左侧", max(0.0, min(x1, 1 / 3.0) - x0)),
          ("画面正中", max(0.0, min(x1, 2 / 3.0) - max(x0, 1 / 3.0))),
          ("画面右侧", max(0.0, x1 - max(x0, 2 / 3.0)))]
    ov.sort(key=lambda kv: -kv[1])
    if ov[0][1] <= 0.0 or (ov[0][1] - ov[1][1]) < margin:
        return ""
    return ov[0][0]


def bbox_occupancy(bbox):
    """包围盒占画面面积比例（0~1）。用来判断这件家具在画面里是否够大、能否带全。"""
    if not _valid_bbox(bbox):
        return 0.0
    return round((float(bbox[2]) - float(bbox[0])) * (float(bbox[3]) - float(bbox[1])), 4)


def is_offframe(bbox, tol=0.02):
    """是否触边出画（贴着任一边框）。出画的家具写「完整看到」是错的，写动作也会被裁掉。"""
    if not _valid_bbox(bbox):
        return False
    b = [float(x) for x in bbox]
    return b[0] <= tol or b[1] <= tol or b[2] >= 1 - tol or b[3] >= 1 - tol


def zone_covered(bbox, zone_word, min_overlap=0.02, registered_zone=None):
    """该方位区间是否与包围盒横向范围有重叠。

    🔴 为什么需要它：一件家具可以横跨两个三分位（107 的落地窗 bbox 从 0.18 到 0.90），
       此时提示词写「画面正中落地窗前」和写「画面右侧落地窗前」都不算错——人物就站在右侧那半边。
       只比对登记的单一 zone 会把这些合理写法判成「方位写反」，是误报。

    🔴 2026-12-11 EP11 镜8/18 多桌子根因：大班台 106 bbox [0,0.7] 右缘只擦进「画面右侧」
       0.033（主区左侧 0.333），老判据 >0.02 就放行，H3 据此另造一张桌。加 registered_zone：
       写了登记区之外的方位时，该区重叠必须达到主区的 DOMINANT_RATIO 才算真横跨，边缘擦边一律拦。
    """
    if not _valid_bbox(bbox):
        return False
    seg_all = {"L": (0.0, 1 / 3.0), "C": (1 / 3.0, 2 / 3.0), "R": (2 / 3.0, 1.0)}
    key = _zone_class(zone_word)
    seg = seg_all.get(key)
    if not seg:
        return False
    a, b = seg
    x0, x1 = float(bbox[0]), float(bbox[2])
    over = min(x1, b) - max(x0, a)
    if over <= min_overlap:
        return False
    if registered_zone:
        rk = _zone_class(registered_zone)
        if key != rk and rk in seg_all:
            ra, rb = seg_all[rk]
            main = min(x1, rb) - max(x0, ra)
            if main > 0 and over < main * DOMINANT_RATIO:
                return False
    return True


def anchor_point(element):
    """取物件的可交互点：优先 anchor，其次 bbox 中心。用于「人站哪儿/手够得着哪儿」。"""
    e = element or {}
    a = e.get("anchor")
    if isinstance(a, (list, tuple)) and len(a) == 2:
        try:
            x, y = float(a[0]), float(a[1])
            if 0.0 <= x <= 1.0 and 0.0 <= y <= 1.0:
                return [round(x, 3), round(y, 3)]
        except (TypeError, ValueError):
            pass
    b = e.get("bbox")
    if _valid_bbox(b):
        return [round((float(b[0]) + float(b[2])) / 2, 3),
                round((float(b[1]) + float(b[3])) / 2, 3)]
    return None


def side_check(spec, margin=0.08):
    """交叉核对：坐标反推的方位 vs 人工登记的 zone。不一致说明有一边错了。

    这是加坐标最大的收益——「方位写反」无需人眼看，坐标会自己说话。
    判不出（横跨两区）时跳过，不硬报。
    """
    out = []
    for e in (spec or {}).get("elements") or []:
        b, z = e.get("bbox"), e.get("zone")
        if not _valid_bbox(b) or not z:
            continue
        derived = zone_of_bbox(b, margin=margin)
        if not derived:
            continue
        if _zone_class(derived) != _zone_class(z):
            out.append({
                "code": "zone_mismatch", "element": e.get("name"),
                "zone": z, "bbox_zone": derived,
                "msg": "「%s」登记在「%s」，但坐标框 [%s] 落在「%s」——方位与坐标矛盾，改一边"
                       % (e.get("name"), z, ",".join("%.2f" % float(v) for v in b), derived),
            })
    return out


# ------------------------------------------------------------------ 校验

def validate_spec(spec):
    """规格自身是否合格（结构层）。返回错误列表。"""
    bad = []
    if not isinstance(spec, dict):
        return ["规格不是 JSON 对象"]
    if spec.get("spec_version") != SPEC_VERSION:
        bad.append("spec_version 应为 %d，当前 %r" % (SPEC_VERSION, spec.get("spec_version")))
    if not index_of_ref(spec.get("server_index")):
        bad.append("缺 server_index（服务端场景图序号）")
    els = spec.get("elements")
    if not isinstance(els, list) or not els:
        bad.append("elements 为空——规格必须至少登记一件可见物件")
        return bad
    seen = set()
    for e in els:
        n = e.get("name")
        if not n:
            bad.append("有物件缺 name")
            continue
        key = (n, e.get("id") or n)
        if key in seen:
            bad.append("物件「%s」(id=%s) 重复登记" % (n, e.get("id")))
        seen.add(key)
        if e.get("category") not in CATEGORIES:
            bad.append("物件「%s」category 非法：%r（可选 %s）"
                       % (n, e.get("category"), "/".join(CATEGORIES)))
        if e.get("zone") not in ZONE_WORDS:
            bad.append("物件「%s」zone 非法：%r（须写「画面左侧 / 画面正中 / 画面右侧」这类方位）"
                       % (n, e.get("zone")))
        if e.get("depth") and e.get("depth") not in DEPTHS:
            bad.append("物件「%s」depth 非法：%r（可选 前景/中景/后景）" % (n, e.get("depth")))
        b = e.get("bbox")
        if b is not None and not _valid_bbox(b):
            bad.append("物件「%s」bbox 非法：%r（须为 [x0,y0,x1,y1] 归一化 0~1，且 x0<x1、y0<y1）"
                       % (n, b))
        a = e.get("anchor")
        if a is not None:
            ok = (isinstance(a, (list, tuple)) and len(a) == 2
                  and all(isinstance(v, (int, float)) and 0.0 <= float(v) <= 1.0 for v in a))
            if not ok:
                bad.append("物件「%s」anchor 非法：%r（须为 [x,y] 归一化 0~1）" % (n, a))
            elif _valid_bbox(b):
                if not (float(b[0]) <= float(a[0]) <= float(b[2])
                        and float(b[1]) <= float(a[1]) <= float(b[3])):
                    bad.append("物件「%s」anchor %r 不在自己的 bbox %r 内——可交互点必须落在物件上"
                               % (n, a, b))
    prov = spec.get("provenance") or {}
    if not prov.get("verified_at"):
        bad.append("provenance.verified_at 为空——**没对着成图核对过的规格不算数**"
                   "（先跑 init 出草稿，再对着场景图 verify）")
    vac = spec.get("vacant")
    if vac is not None:
        if not isinstance(vac, list):
            bad.append("vacant 须为列表（每项 {name, say}：常空座位/空区与空置声明句）")
        else:
            for it in vac:
                if not isinstance(it, dict) or not str(it.get("name") or "").strip() \
                        or not str(it.get("say") or "").strip():
                    bad.append("vacant 项须含 name 与 say（name=常空座位名，say=空置口径）")
    return bad


# 🔴 详尽度校验（2026-12-07 用户定）：规格不只是"结构合法"，还必须"信息详尽"。
# 分镜作者靠这份清单判断"能写什么家具"，规格漏一件，提示词就会无中生有一件（EP08 衣架根因）。
# 因此把「光调/机位/空区/备注 + 每件物件的别名/景深/朝向/占地描述/状态/可交互动作/bbox」
# 全部设为必填，缺项即不算合格规格。
# 值必须非空的字段
_DETAIL_ELEMENT_FIELDS = ("zone", "depth", "facing", "extent", "state", "bbox")
# 键必须存在但允许空值（背景物件如挂画/电线/排烟罩没有可交互动作，留 [] 是对的）
_DETAIL_ELEMENT_PRESENT = ("aliases", "supports")


def audit_completeness(spec):
    """返回「信息不够详尽」的条目列表，空=足够详尽。与 validate_spec 叠加使用。"""
    bad = []
    if not isinstance(spec, dict):
        return ["规格不是 JSON 对象"]
    for k, label in (("light", "光调"), ("view", "机位取景"), ("empty_areas", "可站位空区")):
        v = spec.get(k)
        if not v or (isinstance(v, (list, dict, str)) and len(v) == 0):
            bad.append("缺%s（%s）——写分镜要据此判断光线/景别/人物能站哪" % (label, k))
    if not str(spec.get("notes") or "").strip():
        bad.append("缺 notes（禁造说明）——写清『本场景没有什么』才能挡住臆造家具")
    for i, e in enumerate(spec.get("elements") or []):
        name = e.get("name") or ("#%d" % i)
        for f in _DETAIL_ELEMENT_FIELDS:
            v = e.get(f)
            if v is None or v == "" or v == []:
                bad.append("物件「%s」缺 %s——详尽度不足，分镜可能写错这件东西的方位/用法" % (name, f))
        for f in _DETAIL_ELEMENT_PRESENT:
            if f not in e:
                bad.append("物件「%s」缺 %s 字段（背景物件可留空数组，但必须写）" % (name, f))
    # 出入口登记：门 ingress 须写 on_image（场景图上是否可见）；on_image=true 时须写 swing（开合方向）
    for it in (spec.get("ingress") or []):
        if not _is_door_ingress(it):
            continue
        nm = it.get("name") or it.get("id") or "?"
        if "on_image" not in it or not isinstance(it.get("on_image"), bool):
            bad.append("门通道「%s」缺 on_image（布尔：场景图上是否可见）——对着场景图登记；图上不可见写 false，人物按画面外走进来写" % nm)
        elif it.get("on_image") and not str(it.get("swing") or "").strip():
            bad.append("门通道「%s」on_image=true 但缺 swing（开合方向）——对着场景图登记开合方向（如「向两侧平移滑开」「向画面内推开」）" % nm)
    # 站位承托：where 写明坐在座椅/卡座上的站位，该方位须有座椅元素
    els = spec.get("elements") or []
    for st in (spec.get("stations") or []):
        wh = str(st.get("where") or "")
        if not any(k in wh for k in ("座椅上", "卡座上", "沙发上", "椅上")):
            continue
        zm = re.search(r"画面(左侧|右侧|正中)", wh)
        zc = _zone_class("画面" + zm.group(1)) if zm else ""
        has_seat = any(
            any(w in str(e.get("name") or "") or any(w in str(a) for a in (e.get("aliases") or []))
                for w in _SEAT_WORDS)
            and (not zc or _zone_class(e.get("zone") or "") == zc)
            for e in els)
        if not has_seat:
            bad.append("站位「%s」写明坐在%s，但该方位没有登记座椅元素——对着场景图补登记座椅" % (st.get("name") or "?", wh))
    return bad


# ------------------------------------------------------------------ 文本比对

def _zone_class(z):
    if z in ZONE_LEFT:
        return "L"
    if z in ZONE_CENTER:
        return "C"
    if z in ZONE_RIGHT:
        return "R"
    return ""


def _norm_zone(z):
    c = _zone_class(z)
    return {"L": "画面左侧", "C": "画面正中", "R": "画面右侧"}.get(c, z)


def element_index(spec):
    """name / aliases → [element...] 的查找表。

    同名多件（如左右各一个「文件柜」）会落成多元素列表：比对时只要方位对上其中一件即算对，
    对不上则把候选方位全部列出来，让人知道该改成哪一边。
    """
    table = {}
    for e in (spec or {}).get("elements") or []:
        for k in [e.get("name")] + list(e.get("aliases") or []):
            if k:
                table.setdefault(k, []).append(e)
    return table


_CLAUSE_SPLIT = re.compile(r"[，。；、\n]")


def _clause_of(text, pos):
    """返回 pos 所在小句的 (start, end)。

    方位只在同一小句内生效：`画面右侧沙发旁，大班台后` 里「画面右侧」属于沙发，
    只按 bbox 归属判定，挨得近不算同类——跨小句取方位会把方位判断搞反。
    """
    start = 0
    for m in _CLAUSE_SPLIT.finditer(text):
        if m.start() >= pos:
            return start, m.start()
        start = m.end()
    return start, len(text)


def _nearest_zone(text, start, end):
    """在名词所在小句内找方位：优先取名词之前的最后一个，其次取名词之后的第一个。"""
    cs, ce = _clause_of(text, start)
    seg = text[cs:ce]
    rel_s, rel_e = start - cs, end - cs
    m = None
    for mm in _ZONE_RE.finditer(seg):
        if mm.start() < rel_s:
            m = mm
    if m:
        return m.group(0)
    mm = _ZONE_RE.search(seg, rel_e)
    return mm.group(0) if mm else ""


def _has_action_near(text, start, end, window=12):
    ctx = text[max(0, start - window):min(len(text), end + window)]
    return any(v in ctx for v in ACTION_VERBS)


def audit_text(text, spec):
    """拿一段提示词去比对场景规格。返回 [{code, element, zone, msg}]。

    code：
      invented   提到了规格清单里没有的物件（臆造）
      no_anchor  物件参与动作但没写方位（模型会自己摆位置/另造一件）
      misplaced  写了方位但与规格不符（左右写反 / 把正中写成右侧）
    """
    out = []
    if not text or not spec:
        return out
    table = element_index(spec)
    invented = []
    # 先按物件汇总全镜的方位说法：同一镜里「桌前」这种简写和「画面左侧大班台」会同时出现，
    # 只要有一处把方位交代清楚，就算这个物件的方位已锚定（建场句定死位置即可）。
    hits = {}   # id(element) -> {"el": el, "zones": [...], "acted": bool}
    for m in _NOUN_RE.finditer(text):
        noun = m.group(0)
        cands = table.get(noun)
        if not cands:
            # 只认精确命中（name 或 aliases）。**不做包含关系回退**：
            # 「前台桌」含「桌」，若回退到「桌」就会被判成「方位写反」，掩盖它其实是臆造——
            # 112 是经理办公室，根本没有前台桌，必须报臆造。
            if noun not in invented:
                invented.append(noun)
            continue
        z = _nearest_zone(text, m.start(), m.end())
        acted = _has_action_near(text, m.start(), m.end())
        for c in cands:
            h = hits.setdefault(id(c), {"el": c, "zones": [], "acted": False})
            if z:
                h["zones"].append(z)
            h["acted"] = h["acted"] or acted

    for noun in invented:
        out.append({"code": "invented", "element": noun, "zone": "",
                    "msg": "提到了「%s」，但本镜场景图（%s）的规格清单里没有这件东西——"
                           "H3 会凭空造出来。要么删掉，要么先确认场景图里真有并补进规格"
                           % (noun, spec.get("title") or spec.get("server_index"))})

    for h in hits.values():
        el = h["el"]
        if not h["zones"]:
            if h["acted"]:
                out.append({"code": "no_anchor", "element": el.get("name"), "zone": "",
                            "msg": "「%s」参与了动作，全镜却没写它在画面哪一侧——"
                                   "按规格应写「%s%s」" % (el.get("name"), el.get("zone"), el.get("name"))})
            continue
        if any(_zone_class(z) == _zone_class(el.get("zone")) for z in h["zones"]):
            continue
        # 🔴 坐标覆盖判据（2026-12-05）：物件横跨多个三分位时，写它覆盖的任一侧都算对。
        #    107 落地窗 bbox 0.18→0.90，写「画面右侧落地窗前」是合理的（人站右侧那半边）。
        if any(_valid_bbox(el.get("bbox")) and zone_covered(el.get("bbox"), z, registered_zone=el.get("zone")) for z in h["zones"]):
            continue
        out.append({"code": "misplaced", "element": el.get("name"), "zone": h["zones"][0],
                    "msg": "「%s」写成了「%s」，但规格里它在「%s」——方位写反了，"
                           "H3 会把家具挪到另一边" % (el.get("name"), h["zones"][0], el.get("zone"))})
    return out


_ZONE_CLASS_SAMPLE = {"L": "画面左侧", "C": "画面正中", "R": "画面右侧"}


def build_zone_whitelist(spec):
    """场景清单 → 方位白名单：物件名 → 允许方位类集合 {L,C,R}。

    判据：登记 zone 所在类必入；bbox 真横跨（非擦边，复用 zone_covered 的
    registered_zone 判据）的类才入。清单外物件不在表内——即无白名单资格。
    """
    objects = {}
    for e in (spec or {}).get("elements") or []:
        zc = _zone_class(e.get("zone"))
        allowed = {zc} if zc else set()
        bbox = e.get("bbox")
        if _valid_bbox(bbox):
            for cls, word in _ZONE_CLASS_SAMPLE.items():
                if cls != zc and zone_covered(bbox, word, registered_zone=e.get("zone")):
                    allowed.add(cls)
        for k in [e.get("name")] + list(e.get("aliases") or []):
            if k:
                objects.setdefault(k, set()).update(allowed)
    return objects


def _front_back_pair(refs):
    """正向模板B（台前台后对话）：同家具一"前"一"后"站位，且至少一侧方位在白名单内。
    桌子的位置由合法那一侧锚定，另一侧是"人在桌侧"的站位描述，不构成另造家具。
    """
    sides = {}
    for noun, zc, side, in_wl in refs:
        if side:
            sides.setdefault(noun, {"front": [], "back": []})[side].append(in_wl)
    for v in sides.values():
        if v["front"] and v["back"] and (any(v["front"]) or any(v["back"])):
            return True
    return False


def audit_zone_whitelist(text, spec):
    """正向方位白名单准入——只放行清单白名单内的构图模板，越界即拦。

    合法模板（白名单）：
      A 单主体站位：家具方位须落在该物件登记白名单（登记 zone + 真横跨区）。
      B 台前台后对话：同家具一前一后站位、且至少一侧方位在白名单内（桌位被合法侧锚定）。

    堵的漏洞：旧 audit_text 按物件 any 汇总——「左侧大班台后」一处合法，就把同镜
    「右侧大班台前」一起放过；H3 在缺合法锚点的镜里据此另造一张桌（EP11 镜8/11/18）。
    本函数逐引用实例判、只认上面两种模板，孤立越界方位一律拦。
    """
    out = []
    if not text or not spec:
        return out
    wl = build_zone_whitelist(spec)
    refs = []
    for m in _NOUN_RE.finditer(text):
        noun = m.group(0)
        allowed = wl.get(noun)
        if not allowed:
            continue
        z = _nearest_zone(text, m.start(), m.end())
        zc = _zone_class(z) if z else ""
        tail = text[m.end():m.end() + 2]
        side = "front" if tail.startswith("前") else ("back" if tail.startswith("后") else "")
        refs.append((noun, zc, side, bool(zc and zc in allowed)))
    if _front_back_pair(refs):
        return out
    seen = set()
    for noun, zc, side, in_wl in refs:
        if not zc or in_wl:
            continue
        key = (noun, zc)
        if key in seen:
            continue
        seen.add(key)
        allowed = wl[noun]
        z = _ZONE_CLASS_SAMPLE.get(zc, zc)
        out.append({"code": "zone_not_whitelisted", "element": noun, "zone": z,
                    "msg": "「%s」写成了「%s」，但本场景清单给它的合法方位只有 %s，且本镜未构成"
                           "「一侧台前+一侧台后」的对话构图——越界方位会让 H3 另造一件。"
                           % (noun, z, "/".join(_ZONE_CLASS_SAMPLE[c] for c in sorted(allowed)))})
    return out


def scene_whitelist_brief(spec):
    """人读白名单卡：写任何镜头前先看这张卡，只能用卡里的物件+方位设计主体/动作。

    把场景清单从「事后校验」变成「事前输入」——程序写镜前强制 load 清单并播报本卡。
    """
    if not spec:
        return "（无场景清单）"
    wl = build_zone_whitelist(spec)
    lines = ["场景%s %s · 写作白名单卡" % (spec.get("server_index"), spec.get("title") or "")]
    state = {e.get("name"): e.get("state") for e in (spec.get("elements") or []) if e.get("name")}
    shown = set()
    for e in (spec.get("elements") or []):
        name = e.get("name")
        if not name or name in shown:
            continue
        shown.add(name)
        allowed = wl.get(name, set())
        zones = "/".join(_ZONE_CLASS_SAMPLE[c] for c in sorted(allowed)) or "（未登记方位）"
        st = state.get(name) or ""
        lines.append("  · %s → 合法方位 %s%s" % (name, zones, ("｜状态 " + st) if st else ""))
    empty = spec.get("empty_zones") or spec.get("empty_area") or []
    if empty:
        lines.append("  · 空区（摆放留白）：%s" % ("/".join(str(x) for x in empty)))
    return "\n".join(lines)


SECTION_NAMES = ("主体定义", "摘要", "延续分析", "详细描述", "整体音效", "非叙事音乐")


def split_sections(prompt):
    """把六段式提示词切成 {段名: 正文}。切不出来就整段当详细描述。"""
    txt = prompt or ""
    idx = {}
    for name in SECTION_NAMES:
        m = re.search(r"(?m)^\s*%s\s*$" % name, txt)
        if m:
            idx[name] = m.start()
    if not idx:
        return {"详细描述": txt}
    order = sorted(idx.items(), key=lambda kv: kv[1])
    out = {}
    for i, (name, pos) in enumerate(order):
        end = order[i + 1][1] if i + 1 < len(order) else len(txt)
        out[name] = txt[pos:end].split("\n", 1)[1] if "\n" in txt[pos:end] else ""
    return out


def audit_shot(shot, spec):
    """对一镜跑比对：摘要与详细描述**分开算**。

    为什么分开：摘要写「画面右侧桌后」、详细描述写「画面左侧大班台后」——两段都给了方位，
    合在一起看「至少有一处对」就放过去了，但模型看到的是两段互相矛盾的指令。
    分开算才能把这种自相矛盾揪出来。
    """
    secs = split_sections(shot.get("prompt") or "")
    out = []
    for name in ("摘要", "详细描述"):
        body = secs.get(name) or (shot.get("summary") if name == "摘要" else "")
        # 物件存在性 / 无锚点走 audit_text；方位合法性走白名单准入（逐实例、不汇总放行）。
        base = [o for o in audit_text(body, spec) if o["code"] != "misplaced"]
        wl_bad = audit_zone_whitelist(body, spec)
        for o in base + wl_bad:
            o = dict(o)
            o["section"] = name
            o["msg"] = "「%s」段：%s" % (name, o["msg"])
            out.append(o)
    body_all = " ".join((secs.get(n) or "") for n in ("摘要", "详细描述"))
    if re.search(r"走进|走过来|走进来|走出|走出去", body_all):
        ing = spec.get("ingress") or []
        if not ing:
            out.append({"code": "no_ingress", "section": "详细描述",
                        "msg": "「详细描述」段：本镜写了人物进出场，场景规格 %s 没有 ingress 出入口清单——先看场景图登记通道名、从哪一缘进、通到哪块地面，再写进场句"
                               % (spec.get("server_index") or spec.get("scene_id") or "?")})
        else:
            sides = set()
            for m in re.finditer(r"从画面(左侧|右侧|左缘|右缘)", body_all):
                sides.add("左" if "左" in m.group(1) else "右")
            ok_sides = set()
            for it in ing:
                ef = it.get("enter_from") or ""
                if "左" in ef:
                    ok_sides.add("左")
                if "右" in ef:
                    ok_sides.add("右")
            for sd in sorted(sides - ok_sides):
                out.append({"code": "ingress_side", "section": "详细描述",
                            "msg": "「详细描述」段：写了从画面%s侧进场，场景规格 ingress 里没有登记%s侧通道——照 ingress 登记的通道写，该侧被家具挡住或无纵深就换另一侧"
                                   % (sd, sd)})
    out += audit_door_action(body_all, spec)
    out += audit_seat_support(body_all, spec)
    out += audit_vacant_lock(secs.get("详细描述") or "", spec)
    out += audit_prop_state_lock(secs.get("详细描述") or "", spec)
    return out


_BLANK_STATE_RE = re.compile(r"无字|空白")
_PROP_TEXT_RE = re.compile(r"写着|印着|那行字|一行字|露出.{0,12}字|上面.{0,6}字|点着.{0,6}字")


def audit_prop_state_lock(text, spec):
    """按场景规格 elements[].state 锁住空白道具：规格写清无字的物件，不得凭空编造字迹文字。"""
    out = []
    blank = [it for it in (spec or {}).get("elements") or []
             if isinstance(it, dict) and _BLANK_STATE_RE.search(str(it.get("state") or ""))]
    if not blank:
        return out
    t = text or ""
    hits = [m.group(0) for m in _PROP_TEXT_RE.finditer(t)]
    if hits:
        idx = spec.get("server_index") or spec.get("scene_id") or "?"
        states = "；".join("%s：%s" % (it.get("name"), it.get("state")) for it in blank)
        out.append({"code": "prop_state_invented",
                    "section": "详细描述",
                    "msg": "「详细描述」段：写了「%s」，场景规格 %s 登记状态为「%s」——道具上没有登记这些字迹文字，不得无中生有"
                           % ("、".join(hits), idx, states)})
    return out


# ---- 出入口开合方向 / 坐姿承托物（2026-12-20 定，通用门禁）----
# 范式：场景规格 ingress 登记门时，写清 on_image（场景图上是否可见）与 swing（开合方向）；
# 提示词写门开合动作时，按登记的开合方向写；门在场景图外时，人物按「从画面外走进来」写。
# 坐姿：提示词写「坐在画面X…」时，该方位在规格里登记有座椅（椅/座/沙发/卡座/凳）。
_DOOR_ACT_RE = re.compile(
    r"(?:大门|双开门|玻璃门|门)(?:从中间向两侧|向两侧|向内|向外|朝内|朝外|朝左|朝右|向左|向右)?(?:打开|推开|拉开|关上|合上|开启|关起)")
_SEAT_WORDS = ("椅", "座", "沙发", "卡座", "凳", "座位")
_SIT_RE = re.compile(r"坐在\s*(?:<Subject \d+>\s*的\s*)?画面(正中|左侧|右侧)")


def _dir_tokens(s):
    s = str(s or "")
    toks = set()
    if "两侧" in s:
        toks.add("两侧")
    if any(k in s for k in ("向内", "朝内", "向画面内", "朝画面内")):
        toks.add("内")
    if any(k in s for k in ("向外", "朝外", "向画面外", "朝画面外")):
        toks.add("外")
    if any(k in s for k in ("向左", "朝左", "向画面左", "朝画面左")):
        toks.add("左")
    if any(k in s for k in ("向右", "朝右", "向画面右", "朝画面右")):
        toks.add("右")
    return toks


def _is_door_ingress(it):
    return ("门" in str(it.get("name") or "")) or ("门" in str(it.get("id") or ""))


def audit_door_action(text, spec):
    """提示词里的门开合动作必须与 ingress 登记一致（通用门禁，返回 [{code,msg}]）。"""
    out = []
    m = _DOOR_ACT_RE.search(text or "")
    if not m:
        return out
    ing = [it for it in (spec.get("ingress") or []) if _is_door_ingress(it)]
    idx = spec.get("server_index") or spec.get("scene_id") or "?"
    if not ing:
        out.append({"code": "door_unregistered",
                    "msg": "「详细描述」段：写了门开合动作「%s」，场景规格 %s 的 ingress 没有登记门通道——先对着场景图登记门的 on_image 与 swing，再写门动作"
                           % (m.group(0), idx)})
        return out
    door = ing[0]
    if door.get("on_image") is False:
        out.append({"code": "door_off_image",
                    "msg": "「详细描述」段：写了门开合动作「%s」，但场景规格 %s 登记该门 on_image=false（场景图上看不到这扇门）——人物按「从画面外走进来」写进场，门动作交给画外交代"
                           % (m.group(0), idx)})
        return out
    swing = str(door.get("swing") or "")
    if not swing:
        out.append({"code": "door_no_swing",
                    "msg": "「详细描述」段：写了门开合动作「%s」，场景规格 %s 的门 ingress 缺 swing（开合方向）——对着场景图登记 swing（如「向两侧平移滑开」「向画面内推开」）后再写"
                           % (m.group(0), idx)})
        return out
    want, got = _dir_tokens(swing), _dir_tokens(m.group(0))
    if want and got and not (want & got):
        out.append({"code": "door_swing_mismatch",
                    "msg": "「详细描述」段：门开合方向「%s」与场景规格 %s 登记的 swing「%s」不一致——照 swing 登记的方向写开门动作"
                           % (m.group(0), idx, swing)})
    return out


def audit_seat_support(text, spec):
    """提示词写「坐在画面X…」时，该方位规格里须登记座椅（通用门禁，返回 [{code,msg}]）。"""
    out = []
    els = (spec or {}).get("elements") or []
    idx = spec.get("server_index") or spec.get("scene_id") or "?"
    for m in _SIT_RE.finditer(text or ""):
        zone = m.group(1)
        ok = False
        for e in els:
            nm = str(e.get("name") or "")
            al = " ".join(str(x) for x in (e.get("aliases") or []))
            if not any(w in nm or w in al for w in _SEAT_WORDS):
                continue
            ez = _zone_class(e.get("zone") or "")
            if not ez:
                b = e.get("bbox")
                if _valid_bbox(b):
                    ez = _zone_class(zone_of_bbox(b))
            if ez and ez == _zone_class("画面" + zone):
                ok = True
                break
        if not ok:
            out.append({"code": "seat_unregistered",
                        "msg": "「详细描述」段：写了「坐在画面%s…」，场景规格 %s 该方位没有登记座椅——先对着场景图把座椅（椅/座/沙发/卡座/凳）登记进 elements，再写坐姿；没有座椅就改成站姿"
                               % (zone, idx)})
    return out


# ---- 空位锁空（2026-12-21 定，通用门禁）----
# 场景规格 `vacant` 登记常空座位/空区（{name, say}）；中景及以上建场句没写空置声明即拦——
# 否则模型会自行给空座补人物入画。
_VACANT_SAY_RE = re.compile(r"空着|空椅|空座|空位|无人|没人坐|没有人")
_SIZE_WORD_RE = re.compile(r"大特写|特写|中近景|中全景|近景|中景|全景|远景")
_WIDE_SIZES = ("中景", "中全景", "全景", "远景")


def audit_vacant_lock(text, spec):
    """中景及以上建场句须声明常空座位为空（返回 [{code,msg}]）。"""
    out = []
    vac = [it for it in (spec or {}).get("vacant") or []
           if isinstance(it, dict) and str(it.get("name") or "").strip()]
    if not vac:
        return out
    t = text or ""
    m = _SIZE_WORD_RE.search(t)
    if not m or m.group(0) not in _WIDE_SIZES:
        return out
    if _VACANT_SAY_RE.search(t):
        return out
    idx = spec.get("server_index") or spec.get("scene_id") or "?"
    say = "，".join(str(it.get("say") or "") for it in vac)
    out.append({"code": "vacant_unlocked",
                "msg": "「详细描述」段：本镜是%s，场景规格 %s 登记了常空座位（%s），建场句没写空置声明——"
                       "模型会自行给空座补人物入画。按 vacant 登记的 say 口径写明本镜这些座位空着（%s）"
                       % (m.group(0), idx, "、".join(str(it.get("name")) for it in vac), say)})
    return out


def gate_design_from_specs(shots, series_root, verbose=True):
    """🔴 写镜/提交前的强制前置门禁：任何镜头必须先读该场景登记清单，再按清单编排。

    用户规规矩（2026-12-11）：写任何设计、任何场景之前，必须先读取场景的信息清单，
    再严格按清单里登记的物件/方位/状态编排镜头——程序写死，不靠人记得读。

    程序做的三件硬事：
      1. 逐镜按 `shot['scene']` 强制 load 规格（读清单这个动作由程序执行，无法跳过）；
      2. 规格不存在 / `verified_at` 为空（没对着成图核对过）→ 硬拦，核对成图并补齐 `verified_at` 后再设计这一镜；
      3. 把清单元素+方位作为唯一合法集，逐镜跑 audit_shot（臆造/错方位/擦边/无锚点全拦）。

    返回 `problems` 列表，空=合规。每镜的 `scene_spec` / `scene_elements` 回填到 shot，
    供后续门禁与作者对照——「本镜只能写清单里这些物件」。
    """
    problems = []
    for sh in (shots or []):
        no = sh.get("no", "?")
        ref = sh.get("scene")
        idx = index_of_ref(ref)
        spec = load_spec(series_root, idx) if idx else None
        sh["scene_spec"] = spec
        sh["scene_elements"] = furniture_names(spec) if spec else []
        sh["scene_whitelist"] = build_zone_whitelist(spec) if spec else {}
        if not spec:
            problems.append("镜%s 场景 %s 没有登记清单（%s）——先做规格再设计镜头"
                            % (no, ref, spec_path(series_root, idx) if idx else "无法解析场景号"))
            continue
        if not (spec.get("provenance") or {}).get("verified_at"):
            problems.append("镜%s 场景 %s 清单 verified_at 为空——没对着成图核对过的清单不算数"
                            % (no, ref))
            continue
        for o in audit_shot(sh, spec):
            problems.append("镜%s %s" % (no, o["msg"]))
        idx_used = idx
        if idx_used:
            for o in side_check(spec):
                problems.append("场景%03d 清单坐标自洽：%s" % (idx_used, o["msg"]))
    if verbose:
        specs_seen = {}
        for s in (shots or []):
            key = index_of_ref(s.get("scene"))
            if key and key not in specs_seen and s.get("scene_spec"):
                specs_seen[key] = s["scene_spec"]
        print("[场景清单·先读后写] 本集写作白名单卡（只准用卡内物件+方位）：")
        for key in sorted(specs_seen):
            print(scene_whitelist_brief(specs_seen[key]))
        if problems:
            print("[场景清单·先读后写] 不通过 %d 项：" % len(problems))
            for p in problems[:40]:
                print("  -", p)
        else:
            print("[场景清单·先读后写] 全绿：%d 镜逐镜读取清单并按白名单编排（场景 %s）"
                  % (len(shots or []), ",".join("%03d" % i for i in sorted(specs_seen))))
    return problems


def furniture_names(spec):
    """给门禁用的扁平清单：家具 / 陈设 / 结构 / 光源 四类物件名。

    道具类（人物手里拿着、随身带进画面的东西：照片、纸页、笔）不列入——
    它们不是场景自带的，列进来会把「主角掏出一张照片」误判成臆造。
    """
    out = []
    for e in (spec or {}).get("elements") or []:
        if e.get("category") in ("家具", "陈设", "结构", "光源"):
            out.append(e.get("name"))
    return out


# ------------------------------------------------------------------ 从提示词解析（路径①）

def parse_from_prompt(prompt, index=0, title=""):
    """从场景生成提示词抽物件草稿：找名词 + 就近方位，标注 confidence=low（待看图核对）。"""
    spec = blank_spec(index, title=title)
    spec["provenance"]["method"] = "prompt"
    spec["provenance"]["prompt_excerpt"] = (prompt or "")[:800]
    seen = set()
    for m in _NOUN_RE.finditer(prompt or ""):
        noun = m.group(0)
        if noun in seen:
            continue
        # 「桌面 / 桌沿 / 桌上」都是「桌」的派生，按主名登记
        canon = noun
        for k in ("大班台", "前台桌", "办公桌", "餐桌", "圆桌", "桌子"):
            if k in noun:
                canon = k
                break
        if canon in seen:
            continue
        seen.add(canon)
        z = _nearest_zone(prompt, m.start(), m.end(), before=14, after=8) or "画面正中"
        el = make_element(canon, _norm_zone(z), category=_guess_category(canon))
        el["confidence"] = "low"
        el["source"] = "prompt"
        spec["elements"].append(el)
    spec["provenance"]["verified_at"] = ""
    return spec


def _guess_category(noun):
    if noun in ("落地窗", "窗", "门", "屏风", "隔断"):
        return "结构"
    if noun in ("台灯", "落地灯", "吊灯", "顶灯"):
        return "光源"
    if noun in ("挂画", "绿植", "花盆", "鱼缸", "监控屏", "屏墙", "监控墙"):
        return "陈设"
    return "家具"


def merge_patch(spec, patch):
    """把看图核对后的补正合并进规格：elements 按 name 对齐，patch 里的字段覆盖旧值。"""
    spec = json.loads(json.dumps(spec))
    by_name = {e.get("name"): e for e in spec.get("elements") or []}
    keep = []
    for e in patch.get("elements") or []:
        old = by_name.get(e.get("name"))
        if old:
            old.update(e)
            old["source"] = "prompt+vision"
            keep.append(old)
            by_name.pop(e.get("name"), None)
        else:
            e.setdefault("id", _slug(e.get("name") or "el"))
            e["source"] = "vision"
            keep.append(e)
    # patch 里没提到的旧物件：默认保留（看图确认图里确实有），除非 patch 显式 drop
    for name, e in by_name.items():
        if name not in (patch.get("drop") or []):
            keep.append(e)
    spec["elements"] = keep
    for k in ("light", "view", "empty_areas", "notes", "title", "image", "server_rel", "scene_id"):
        if k in patch:
            spec[k] = patch[k]
    prov = spec.setdefault("provenance", {})
    prov["method"] = "prompt+vision" if prov.get("prompt_excerpt") else "vision"
    prov["verified_at"] = patch.get("verified_at") or datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    prov["verified_by"] = patch.get("verified_by") or "agent"
    return spec


# ------------------------------------------------------------------ 人读版 + 登记

def render_md(specs, series_name=""):
    lines = ["# 场景规格说明（Scene Spec）", ""]
    if series_name:
        lines += ["> 系列：%s" % series_name, ">"]
    lines += ["> 每张场景图登记「图上实际有什么、各在画面哪一侧」。**写分镜提示词前先读这一份**："
              "只写清单里有的物件，方位照规格写。门禁会拿提示词比对本表，清单外物件（臆造）与方位写反都会被拦。", ""]
    lines.append("| 序号 | 场景 | 物件数 | 核对时间 | 规格文件 |")
    lines.append("|---|---|---|---|---|")
    for s in specs:
        lines.append("| %03d | %s | %d | %s | `%03d.json` |" % (
            s["server_index"], s.get("title") or "-", len(s.get("elements") or []),
            (s.get("provenance") or {}).get("verified_at") or "**未核对**", s["server_index"]))
    lines.append("")
    for s in specs:
        lines.append("## %03d %s" % (s["server_index"], s.get("title") or ""))
        lines.append("")
        lgt = s.get("light") or {}
        if lgt:
            lines.append("- 光调：%s" % "；".join("%s=%s" % (k, v) for k, v in lgt.items()))
        prov = s.get("provenance") or {}
        lines.append("- 来源：%s ｜ 核对：%s ｜ 方式：%s"
                     % (prov.get("method") or "-", prov.get("verified_at") or "**未核对**",
                        prov.get("verified_by") or "-"))
        if s.get("notes"):
            lines.append("- 备注：%s" % s["notes"])
        lines.append("")
        lines.append("| 物件 | 类别 | 方位 | 景深 | 朝向 | 坐标 bbox (x0,y0,x1,y1) | 可交互点 | 占比 | 图上状态 |")
        lines.append("|---|---|---|---|---|---|---|---|---|")
        for e in s.get("elements") or []:
            b = e.get("bbox")
            btxt = ",".join("%.2f" % float(v) for v in b) if _valid_bbox(b) else "—"
            ap = anchor_point(e)
            aptxt = "(%.2f,%.2f)" % (ap[0], ap[1]) if ap else "—"
            occ = "%.2f" % bbox_occupancy(b) if _valid_bbox(b) else "—"
            flag = "（出画）" if _valid_bbox(b) and is_offframe(b) else ""
            lines.append("| %s | %s | %s | %s | %s | %s%s | %s | %s | %s |" % (
                e.get("name"), e.get("category"), e.get("zone"), e.get("depth") or "",
                e.get("facing") or "", btxt, flag, aptxt, occ, e.get("state") or ""))
        if s.get("empty_areas"):
            lines.append("")
            lines.append("**空场区**（可放人、可走位）：%s" % "；".join(s["empty_areas"]))
        lines.append("")
    return "\n".join(lines)


def register(series_root, manifest_path=None):
    """把规格登记进交付清单（scenes_manifest.json 的 scene_specs）。"""
    specs = []
    for p in sorted(glob.glob(os.path.join(spec_root(series_root), "*.json"))):
        with open(p, encoding="utf-8") as f:
            specs.append(json.load(f))
    mp = manifest_path or os.path.join(series_root, "scenes_manifest.json")
    m = {}
    if os.path.exists(mp):
        with open(mp, encoding="utf-8") as f:
            m = json.load(f)
    m["scene_specs"] = {
        "%03d" % s["server_index"]: {
            "title": s.get("title") or "",
            "image": s.get("image") or s.get("server_rel") or "",
            "elements": len(s.get("elements") or []),
            "bbox_count": sum(1 for e in (s.get("elements") or []) if _valid_bbox(e.get("bbox"))),
            "verified_at": (s.get("provenance") or {}).get("verified_at") or "",
            "spec": os.path.join(SPEC_DIRNAME, "%03d.json" % s["server_index"]).replace("\\", "/"),
        } for s in specs
    }
    m["scene_specs_updated"] = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with open(mp, "w", encoding="utf-8") as f:
        json.dump(m, f, ensure_ascii=False, indent=2)
    return mp, len(specs)


def render_all(series_root, series_name=""):
    specs = []
    for p in sorted(glob.glob(os.path.join(spec_root(series_root), "*.json"))):
        with open(p, encoding="utf-8") as f:
            specs.append(json.load(f))
    out = os.path.join(spec_root(series_root), "场景规格说明.md")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        f.write(render_md(specs, series_name))
    return out


# ------------------------------------------------------------------ CLI

def main(argv=None):
    ap = argparse.ArgumentParser(description="场景规格说明：清单 + 空间方位 + 门禁比对")
    sub = ap.add_subparsers(dest="cmd")

    p1 = sub.add_parser("init", help="从场景生成提示词解析出规格草稿")
    p1.add_argument("--root", required=True)
    p1.add_argument("--index", required=True, type=int)
    p1.add_argument("--title", default="")
    p1.add_argument("--prompt-file", default="")
    p1.add_argument("--prompt", default="")
    p1.add_argument("--image", default="")

    p2 = sub.add_parser("verify", help="看图核对后把补正合并进规格")
    p2.add_argument("--root", required=True)
    p2.add_argument("--index", required=True, type=int)
    p2.add_argument("--patch", required=True, help="补正 JSON 文件")

    p3 = sub.add_parser("show", help="打印规格")
    p3.add_argument("--root", required=True)
    p3.add_argument("--index", required=True, type=int)

    p4 = sub.add_parser("md", help="生成人读版 场景规格说明.md")
    p4.add_argument("--root", required=True)
    p4.add_argument("--series-name", default="")

    p5 = sub.add_parser("check", help="拿一段提示词比对规格")
    p5.add_argument("--root", required=True)
    p5.add_argument("--index", required=True, type=int)
    p5.add_argument("--text", default="")
    p5.add_argument("--text-file", default="")

    p6 = sub.add_parser("register", help="登记进交付清单 scenes_manifest.json")
    p6.add_argument("--root", required=True)
    p6.add_argument("--manifest", default="")

    p7 = sub.add_parser("audit-all", help="全场景库体检：一场景一文件 + 结构合法 + 信息详尽 + 已看图核对")
    p7.add_argument("--root", required=True)

    a = ap.parse_args(argv)
    if not a.cmd:
        ap.print_help()
        return 1

    if a.cmd == "init":
        text = a.prompt
        if a.prompt_file and os.path.exists(a.prompt_file):
            with open(a.prompt_file, encoding="utf-8") as f:
                text = f.read()
        spec = parse_from_prompt(text, a.index, a.title)
        spec["image"] = a.image
        p = save_spec(a.root, spec)
        print("[init] 草稿 -> %s（%d 件物件，verified_at 为空＝还没看图核对，门禁不算数）"
              % (p, len(spec["elements"])))
        for e in spec["elements"]:
            print("   - %s（%s/%s）" % (e["name"], e["zone"], e["depth"]))
        return 0

    if a.cmd == "verify":
        spec = load_spec(a.root, a.index)
        if not spec:
            raise SystemExit("没有 %03d 的规格，先跑 init" % a.index)
        with open(a.patch, encoding="utf-8") as f:
            patch = json.load(f)
        spec = merge_patch(spec, patch)
        bad = validate_spec(spec) + audit_completeness(spec)
        p = save_spec(a.root, spec)
        print("[verify] -> %s（%d 件物件）" % (p, len(spec["elements"])))
        for x in bad:
            print("   ✗", x)
        return 1 if bad else 0

    if a.cmd == "show":
        spec = load_spec(a.root, a.index)
        if not spec:
            raise SystemExit("没有 %03d 的规格" % a.index)
        print(render_md([spec]))
        for x in validate_spec(spec) + audit_completeness(spec):
            print("✗", x)
        return 0

    if a.cmd == "md":
        p = render_all(a.root, a.series_name)
        print("[md] ->", p)
        return 0

    if a.cmd == "check":
        spec = load_spec(a.root, a.index)
        if not spec:
            raise SystemExit("没有 %03d 的规格" % a.index)
        text = a.text
        if a.text_file:
            with open(a.text_file, encoding="utf-8") as f:
                text = f.read()
        out = audit_text(text, spec)
        if not out:
            print("✓ 与场景规格一致")
            return 0
        for o in out:
            print("✗ [%s] %s" % (o["code"], o["msg"]))
        return 1

    if a.cmd == "register":
        mp, n = register(a.root, a.manifest or None)
        print("[register] %d 份规格 -> %s" % (n, mp))
        return 0

    if a.cmd == "audit-all":
        specs = []
        for p in sorted(glob.glob(os.path.join(spec_root(a.root), "*.json"))):
            with open(p, encoding="utf-8") as f:
                specs.append(json.load(f))
        bad_total = 0
        for s in specs:
            bad = validate_spec(s) + audit_completeness(s)
            if bad:
                bad_total += len(bad)
                print("✗ %03d %s" % (s.get("server_index", 0), s.get("title") or ""))
                for x in bad:
                    print("     -", x)
        print("[audit-all] %d 份规格（每场景独立文件），%d 项不合格" % (len(specs), bad_total))
        return 1 if bad_total else 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
