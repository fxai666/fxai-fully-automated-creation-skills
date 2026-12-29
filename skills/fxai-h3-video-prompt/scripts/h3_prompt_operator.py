import os
import re
import sys
import json
import argparse

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
SKILLS = os.path.dirname(SKILL)
STD_SCRIPTS = os.path.join(SKILLS, "fxai-standard", "scripts")
SHORT_DRAMA = os.path.join(SKILLS, "fxai-short-drama")
for _p in (SKILL, os.path.join(SKILLS, "fxai-audio-video"), STD_SCRIPTS, SHORT_DRAMA):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from h3_format_gate import (enforce_h3_conversion, scene_definition_body,
                            summary_scene_phrase, summary_interaction_phrase,
                            summary_flow_phrase)
import h3_sound_mode as SM
from audio_video import (KEEP_PERSON_TPL, KEEP_SCENE_TPL, KEEP_PROP_TPL,
                         KEEP_ANIMAL_TPL, keep_person_tpl, fill_keep,
                         subject_identity_kind, load_subject_kinds, load_subject_profiles)
import file_index as fi
import project_assets
import export_shot_prompts as EXP

ROLE_PATH = os.path.join(SKILLS, "fxai-ai-legion", "data", "roles", "H3提示词工程师.json")
OUTPUT = "_h3_payload.json"
SIX_DOC = "六段式提示词.md"
HEAD_RE = re.compile(r"^##\s*分镜\s*(\d+)\s*[｜|]\s*(.*?)（\s*([\d.]+)\s*s\s*[-~]\s*([\d.]+)\s*s\s*）")
KV_RE = re.compile(r"^-\s*([A-Za-z_]+)\s*[:：]\s*(.*)$")
MODALS = ("猛地", "猛然", "霍地", "倏地", "陡然", "骤然", "蓦地", "突然", "忽然", "顿时",
          "立刻", "马上", "缓缓", "徐徐", "狠狠", "拼命", "死命", "使劲", "用力",
          "慢慢", "轻轻", "渐渐")
MOD_BEFORE = re.compile(r"([\u4e00-\u9fa5]{2,12}的)\s*(<Subject\s*\d+\s*>)")

# 镜头描述句式规范的唯一真源：公共规范 28 册《电影镜头描述语言》，不另抄字面量。
# 分镜 → H3 六段式转换一律按「主体 + 运动过程 + 最后什么样」的电影行业描述语言落笔，
# 人物 / 摄影机 / 道具 / 特效 / 附属物 / 环境实体 / 光位风格共用这一册；语义复核由模型按该册逐句判。
CAMERA_NORM_SPEC = "28"


def camera_sentence_norm():
    """返回公共规范 28 册《电影镜头描述语言》全文（转换处与模型复核共用同一份规范真源）。"""
    from film_spec_data import SPEC
    return SPEC[CAMERA_NORM_SPEC].strip()


def load_role():
    if not os.path.isfile(ROLE_PATH):
        raise RuntimeError("缺角色数据：" + ROLE_PATH)
    cfg = json.load(open(ROLE_PATH, encoding="utf-8"))
    need = ("角色", "署名", "产物类型", "审查产物", "专业能力", "词表", "规则", "转换配置")
    lack = [k for k in need if not cfg.get(k)]
    if lack:
        raise RuntimeError("角色数据不完整：%s" % "、".join(lack))
    if cfg["转换配置"].get("profile") != "narrative":
        raise RuntimeError("H3提示词工程师只接受 narrative profile")
    return cfg


def find_storyboard(project):
    direct = os.path.join(project, "分镜剧本.md")
    if os.path.isfile(direct):
        return direct
    found = [os.path.join(project, x) for x in os.listdir(project) if x.endswith("分镜剧本.md")]
    if len(found) == 1:
        return found[0]
    if not found:
        raise FileNotFoundError("缺分镜剧本：" + project)
    raise RuntimeError("分镜剧本不唯一：%s" % "、".join(found))


def find_performance(project):
    direct = os.path.join(project, "表演设计卡.md")
    if os.path.isfile(direct):
        return direct
    found = [os.path.join(project, x) for x in os.listdir(project) if x.endswith("表演设计卡.md")]
    return found[0] if found else ""


def parse_storyboard(path):
    text = open(path, encoding="utf-8").read()
    lines = text.splitlines()
    marks = [(i, HEAD_RE.match(ln)) for i, ln in enumerate(lines)]
    marks = [(i, m) for i, m in marks if m]
    if not marks:
        raise ValueError("分镜剧本里找不到「## 分镜 N｜…（X.XXs - Y.YYs）」标题")
    shots = []
    for k, (start_line, m) in enumerate(marks):
        end_line = marks[k + 1][0] if k + 1 < len(marks) else len(lines)
        rec = {
            "no": int(m.group(1)),
            "title": m.group(2).strip(),
            "start": float(m.group(3)),
            "end": float(m.group(4)),
            "img": "", "sdesc": "", "cam": "", "camf": "",
            "act": "", "head": "", "relay": False, "scene": 0,
        }
        for ln in lines[start_line + 1:end_line]:
            s = ln.strip()
            if s.startswith("引用场景图"):
                rec["scene"] = int(re.sub(r"\D", "", s) or 0)
                continue
            kv = KV_RE.match(s)
            if kv:
                key, val = kv.group(1), kv.group(2).strip()
                if key in ("img", "sdesc", "cam", "camf", "act", "head"):
                    rec[key] = val
                elif key == "relay":
                    rec["relay"] = ("true" in val.lower() or val in ("1", "是"))
        rec["duration"] = round(rec["end"] - rec["start"], 3)
        shots.append(rec)
    return shots


def load_performance(project):
    path = find_performance(project)
    out = {}
    if not path:
        return out
    cur = None
    for ln in open(path, encoding="utf-8").read().splitlines():
        m = re.match(r"^##\s*段(\d+)\b", ln.strip())
        if m:
            cur = int(m.group(1))
            continue
        if cur is not None and ln.strip().startswith("- 具象动作："):
            out[cur] = ln.strip().split("：", 1)[1].strip()
            cur = None
    return out


def load_spec(project):
    path = os.path.join(project, "制作.json")
    spec = json.load(open(path, encoding="utf-8")) if os.path.isfile(path) else {}
    props = [p for p in (spec.get("prop") or []) if isinstance(p, dict) and p.get("mode") == "ref"]
    sfx = {}
    for k, v in (spec.get("scene_sfx") or {}).items():
        try:
            sfx[int(k)] = str(v)
        except (TypeError, ValueError):
            pass
    return spec, props, sfx


# 🔴 空间关系唯一数据源：分镜设计.json 的 cast / axis + 场景清单 objects（2026-12-24 用户定）。
# 详细描述按此建立「主体 + 位置动词 + 场景实物 / 画面方位」的坐标关系，
# 不用「始终在画面内 / 构图保持人物在画面合理位置」这类空话兜底。
_POS_WORD = {
    "左": "画面左侧", "左侧": "画面左侧", "画面左": "画面左侧",
    "中后": "画面中后景", "中后景": "画面中后景",
    "右": "画面右侧", "右侧": "画面右侧", "画面右": "画面右侧",
    "柜台后": "木质柜台后", "中/柜台后": "木质柜台后",
    "中": "画面中部",
}
_SIZE_ORDER = ["远景", "全景", "中全景", "中景", "中近景", "近景"]
_SIZE_RANGE = {
    "大远景": "全身", "远景": "全身", "全景": "全身", "中全景": "膝部以上",
    "中景": "腰部以上", "中近景": "胸部以上", "近景": "肩部以上",
    "特写": "手部", "大特写": "眼部",
}
_CAM_SIZES = ("大远景", "远景", "全景", "中全景", "中景", "中近景", "近景", "特写", "大特写")
_CAM_CLEAN_RE = re.compile(r"缓缓|徐徐|微微|猛地|突然|骤然|顿时|缓慢")


def load_spatial_layout(project):
    """读分镜设计.json 的 cast / axis / scenes，返回 {subject_no: 位置词} 与 {scene_no: objects}。"""
    path = os.path.join(project, "assets", "分镜设计.json")
    if not os.path.isfile(path):
        path = os.path.join(project, "分镜设计.json")
    if not os.path.isfile(path):
        return {}, {}
    try:
        ds = json.load(open(path, encoding="utf-8"))
    except Exception:
        return {}, {}
    positions = {}
    for item in re.split(r"[、，,]", str(ds.get("cast") or "")):
        m = re.match(r"^\s*<Subject\s*(\d+)>\s*[^（(]*[（(]([^）)]+)[）)]", item)
        if m:
            word = m.group(2).strip()
            positions[int(m.group(1))] = _POS_WORD.get(word, word)
    # axis 里写得更全时补充（如「男主中/柜台后」）
    for item in re.split(r"[、，,]", str(ds.get("axis") or "").split("：", 1)[-1]):
        for n, label in ((1, "机器人"), (2, "外星人"), (3, "精灵"), (4, "男主")):
            if label in item and n not in positions:
                for w, pos in _POS_WORD.items():
                    if w in item and len(w) >= 2:
                        positions[n] = pos
                        break
    objects = {}
    for k, v in (ds.get("scenes") or {}).items():
        try:
            objects[int(k)] = [x.strip() for x in str((v or {}).get("objects") or "").split("、") if x.strip()]
        except (TypeError, ValueError):
            pass
    return positions, objects


def spatial_anchor_sentence(present, scene_no, positions, objects, style_line=""):
    """建立首帧画面中每个出场主体与场景实物的空间坐标关系（只写可见画面，不写流程控制）。"""
    objs = objects.get(scene_no) or []
    anchor = next((x for x in objs if any(w in x for w in ("木质柜台", "整排金属储物柜", "旧木门", "玻璃雨檐"))), "")
    cabinet_of = {1: "03 号柜", 2: "07 号柜", 3: "11 号柜"}
    parts = []
    for n in sorted(present):
        pos = positions.get(n) or ("画面左侧" if len(present) > 1 else "画面中央")
        if pos.startswith("画面"):
            phrase = "%s 位于%s" % ("<Subject %d>" % n, pos)
            near = cabinet_of.get(n) if (cabinet_of.get(n) and
                                         any(cabinet_of[n] in o or "03/07/11" in o for o in objs)) else anchor
            if near:
                phrase += "，靠近 %s" % near
        else:
            phrase = "%s 站在%s" % ("<Subject %d>" % n, pos)
        parts.append(phrase)
    tail = "，%s在其后方展开" % anchor if anchor and not any("靠近" in p for p in parts) else ""
    return "首帧：%s%s。" % ("；".join(parts), tail)


def camera_line(cam, camf, k, n):
    """按 10 册专业镜头语言三槽写单镜镜头头：景别 + 机位（运动/方向/高度）+ 取景范围 + 光线质感。

    2026-12-24 收敛：景别与主运镜**严格取自分镜设计 `cam`**，不再按节拍 k 轮转改写
    （那属于程序自由发挥，会偏离原场景设计）；只补齐专业镜头语言里的机位方向/高度/取景范围，
    光线质感取自分镜设计 `camf` 的分段。
    """
    c = _CAM_CLEAN_RE.sub("", str(cam or "")).strip("，。；,; ")
    segs = [x.strip() for x in re.split(r"[｜|]", c) if x.strip()]
    base = segs[min(k, len(segs) - 1)] if segs else "中景，固定机位"
    size = next((s for s in _CAM_SIZES if s in base), "中景")
    motion = next((w for w in ("固定机位", "推近", "拉远", "横移", "侧移", "跟拍", "跟随", "摇升", "摇落", "环绕")
                   if w in base), "固定机位")
    rng = _SIZE_RANGE.get(size, "全身")
    height = "平视" if size in ("远景", "全景", "中全景", "中景") else "略俯"
    direction = ("斜侧" if motion in ("推近", "横移", "侧移", "跟拍", "跟随")
                 else "正面" if motion == "固定机位" else "侧面")
    f = str(camf or "").strip("。；，,; ")
    return "%s，%s机位、%s、%s，取%s，%s。" % (size, direction, height, motion, rng, f)


def used_props_for(shot, props):
    body = " ".join([shot.get("act") or "", shot.get("cam") or "", shot.get("camf") or "",
                     shot.get("head") or "", shot.get("img") or ""])
    return [p for p in props if p.get("name") and str(p["name"]) in body]


def plain(text):
    t = str(text or "")
    for w in MODALS:
        t = t.replace(w + "地", "").replace(w, "")
    for old in ("目光落在", "视线落在", "眼神落在", "两眼落在",
                "目光扫过", "目光抬起", "目光移开", "目光柔和",
                "视线移到", "眼神看向"):
        t = t.replace(old, "两眼看着")
    for old, new in (
        ("眉眼带笑", "两眼看着对方"),
        ("眼睛弯着", "眯起两眼"), ("眼睛眯着笑", "眯起两眼"),
        ("眼睛亮亮地", "抬起手"), ("眼睛一亮看向对方", "两眼看着对方"),
        ("眼睛滴溜溜转", "两眼左右转动"), ("滴溜溜转", "左右转动"),
        ("回头汪汪地招呼", "回头张嘴招呼"), ("汪汪地", "张嘴"),
        ("鼓着腮", "两腮鼓起"), ("抿嘴偷笑", "闭上嘴，两眼看着别处"),
        ("挑眉", "抬起一边眉毛"), ("笑出声", "张开嘴"),
        ("眯着眼笑", "眯起两眼"), ("眼睛亮着", "两眼看着前方"),
        ("尾巴晃着", "尾巴左右摆动"), ("眼睛红着", "两眼睁大"),
    ):
        t = t.replace(old, new)
    # 2026-12-24 用户定：视线只写可拍落点，禁「眼神定住 / 眼神微沉」这类抽象状态词
    # （H3 识别不了、渲染不出；「凝视不眨眼」在 fxai-acting-design 09 册列为恐怖谷禁忌）。
    # 纯状态尾缀直接删，真实视线动作改「两眼看着 / 盯着 X」大白话；没有视线戏就不硬补。
    t = re.sub(r"与\s*(<Subject\s*\d+>)\s*相视", r"两眼看着 \1", t)
    for old, new in (
        ("相视后", "两眼看着对方后"),
        ("一起望向", "两眼看着"), ("抬手望向", "抬手，两眼看着"),
        ("抬眼看见", "两眼看着"), ("抬眼望向", "两眼看着"), ("抬眼看着", "两眼看着"),
        ("把目光落回", "两眼看着"), ("望向", "两眼看着"),
        ("垂眼把", "低头把"), ("抬头迎向", "抬头看着"),
        ("，眼神微沉", ""), ("，眼神定住", ""), ("，眉峰微蹙", ""),
        ("，眼睑轻阖", ""), ("，下眼睑泛红", ""),
        # 只写正在发生的事：否定式状态、元指令、嘴部/书面表情动作一律删（表情交参考图）
        ("垂下眼，单侧嘴角扬起", ""), ("，单侧嘴角扬起", ""), ("垂下眼", "低下头"),
        ("，抿唇", ""), ("，闭上嘴", ""), ("，单侧张开嘴", ""),
        ("，由独立道具图提供", ""),
        ("没有追出去", ""), ("没有转身", ""), ("没有碰到铜把", ""),
        ("柜内未亮，", ""), ("无外光", ""),
    ):
        t = t.replace(old, new)
    t = re.sub(r"(与\s*<Subject\s*\d+>)[^，。；]{0,12}，由独立道具图提供", r"\1", t)
    t = t.replace("，由独立道具图提供", "")
    # 幂等：plain() 在 build_prompt 中可能经过两次，避免「低头看着」被二次替换成「低头看着着」
    t = re.sub(r"低头看(?!着)", "低头看着", t)
    t = re.sub(r"(两眼看着\s*<Subject\s*\d+>)\s*一眼", r"\1", t)
    t = re.sub(r"(两眼看着\s*<Subject\s*\d+>)后", r"\1 后", t)
    # 道具名替换成标签后不得与并列人物标签粘连（「与 <Subject 4> <Subject 6>」）
    t = re.sub(r"(与\s*<Subject\s*\d+>)\s+<Subject\s*\d+>", r"\1", t)
    return t.strip()


def fix_modifier(text):
    t = str(text or "")
    for _ in range(8):
        m = MOD_BEFORE.search(t)
        if not m:
            break
        frag = m.group(1)
        inner = re.sub(r"^(?:画面|镜头)?把?", "", frag[:-1]).strip()
        subject = m.group(2)
        if inner.endswith(("上", "里", "前", "后", "边", "旁", "侧")):
            rep = "%s，位于%s，" % (subject, inner)
        else:
            rep = "%s，%s，" % (subject, inner)
        t = t[:m.start()] + rep + t[m.end():]
    return t


def safe(text):
    return fix_modifier(plain(text))


def cam_segs(s):
    return [safe(x) for x in re.split(r"[｜|]", s or "") if x.strip()]


def fmt_at(seconds):
    ms = int(round(float(seconds) * 1000))
    m, rem = divmod(ms, 60000)
    s, milli = divmod(rem, 1000)
    return "At %02d:%02d.%03d," % (m, s, milli)


def appears(tag, beats, scene_no=7):
    """按详细描述的分镜块统计 `<Subject N>` 实际出场镜号；未出场返回空列表。"""
    if isinstance(beats, str):
        parts = re.split(r"(\[Shot\s*\d+\])", beats)
        cur, hit, all_shots = None, [], []
        for part in parts:
            m = re.match(r"^\[Shot\s*(\d+)\]$", part.strip())
            if m:
                cur = int(m.group(1))
                all_shots.append(cur)
                continue
            if cur is not None and tag in part and cur not in hit:
                hit.append(cur)
        if tag == "<Subject %d>" % scene_no:
            return sorted(set(all_shots))
        return hit
    if tag == "<Subject %d>" % scene_no:
        return list(range(1, len(beats) + 1))
    return [k + 1 for k, bt in enumerate(beats) if tag in bt]


def renumber_subjects(prompt, mapping):
    """把整条六段式里的 <Subject G> / <Picture G> 按 {全局槽位: 本镜局部号} 一次性重编号。

    单次正则替换，避免 1→2、2→3 连锁覆盖；上游分镜剧本用全局编号，
    最终 H3 提示词必须按本镜出场主体从 1 连续编号，参考图同步裁剪。
    """
    def _sub(m):
        return "<%s %d>" % (m.group(1), mapping.get(int(m.group(2)), int(m.group(2))))
    return re.sub(r"<(Subject|Picture)\s*(\d+)\s*>", _sub, prompt)


def build_prompt(shot, props, perf_text, sfx, subject_kinds=None, n_char=2,
                 subject_profiles=None, summary_action="narrative", layout=None,
                 prop_indices=None):
    # 返回 (六段式提示词, subject_map={局部号: 全局槽位})；
    # 全局槽位 1..n_char=人物、n_char+1=场景、n_char+1+道具声明序号=道具。
    dur = float(shot["duration"])
    # 主体编号按实际人物数生成（2026-12-16）：n_char 个人物 → 场景 → 道具，
    # 与实际挂载参考图（char_rels + 场景 + 道具）一一对应，杜绝「提示词引用7张实际只挂3张」。
    n_char = max(1, int(n_char or 2))
    scene_no = n_char + 1
    prop_start = scene_no + 1
    act = safe(shot.get("act"))
    # 🔴 2026-12-24 用户定（最高优先级）：`head` 是 relay 续接开关的流程控制字段，
    # 绝不进入 H3 提示词；「构图保持人物在画面合理位置 / 始终在画面内」同样是空话，一律删。
    cam = safe(shot.get("cam"))
    camf = safe(shot.get("camf"))
    prop_slot = {}
    for idx, p in enumerate(props or []):
        name = str(p.get("name") or "").strip()
        if not name:
            continue
        global_prop_idx = (prop_indices[idx] if prop_indices and idx < len(prop_indices)
                           else idx)
        prop_slot[prop_start + idx] = scene_no + 1 + global_prop_idx
    for i, p in enumerate(props or [], prop_start):
        name = str(p.get("name") or "").strip()
        if not name:
            continue
        tag = "<Subject %d>" % i
        act = act.replace(name, tag)
        cam = cam.replace(name, tag)
        camf = camf.replace(name, tag)
    # 「整体音效」只写本场景实际发生的具体物理声，禁兜底式 / 否定式元说明；
    # 未登记 scene_sfx 时直接报错，逼项目把真实环境声与动作声登记清楚（2026-12-24 用户定）。
    scene_key = int(shot.get("scene") or 0)
    sound = str(sfx.get(scene_key, "") or "").strip()
    if not sound:
        raise RuntimeError("镜%s 缺 制作.json.scene_sfx[%d] 场景物理声——"
                           "只写本场景实际能听见的具体声音（雨点敲玻璃雨檐、金属柜门合拢的闷响…），"
                           "禁写兜底或否定式元说明" % (shot.get("no"), scene_key))
    source = safe(perf_text) or act
    beats = [safe(x) for x in re.split("[；;]", source) if x.strip()]
    while len(beats) < 2:
        beats.append("人物维持当前姿态，继续手上的动作")
    beats = beats[:4]
    n = len(beats)
    camfs = cam_segs(camf)
    while len(camfs) < n:
        camfs.append(camfs[-1] if camfs else camf)
    camfs = camfs[:n]
    fracs = {2: (0.0, 0.50), 3: (0.0, 0.36, 0.70), 4: (0.0, 0.26, 0.52, 0.78)}[n]
    positions, objects = layout if layout else ({}, {})
    # 首镜空间锚定：本镜全部出场主体与场景实物 / 画面方位的坐标关系（来自分镜设计 cast/axis 与场景清单）
    first_present = set(int(x) for x in re.findall(r"<Subject\s*(\d+)\s*>", " ".join(beats))) & set(range(1, n_char + 1))
    anchor = spatial_anchor_sentence(first_present or {1}, scene_no, positions, objects)
    blocks = []
    for k, bt in enumerate(beats):
        bt = re.sub(r"^承接上镜[^，]*[，,]\s*", "", bt).strip().rstrip("，。；,;")
        t = round(dur * fracs[k], 2)
        if k == 0:
            cl = camera_line(cam, camf, 0, n)
            blocks.append("[Shot 1] %s%s\n%s %s。\n" % (cl, anchor, fmt_at(0.0), bt))
        else:
            # 同一条提示词里的后续动作拍严格按分镜设计 act 的时间轴写，
            # 不虚构切镜、不重复/轮转镜头头（分镜设计每镜只给一个 cam）。
            blocks.append("%s %s。\n" % (fmt_at(t), bt))
    detail = ("目标视频采用电影感、自然主义的故事片风格，实景环境取自 <Subject %d>。\n"
              % scene_no) + "".join(blocks)
    subj, retain = [], []
    # 本镜出场主体 = 详细描述里实际出现的 <Subject N> + 恒出的场景（2026-12-24 用户定）；
    # 未出场主体不写主体定义 / 延续分析 / 摘要，门禁 _audit_subject_presence 同步硬验。
    present = set(int(x) for x in re.findall(r"<Subject\s*(\d+)\s*>", detail)) | {scene_no}
    # 主体身份词直接复用角色资产登记（人物清单 / 全局角色库）：
    #   女机器人 / 女外星人 / 女精灵 / 男人 —— 不再一律退化为「人物」；
    #   固有特征取自资产登记，延续分析统一「人物造型[、具体特征]、五官发型、服装配饰等全部外观完全保留」。
    # 由统一出口 subject_identity_kind / subject_profile 判定，门禁 h3_format_gate 同步核验。
    for _n in range(1, n_char + 1):
        if _n not in present:
            continue
        _prof = (subject_profiles[_n - 1]
                 if subject_profiles and _n <= len(subject_profiles) else None)
        _kind, _ident = (_prof["kind"], _prof["identity"]) if _prof else (
            subject_kinds[_n - 1] if subject_kinds and _n <= len(subject_kinds)
            else ("人物", "人物"))
        subj.append("<Subject %d> 是 <Picture %d> 中的%s。" % (_n, _n, _ident))
        _keep = (KEEP_ANIMAL_TPL if _kind == "动物" else
                 KEEP_PROP_TPL if _kind == "道具" else
                 KEEP_SCENE_TPL if _kind == "场景" else
                 keep_person_tpl(_prof["retention"],
                                 _prof.get("retention_features") or _prof["signature_features"]) if _prof
                 else KEEP_PERSON_TPL)
        retain.append("<Subject %d> (appears in %s): fully_preserved - %s" % (
            _n, "、".join("[Shot %d]" % x for x in appears("<Subject %d>" % _n, detail)),
            fill_keep(_keep, _n)))
    subj.append("<Subject %d> %s" % (scene_no, scene_definition_body(scene_no)))
    retain.append("<Subject %d> (appears in %s): fully_preserved - %s" % (
        scene_no, "、".join("[Shot %d]" % x for x in appears("<Subject %d>" % scene_no, detail, scene_no)),
        fill_keep(KEEP_SCENE_TPL, scene_no)))
    for i, p in enumerate(props or [], prop_start):
        if i not in present:
            continue
        tag = "<Subject %d>" % i
        subj.append("%s 是 <Picture %d> 中的道具。" % (tag, i))
        retain.append("%s (appears in %s): fully_preserved - %s" % (
            tag, "、".join("[Shot %d]" % x for x in appears(tag, detail)), fill_keep(KEEP_PROP_TPL, i)))
    people = "、".join("<Subject %d>" % n for n in sorted(present) if n != scene_no) or "<Subject 1>"
    _clean_beats = []
    for _b in beats:
        _b = re.sub(r"^承接上镜[^，]*[，,]\s*", "", safe(_b))
        _b = re.sub(r"[，,]?\s*照片上是[^。]*$", "", _b).strip().rstrip("，。；,; ")
        if _b:
            _clean_beats.append(_b)
    interaction = summary_interaction_phrase(_clean_beats)
    _shot_n = len(re.findall(r"^\[Shot\s*\d+\]", detail, re.M))
    flow = summary_flow_phrase(cam=cam, shot_count=_shot_n)
    summary = "[reference generation] " + summary_scene_phrase(summary_action, people, scene_no)
    if interaction:
        summary += interaction
    if flow:
        summary += flow
    text = (
        "主体定义:\n" + "\n".join(subj) + "\n"
        "\n摘要:\n" + summary + "\n"
        "\n延续分析:\n" + "\n".join(retain) + "\n"
        "\n详细描述:\n" + detail + "\n"
        "\n整体音效:\n" + sound + "\n"
        "\n非叙事音乐:\n无"
    )
    # 本镜局部连续编号：只保留实际出场主体，按全局槽位升序分配 1..K，
    # 并输出 {局部号: 全局槽位} 供提交端同步裁剪参考图。
    ordered = sorted(present)
    mapping = {g: prop_slot.get(g, g) for g in ordered}
    local_map = {g: k for k, g in enumerate(ordered, 1)}
    subject_map = {local_map[g]: mapping[g] for g in ordered}
    return renumber_subjects(text, local_map), subject_map


def subject_audit_context(project, spec):
    """从项目角色资产登记构造门禁所需的主体特征与性别映射。"""
    names = list((spec or {}).get("characters") or (spec or {}).get("char_rels") or {})
    profiles = load_subject_profiles(spec, project_root=project)
    for i, p in enumerate(profiles):
        p["name"] = names[i] if i < len(names) else ""
    features = {i + 1: (p.get("retention_features") or p["signature_features"])
                for i, p in enumerate(profiles)
                if (p.get("retention_features") or p.get("signature_features"))}
    identities = {i + 1: p["identity"] for i, p in enumerate(profiles) if p.get("identity")}
    retentions = {i + 1: p["retention"] for i, p in enumerate(profiles) if p.get("retention")}
    char_rels = (spec or {}).get("char_rels") or {}
    gender_map = {}
    for name, ref in char_rels.items():
        prof = next((x for x in profiles if x.get("name") == name), None)
        if prof and prof.get("gender") and ref:
            gender_map[str(ref).replace("\\", "/")] = prof["gender"]
    return profiles, features, gender_map, identities, retentions


def subject_images_for(subject_map, n_char, scene_rel=None, char_rels=None, prop_rels=None):
    """按本镜 {局部号: 全局槽位} 映射展开实际参考图顺序，与 H3 <Picture N> 一一对应。"""
    chars = char_rels or ["char%d.png" % k for k in range(1, n_char + 1)]
    props = prop_rels or []
    out = []
    for local in sorted(int(k) for k in (subject_map or {})):
        g = int(subject_map[local])
        if g <= n_char:
            out.append(chars[g - 1])
        elif g == n_char + 1:
            out.append(scene_rel or "scene.png")
        else:
            idx = g - n_char - 2
            out.append(props[idx] if idx < len(props) else "prop%d.png" % (idx + 1))
    return out


def audit(prompts, extras, n_char=2, signature_features=None, gender_map=None,
          identity_map=None, retention_map=None, summary_action="narrative",
          subject_maps=None, summary_slots=None, sound_mode=None):
    payload, bindings = [], []
    for i, p in enumerate(prompts):
        sm = subject_maps[i] if subject_maps and i < len(subject_maps) else None
        bindings.append({int(k): int(v) for k, v in sm.items()} if sm else {})
        if sm:
            # 本镜按实际出场主体局部连续编号，参考图同步裁剪，不多挂一张。
            payload.append({"prompt": p, "images": subject_images_for(sm, n_char)})
        else:
            n = int(extras[i]) if i < len(extras) else 0
            # 真实素材数（2026-12-16）：n_char 人物 + 1 场景 + n 道具，与服务端口径一致。
            payload.append({"prompt": p,
                            "images": ["char%d.png" % k for k in range(1, n_char + 1)]
                                      + ["scene.png"]
                                      + ["prop%d.png" % k for k in range(1, n + 1)]})
    bad = enforce_h3_conversion(payload, profile="narrative", require_review=False,
                                summary_action=summary_action, summary_slots=summary_slots,
                                signature_features=signature_features,
                                gender_map=gender_map,
                                identity_map=identity_map,
                                retention_map=retention_map,
                                subject_bindings=bindings,
                                exact_media=bool(subject_maps),
                                **SM.gate_kwargs(sound_mode))
    if bad:
        raise RuntimeError("H3 narrative 门禁未过（%d 项）：\n  - %s"
                           % (len(bad), "\n  - ".join(str(x) for x in bad[:40])))
    return True


def build_document(cfg, shots, prompts, extras, subject_maps=None):
    return {
        "角色": cfg["角色"],
        "署名": cfg["署名"],
        "审查产物": cfg["审查产物"],
        "profile": cfg["转换配置"]["profile"],
        "prompts": [
            {"no": s["no"], "title": s["title"], "prompt": prompts[i], "extras": extras[i],
             "subject_map": {str(k): v for k, v in (subject_maps[i] if subject_maps and i < len(subject_maps) else {}).items()}}
            for i, s in enumerate(shots)
        ],
    }


def parse_payload(text):
    return json.loads(text or "")


def document_text(data):
    return json.dumps(data, ensure_ascii=False, indent=2)


def standard_doc(project, shots, prompts, spec, props, subject_maps=None):
    char_rels = [str(x).replace("\\", "/") for x in (spec.get("char_rels") or {}).values() if x]
    n_char = max(1, len(char_rels))
    while len(char_rels) < n_char:
        char_rels.append("人物%d.png" % (len(char_rels) + 1))
    sd = str(spec.get("server_subdir") or "shortdrama_yishengxiangyue").strip("/")
    prop_rels = project_assets.get(project, "prop_rels")
    prop_all = [str(p).replace("\\", "/") if p else "%s/prop_%03d.png" % (sd, k + 1)
                for k, p in enumerate(prop_rels)]
    rows = []
    for i, s in enumerate(shots):
        sm = subject_maps[i] if subject_maps and i < len(subject_maps) else None
        if sm:
            # 与提交端同一映射：本镜只挂实际出场主体对应的参考图，顺序与局部 <Subject N> 一致。
            imgs = subject_images_for(sm, n_char,
                                      scene_rel="%s/scene_%03d.png" % (sd, int(s.get("scene") or 0)),
                                      char_rels=char_rels, prop_rels=prop_all)
        else:
            imgs = char_rels[:n_char] + ["%s/scene_%03d.png" % (sd, int(s.get("scene") or 0))]
            names = [str(p.get("name") or "") for p in used_props_for(s, props)]
            for nm in names:
                idx = next((k for k, p in enumerate(props) if str(p.get("name") or "") == nm), 0)
                imgs.append(prop_all[idx] if idx < len(prop_all) else "%s/prop_%03d.png" % (sd, idx + 1))
        rows.append({
            "no": s["no"],
            "duration": s["duration"],
            "prompt": prompts[i],
            "images": imgs,
            "relay": bool(shots[i + 1]["relay"]) if i + 1 < len(shots) else False,
        })
    size = spec.get("size") or {}
    width = int(size.get("mv_width") or 1280)
    height = int(size.get("mv_height") or 768)
    doc = EXP.build_doc(rows, project, board=fi.path(project, "分镜剧本.md"),
                        width=width, height=height, audio_mode="系统生成")
    start = doc.find("\n## 场景一")
    if start >= 0:
        spec_line = re.search(r"\*\*规格\*\*：[^\n]+", doc[:start])
        head = "# 六段式提示词（H3 出片用）\n\n"
        if spec_line:
            head += spec_line.group(0) + "\n\n"
        doc = head + doc[start + 1:]
    cut = doc.find("\n## 附：本集提交参数")
    if cut >= 0:
        doc = doc[:cut].rstrip() + "\n"
    return doc


def _summary_action_of(project):
    """项目级摘要动作类型：制作.json.prompt_rules.summary_action，缺省 narrative。"""
    p = os.path.join(project, "制作.json")
    if not os.path.isfile(p):
        return "narrative"
    try:
        spec = json.load(open(p, encoding="utf-8"))
    except Exception:
        return "narrative"
    return ((spec.get("prompt_rules") or {}).get("summary_action") or "narrative")


def check_existing(project, cfg, shots, props, sound_mode=None):
    path = os.path.join(project, OUTPUT)
    if not os.path.isfile(path):
        raise FileNotFoundError("缺 H3提示词工程师内部产物；先执行 H3提示词转换节点")
    data = parse_payload(open(path, encoding="utf-8").read())
    rows = data.get("prompts") or []
    if len(rows) != len(shots):
        raise RuntimeError("%s 提示词条数 %d 与分镜 %d 不符"
                           % (OUTPUT, len(rows), len(shots)))
    prompts, extras, subject_maps = [], [], []
    for i, row in enumerate(rows, 1):
        p = str(row.get("prompt") or "").strip()
        if not p:
            raise RuntimeError("%s 第%d条提示词为空" % (OUTPUT, i))
        if int(row.get("no") or 0) != shots[i - 1]["no"]:
            raise RuntimeError("%s 第%d条镜号不符" % (OUTPUT, i))
        prompts.append(p)
        extras.append(int(row.get("extras") or 0))
        sm = row.get("subject_map") or {}
        subject_maps.append({int(k): int(v) for k, v in sm.items()})
    _spec = json.load(open(os.path.join(project, "制作.json"), encoding="utf-8")) if os.path.isfile(os.path.join(project, "制作.json")) else {}
    n_char = max(1, len([x for x in (_spec.get("char_rels") or {}).values() if x]))
    _profiles, _features, _genders, _idents, _rets = subject_audit_context(project, _spec)
    audit(prompts, extras, n_char, signature_features=_features,
          gender_map=_genders, identity_map=_idents, retention_map=_rets,
          summary_action=_summary_action_of(project),
          subject_maps=subject_maps if any(subject_maps) else None, summary_slots=3,
          sound_mode=sound_mode)
    six = fi.path(project, SIX_DOC)
    if not os.path.isfile(six):
        raise FileNotFoundError("缺标准六段式提示词：%s" % six)
    print("%s 六段式提示词 %d 段全部通过 H3 narrative 门禁，标准文档已就位" % (cfg["署名"], len(prompts)))


def apply(project, cfg, sound_mode=None):
    shots = parse_storyboard(find_storyboard(project))
    perf = load_performance(project)
    spec, props, sfx = load_spec(project)
    profiles, features, genders, identities, retentions = subject_audit_context(project, spec)
    subject_kinds = [(p["kind"], p["identity"]) for p in profiles]
    n_char = max(1, len([x for x in (spec.get("char_rels") or {}).values() if x]))
    prompts, extras, subject_maps = [], [], []
    summary_action = _summary_action_of(project)
    layout = load_spatial_layout(project)
    prop_decl_names = [str(p.get("name") or "") for p in (props or [])]
    for s in shots:
        up = used_props_for(s, props)
        prop_indices = [prop_decl_names.index(str(p.get("name") or ""))
                        for p in up if str(p.get("name") or "") in prop_decl_names]
        text, smap = build_prompt(s, up, perf.get(s["no"], ""), sfx, subject_kinds,
                                  n_char, subject_profiles=profiles,
                                  summary_action=summary_action, layout=layout,
                                  prop_indices=prop_indices)
        prompts.append(text)
        subject_maps.append(smap)
        extras.append(len(up))
    audit(prompts, extras, n_char, signature_features=features,
          gender_map=genders, identity_map=identities, retention_map=retentions,
          summary_action=summary_action, subject_maps=subject_maps, summary_slots=3,
          sound_mode=sound_mode)
    data = build_document(cfg, shots, prompts, extras, subject_maps)
    with open(os.path.join(project, OUTPUT), "w", encoding="utf-8", newline="\n") as f:
        f.write(document_text(data))
    fi.write_text(project, SIX_DOC, standard_doc(project, shots, prompts, spec, props, subject_maps))
    print("%s 已生成 %s（%d 段，门禁通过）"
          % (cfg["署名"], fi.path(project, SIX_DOC), len(prompts)))


def main(argv=None):
    ap = argparse.ArgumentParser(description="H3提示词工程师：分镜转 H3 narrative 提示词")
    ap.add_argument("project")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--apply", action="store_true")
    g.add_argument("--check", action="store_true")
    ap.add_argument("--sound-mode", default=None, help="声音模式签名：内置台词 / 外置配音 / 内置解说")
    args = ap.parse_args(argv)
    cfg = load_role()
    project = os.path.abspath(args.project)
    print("[镜头描述语言规范] 分镜→H3 转换按公共规范 %s 册《电影镜头描述语言》：主体在前 + 运动过程 + 最后什么样；"
          "人物 / 摄影机 / 道具 / 附属物 / 环境实体 / 光位风格统一口径；语义门禁由模型逐句复核。" % CAMERA_NORM_SPEC)
    mode = SM.resolve(project, args.sound_mode)
    if args.check:
        shots = parse_storyboard(find_storyboard(project))
        _, props, _ = load_spec(project)
        check_existing(project, cfg, shots, props, sound_mode=mode)
    else:
        apply(project, cfg, sound_mode=mode)
    return 0


if __name__ == "__main__":
    sys.exit(main())
