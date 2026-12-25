# -*- coding: utf-8 -*-
"""MV 场景验收（Scene Audit）—— 设计期 + 生成后两道验收，产物落项目目录。

为什么要有它（2026-12-12 用户定）：
    生成的场景图"空间位置与人物放进去明显冲突"（人悬浮、透视打架、站不住），
    但此前的链只验提示词格式，**没人验场景本身**。根因三条，都是可判定的：
      ① 场景图宽高比与 multiref 画布不一致（1.92 vs 1.667）→ 注入后被压扁，地平线漂移；
      ② 场景 img 是俯视航拍、act 却是平视站立 → 透视自相矛盾（场景3 尘世俯瞰）；
      ③ 场景无落脚面（云海/暗剪影），人物站上去必然悬空（场景4 星夜、场景5 乱云）。
    这三条靠规范约束不住，故固化进程序：设计完先验、出图后再验，不通过不许进提示词。

两类验收（分工明确，都能固化成门禁）：
    A 设计期 `audit_design`：纯文本 + 项目尺寸，生图前跑。判无主角场景铁律（排除"无任何人物"这类否定式，
      群演 / NPC / 其他非主角角色放行）、视角与人物冲突、落脚面缺失、相邻场景时段/承接元素断裂、场景图比例与画布不符。
    B 生成后 `audit_generated`：图像尺寸 + 规格文件 + 相邻场景衔接耦合。看图只判三件事（2026-12-12 用户定，
      从原五项收敛而来）：**人物容身是否合理**（能否站、站哪儿、透视对不对得上）、**图上是否混入主角 / 需绑定角色参考图的角色**
      （群演 / NPC / 其他非主角角色 / 路人 / 生活气息元素属合法环境元素），
      **成图与提示词是否一致**（该出现的元素缺席、或长了没要的东西=写偏）。语义项无法用通用图像统计
      可靠判定（实测误判率极高），故由 agent 多模态看图后写入规格 `image_audit`，程序据此硬门禁：
      没核对过、有任一项 false，一律拦。衔接耦合不占看图负担，走文本层（transition.bridge + 相邻时段）。

规格文件：`<项目根>/assets/场景规格/<NNN>.json`，与 `图片/场景N.png` 一一对应（号从 1 起）。
人读验收表：`<项目根>/场景验收表.md`。

命令行：
    python -X utf8 scene_audit.py --root <项目根> --design          # 只跑设计期
    python -X utf8 scene_audit.py --root <项目根> --generated       # 只跑生成后
    python -X utf8 scene_audit.py --root <项目根>                   # 两道都跑 + 出验收表
"""
import argparse
import glob
import json
import datetime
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

SPEC_VERSION = 1
SPEC_DIRNAME = os.path.join("assets", "场景规格")

# 🔴 场景图是**独立的一套画幅**，与成片尺寸解耦（2026-12-12 用户定）：
#   横屏 1920×1080、竖屏 1080×1920，按项目横竖屏选。成片多少（1280×768 / 768×432…）不参与场景图。
STANDARD_LAND = (1920, 1080)   # 16:9
STANDARD_PORT = (1080, 1920)   # 9:16
# multiref 公共件生成时的中间画布（见 fxai-audio-video MULTIREF_SIZE）：
# 只用于提示「场景图注入后会被等比适配」，不作场景图的合格标准。
CANVAS_LAND = (1280, 768)
CANVAS_PORT = (768, 1280)
ASPECT_TOL = 0.02           # 宽高比容差 2%：超过就会把场景压/裁到看得见的程度

# ---------------- 白名单（2026-12-12 用户定：门禁一律走白名单，黑名单只做辅助识别） ----------------
# ① 画幅白名单就是 STANDARD_LAND / STANDARD_PORT 这两个尺寸，没有第三种
# ② 视角白名单：要放人物的场景只许平视；俯视/仰视属越界（由自动裁决器改写）
ALLOWED_VIEW_FOR_PERSON = ("flat",)
# ④ 规格文件字段白名单：顶层 + 子块，多一个字段都不认（防 schema 漂移、防塞私有结论）
SPEC_FIELDS = ("spec_version", "scene_index", "title", "image", "img_prompt",
               "view", "light", "stand_area", "elements", "transition",
               "image_audit", "provenance")
SPEC_SUBFIELDS = {
    "view": ("bird", "low", "stand_act"),
    "light": ("time", "dir", "raw"),
    "stand_area": ("present_words", "surface", "zone"),
    "transition": ("from", "bridge", "reason"),
    "image_audit": ("person_fit", "no_person", "prompt_match", "mismatch",
                    "fit_reason", "notes", "verified_at", "verified_by"),
    "provenance": ("method", "verified_at"),
}
# ⑤ 看图结论只许三态；核对人只许两种身份
AUDIT_VERDICT = (True, False, None)
VERIFIED_BY = ("agent", "human")
# ⑥ 人物必须能站住：落脚面白名单（缺了按场景意象自动补，不靠人拍板）
FOOT_MAP = (
    ("云", "脚下云面凝实成浅白台面，人物可稳稳立足"),
    ("雾", "脚下云面凝实成浅白台面，人物可稳稳立足"),
    ("星", "脚下云层凝成浅白平台，人物可稳稳立足"),
    ("月", "脚下云层凝成浅白平台，人物可稳稳立足"),
    ("山", "脚下岩面平整开阔，人物可稳稳立足"),
    ("峰", "脚下岩面平整开阔，人物可稳稳立足"),
    ("崖", "脚下岩面平整开阔，人物可稳稳立足"),
    ("水", "脚下水面凝出浅色石台，人物可稳稳立足"),
    ("湖", "脚下水面凝出浅色石台，人物可稳稳立足"),
    ("河", "脚下水面凝出浅色石台，人物可稳稳立足"),
    ("海", "脚下水面凝出浅色石台，人物可稳稳立足"),
    ("雪", "脚下雪面平整压实，人物可稳稳立足"),
    ("沙", "脚下沙面平缓，人物可稳稳立足"),
    ("草", "脚下草地平整，人物可稳稳立足"),
)
FOOT_DEFAULT = "脚下地面平整开阔，人物可稳稳立足"

# 俯视/航拍 → 平视改写白名单（长词在前，逐条替换；改完仍缺平视锚点则追加锚句）
FLATTEN_MAP = (
    ("从万丈高空俯瞰", "立于云端高处平视"),
    ("自高空向下俯行", "沿云层平飞向前"),
    ("从高空向下俯瞰", "平视远方"),
    ("高空向下俯行", "平飞向前"),
    ("从高空向下", "平视向前"),
    ("自上向下", "平视向前"),
    ("垂直向下", "平视向前"),
    ("向下俯行", "平飞向前"),
    ("俯行", "平飞"),
    ("从上方俯瞰", "从侧方平视"),
    ("从上方俯视", "从侧方平视"),
    ("从上方俯", "从侧方平视"),
    ("上帝视角", "平视视角"),
    ("鸟瞰", "平视远望"),
    ("俯瞰", "平视前方"),
    ("俯视", "平视"),
    ("航拍", "平视机位"),
    ("航摄", "平视机位"),
)
# 改完 img 里必须能读到的「平视锚点」，缺则补一句，保证多参考注入时人与地同一透视系
FLAT_ANCHOR = "平视机位，视线与人物胸口同高，地平线横向延展"
FLAT_ANCHOR_KEYS = ("平视", "平飞", "视线与人物胸口同高")

# ---------------- 词表（全部来自真实素材识别，不是拍脑袋） ----------------

# 主角/需绑定角色参考图的角色词：img 里出现即违反无主角场景铁律。**不含"人物"本身**（"无任何人物"这种否定式会误报）。
PERSON_WORDS = ("一位", "一个女子", "一个男子", "一名女子", "一名男子", "女子", "男子",
                "少女", "少年", "老者", "人身", "人影", "面孔", "身着", "身穿",
                "衣袍", "发丝", "长发", "背影", "侧脸", "她", "他",
                "主角", "女主", "男主")
# 非主角人物白名单：群演 / NPC / 剧情需要的其他角色 / 路人等按实际需要可入场景图；
# 先从判定文本抹掉，防"一位路人""其他角色"被"一位""角色"命中。
BG_ACTOR_RE = re.compile(
    r"(?:一位|一名|一个|几位|几名|数名|一群|几群|数群)?"
    r"(?:[男女老幼少青]?)*(?:其他角色|NPC|配角|群众演员|群演|群众|人群|路人|行人|"
    r"顾客|客人|宾客|观众|游客|村民|食客|摊贩|白领|职员|工人|学生|市民|乘客|旅客|人影)", re.I)
# 否定上下文：抹掉后再判主角词，勿把"空镜，无任何人物"当成有主角
PERSON_NEG = ("无任何人物", "没有任何人物", "不含人物", "无人物", "没有人物",
              "空镜", "无人", "空场景", "无人迹")

# 俯视/航拍词：这类视角放不了平视站立的人（场景3 根因）
BIRD_WORDS = ("俯瞰", "俯视", "鸟瞰", "航拍", "航摄", "自高空", "从高空", "自上向下",
              "向下俯行", "俯行", "垂直向下", "从上方俯", "高空向下", "上帝视角")
# 仰视词：与平视人物同框也别扭，给 WARN
LOW_WORDS = ("仰视", "从下往上", "自下而上", "低角度仰拍")

# 站立/坐：act 里这些词说明人物要"站住"，必须给他落脚面
STAND_WORDS = ("立于", "站立", "站在", "站定", "踏步", "踏在", "坐在", "坐于", "盘坐", "跪坐")

# 落脚面：画面里必须有的"能站人的面"
GROUND_WORDS = ("地面", "大地", "石径", "小径", "小路", "山巅", "峰顶", "岩石", "崖",
                "水面", "湖面", "海面", "雪地", "台阶", "平台", "天台", "岸",
                "云端", "云海", "云面", "云层之上", "云上", "山脊", "沙", "草地",
                "山道", "土路", "黄土路", "路面", "井台", "井沿", "石阶", "石台", "石面",
                "泥地", "泥土", "崖边", "山路")

# 承重面白名单：真能站人的面（"云端""云层之下"这类只表达高度/背景，不承重，不在内）
REAL_GROUND = ("地面", "大地", "石径", "小径", "小路", "山巅", "峰顶", "岩石", "崖",
               "水面", "湖面", "海面", "雪地", "台阶", "平台", "天台", "岸",
               "云面", "云海", "云层之上", "山脊", "沙地", "草地", "可稳稳立足",
               "山道", "土路", "黄土路", "路面", "井台", "井沿", "石阶", "石台", "石面",
               "泥地", "泥土", "崖边", "山路")
# 虚面：剪影/暗块/只剩轮廓无法承重（"云层之下"是背景景深，不作虚面判据）
SUREAL_GROUND = ("剪影", "暗影", "只剩轮廓")

# 时段：相邻场景跳时段必须有转场理由（previz 01册「时段锁定」）
TIME_BUCKETS = {
    "破晓": ("破晓", "黎明", "晨曦", "晨光初", "拂晓", "日出前"),
    "清晨": ("清晨", "早晨", "晨", "上午"),
    "白天": ("正午", "白天", "日间", "午", "晴空烈"),
    "黄昏": ("黄昏", "落日", "夕阳", "暮色", "傍晚", "晚霞"),
    "夜": ("夜", "星夜", "星空", "月夜", "深夜", "月光", "银河", "星斗"),
}

# 主光方向：相邻场景不得翻 180°（previz 01册「光向基准」）
LIGHT_DIRS = {
    "左": ("左侧光", "左光", "光从左侧", "左前方光", "左侧逆光"),
    "右": ("右侧光", "右光", "光从右侧", "右前方光", "右侧逆光"),
    "逆": ("逆光", "背光"),
    "正": ("正面光", "顺光", "顶光", "平光"),
}

# 实体道具词：act 真用手拿/用的物件。用了却既没画进场景图、也没登记独立参考图 = 悬空交互
HAND_PROPS = ("剑", "箫", "笛", "琴", "伞", "灯", "烛", "杯", "盏", "扇",
              "纸笺", "书卷", "舟", "棋盘", "玉佩", "铃", "花枝")

# 承接元素（转场桥接意象）：相邻不同场景至少要共享一类，否则算硬切
BRIDGE_TAGS = {
    "云": ("云", "雾", "岚", "霭"),
    "山": ("山", "峰", "峦", "脊", "崖"),
    "光": ("光", "阳", "日", "霞", "辉", "金"),
    "天": ("天", "空", "穹"),
    "水": ("水", "河", "湖", "江", "海"),
    "尘世": ("城郭", "尘世", "人间", "灯火", "楼"),
    "月星": ("月", "星", "银"),
}


# ------------------------------------------------------------------ 解析

def _strip_neg(text):
    s = str(text or "")
    for w in PERSON_NEG:
        s = s.replace(w, "　")
    return s


def _strip_bg_actors(text):
    return BG_ACTOR_RE.sub("　", str(text or ""))


def _hits(text, words):
    return [w for w in words if w in str(text or "")]


def _time_bucket(text):
    s = str(text or "")
    for bucket, words in TIME_BUCKETS.items():
        if any(w in s for w in words):
            return bucket
    return ""


def _light_dir(text):
    s = str(text or "")
    for d, words in LIGHT_DIRS.items():
        if any(w in s for w in words):
            return d
    return ""


def _bridge_tags(text):
    s = str(text or "")
    return {tag for tag, words in BRIDGE_TAGS.items() if any(w in s for w in words)}


def parse_scene_pool(md_path):
    """解析 `场景素材.md`：## 素材 N｜标题 + img/sdesc/cam/camf/act。"""
    if not os.path.isfile(md_path):
        return []
    with open(md_path, encoding="utf-8") as f:
        txt = f.read()
    out = []
    for blk in re.split(r"\n## 素材\s*", txt)[1:]:
        lines = blk.splitlines()
        if not lines:
            continue
        head = lines[0].strip()
        m_head = re.match(r"(\d+)\s*[｜|]\s*(.+)", head)
        if not m_head:
            continue
        sc = {"index": int(m_head.group(1)), "title": m_head.group(2).strip()}
        for ln in lines[1:]:
            m = re.match(r"\s*-\s*(img|sdesc|cam|camf|act)\s*[:：]\s*(.*)$", ln)
            if m:
                sc[m.group(1)] = m.group(2).strip()
        out.append(sc)
    return out


def parse_prompt_md(md_path):
    """解析 `场景提示词.md`：## 场景N · 标题 → {index: 实际送入提示词}。"""
    if not os.path.isfile(md_path):
        return {}
    with open(md_path, encoding="utf-8") as f:
        txt = f.read()
    out = {}
    for blk in re.split(r"\n##\s*场景\s*", txt)[1:]:
        m = re.match(r"(\d+)\s*[·・.]?\s*([^\n]*)", blk)
        if not m:
            continue
        idx = int(m.group(1))
        # 取引言块（> ...）作为实际提示词
        quoted = [ln.lstrip("> ").strip() for ln in blk.splitlines() if ln.strip().startswith(">")]
        out[idx] = "\n".join(quoted) if quoted else blk
    return out


def view_kind(text):
    """场景视角归类：bird=俯视/航拍、low=仰视、flat=平视（白名单三值）。"""
    s = str(text or "")
    if any(w in s for w in BIRD_WORDS):
        return "bird"
    if any(w in s for w in LOW_WORDS):
        return "low"
    return "flat"


def flatten_view(text):
    """把俯视/航拍/仰视改写成平视（白名单逐条替换，幂等）。返回 (新文本, 改过?)。

    裁决规则（写死，不交给人选）：**动作链优先于运镜**。act 承载剧情动作，跨镜还要续接；
    img/cam 只是表现手段、无外部依赖。所以冲突时一律改视角，保留动作。
    """
    s = str(text or "")
    if view_kind(s) == "flat":
        return s, False
    old = s
    for a, b in FLATTEN_MAP:
        s = s.replace(a, b)
    s = s.replace("仰视", "平视").replace("从下往上", "平视").replace("自下而上", "平视") \
         .replace("低角度仰拍", "平视机位")
    if not any(k in s for k in FLAT_ANCHOR_KEYS):
        s = s.rstrip("。. ") + "。" + FLAT_ANCHOR + "。"
    return s, (s != old)


def add_ground(img):
    """无落脚面时按场景意象补一句可站立面（幂等）。返回 (新文本, 补过?)。

    人站不住是硬伤，不得靠「提醒作者补」——按场景已有意象自动补，才能保证出图即可站人。
    """
    s = str(img or "")
    if _hits(s, REAL_GROUND) and not any(w in s for w in SUREAL_GROUND):
        return s, False
    add = FOOT_DEFAULT
    for k, v in FOOT_MAP:
        if k in s:
            add = v
            break
    return s.rstrip("。. ") + "。" + add + "。", True


def fix_orientation(img, landscape):
    """构图方向白名单化：横屏项目不得写「竖屏构图」，竖屏项目不得写「横幅构图」（幂等）。"""
    s = str(img or "")
    want = "横屏" if landscape else "竖屏"
    wrong = "竖屏" if landscape else "横屏"
    changed = False
    for suf in ("构图", "宽幅", "画幅", "横幅"):
        if wrong + suf in s:
            s = s.replace(wrong + suf, want + suf)
            changed = True
    return s, changed


def repair_scene(scene, landscape=True):
    """对单个场景做设计期自动裁决，返回 [(字段, 原值, 新值, 理由)]（幂等，空=无需修）。

    三条规则全部写死在程序里，人不需要选：
      ① 视角：放人物的场景只许平视 → 俯视/航拍/仰视词改写为平视（动作链保留）；
      ② 落脚面：act 要站立/坐而 img 无面 → 按场景意象补一句可踏面；
      ③ 构图：横幅/竖屏必须与项目方向一致 → 反向词改成当前方向。
    """
    out = []
    img = str(scene.get("img") or "")
    act = str(scene.get("act") or "")
    if img and not str(img).startswith("复用场景"):
        nv, ch = flatten_view(img)
        if ch:
            out.append(("img", img, nv, "视角越界（%s）：人物要站住，视角归一为平视" % view_kind(img)))
            img = nv
        ng, ch = fix_orientation(img, landscape)
        if ch:
            out.append(("img", img, ng, "构图方向与项目方向不一致"))
            img = ng
        if _hits(act, STAND_WORDS):
            ng, ch = add_ground(img)
            if ch:
                out.append(("img", img, ng, "act 要站立但场景无可踏面，按场景意象补落脚面"))
                img = ng
    for f in ("sdesc", "cam", "camf"):
        v = str(scene.get(f) or "")
        if not v:
            continue
        nv, ch = flatten_view(v)
        if ch:
            out.append((f, v, nv, "描述含俯视/仰视/航拍：会作为场景描述进入提示词，与图片视角一并归一为平视"))
    return out


def load_ref_props(root):
    """从 `道具清单.md` 读「独立参考图」模式的道具名集合（act 用到它们属合法，场景图不含）。"""
    p = fi.path(root, "道具清单.md")
    if not os.path.isfile(p):
        return set()
    out = set()
    with open(p, encoding="utf-8") as f:
        for ln in f:
            if not ln.startswith("|"):
                continue
            cells = [c.strip() for c in ln.strip().strip("|").split("|")]
            if len(cells) >= 2 and cells[0] == "独立参考图":
                out.add(cells[1])
    return out


def aspect_msg(proj_size, landscape=True):
    """场景图该用多大：**独立标准画幅** 16:9 / 9:16，与成片尺寸无关。

    返回 (期望宽高比, 项目宽高比, 是否合格, 注入画布提示)。
    项目声明的 landscape_* 就是场景图尺寸本身，一旦被写成非 16:9（如 1302×678），
    场景图会按错比例出图、人物与地面关系随之错位——故按标准画幅硬判。
    """
    W = float(proj_size.get("landscape_width") or 1920)
    H = float(proj_size.get("landscape_height") or 1080)
    std = STANDARD_LAND if landscape else STANDARD_PORT
    want = std[0] / float(std[1])   # 横屏 1.778 / 竖屏 0.5625
    got = W / H                     # 一律用 w/h，与 want 同口径
    ok = abs(got - want) / want <= ASPECT_TOL
    canvas = CANVAS_LAND if landscape else CANVAS_PORT
    cw = canvas[0] / float(canvas[1])
    tip = ""
    if abs(cw - want) / want > ASPECT_TOL:
        tip = ("（multiref 中间画布 %d×%d 是 %.3f，与场景图 %.3f 不同——服务端会等比适配，"
               "确认是补边不拉伸即可）" % (canvas[0], canvas[1], cw, want))
    return round(want, 4), round(got, 4), ok, tip


# ------------------------------------------------------------------ A 设计期

def audit_design(scenes, proj_size, prompts=None, landscape=True, autofix=True, ref_props=None):
    """生图前的设计期验收。返回 (fails, warns, fixes)。

    判据都来自真实图识别（云上清欢 13 张）：
      - 比例：场景图比例越界注入画布会被压扁 → 人物与地面关系错位；
      - 视角：img 俯视航拍 + act 平视站立 → 透视自相矛盾；
      - 落脚面：img 无可站立面 → 人必然悬空；
      - 时段/承接：相邻场景跳时段、无共享意象 → 硬切、因果断裂。

    `autofix=True` 时先跑 `repair_scene` 自动裁决（视角归一/补落脚面/构图方向），
    fixes 交给调用方写回创作档；修完仍不达标的部分才计入 fails。
    """
    fails, warns, fixes = [], [], []
    prompts = prompts or {}
    want, got, ok, tip = aspect_msg(proj_size, landscape)
    if not ok:
        std = STANDARD_LAND if landscape else STANDARD_PORT
        warns.append("全局｜项目声明的场景图尺寸 %s×%s（宽高比 %.3f）不在画幅白名单 %.3f 内 —— "
                     "已按方向归一到 %d×%d 出图，请把 制作.json 的 size 写正；成片尺寸不参与场景图"
                     % (proj_size.get("landscape_width"), proj_size.get("landscape_height"),
                        got, want, std[0], std[1]))
    elif tip:
        warns.append("全局｜场景图 %.3f 与 multiref 中间画布差异%s" % (want, tip))

    for sc in scenes:
        i, t = sc.get("index"), sc.get("title", "")
        tag = "场景%s｜%s" % (i, t)
        if autofix:
            for fld, old, new, why in repair_scene(sc, landscape):
                sc[fld] = new            # 就地更新，后续判定与出图都用裁决后的值
                fixes.append({"index": i, "title": t, "field": fld,
                              "old": old, "new": new, "reason": why})
        img = sc.get("img", "")
        act = sc.get("act", "")
        full = img + " " + prompts.get(i, "")
        # ⓪ 悬空交互：act 真用了实体道具，但场景图没画、也没登记独立参考图 → 人对着空气做动作
        _used = [w for w in HAND_PROPS if w in _strip_neg(act)]
        _miss = [w for w in _used if w not in img and w not in (ref_props or set())]
        if _miss:
            warns.append("%s｜act 用到 %s，img 里没有、也未登记独立道具参考图 —— 悬空交互"
                         "（要么画进场景图，要么走 ref 模式单独出图）" % (tag, _miss))
        # ⓪·五 带人脸的物件：无主角场景图里不许出现陌生人脸（合影 / 相框 / 画像 / 屏幕 / 镜子）
        _ph = _hits(img, PHOTO_WORDS)
        if _ph and not _hits(img, PHOTO_NOFACE):
            fails.append("%s｜img 含带人脸的物件%s —— 无主角场景图会画出陌生人脸：写成「朝下扣着 / 背面朝上 / 只露边角 / 人像虚化」；"
                         "要让照片上是主角，交给镜头里 H3 动态生成（分镜那一拍写清「照片上是 <Subject N> 与 <Subject M>」）" % (tag, _ph))
        # ① 无主角场景铁律：img 不得写主角 / 需绑定角色参考图的角色；群演 / NPC / 其他非主角角色 / 路人 / 生活气息元素属环境元素
        probe = _strip_bg_actors(_strip_neg(img))
        p = _hits(probe, PERSON_WORDS)
        if p:
            fails.append("%s｜img 含主角 / 需绑定角色参考图的角色描述%s —— 违反 multiref 无主角场景铁律，"
                         "主角必须由 char_rel 注入；群演 / NPC / 其他角色 / 路人 / 顾客按剧情需要放行"
                         % (tag, p))
        # ② 视角白名单：放人物的场景只许平视；自动裁决后仍越界=替换表缺口，必须补词
        kind = view_kind(img)
        if kind not in ALLOWED_VIEW_FOR_PERSON:
            fails.append("%s｜视角仍为 %s —— 白名单只许平视（人物要站住），"
                         "补 FLATTEN_MAP 词条后重跑自动裁决" % (tag, kind))
        elif _hits(act, STAND_WORDS):
            # ③ 落脚面：要站着就得有能承重的面（自动裁决已补，仍缺说明补句未生效）
            ground = _hits(img, REAL_GROUND)
            if not ground or any(w in img for w in SUREAL_GROUND):
                fails.append("%s｜act 要站立%s，但 img 无可承重落脚面（剪影/暗块不算面）"
                             " —— 人物必然悬空" % (tag, _hits(act, STAND_WORDS)))
    # ④ 相邻场景：时段跳变 + 承接元素
    for a, b in zip(scenes, scenes[1:]):
        ta, tb = "场景%s" % a.get("index"), "场景%s" % b.get("index")
        ta_bucket = _time_bucket(a.get("img", "") + a.get("sdesc", ""))
        tb_bucket = _time_bucket(b.get("img", "") + b.get("sdesc", ""))
        bridge = bool(_bridge_tags(a.get("img", "") + a.get("sdesc", "")) &
                      _bridge_tags(b.get("img", "") + b.get("sdesc", "")))
        if ta_bucket and tb_bucket and ta_bucket != tb_bucket:
            if bridge:
                warns.append("%s→%s｜时段 %s→%s 跳变（有共享意象可过渡）—— 须在镜号表写转场理由"
                             % (ta, tb, ta_bucket, tb_bucket))
            else:
                fails.append("%s→%s｜时段 %s→%s 跳变且无共享意象 —— 因果关系断裂、观众会以为换片；"
                             "补承接元素或写转场理由" % (ta, tb, ta_bucket, tb_bucket))
        elif not bridge:
            warns.append("%s→%s｜相邻场景无共享意象（云/山/光/天/水）—— 转场偏硬切" % (ta, tb))
        # 主光方向翻转 180°（左→右）会让人以为换了个人
        da = _light_dir(a.get("img", ""))
        db = _light_dir(b.get("img", ""))
        if da and db and {da, db} == {"左", "右"}:
            warns.append("%s→%s｜主光方向 %s→%s 翻转 180° —— 跨镜会像换人，统一光向或写动机"
                         % (ta, tb, da, db))
    return fails, warns, fixes


# ------------------------------------------------------------------ 规格

def spec_path(root, index):
    return os.path.join(root, SPEC_DIRNAME, "%03d.json" % int(index))


def load_spec(root, index):
    p = spec_path(root, index)
    if not os.path.isfile(p):
        return None
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def _norm_spec(spec):
    """验收项归一化：程序判定项自动填，视觉核对待填。

    视觉核对只留三项（用户 2026-12-12 定）：
      - person_fit：人物容身合理性（能否站、站哪儿、透视是否对得上）——核心判据；
      - no_person：图上是否混入主角 / 需绑定角色参考图的角色（主角由多反射注入；群演 / NPC / 其他非主角角色放行）；
      - prompt_match：**成图与提示词是否一致**（本该出现的天象/时段/环境元素/视角出一个，
        却长了别的东西、或关键元素缺席 = 写偏了，不合格）；misread 记偏在哪。
    旧版五项（perspective_ok/stand_area_ok/center_clear_ok/link_ok）自动并入 person_fit，
    已填过的旧规格仍认；衔接耦合走文本层（transition.bridge + 相邻时段），不占看图负担。
    """
    ia = spec.setdefault("image_audit", {})
    legacy = [k for k in ("perspective_ok", "stand_area_ok", "center_clear_ok") if k in ia]
    if legacy:
        vals = [ia.pop(k) for k in legacy]
        if all(v is True for v in vals):
            ia.setdefault("person_fit", True)
        elif any(v is False for v in vals):
            ia.setdefault("person_fit", False)
    if "no_person_ok" in ia:
        ia.setdefault("no_person", ia.pop("no_person_ok"))
    ia.pop("link_ok", None)          # 衔接走文本层，移出看图项
    ia.setdefault("person_fit", None)   # None=未核对；True/False=看图结论
    ia.setdefault("no_person", None)
    ia.setdefault("prompt_match", None)
    ia.setdefault("mismatch", "")       # 写偏了哪：本该有的没出现 / 出现了不该有的
    ia.setdefault("fit_reason", "")     # 一句判定理由：站哪里、地平线在哪、为何放得下/放不下
    ia.setdefault("notes", "")
    ia.setdefault("verified_at", "")
    ia.setdefault("verified_by", "")
    return spec


def make_spec(scene, image="", prompt=""):
    """从场景素材生成规格骨架：程序能自动判的先填，需看图的留 None。"""
    img = scene.get("img", "")
    act = scene.get("act", "")
    light_dir = _light_dir(img)
    return _norm_spec({
        "spec_version": SPEC_VERSION,
        "scene_index": int(scene.get("index")),
        "title": scene.get("title", ""),
        "image": image,
        "img_prompt": (prompt or img)[:1200],
        "view": {
            "bird": bool(_hits(img, BIRD_WORDS)),
            "low": bool(_hits(img, LOW_WORDS)),
            "stand_act": bool(_hits(act, STAND_WORDS)),
        },
        "light": {"time": _time_bucket(img + scene.get("sdesc", "")),
                  "dir": light_dir, "raw": scene.get("sdesc", "")},
        "stand_area": {"present_words": _hits(img, GROUND_WORDS),
                       "surface": "", "zone": ""},
        "elements": [],
        "transition": {"from": int(scene.get("index", 1)) - 1, "bridge": "",
                       "reason": ""},
        "image_audit": {},
        "provenance": {"method": "auto+vision", "verified_at": ""},
    })


def audit_spec(spec, strict_elements=False, require_verified=False):
    """规格自身是否合格。返回 fails / warns。

    MV 与短剧不同：自然场景没有家具，不强制 bbox；但**强制**看图标定
    （view/light/stand_area/transition/image_audit 五项），因为语义项程序判不了。

    `require_verified`：管线中途为 False（未核对只警告，因为程序看不了图）；
    渲染/交付前为 True（未核对一律拦——**没看过成图不许进提示词**）。
    """
    fails, warns = [], []
    if not isinstance(spec, dict):
        return ["规格不是 JSON 对象"], []
    # ⓪ 白名单：字段多一个都不认（防 schema 漂移、防塞私有结论）；结论只许三态
    _legacy = ("perspective_ok", "stand_area_ok", "center_clear_ok", "no_person_ok", "link_ok")
    unknown = [k for k in spec if k not in SPEC_FIELDS]
    if unknown:
        fails.append("规格含白名单外字段 %s —— 字段只许 %s（多出的删掉，别自造）"
                     % (unknown, " / ".join(SPEC_FIELDS)))
    for blk, allowed in SPEC_SUBFIELDS.items():
        v = spec.get(blk)
        if isinstance(v, dict):
            extra = [k for k in v if k not in allowed and k not in _legacy]
            if extra:
                fails.append("%s 含白名单外字段 %s —— 只许 %s" % (blk, extra, " / ".join(allowed)))
    if spec.get("spec_version") != SPEC_VERSION:
        fails.append("spec_version 应为 %d" % SPEC_VERSION)
    for k in ("scene_index", "title", "img_prompt"):
        if not spec.get(k):
            fails.append("缺 %s" % k)
    view = spec.get("view") or {}
    light = spec.get("light") or {}
    sa = spec.get("stand_area") or {}
    if not light.get("time"):
        warns.append("light.time 未标定（时段）—— 相邻场景衔接与转场会失去基准")
    if not light.get("dir"):
        warns.append("light.dir 未标定（主光方向）—— 跨镜光向不一致会被看成换人")
    if not sa.get("present_words") and not sa.get("surface"):
        fails.append("stand_area 为空 —— 必须标出人物落脚面（无面=必悬浮）")
    if view.get("bird") and view.get("stand_act"):
        fails.append("view.bird 与 view.stand_act 同时为真 —— 俯视场景配站立动作，透视冲突")
    tr = spec.get("transition") or {}
    if not tr.get("bridge") and spec.get("scene_index", 1) > 1:
        warns.append("transition.bridge 为空 —— 与上一场景的承接元素未登记，衔接耦合无从校验")
    ia = _norm_spec(spec).get("image_audit") or {}
    # 看图判三件事（用户 2026-12-12 定）：人物容身是否合理、有无主角 / 需绑定角色参考图的角色混入、成图与提示词是否一致。
    for k, why in (("person_fit", "人物在这个场景里放不下（无容身地面/透视对不上/中央被强纹理占满）"),
                   ("no_person", "图上混入了主角 / 需绑定角色参考图的角色（场景图须无主角；群演 / NPC / 其他非主角角色放行）"),
                   ("prompt_match", "成图与提示词写偏（该出现的元素缺席、或长了提示词没要的东西）")):
        if ia.get(k) is None:
            msg = "image_audit.%s 未核对 —— 看图补 true/false（没看过成图不算数）" % k
            (fails if require_verified else warns).append(msg)
        elif ia.get(k) not in AUDIT_VERDICT:
            fails.append("image_audit.%s = %r —— 结论只许 true/false，不认自由文本"
                         % (k, ia.get(k)))
        elif ia.get(k) is False:
            fails.append("image_audit.%s = false —— %s，改图或换场景" % (k, why))
    if ia.get("verified_by") and ia.get("verified_by") not in VERIFIED_BY:
        fails.append("image_audit.verified_by = %r —— 只认 %s（谁看得图就写谁）"
                     % (ia.get("verified_by"), " / ".join(VERIFIED_BY)))
    if not ia.get("verified_at"):
        msg = "image_audit.verified_at 为空 —— 未落核对时间"
        (fails if require_verified else warns).append(msg)
    if strict_elements and not spec.get("elements"):
        warns.append("elements 未登记物件/意象 —— 提示词无对照清单，容易臆造")
    return fails, warns


# ------------------------------------------------------------------ B 生成后

# 场景信息清单（剧情 MV：出图后看图逐张写，设计镜头前必读；程序在此硬验收）
SCENE_LIST_FILE = "场景清单.md"
LIST_PLACEHOLDERS = ("方位未标定", "云海与天光", "待标定", "待补", "TODO")
LIGHT_WORDS = ("光", "灯", "阳", "晨", "暗", "亮", "影")
# 带人脸的物件（合影 / 照片 / 相框 / 画像 / 海报 / 封面 / 手机屏 / 电视画面 / 镜子）：
# 场景图里不许出现陌生人脸 —— 要么不露脸（背面 / 朝下扣着 / 虚化 / 只露边角），要么写清照片上是谁。
PHOTO_WORDS = ("合影", "照片", "相框", "画像", "海报", "封面", "手机屏", "手机屏幕", "电视画面", "镜子")
PHOTO_NOFACE = ("背面", "朝下", "扣着", "扣在", "倒扣", "虚化", "边角", "不露脸", "侧放")


def _is_story_mv(root):
    p = os.path.join(root, "制作.json")
    try:
        return bool((json.load(open(p, encoding="utf-8")).get("prompt_rules") or {}).get("story_mode"))
    except (OSError, ValueError):
        return False


def parse_scene_list(root):
    """读 场景清单.md：{场景号: {字段...}}；缺文件返回 (None, "")。"""
    p = fi.path(root, SCENE_LIST_FILE)
    if not os.path.isfile(p):
        return None, ""
    text = open(p, encoding="utf-8").read()
    out = {}
    for b in re.split(r"(?m)^###\s+", text)[1:]:
        first = b.splitlines()[0].strip() if b.splitlines() else ""
        m = re.match(r"场景\s*(\d+)", first)
        if not m:
            continue
        n = int(m.group(1))

        def fld(key):
            mm = re.search(r"(?m)^-\s*%s[^：:]*[：:]\s*(.*)$" % key, b)
            return mm.group(1).strip() if mm else ""

        out[n] = {
            "raw": b, "title": first,
            "elements": fld("环境元素"), "layout": fld("空间方位"),
            "light": fld("光影"), "interactive": fld("可交互"),
            "props": fld("内嵌道具"), "looked": fld("看图核对"),
            "prompt_chk": fld("提示词核对"),
        }
    return out, text


def audit_scene_list(root, specs):
    """场景信息清单验收：逐张详细写实 + 与场景提示词对照达成。返回 (fails, warns)。"""
    fails, warns = [], []
    lst, _ = parse_scene_list(root)
    if lst is None:
        return ["场景清单.md 缺失 —— 出图后必须看图逐张写详细清单（有什么 / 方位 / 光影 / 可交互 / 道具 / 看图核对 / 提示词核对）"], []
    for sp in specs:
        i = int(sp.get("scene_index") or 0)
        sc = lst.get(i)
        if not sc:
            fails.append("场景%s｜场景清单无条目 —— 看图补写「### 场景%d · 标题」" % (i, i))
            continue
        for w in LIST_PLACEHOLDERS:
            if w in sc["raw"]:
                fails.append("场景%s｜场景清单含占位内容「%s」—— 照实际场景图写实" % (i, w))
        items = [x for x in re.split(r"[、，,；;]", sc["elements"]) if x.strip()]
        if len(items) < 3:
            fails.append("场景%s｜清单「环境元素」仅 %d 件（须 ≥3 件，逐件列举图上实有物件）" % (i, len(items)))
        if not sc["layout"] or not any(w in sc["layout"] for w in ("左", "右", "中", "前", "后", "上", "下")):
            fails.append("场景%s｜清单「空间方位」缺方位标定（左/右/前/后/中/上/下）" % i)
        if not sc["light"] or not any(w in sc["light"] for w in LIGHT_WORDS):
            fails.append("场景%s｜清单缺「光影」（光源 + 方向 + 色温）" % i)
        if not sc["interactive"]:
            fails.append("场景%s｜清单缺「可交互环境意象」" % i)
        if not sc["props"]:
            fails.append("场景%s｜清单缺「内嵌道具」（没有也要写「无」）" % i)
        _ph = [w for w in PHOTO_WORDS if w in sc["raw"]]
        if _ph:
            mm = re.search(r"照片人物[：:]\s*([^\n]*)", sc["raw"])
            if not mm:
                fails.append("场景%s｜清单有带人脸的物件「%s」—— 补一行「照片人物：无（背面朝上 / 朝下扣着 / 人像虚化）」"
                             "或「照片人物：<角色名>」（带人的照片只能是戏里的人，否则不露脸）" % (i, _ph[0]))
            else:
                v = mm.group(1).strip()
                if re.match(r"^(无|没有|不露脸|背面|朝下|扣着)", v) and not any(w in v for w in PHOTO_NOFACE):
                    fails.append("场景%s｜「照片人物：无」须写清怎么不露脸（背面朝上 / 朝下扣着 / 人像虚化 / 只露边角）" % i)
        if "已看图" not in sc["looked"]:
            fails.append("场景%s｜清单缺「看图核对：已看图…」—— 没看图不算核定" % i)
        if "达成" not in sc["prompt_chk"]:
            fails.append("场景%s｜清单「提示词核对」未写达成结论 —— 提示词预期未达成须改提示词重出图再核" % i)
        for el in (sp.get("elements") or []):
            el = str(el).strip()
            if el and el not in sc["raw"]:
                fails.append("场景%s｜提示词要素「%s」未出现在场景清单 —— 清单须逐项对照提示词核定" % (i, el))
    return fails, warns


def audit_generated(root, scenes, proj_size, x_scale=None, landscape=True, require_verified=False):
    """出图后验收：尺寸 + 规格 + 相邻衔接。返回 (fails, warns, specs)。"""
    fails, warns, specs = [], [], []
    want, got, ok, tip = aspect_msg(proj_size, landscape)
    img_dir = os.path.join(root, "图片")
    n_expected = len(scenes)
    pngs = sorted(glob.glob(os.path.join(img_dir, "场景*.png")),
                  key=lambda p: int(re.search(r"场景(\d+)", p).group(1)) if re.search(r"场景(\d+)", p) else 0)
    if len(pngs) != n_expected:
        warns.append("全局｜场景图 %d 张，素材池 %d 条 —— 数量不匹配（多幅/缺幅都要查）"
                     % (len(pngs), n_expected))
    # ① 尺寸与比例：**逐图与标准画幅硬比**，不看项目配置（配置对也可能有旧错图）
    try:
        from PIL import Image, ImageStat
        std = STANDARD_LAND if landscape else STANDARD_PORT
        std_ar = std[0] / float(std[1])
        for p in pngs:
            im = Image.open(p).convert("RGB")
            w, h = im.size
            # ① 之一 空图铁律：全黑/纯色＝模型没真出图（实测：升级后空参考出全黑，尺寸却"合法"，
            # 会被当正常图复用，一路黑到成片）。零方差是机械判据，不涉及语义猜测。
            _st = ImageStat.Stat(im)
            if max(_st.stddev) < 1.0:
                fails.append("%s｜纯色/全黑图（通道标准差 %.2f）—— 模型未实际出图，"
                             "必须 --regen-images 重出，不得进 MV"
                             % (os.path.basename(p), max(_st.stddev)))
                continue
            ar = w / float(h) if h else 0
            if abs(ar - std_ar) / std_ar > ASPECT_TOL:
                fails.append("%s｜%dx%d 宽高比 %.3f ≠ 标准画幅 %.3f（%d×%d）—— "
                             "场景图被按成片比例出图了，人物与地面关系会错位"
                             % (os.path.basename(p), w, h, ar, std_ar, std[0], std[1]))
            elif abs(w - std[0]) > 16 or abs(h - std[1]) > 16:
                warns.append("%s｜%dx%d 比例对但尺寸偏小/偏大（标准 %d×%d）—— 检查是否被服务端缩放"
                             % (os.path.basename(p), w, h, std[0], std[1]))
    except ImportError:
        warns.append("缺 Pillow，跳过图像尺寸验收")
    # ② 规格
    for sc in scenes:
        i = int(sc.get("index"))
        sp = load_spec(root, i)
        if not sp:
            fails.append("场景%s｜无规格文件（%s）—— 出图后必须登记「图上实际有什么、站哪」，"
                         "否则提示词只能凭猜" % (i, os.path.relpath(spec_path(root, i), root)))
            specs.append(make_spec(sc))
            continue
        f, w = audit_spec(sp, require_verified=require_verified)
        for x in f:
            fails.append("场景%s｜%s" % (i, x))
        for x in w:
            warns.append("场景%s｜%s" % (i, x))
        specs.append(sp)
    # ② 之二 场景信息清单（剧情 MV）：详细写实 + 与提示词对照达成
    if _is_story_mv(root):
        lf, lw = audit_scene_list(root, specs)
        fails.extend(lf)
        warns.extend(lw)
    # ③ 相邻衔接耦合（同一片天地是否立得住）
    for a, b in zip(specs, specs[1:]):
        la, lb = a.get("light") or {}, b.get("light") or {}
        ta, tb = la.get("time"), lb.get("time")
        if ta and tb and ta != tb:
            br = (b.get("transition") or {}).get("bridge")
            if br:
                warns.append("场景%s→%s｜时段 %s→%s（已登记承接：%s）" % (
                    a.get("scene_index"), b.get("scene_index"), ta, tb, br))
            else:
                fails.append("场景%s→%s｜时段 %s→%s 跳变且 transition.bridge 空 —— 因果断裂"
                             % (a.get("scene_index"), b.get("scene_index"), ta, tb))
        da, db = la.get("dir"), lb.get("dir")
        if da and db and {da, db} == {"左", "右"}:
            warns.append("场景%s→%s｜主光 %s→%s 翻转 180°，跨镜会像换人" % (
                a.get("scene_index"), b.get("scene_index"), da, db))
    return fails, warns, specs


# ------------------------------------------------------------------ 落盘与报告

REPAIR_SHEET = "场景修复记录.md"


def apply_fixes(root, fixes):
    """把自动裁决结果按「原文精确替换」写回创作档，并落 场景修复记录.md。返回写回条数。

    只替换 `- img/cam/camf:` 行的原文（值必须与记录的旧值逐字相等才动），
    同一场景多段各写各的运镜时不会被一条修复串改其他段。幂等：再跑时旧值已不存在。
    """
    if not fixes:
        return 0
    p = fi.path(root, SB_NAME)
    n = 0
    if os.path.isfile(p):
        with open(p, encoding="utf-8") as f:
            lines = f.read().splitlines()
        cur = None
        out = []
        for ln in lines:
            s = ln.strip()
            m = re.match(r"引用场景图\s*[:：]\s*(\d+)", s)
            if m:
                cur = int(m.group(1))
            mm = re.match(r"-\s*(img|cam|camf|sdesc|act)\s*[:：]\s*(.*)$", s)
            if mm and cur is not None:
                fld, val = mm.group(1), mm.group(2).strip()
                hit = next((x for x in fixes
                            if int(x["index"]) == cur and x["field"] == fld
                            and x["old"].strip() == val), None)
                if hit:
                    out.append("- %s: %s" % (fld, hit["new"]))
                    n += 1
                    continue
            out.append(ln)
        if n:
            with open(p, "w", encoding="utf-8") as f:
                f.write("\n".join(out) + "\n")
    L = ["# 场景修复记录", "",
         "> 设计期自动裁决（程序写死规则，不交人工选）：**动作链优先于运镜** —— "
         "act 承载剧情动作、还要跨镜续接，img/cam 只是表现手段；冲突时改视角，动作一律保留。",
         "> 本轮自动裁决 %d 处，写回 `%s` %d 行（旧值逐字匹配才动，未命中说明该行已被改过或用的是产物值）。"
         "幂等：同一处不会重复修。" % (len(fixes), SB_NAME, n), ""]
    if fixes:
        L += ["| 场景 | 字段 | 修法 | 旧值 | 新值 |", "|---|---|---|---|---|"]
        for x in fixes:
            L.append("| %s %s | %s | %s | %s | %s |" % (
                x["index"], x.get("title") or "", x["field"], x["reason"],
                str(x["old"]).replace("|", "/"), str(x["new"]).replace("|", "/")))
    with open(fi.path(root, REPAIR_SHEET, writing=True), "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")
    return n


def save_spec(root, spec):
    d = os.path.join(root, SPEC_DIRNAME)
    os.makedirs(d, exist_ok=True)
    p = spec_path(root, spec["scene_index"])
    _norm_spec(spec)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(spec, f, ensure_ascii=False, indent=2)
    return p


def refresh_specs(root, scenes, prompts=None):
    """源改了（剧本 img 不是规格里那句）→ 重建规格的程序判定项，作废过期的看图结论。

    因果：规格是从场景提示词派生的；提示词改了而规格不重建，门禁就按旧结论判
    （旧 img 是俯视、现 img 已归一为平视，规格仍记 bird=true → 误拦）。
    看图结论（image_audit）随旧提示词一起过期，重建时清零，待重出图后再核。
    同时把「相邻场景时段跳变但有共享意象」的承接自动登记进 transition.bridge——
    共享意象可判，不转嫁成人工填写；无共享意象的仍留空，由门禁拦。
    """
    prompts = prompts or {}
    prev, n = None, 0
    for sc in scenes:
        i = int(sc.get("index"))
        sp = load_spec(root, i)
        changed = False
        if sp and prev is not None:
            tags = _bridge_tags(str(sc.get("img", "")) + str(sc.get("sdesc", ""))) & \
                _bridge_tags(str(prev.get("img", "")) + str(prev.get("sdesc", "")))
            tr = sp.get("transition") or {}
            if tags and not tr.get("bridge") and int(sp.get("scene_index", 1)) > 1:
                tr["bridge"] = "、".join(sorted(tags))
                tr.setdefault("reason", "共享意象「%s」承接上一场景，过渡不断线" % tr["bridge"])
                tr.setdefault("from", i - 1)
                sp["transition"] = tr
                changed = True
        prev = sc
        if not sp:
            continue
        cur = str(sc.get("img") or "")[:1200].strip()
        if str(sp.get("img_prompt") or "").strip() != cur:
            keep = sp.get("transition") or {"from": i - 1}
            sp = make_spec(sc, image=sp.get("image", ""), prompt=sc.get("img", ""))
            sp["transition"] = keep
            sp["image_audit"] = {}
            sp["provenance"] = {"method": "auto+vision", "verified_at": ""}
            changed = True
        if changed:
            save_spec(root, sp)
            n += 1
    return n


def save_specs_if_missing(root, scenes, prompts=None):
    """生图后为没有规格的场景建骨架（把程序能判的信息先填好，看图项留 None）。"""
    prompts = prompts or {}
    made = []
    for sc in scenes:
        i = int(sc.get("index"))
        if load_spec(root, i):
            continue
        img = os.path.join("图片", "场景%d.png" % i)
        sp = make_spec(sc, image=img, prompt=prompts.get(i, sc.get("img", "")))
        save_spec(root, sp)
        made.append(i)
    return made


def migrate_specs(root):
    """把旧版五项 image_audit 的规格就地升级成三项（迁移后写回文件）。

    老规格里 agent 已填的 perspective_ok/stand_area_ok/center_clear_ok 三项合并成 person_fit
    （全 true → true；任一 false → false；有空值 → 留空重核），no_person_ok 改名 no_person，
    link_ok 移出看图项。不迁移的话，看图的人会拿到已废弃的字段，按新判据填的结论无处落。
    """
    d = os.path.join(root, SPEC_DIRNAME)
    if not os.path.isdir(d):
        return []
    changed = []
    for fn in sorted(os.listdir(d)):
        if not fn.endswith(".json"):
            continue
        p = os.path.join(d, fn)
        try:
            with open(p, encoding="utf-8") as f:
                sp = json.load(f)
        except (ValueError, OSError):
            continue
        ia = sp.get("image_audit") or {}
        if not any(k in ia for k in ("perspective_ok", "stand_area_ok", "center_clear_ok",
                                     "no_person_ok", "link_ok")):
            continue
        _norm_spec(sp)   # 内含旧字段合并；对全 None 的旧规格不会误判成合格
        with open(p, "w", encoding="utf-8") as f:
            json.dump(sp, f, ensure_ascii=False, indent=2)
        changed.append(fn)
    return changed


WORK_SHEET = "场景验收表.md"


def render_worksheet(specs, fails, warns, proj_size=None, landscape=True, fixes=None):
    """人读验收表：程序判定 + 自动裁决记录 + 待视觉核对清单（agent 看图后填 image_audit 并重跑）。"""
    std = STANDARD_LAND if landscape else STANDARD_PORT
    L = ["# 场景验收表", "",
         "> 生成后验收：程序判尺寸/规格/衔接；看图判三件事——**人物容身是否合理**、"
         "**图上无真人混入**、**成图与提示词一致**。结论写进 `assets/场景规格/<NNN>.json` 的 "
         "`image_audit`，再跑 `--generated` 复核。", ""]
    if proj_size:
        L.append("- 场景图画幅基准：**%d×%d**（宽高比 %.3f，独立标准画幅，与成片尺寸无关）｜"
                 "项目声明 %s×%s" % (std[0], std[1], std[0] / float(std[1]),
                                   proj_size.get("landscape_width", "-"),
                                   proj_size.get("landscape_height", "-")))
        L.append("")
    L += ["## 一、程序判定", ""]
    if not fails and not warns:
        L.append("✓ 全绿：尺寸、规格、衔接均通过（视觉项仍需核对）")
    for x in fails:
        L.append("- ✗ %s" % x)
    for x in warns:
        L.append("- ⚠ %s" % x)
    if fixes:
        L += ["", "## 一之二、自动裁决（设计期，已写回 %s）" % SB_NAME, "",
              "> 规则：**动作链优先于运镜**。act 要跨镜续接、承载剧情，img/cam 只是表现手段；"
              "视角越界一律改视角、保留动作，不让人二选一。明细见 `%s`。" % REPAIR_SHEET, ""]
        for x in fixes:
            L.append("- 场景%s %s｜%s：%s" % (x["index"], x["field"], x["reason"], x["new"][:80]))
    L += ["", "## 二、逐场景视觉核对（须看图填写）", "",
          "| 场景 | 标题 | 时段 | 光向 | 落脚面 | 人物容身 | 无真人混入 | 与提示词一致 | 偏在哪 | 已核对 |",
          "|---|---|---|---|---|---|---|---|---|---|"]
    for s in specs:
        ia = s.get("image_audit") or {}
        lt = s.get("light") or {}
        sa = s.get("stand_area") or {}
        mark = lambda v: "—" if v is None else ("✓" if v else "✗")
        L.append("| %s | %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
            s.get("scene_index"), s.get("title") or "-", lt.get("time") or "?",
            lt.get("dir") or "?", sa.get("surface") or sa.get("present_words") or "?",
            mark(ia.get("person_fit")), mark(ia.get("no_person")),
            mark(ia.get("prompt_match")),
            (ia.get("mismatch") or ia.get("fit_reason") or "-").replace("|", "/"),
            ia.get("verified_at") or "**未核对**"))
    L += ["", "## 三、看图判据（三件事 + 一条落地，一次看完）", "",
          "1. **人物容身**（核心）：这个场景是否放得下一个按 act 动作演唱的人？"
          "要点：透视是平视还是俯视/仰视，与 act 是否同一透视系（俯视航拍配站立人=放不下）；"
          "画面里有没有横向延展、能承重的中频面（云面/地面/石径/水面）——剪影、纯暗块、被强纹理打散的碎面都不算；"
          "人物将站的中部竖条（x 0.35~0.65）有没有被山峰/建筑/强纹理占满。三条有一条不过 = person_fit false。",
          "2. **无真人混入**：图上是否真一个人都没有（含远景小人影、水中倒影）——场景图须空景。",
          "3. **与提示词一致**：把 `img_prompt` 声明的关键要素逐条对图——"
          "天象/时段/环境主体/视角/色调/关键物件，本该出现的一个没出现，或长了提示词没要的东西（多出主角 / 需绑定角色参考图的角色、"
          "多出建筑、天象变成另一种）= 写偏了，`prompt_match` 判 false，`mismatch` 写清偏在哪一条。",
          "4. **判定落地**：三项结论 + 一句理由写进 `assets/场景规格/<NNN>.json` 的 `image_audit`"
          "（person_fit / no_person / prompt_match / fit_reason / mismatch / verified_at），再跑 `--generated` 复核。",
          ""]
    return "\n".join(L)


def write_worksheet(root, specs, fails, warns, proj_size=None, landscape=True, fixes=None):
    p = fi.path(root, WORK_SHEET, writing=True)
    with open(p, "w", encoding="utf-8") as f:
        f.write(render_worksheet(specs, fails, warns, proj_size, landscape, fixes))
    return p


# ------------------------------------------------------------------ 总入口

SB_NAME = "分镜剧本.md"


def parse_storyboard(md_path):
    """解析 `分镜剧本.md` 逐段：段号/引用场景图/场景名/img/sdesc/cam/camf/act。

    为什么必须读它：场景图 i 的动作来自**引用它的那些分镜段**，而不是素材池第 i 条。
    素材池条数常少于出图数（云上清欢 10 条池 / 13 张图），按池循环取 act 会把动作配错场景，
    视角冲突、落脚面判定随之全错——判定源必须是真分镜。缺字段的段视为未创作完，跳过。
    """
    if not os.path.isfile(md_path):
        return []
    with open(md_path, encoding="utf-8") as f:
        txt = f.read()
    out = []
    for blk in re.split(r"\n##\s*分镜\s*", txt)[1:]:
        lines = blk.splitlines()
        if not lines:
            continue
        head = lines[0]
        m = re.match(r"\s*(\d+)\s*[｜|]\s*([^（(]*)", head)
        idx = int(m.group(1)) if m else len(out) + 1
        name = (m.group(2).strip() if m else "")
        sc = {"index": idx, "name": name, "scene_ref": idx}
        for ln in lines[1:]:
            s = ln.strip()
            mm = re.match(r"-?\s*(img|sdesc|cam|camf|act|head|sing)\s*[:：]\s*(.*)$", s)
            if mm:
                sc[mm.group(1)] = mm.group(2).strip()
                continue
            mm = re.match(r"引用场景图\s*[:：]\s*(\d+)", s)
            if mm:
                sc["scene_ref"] = int(mm.group(1))
        if all(k in sc for k in ("img", "sdesc", "cam", "camf", "act")):
            out.append(sc)
    return out


def scenes_from_storyboard(rows, prompts=None):
    """把逐段分镜归并成「一张场景图一项」，供设计期验收用。

    - img：取该场景首次引用段（非「复用场景N」）的提示词，**这是生图真正送进去的那一句**；
      仅当剧本该图全为「复用」时回退 `场景提示词.md`（它是产物，不得反压源头）；
    - act：合并该场景全部引用段的动作（任一段要站立，就得给落脚面）；
    - sdesc/cam：首段值；title 用首段场景名。
    """
    prompts = prompts or {}
    groups = {}
    for r in rows:
        ref = int(r.get("scene_ref") or r.get("index") or 1)
        g = groups.setdefault(ref, {"index": ref, "title": r.get("name") or ("场景%d" % ref),
                                    "img": "", "sdesc": r.get("sdesc", ""),
                                    "cam": r.get("cam", ""), "camf": r.get("camf", ""),
                                    "acts": [], "segs": []})
        img = r.get("img", "")
        if img and not img.startswith("复用场景") and not g["img"]:
            g["img"] = img
            g["title"] = r.get("name") or g["title"]
            g["sdesc"] = r.get("sdesc") or g["sdesc"]
            g["cam"] = r.get("cam") or g["cam"]
            g["camf"] = r.get("camf") or g["camf"]
        if r.get("act"):
            g["acts"].append(r["act"])
        g["segs"].append(int(r.get("index") or 0))
    out = []
    for ref in sorted(groups):
        g = groups[ref]
        img = g["img"] or prompts.get(ref, "")
        out.append({"index": ref, "title": g["title"], "img": img,
                    "sdesc": g["sdesc"], "cam": g["cam"], "camf": g["camf"],
                    "act": "；".join([a for a in g["acts"] if a]),
                    "segs": g["segs"], "act_source": "分镜剧本"})
    return out


def load_project(root):
    """读 制作.json 的 size 与场景列表。

    🔴 场景判定源优先级：`分镜剧本.md`（逐段 → 按 scene_ref 归并）> `场景提示词.md`
       > `场景素材.md`（创意池，仅首跑兜底）。场景数以**实际出图数**为准（场景提示词.md
       与 `图片/场景N.png` 一一对应），素材池只是创意源、条数常少于出图数。
       早期只按素材池建规格，13 张图只建了 10 份，后 3 张永远缺规格——规格必须跟图走。
    """
    cfg = {}
    p = os.path.join(root, "制作.json")
    if os.path.isfile(p):
        with open(p, encoding="utf-8") as f:
            cfg = json.load(f)
    pool = parse_scene_pool(fi.path(root, "场景素材.md"))
    prompts = parse_prompt_md(fi.path(root, "场景提示词.md"))
    rows = parse_storyboard(fi.path(root, SB_NAME))
    if rows:
        return cfg, scenes_from_storyboard(rows, prompts), prompts
    if prompts:
        n = max(prompts)
        scenes = []
        for i in range(1, n + 1):
            base = pool[(i - 1) % len(pool)] if pool else {}
            scenes.append({
                "index": i,
                "title": base.get("title", "") or ("场景%d" % i),
                "img": prompts.get(i) or base.get("img", ""),
                "sdesc": base.get("sdesc", ""),
                "act": base.get("act", ""),
                "act_source": "素材池（无分镜剧本时兜底）",
            })
        return cfg, scenes, prompts
    return cfg, pool, prompts


def run(root, design=True, generated=True, strict=False, landscape=None, require_verified=False,
        autofix=True, sheet=True):
    cfg, scenes, prompts = load_project(root)
    size = cfg.get("size") or {}
    if landscape is None:
        W = float(size.get("landscape_width") or 1920)
        H = float(size.get("landscape_height") or 1080)
        landscape = W >= H
    all_f, all_w, fixes = [], [], []
    _pool_act = [s for s in scenes if s.get("act_source") == "素材池（无分镜剧本时兜底）"]
    if design and _pool_act:
        all_w.append("全局｜尚无 分镜剧本.md，%d 张场景的动作取自素材池——"
                     "视角/落脚面判定可能与真实分镜错位，创作完剧本后须重跑设计期验收"
                     % len(_pool_act))
    if design and scenes:
        f, w, fx = audit_design(scenes, size, prompts, landscape, autofix=autofix,
                                ref_props=load_ref_props(root))
        all_f += [x for x in f]
        all_w += [x for x in w]
        fixes = fx
        _n = apply_fixes(root, fixes)
        if fixes:
            print("[场景验收] 自动裁决 %d 处（动作链优先于运镜：视角归一/补落脚面/构图方向），"
                  "已写回 %s %d 行 → %s" % (len(fixes), SB_NAME, _n, REPAIR_SHEET))
    specs = []
    if generated:
        _rf = refresh_specs(root, scenes, prompts)
        if _rf:
            print("[场景验收] %d 份规格的提示词已变更 → 重建判定项、作废旧看图结论（待重出图后核对）"
                  % _rf)
        save_specs_if_missing(root, scenes, prompts)
        _mig = migrate_specs(root)   # 旧五项规格 → 三项（person_fit/no_person/prompt_match）
        if _mig:
            print("[场景验收] 已升级 %d 份旧规格的 image_audit（五项 → 三项：人物容身/无真人/与提示词一致）"
                  % len(_mig))
        f, w, specs = audit_generated(root, scenes, size, landscape=landscape, require_verified=require_verified)
        all_f += f
        all_w += w
    else:
        specs = [load_spec(root, int(s.get("index"))) or make_spec(s) for s in scenes]
    # 同一轮里会被调多次（生图前 / 出图后 / 提交前）；只让第一道写人读表，
    # 后两道不得用空结果覆盖前一道的自动裁决记录与判定明细。
    ws = write_worksheet(root, specs, all_f, all_w, size, landscape, fixes) if sheet \
        else fi.path(root, WORK_SHEET)
    print("[场景验收] 设计期=%s 生成后=%s  失败 %d 项 / 警告 %d 项  → %s"
          % ("on" if design else "off", "on" if generated else "off",
             len(all_f), len(all_w), os.path.relpath(ws, root)))
    for x in all_f:
        print("  ✗", x)
    for x in all_w:
        print("  ⚠", x)
    return all_f, all_w, specs


VERIFIED_BY = ("agent", "human")


def verify_spec(root, index, person_fit=None, no_person=None, prompt_match=None,
                fit_reason="", mismatch="", by="agent", notes=""):
    """把「看图三项」结论写回规格（唯一写入口，白名单校验）。

    为什么要有入口：`image_audit` 是提交前硬门禁的判据，手改 JSON 容易写成
    "true"/字符串/漏字段，门禁与事实就对不上。故写入走这里：三态只认 true/false，
    `verified_by` 只认 agent/human，`verified_at` 由程序盖时间戳，不看人手填。
    """
    if by not in VERIFIED_BY:
        raise RuntimeError("verified_by=%r 不在白名单 %s 内" % (by, " / ".join(VERIFIED_BY)))
    vals = {"person_fit": person_fit, "no_person": no_person, "prompt_match": prompt_match}
    for k, v in vals.items():
        if not isinstance(v, bool):
            raise RuntimeError("image_audit.%s 只许 true/false，收到 %r" % (k, v))
    sp = load_spec(root, index)
    if not sp:
        raise RuntimeError("场景%s 没有规格文件，先跑 --generated 生成" % index)
    ia = dict(sp.get("image_audit") or {})
    ia.update(vals)
    ia["fit_reason"] = str(fit_reason or "")
    ia["mismatch"] = str(mismatch or "")
    ia["notes"] = str(notes or "")
    ia["verified_by"] = by
    ia["verified_at"] = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    sp["image_audit"] = ia
    sp["provenance"] = dict(sp.get("provenance") or {}, verified_at=ia["verified_at"])
    save_spec(root, sp)
    return sp


def main(argv=None):
    ap = argparse.ArgumentParser(description="MV 场景验收：设计期 + 生成后 + 视觉核对表")
    ap.add_argument("--root", required=True, help="项目根目录")
    ap.add_argument("--design", action="store_true", help="只跑设计期验收（生图前）")
    ap.add_argument("--generated", action="store_true", help="只跑生成后验收（出图后）")
    ap.add_argument("--portrait", action="store_true", help="竖屏项目（画布 768×1280）")
    ap.add_argument("--strict", action="store_true", help="非零退出码：有任一失败项即退出 1")
    ap.add_argument("--verify", type=int, action="append", metavar="N",
                    help="写回场景N 的看图结论（可重复；配合下面四个参数）")
    ap.add_argument("--person-fit", choices=("true", "false"), help="人物在这个场景里放得下吗")
    ap.add_argument("--no-person", choices=("true", "false"), help="图上没有真人混入吗")
    ap.add_argument("--prompt-match", choices=("true", "false"), help="成图与提示词一致吗")
    ap.add_argument("--fit-reason", default="", help="容身判定理由（站哪儿/透视是否对）")
    ap.add_argument("--mismatch", default="", help="与提示词不一致之处")
    ap.add_argument("--by", default="agent", choices=VERIFIED_BY, help="核对者")
    a = ap.parse_args(argv)

    if a.verify:
        _b = (lambda v: None if v is None else v == "true")
        for _i in a.verify:
            verify_spec(a.root, _i, _b(a.person_fit), _b(a.no_person), _b(a.prompt_match),
                        fit_reason=a.fit_reason, mismatch=a.mismatch, by=a.by)
            print("[场景验收] 场景%d 看图结论已写入规格（person_fit=%s no_person=%s prompt_match=%s）"
                  % (_i, a.person_fit, a.no_person, a.prompt_match))
    design = a.design or (not a.design and not a.generated)
    generated = a.generated or (not a.design and not a.generated)
    fails, warns, _ = run(a.root, design=design, generated=generated,
                          strict=a.strict, landscape=(False if a.portrait else None))
    if a.strict and fails:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
