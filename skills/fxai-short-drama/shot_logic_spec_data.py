# -*- coding: utf-8 -*-
"""镜头合理性检查规范（程序即规范 · 唯一真源）。

对应真实影视工业的「连戏 / 连贯性检查（Continuity）」环节——场记（Script Supervisor）
在分镜/拍摄/剪辑逐镜检查的那张清单。把行业通行检查项程序化为一份可执行的 CHECKS 表，
门禁 shot_logic_gate.py 直接读这份表，不在门禁里另抄一套。

来源（2026-12-22 查证）：
  - cinewright per-shot continuity checklist（Pat P. Miller《Script Supervising and Film
    Continuity》3rd ed. / Avril Rowlands《The Continuity Supervisor》4th ed.）18 个 diff code
  - 影视工业网《轴线》《主机位与正反打》：180°轴线、视线匹配、构图/景深匹配、动作重叠
  - 180° rule / 30° rule / eyeline match / match on action / establishing shot（行业通行）
  - 本技能包第16册《镜头设计语言》、第19册（空间形体）、第23册（因果链）

分三类：
  - implemented：本门禁已实现（缺口项，旧门禁没查的）
  - covered：已有门禁覆盖（只登记，不重复造轮子，门禁汇总里引用）
  - deferred：需人工目检或像素级验证，程序只出提醒不硬拦

SKILL.md 只做命令路牌，不复述本文件正文。
"""

LABEL = "镜头合理性检查规范（连戏/Continuity）"

# 检查清单唯一真源。每项一条行业检查项。
# id / 分类 / 名称 / 行业出处 / 判据（大白话）/ 执行方式(implemented|covered|deferred) /
# 承载门禁 / 严重度(error|warn) / 违规给的修复话术
CHECKS = [
    # ---- 空间连贯（轴线 / 画面方向）----
    dict(id="AXIS", cat="空间连贯", name="180度轴线 / 左右方位不跳变",
         industry="cinewright AXIS / POSITION；180° rule（影视工业网《轴线》）",
         judge="同场戏里同一角色不能上一镜在画左、下一镜无故跳到画右；对话双方左右互换=越轴",
         how="implemented", gate="shot_logic_gate.audit_axis", severity="error",
         fix="把机位保持在角色连线轴线同一侧；确需换边必须写「越轴过渡」（骑轴镜头/空镜/运动镜头/角色穿过轴线）"),
    dict(id="DIRECTION", cat="空间连贯", name="运动方向 / 出画入画方向一致",
         industry="cinewright DIRECTION / EXIT-ENTRY / LOOK-TRACK；screen direction",
         judge="朝画右行进的人下一镜不能无故朝画左；从画右出画的人下一镜应从画右继续或合理入画；注视方向跟着运动走",
         how="implemented", gate="shot_logic_gate.audit_direction", severity="error",
         fix="统一同一场戏的运动方向；要反向必须写「转身/折返」交代，或用中性镜头过渡"),
    dict(id="EYELINE", cat="空间连贯", name="视线匹配（对视看对位置）",
         industry="eyeline match；cinewright EYELINE；影视工业网《正反打》视线匹配",
         judge="甲看画右、乙应看画左，两人才像在互看；正反打里视线方向要对得上",
         how="covered", gate="narrative_gate.audit_gaze_addressee + h3_format_gate._audit_dialogue_addressing",
         severity="error", fix="对视双方视线方向相反、高度相当；台词点名谁就看向谁"),
    dict(id="POSITION", cat="空间连贯", name="同镜多人站位不重叠遮挡",
         industry="cinewright MIDDLE-SWAP；正反打构图匹配",
         judge="同一镜两个人不能都锚在画面正中同一侧而互相挡住",
         how="covered", gate="narrative_gate.audit_staging_overlap", severity="error",
         fix="分列画面左/中/右、错开成三角形，写明「彼此不遮挡」"),
    dict(id="ESTABLISH", cat="空间连贯", name="新场景有建立镜头",
         industry="establishing shot；cinewright ESTABLISH",
         judge="切到新场景/切进一个插入特写前，要先有一个能说明空间关系的全景建立镜，否则观众迷路",
         how="implemented", gate="shot_logic_gate.audit_establishing", severity="warn",
         fix="新场景第一镜给全景/大远景交代空间；插入镜头先在更宽的镜里出现过"),
    dict(id="30DEG", cat="空间连贯", name="相邻机位30度规则 / 景别有变化",
         industry="30° rule；cinewright 30-DEGREE；AI 多镜头同景别微变化=跳切",
         judge="同主体相邻两镜不能景别相同、机位角度又几乎没变——剪起来像跳一下；景别或角度至少有一个明显变化",
         how="implemented", gate="shot_logic_gate.audit_30deg", severity="warn",
         fix="相邻镜换景别（中景→近景）或换机位角度（>30°），别只把镜头稍微挪一点"),
    dict(id="SCENE_BEARING", cat="空间连贯", name="换场景有到达交代 + 承载物自洽",
         industry="continuity of place；本技能包第23册",
         judge="不能上镜还在甲地、下镜凭空在乙地；场景图没有的承载物不能写进提示词",
         how="covered", gate="causal_chain_gate.audit_scene_arrival", severity="error",
         fix="写到达过程（蹬离/腾空/飞向）；承载物换成该场景实际有的"),

    # ---- 时间 / 动作连贯 ----
    dict(id="MATCH_ACTION", cat="时间动作连贯", name="动作接点（末拍=下一镜首拍）",
         industry="match on action；cinewright ONE-ACTION；影视工业网《动作重叠》",
         judge="动作在半截处切、下一镜承接同一条动作；一个动作不能读成两个动作",
         how="covered", gate="narrative_gate.audit_relay + scene_segment_design.audit_shots", severity="error",
         fix="首句写「承接上镜末拍〈具体动作〉」，切在动作做到一半处"),
    dict(id="NO_FIGHT_PARALLEL", cat="时间动作连贯", name="交战不并肩同向",
         industry="screen direction；本技能包第23册",
         judge="交战双方要侧身相向，不能并肩同向飞/跑；并行镜不与交锋镜直接相邻",
         how="covered", gate="causal_chain_gate.audit_combat_parallel", severity="error",
         fix="改成侧身相向、边交锋边拉镜；并行需标「非交手」并补过渡拍"),
    dict(id="TIME_LIGHT", cat="时间动作连贯", name="时间/光线跨镜一致",
         industry="temporal continuity / lighting continuity；cinewright TIME/SUN",
         judge="同一场戏光线方向、色温、明暗不能上一镜逆光下一镜顺光；风格句光位要能对上",
         how="implemented", gate="shot_logic_gate.audit_light_time", severity="warn",
         fix="同场戏沿用同一光位/色温；确需变化写「云开日出/夜幕降临」时间推进交代"),
    dict(id="DURATION", cat="时间动作连贯", name="单镜时长合理、全片接得上",
         industry="duration of actions；本技能包第16册（单镜≤10s）",
         judge="单镜不超10秒；全片时长接续不留空",
         how="covered", gate="drama_pipeline.audit_shot_duration_precision + check_episode_duration", severity="error",
         fix="超过10秒拆镜；对齐台词公式算时长"),

    # ---- 身份 / 物件连戏 ----
    dict(id="PROP_HAND", cat="身份物件连戏", name="道具在手连续（含持剑状态）",
         industry="cinewright PROP / ASYMMETRY（weapon hand）；prop continuity",
         judge="上一镜手里有剑、下一镜不能凭空没了；一人不能脚踏又手持同一把剑；武器在哪只手要一致",
         how="covered", gate="prop_continuity_gate.audit_all（mutex/transitions/opening）", severity="error",
         fix="跨镜状态跳变写交代（拔剑/收剑/脱手/拾起）；开场双方持剑状态一致"),
    dict(id="PROP_REF", cat="身份物件连戏", name="跨场景道具出图并挂链",
         industry="prop continuity；本技能包道具规范",
         judge="跨场景反复出现、形制颜色必须一致的道具要单独出图挂 H3，不靠文字硬扛",
         how="covered", gate="prop_need_gate.audit", severity="error",
         fix="公共道具图单独生成并挂进 <Subject> 多参考"),
    dict(id="WARDROBE", cat="身份物件连戏", name="服装/发型/身份跨镜一致",
         industry="cinewright WARDROBE / IDENTITY / ASYMMETRY（hair parting, scar）",
         judge="角色五官发型、穿着配件全程一致；伤疤/分头等不对称特征不能换边",
         how="covered", gate="h3_format_gate._audit_state_consistency + causal_chain_gate.audit_no_injury",
         severity="error", fix="主体定义写 fully_preserved 沿用参考图；禁写伤痕/裂口（H3 会迁移到脸上）"),
    dict(id="CAST_PRESENT", cat="身份物件连戏", name="台词点名的人在场",
         industry="cast continuity；本技能包叙事门禁",
         judge="台词点到谁、且他需要参与，谁就得出镜",
         how="covered", gate="narrative_gate.audit_named_present + audit_cast_presence", severity="error",
         fix="把他加进 subjects/images；纯背后提及写 named_exempt"),

    # ---- 叙事合理性 ----
    dict(id="NO_IDLE", cat="叙事合理", name="无空镜/废镜（每镜有任务）",
         industry="每格唯一主要任务；cinematic-language",
         judge="每镜要有明确任务，没有新任务的镜头该删或合并",
         how="covered", gate="narrative_gate.audit_idle_shot", severity="warn",
         fix="给这一镜一个明确任务（建立空间/揭示反应/推进动作），没有就删"),
    dict(id="CAUSAL", cat="叙事合理", name="因果链完整（触发→动作→反应→结果）",
         industry="trigger-action-reaction-result；本技能包第23/25册",
         judge="动作段落有触发、动作、反应、空间结果；不能只堆「动作很大」",
         how="covered", gate="causal_chain_gate.audit_all + narrative_gate.audit_causal", severity="error",
         fix="补反应拍与受力可见（后撤/气浪/衣袍掀），别只写挥剑"),
    dict(id="NO_INJURY", cat="叙事合理", name="全片禁写伤痕/破损",
         industry="continuity of makeup/wound；本技能包第23册",
         judge="提示词不能写伤痕裂口缺口——H3 会把剑上的裂口迁移到人物脸上",
         how="covered", gate="causal_chain_gate.audit_no_injury", severity="error",
         fix="受力改用白名单写法（震偏、后撤、衣袖掀起、发丝散乱）"),

    # ---- 姿态 / 动作物理（御剑专项，2026-12-22 从《御剑双锋》蹲剑+摸剑发剑两处翻车抽象） ----
    dict(id="RIDE_POSTURE", cat="姿态动作物理", name="御剑姿态：直立站剑，蹲踞只在竞速短镜",
         industry="踏剑式御剑基准姿态；影视/国漫/游戏通行；蹲踞被观众当笑点",
         judge="御剑默认要直立站在剑上（双脚踩剑身中段、腰背挺稳）；写「双膝屈曲/身体前倾压低/蹲/半蹲」会被 H3 生成全程蹲剑。屈膝压低只允许「竞速/俯冲」短镜且写明理由",
         how="implemented", gate="shot_logic_gate.audit_ride_posture", severity="error",
         fix="改「直立站在飞剑上、腰背挺稳、膝盖放松、双脚一前一后踏剑身中段」；确要低伏写「竞速低伏段≤2s」并限在短镜"),
    dict(id="SWORD_CAST", cat="姿态动作物理", name="发剑动作：剑指或挥剑出气，禁摸剑放剑气",
         industry="剑指/剑诀（武术术语）；御剑=意念/剑指控制，手不摸脚下的剑",
         judge="「剑气沿刃面脱离」若没写清手中握剑在做挥砍动作，H3 会生成「手摸剑柄/捋剑身就冒剑气」；「手摸脚下的剑/伸手够飞剑」违背御剑设定",
         how="implemented", gate="shot_logic_gate.audit_sword_cast", severity="error",
         fix="写「剑指/并指一挥推出剑气」或「手中剑挥砍、剑气沿刃面随剑势飞出（明确握剑在手）」；御剑时手结剑指或负背，绝不摸脚下的剑"),
]

# 汇总：本门禁实现的项（缺口项）与引用已有门禁的项
IMPLEMENTED = tuple(c["id"] for c in CHECKS if c["how"] == "implemented")
COVERED = tuple(c["id"] for c in CHECKS if c["how"] == "covered")
DEFERRED = tuple(c["id"] for c in CHECKS if c["how"] == "deferred")

# ---- 判据常量（门禁唯一真源，门禁从此处读，不另抄）----

# 画面方位信号（轴线/左右）
LEFT_SIGNALS = ("画面左侧", "画左", "屏幕左侧", "画面左边", "画面一头（左）")
RIGHT_SIGNALS = ("画面右侧", "画右", "屏幕右侧", "画面右边", "画面一头（右）")
# 越轴合法过渡信号：命中即放行方位/方向跳变
CROSSING_EXEMPT = ("骑轴", "越轴", "中性镜头", "空镜过渡", "穿过轴线", "绕过轴线",
                   "运动镜头过渡", "镜头越过", "轴线的另一侧", "换边", "重新建立空间")
# 运动方向信号
MOVE_RIGHT = ("朝画右", "向画右", "往画右", "朝画面右", "飞向画右", "跑向画右", "向画面右侧")
MOVE_LEFT = ("朝画左", "向画左", "往画左", "朝画面左", "飞向画左", "跑向画左", "向画面左侧")
# 转身/折返合法换向信号
TURN_EXEMPT = ("转身", "折返", "回身", "反向", "掉头", "急停回身", "转回")
# 景别档位（按画框大小排序，用于变化检测）
SHOT_SIZES = ("大远景", "远景", "全景", "中全景", "中景", "近景", "特写", "大特写")
# 建立镜头景别（能说明空间关系的宽景）
ESTABLISH_SIZES = ("大远景", "远景", "全景")
# 建立/承接豁免：命中即认为空间已交代，不报缺建立镜头
ESTABLISH_EXEMPT = ("承接上镜", "承接上一镜", "延续上镜", "接上一镜", "relay=True",
                    "接续", "上一镜结尾", "同一场戏", "续接")
# 光位方向词（用于跨镜一致性）——只查「光从哪来」，归一化到方向类。
# 注意：轮廓光是逆光产生的效果，与逆光同归一为 back，避免同一场戏被当成两种光位。
LIGHT_DIR_MAP = {
    "逆光": "back", "逆照": "back", "轮廓光": "back", "侧逆光": "back-side",
    "顺光": "front", "侧光": "side", "顶光": "top", "底光": "bottom",
}
# 色温/签名色【不参与光位连贯性检查】：冷暖对冲（凤希冷白/阿杰赤金）是设计意图，
# 不是「光线时间跳变」。仅作文档登记，门禁不拿它判跨镜一致性。
LIGHT_TEMP_KEYS = ("暖金", "冷白", "金红", "冷青灰", "青紫", "暖黄", "冷调", "暖调")
# 换场景/时间推进交代（光线变化合法化）
LIGHT_CHANGE_EXEMPT = ("云开", "日出", "日落", "夜幕", "天光", "时间推进", "转场", "换场景", "新场景")

# ---- 御剑姿态判据（RIDE_POSTURE）----
# 蹲踞/低伏信号：命中即认为写了蹲姿（旧规范「双膝屈曲/身体前倾压低」是蹲姿源头）
RIDE_CROUCH_SIGNALS = ("双膝屈曲", "双膝弯曲", "膝盖深屈", "半蹲", "深蹲", "蹲踞", "蹲在剑", "蹲伏",
                       "身体前倾压低", "压低重心", "重心压低", "身体压低", "低伏姿态")
# 直立站剑信号：命中即认为姿态正确（正面声明优先）
RIDE_UPRIGHT_SIGNALS = ("直立站在飞剑", "直立站剑", "身体直立", "腰背挺稳", "膝盖放松", "站姿直立",
                         "恢复直立", "自然直立")
# 低伏合法豁免：竞速/俯冲短镜写明理由才放行蹲姿
RIDE_CROUCH_EXEMPT = ("竞速", "竞速低伏", "俯冲", "压低变体", "短暂失重", "低空高速", "加速段")
# 御剑态信号：只有御剑镜才查姿态（避免误伤地面打斗的合法屈膝）
RIDE_STATE_SIGNALS = ("御剑", "脚踏飞剑", "脚踩飞剑", "踏在飞剑", "站在飞剑", "脚下飞剑", "飞剑上", "御剑飞行")

# ---- 发剑动作判据（SWORD_CAST）----
# 摸剑放气信号：这些措辞会让 H3 生成「手摸剑柄/捋剑身就冒剑气」的错误画面。
# 关键：「剑气沿刃面脱离」是静态离刃描述，没绑定到挥砍动作时，H3 会理解成手在剑上摸一下放气——本剧镜8 的真实翻车点。
CAST_TOUCH_SIGNALS = ("摸剑", "摸脚下的剑", "摸脚下飞剑", "伸手够", "捋剑", "抚剑", "按在剑上", "手摸", "触及剑柄",
                      "沿刃面脱离", "沿刃面", "离刃", "剑身脱离")
# 剑气外放信号：本镜有发剑气动作才查（否则不误报）
CAST_QI_SIGNALS = ("剑气", "气刃", "剑气宽刃", "剑气外放", "放出一道", "凝成一道", "沿刃面脱离", "剑气对冲")
# 合法发剑写法：①剑指/结印（发剑主体明确）；②剑气绑定到挥砍动作（随剑势/从剑尖甩出）。
# 注意：单写「单手握剑/握剑在手」不足以豁免——那正是镜8「单手握剑+剑气沿刃面脱离」的翻车组合。
CAST_LEGIT_SIGNALS = ("剑指", "剑诀", "并指", "结印", "随剑势", "随挥砍", "从剑尖甩出", "沿挥砍方向",
                       "随剑锋飞出", "挥剑收势", "剑尖带出")
# 负手/不参与信号：御剑时手不碰剑，明确放行
CAST_HANDS_OFF = ("双手空着", "双手不持剑", "双手负背", "手不参与", "不另持剑", "意念控制", "剑指控制")

TEXT = (
    "# 镜头合理性检查规范（连戏 / Continuity · 程序即规范）\n"
    "\n"
    "## 一、这个环节是什么\n"
    "\n"
    "对应真实影视制作的「连戏 / 连贯性检查」——场记（Script Supervisor）在分镜、拍摄、"
    "剪辑逐镜检查的那张清单。行业有通行标准：180°轴线、30°规则、视线匹配、动作接点、"
    "建立镜头、道具/服装/方位连戏（cinewright 18 个 diff code）。我们把它程序化为 CHECKS 表，"
    "门禁逐项验，缺的项补门禁，已有的项只登记不重复造轮子。\n"
    "\n"
    "## 二、检查清单（20 项，四分类）\n"
    "\n"
    "- **空间连贯**：轴线左右不跳变、运动/出入画方向一致、视线匹配、站位不遮挡、"
    "新场景有建立镜头、30°机位变化、换场景有到达交代。\n"
    "- **时间动作连贯**：动作接点（末拍=首拍）、交战不并行、时间光线一致、单镜时长合理。\n"
    "- **身份物件连戏**：道具在手连续、跨场景道具出图、服装发型身份一致、点名的人在场。\n"
    "- **叙事合理**：无空废镜、因果链完整、禁写伤痕破损。\n"
    "- **姿态动作物理**：御剑直立站剑（蹲踞仅竞速短镜）、发剑用剑指或挥剑出气（禁摸剑放剑气）。\n"
    "\n"
    "## 三、执行方式\n"
    "\n"
    "- `implemented`：旧门禁没查、本门禁新补的缺口项（轴线/方向/建立镜头/30°/光线/御剑姿态/发剑动作）。\n"
    "- `covered`：已有门禁覆盖，只登记出处，门禁汇总里引用，不重复实现。\n"
    "- `deferred`：需人工目检或像素级验证，程序只出提醒不硬拦。\n"
    "\n"
    "## 四、判据唯一真源\n"
    "\n"
    "本文件 `CHECKS` + `*_SIGNALS` / `*_EXEMPT` / `SHOT_SIZES` 等常量。门禁 `shot_logic_gate.py` "
    "直接读，不在门禁里另抄一套。改判据只改本文件。\n"
)


def get():
    return TEXT


def by_id(cid):
    for c in CHECKS:
        if c["id"] == cid:
            return c
    return None


def fingerprint():
    import hashlib
    import json
    payload = TEXT + json.dumps(CHECKS, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]
