# -*- coding: utf-8 -*-
"""叙事连贯性门禁（Narrative Continuity Gate）—— 提交渲染前最后一道「接不接得上」检查。

为什么要有它（2026-12-07 用户定，EP08 镜4→镜5 事故）：
    短剧过完格式/台词/时长/场景规格四道门，仍可能整集"每镜都对、接起来不对"——
    EP08 段4→段5 同一间办公室、同一场对话，本该一镜到底续接，却被 run 脚本一刀切
    `relay=False` 全断；段5 还让林母"从衣架上取下外套"，而场景规格 106 根本没有衣架，
    H3 凭空造出一个衣架（成片已确认）。观众看到的是：场景跳、家具冒出来、动作接不上。
    这些问题单镜自检查不出来，必须在**整集组装完成后**按「相邻镜 + 场景清单 + 因果链」整体核对。

专业影视里这套东西叫什么：
    - 镜头之间接得上 = **剪辑连贯性 / 连续性剪辑（continuity editing）**，核心是
      「动作接动作（match cut）」「180 度轴线」「视线匹配（eyeline match）」；
    - 场景/道具前后一致 = **场面调度连续性（continuity of décor / props）**，即"不穿帮"；
    - 剧情因果与人物行为前后一致 = **叙事连贯性（narrative continuity）/ 因果链（causal chain）**。
    破坏它的后果行话叫"**跳轴 / 不连贯 / 穿帮**"。本模块把这三样都变成提交前硬门禁。

死规矩两条（2026-12-09 用户定，程序固化、不靠描述）：
    甲. 台词点名的人物必须在画内：台词 <d> 里点了谁的名字、且剧情上这人需要参与这段
        对话，谁就必须在本镜 subjects 里，缺席即拦（audit_named_present）。
        纯背后提及（剧情上他本来就不需要在这个场景）可豁免，但豁免必须
        named_exempt={"角色名": "理由"}——没理由的豁免不算数。
    乙. 相邻同场景、人物绑定序列不变的两镜，续接必须打开：relay=False 且未写断因即拦
        （audit_relay_open）。返修提交时接点由 drama_pipeline.ensure_relay_for_rework
        自动从上一段成片末帧补齐，程序侧不靠人记得。
    这两条在 audit_episode 里自动跑，run 脚本无需单独调用。

三道检查（audit_episode 一次跑完，返回违规列表，空=通过）：
    1. 场景物理连续性 audit_physical():
       同场景相邻镜的「人物位置/家具/关键道具」必须在表述上接得上：
       - 同一间场景连着两镜却显式断开续接（relay=False）且无正当理由 → 报（应续接，或写明换机位/正反打/景别跨档/时间跳）；
       - 后一镜冒出前一镜场景规格里没有的家具/陈设 → 交给 scene_spec.audit_shot 的 invented 拦（本模块不重复，只提示）；
       - 关键道具（外套/伞/存储卡等）在跨镜间状态突变（拿→放→又凭空拿）→ 报。
    2. 叙事因果连续性 audit_causal():
       相邻镜的因果推动要成立：
       - 台词里"谁举报/谁栽赃/谁举证"的指认，与全集的「角色功能表」比对，换人即报；
       - 承接句（每集脚本头部的「承接句」）里的角色，须在本集有实际台词或动作。
    3. 续接一致性 audit_relay():
       相邻同场景镜，人物绑定序列不变、无景别跨档/时间跳声明，却一镜 relay=True 一镜 relay=False
       造成末帧串位风险 → 报。

用法（run 脚本 preflight 里，所有其它门禁之后、提交之前）：
    import narrative_gate
    bad = narrative_gate.audit_episode(SHOTS, SERIES_ROOT, storyboard_path=..., cast_map=...)
    if bad:
        print('[叙事连贯性] 不通过 %d 项:' % len(bad)); [print('  -', x) for x in bad]
        ...

返修门禁（2026-12-11 用户定，硬）：单镜/不连续镜返修时 build_workflow 跳过 audit_episode，
但返修镜必须与前后镜衔接连贯——只看本镜会漏掉「该在场的人没了」。改调：
    bad = narrative_gate.audit_rework_continuity(SHOTS, [返修镜号...], cast_map=...)
    复用上述全部判据、只保留涉及返修镜的项，另加「同场景前后镜在场人物一致性」。
    SHOTS 传全集（含未返修镜），门禁才有前后镜上下文。

设计原则：
    - 只报"机器能确证"的；拿不准的一律不报（宁可漏一个，不可误伤正常剪辑）。
    - 显式声明优先：作者在 shot 里写 relay_reason / continuity_note 说明为何断开/跳变，
      门禁据此放行——把"为什么这么剪"从作者脑子里固化进数据。
    - 历史集（EP01-EP05）不追溯：这几集是交付旧稿；新门禁从启用之日起对新写的集生效。
"""

import os
import re

# ---- 可配置的「角色功能表」：一件事在本剧里固定由谁做，换人就是叙事串位。
# 由项目在 run 脚本或项目定义里覆盖；这里只放《重生后送女儿》全剧通用锚点。
DEFAULT_ROLE_FUNCTIONS = {
    "栽赃实施者": "陆青野",
    "栽赃受害者": "小刘",
    "举证记录者": "周景辞",
    "栽赃举报人": "陆青野",
    "护短附和者": "书禾",
    "裁判立规矩者": "林母",
}

# 台词里出现这些词，就触发「谁做的」功能核对
_FUNC_CUES = (
    ("栽赃", ("栽赃实施者",)),
    ("举报", ("栽赃举报人",)),
    ("报案", ("栽赃举报人",)),
    ("偷", ("栽赃实施者",)),
    ("塞进", ("栽赃实施者",)),
    ("存储卡", ("举证记录者",)),
    ("监控", ("举证记录者",)),
    ("记账", ("举证记录者",)),
)

# 场景 key：从 shot 的 scene / images 里取场景图编号，用于判断是不是"同一间"
_SCENE_NUM_RE = re.compile(r"(\d{3})\.png")

# 续接断开的正当理由（写在 shot['relay_reason'] 里），有这些就放行
VALID_RELAY_REASONS = (
    "正反打", "换机位", "景别跨档", "时间跳", "切镜", "另起一场", "转场",
    "反打", "特写", "插入镜头", "空镜", "切出", "倒叙", "闪回",
    "人物进出", "换人", "人物组合", "走位变化",
)

# 关键道具状态词：拿了→放了→又拿，中间若无"取/拿"动作就是凭空出现
_PROP_TAKE_RE = re.compile(r"(?:从.{0,8}取下|拿起|攥着|撑起|接过|掏出|抽出)")
_PROP_DROP_RE = re.compile(r"(?:放下|搁下|递给|放进口袋|交出|收起)")


def _scene_key(shot):
    """取场景编号字符串；取不到返回 None（场景不明时不判断续接，防误报）。"""
    raw = shot.get("scene") or ""
    if raw:
        m = _SCENE_NUM_RE.search(str(raw))
        if m:
            return m.group(1)
    for im in (shot.get("images") or []):
        m = _SCENE_NUM_RE.search(str(im))
        if m:
            return m.group(1)
    return None


def _cast(shot):
    """本镜画内人物参考图（约定人物图在前、场景图在最后一张，所以去掉末张）。"""
    imgs = list(shot.get("images") or [])
    return tuple(imgs[:-1]) if len(imgs) > 1 else ()


def _prompt_text(shot):
    return shot.get("prompt") or "" or (shot.get("detail") or "")


_MOTION_BREAKS = (
    "换机位", "景别跨档", "时间跳", "正反打", "反打", "特写",
    "插入镜头", "空镜", "切出", "闪回", "倒叙", "另起一场", "转场",
)


def _has_relay_reason(shot):
    txt = str(shot.get("relay_reason") or shot.get("continuity_note") or "")
    return any(r in txt for r in VALID_RELAY_REASONS)


def audit_relay(shots):
    """相邻同场景镜断开续接（relay=False）却没写理由 → 报，要求补理由或续接。

    🔴 定位（2026-12-07）：断开源接本身**不是错**——正反打、换机位、景别跨档、时间跳
    都是合法剪辑，H3 续接还会串位。这里强制的是「断得有据」：每一处 relay=False 都要
    在 shot 里写 relay_reason。一刀切全断且无理由（EP08 的做法）会被逐条报出来。
    """
    out = []
    for i in range(1, len(shots)):
        prev, cur = shots[i - 1], shots[i]
        k0, k1 = _scene_key(prev), _scene_key(cur)
        if not k0 or k0 != k1:
            continue
        # 人物序列变了（有人进/出），自动断是合理的，但仍要有理由
        cast_changed = set(_cast(prev)) != set(_cast(cur))
        if prev.get("relay") is False and not _has_relay_reason(prev):
            tail = "（画内人物有进出）" if cast_changed else "（画内人物未变）"
            out.append(
                "镜%d→镜%d 同一场景(%s)%s，断开续接（relay=False）却未写断开理由——"
                "请确认是否动作连续需要续接；若确实要切，在 shot 写 relay_reason"
                "（正反打/换机位/景别跨档/时间跳/人物进出）"
                % (i, i + 1, k0, tail))
    return out


def audit_relay_open(shots):
    """死规矩乙（2026-12-09 用户定）：相邻同场景、人物绑定序列不变 → 续接必须打开。

    判据：
    - 前镜没有显式 relay=False（relay=None/True 都表示「本该续」）；
    - 前后两镜同场景（_scene_key 相同）；
    - 前后两镜人物绑定**有序序列**相同（_cast：没人进/出、Subject 位没换）——
      此时 H3 续接不会串位，断开纯属浪费连续性，必须打开；
    - 序列变了仍允许断（人物进出/换机位），但那是 audit_relay 管的「断得有据」，不重复报。
    """
    out = []
    for i in range(1, len(shots)):
        prev, cur = shots[i - 1], shots[i]
        k0, k1 = _scene_key(prev), _scene_key(cur)
        if not k0 or k0 != k1:
            continue
        _ca, _cb = _cast(prev), _cast(cur)
        _a, _b = set(_ca), set(_cb)
        if not (_a <= _b or _b <= _a):
            continue                      # 整批换人，断开合理
        if prev.get("relay") is True:
            continue                      # 已续
        _why = str(prev.get("relay_reason") or prev.get("continuity_note") or "")
        # 人物绑定有序序列完全相同＝同组人同场景接着演，续接必开，泛化断因不算数。
        # 断因须写明具体机位变化（如「换机位：正打转反打、机位切到人物右后方」）。
        if _ca == _cb:
            _GENERIC = ("换机位：对话正反打切镜", "换机位：对话收尾切镜", "换机位：对话切镜")
            if any(r in _why for r in _MOTION_BREAKS) and _why not in _GENERIC and _why:
                continue
            out.append(
                "镜%d→镜%d 同场景(%s)且人物绑定序列完全相同（%s），续接必须打开——"
                "同一组人接着演，断开会丢场景家具与连续性；泛化断因「%s」无效，"
                "确要切镜须写明具体机位/景别变化"
                % (i, i + 1, k0, "/".join(_ca), _why or "无断因"))
            continue
        if prev.get("relay") is False and any(r in _why for r in _MOTION_BREAKS):
            continue                      # 真有镜头语言上的断因（换机位/景别跨档/时间跳）
        out.append(
            "镜%d→镜%d 同场景(%s)且人物只进不出或只出不进，续接必须打开——"
            "人物进出不算断因：进场的写走进画面、退场的写走出画面，末帧钉住正好接上；"
            "确要切镜只能写换机位/景别跨档/时间跳这类断因"
            % (i, i + 1, k0))
    return out


# 🔴 入场动作门禁（2026-12-13 用户定，程序即规则）：新人物进场必须写走进来的动作。
# 规范 01 册 0.5 节：本镜新出现的人，按剧情从画面外走进来（从画面左侧/右侧走过来…）；
# 上一镜没有、本镜直接站着＝凭空冒出来，出戏。相邻同场景镜靠程序比对人物图差集硬判。
_ENTRANCE_RE = re.compile(
    r"从画面(?:左|右)?侧?(?:过道)?走(?:进|过)?来"
    r"|从画面(?:左|右)边走(?:进|过)?来"
    r"|从画面外走(?:进|过)?来"
    r"|沿(?:左|右)侧过道走(?:进|过)来"
    r"|从(?:左|右)侧(?:过道)?走(?:进|过)来"
    r"|走进画面"
    r"|推门(?:而入)?"
    r"|(?:登场|入场|进场)"
    r"|(?:enters?|walks? in|comes? in|steps? in|steps? into)", re.I)


def audit_entrance(shots):
    """首次出场的人物必有走进来动作（2026-12-13 用户定）。

    判据：同一连续场景段内，本镜 cast 比上一镜多出、且本段此前从未出场的人物（首次出场），
    本镜提示词须含入场动作（_ENTRANCE_RE）。跨场景 / 首镜 / 本段已出场过的人物（切回机位）不判。
    """
    out = []
    seen = set()
    prev_key = None
    for i, cur in enumerate(shots):
        k = _scene_key(cur)
        cast_cur = set(_cast(cur))
        if i == 0 or k != prev_key:
            seen = set(cast_cur)
        else:
            prev = shots[i - 1]
            added = [p for p in _cast(cur) if p not in set(_cast(prev))]
            first_time = [p for p in added if p not in seen]
            if first_time and not _ENTRANCE_RE.search(_prompt_text(cur)):
                out.append(
                    "镜%d→镜%d 同场景(%s)首次出场人物 %s，本镜「详细描述」必须写ta从画面外走进来的动作——"
                    "按规范 0.5 节写「从画面右侧走过来、停在…身侧」"
                    % (i, i + 1, k, "/".join(first_time)))
            seen |= cast_cur
        prev_key = k
    return out


def audit_physical(shots):
    """关键道具跨镜状态突变：前镜放下、后镜却仍拿着（或反之）且中间无重新取的动作。"""
    out = []
    # 只查最常见的三样，靠正则扫提示词；拿不准不报
    for i in range(1, len(shots)):
        cur = _prompt_text(shots[i])
        prev = _prompt_text(shots[i - 1])
        for prop in ("外套", "伞", "存储卡", "硬盘", "手机"):
            dropped = any((m.group(0)) for m in _PROP_DROP_RE.finditer(prev) if prop in prev[max(0, m.start() - 12):m.end() + 4])
            taken = any((m.group(0)) for m in _PROP_TAKE_RE.finditer(cur) if prop in cur[max(0, m.start() - 12):m.end() + 4])
            if dropped and taken and prop in cur:
                out.append(
                    "镜%d→镜%d 「%s」前镜已放下、后镜又拿起，中间若无重新交代来源=穿帮；"
                    "补一个取回动作或在 continuity_note 说明"
                    % (i, i + 1, prop))
    return out


# ---- 死规矩一（2026-12-09 用户定，同日收紧）：台词点名的人物必须在场，豁免必须带理由。
# 判据按剧情需要分两种：
#   ① 对话需要（点名者要参与这段对话）→ 必须在场景里（subjects 里有参考图），缺席硬拦；
#   ② 纯背后提及（剧情上这个人本来就不需要出现在这个场景）→ 可豁免，
#      但豁免必须写成 named_exempt={"角色名": "理由"}（dict，理由非空才算数）。
# 程序固化、不靠描述：run 脚本只要把 ref_identity（参考图→角色名）挂在 shot 上即自动生效。
# 豁免写 [] / ["名字"] / {} 这类没理由的，一律仍按缺席拦——堵「随手豁免」的口子。
_VOC_RE = re.compile(r"(?:叫|喊|骂|问|对.{0,4}说|看向|望着|盯着|冲着|朝着)")

def audit_named_present(shots):
    """台词点名的人物必须在画内；豁免必须带理由。返回违规列表（空=通过）。

    判据（只报机器能确证的）：
    - 台词行（<d>…</d>）里出现 ref_identity 里登记的角色名；
    - 该角色名的参考图不在本镜 images 里 → 报，除非 shot 写了
      named_exempt={"角色名": "理由"}（dict 且理由非空）。
    - named_exempt 写成列表 []/["名字"]、或 dict 但理由为空串 → 不算豁免，照报。
    - 本镜没有 ref_identity → 跳过（老集不追溯）。
    """
    out = []
    for idx, sh in enumerate(shots, 1):
        ident = sh.get("ref_identity") or {}
        if not ident:
            continue
        imgs = [str(x) for x in (sh.get("images") or [])]
        txt = _prompt_text(sh)
        # ref_identity 兼容两种写法：{图路径: 角色名}（本项目）或 {角色名: 图路径}。
        # 统一解析成 [(参考图路径, 角色名)]。
        pairs = []
        for k, v in ident.items():
            ks, vs = str(k), str(v)
            if ".png" in ks.lower() or ".jpg" in ks.lower():
                pairs.append((ks, vs))          # 图 -> 名
            else:
                pairs.append((vs, ks))          # 名 -> 图
        raw = sh.get("named_exempt")
        exempt = {}
        if isinstance(raw, dict):
            for k, v in raw.items():
                if str(v).strip():
                    exempt[str(k)] = str(v)
        elif isinstance(raw, (list, tuple, set)):
            for v in raw:                        # 老写法：只有名字没理由 → 不算豁免
                exempt.setdefault(str(v), "")
        for pic, name in pairs:
            on_screen = any(pic in im or im in pic for im in imgs)
            if on_screen:
                continue
            # 扫台词：角色名出现在 <d> 里才算点名（描述句/摘要不算）
            named = False
            for m in re.finditer(r"<d>\[[^\]]+\](.*?)</d>", txt):
                if name and name in m.group(1):
                    named = True
                    break
            if not named:
                continue
            if exempt.get(name, "").strip():
                continue                          # 带理由的背后提及豁免
            if name in exempt:                    # 在豁免名单里但理由为空
                out.append(
                    "镜%d 台词点名「%s」但人不在画内，豁免没写理由——"
                    "named_exempt 必须写成 {\"%s\": \"为什么这人不需要在场\"}（dict、理由非空）；"
                    "对话需要他的人必须加进 subjects"
                    % (idx, name, name))
            else:
                out.append(
                    "镜%d 台词里点名了「%s」，但这个人不在本镜画内（subjects/images 里没有他的参考图 %s）——"
                    "对话里点到谁、且他需要参与对话，谁就得在场景里；把他加进 subjects。"
                    "纯背后提及（剧情上他本来就不需要在这个场景）才豁免，"
                    "写 named_exempt={\"%s\": \"理由\"}"
                    % (idx, name, pic, name))
    return out


# ---- 死规矩三（2026-12-09 EP09 镜13 定）：同镜多人分列不同方位锚点。
# 镜13 原写法「<Subject 1>（陆）站在画面正中大班台前 + <Subject 2>（林母）站在画面正中大班台后」
# → 正面平视时陆正好把林母挡住。修法：多人分列画面左/中/右，错开成三角形、彼此不遮挡。
def audit_staging_overlap(shots):
    """同镜多个出镜主体若都锚在「画面正中」**同一侧**（同在台前或同在台后）→ 重叠遮挡。

    判据（只报机器能确证的，按实测下结论）：
    - 扫建场句里逐个 <Subject N> 的「画面Z + 家具 + 前/后」站位；
    - 两个及以上不同的人，**Z=正中且前后侧相同**（都台前 / 都台后）→ 报；
    - 「台前一 + 台后一」是标准对话构图（EP09 镜10），合法，不报；
    - 显式声明「不遮挡 / 错开 / 三角形站位」→ 放行。
    """
    out = []
    for idx, sh in enumerate(shots, 1):
        txt = _prompt_text(sh)
        detail = re.search(r"详细描述([\s\S]*?)(?=整体音效|非叙事音乐|$)", txt)
        body = detail.group(1) if detail else txt
        m = re.search(r"\[Shot 1\]([^\n]*)", body)
        if not m:
            continue
        scene_line = m.group(1)
        if any(w in scene_line for w in ("不遮挡", "错开", "三角形站位", "彼此不遮挡")):
            continue
        anchors = {}   # (zone, side) -> [subject numbers]
        for sm in re.finditer(
                r"<Subject (\d+)>\s*站在\s*<Subject \d+>\s*的\s*画面(正中|左侧|右侧|左侧偏中|右侧偏中)"
                r"(大班台|置物架|监控屏墙)(前|后)?", scene_line):
            n, zone, furn, side = sm.group(1), sm.group(2), sm.group(3), sm.group(4) or ""
            anchors.setdefault((zone, side), set()).add(n)
        for (zone, side), ns in anchors.items():
            if zone == "正中" and len(ns) >= 2:
                out.append(
                    "镜%d 建场句里 %s 都站在「画面正中大班台%s」——正面平视机位会重叠、互相遮挡"
                    "（EP09 镜13 陆挡住林母根因）；把两人分列画面左/右侧、错开成三角形，"
                    "并写明「彼此不遮挡」（台前一+台后一是合法对话构图，不在此限）"
                    % (idx, "、".join("<Subject %s>" % n for n in sorted(ns, key=int)), side))
    return out


# ---- 死规矩四（2026-12-09 EP09 镜13 定）：对谁说话就看向谁，视线落点须对准台词称呼的人。
# 镜13 陆说「书禾，别跟阿姨犟」却看着林母（Subject2），书禾在 Subject3——H3 把话头看给了错的人。
# h3_format_gate 只查「有没有视线落点」，不查「落点是不是被点名的人」，这里补上语义层。
_GAZE_RE = re.compile(r"<Subject (\d+)>\s*(?:转头)?看着\s*<Subject (\d+)>")
_VOCATIVE_RE = re.compile(r"^([^\s，。！？]{2,4})[，,]")

def audit_gaze_addressee(shots):
    """台词以称呼开头（「书禾，…」「阿姨，…」）时，视线落点须对准那个被称呼的人。

    判据：
    - 台词行 `<Subject S> (Sx)说：<d>称呼，…</d>`，称呼取句首 2-4 字；
    - 该称呼命中 ref_identity 里的角色名 → 找到该角色本镜的 Subject 编号；
    - 台词前的动作拍里说话人 <Subject S> 的视线落点不是那个人 → 报。
    - 拿不准（称呼不在角色表、无 ref_identity、无视线拍）一律不报，交给上层门禁。
    """
    out = []
    for idx, sh in enumerate(shots, 1):
        ident = sh.get("ref_identity") or {}
        if not ident:
            continue
        imgs = [str(x) for x in (sh.get("images") or [])]
        # 建 Subject 号 -> 图 -> 角色名
        subj_name = {}
        for j, im in enumerate(imgs, 1):
            for k, v in ident.items():
                ks, vs = str(k), str(v)
                pic, name = (ks, vs) if ".png" in ks.lower() or ".jpg" in ks.lower() else (vs, ks)
                if pic in im or im in pic:
                    subj_name.setdefault(j, set()).add(name)
        txt = _prompt_text(sh)
        lines = [ln.strip() for ln in txt.splitlines() if ln.strip()]
        # 只认台词行**之前**的视线拍；台词之后为下一句准备的转头不算本句落点
        # （EP09 镜12：林母喊小刘后 5.7s 转头看书禾，是为书禾台词准备，不是本句落点）。
        for pos, ln in enumerate(lines):
            lm = re.search(r"<Subject (\d+)>\s*\(S\d+\)\s*说：<d>\[[^\]]+\](.*?)</d>", ln)
            if not lm:
                continue
            speaker = int(lm.group(1))
            line = lm.group(2)
            voc = _VOCATIVE_RE.match(line)
            if not voc:
                continue
            name = voc.group(1)
            # 称呼命中哪个 Subject
            targets = {n for n, names in subj_name.items() if name in names}
            if not targets:
                continue
            # 本句之前最近的该说话人视线拍（只看 pos 之前，台词之后的转头不算）
            seen = set()
            for ln0 in lines[:pos]:
                for m in _GAZE_RE.finditer(ln0):
                    if int(m.group(1)) == speaker:
                        seen = {int(m.group(2))}      # 后拍覆盖前拍，取最近一次
            if not seen:
                # 建场句里若写了「<Subject S> …看着 <Subject T>」也算落点
                for ln0 in lines[:pos]:
                    ms = re.search(r"\[Shot 1\].*?<Subject %d>[^；]*?看着\s*<Subject (\d+)>" % speaker, ln0)
                    if ms:
                        seen = {int(ms.group(1))}
            if not seen:
                continue                      # 无视线拍，交给 h3 门禁查有无落点
            if not (seen & targets):
                out.append(
                    "镜%d 台词以称呼「%s」开头（点名 %s），但说话人 <Subject %d> 的视线落点是 %s——"
                    "对谁说话就看向谁，把台词前的动作拍改成「<Subject %d> 转头看着 <Subject %s> 的脸」"
                    "（EP09 镜13 陆喊书禾却看林母根因）"
                    % (idx, name, "/".join("<Subject %d>" % t for t in sorted(targets)),
                       speaker, "/".join("<Subject %d>" % g for g in sorted(seen)),
                       speaker, "/".join(str(t) for t in sorted(targets))))
    return out


def audit_causal(shots, role_functions=None, cast_map=None):
    """台词里对「谁做的」的指认，与角色功能表比对；角色名须在 cast_map 里可对上。"""
    out = []
    roles = dict(DEFAULT_ROLE_FUNCTIONS)
    roles.update(role_functions or {})
    names = set((cast_map or {}).values()) | set(roles.values())
    for idx, sh in enumerate(shots, 1):
        txt = _prompt_text(sh)
        # 只查台词真值行 <d>...</d>，防把描述句里的词当指认
        for m in re.finditer(r"<d>\[[^\]]+\](.*?)</d>", txt):
            line = m.group(1)
            for cue, func_keys in _FUNC_CUES:
                if cue not in line:
                    continue
                # 台词里点名了某角色且与该事件功能冲突 → 报
                for who in names:
                    if who in line:
                        for fk in func_keys:
                            expected = roles.get(fk)
                            attribution = ("是" + who) in line or (who + "做的") in line
                            if expected and who != expected and attribution:
                                out.append(
                                    "镜%d 台词「%s」把「%s」归给 %s，但本剧该功能锚定是 %s——"
                                    "核对是否角色串位（必要时改 role_functions 声明）"
                                    % (idx, line[:28], cue, who, expected))
    return out


# ---- 死规矩五（2026-12-20 定）：场景段内人物调度连续性。 ----
# 判据：同场景段内已出场人物持续在场、退场写明去向；固定站位归属跨镜一致。
# 数据约定（run 脚本按 shot 挂字段，程序据此判）：
#   shot["scene_cast"]   = 本镜画内应出现的角色名列表（取自场次表/剧本）。
#   shot["fixed_seats"]  = {站位名: 角色名} 固定站位归属；同场景段内跨镜一致。
#   shot["ref_identity"] = {图路径: 角色名}，把画内参考图翻成角色名。
# 判据只报机器能确证的：scene_cast 缺失的镜跳过（老集不追溯），有声明才严格比对。

def _scene_role_seq(shot):
    """本镜画内角色名序列：images 经 ref_identity 翻成角色名（去重、保序）。"""
    ident = shot.get("ref_identity") or {}
    pairs = []
    for k, v in ident.items():
        ks, vs = str(k), str(v)
        pairs.append((ks, vs) if (".png" in ks.lower() or ".jpg" in ks.lower()) else (vs, ks))
    seq = []
    for im in (shot.get("images") or []):
        for pic, name in pairs:
            if (pic in str(im) or str(im) in pic) and name and name not in seq:
                seq.append(name)
                break
    return seq


def _declared_cast(shot):
    raw = shot.get("scene_cast")
    if not isinstance(raw, (list, tuple, set)):
        return []
    return [str(x) for x in raw if str(x).strip()]


# 退场动作的肯定写法：写明人物向画面外走/被带离/转身离开，画面交代清楚人的去向。
_EXIT_RE = re.compile(
    r"从画面(?:左|右)?侧?(?:过道)?走(?:出|开|向画面外)"
    r"|(?:被.{0,8})?(?:架起|带走|拖出|扶出|领出|请出)"
    r"|(?:转身|侧身)(?:朝|向)?画面(?:左|右)?外?(?:走|离)"
    r"|离开画面|走出画面|退出画面|离场"
    r"|(?:exit|leave|walk out)", re.I)


def audit_cast_presence(shots):
    """同场景段内人物调度连续性（硬门禁）。

    判据：
      ① 出场即留守：前镜 scene_cast 声明在场的人，后镜仍在同场景段内却从画内消失，
         且前镜没写该人退场动作 → 报。人物去向在画面里交代清楚。
      ② 固定站位归属：fixed_seats 声明的站位在同一场景段内跨镜归属不变，
         后镜把该站位换给另一个人 → 报。换人写明交接动作或另起一场。
    """
    out = []
    for i in range(1, len(shots)):
        prev, cur = shots[i - 1], shots[i]
        k0, k1 = _scene_key(prev), _scene_key(cur)
        if not k0 or k0 != k1:
            continue
        prev_declared = _declared_cast(prev)
        cur_declared = _declared_cast(cur)
        if not prev_declared and not cur_declared:
            continue                                  # 未声明场次的镜跳过（老集不追溯）
        prev_on, cur_on = set(_scene_role_seq(prev)), set(_scene_role_seq(cur))
        prev_text = _prompt_text(prev)
        # ① 出场即留守
        for name in prev_declared:
            if name in cur_on:
                continue
            if name in cur_declared:
                continue                              # 本镜声明里还在，只是参考图没绑→交给点名门禁
            if _EXIT_RE.search(prev_text):
                continue                              # 前镜已写明退场动作
            out.append(
                "镜%d→镜%d 同场景段(%s)：「%s」前镜在场、后镜从画内消失，且前镜未写退场动作——"
                "把该人保留在画内，或在退场镜写明「从画面左侧走出画面/被架起带走」，"
                "让人物去向在画面里交代清楚"
                % (i, i + 1, k0, name))
        # ② 固定站位归属
        seats = prev.get("fixed_seats") or {}
        cur_seats = cur.get("fixed_seats") or {}
        if not isinstance(seats, dict):
            continue
        for seat, owner in seats.items():
            if not isinstance(owner, str) or not owner:
                continue
            if owner in cur_on:
                continue                              # 归属人仍在画内
            new_owner = cur_seats.get(seat)
            if not new_owner or new_owner == owner:
                continue
            out.append(
                "镜%d→镜%d 同场景段(%s)：固定站位「%s」前镜归属「%s」，后镜换成「%s」——"
                "保持该站位归属不变，或写明两人交接站位的动作后再换"
                % (i, i + 1, k0, seat, owner, new_owner))
    return out


# 无交互站桩镜：两人以上同场、整镜无台词，且描述里没有任何交互或位移动作——
# 人物只会「站在 / 看着 / 站着不动」，画面停在一张静态摆拍，观众不知道他在做什么。
# 判据只报机器能确证的：台词为零 + 画内人物≥2 + 交互/位移动词命中为零。
_INTERACT_RE = re.compile(
    r"(递给|接过|拿起|放下|推开|拉住|拽住|端起|捧起|扶住|搀住|拍了|碰到|摸到|指着|塞进|"
    r"别住|按住|压住|扯住|揪住|提起|拎起|搬起|抬起|举起|擦|刷洗|冲洗|拧开|掀开|盖住|翻开|"
    r"撕掉|写下|挪动|蹲下|坐下|跪下|弯腰|俯身|起身|转身|走|跑|追|退|倚靠|探身|伸手|缩回|"
    r"点头|摇头|低头|抬头|瞥了|扫了|盯住|抿住|咬住|皱眉|耸肩|哼了|喘了|咽了|嚼|扒饭|挑出|捡起)"
    )
_SPEECH_RE = re.compile(r"<d>\[[^\]]+\][^<]*</d>")


def audit_idle_shot(shots):
    """无交互站桩镜门禁：多人同场无台词镜必须有一拍可拍的交互或位移动作。"""
    bad = []
    for idx, sh in enumerate(shots, 1):
        if not isinstance(sh, dict):
            continue
        txt = _prompt_text(sh)
        if _SPEECH_RE.search(txt):
            continue
        people = _cast(sh)
        if len(people) < 2:
            continue
        detail = re.search(r"详细描述([\s\S]*?)(?=整体音效|非叙事音乐|$)", txt)
        body = detail.group(1) if detail else txt
        if _INTERACT_RE.search(body):
            continue
        bad.append("镜%d 多人同场（%d 人）整镜无台词，详细描述无任何交互或位移动作"
                   "（站定 + 看着不算）——给这一镜至少一拍可拍的动作：递接、转身走、蹲下、擦洗，"
                   "或删掉这段无交互占位镜"
                   % (idx, len(people)))
    return bad


def audit_episode(shots, series_root=None, storyboard_path=None, role_functions=None,
                  cast_map=None, skip_causal=False):
    """整集连贯性门禁一次跑完。返回违规字符串列表，空=通过。"""
    if not shots:
        return []
    out = []
    out += audit_idle_shot(shots)
    out += audit_relay(shots)
    out += audit_relay_open(shots)
    out += audit_entrance(shots)
    out += audit_cast_presence(shots)
    out += audit_physical(shots)
    out += audit_named_present(shots)
    out += audit_staging_overlap(shots)
    out += audit_gaze_addressee(shots)
    if not skip_causal:
        out += audit_causal(shots, role_functions=role_functions, cast_map=cast_map)
    return out


# ===== 返修前后镜衔接门禁（2026-12-11 用户定，硬）=====
# 用户根因：EP10 镜8 三轮返修都只看本镜，没比对镜7/镜9，律师/书禾「一会儿有一会儿没有」。
# 单镜/点名多镜返修时 build_workflow 跳过整集 audit_episode（历史欠账不挡返修），
# 但返修镜必须与它前、后两镜接得上。本模块把这条变成流程 + 门禁：
#   1) rework_context_report：强制导出每个返修镜的「前镜→本镜→后镜」人物/场景/续接对照，
#      提交时必打印——执行者按用户要求结合前后两个镜头核对。
#   2) audit_rework_continuity：复用全部成熟判据、只留返修镜及其接缝的项——之前返修整段跳过，
#      现在能确证的衔接违规（无据断接/道具突变/点名缺席/站位重叠/视线错人/因果串位）一律硬拦。
#
# 判据边界（fxai-standard「机器能确证才拦」）：人物该不该在某镜到场是语义判断，
# 镜头切换中人物进出属正常剪辑，程序不硬拦（会误伤）；交由上面 1) 的对照强制人工核对。


def _role_seq(shot):
    """本镜画内角色的有序序列（按 images 顺序、ref_identity 映射成角色名）。"""
    ident = shot.get("ref_identity") or {}
    pairs = []
    for k, v in ident.items():
        ks, vs = str(k), str(v)
        pairs.append((ks, vs) if (".png" in ks.lower() or ".jpg" in ks.lower()) else (vs, ks))
    seq = []
    for im in (shot.get("images") or []):
        for pic, name in pairs:
            if (pic in str(im) or str(im) in pic) and name:
                seq.append(name)
                break
    return seq


def _msg_shot_nums(msg):
    """抽出一条违规消息里出现的所有镜号（「镜3→镜4」「镜5」等的数字）。"""
    return {int(x) for x in re.findall(r"镜(\d+)", msg)}


def rework_context_report(shots, rework_nums):
    """返修前后镜衔接对照（提交时强制打印）。返回多行字符串，空=无返修镜。

    每个返修镜列 前镜→本镜→后镜 的 场景号 / relay / 画内角色序列，
    让人按用户要求核对：人物该到没到、站位/道具是否接得上。
    relay=False 表示有意切镜（人物进出合法），对照仅供核对、不硬判。
    """
    lines = []
    total = len(shots)
    for n in sorted({int(x) for x in rework_nums}):
        if n < 1 or n > total:
            continue
        lines.append("返修镜%d 前后衔接对照（必须逐项核对人物/站位/道具）:" % n)
        for k in (n - 1, n, n + 1):
            if k < 1 or k > total:
                continue
            sh = shots[k - 1]
            mark = "本镜" if k == n else ("前镜" if k < n else "后镜")
            lines.append("  %s 镜%d scene=%s relay=%s roles=[%s]" % (
                mark, k, _scene_key(sh) or "?",
                sh.get("relay", "默认续"), "、".join(_role_seq(sh)) or "无登记角色"))
    return "\n".join(lines)


def audit_rework_continuity(shots, rework_nums, series_root=None, storyboard_path=None,
                            role_functions=None, cast_map=None, skip_causal=False):
    """返修前后镜衔接硬门禁。shots 传全集，rework_nums 传本次返修镜号（1 基）。

    返回违规字符串列表，空=通过。判据：
    - 逐项复用 audit_relay/relay_open/physical/named_present/staging_overlap/gaze_addressee/causal，
      只保留消息里点到返修镜号的项（接缝违规报「镜N-1→镜N」或「镜N→镜N+1」）；
    - 额外一条可确证的「续接镜人物序列突变」：返修镜与前镜同场景、relay 明确打开（不是切镜）、
      人物有序序列却变了——续接会把上镜末帧的人带过来，换人必穿帮，硬拦。
    relay=False（有意切镜）的人物进出不拦——那是正常剪辑，另由 rework_context_report 强制核对。
    整集历史欠账（不涉及返修镜的项）一律不报——返修只被自己及接缝挡住。
    """
    if not shots or not rework_nums:
        return []
    changed = {int(x) for x in rework_nums}
    out = []
    checks = [
        audit_idle_shot(shots),
        audit_relay(shots),
        audit_relay_open(shots),
        audit_entrance(shots),
        audit_cast_presence(shots),
        audit_physical(shots),
        audit_named_present(shots),
        audit_staging_overlap(shots),
        audit_gaze_addressee(shots),
    ]
    if not skip_causal:
        checks.append(audit_causal(shots, role_functions=role_functions, cast_map=cast_map))
    for batch in checks:
        out.extend(m for m in batch if _msg_shot_nums(m) & changed)
    # 可确证的续接人物突变：relay 明确打开（作者声明续接）才有；relay=False 是切镜，不拦。
    total = len(shots)
    for n in sorted(changed):
        if n < 1 or n > total:
            continue
        cur = shots[n - 1]
        if cur.get("relay") is False:
            continue
        seq = _role_seq(cur)
        for nb, side in ((n - 1, "前"), (n + 1, "后")):
            if nb < 1 or nb > total:
                continue
            near = shots[nb - 1]
            if _scene_key(near) != _scene_key(cur) or not _scene_key(cur):
                continue
            if near.get("relay") is False:
                continue
            near_seq = _role_seq(near)
            _a, _b = set(near_seq), set(seq)
            if not (_a <= _b or _b <= _a):
                out.append(
                    "返修镜%d 与%s镜%d 同场景(%s)且续接打开(relay 非 False)，但画内人物"
                    "[%s] → [%s] 换人了——续接会把上镜末帧的人钉到新面孔上；"
                    "人物只进不出或只出不进的接缝可以续（进出写成画面外的走位即可），"
                    "整批换人才写 relay=False + relay_reason"
                    % (n, side, nb, _scene_key(cur),
                       "、".join(near_seq) or "无", "、".join(seq) or "无"))
    return out


def help_text():
    return __doc__


if __name__ == "__main__":
    import sys
    print(help_text())
    sys.exit(0)
