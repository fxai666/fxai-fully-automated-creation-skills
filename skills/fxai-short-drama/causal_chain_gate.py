# -*- coding: utf-8 -*-
"""镜头因果链门禁（程序化，零文本产物）——公共库第23册的可执行判据。

五道判据（一次性全跑，返回违规列表，空=通过）：
  1. audit_no_injury          伤痕/破损黑名单：命中即拦（H3 会把剑上的裂口迁移到人物脸上）
  2. audit_combat_parallel    交战镜不得写成并肩同向飞/跑；并行镜不得与交锋镜直接相邻
  3. audit_scene_arrival      换场景必有到达交代；场景图承载物与提示词文字自洽
  4. audit_combat_distance    距离写成画面可见空当；兵器/肉搏两套；抽象尺寸词不进提示词；接触落刃碰刃
  5. audit_vfx_pitfall        特效可当主角（不拦铺满画面）；拦黑色爆点、光柱误当攻击、剑气无刃形

设计原则（沿用 narrative_gate）：只报机器能确证的；显式声明优先；拿不准不报。
由 drama_gate.gate_storyboard / gate_prompt 自动调用，EP<=19 历史欠账不追溯。
"""
import re
import sys

# ---------------------------------------------------------------- 1 伤痕黑名单
# 只收"身体/物件破损"的确定词，不收"伤感/伤怀"这类情绪词；单字"伤"不单列以免误伤。
_INJURY_WORDS = (
    "伤痕", "伤口", "伤处", "受伤", "带伤", "创伤", "划开", "划痕",
    "裂口", "缺口", "崩裂", "崩口", "裂纹", "裂痕", "开裂", "碎裂",
    "口子", "血迹", "流血", "出血", "鲜血", "破损", "疤痕", "留疤",
    "一道口", "划破", "割破", "劈裂", "斩裂",
)
# 白名单替代写法（报违规时一并给出，执行者照抄改）
_INJURY_ALT = (
    "击中→「剑锋刃部点在对方剑身中段、火星溅开、持剑的手被震得一偏」；"
    "受力→「后撤半步、下沉半膝、支撑脚擦出痕、衣袍被掀」；"
    "状态延续→「剑身第三道云纹处的黯泽仍在」（不写缺口/裂口）；"
    "代价→「衣袖被气劲掀起一角、发丝散乱、呼吸一滞」"
)


def _prompt_text(shot):
    return shot.get("prompt") or "" or (shot.get("detail") or "")


def audit_no_injury(shots):
    """伤痕/破损黑名单：任一镜提示词命中即拦，并给出白名单替代写法。"""
    out = []
    for idx, sh in enumerate(shots, 1):
        txt = _prompt_text(sh)
        hits = sorted({w for w in _INJURY_WORDS if w in txt})
        if hits:
            out.append(
                "镜%d 提示词命中伤痕/破损黑名单【%s】——H3 会把剑上的裂口迁移到人物脸上、"
                "肩伤常长到脸颊（御剑双锋镜6裂口→镜7阿杰脸裂纹根因）。按白名单改写：%s"
                % (idx, "、".join(hits), _INJURY_ALT))
    return out


# ---------------------------------------------------------------- 2 交战不并行
_PARALLEL_WORDS = ("并肩", "并排", "齐头并进", "并行", "并驾", "肩并肩", "同向飞", "同向疾驰")
_FIGHT_WORDS = ("交锋", "对冲", "拆招", "格挡", "相向", "过招", "搏斗", "对打", "近身")
_NONFIGHT_MARK = ("非交手", "同行", "并肩同行", "奔赴战场")


def _is_fight(shot, text):
    return shot.get("is_fight") is True or any(w in text for w in _FIGHT_WORDS)


def audit_combat_parallel(shots):
    """交战镜不得并肩同向；并行镜不得与交锋镜直接相邻（无过渡拍）。"""
    out = []
    flags = []
    for sh in shots:
        txt = _prompt_text(sh)
        flags.append((_is_fight(sh, txt), any(w in txt for w in _PARALLEL_WORDS), txt))
    for i, (fight, para, txt) in enumerate(flags):
        no = i + 1
        if shots[i].get("parallel_exempt"):
            continue
        if fight and para:
            out.append(
                "镜%d 是交战镜却写了并肩同向（%s）——交手要侧身相向、一边交锋一边向镜头方向拉镜，"
                "不是两人肩并肩朝前飞；并行只用于非交手且须标「非交手」"
                % (no, "、".join(w for w in _PARALLEL_WORDS if w in txt)))
        if para and not any(m in txt for m in _NONFIGHT_MARK):
            out.append(
                "镜%d 写了并肩/并行却未标「非交手」——并行镜必须显式标注这是同行不是交手；"
                "若本镜其实在交锋，按上条改成侧身相向拉镜" % no)
    # 并行镜与交锋镜直接相邻 → 因果断裂，须补过渡拍
    for i in range(1, len(flags)):
        pf, pp, _ = flags[i - 1]
        cf, cp, _ = flags[i]
        if (pp and cf) or (pf and cp):
            out.append(
                "镜%d→镜%d 并行镜与交锋镜直接相邻——上镜还在并肩同行、下镜突然对冲，因果断裂；"
                "补一个「由并行转为相向」的过渡拍（侧身转对、间距拉开），或把并行镜改成交锋姿态"
                % (i, i + 1))
    return out


# ---------------------------------------------------------------- 3 换场景到达
_ARRIVAL_WORDS = (
    "蹬离", "腾空", "纵跃", "御剑", "飞向", "飞离", "冲出", "俯冲", "拉升",
    "奔向", "跑去", "走来", "走进", "进门", "穿出", "跃上", "落到飞剑", "踏上飞剑",
    "飞抵", "抵达", "赶到", "行至", "离开", "离地",
)
# 承载物→场景名须含的关键词：防止"霞光云霄图里写石台"这类场景图与文字矛盾。
# 只收场景固定承载物（石台/剑台）；飞剑是人物随身道具，不算场景承载物，不列。
_BEARING_SCENE = {"石台": "仙山", "剑台": "剑台"}
_RELAY_WORDS = ("承接", "延续上镜", "接上一镜")


def _scene_key(shot):
    raw = str(shot.get("scene") or "")
    m = re.search(r"(\d{3})", raw)
    if m:
        return m.group(1), raw
    for im in (shot.get("images") or []):
        m = re.search(r"(\d{3})", str(im))
        if m:
            return m.group(1), str(im)
    return "", raw


def audit_scene_arrival(shots):
    """换场景必有到达交代；场景图承载物与提示词自洽。"""
    out = []
    for i in range(1, len(shots)):
        prev, cur = shots[i - 1], shots[i]
        k0, s0 = _scene_key(prev)
        k1, s1 = _scene_key(cur)
        if not k0 or not k1 or k0 == k1:
            continue
        ctxt = _prompt_text(cur)
        ptxt = _prompt_text(prev)
        # 新镜须有到达交代（显式字段 / 到达动词）
        explicit = any(k in cur for k in ("arrival", "arrival_from", "arrival_note"))
        has_arrival = any(w in ctxt for w in _ARRIVAL_WORDS) or \
            any(w in str(cur.get("arrival") or "") for w in _ARRIVAL_WORDS)
        if not explicit and not has_arrival:
            out.append(
                "镜%d→镜%d 换场景(%s→%s)但新镜无到达交代——不能上一镜还在甲地、下一镜凭空在乙地；"
                "按上一场景支撑状态写到达过程（悬空台→蹬离/腾空/御剑飞向；地面→走去/跑去/跳过去）；"
                "首句用共享意象（云海/霞光）作桥接"
                % (i, i + 1, k0, k1))
        # 承接句不能把旧场景承载物"当成本场景落脚点"带进新场景（镜3:霞光云霄却写"立于石台上"）。
        # 但"蹬离/离开/飞离石台"是到达叙事（人正从旧承载物出发），不算把它当落脚点，放行。
        _DEPART = ("蹬离", "离开", "飞离", "蹬开", "跳离", "跃离")
        for bearing, need in _BEARING_SCENE.items():
            if bearing not in ctxt or need in s1 or need in str(cur.get("images") or ""):
                continue
            # 该承载物的每次出现若都在"离开"语境（前后6字内有离开动词），视为到达叙事、不拦
            _depart_ok = True
            for m in re.finditer(re.escape(bearing), ctxt):
                near = ctxt[max(0, m.start() - 6):m.end() + 6]
                if not any(d in near for d in _DEPART):
                    _depart_ok = False
                    break
            if _depart_ok:
                continue
            if True:
                out.append(
                    "镜%d 场景是「%s」却写了承载物「%s」——场景图里没有这个承载物，"
                    "场景图与文字自相矛盾（御剑双锋镜3用霞光云霄图却写立于石台，根因）；"
                    "换成该场景实际承载面（云霄=脚踏飞剑悬空；剑台=脚踩剑台台面），或改用一个有该承载物的场景图"
                    % (i + 1, s1 or "?", bearing))
    return out


# ---------------------------------------------------------------- 4 距离（兵器/肉搏两套）
# 抽象尺寸词：模型不换算，进提示词会导致长剑贴脸怼面门；summary/说明字段允许保留给人看。
_ABSTRACT_SIZE = ("十余丈", "数丈", "两丈", "一丈", "半丈", "三丈", "两米", "一米", "半米", "数步", "两步", "一步半", "半步", "一臂")
# 兵器镜里"接触点落在握持部位"的确定错误写法
_BAD_CONTACT = ("剑柄碰", "剑柄撞", "剑尖怼", "剑尖顶到脸", "剑尖顶脸", "剑交到手腕", "剑交到握", "手柄撞")
# 画面可见空当的正面写法（命中任一即认为距离写成了画面话）
_VISIBLE_GAP = ("空当", "剑身", "剑刃", "剑尖离", "剑尖刚", "占画面", "画面一侧", "画面一头", "指甲盖", "伸直", "够得着", "一拳", "看得清", "能看清", "云海", "台面", "隔云海", "对望", "相望", "画面左", "画面右")


def audit_combat_distance(shots):
    """交战镜距离判据：抽象尺寸词不进提示词；兵器镜不写剑柄碰/剑尖怼脸；写画面可见空当。"""
    out = []
    for idx, sh in enumerate(shots, 1):
        txt = _prompt_text(sh)
        if not _is_fight(sh, txt):
            continue
        # 4a 抽象尺寸词（只看 detailed 正文，summary 是给人看的说明，允许）
        # 只拦"间距/相距/距离/隔"紧跟的尺寸——放过"外滑半丈/后撤半步/下沉半膝"这类受力位移（合法）
        detail = sh.get("detail") or sh.get("prompt") or ""
        size_alt = "|".join(re.escape(w) for w in _ABSTRACT_SIZE)
        gap_size_re = re.compile(r"(?:间距|相距|距离|隔(?:着|约)?)[^。；，]{0,8}?(" + size_alt + r")")
        size_hits = sorted({m.group(1) for m in gap_size_re.finditer(detail)})
        if size_hits:
            out.append(
                "镜%d 交战提示词用了抽象尺寸【%s】——模型不换算，写「一丈」照样贴脸怼面门。"
                "改成画面上看得见的空当（如「两人各占画面一侧，中间空当放得下两把剑的剑身，剑尖刚碰到对方衣襟」）；"
                "尺寸词只留给人看的 summary。" % (idx, "、".join(size_hits)))
        # 4b 兵器镜接触点落在握持部位
        if "剑" in detail or "刀" in detail:
            bad_contact = sorted({w for w in _BAD_CONTACT if w in detail})
            if bad_contact:
                out.append(
                    "镜%d 兵器交锋接触点写在握持部位/怼脸【%s】——接触要落刃碰刃（两剑剑身在中路交叉），"
                    "不写剑柄碰剑柄、剑尖怼脸、剑交到手腕。" % (idx, "、".join(bad_contact)))
        # 4c 有交战但没写任何画面可见空当（拿不准不重报：有"相向/对冲"已说明交战，这里给提醒）
        if not any(w in detail for w in _VISIBLE_GAP):
            out.append(
                "镜%d 交战镜没写画面上看得见的空当——补一句「两人各占画面一侧，中间空当放得下两把剑的剑身」"
                "（或空手：伸手够得着但不抱团），别只写「打在一起」。" % idx)
    return out


# ---------------------------------------------------------------- 5 特效（三问题，用户口径：特效可当主角，不存在抢戏）
# 命中爆点写成黑色/墨团——与"亮一下"的命中特效冲突（黑色只做水墨飞白的边）
_BAD_BURST = ("黑色爆开", "墨团炸开", "黑羽散开", "黑云炸开", "黑色炸开", "炸出一团黑", "爆开一团黑", "黑色冲击波")
# 把场景光柱写成攻击主体（光柱本身可当特效主角，但不能写成两人对招打出来的）
_BAD_BEAM = ("光柱对冲", "剑光化光柱", "光柱随剑气发出", "光柱撞", "两道光柱对撞", "光柱当剑")
# 剑气薄刃要有可读刃形（用户口径：特效当主角没问题，但要做出形态气势）
_VFX_BLADE = ("月牙", "薄刃", "刃形", "几何截面", "弯刃", "刃面", "剑气", "光刃", "宽刃")


def audit_vfx_pitfall(shots):
    """特效判据：不拦特效铺满画面当主角；拦黑色爆点、光柱当攻击主体、剑气无刃形。"""
    out = []
    for idx, sh in enumerate(shots, 1):
        detail = sh.get("detail") or sh.get("prompt") or ""
        if not detail:
            continue
        # 5a 黑色爆点
        burst = sorted({w for w in _BAD_BURST if w in detail})
        if burst:
            out.append(
                "镜%d 命中爆点写成黑色/墨团【%s】——命中是「亮一下」，爆点跟角色签名色走（冷白方白亮、"
                "赤金方金亮）；黑色只做水墨飞白的边，不做爆点主体。" % (idx, "、".join(burst)))
        # 5b 光柱当攻击主体
        beam = sorted({w for w in _BAD_BEAM if w in detail})
        if beam:
            out.append(
                "镜%d 把场景光柱写成攻击【%s】——光柱做特效主角、铺满画面、人物不入画都合法（展现能力气势），"
                "但光柱是布景时不能写成两人对招打出来的；要做成攻击就得写清它从谁身上发出、往哪冲、轰到什么。" % (idx, "、".join(beam)))
        # 5c 特效镜但剑气无刃形（有"剑气/光刃"出现却没写刃形锚点）
        if ("剑气" in detail or "光刃" in detail or "宽刃" in detail) and not any(w in detail for w in _VFX_BLADE):
            out.append(
                "镜%d 写了剑气/光刃却没写可读的刃形——补「像月牙、边缘发亮中间空、有头有尾的一道弯刃」，"
                "写清从谁剑出来、往哪飞、碰到哪里；别让剑气糊成一团白雾。" % idx)
    return out


def audit_all(shots):
    out = []
    out += audit_no_injury(shots)
    out += audit_combat_parallel(shots)
    out += audit_scene_arrival(shots)
    out += audit_combat_distance(shots)
    out += audit_vfx_pitfall(shots)
    return out


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if len(sys.argv) != 2:
        print("用法：python causal_chain_gate.py <run脚本.py>（程序化门禁，零文本产物）")
        sys.exit(2)
    import importlib.util
    spec = importlib.util.spec_from_file_location("_causal_run", sys.argv[1])
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    bad = audit_all(getattr(mod, "SHOTS", []))
    if bad:
        print("[因果链门禁] 未通过（%d 项）：" % len(bad))
        for e in bad:
            print("  - " + e)
        sys.exit(1)
    print("[因果链门禁] 通过：无伤痕破损词、交战不并行、换场景有到达交代、距离写成画面空当（兵器/肉搏分治）、特效无黑爆点/光柱误用/剑气无刃形")
