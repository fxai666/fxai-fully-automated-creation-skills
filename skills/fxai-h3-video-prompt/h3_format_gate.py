# -*- coding: utf-8 -*-
"""H3 六段式提示词格式门禁（短剧 / 漫剧 / 多参考 Ref2VA）——**句式范式式**。

判定方式：先把每段抽象成「句子骨架 + 槽位约束」的范式（见 PARADIGMS），
再按范式校验句子落位、主体打头、动作拍 / 台词拍这几种真正能写的结构；
不再靠零散词表正反穷举。范式即规范，见
`fxai-short-drama/references/01-提示词规范.md` 的「句式范式」。

六段逐段校验：

  段① 主体定义  _audit_subject_defs
      白名单句式：`<Subject N> 是 <Picture M> 中的<身份词>。`
      身份词只取自白名单枚举，编号不重复；默认本镜从 1 连续，
      全局主体绑定模式下按全集固定表可缺号（(Sx) 仍从 S1 连续）。
      另允许 `<Audio N>` 行：绑定说话人时写成 `… <Subject N> (Sx)`，Sx 与详细描述一致。
  段② 摘要      _audit_summary
      白名单三句骨架（短剧）：`[reference generation] <站位句>。目标视频是 <Subject N> <本镜动作>。`
      `此场景不需要叠加和生成字幕、字幕条，不要出现乱码文字或扭曲不清的字形。`  # std:allow
      站位句限主体打头 + 位置动词 + 画面坐标，动作句限一句概览。
      Ref2VA（MV / 口播）走引导句检查：须含 `目标视频是 / 展示 / 采用`。
  段③ 延续分析  _audit_retention
      白名单句式（按类目枚举，一字不错）：人物 / 场景 / 道具三套整行模板。
  段④ 详细描述  _audit_detail
      白名单结构：风格句 + `[Shot 1]` 正文；主体写 `<Subject N>` 全称；
      说话人写 `<Subject N> (Sx)`，不得出现裸 `(Sx)`；台词只写 `<d>[Chinese]…</d>`；
      正文不直接引 `<Picture N>`；首事件不带时刻；编号稳定且连续。
  段⑤ 整体音效  _audit_soundscape
      白名单：非空、只写声音（命中声音类白名单词）、不夹台词、不带 `(Sx)`。
  段⑥ 非叙事音乐 _audit_music
      白名单：非空；写「无 / N/A / 不使用」或命中音乐构件白名单词。
  跨段          _audit_cross_section
      延续分析覆盖主体定义里每个 `<Subject N>`；摘要 / 详细描述不出现未定义主体；
      画外位置声明 `<Subject N> 在画面外。` 只在摘要站位句写一次，其他段重复写即拦。

语言：正文默认允许中文；`allow_chinese=False` 时退回「四段正文须全英文、中文只进 <d>」。

入口：`audit_short_drama_six_segment(shots)`、`audit_ref2va_six_segment(prompts)`
均返回 list[str]，空列表 = 通过。调用方按 fail-closed 处理：加载失败也算不通过。

本文件是门禁的**唯一事实源**（2026-11-24 依编译件行为反向重建，源码在一次蓝屏写盘中丢失）。
改动后重编同目录兜底件 `h3_format_gate.pyc`，并与 `_backup/h3_format_gate.pyc.good-*` 做差分回归，
确认违规集合一致；维护流程见 `references/09-门禁模块维护.md`。
"""

import re

# ---------------------------------------------------------------- 段名与别名

SEG_ORDER = [
    "主体定义",
    "摘要",
    "延续分析",
    "详细描述",
    "整体音效",
    "非叙事音乐",
]
SEG_HEADERS = SEG_ORDER

# 英文段名（Ref2VA：MV / 口播）→ 中文段名
SEG_ALIAS = {
    "subject_definitions": "主体定义",
    "summary": "摘要",
    "retention_analysis": "延续分析",
    "detailed_description": "详细描述",
    "overall_soundscape": "整体音效",
    "non_diegetic_music": "非叙事音乐",
}

# ================================================================ 句式范式（2026-11-28 用户定）
# 摘要 / 详细描述不再靠零散词表拦人，而是先抽象出「句子骨架 + 槽位约束」：
# 范式只规定结构（谁 + 做什么 + 对谁、句子落位），不枚举具体形容词与动作词。
# 所有专项检查都从这里取正则，规则表 = 门禁事实源，改范式只改这一处。
PARADIGMS = {
    "摘要": {
        "formula": "[任务前缀] → 站位句（谁在哪、隔多远） → 目标视频句（谁在场景里做什么）",
        "goal": re.compile("目标视频(?:是|展示|采用).+"),
        "scene_gaze": re.compile("(看向|转向|望向|盯着|注视|看着)\\s*<Subject\\s*(\\d+)\\s*>"),
    },
    "详细描述": {
        "formula": "风格句 → [Shot 1] 建场句（机位句带出场景） → 动作拍 / 台词拍逐拍（主体打头）",
        # 🔴 建场句之后每一拍必须带 At 时刻（2026-12-02 用户定，范式硬规则）：
        # 无 `At` 的裸主体动作行会被 H3 当成「对建场句里同一主体的追加静态描述」，
        # 既不是独立时间轴拍，也容易被台词口型贴回画内人。位置声明行「<Subject N> 在画面外。」
        # 不属动作拍，由范式校验单独放行（见下方 _OFFSCREEN_POS_RE）。
        "action_beat": re.compile(r"^At \d{2}:\d{2}\.\d{3},\s*(?:画外\s*)?<Subject\s*\d+\s*>"),
        # 🔴 台词拍唯一范式（2026-12-04 用户定，`说：` 前零引导语）：
        # `At + <Subject N> (Sx) + 说/画外音说 + ： + <d>`。所有表演 / 状态 / 对谁
        # 一律写成独立动作拍，按「有什么 → 做了什么 → 最后什么样子」的动作链落位。
        # H3 会把 `说：` 前的可朗读短语当台词念，故这里不收任何修饰槽位。
        "dialogue_beat": re.compile(
            r"^At \d{2}:\d{2}\.\d{3},\s*<Subject\s*\d+\s*>\s*\(S\d+\)\s*"
            r"(?:画外音说|在画面外说|画外说|说)[：:]\s*<d>"),
        "dialogue_beat_en": re.compile(
            r"^At \d{2}:\d{2}\.\d{3},\s*<Subject\s*\d+\s*>\s*\(S\d+\)\s*"
            r"(?:says in an off-screen voiceover|says?)[：:]\s*<d>", re.I),
        "modifier_before_subject": re.compile(r"([\u4e00-\u9fa5]{2,12}的)\s*<Subject\s*\d+\s*>"),
    },
}

# 句首时间状语 `At MM:SS.mmm,` 后的合法主语类（汉语句式：时间状语 + 主语 + 谓语）。
# 人物主语 `<Subject N>`（可带 (Sx) 别名 / 「画外」前缀），或叙述主语（画面 / 镜头 /
# 视线 / 画外 等可作主语的名词短语）。连词、副词、语气词都不是主语，一律不在此列。
_SUBJECT_CORE = (r"(?:(?:画外\s*)?<Subject\s*\d+\s*>"
                 r"|(?:画面|镜头|相机|摄像机|两眼|目光|视线|眼神|画外|画面外|音频|香灰))")
_REST_SUBJECT_RE = re.compile(r"^" + _SUBJECT_CORE)

# ---------------------------------------------------------------- 段① 主体定义

_IDENT_WHITELIST = (
    "男子", "女子", "老人", "小孩", "男孩", "女孩",
    "男人", "女人", "人物", "场景", "道具", "动物",
)

# 长词优先（「女子」优先于「女」类前缀匹配）
_SUBJ_DEF_LINE = re.compile(
    "^<Subject (\\d+)> 是 <Picture (\\d+)> 中的(%s)。$"
    % "|".join(sorted(_IDENT_WHITELIST, key=len, reverse=True))
)

# 场景 / 道具这类不会开口的主体
_NON_VOCAL_KINDS = ("场景", "道具")

# 专属人 / 动物才做得出的动作动词（「人做得出、屏幕桌椅做不出」标准维护）
_HUMAN_ACTION_VERBS = (
    "[站坐躺趴跪靠倚走跑跳蹲扑抿咳喘哼唱吻抱摸踢]"
    "|立在|站立|伫立|直立|立正|立着|点头|摇头|回头|转身|俯身|侧身|耸肩|摊手|摆手|挥手"
    "|招手|伸手|皱眉|挑眉|眯眼|瞪眼|眨眼|开口|张嘴|闭嘴|说话|低语"
)

# 主体后面紧跟人形动作 = 拟人句（前面是「把 / 将」时是宾语，放行）
_SUBJ_THEN_HUMAN_VERB = re.compile(
    "(?<![把将])<Subject (\\d+)>\\s*(?=" + _HUMAN_ACTION_VERBS + ")"
)

# 宽松主体定义句式：抓「身份词位置写了外观 / 衣着」的越界写法
_SUBJ_DEF_LOOSE = re.compile("^<Subject (\\d+)> 是 <Picture (\\d+)> 中的(.{2,12})。$")
_LOOK_WORDS = (
    "色", "纱", "绸", "缎", "绣", "纹", "绒", "棉", "麻", "皮", "丝", "链",
    "裙", "衣", "衫", "裤", "袍", "鞋", "帽", "发", "眉", "眼", "脸", "唇",
    "瘦", "胖", "美", "帅", "温柔", "清冷", "年轻", "苍老", "俊", "秀气",
)

# 🔴 铁律 17 配套（2026-12-07 用户定，门禁补洞）：详细描述同样不复述参考图外观。
# 规范依据：fxai-short-drama/references/01 册「详细描述里不复述外观」、
# fxai-h3-video-prompt/references/04 册铁律 17「配套一条」。主体定义 / 延续分析早已禁写
# 颜色款式，这里把同一口径补到详细描述，防止写一句「白西装压成冷灰」就覆盖参考图。
# 只拦「颜色/款式/材质 + 服饰发型配件」的复述；剧情道具作为动作对象（如「鞋侧白漆」）放行。
_WARDROBE_NOUN = (r"(?:西装|西服|外套|大衣|风衣|夹克|上衣|衬衫|衬衣|衣|裤|裙|鞋|袜|帽|"
                  r"围巾|披肩|领带|袖口|衣领|眼镜|头发|短发|发)")
_COLOR_WORD = (r"(?:白|黑|红|蓝|灰|青|绿|黄|紫|棕|银|金|米|杏|玄|月白|藏青|浅|深|素|"
               r"冷灰|暖黄|花色|格纹|条纹|棉质|烟罗|银线)")
_APPEARANCE_DESC_RE = re.compile(
    _COLOR_WORD + r"(?:色)?(?:的)?" + _WARDROBE_NOUN
    + r"|" + _WARDROBE_NOUN + r"(?:是|呈|为|压成|染成|泛着|透着)" + _COLOR_WORD
    + r"|(?:蓬松|凌乱|整齐|卷曲|笔直|齐耳|高挽|半扎|长|短)(?:的)?(?:黑|白|棕|金)?(?:头发|短发|发)"
    + r"|(?:粗|细)(?:黑|金|银)?框眼镜"
)

# 音频定义行 / 说话人绑定
_AUDIO_DEF_LINE = re.compile("^<Audio (\\d+)>")
_AUDIO_BIND = re.compile("<Subject (\\d+)>\\s*\\(S(\\d+)\\)")
# 🔴 主体定义里的 <Audio N> 整行白名单（2026-11-27 用户定）：
# 标准格式只有一句——`<Audio N> 是 <Subject M> (Sx) 的参考音色。`（官方 §2.4
# `<Audio 1> is the voice-timbre reference for <Subject 1> (S1).`）。
# 整行必须精确贴合模板：只查行首会放过「是…参考音色，作为…音色参考」这类
# 同义重复句，多一个「作为…参考」就拦。
_AUDIO_DEF_STD = re.compile(
    "^<Audio (\\d+)> 是 <Subject (\\d+)> \\(S(\\d+)\\) 的参考音色。$")

_PIC_LIST = "<Picture \\d+>(?:、<Picture \\d+>)*"

# ---------------------------------------------------------------- 段② 摘要

_SUMMARY_REQUIRED = (
    ("任务类型标签", re.compile("^\\[reference generation[^\\]]*\\]")),
    # 官方 §3 只要求一段带任务前缀的简短总结，不强制「收在…」。
    # 「收在」只在真有终点动作时才写；普通对话一句「目标视频是 A 与 B 在场景中对谈」即可。
    ("目标视频句", PARADIGMS["摘要"]["goal"]),
)
_SUMMARY_PIC_ROLE_OPT = re.compile("%s\\s*作为[^。；]*参考" % _PIC_LIST)
_STATION_MIN_CHARS = 8
# 🔴 站位句必须写死画面坐标（规范 01 册「摘要」第 319 行）：不写坐标的空话不算站位句。
_STATION_COORD_RE = re.compile("画面(?:正中|中央|左侧|右侧|上方|下方|正中偏左|正中偏右|左下方|右上方|右后方|左前方)")

# 🔴 摘要白名单三句骨架（2026-11-30 用户定，白名单式）：
# `[reference generation] <站位句。>目标视频是 <一句概览动作。>[此场景不需要叠加和生成字幕、字幕条，不要出现乱码文字或扭曲不清的字形。]`  # std:allow
# 整段必须匹配这个骨架才放行；站位句每句主体打头、动作句只写一句概览（不收过程终点）。
# 🔴 2026-12-10 三次收敛：禁字幕句标准形＝「叠加和生成字幕、字幕条」；
#   旧版（生成和叠加 / 生成与叠加 / 生成字幕和字幕条 等）仍兼容放行（drama_pipeline 会就地升级）。
# **只约束短剧分支**；Ref2VA（MV / 广告 / 口播）摘要另带段落标签与音频声明，不套这套骨架。
# 标准句原文（发给 H3 的固定条款，逐字不得改）：消息里引用它，字面量只此一处
_SUB_CLAUSE = ("此场景不需要叠加和生成字幕、字幕条，"  # std:allow
               "不要出现乱码文字或扭曲不清的字形。")  # std:allow

_NO_SUB_SENTS = (
    # 🔴 2026-12-10 标准句：开头是「不需要叠加和生成」这一形
    "叠加和生成字幕、字幕条，不要出现乱码文字或扭曲不清的字形"  # std:allow
    # 以下为生成起头的旧句：老集已落盘提示词仍须放行
    "|生成(?:和叠加字幕、字幕条和对白字幕，不要出现乱码文字或扭曲不清的字形"  # std:allow
    # 2026-12-06 前的旧句「与叠加」
    "|与叠加字幕、字幕条和对白字幕，不要出现乱码文字或扭曲不清的字形"  # std:allow
    "|字幕和字幕条，画面上不要出现叠加的字幕条、对白字幕，也不要出现乱码文字或扭曲不清的字形"  # std:allow
    "|字幕和字幕条|任何文字、字幕或字幕条|字幕)")
_SUMMARY_TEMPLATE_RE = re.compile(
    r"^\[reference generation[^\]]*\]\s*"
    r"(?P<station>[\s\S]*?。)\s*"
    r"(?P<goal>目标视频(?:是|展示|采用)(?:(?!收在)[^。])+。)"
    r"(?:\s*(?P<nosub>此场景不需要(?:%s)。))?\s*$" % _NO_SUB_SENTS
)
# 站位句白名单：主体打头 + 位置 / 包含 / 呈现动词；「与 / 和 / 分别作为…参考」这类空话不匹配。
_STATION_SENTENCE_RE = re.compile(
    r"^<Subject \d+>\s*"
    r"(?:[^，。]{0,12}?(?:坐在|站在|蹲在|跪在|靠在|倚在|停在|位于|从|在|占|铺开|的))"
)
# 动作句白名单：只写一句概览，不写「收在…」这类过程终点。
_GOAL_WHITELIST_RE = re.compile(r"^目标视频(?:是|展示|采用)(?:(?!收在)[^。])+。$")
# 详细描述里同样不许写生成过程 / 参考关系空话（2026-11-30 用户定）：只写画面里发生的事。
_DETAIL_META_RE = re.compile("共同生成|生成本镜|用于生成|生成这镜|本镜生成|分别作为.{0,12}参考|作为参考生成")

# ---------------------------------------------------------------- 段③ 延续分析

# fully_preserved 三套模板：只写正向沿用范围、结尾句号收住，不带否定尾巴。
_PRESERVED_KINDS = (
    ("人物", re.compile(
        "^<Subject (\\d+)> \\(appears in \\[[^\\]]*\\]\\): fully_preserved - "
        "人物身份、五官发型、以及参考图中的全部穿着与配件完全沿用 <Picture \\d+>。$")),
    ("场景", re.compile(
        "^<Subject (\\d+)> \\(appears in \\[[^\\]]*\\]\\): fully_preserved - "
        "场景环境、背景与画面中已有元素完全沿用 <Picture \\d+>。$")),
    ("道具", re.compile(
        "^<Subject (\\d+)> \\(appears in \\[[^\\]]*\\]\\): fully_preserved - "
        "道具形制、材质与颜色完全沿用 <Picture \\d+>。$")),
)
# 延续分析的音频行白名单：官方 §4.1 两种标记都收
#   fully_copy —— 整条原音频复用作成片音轨
#   reference  —— 只借音色 / 节奏 / 风格，不复制信号（短剧音色参考走这条）
# 按官方原句，延续分析的音频行**不带 (Sx)**（(Sx) 只在主体定义绑定行和详细描述台词行出现）
_PRESERVED_AUDIO = re.compile("^<Audio (\\d+)>: (fully_copy|reference|partially_copy|weak_reference) - .+$")

# ---------------------------------------------------------------- 段④ 通用正则

# 🔴 `<Subject N>` 后标点白名单（2026-11-28 用户定，短剧 / 多参考台词行通用）：
#   只允许 ① `(Sx)` 说话人别名；② 空白后直接接正文（汉字 / 字母 / 数字）；③ 行尾。
#   逗号 / 顿号等任何标点一律拦：`看着 <Subject 2>，说：` → `看着 <Subject 2>说：`。
_SUBJ_TAIL_WHITELIST = re.compile(r"^(?:\s*\(S\d+\)|\s*[\u4e00-\u9fa5A-Za-z0-9]|\s*$)")

_AT_RE = re.compile("At \\d{2}:\\d{2}\\.\\d{3}")

# 段内多镜（2026-12-01 用户定，见 references/03-对白镜头.md §5.7.1）：
# `[Shot 2] At 00:03.000, the camera cuts to …` 是一拍合法内容，官方 §5.1 的切镜写法。
_SHOT_CUT_RE = re.compile(
    r"^\[Shot \d+\]\s+At \d{2}:\d{2}\.\d{3},\s*"
    r"(?:the camera cuts to|the shot cuts to|the shot transitions to|the shot changes to|the shot switches to)",
    re.I)
_D_TAG_RE = re.compile("<d>")

# ---------------------------------------------------------------- 动作拍：程度 / 情态修饰的语法形态
# 2026-11-26 定：判据是**句式**，不是「踩过的词表」。这样没见过的「渐渐地」「恶狠狠地」一样拦得住。
#
# 三种句式：
#   ① 形容词叠词作修饰（死死、紧紧、轻轻、渐渐、结结实实、干干净净、空落落）
#      —— 但**数量反复**（一截一截 / 一圈圈 / 一棵棵）和**动词重叠**（说说笑笑 / 看了看）放行，
#         它们是可见的动作反复，不是程度修饰。
#   ② 「得」字补语接程度词（捧得死紧、哭得厉害）
#   ③ 程度副词 / 情态副词直接修饰（封闭类，语言学上可枚举，不是经验清单）
_REDUP_AA = re.compile("([\u4e00-\u9fa5])\\1(?=[\u4e00-\u9fa5])")
_REDUP_AABB = re.compile("([\u4e00-\u9fa5])([\u4e00-\u9fa5])\\1\\2")
# 动词字（VV 式动作反复，可见，放行）
_VERB_CHARS = set("说笑看想走跑摸攥抓握抬放递接碰砸磕站坐跪躺扶推拉拽拖摇晃抖摆跳打敲拍揉擦抹"
                  "数念唱喊叫哭啼喘喝吃咬嚼吞吐滚爬窜迈踢踩开合翻捧按扣插抽拧"
                  "讲问答盯望瞧听闻抱背扛拎提端拿取收送扔丢捡搓捻卷垂眨咽")
# 可见属性字（大小 / 高矮 / 长短…，叠词描述的是看得见的东西，放行）
_SIZE_CHARS = set("大小高低长短厚薄粗细深浅多少")
_DEG_COMP = re.compile("得(?:死|很|极|紧|厉害|凶|惨|要命)")             # ② 「得」字补语接程度词
_DEG_ADV = re.compile("(?:很|非常|极其|十分|格外|无比|相当|特别|尤其)(?![多少])")  # ③ 程度副词
# ③ 情态副词（封闭类：突发 / 速度 / 力度，语言学上可枚举）
_MODAL_ADV = ("猛地", "猛然", "霍地", "倏地", "陡然", "骤然", "蓦地", "突然", "忽然", "顿时",
              "立刻", "马上", "缓缓", "徐徐", "狠狠", "拼命", "死命", "使劲", "用力")
_D_LANG_RE = re.compile("<d>\\s*\\[(?:Chinese|English|中文|英文)\\]")
_ALIAS_REF = re.compile("\\(S(\\d+)\\)")
_DETAIL_SUBJ = re.compile("<Subject (\\d+)>")
_PICTURE_REF = re.compile("<Picture\\s*(\\d+)>")

# 触发词 / 首帧钉死 / 面部表情 / 双人眼神互动
# Combat Base V2/V3：prfight2=打斗基础、prfin1=重终结（须与 prfight2 同现）。
# camera motion 属运镜 LoRA，与战斗词可叠加。
_TRIGGER_CAM_RE = re.compile("^camera motion\\b")
_COMBAT_STRONG_RE = re.compile(
    r"交手|对招|过招|拆招|接招|出招|招式|连击|格挡|架住|架刀|硬接|硬挡|"
    r"劈砍|劈下|劈落|横斩|直刺|刺出|挑开|撩开|横扫|上架|卸力|"
    r"弓步|马步|虚步|腾挪|闪身|侧闪|后撤步|翻滚|翻身|旋身|"
    r"擒拿|锁住|绞住|绊倒|摔|投技|压制|逼退|抢攻|反击|"
    r"兵刃|兵器|剑锋|剑尖|刀锋|刀光|剑光|枪尖|棍梢|长枪|朴刀|长剑|短刀|"
    r"拳风|掌风|重拳|飞踢|侧踢|回旋踢|肘击|膝撞|近身缠斗|缠斗|肉搏|厮打|"
    r"围攻|合围|包抄|抢中线|杀招|绝招|必杀|终结一击|致命一击|最后一击|蓄势|爆发|动量")
_FINISH_RE = re.compile(r"终结|绝招|杀招|必杀|致命一击|最后一击|一击定胜负|一击制敌|收招")
_VAGUE_FIGHT_RE = re.compile(
    r"(?:两人|两人|两个人|双方|他俩|二人|一个人|一男一女|一女一男|一群人)[^。；\\n]{0,12}"
    r"(?:打斗|打架|交手|对战|搏斗|缠斗|厮打|乱挥拳|激烈枪战)|"
    r"(?:激烈|猛烈|疯狂|激烈地)?(?:打斗|打架|交战|枪战|搏杀)(?:[，,。；]|$)"
    r"(?!.*(?:格挡|招式|劈砍|刺出|侧闪|后撤步|腾挪|擒拿|摔|抢攻|反击|冲撞|击飞| momentum))")
_FIRST_FRAME_RE = re.compile("(第一帧|首帧|画面开头)")
_EXPR_RE = re.compile(
    "(笑|笑意|眼神|目光|神情|眉眼|嘴角|眼眶|抿唇|挑眉|抬眼|垂眼|眯眼|对视|相视|视线|眉眼弯|撇嘴|皱眉|扬眉"
    "|瞳孔|牙关|咬[着]?牙|眼睛(?:亮|发|睁|红)|脸色|面无表情|嘴唇(?:抿|抖|发白)|愣|发狠|屏住呼吸|睫毛(?:湿|颤)|下颌|喉结"
    # 2026-12-06：人话动作链也算面部交代——「两眼看着某某的脸」是可拍的视线动作，
    # 旧判据只认「神情/眉眼/嘴角」类状态词，和禁书面状态词的新规范直接冲突。
    r"|两眼看着|双眼看着|眼睛看着|两眼盯着|看着[^。；]{0,24}的脸|盯着"
    "|smil|grin|laugh|frown|gaze|glance|stare|eyes|brow|lip|expression|look|smirk)", re.I)
_GAZE_RE = re.compile("(对视|相视|视线|看向他|看向她|看他|看她|目光|迎上)")

# 肢体语言（动作 / 手势 / 身体姿态）——短剧与多参考共用：人物不会动＝纸片人
_BODY_RE = re.compile(
    "(伸手|摊手|摆手|挥手|招手|握手|抬手|扶手|摸|捧|攥|捏|递|接|推|拉|扶|拍|指|抱|背|扛|拎|提"
    "|跪下|走|跑|跳|蹲下|转身|俯身|侧身|前倾|后仰|弯腰|挺身|挪|移步|倾身|起身|坐下|躺下|趴下|靠过去"
    "|肩膀(?:绷|一|抽|耸)|胸膛|手腕|手指|膝盖|重心|脚步|把头|扶正|摔|爬起|摩挲|回头|点头|摇头"
    # 2026-12-06：人话动作「拿着 / 拿开 / 按下 / 垂下手」也算肢体动作
    r"|拿着|拿开|按下|垂下手|抬起手|抬起头|低下头"
    "|stand|sit|rise|reach|press|hand|arm|kneel|walk|turn|lean|bend|lift|touch|hold|grip|clasp|nodd|shake|step)", re.I)

# 台词闭合边界：`</d>` 后必须紧跟句号（中文句号优先），再接空格 / 换行 / 段末。
# 目的：H3 会把 `</d>` 后没隔断的文字继续当台词念出来（镜11「磕了三个头」、镜15「讲着讲着睡着了」被配音）。
# 官方画外音格式允许 `</d> while his lips remain completely closed.`（闭唇句紧跟台词块）。
_D_CLOSE_OK_RE = re.compile("</d>\\s*[。.]|</d>\\s*while\\b|</d>\\s*$")

# 🔴 元描述 / 否定式强调（2026-11-28 用户定）：H3 没有负向字段，
# 否定式定格强调、全称量词 + 「都在动」这类句子会被当画面内容执行，还会被念进对白
# （《带问题来》第 1/6/7/9/10 镜结尾胡言乱语实证）。背景动作只写正向、逐类给具体动作。
# 2026-11-30 扩：画外主体「零叙述」范式——详细描述只写画面里有的东西；
# 「画面里不出现 <Subject N>」「声音从画外传进来」都是否定式/重复说明，门禁硬拦。
_META_NEG_RE = re.compile(
    r"(?:根本|绝对|绝非|并非|完全)?不是.{0,10}(?:定格|木头人|木偶|静止|不动|雕像)"
    r"|(?:定格|木头人|木偶|静止|不动).{0,8}(?:根本不是|绝不是|绝非|并非|绝对不是)"
    r"|(?:每一个|每个人|所有人|人人|各自|各个).{0,8}(?:都在动|全在动|都在动起来)"
    r"|画面里(?:始终|一直|永远)?不出现\s*<Subject\s+\d+>"
    r"|(?:声音|话音).{0,6}从画外(?:传进来|传过来|传来)"
    # 2026-11-30「正向顺叙」范式：详细描述只写画面里实际出现/发生的事，
    # 用肯定句按起→承→转→收往下叙述；否定式元描述一律硬拦。
    r"|画面(?:里|上|中)?(?:始终|一直|永远)?(?:不出现|没有|看不到|看不见)(?:任何)?"
    r"(?:<Subject\s+\d+>|人物|人影|角色|字幕|文字)"
    r"|(?:无需|不必|不用|不要再|不要画|不要生成|不要出现|禁止|严禁)(?:任何)?"  # std:allow
    r"(?:<Subject|人物|画面|字幕|文字|定格)"
)
# 台词 `</d>。` 后同一行还有文字 → 必须另起 `At MM:SS.mmm, <Subject N> …` 行（状语后直接接主语）。
_D_TAIL_ACTION_RE = re.compile("</d>。\\s*(?=\\S)")

# 🔴 动作链硬规则（2026-12-02 用户定）：动作拍必须写成「先…再…最后收住」的可拍轨迹，
# 不许把几个同时成立的状态用逗号并列当动作。镜头4曾写「瞳孔收缩，嘴唇抿成一条线，
# 手指收紧，茶杯停在半空。」——四个静态定格并排，且紧跟在画外音台词行之后，
# H3 把「嘴唇抿」贴回画内人嘴上，画外音变成画内人开口。门禁此前无此规则，漏检。
_STATIC_STATE_RE = re.compile(
    "(瞳孔(?:收缩|放大|一震)|双唇(?:闭合|抿)|嘴唇(?:抿|闭|抖)|"
    "手指(?:收紧|攥紧)|茶杯(?:停在|悬在)|眼神(?:收住|沉下)|"
    "呼吸(?:放平|停住)|下颌(?:绷紧)|眉头(?:拧起)|肩膀(?:绷紧))")
_CHAIN_MARK_RE = re.compile(
    "(先|再|随后|随即|接着|然后|最后|才|一.{0,4}就|把|往|向|"
    "抬手|伸手|松手|放下|拿起|挪|移|转头|转身|走向|走|跑|推|拉|拍|"
    "侧身|俯身|起身|垂下|睁开|合上|点了一下头)")

# 🔴 范式一：物体交互动作链完整性（2026-12-05 用户定，镜6「照片悬浮空中」根因）。
# 凡是「递出 / 拿出 / 抢过 / 拿起 / 抽出」一个实体物，必须写完整的落点动作（放到 / 搁到 / 压到
# + 具体承托面），否则 H3 让物体停在半空。判据：出现「取物动词 + 物」，却没有「落物动词 + 承托面」。
_TAKE_OBJ_RE = re.compile(
    "(?:递出|递给|拿出|掏出|取出|抽出|抢过|拿起|拿起|抓起|捧起|拿起|接过|亮出|展开)"
    r"(?:一(?:沓|张|支|封|份|页|本)?|那(?:沓|张|支|封|份|页|本)?|几(?:张|页))?"
    r"(?:照片|照片|纸|纸页|信|辞职信|辞职书|笔|钢笔|签字笔|文件|合同|单子|流程单|名片|合影|报告)")
_PLACE_OBJ_RE = re.compile(
    "(?:放到|放在|搁到|搁在|压到|压在|摆到|摆在|丢到|掷到|拍在|摔在|按在|扔在|摊在|摊开|铺在|放回|搁回|塞进|插回|合上|收进)"
    r"[^。；]{0,12}?(?:桌|桌面|桌沿|案|茶几|台面|纸上|纸页上|桌上|面前|手边|笔筒|抽屉|信封|文件堆|桌面中央)"
    # 手持终态也算动作链闭合：物体明确攥/捏/握在手里，不会悬浮（镜7抢照片质问、镜20抢纸）
    r"|(?:攥|捏|握|抓|拿|举)[^。；]{0,6}?(?:在手里|在手中|在手心|在胸前|在手边|着不放|在手上)"
    r"|(?:捧|抱)在(?:胸前|怀里|手里)")
# 承托面若在场景图里确实存在，须用「场景图方位锚点」写明（范式三），如「画面左侧大班台的桌面」。

# 🔴 范式四：不得「纯状态形容词 / 名词化状态」当动作拍（2026-12-05 用户定，镜17/19「神色不动」根因）。
# H3 六段式核心＝可观测因果链；动作拍必须「主体 + 动词 + 对象」，纯状态词画不出来。
# 判据是语法形态：状态词后面没有可拍动词（抬/转/攥/放/看/走…）就拦。
# 2026-12-05 补：成语式整词（面沉如水 / 面无表情 / 不动声色…）一并拦——
#   用户定「用大白话说人话」，成语式与「神色不动」同类，模型同样识别不了。
_STATIC_ADJ_RE = re.compile(
    "(?:神色|神情|面色|脸色|表情|目光|眼神|眉眼|语气|语调|语声|态度|姿态|状态)"
    r"(?:不动|不变|平静|沉静|冷静|平和|平稳|平缓|安详|镇定|自若|如常|依旧|依然|冷峻|冷漠|严肃|凝重|复杂|木然|呆滞|空白|淡然|深沉|温和|柔和|发急|发愣|发白|发直|发亮|发狠|发冷|发火|紧绷|僵硬|专注|局促|阴沉|难看|低落|无波|暗淡|躲闪|飘忽)"
    r"|面(?:无表情|无表情地|沉如水|如止水|不改色|无血色|无人色|露难色|带讥色)"
    r"|(?:不动声色|不露声色|喜怒不形于色|处变不惊|镇定自若|泰然自若|若无其事|波澜不惊|古井无波|声色不动)"
    # 2026-12-06 补：镜8「神情愧疚」、镜20「神情僵住」、镜14「神情不容置疑」漏检——
    # 状态词根后跟的是具体情绪/定格词，旧词表只收「平静/沉静」类，全放行。
    r"|(?:神色|神情|面色|脸色|表情|目光|眼神|眉眼|语气|语调|语声|态度|姿态|状态)"
    r"(?:愧疚|僵住|凝住|不容置疑|不容反驳|绷着|发紧|复杂难言|说不清)")

# 台词内容：状态词审计要先把 `<d>…</d>` 挖掉——人物说「我很平静」是合法台词，不是画面描述缺陷。
_DIALOG_RE = re.compile(r"<d>.*?</d>", re.S)

# 🔴 范式三补丁（2026-12-05 用户定，镜19/21/22「站在一旁」根因）：
# 「在一旁 / 在一边 / 在旁边 / 附近 / 身侧」是**含糊站位**——它没落到场景图的任何锚点上，
# H3 只能自由发挥，最典型的结果就是给人物身前凭空补一张办公桌。
# 判据：这类词所在小句里必须同时出现「画面左侧 / 画面右侧 / 画面正中」这类绝对方位。
_VAGUE_POS_RE = re.compile(r"(?:站在|坐在|位于|立在|蹲在|靠在|在)(?:一旁|一边|旁边|附近|身侧|边上)")
_ZONE_ABS_RE = re.compile(r"画面(?:左侧|右侧|正中|中央|中间|左边|右边)")
_VISIBLE_VERB_RE = re.compile(
    "(?:抬|低|转|扭|偏|点|摇|攥|握|抓|捏|放|搁|推|拉|递|接|拿|按|拍|敲|摸|指|站|坐|走|转身|"
    "俯|倾|靠|伸|收|合|张|睁|闭|看|望|盯|瞥|扫|咬|抿|颤|抖|起伏|前倾|后仰|攥紧|收紧)")

# 🔴 范式三：场景家具锚定（2026-12-05 用户定，镜9/19/22「办公桌凭空产生」根因）。
# 提到场景里的家具时，必须带「场景图方位锚点」，否则 H3 另造一个。
_FURNITURE_RE = re.compile(
    "(?:办公桌|大班台|前台桌|餐桌|圆桌|桌子|桌|办公椅|转椅|椅子|沙发|茶几|矮几|柜|书架|书柜|"
    "台灯|落地灯|吊灯|落地窗|窗|钢琴|床|柜台|吧台|屏风|鱼缸|绿植|花盆|冰箱|电视|复印机|打印机)")
# 锚点必须与家具名词紧邻：方位词 + ≤4字 + 家具，或 家具 + ≤4字 + 方位/场景图来源。
# 不得只凭段落里任意一处「画面左侧」（那是人物站位）就算家具被锚定。
# 有效锚点＝明确写出「场景图/参考图」来源，或用家具专名（大班台/办公桌/沙发/茶几/书柜）
# 并带方位；泛指「桌」「画面左侧桌后」不算——那正是凭空造桌的措辞。
_SCENE_ANCHOR_RE = re.compile(
    r"(?:场景图|参考图)(?:里|中|的)?[^。；，]{0,12}?(?:办公桌|大班台|桌|椅|沙发|茶几|柜|台灯|窗)"
    r"|(?:画面|图中)(?:左侧|右侧|中央|正中|中间|靠窗|窗边|前景|后景|角落|左前方|右前方|左后方|右后方)"
    r"[^。；，]{0,4}?(?:办公桌|大班台|前台桌|桌子|办公椅|沙发|茶几|书柜|书架|台灯)"
    r"|(?:办公桌|大班台|办公椅|沙发|茶几|书柜|书架|台灯)"
    r"[^。；，]{0,4}?(?:左侧|右侧|中央|正中|靠窗|窗边|前景|后景|角落)")

# 🔴 范式三补强（2026-12-05 用户定，镜9「坐办公椅却凭空多出办公桌」根因）：
# 家具「存在」不等于「位置对」。凡家具**参与人物动作**（坐/靠/伏/趴、手按/拍/点/放桌面、
# 从桌上拿取），必须带「场景图方位锚点」写清它在画面哪一侧，否则 H3 会另造一件家具。
# 判据：家具或承托面与动作紧邻出现，却全段找不到方位锚点。
_ACTION_FURNITURE_RE = re.compile(
    r"(?:桌面|桌上|桌沿|桌角|台面|椅背|椅面|沙发上|桌面中央)"
    r"|(?:坐|靠|伏|趴|拍|点|按|推|放|搁|摊|签|写|撑|撑住|趴伏)"
    r"[^。；，]{0,6}?(?:桌|椅|沙发|台|茶几)")

_SPEECH_INTENT_RE = re.compile("(默念|念叨|念出|念那句|说|画外说|开口|低声|画外|内心|画面外传来|心声)")
# 说话引导词统一用「说」字（2026-11-25 用户定）：所有发声说话处一律「说」，不用「道」。
_BAD_DAO_RE = re.compile("道[：:]\\s*<d>|笑道[：:]|低声道[：:]|冷声道[：:]|大声道[：:]|说道[：:]|道[：:]")
# 画外声音引导词（2026-11-25 两版并存，按实测效果选用）：
#   他人在画外 → `<Subject N> (Sx) 画外音说`（2026-12-02 统一口径；挂主体，说话人不在画内、无口型可贴）；
#   自己的心声 → 两套合法写法：
#     ① `画面外传来…声音 (Sx)`（不挂主体）；
#     ② 早点铺实测版 `At MM:SS.mmm, 画外 <Subject N> (Sx) 的心声，他嘴唇始终不动：<d>…`
#        ——挂主体但必须在同一引导句里写「画外 + 嘴唇始终不动」，且画面描述写「嘴唇始终闭着」。
#        只写「紧闭着嘴默默的说」不够，H3 仍会驱动口型（第5集镜7/17实测）。
# 🔴 2026-12-02 用户定稿：画外说话统一写「画外音说」，旧 `在画面外说` / `画外说` 仅作兼容放行。
_VO_RE = re.compile("(画面外传来|画面外.*声音|画外传来|画外.*声音|画外音说|在画面外说|画外说|画外\\s*<Subject\\s*\\d+>\\s*\\(S\\d+\\)\\s*的心声)")
_VOICE_HEART_RE = re.compile("(画面外传来|画面外.*声音|画外传来|画外.*声音)[^。<d>]{0,24}声音\\s*\\(S\\d+\\)")
# 早点铺实测心声版：挂主体 + 画外 + 硬写嘴唇不动；时间码与台词同一行。
_VOICE_HEART_LZ_RE = re.compile(
    "画外\\s*<Subject\\s*(\\d+)>\\s*\\(S(\\d+)\\)\\s*的心声"
    "[^。<d>]{0,30}?(嘴唇始终不动|嘴唇始终闭着|双唇(?:始终)?不动|双唇(?:始终)?闭合)"
)
# 官方 voiceover 标准写法（base-modes-en.txt §4.4）：固定英文短语 + </d> 后紧跟闭唇句。
_VOICEOVER_OFFICIAL_RE = re.compile(
    "says in an off-screen voiceover\\s*[:：]\\s*<d>\\[Chinese\\][\\s\\S]*?"
    "</d>\\s*while\\s+(?:his|her|their)\\s+lips\\s+remain\\s+(?:completely\\s+)?closed"
)
# 视线用词（2026-11-25 用户定）：「两眼落在 <Subject N> 脸上」是规范落点写法，
# 但落点是物件 / 手心 / 地面等非主体时用「落在」H3 会理解偏（第5集镜17「两眼落在自己空空的手心上」
# 却把目光绑到了旁边的娘）。落点非 <Subject> 时应写「两眼看着 / 盯着 X」。
_GAZE_FALL_RE = re.compile("(?:两眼|目光|视线|眼神)\\s*落在\\s*([^，。；、,;]{1,24})")

_ONOMATOPOEIA_RE = re.compile(
    "(吱呀|磨牙|咯吱|咔嚓|哗啦|噼啪|窸窣|呜咽|嗡嗡|滴答|突突|沙沙|咕噜|哐当|砰|啪嗒|簌簌|飒飒)"
)

# ---------------------------------------------------------------- 段⑤ 整体音效

_SOUND_WHITELIST = (
    "声", "响", "鸣", "噪", "嗡", "哗", "砰", "啪", "呼", "嘶",
    "滴答", "心跳", "蜂鸣", "回响", "喘息", "摩擦",
)

# ---------------------------------------------------------------- 段⑥ 非叙事音乐

_MUSIC_NONE = re.compile("^(?:无|none|n/?a|不使用|不加|没有|留空)\\s*[。.]?$", re.I)
_MUSIC_WHITELIST = (
    "旋律", "和弦", "节奏", "鼓", "贝斯", "钢琴", "弦乐", "管弦", "合成", "电子",
    "铺底", "单音", "拨弦", "音色", "打击乐", "渐强", "渐弱", "速度", "拍子", "琶音",
    "低音", "长音", "混响", "和声", "节拍", "音垫", "琶音",
)

# --- 音效两段正确范式收紧（2026-12-14 用户定，据 base-modes-en.txt §4.6/4.7）---
# 这两段以前只跑「命中白名单词即放行」，从未按官方定义验证过；门禁放过 ≠ 符合范式。
# 新规则只在「系统生成音频」（短剧，ctx.audio_driven=False）时生效；
# MV / 数字人走原音频复用（audio_driven=True），另按 02 册口径，不套本范式。

# 无声元描述：拿「没有声音」当音效写。官方 §4.6：只有用户明确要求全片静音才写 N/A。
_SOUND_SILENCE_RE = re.compile(
    "静场|静默|死寂|寂静|沉寂|万籁俱寂|无声|没有声音|只剩呼吸|鸦雀无声|一拍静止"
)
# 印象式配乐空话：官方 §4.7 禁抽象情绪词 / 解释配乐的情绪功能。
_MUSIC_IMPRESSION_RE = re.compile(
    "一记|压住|压场|造紧张|营造|紧张感|压迫感|悬念感|肃杀感|悲壮感"
)
# 配乐编制 / 乐器词（非「无」时须命中至少一个）
_MUSIC_INSTRUMENT_WORDS = (
    "钢琴", "弦乐", "管弦", "大提琴", "小提琴", "中提琴", "贝斯", "低音提琴",
    "鼓", "定音鼓", "合成器", "电子", "拨弦", "打击乐", "音垫", "竖琴",
    "长笛", "单簧管", "圆号", "小号", "单音", "长音", "和弦", "琶音", "旋律", "和声",
)
# 配乐速度 / 动态走向词（非「无」时须命中至少一个）
_MUSIC_MOTION_WORDS = (
    "速度", "缓慢", "慢速", "中速", "快速", "徐缓", "急促",
    "渐强", "渐弱", "渐起", "渐收", "收束", "铺底", "渐次", "音量", "强弱", "节奏",
)

# ---------------------------------------------------------------- 语言策略

_ENGLISH_SECTIONS = ("摘要", "详细描述", "整体音效", "非叙事音乐")
_CJK_RE = re.compile("[一-鿿]")


# ================================================================ 工具


def _strip_d_tags(text):
    """去掉 `<d>…</d>` 对白标签（含其中文），门禁只看标签外的正文。"""
    return re.sub("<d>.*?</d>", "", text, flags=re.S)


# 🔴 角色名 / 称呼全局禁用（2026-11-30 用户定）：整条提示词任何段落里，
# 对角色 / 主体 / 场景 / 道具的引用一律写 `<Subject N>` 全称，不写名字或称呼；
# 唯一例外是 `<d>…</d>` 台词内的真人说话内容，按台词真值保留。
_ROLE_TITLE_WORDS = (
    "父亲", "母亲", "爸爸", "妈妈", "爷爷", "奶奶", "外公", "外婆",
    "儿子", "女儿", "哥哥", "姐姐", "弟弟", "妹妹", "嫂子", "姐夫", "妹夫",
    "叔叔", "婶婶", "舅舅", "姑姑", "姨夫", "姨妈", "大爷", "大娘", "大叔", "大婶",
    "阿姨", "少爷", "小姐", "先生", "女士", "夫人", "老爷", "王爷", "侯爷",
    "公子", "姑娘", "老板", "老师", "大夫", "医生", "护士", "警察", "律师",
)
_ROLE_TITLE_RE = re.compile("|".join(sorted(_ROLE_TITLE_WORDS, key=len, reverse=True)))
# 「其他 / 他人 / 他乡 / 他日 / 他年 / 他处」不是代词；「她们」是代词，照拦。
_PRONOUN_RE = re.compile(r"(?<!其)[他她](?:们)?(?!人|乡|日|年|处)")


def _audit_no_character_names(i, secs, ctx, forbidden_names=None):
    """跨段硬拦：六段正文里不许出现角色称呼词、项目角色专名、裸「他 / 她」。

    `<d>…</d>` 台词内是人物实际说出口的内容，按真值保留，不在此检查范围内。
    forbidden_names：项目角色真名清单，由调用方从项目配置传入（门禁模块不硬编码项目专名）。
    """
    bad = []
    if isinstance(forbidden_names, str):
        forbidden_names = [x.strip() for x in re.split("[,，、]", forbidden_names) if x.strip()]
    names = sorted({n for n in (forbidden_names or ()) if n}, key=len, reverse=True)
    for sec, body in secs.items():
        txt = _strip_d_tags(body or "")
        for name in names:
            if name in txt:
                bad.append("镜%d 「%s」出现角色名「%s」——整条提示词任何段落对人物 / 场景 / 道具的"
                           "引用一律写 `<Subject N>` 全称；角色真名只留在角色档案与非提示词文本里。"
                           "（`<d>…</d>` 台词内按真值保留）" % (i, sec, name))
        for m in _ROLE_TITLE_RE.finditer(txt):
            bad.append("镜%d 「%s」出现称呼「%s」——称呼同样是对主体的引用，必须写成 `<Subject N>`；"
                       "台词 `<d>…</d>` 里人物实际说出口的称呼按真值保留，不算违规" % (i, sec, m.group(0)))
        for m in _PRONOUN_RE.finditer(txt):
            bad.append("镜%d 「%s」出现裸代词「%s」——必须写成 `<Subject N>` 全称"
                       % (i, sec, m.group(0)))
    return bad


def _split_sections(prompt):
    """按段名行切六段，返回 (dict 段名->正文, dict 段名->行号)。

    段名必须**独立成整行**（允许冒号后缀）。这样正文里偶然提到「摘要」不会误切。
    中文段名（短剧）与英文段名（Ref2VA：MV / 口播）等价，统一归一化成中文键。
    """
    lines = prompt.splitlines()
    idx = {}
    for j, t in enumerate(lines):
        key = t.strip().rstrip(":：")
        key = SEG_ALIAS.get(key, key)
        if key in SEG_ORDER and key not in idx:
            idx[key] = j
    secs = {}
    order = sorted(idx.items(), key=lambda kv: kv[1])
    for k, (name, j) in enumerate(order):
        end = order[k + 1][1] if k + 1 < len(order) else len(lines)
        secs[name] = "\n".join(lines[j + 1:end]).strip()
    return secs, idx


def _nonempty_lines(body):
    return [x.strip() for x in body.splitlines() if x.strip()]


def render_six_segment_md(prompt, title="提示词", intro="",
                          shots=None, params=None):
    """把六段式真值渲染成短剧同款人读版 Markdown（完整版式）。

    版式（与短剧 `镜头六段式提示词.md` 对齐，见 fxai-face-edit 07 册）：
      # 标题 → > 说明 → ## 镜头 N · 简述（起止秒） → 每段 ### 段名 + 独立代码块
      → ## 本片参数 表格（params 非空时）
    唯一事实源：段名与顺序取 SEG_ORDER，中英段名由 _split_sections 归一化。
    shots: [(镜头号, 简述, 起止秒), ...]；为空则不输出镜头节（兼容 MV 自写分镜标题）。
    params: [(项, 值), ...] 或 dict；为空则不输出参数表。
    <Subject N> / <Picture N> / <d>[Chinese]…</d> 是模型指令标签，
    写在普通段落会被 Markdown 当 HTML 吞掉，故每段单独包 ```text 代码块。
    本函数只产出人读版；提交给模型的真值仍是入参 prompt 本身，排版不污染。
    """
    # 幂等：若传入的已是六块版（### 段名 + 代码块），先按段名抽回裸真值再渲染。
    # 否则 _split_sections 认不出 `### 段名` 行，会把六段全切空——重复落盘会丢真值。
    if re.search(r'(?m)^###\s+(主体定义|摘要|延续分析|详细描述|整体音效|非叙事音乐)\s*$', prompt) \
            and re.search(r'```text', prompt):
        blocks = re.findall(r'```(?:text|plaintext)?\s*\n(.*?)\n```', prompt, re.S | re.I)
        heads = re.findall(r'(?m)^###\s+(.+?)\s*$', prompt)
        pairs = [(h, b) for h, b in zip(heads, blocks) if h in SEG_ORDER]
        if pairs:
            prompt = "\n\n".join("{}:\n{}".format(h, b.strip()) for h, b in pairs)
    secs, _ = _split_sections(prompt)
    if not any(secs.get(s, "").strip() for s in SEG_ORDER):
        raise ValueError("render_six_segment_md: 输入里六段正文全为空，拒绝落盘")
    out = ["# " + title, ""]
    if intro:
        for ln in intro.splitlines():
            out.append("> " + ln)
        out.append("")

    def emit_blocks():
        for seg in SEG_ORDER:
            out.extend(["### " + seg, "", "```text",
                        secs.get(seg, ""), "```", ""])

    if shots:
        for no, desc, span in shots:
            head = "## 镜头 %s" % no
            if desc:
                head += " · " + str(desc)
            if span:
                head += "（%s）" % span
            out.extend([head, ""])
            emit_blocks()
    else:
        emit_blocks()

    if params:
        if isinstance(params, dict):
            params = list(params.items())
        out.extend(["## 本片参数", "", "| 项 | 值 |", "|---|---|"])
        for k, v in params:
            out.append("| %s | %s |" % (k, v))
        out.append("")
    return "\n".join(out).rstrip() + "\n"


# ================================================================ 段① 主体定义


def _audit_subject_defs(i, body, ctx):
    """段① 白名单：`<Subject N> 是 <Picture M> 中的<身份词>。` + `<Audio N>` 绑定行。"""
    bad = []
    if not body:
        return ["镜%d 「主体定义」段为空——白名单句式：`<Subject N> 是 <Picture M> 中的<身份词>。`，身份词只能取 %s"
                % (i, " / ".join(_IDENT_WHITELIST))]
    seen = {}
    kinds = {}
    kinds_seq = []          # 主体定义行的类目出现顺序（行位置，与 Subject 号无关）
    audio_spk = {}
    for line in _nonempty_lines(body):
        am = _AUDIO_DEF_LINE.match(line)
        if am:
            # 🔴 整行白名单：音色绑定只有一种标准写法，不许同义重复、不许自造修饰
            sm = _AUDIO_DEF_STD.match(line)
            if not sm:
                # 音频驱动（MV / 口播）的原音频行语义不同（整条最终音轨复用），句式另有一套
                if not (ctx or {}).get("audio_driven"):
                    bad.append("镜%d 「主体定义」<Audio %s> 行不符合白名单句式（%s…）——"
                               "只能写一句 `<Audio N> 是 <Subject M> (Sx) 的参考音色。`，"
                               "勿把「是…参考音色」和「作为…音色参考」叠在一句里，也不加其它修饰"
                               % (i, am.group(1), line[:40]))
                continue
            bind = _AUDIO_BIND.search(line)
            if _ALIAS_REF.search(line) and not bind:
                bad.append("镜%d 「主体定义」<Audio %s> 行里的 (Sx) 没挂到主体上——"
                           "音频对应某个说话人时必须写成 `<Subject N> (Sx)`（官方 §2.4）"
                           % (i, am.group(1)))
            if bind:
                # 主体 → 说话人编号（音频只借号，不重新编号）
                audio_spk[int(bind.group(1))] = int(bind.group(2))
            continue
        m = _SUBJ_DEF_LINE.match(line)
        if not m:
            # Ref2VA 分支允许场景写场所名（宽松句式），但身份词位置不得夹外观/服饰形容
            m2 = _SUBJ_DEF_LOOSE.match(line) if (ctx or {}).get("ref2va") else None
            if m2 and not any(w in m2.group(3) for w in _LOOK_WORDS):
                n, pic, kind = m2.group(1), m2.group(2), "场景"
            else:
                bad.append("镜%d 「主体定义」不符合白名单句式（%s）——只允许 "
                           "`<Subject N> 是 <Picture M> 中的<身份词>。`，人物身份词只能取 %s，"
                           "不加任何修饰、句末带句号；场景可写场所名但不许夹外观/材质/服饰形容"
                           % (i, line[:36], " / ".join(_IDENT_WHITELIST)))
                continue
        else:
            n, pic, kind = m.group(1), m.group(2), m.group(3)
        if n in seen:
            bad.append("镜%d 「主体定义」重复定义 <Subject %s>——每个主体只能有一行" % (i, n))
        seen[n] = pic
        kinds[n] = kind
        kinds_seq.append(kind)
    nums = sorted(int(k) for k in seen)
    # 🔴 2026-12-05 用户定：Subject 号是**本镜局部**引用，同一分镜内必须从 1 连续编号。
    # 跨镜人物一致性靠「同一参考图 = 同一人物身份 + fully_preserved」保证，不靠固定 Subject 位。
    # 全局绑定表造成的跳号（1/2/4/6）虽画面未必出错，但违背规范，硬拦。
    if nums and nums != list(range(1, len(nums) + 1)):
        bad.append("镜%d 「主体定义」主体编号不连续（当前 %s）——须在本镜内从 <Subject 1> 起顺序编号 "
                   "1,2,3…；<Subject N> 是本镜局部引用，跨镜人物一致性靠同一参考图=同一人物身份保证，"
                   "不许用跨镜固定编号造成本镜跳号"
                   % (i, "、".join("Subject %d" % x for x in nums)))

    # 一张图只能被一个主体引用（2026-11-26 用户定，实测结论）：
    # 画外声音必须**单独占一个参考图槽位**——把同一张图再传一份成为新的 <Picture M>，
    # 主体定义写 `<Subject N> 是 <Picture M> 中的…`。
    # 复用同一张图（如 `<Subject 4> 是 <Picture 1> 中的男孩`）等于告诉 H3「说话的就是画内那个人」，
    # 口型照样被驱动。第5集镜17：复用 Picture 1 时嘴张开，改成独立 Picture 4 后锁住。
    _pic2sub = {}
    for _n, _pic in seen.items():
        _pic2sub.setdefault(int(_pic), []).append(int(_n))
    for _pic, _ns in sorted(_pic2sub.items()):
        if len(_ns) > 1:
            bad.append("镜%d 「主体定义」<Picture %d> 被 %s 共用——一张图只能给一个主体。"
                       "画外声音要单独占一个图槽：把同一张图再传一份作为新的 <Picture M>，"
                       "写成 `<Subject N> 是 <Picture M> 中的…`；复用同一张图会让 H3 把声音"
                       "贴回画内那张脸上（第5集镜17 实测）"
                       % (i, _pic, "、".join("<Subject %d>" % x for x in sorted(_ns))))

    ctx["subjects"] = {int(k): int(v) for k, v in seen.items()}
    ctx["subject_kind"] = {int(k): v for k, v in kinds.items()}
    ctx["audio_spk"] = audio_spk
    # 🔴 主体定义类目顺序（2026-12-11 用户定，硬）：人物在前 → 场景居中 → 道具最后。
    # 按定义行的出现顺序（非 Subject 号）取类目组序号 0/1/2，回退即乱序硬拦；同类目内多行并列合法。
    # 只调整定义行的排列即可合规——<Subject N> 是显式标号、H3 按号绑定，行位置不影响引用，
    # 无需重排编号或改详细描述里的引用号。
    _rank_of = lambda k: 1 if k == "场景" else (2 if k == "道具" else 0)
    ranks = [_rank_of(k) for k in kinds_seq]
    if ranks != sorted(ranks):
        desc = " → ".join(
            "%s(%s)" % (kind, "人物" if _rank_of(kind) == 0 else "场景" if _rank_of(kind) == 1 else "道具")
            for kind in kinds_seq)
        bad.append("镜%d 「主体定义」类目顺序不对（%s）——须人物在前、场景居中、道具最后；"
                   "把定义行按人物→场景→道具重排（<Subject N> 号保持不变，详细描述引用号不用改），"
                   "同类目内可任意并列"
                   % (i, desc))
    return bad


def _check_anthropomorphic(i, text, where, ctx):
    """场景/道具主体后紧跟人用动词 = 拟人句式，拦。

    处理只有一条路：按规范格式重新书写（`<Subject N> 是…那块<物件名>` 的是+名词句）。
    """
    bad = []
    kinds = (ctx or {}).get("subject_kind") or {}
    for m in _SUBJ_THEN_HUMAN_VERB.finditer(text or ""):
        n = int(m.group(1))
        kind = kinds.get(n)
        if kind not in _NON_VOCAL_KINDS:
            continue
        frag = " ".join(text[m.start():m.start() + 30].split())
        bad.append("镜%d 「%s」把%s主体 `<Subject %s>` 写成了拟人句（%s…）——「%s」不会自己做这个动作，"
                   "模型会照着文字凭空多生成一个人形。这类异常是**格式书写错误**，只按规范格式重新书写即可："
                   "写成 `<Subject %s> 是…那块<物件名>` 的是+名词句，动词落在物件上；"
                   "**禁用**补「画面里只有两个角色」这类元限定堵漏"
                   % (i, where, kind, n, frag, kind, n))
    return bad


# ================================================================ 段② 摘要


def _bad_gaze_to_nonvocal(i, text, ctx, where):
    """场景 / 道具不是视线对象：拦「看向 / 转向 <Subject N>（场景）」这类人用动作。"""
    bad = []
    kinds = (ctx or {}).get("subject_kind") or {}
    for m in PARADIGMS["摘要"]["scene_gaze"].finditer(text or ""):
        n = int(m.group(2))
        if kinds.get(n) not in _NON_VOCAL_KINDS:
            continue
        before = text[max(0, m.start() - 6):m.start()]
        if re.search("镜头|画面|相机|摄像机", before):   # 镜头转向场景是合法运镜
            continue
        bad.append("镜%d 「%s」把场景 / 道具当成了观看对象（「%s <Subject %d>」）——"
                   "场景是环境，只写人在场景里对话，视线只落在本镜的人物主体上；"
                   "场景由机位句带出来，不写「看向 / 转向场景」"
                   % (i, where, m.group(1), n))
    return bad


def _audit_summary(i, body, ctx):
    """段② 白名单：任务类型标签 + 站位句 + 目标视频句；不带 Picture、不带 (Sx)。"""
    if not body:
        return ["镜%d 「摘要」段为空——白名单骨架（官方 §3）："
                "`[reference generation] <站位句>。目标视频是 <Subject N> <本镜动作>。%s`"
                "图与人的对应关系写在主体定义里，摘要不重复挂 Picture" % (i, _SUB_CLAUSE)]
    bad = []
    flat = " ".join(_nonempty_lines(body))
    # 🔴 连续句号（2026-12-07 用户定）：站位句自身带句号时，拼接处再补一个会得到「。。」。
    # 骨架正则会回溯把两个句号都吞进 station 组，必须单独硬拦。
    if "。。" in flat:
        bad.append("镜%d 「摘要」出现连续句号「。。」——站位句与目标视频句之间只留一个句号；"
                   "拼接前沿用 `station.strip().rstrip('。') + '。'` 规范化，"
                   "勿手抄双句号（当前：%s）" % (i, flat[:60]))
    # 🔴 白名单三句骨架（2026-11-30 用户定）：整段必须匹配才放行，不匹配就给正面模板。
    # 只约束短剧分支；Ref2VA（MV / 口播）的摘要按官方 §3 还带段落标签与音频声明，走下面的引导句检查。
    tm = None
    if not (ctx or {}).get("ref2va"):
        tm = _SUMMARY_TEMPLATE_RE.match(flat)
        if tm is None:
            bad.append("镜%d 「摘要」不符合白名单三句骨架——整段须逐字填满："
                       "`[reference generation] <站位句>。目标视频是 <Subject N> <本镜动作>。%s` 当前：%s"
                       % (i, _SUB_CLAUSE, flat[:56]))
    elif not re.search(r"目标视频(?:是|展示|采用)", flat):
        bad.append("镜%d 「摘要」缺引导句——须写成 `目标视频是 / 展示 / 采用 …`（官方 §3）" % i)
    if "<Picture" in flat:
        bad.append("镜%d 「摘要」出现 <Picture N> —— 这是**首帧污染源**：H3 会把它当具体帧锚点，"
                   "把参考图画成画面第 0 帧（白底四视图 / 影棚人像）。摘要里一个 Picture 都不许有，"
                   "图源已由主体定义的 `<Subject N> 是 <Picture M> 中的…` 绑定" % i)
    # 🔴 摘要主体引用（2026-11-30 用户定）：摘要里的主体必须写 <Subject N> 全称，
    # 不写中文角色名（林母 / 书禾 / 陆青野），也不写裸「他 / 她」。
    kinds = (ctx or {}).get("subject_kind") or {}
    if any(k not in _NON_VOCAL_KINDS for k in kinds.values()) and "<Subject" not in flat:
        bad.append("镜%d 「摘要」有主体却没有一个 `<Subject N>`——摘要里的主体 / 场景 / 道具"
                   "一律写主体引用全称，不写中文角色名（如「林母」「书禾」）或裸「他 / 她」；"
                   "写法为 `<Subject 1> 坐在 <Subject 2> 的画面中央…`" % i)
    if re.search(r"(?:^|[，。\s])(?:他|她)(?=[^<]|$)", flat):
        bad.append("镜%d 「摘要」出现裸「他 / 她」——必须写成 `<Subject N>` 全称" % i)
    if tm is not None:
        station = tm.group("station").strip().rstrip("。")
        for sent in [x.strip() for x in station.split("。") if x.strip()]:
            if not _STATION_SENTENCE_RE.match(sent):
                bad.append("镜%d 「摘要」站位句不符合白名单句式（「%s」）——"
                           "只允许主体打头的站位句：`<Subject 1> 坐在 <Subject 2> 的画面中央` / "
                           "`<Subject 1> 在画面左侧，<Subject 2> 在画面右侧` / `<Subject 1> 在画面外`"
                           % (i, sent[:26]))
        if len(re.sub("\\s", "", station)) < _STATION_MIN_CHARS:
            bad.append("镜%d 「摘要」站位句不成立（只有 %d 字）——"
                       "白名单要求先写清谁在画面哪一侧、和谁什么关系，再写目标视频"
                       % (i, len(re.sub("\\s", "", station))))
        # 站位坐标只约束「在画人物」：空镜 / 只有场景道具 / 画外主体不写坐标。
        station_person = [int(n) for n in re.findall(r"<Subject (\d+)>", station)
                          if kinds.get(int(n)) not in _NON_VOCAL_KINDS and "画面外" not in station]
        if station_person and not _STATION_COORD_RE.search(station):
            bad.append("镜%d 「摘要」站位句缺画面坐标（%s…）——白名单站位句式："
                       "`<Subject A> 坐在 <Subject B> 的画面中央` / "
                       "`<Subject A> 在画面左侧，<Subject B> 在画面右侧`" % (i, station[:24]))
        if not _GOAL_WHITELIST_RE.match(tm.group("goal")):
            bad.append("镜%d 「摘要」动作句不符合白名单句式（「%s」）——"
                       "必须写成 `目标视频是 <Subject N> <本镜动作>。`：一句概览，"
                       "动词取「迎客 / 对谈 / 递茶 / 落座」这类概括，句子收在句号"
                       % (i, tm.group("goal")[:30]))
    al = _ALIAS_REF.search(flat)
    if al:
        bad.append("镜%d 「摘要」出现 (S%s)——`(Sx)` 是说话人编号，只在详细描述里主体开口处出现，摘要里一律不写"
                   % (i, al.group(1)))
    bad.extend(_check_anthropomorphic(i, flat, "摘要", ctx))
    bad.extend(_bad_gaze_to_nonvocal(i, flat, ctx, "摘要"))
    return bad


# ================================================================ 段③ 延续分析


def _audit_retention(i, body, ctx):
    """段③ 白名单：人物 / 场景 / 道具三套整行模板逐字照抄。"""
    if not body:
        return ["镜%d 「延续分析」段为空——白名单句式按类目枚举：\n"
                "        人物：`<Subject N> (appears in [Shot 1]): fully_preserved - 人物身份、五官发型、"
                "以及参考图中的全部穿着与配件完全沿用 <Picture N>。`\n"
                "        场景：`<Subject N> (appears in [Shot 1]): fully_preserved - 场景环境、"
                "背景与画面中已有元素完全沿用 <Picture N>。`\n"
                "        道具：`<Subject N> (appears in [Shot 1]): fully_preserved - 道具形制、"
                "材质与颜色完全沿用 <Picture N>。`" % i]
    bad = []
    kinds_hint = " / ".join(k for k, _ in _PRESERVED_KINDS)
    # 🔴 (Sx) 检查按行做，音频行豁免：音频行若带 (Sx) 单独提示，普通行带 (Sx) 照旧拦。
    lines = _nonempty_lines(body)
    for line in lines:
        if _PRESERVED_AUDIO.match(line):
            if _ALIAS_REF.search(line):
                bad.append("镜%d 「延续分析」音频行带 (Sx)——官方原句音频行不写说话人编号，"
                           "写成 `<Audio N>: reference - …` 即可，(Sx) 只在主体定义绑定行出现"
                           % i)
            continue
        hit = [k for k, rgx in _PRESERVED_KINDS if rgx.match(line)]
        if not hit:
            bad.append("镜%d 「延续分析」不符合白名单句式（%s…）——只能照抄本类目模板（%s），"
                       "面部 / 衣着 / 颜色等具体外观一个字都不写，也不带 (Sx) 说话人编号"
                       % (i, line[:34], kinds_hint))
            continue
        if _ALIAS_REF.search(line):
            bad.append("镜%d 「延续分析」出现 (Sx)——官方明确要求延续分析里不写 (Sx)，该段只写 <Subject N>"
                       % i)
        # 🔴 类目必须对应（2026-12-11 用户定，硬）：延续分析模板须与主体定义里的类目一致。
        # 旧门禁只查「这行是不是三套模板之一」，道具行套人物模板（五官/发型/穿着）也能过——
        # 用户镜8 手机道具就踩了这个洞。这里按 ctx 的 编号→类目 精确核对，串类硬拦。
        sm = re.match(r"^<Subject (\d+)>", line)
        kinds_map = (ctx or {}).get("subject_kind") or {}
        if sm:
            n = int(sm.group(1))
            want_kind = kinds_map.get(n)
            # 主体定义里的身份词（男子/女子/男人…）归一到「人物」大类，再与模板类目比对
            want = "场景" if want_kind == "场景" else ("道具" if want_kind == "道具" else "人物")
            got = hit[0]
            if want_kind and want != got:
                bad.append("镜%d 「延续分析」<Subject %d> 在主体定义里是「%s」（%s类），延续分析却写成「%s」模板——"
                           "须按主体类目照抄对应模板：人物=身份五官穿着、场景=环境背景陈设、"
                           "道具=形制材质颜色（手机等道具不得套人物模板）"
                           % (i, n, want_kind, want, got))
    return bad


# ================================================================ 段④ 详细描述


def _audit_detail(i, body, ctx):
    """段④ 白名单：触发词 + 风格句 + `[Shot 1]` 正文；编号 / 别名 / 台词 / 首帧 / 表情。"""
    ref2va = bool((ctx or {}).get("ref2va"))
    if not body:
        return ["镜%d 「详细描述」段为空——白名单结构：触发词行（`camera motion`）+ 风格 / 影调句 + "
                "`[Shot 1]` 起头的正文" % i]
    bad = []
    lines = _nonempty_lines(body)

    if ref2va:
        if not (lines and _TRIGGER_CAM_RE.match(lines[0])):
            bad.append("镜%d 「详细描述」首行不是触发词 `camera motion`——漏挂 = 运镜 LoRA 完全不生效，"
                       "提示词文本上看不出任何异常，必须补" % i)
        head = lines[0] if lines else ""
        for old in ("prfight1", "prslow1"):
            if re.search(r"\b" + old + r"\b", head):
                bad.append("镜%d 触发词行 `%s` 不合法——Combat Base V2/V3 只认 `prfight2` / `prfin1`" % (i, old))
        if re.search(r"\bprfin1\b", head) and not re.search(r"\bprfight2\b", head):
            bad.append("镜%d 触发词行有 `prfin1` 却没有 `prfight2`——终结词必须叠加在基础词上，单独用无意义" % i)
        shot_idx = next((k for k, ln in enumerate(lines) if ln.startswith("[Shot")), None)
        if shot_idx is None:
            bad.append("镜%d 「详细描述」没有以 `[Shot 1]` 起头的正文行——白名单要求正文以 `[Shot 1]` 开头" % i)
        if not _FIRST_FRAME_RE.search(body):
            bad.append("镜%d 「详细描述」没钉死首帧状态——必须写明「画面第一帧就是 <Subject N> 的实景…」，"
                       "否则模型会拿参考图的构图当第一帧（白底四视图 / 影棚人像），前 1~1.5 秒穿帮" % i)
        body_text = "\n".join(lines)
        style_line = lines[0] if lines else ""
        if style_line and _AT_RE.search(style_line):
            bad.append("镜%d 「详细描述」触发词行夹了时间轴——时间轴只写在 `[Shot 1]` 正文里" % i)
    else:
        if len(lines) < 2:
            bad.append("镜%d 「详细描述」只有 %d 行——至少两行：首行风格 / 影调句，"
                       "次行 `[Shot 1]` 起头；事件可按「一句一行」另起行（早点铺/云上清楼实测口径）"
                       % (i, len(lines)))
        body_text = "\n".join(lines) if lines else body

    if not ref2va and lines:
        style_line = lines[0]
        body_text = "\n".join(lines)
        if style_line.startswith("[Shot"):
            bad.append("镜%d 「详细描述」首行以 `[Shot` 开头——首行必须是风格 / 影调句，"
                       "`[Shot 1]` 正文段放第二行" % i)
        else:
            if _D_TAG_RE.search(style_line):
                bad.append("镜%d 「详细描述」首行（风格句）夹了台词——台词只能出现在 `[Shot 1]` 正文段" % i)
            _at = _AT_RE.search(style_line)
            if _at:
                bad.append("镜%d 「详细描述」首行（风格句）夹了时间轴（%s）——时间轴只写在正文段"
                           % (i, _at.group(0)))
            if not (len(lines) >= 2 and lines[1].startswith("[Shot")):
                bad.append("镜%d 「详细描述」第二行没以 `[Shot 1]` 起头——白名单要求正文段紧跟风格句" % i)

    kinds = (ctx or {}).get("subject_kind") or {}

    # 主体引用格式（2026-11-25 用户定）：详细描述里每次指代人物都必须写 `<Subject N>` 全称，
    # 不许用「他 / 她」这类裸代词。裸代词会让 H3 分不清动作落到哪个人身上——
    # 镜17 曾写「他跪下去、额头碰地磕了三个头」，前面没有主体引用，属于漏写。
    # 判定：按句切开（。；换行），句内有他/她、却没有任何 `<Subject N>` → 违规。
    # 台词 <d> 里的「他」是人物说的话，不算描述，先剥掉。
    _PRONOUN_EXEMPT = ("其他", "他人", "他乡", "他日", "他年", "他处")
    _no_dialogue = re.sub("<d>[\\s\\S]*?</d>", "", body_text)
    for _w in _PRONOUN_EXEMPT:
        _no_dialogue = _no_dialogue.replace(_w, "〇〇")
    _AD = bool((ctx or {}).get("audio_driven"))  # MV / 口播：原音频驱动，正文用自然叙述句
    for _sent in ([] if _AD else re.split("[。；\\n]", _no_dialogue)):
        if re.search("[他她]", _sent) and not re.search("<Subject \\d+>", _sent):
            bad.append("镜%d 「详细描述」用裸代词指代人物（%s…）——正文里每次指代都必须写 "
                       "`<Subject N>` 全称，不许用「他 / 她」。同一句里先写主体名，"
                       "后面才可以用「他」（如 `<Subject 1> 跪下去、<Subject 1> 额头碰地磕了三个头`）"
                       % (i, _sent.strip()[:26]))

    # 裸 (Sx) / 给不会发声的主体标说话人编号
    # 例外（2026-11-25 用户最终定稿）：自己的心声写「画面外传来…声音 (Sx)」，
    # 不引用画内主体——挂主体会把声音贴回画内人嘴上、被 H3 念出来。官方 §5.4 允许
    # “stable voice description followed by (Sx)”：音色描述 + (Sx) 是合法说话人写法。
    for m in re.finditer("(<Subject (\\d+)>\\s*)?\\(S(\\d+)\\)", body_text):
        if not m.group(1):
            prefix = body_text[max(0, m.start() - 30):m.start()]
            if _VO_RE.search(prefix):
                continue  # 合法的画外声音音色描述 + (Sx)
            bad.append("镜%d 「详细描述」出现裸别名 (S%s)——官方写法每次都写 `<Subject N>` 全称，"
                       "只有会开口说话的主体才带说话人编号，写成 `<Subject N> (S%s)`"
                       "（可在出场句里提前声明）；他人在画外写「<Subject N> (S%s) 画外音说」，"
                       "自己的心声写「画面外传来…声音 (S%s)」；`(Sx)` 是说话人编号，不是主体简写"
                       % (i, m.group(3), m.group(3), m.group(3), m.group(3)))
            continue
        kind = kinds.get(int(m.group(2)))
        if kind not in _NON_VOCAL_KINDS:
            continue
        bad.append("镜%d 「详细描述」给%s主体 `<Subject %s>` 标了 (S%s)——%s不会发声，"
                   "不带说话人编号，只写 `<Subject %s>`"
                   % (i, kind, m.group(2), m.group(3), kind, m.group(2)))

    # 画外声音分两类：
    #   ① 别人不在场景里（画外的娘 / 捎信人 / 爹说话）：`<Subject N> (Sx) 画外音说`（挂主体无妨）。
    #   ② 画面里的人自己的心声：两套合法写法——
    #      a) `画面外传来…声音 (Sx)`，不挂画内主体；
    #      b) 早点铺实测版：挂主体但同句必须写「画外 <Subject N> (Sx) 的心声，他嘴唇始终不动」，
    #         且画面描述写「嘴唇始终闭着」。只写「紧闭着嘴默默的说」不够，H3 仍驱动口型。
    # 拦：挂了主体、却既不是 a) 也不是 b) 的心声写法。
    for m in re.finditer("<Subject \\d+>\\s*\\(S\\d+\\)\\s*[^，。；]{0,20}?(心声|内心|默念|紧闭着嘴默默的说)", body_text):
        window = body_text[max(0, m.start() - 20):m.start() + 90]
        if "says in an off-screen voiceover" in window:
            continue  # 官方 voiceover 标准写法：闭唇句写在 </d> 之后
        if "画外" in window and re.search("嘴唇始终不动|嘴唇始终闭着|双唇(?:始终)?不动|双唇(?:始终)?闭合", window):
            continue  # 早点铺实测版：挂主体但嘴唇锁死，合法
        bad.append("镜%d 「详细描述」把自己的心声挂到了画内主体 `<Subject N> (Sx)` 上，且没有"
                   "在同一引导句写「画外 + 嘴唇始终不动」——实测这样 H3 会把声音贴回嘴上念出来。"
                   "改成「画面外传来…声音 (Sx)」不挂主体，或早点铺实测版"
                   "「At MM:SS.mmm, 画外 <Subject N> (Sx) 的心声，他嘴唇始终不动：<d>…」" % i)
    for m in re.finditer("画外道|画面外道", body_text):
        bad.append("镜%d 「详细描述」用了旧画外术语「%s」——他人在画外说话统一写"
                   "「<Subject N> (Sx) 画外音说」（旧 `在画面外说` / `画外说` 兼容）" % (i, m.group(0)))

    a_spk = (ctx or {}).get("audio_spk") or {}
    for m in re.finditer("<Subject (\\d+)>\\s*\\(S(\\d+)\\)", body_text):
        n, sx = int(m.group(1)), int(m.group(2))
        if n in a_spk and a_spk[n] != sx:
            bad.append("镜%d 「详细描述」<Subject %d> 用了 (S%d)，与主体定义里音频绑定的 (S%d) 不一致——"
                       "同一个说话人在两处必须是同一个号（官方 §2.4 音频定义不重新编号）"
                       % (i, n, sx, a_spk[n]))

    pairs = [(int(m.group(1)), int(m.group(2)))
             for m in re.finditer("<Subject (\\d+)>\\s*\\(S(\\d+)\\)", body_text)]
    sub2spk = {}
    spk2sub = {}
    for n, sx in pairs:
        sub2spk.setdefault(n, set()).add(sx)
        spk2sub.setdefault(sx, set()).add(n)

    for n, sxs in sorted(sub2spk.items()):
        if len(sxs) > 1:
            bad.append("镜%d 「详细描述」<Subject %d> 挂了两个说话人编号 %s——编号一旦定下就固定，"
                       "同一主体每次开口都用同一个号"
                       "（官方 §5.4 “Assign (Sx) once … Reuse the corresponding ID at every actual vocal event”）"
                       % (i, n, "、".join("(S%d)" % x for x in sorted(sxs))))
    for sx, ns in sorted(spk2sub.items()):
        if len(ns) > 1:
            bad.append("镜%d 「详细描述」说话人编号 (S%d) 同时给了 %s——一号只归一个说话人，"
                       "第二个开口的人要按顺序拿自己的号"
                       % (i, sx, "、".join("<Subject %d>" % x for x in sorted(ns))))

    used = sorted(spk2sub)
    if used and used != list(range(1, len(used) + 1)) and not _AD:
        miss = [x for x in range(1, max(used) + 1) if x not in used]
        bad.append("镜%d 「详细描述」说话人编号是 %s，跳了 %s——编号按开口先后从 S1 起连续排，"
                   "中间不留空号（官方 §5.1 “stable (S1), (S2), and subsequent IDs”）；"
                   "开口的人要占连续的主体号，不开口的人排在其后"
                   % (i, "、".join("S%d" % x for x in used), "、".join("S%d" % x for x in miss)))

    # `[Shot 1]` 行本身不带时刻（2026-11-26 定，与「第一帧开口」不冲突）：
    # 建场 / 机位句并进 [Shot 1] 行，起口时刻写在台词行的 At 上。
    for _l in body_text.split("\n"):
        _l = _l.strip()
        if _l.startswith("[Shot"):
            if _AT_RE.search(_l):
                bad.append("镜%d 「详细描述」`[Shot 1]` 那一行带了时刻（%s）——建场句不带时刻，"
                           "开口时刻写在台词行的 `At MM:SS.mmm,` 上"
                           % (i, _AT_RE.search(_l).group(0)))
            break
    _d_at_lines = [ln for ln in body_text.split("\n")
                   if "<d>" in ln and _AT_RE.search(ln)]
    _any_d = bool(re.search(r"<d>", body_text))
    if _any_d:
        if not _d_at_lines:
            bad.append("镜%d 有台词但台词行没有 `At` 时刻——开场说话必须写 `At 00:00.000,`，从第一帧开口" % i)
        else:
            _first_d_at = _AT_RE.search(_d_at_lines[0]).group(0).replace("At ", "").rstrip(",")
            if _first_d_at != "00:00.000":
                bad.append("镜%d 第一句台词起口是 `%s`——开场说话一律 `At 00:00.000`，从第一帧开始"
                           % (i, _first_d_at))

    n_d = len(_D_TAG_RE.findall(body_text))
    n_lang = len(_D_LANG_RE.findall(body_text))
    if n_d and n_lang < n_d:
        bad.append("镜%d 「详细描述」有 %d 处 `<d>` 但只有 %d 处带语种标签——"
                   "台词白名单写法是 `<d>[Chinese]…</d>`" % (i, n_d, n_lang))

    pm = _PICTURE_REF.search(body_text)
    if pm:
        bad.append("镜%d 「详细描述」直接引用了 <Picture %s>——正文白名单只认 `<Subject N>`，"
                   "参考图只在主体定义与摘要里挂接" % (i, pm.group(1)))

    # 🔴 说话引导词两种范式、一律用「说」不用「道」（2026-11-25 用户定）：
    #   范式A 直接说：`…说：<d>`；范式B 表情/动词+说：`…笑着说：<d>` / `…低声说：<d>`。
    #   共同硬约束：引导词必须以「说：」收尾，修饰词只在「说」前。
    for m in _BAD_DAO_RE.finditer(body_text):
        bad.append("镜%d 「详细描述」说话引导词用了「%s」——所有发声说话一律用「说」字"
                   "（道：→ 说：、笑道：→ 笑着说：、低声道：→ 低声说：），不用「道」" % (i, m.group(0)))
    # 每个台词前的引导片段必须以「说：」或合法画外声音格式收尾，否则不是合法范式。
    for m in re.finditer(r"([^。；]{0,160})<d>\[Chinese\]", body_text):
        lead = m.group(1)
        vo_ok = bool(re.search("(画面外传来|画外传来|画面外.*声音|画外.*声音)[^。]{0,24}声音\\s*\\(S\\d+\\)[：:]$", lead))
        vo_ok = vo_ok or bool(re.search(
            "画外\\s*<Subject\\s*\\d+>\\s*\\(S\\d+\\)\\s*的心声"
            "[^。]{0,30}?(嘴唇始终不动|嘴唇始终闭着|双唇(?:始终)?不动|双唇(?:始终)?闭合)[：:]$", lead))
        vo_ok = vo_ok or bool(re.search("says in an off-screen voiceover\\s*[:：]\\s*$", lead))
        en_says = bool(re.search(r"\bsays?\s*(?:gently|softly|calmly|quietly|warmly|firmly|politely|slowly|aloud)?\s*[：:]\s*$", lead, re.I))
        if not re.search("说[：:]$", lead) and not vo_ok and not en_says:
            bad.append("镜%d 「详细描述」台词前的引导词「…%s<d>」不合范式——"
                       "必须以「说：」收尾（直接说 / 笑着说 / 低声说 / 画外音说 / 在画面外说 / 画外说），"
                       "或合法心声格式「画面外传来…声音 (Sx)：」，"
                       "或官方画外音「says in an off-screen voiceover:」；不得用「道」或其他动词"
                       % (i, lead[-16:]))

    # 🔴 台词闭合边界（短剧 / 多参考共用）：</d> 后必须紧跟句号才能接后续动作。
    # H3 会把 </d> 后没有隔断的文字继续当台词配音（2026-11-25 第5集镜11「结结实实磕了三个头」、
    # 镜15「讲着讲着睡着了」被念出来的根因）。句号是台词结束的唯一硬边界。
    for m in re.finditer("</d>", body_text):
        tail = body_text[m.end():m.end() + 6]
        if not _D_CLOSE_OK_RE.search(body_text[m.start():]):
            bad.append("镜%d 「详细描述」台词 `</d>` 后没紧跟句号（后面是「%s…」）——"
                       "H3 会把没有句号隔断的后续文字继续当台词念出来。"
                       "必须写成 `</d>。`，句号之后再写动作 / 下一句台词"
                       % (i, " ".join(tail.split())[:8]))

    _lines = [l.strip() for l in body_text.split("\n") if l.strip()]

    # 🔴 元描述 / 否定式强调（2026-11-28 用户定）：H3 无负向字段，
    # 否定式定格强调、全称量词 + 「都在动」会被当画面内容执行、还会被念进对白。
    # 只查叙述正文，台词 `<d>…</d>` 里的「不是」放行。
    _body_no_d = _strip_d_tags(body_text)
    for _m in _DETAIL_META_RE.finditer(_body_no_d):
        bad.append("镜%d 「详细描述」出现槽位外文本「%s」——本段白名单只有四种行："
                   "影调行 `目标视频是 <风格>，<色调>，<光线>。` / 建场行 `[Shot N] <景别>镜头，<机位>，"
                   "<运动方式>，<主体初始状态>。` / 动作行 `<Subject N> <表情 / 肢体动作>。` / "
                   "台词行 `At MM:SS.mmm, <Subject N> (Sx)说：<d>[Chinese]…</d>。`；"
                   "这一句改写成上表任一行的句式" % (i, _m.group(0)))
    for _m in _META_NEG_RE.finditer(_body_no_d):
        bad.append("镜%d 「详细描述」含元描述 / 否定式强调「%s」——违反「正向顺叙」范式："
                   "H3 无负向字段，这类句子会被当画面内容或被念进对白。只用肯定句按起→承→转→收"
                   "逐步叙述画面里实际出现/发生的事；背景动作逐类写正向，画外主体用肯定句"
                   "「<Subject N> 在画面外。」点位置 + `画外音说` + `At` 表达"
                   % (i, _m.group(0)))

    # 🔴 台词行 `</d>。` 后同一行不得再接动作（2026-11-28 用户定，《带问题来》镜2 实测）。
    # 句号是台词硬边界，后续动作必须另起 `At MM:SS.mmm, <Subject N> …` 行（状语后直接接主语）。
    for _l in _lines:
        if "<d>" not in _l:
            continue
        _m = _D_TAIL_ACTION_RE.search(_l)
        if _m:
            _tail = _l[_m.end():].strip()
            bad.append("镜%d 「详细描述」台词行 `</d>。` 后同一行还接着写动作「%s…」——"
                       "必须另起一行 `At MM:SS.mmm, <Subject N> ……` 并给新时刻"
                       % (i, _tail[:24]))

    # 🔴 动作链硬规则（2026-12-02）：三条以上逗号并列的静态状态不算动作拍。
    # 命中即在门禁拦截并指回「写在台词前的动作链」这一正确落点。
    for _idx, _l in enumerate(_lines):
        if "<d>" in _l or not PARADIGMS["详细描述"]["action_beat"].match(_l):
            continue
        _clauses = [c for c in re.split("[，,]", _l) if c.strip()]
        if len(_clauses) < 3:
            continue
        if len(_STATIC_STATE_RE.findall(_l)) < 2 or _CHAIN_MARK_RE.search(_l):
            continue
        _prev = _lines[_idx - 1].strip() if _idx else ""
        _where = "（紧跟台词行之后）" if "<d>" in _prev else ""
        bad.append("镜%d 「详细描述」动作拍「%s…」%s是几个静态状态的逗号并列，不是动作链——"
                   "必须按「先…再…最后收住」写成可拍出来的连续动作轨迹，写在台词行之前；"
                   "不许把瞳孔 / 嘴唇 / 手指 / 道具的定格状态并排写"
                   % (i, _l[:24], _where))

    # 🔴 同一主体描述被画外位置行隔断（2026-12-02 用户定）：
    # 没写 At 时间格式时，一个主体必须在连续的一段里描述完，不许拆成两段。
    # 镜4/镜5 旧写法（已实测会触发口型贴回画内人）：
    #   [Shot 1] …<Subject 1> 的脸和手同框…一片暖光。
    #   <Subject 2> 在画面外。
    #   <Subject 1> 瞳孔收缩，嘴唇抿成一条线…   ← 画外主体插进来后又回头写画内主体
    # 正确落点：把这段动作并进 [Shot 1] 建场句里一处写完；确实要在不同时刻写，就给动作拍
    # 单独带 `At MM:SS.mmm, <Subject N> …` 时间轴（时间格式允许同主体分拍）。
    _offscreen_pos_re = re.compile(r"^<Subject\s*(\d+)\s*>\s*在画面外。?$")
    _subj_token_re = re.compile(r"<Subject\s*(\d+)\s*>")
    _timed_line_re = re.compile(r"^(?:\[Shot\s*\d+\]\s*)?At\s+\d{2}:\d{2}\.\d{3},")
    for _idx, _l in enumerate(_lines):
        _om = _offscreen_pos_re.match(_l)
        if not _om:
            continue
        _off_n = int(_om.group(1))
        _before = set()
        for _p in _lines[:_idx]:
            if _timed_line_re.match(_p):
                continue
            _before.update(int(x) for x in _subj_token_re.findall(_p))
        _before.discard(_off_n)
        if not _before:
            continue
        _hit = None
        for _q in _lines[_idx + 1:]:
            if _timed_line_re.match(_q):
                continue
            _after = set(int(x) for x in _subj_token_re.findall(_q))
            _common = _before & _after
            if _common:
                _hit = (sorted(_common)[0], _q)
                break
        if _hit:
            bad.append("镜%d 「详细描述」画外位置行 `<Subject %d> 在画面外。` 把主体 <Subject %d> "
                       "的描述切断了——位置行后又回头写「%s…」。无 `At` 时间格式时一个主体必须"
                       "在一处连续写完：把动作并进 `[Shot 1]` 建场句；若确实要在另一时刻写，"
                       "给那一行加 `At MM:SS.mmm, <Subject N> …` 时间轴"
                       % (i, _off_n, _hit[0], _hit[1][:22]))

    # 🔴 时间状语后直接接主语（2026-12-02 用户定，范式硬规则，按汉语句式判定）：
    # `At MM:SS.mmm,` 是句首时间状语，其后必须是主语——人物主语 `<Subject N>`
    # 或叙述主语（画面 / 镜头 / 视线 / 画外等可作主语的名词）。
    # 状语与主语之间不得夹任何成分（连词 / 副词 / 语气词皆然）。
    # 这是句式结构判据，不是词表：新增任何连接词都自动违规，无须维护列表。
    for _l in ([] if _AD else _lines):
        _m = re.match(r"^At \d{2}:\d{2}\.\d{3},\s*(.*)$", _l)
        if not _m:
            continue
        _rest = _m.group(1).strip()
        if not _REST_SUBJECT_RE.match(_rest):
            bad.append("镜%d 「详细描述」时间状语 `At MM:SS.mmm,` 后没有直接接主语"
                       "（当前是「%s…」）——状语后须直接接人物主语 `<Subject N>`"
                       "或叙述主语（画面 / 镜头 / 视线 / 画外）；不得夹连词 / 副词等成分"
                       % (i, _rest[:20]))

    # 🔴 通用范式槽位④「台词拍」（2026-11-26 定，所有镜头通用）：
    # 一句台词一行、行首 `At MM:SS.mmm,`、一行只放一句。
    # 两句挤一行 / 台词不写时刻，H3 读不出谁在什么时候开口，切点制也就失效了。
    for _l in _lines:
        if "<d>" not in _l:
            continue
        if not re.match("^At \\d{2}:\\d{2}\\.\\d{3},", _l):
            bad.append("镜%d 「详细描述」台词行没有以 `At MM:SS.mmm,` 起头（%s…）——"
                       "违反通用范式槽位④「台词拍」：一句台词一行、行首写时刻，动作另起一行"
                       % (i, _l[:22]))
        _n_d = len(_D_TAG_RE.findall(_l))
        if _n_d > 1:
            bad.append("镜%d 「详细描述」一行里塞了 %d 句台词——违反通用范式原则①「一拍一行」："
                       "一个时间点只做一件事，一句台词一行，各自带自己的 `At`" % (i, _n_d))

    # 🔴 台词行 `<Subject N>` 后标点白名单（2026-11-28 用户定，短剧 / 多参考共用）：
    # 只落在含 <d> 的台词行引导句上，不碰 MV 里合法的并列顿号等非台词句。
    # 白名单之外一律拦：逗号 / 顿号 / 冒号 / 句号等都不许直接贴在主体标签后。
    for _l in _lines:
        if "<d>" not in _l:
            continue
        _lead = _l.split("<d>", 1)[0]
        for _m in _DETAIL_SUBJ.finditer(_lead):
            if _SUBJ_TAIL_WHITELIST.match(_lead[_m.end():]):
                continue
            _next = _lead[_m.end():].lstrip()[:1]
            bad.append("镜%d 台词行 `<Subject %s>` 后直接跟了标点「%s」——"
                       "白名单只允许 ` (Sx)` 别名或直接接正文（汉字 / 字母 / 数字），"
                       "逗号、顿号等任何标点都不许加；"
                       "改成「看着 <Subject %s>说：」，勿写「看着 <Subject %s>，说：」"
                       % (i, _m.group(1), _next, _m.group(1), _m.group(1)))

    # 🔴 详细描述整段按范式校验（2026-11-28 用户定）：
    # 风格句 → [Shot 1] 建场句 → 之后的每一拍只能落到「动作拍 / 台词拍」两种句式上。
    # 视线句、场景副词收尾拍、画外声音、镜头运镜句交给各自专项规则，不在这里重复拦。
    _shot_at = next((_k for _k, _l in enumerate(_lines) if _l.startswith("[Shot")), None)
    if _AD:
        _shot_at = None  # 音频驱动（MV/口播）走自己的时间轴写法，不套短剧「建场句 + 拍」范式
    if _shot_at is not None:
        # 🔴 建场句之后每一拍必须带 At 时刻（2026-12-02 用户定，范式硬规则）：
        # 用户口径「后面主要写按时间顺序，什么时间谁做什么事」——建场句之后的主体拍
        # 一律带 `At MM:SS.mmm,`，无 At 的裸主体动作行会被 H3 当成对建场句同一主体的
        # 追加静态描述（镜8 `<Subject 2> 眯起眼…` 实测：同一主体写了两次、口型贴回画内人）。
        # 唯一例外：`<Subject N> (Sx)? 在画面外。` 是位置声明，不是动作拍，单独放行。
        _beat_intro = re.compile(r"^At \d{2}:\d{2}\.\d{3},\s*" + _SUBJECT_CORE)
        _OFFSCREEN_POS_RE = re.compile(
            r"^<Subject\s*\d+\s*>(?:\s*\(S\d+\))?\s*在画面外。?$")
        # 🔴 画面描写归建场句（2026-12-02 用户定，通用范式）：
        # 建场句之后的每一拍只允许「什么时间、谁、做什么事」——主体动作拍 / 台词拍 /
        # 带 At 时刻的镜头切拍。以「画面 / 镜头 / 闪回 / 背景」等叙述主语起头、却没有 At 时刻的
        # 裸画面描写行（镜8「画面闪过半秒黑白：…」）一律拦：这属于建场句该写的画面内容，
        # 写在一拍之后 H3 会当成新指令另起一段，和前面的动作/台词脱节。
        _NARRATIVE_PATTERN = re.compile(
            r"^(?:画面|镜头|相机|摄像机|闪回|背景|光线|光影|色调|场景|音频|画面外)")
        for _l in _lines[_shot_at + 1:]:
            if not _l.strip():
                continue
            # 画外位置声明行（可带 (Sx) 别名）是唯一允许无 At 的行
            if _OFFSCREEN_POS_RE.match(_l):
                continue
            # 🔴 无 At 的裸主体动作行硬拦：建场句之后主体动作必须走时间轴
            if (re.match(r"^(?:画外\s*)?<Subject\s*\d+\s*>", _l)
                    and not re.match(r"^At \d{2}:\d{2}\.\d{3},", _l)):
                bad.append("镜%d 「详细描述」有一行不带时刻的裸主体动作「%s…」——"
                           "违反范式「建场句之后每拍都带 At」：这个主体若已在 `[Shot]` 建场句"
                           "描述过，就把动作并进建场句一处写完；若要在另一时刻做，写成 "
                           "`At MM:SS.mmm, <Subject N> …` 时间轴拍"
                           % (i, _l[:24]))
                continue
            if (_NARRATIVE_PATTERN.match(_l)
                    and not re.match(r"^At \d{2}:\d{2}\.\d{3},", _l)
                    and not _SHOT_CUT_RE.match(_l)):
                bad.append("镜%d 「详细描述」建场句之后有一行不带时刻的裸画面描写「%s…」——"
                           "违反范式「画面归建场、后面只写时间轴拍」：把它并进 `[Shot]` 建场句"
                           "一处写完；若确实要在另一时刻发生，就写成 `At MM:SS.mmm, 画面…`"
                           % (i, _l[:24]))
            if (PARADIGMS["详细描述"]["dialogue_beat"].match(_l)
                    or PARADIGMS["详细描述"]["dialogue_beat_en"].match(_l)
                    or PARADIGMS["详细描述"]["action_beat"].match(_l)
                    or _beat_intro.match(_l)
                    or _SHOT_CUT_RE.match(_l)):
                continue
            bad.append("镜%d 「详细描述」这一拍不符合范式「%s」——"
                       "每拍只能是「主体 + 做什么 + 对谁」的动作拍，或「At + 主体 (Sx) + 说：<d>」的台词拍；"
                       "当前这拍是「%s…」"
                       % (i, PARADIGMS["详细描述"]["formula"], _l[:24]))

    # 🔴 通用范式槽位①「取景」+ 原则③「能拍出来才算」（2026-11-26 定，所有镜头通用）：
    # 动作落在手 / 膝 / 脚上（递、接过、放进、攥、捧、手心、跪、磕头），
    # 景别却是近景 / 特写，而那一镜里没交代取景范围——这个部位就在框外，
    # 动作写多少遍都不会出现，跪着和站着也分不出来。
    # 2026-12-01：改为**按 [Shot N] 分段各自校验**（段内多镜每镜景别不同，不得拿 [Shot 1] 的景别管整段）。
    _HAND_ACT = ("递", "接过", "放进", "攥", "捧", "手心", "掌心", "跪", "磕头")
    _shot_blocks = []
    for _l in _lines:
        if _l.startswith("[Shot"):
            _shot_blocks.append([_l])
        elif _shot_blocks:
            _shot_blocks[-1].append(_l)
    for _blk in _shot_blocks:
        _shot_line = _blk[0]
        _blk_text = "\n".join(_blk)
        _hit_act = [w for w in _HAND_ACT if w in _blk_text]
        if not _hit_act:
            continue
        _sz = re.search("(?<!中)近景|特写", _shot_line)
        if _sz:
            # 特写本来就以手为主体（手心特写、手伸枕头底下）——只要写了「手」就算框住了。
            # 近景切在胸口，必须明写取景范围（带到 / 框在）才算把手脚收进画面，
            # 光在站位句里提一句「两只手撑在膝盖前面」不算，那只是站位、不是取景。
            _framed = bool(re.search("带到|框在", _shot_line)) or (
                _sz.group(0) == "特写" and "手" in _shot_line)
            if not _framed:
                bad.append("镜%d 「详细描述」景别是「%s」，正文里却有手 / 膝 / 脚上的动作（%s）——"
                           "违反通用范式槽位①「取景」：动作落在哪个部位，框就得带到那个部位。"
                           "改成中景，并在 [Shot 1] 里明写「画面从…带到膝盖、把两只手都框在画面里」"
                           % (i, _sz.group(0), "、".join(_hit_act)[:26]))

    # 🔴 画外音镜的画内人取景（2026-12-02 用户定，实测硬规则）：
    # 画外音台词会把口型贴回画面里那张清晰的脸。镜8「眼神特写 + 嘴完整入画」实测
    # 台词期 4fps 抽帧嘴反复张开；换声源参考图无效（成片 md5 完全相同）。
    # 唯一可靠解法：把画内取景收窄到「只取眼部、嘴和下巴出框」。
    # 门禁：本镜含 `画外音说` 且 [Shot] 是特写/近景、正文写了「脸 / 眼神 / 双眼」在画内，
    # 却没写「嘴…画框外 / 只取…眼 / 下巴…画外」这类收窄取景，就硬拦。
    if "画外音说" in "\n".join(_lines):
        _voiceover = True
        _kinds_vo = (ctx or {}).get("subject_kind") or {}
        for _blk in _shot_blocks:
            _shot_line = _blk[0]
            _blk_text = "\n".join(_blk)
            # 只在画内真有真人主体时才管：空镜（照片 / 道具 / 场景）里的「影像眼神」
            # 没有可被贴口型的真人脸，不适用本条；台词行里的画外声源不算画内主体。
            _blk_visual = "\n".join(x for x in _blk if "<d>" not in x)
            _blk_nums = {int(x) for x in re.findall(r"<Subject\s*(\d+)>", _blk_visual)}
            if not any(_kinds_vo.get(n) not in _NON_VOCAL_KINDS for n in _blk_nums):
                continue
            _face_hit = re.search("脸(?:和|与)?|眼神|双眼|正脸|面(?:部|孔)", _blk_text)
            if not _face_hit:
                continue
            _sz2 = re.search("近景|特写", _shot_line)
            if not _sz2:
                continue
            # 豁免：茶杯 / 茶托 / 手掌 / 披肩布料挡住口鼻下半张脸，或侧脸 — 实测实体遮挡不会贴口型（镜4/5/15/8）。
            _occluded = re.search(
                "茶杯|茶托|手(?:掌|指)?(?:挡|捂|遮)|侧脸|侧影"
                "|(?:披肩|织面|布料|衣领|纸|书|扇|花束)(?:竖起|挡|捂|遮|贴|举)"
                "|(?:遮住|挡住|捂住).{0,18}(?:口|鼻|嘴|下半张脸|下半脸)", _blk_text)
            _cropped = re.search("嘴(?:和|与)?下巴.*(?:画框外|框外|画外)|只取.{0,8}(?:眼|眉)|眼(?:部|睛).{0,10}(?:特写|大特写)", _blk_text)
            if not _cropped and not _occluded:
                bad.append("镜%d 「详细描述」是画外音镜（含 `画外音说`）且画内是「%s」写到了脸/眼神，"
                           "但没把嘴收出画框、也没有实体遮住口鼻——实测 H3 会把画外音口型贴回这张清晰的正脸，台词期嘴反复张开。"
                           "解法①：把 [Shot] 改成「眼部大特写，画面只取双眼与眉，嘴和下巴在画框外」；"
                           "解法②：让道具实体「竖起遮住口鼻与下半张脸」（披肩/织面/书/扇等），只露眉眼"
                           % (i, _sz2.group(0)))
            # 🔴🔴 遮挡物内容判据（2026-12-06 EP07 镜1 定）：画外音镜的遮挡物必须写「空白纸页」
            # 这类无内容物。若把纸页/书/扇描述成带影像（模糊旧影/合影/照片/人像），H3 会在上面画
            # 一张清晰正脸，画外音口型贴回去、嘴反复开合，还诱发台词烧字。
            _遮挡物带影像 = re.search(
                "(?:纸|纸页|书|扇|织面|布料).{0,24}(?:旧影|合影|照片|相片|人像|黑白影|图像)"
                "|(?:旧影|合影|照片|相片|人像|黑白旧影).{0,16}(?:纸|纸页|书|扇|上)", _blk_text)
            if _遮挡物带影像:
                bad.append("镜%d 「详细描述」是画外音镜，遮挡物被写成了带影像的内容（%s）——"
                           "H3 会在纸上画一张清晰正脸，画外音口型贴回那张脸、嘴反复开合，"
                           "还诱发台词烧字（EP07 镜1 根因）。改成只写遮挡作用："
                           "「一张竖起的空白纸页挡住口鼻与下半张脸」，不描述纸面内容、不写画面里有人脸照片。"
                           % (i, _遮挡物带影像.group(0)))

    # 🔴 通用范式槽位③「动作拍」+ 原则③「能拍出来才算」（2026-11-26 定，所有镜头通用）：
    #
    # 正面范式：动作拍 = 「<Subject N> + 动词 + 对象」，一拍一行、一拍一个动作；
    #           动词前的修饰只许写**方式 / 部位 / 方向**，**程度 / 情态一律不写**。
    #
    # 判据用**语法形态**，不用「踩过的词表」——所以没见过的「渐渐地」「恶狠狠地」「清清楚楚地」
    # 一样会被抓到，不会漏：
    #   ① 叠词作修饰：AA / ABB / AABB（死死、紧紧、空落落、结结实实、干干净净）
    #   ② 「得」字补语接程度词（捧得死紧、哭得厉害）
    #   ③ 程度副词 / 情态副词直接修饰（封闭类，语言学上可枚举，不是经验清单）
    _nd = re.sub("<d>[\\s\\S]*?</d>", "", body_text)   # 台词里的「很」不算，只查动作段
    _forms = []
    # ① 形容词叠词作修饰；数量反复（一截一截 / 一圈圈）与动词重叠（说说笑笑）放行
    for _m in _REDUP_AA.finditer(_nd):
        _c = _m.group(1)
        _prev = _nd[_m.start() - 1] if _m.start() > 0 else ""
        if _c in _VERB_CHARS or _c in _SIZE_CHARS or _prev == "一":
            continue
        _forms.append("叠词「%s」" % _nd[max(0, _m.start() - 2):_m.start() + 4].replace("\n", "/"))
    for _m in _REDUP_AABB.finditer(_nd):
        # 一X一X（一截一截 / 一颗一颗）是数量反复，V着V着（讲着讲着）是动作持续——都可见，放行
        if _m.group(1) == "一" or _m.group(1) in _VERB_CHARS:
            continue
        _forms.append("叠词「%s」" % _nd[_m.start():_m.end() + 2])
    for _m in _DEG_COMP.finditer(_nd):
        _forms.append("得字补语「%s」" % _nd[_m.start():_m.end() + 2])
    for _m in _DEG_ADV.finditer(_nd):
        _forms.append("程度副词「%s」" % _nd[max(0, _m.start() - 2):_m.end() + 2])
    for _w in _MODAL_ADV:
        _k = _nd.find(_w)
        if _k >= 0:
            _forms.append("情态副词「%s」" % _nd[max(0, _k - 2):_k + len(_w) + 2].replace("\n", "/"))
    if _forms:
        bad.append("镜%d 「详细描述」动作段出现程度 / 情态修饰 %s——违反通用范式槽位③「动作拍」："
                   "动作拍只写「主体 + 动词 + 对象」，修饰只许写方式 / 部位 / 方向。"
                   "判据是语法形态（叠词 / 得字补语 / 程度·情态副词），不是词表，"
                   "所以「结结实实」「渐渐地」「狠狠地」都拦。改法："
                   "「结结实实磕了三个头」→「俯下身、额头碰地、抬起来、再碰地」；"
                   "「捧得死紧」→「两只手合起来包住、手指收拢」；"
                   "「猛地掀开」→「眼皮掀开、眼白先露出来」"
                   % (i, "、".join(_forms[:4])))

    # 🔴 动作拍主体打头（2026-11-28 用户定，短剧 / 多参考共用）：
    # 先有主体，再写动作 / 对谁做什么；表情、语气等修饰语放在主体之后，不许前置到标签前。
    for _m in PARADIGMS["详细描述"]["modifier_before_subject"].finditer(_nd):
        bad.append("镜%d 「详细描述」把修饰语「%s」写在主体标签前——"
                   "每拍要主体打头：`<Subject N> + 动作 + 对谁`，修饰语放主体之后；"
                   "改成「<Subject 1> 手指点了点桌面，眉眼带笑的看着 <Subject 2>」"
                   % (i, _m.group(0).strip()))

    # 🔴 拟声词只进「整体音效」段：正文里的拟声词会被 H3 当台词念（第5集镜2「磨牙 / 吱呀」事故）。
    ono = _ONOMATOPOEIA_RE.findall(body_text)
    if ono:
        bad.append("镜%d 「详细描述」正文出现拟声词 %s——拟声 / 环境声只写进「整体音效」段，"
                   "正文里的声音词会被 H3 当成对白念出来"
                   % (i, "、".join(sorted(set(ono)))))

    # 🔴 表情 + 肢体语言：人物没有情绪表情 / 肢体动作 = 纸片人，短剧与多参考一律强制。
    # 此前只对 ref2va 生效，短剧分支完全不查（2026-11-25 用户指出）。
    if not _EXPR_RE.search(body_text):
        bad.append("镜%d 「详细描述」整段没有可拍的面部/视线动作（两眼看着某人的脸 / 盯着物件 / 转头…）——"
                   "书面状态词不算表情，必须写出脸上或眼睛在做什么；表情本身交给参考图" % i)
    if not _BODY_RE.search(body_text):
        bad.append("镜%d 「详细描述」整段没有肢体语言描写（伸手 / 拿电话 / 转身 / 扶…）——"
                   "人物会像纸片人定在原地，必须写出至少一个身体动作 / 姿态" % i)

    # 🔴 视线用词：落点是物件 / 手心 / 地面等非人物目标时，「两眼落在 X」会被 H3 理解偏，
    # 目光可能绑到画面里另一个人（第5集镜17 少年「两眼落在自己空空的手心上」却看向了娘）。
    # 落点为 <Subject N> 是规范写法、放行；落点非主体时改「两眼看着 / 盯着 X」。
    for m in _GAZE_FALL_RE.finditer(body_text):
        target = m.group(1)
        if "<Subject" not in target:
            bad.append("镜%d 「详细描述」视线写成「落在%s」——落点是物件 / 手心等非人物时"
                       "「落在」容易被 H3 理解偏、目光绑到画内别人；改「两眼看着 %s」或「盯着 %s」"
                       % (i, target, target, target))

    bad.extend(_check_anthropomorphic(i, body_text, "详细描述", ctx))
    bad.extend(_bad_gaze_to_nonvocal(i, body_text, ctx, "详细描述"))

    if ref2va:
        if not _EXPR_RE.search(body_text):
            bad.append("镜%d 「详细描述」整段没有一处面部表情（笑 / 眼神 / 神情 / 眉眼 / 嘴角…）——"
                       "人物会一脸空白地站着。要按本段歌词情绪写清脸上在发生什么，并给出双人之间的眼神或笑意互动" % i)
        _kinds = (ctx or {}).get("subject_kind") or {}
        n_char = sum(1 for k in _kinds.values() if k not in _NON_VOCAL_KINDS)
        if n_char >= 2 and not _GAZE_RE.search(body_text):
            bad.append("镜%d 「详细描述」%d 个人物同框，却没有任何眼神 / 表情互动——"
                       "要么各看各的像两个陌生人，要么全程严肃。双人段必须写出「对视 / 相视一笑 / 她抬眼看他」"
                       "这类互动（用户定：不同歌词、不同段落要有不同的表情与互动方式）" % (i, n_char))
    return bad


# 🔴 台词行引导语范式（2026-12-04 用户定）：`说：` 前只允许「说话人 + 说/画外音说」。
# 表演、状态、对谁说全部拆成独立动作拍，按「有什么 → 做了什么 → 最后什么样子」
# 的动作链写，防 H3 / TTS 把可朗读短语当台词念出来。这里是句式槽位校验，不是词表。
def _audit_speech_lead_paradigm(i, body, ctx):
    bad = []
    for line in _nonempty_lines(body):
        if "<d>" not in line:
            continue
        lead = line.split("<d>", 1)[0].strip()
        # 合法心声特例：画面外传来…声音 (Sx)： / 画外 <Subject N> (Sx) 的心声，嘴唇始终不动：
        if (_VOICE_HEART_RE.search(lead) or _VOICE_HEART_LZ_RE.search(lead)
                or "says in an off-screen voiceover" in lead):
            continue
        if (PARADIGMS["详细描述"]["dialogue_beat"].match(line)
                or PARADIGMS["详细描述"]["dialogue_beat_en"].match(line)):
            continue
        m = re.search(r"\(S\d+\)\s*(.*)$", lead)
        pre = (m.group(1) if m else lead).strip()
        bad.append("镜%d 「详细描述」台词行 `说：` 前写了引导语「%s」——"
                   "按动作链范式，台词行只允许 `At MM:SS.mmm, <Subject N> (Sx) 说：<d>…</d>。`"
                   "（画外写 `画外音说`）；表演 / 状态 / 对谁说全部拆成独立动作拍，"
                   "按「有什么 → 做了什么 → 最后什么样子」写。H3 会把 `说：` 前的可朗读短语念进 TTS"
                   % (i, pre[:24]))
    return bad


# ================================================================ 段⑤ 整体音效


def _audit_soundscape(i, body, ctx):
    """段⑤ 白名单：非空、落到具体声音、不夹台词、不带 (Sx)。"""
    if not body:
        return ["镜%d 「整体音效」段为空——白名单：必须写全片的环境声与物理声"
                "（如「室内极轻的机器低鸣，指尖在屏幕上轻点两下」）；没有就明确写「无」" % i]
    bad = []
    flat = " ".join(_nonempty_lines(body))
    if not any(w in flat for w in _SOUND_WHITELIST):
        bad.append("镜%d 「整体音效」没写出任何声音（%s…）——白名单要求这一段落到具体声音上"
                   "（声 / 响 / 鸣 / 嗡 / 滴答 / 摩擦…），不得只写动作" % (i, flat[:24]))
    if _D_TAG_RE.search(body):
        bad.append("镜%d 「整体音效」夹了台词 `<d>`——对白只写在详细描述，这一段只写环境声与物理声" % i)
    al = _ALIAS_REF.search(body)
    if al:
        bad.append("镜%d 「整体音效」出现 (S%s)——`(Sx)` 只在详细描述里主体开口处写，"
                   "这一段要指认人物就写 <Subject N>" % (i, al.group(1)))
    # 2026-12-14 收紧：系统生成音频（短剧）禁止拿「无声」元描述充当音效。
    # 官方 base-modes-en.txt §4.6：overall_soundscape 写明可听声，只有用户要全片静音才 N/A。
    # audio_driven（MV / 口播原音频复用）不套本条。
    if not (ctx or {}).get("audio_driven"):
        sil = _SOUND_SILENCE_RE.search(flat)
        if sil:
            bad.append("镜%d 「整体音效」出现无声元描述「%s」——那是在写「没有声音」，不是可听声；"
                       "要写安静就写安静时实际能听见的底噪（空调低鸣 / 纸页轻响…），"
                       "只有全片静音才写「无」（官方 §4.6）" % (i, sil.group(0)))
    return bad


# ================================================================ 段⑥ 非叙事音乐


def _audit_music(i, body, ctx):
    """段⑥ 白名单：非空；写「无」或命中音乐构件词。"""
    if not body:
        return ["镜%d 「非叙事音乐」段为空——白名单：有配乐就写乐器 / 节奏 / 力度，没有就明确写「无」" % i]
    bad = []
    flat = " ".join(_nonempty_lines(body))
    if not (_MUSIC_NONE.match(flat) or any(w in flat for w in _MUSIC_WHITELIST)):
        bad.append("镜%d 「非叙事音乐」没落到具体音乐特征（%s…）——白名单要求写乐器 / 节奏 / 力度"
                   "（旋律 / 电子 / 单音 / 铺底 / 鼓 / 渐弱…），或者直接写「无」" % (i, flat[:24]))
    if _D_TAG_RE.search(body):
        bad.append("镜%d 「非叙事音乐」夹了台词 `<d>`——唱词 / 对白只写在详细描述" % i)
    al = _ALIAS_REF.search(body)
    if al:
        bad.append("镜%d 「非叙事音乐」出现 (S%s)——`(Sx)` 只在详细描述里主体开口处写，"
                   "要指认就写 <Subject N>" % (i, al.group(1)))
    # 2026-12-14 收紧：系统生成音频（短剧）配乐须写清「编制 + 速度/动态」，或明确「无」。
    # 官方 base-modes-en.txt §4.7：聚焦 instrumentation / tempo / rhythm / dynamic，
    # 禁抽象情绪词、禁解释配乐情绪功能。印象式三字短语（低音一记/压住/铺底）一律拦。
    # audio_driven（MV / 口播原音频复用）不套本条。
    if not (ctx or {}).get("audio_driven") and not _MUSIC_NONE.match(flat.strip()):
        imp = _MUSIC_IMPRESSION_RE.search(flat)
        has_inst = any(w in flat for w in _MUSIC_INSTRUMENT_WORDS)
        has_motion = any(w in flat for w in _MUSIC_MOTION_WORDS)
        if imp:
            bad.append("镜%d 「非叙事音乐」出现印象式空话「%s」——那是在写情绪 / 效果，"
                       "不是配乐本身；官方 §4.7 禁抽象情绪词与解释配乐功能" % (i, imp.group(0)))
        if not has_inst:
            bad.append("镜%d 「非叙事音乐」没写清编制 / 乐器（钢琴 / 弦乐 / 单音 / 合成…）；"
                       "没有画外配乐就写「无」" % i)
        if not has_motion:
            bad.append("镜%d 「非叙事音乐」没写清速度或动态走向（缓慢 / 渐强 / 渐弱 / 收束…）；"
                       "没有画外配乐就写「无」" % i)
    return bad


# ================================================================ 跨段


def _audit_cross_section(i, secs, ctx):
    """延续分析须覆盖主体定义里每个主体；摘要 / 详细描述不得出现未定义主体。"""
    subs = (ctx or {}).get("subjects") or {}
    if not subs:
        return []
    bad = []
    defined = set(subs)
    ret = secs.get("延续分析") or ""

    subj_def = secs.get("主体定义") or ""
    has_audio_ref = any(_AUDIO_DEF_LINE.match(ln.strip()) for ln in subj_def.splitlines())
    if has_audio_ref:
        summary = secs.get("摘要") or ""
        audio_kind = "reference"
        for ln in ret.splitlines():
            m = _PRESERVED_AUDIO.match(ln.strip())
            if m:
                audio_kind = m.group(2)
                break
        if audio_kind == "fully_copy":
            need_label, wrong_label = "audio reuse", "audio reference"
        else:
            need_label, wrong_label = "audio reference", "audio reuse"
        task_tag = re.search(r"^\[([^\]]*)\]", summary.strip())
        tag_text = task_tag.group(1) if task_tag else ""
        if need_label not in tag_text:
            bad.append(
                "镜%d 「摘要」任务标签漏了 `%s`——主体定义有 <Audio> 音色参考（延续分析音频用途=%s），"
                "摘要标签必须写成 `[reference generation + %s]`。"
                % (i, need_label, audio_kind, need_label)
            )

    ret_nums = {int(m.group(1)) for m in _DETAIL_SUBJ.finditer(ret)}
    extra = sorted(ret_nums - defined)
    if extra:
        bad.append("镜%d 「延续分析」引用了未定义的主体 %s——主体必须在「主体定义」里先出现"
                   % (i, "、".join("<Subject %d>" % x for x in extra)))
    missing = sorted(defined - ret_nums)
    if missing:
        bad.append("镜%d 「延续分析」漏了主体 %s——主体定义里的每一个主体都要有一行延续分析"
                   % (i, "、".join("<Subject %d>" % x for x in missing)))

    for name in ("摘要", "详细描述"):
        used = {int(m.group(1)) for m in _DETAIL_SUBJ.finditer(secs.get(name) or "")}
        und = sorted(used - defined)
        if und:
            bad.append("镜%d 「%s」引用了未定义的主体 %s——先在「主体定义」里定义"
                       % (i, name, "、".join("<Subject %d>" % x for x in und)))

    # 🔴 言语意图 ↔ 台词落地一致性（跨段，短剧 / 多参考共用）：
    # 摘要写了「默念那句话 / 开口道 / 画外」等言语意图，详细描述就必须有对应台词，
    # 或明确标注「无声口型 / 不出声」。否则 H3 拿到意图却没文本，会自己编出胡言乱语
    # （2026-11-25 第5集镜7：摘要「默念那句话」、正文只有「嘴唇无声开合」，成片乱念）。
    summary = secs.get("摘要") or ""
    detail = secs.get("详细描述") or ""
    if _SPEECH_INTENT_RE.search(summary) and not (ctx or {}).get("audio_driven"):
        n_dialog = len(_D_TAG_RE.findall(detail))
        silent_marked = bool(re.search("(无声|不出声|不发出|没出声|双唇(?:始终)?(?:自然)?闭合|静音)", detail))
        if n_dialog == 0 and not silent_marked:
            bad.append("镜%d 摘要写了言语意图（默念 / 开口 / 画外…），详细描述却既没有 `<d>` 台词、"
                       "也没有「无声口型 / 不出声」标注——H3 会自己编出台词造成胡言乱语。"
                       "必须二选一：写出对应台词，或明确写「嘴唇无声开合、不出声」"
                       % i)
    # 🔴 心声必须走画外口径：摘要写了心声/默念/内心意图且有台词时，正文必须用下面三种之一：
    #   a) 「画面外传来…声音 (Sx)」——不挂主体；
    #   b) 早点铺实测版「At MM:SS.mmm, 画外 <Subject N> (Sx) 的心声，他嘴唇始终不动：<d>…」；
    #   c) 2026-11-26 定稿首选：画外主体 + 独立参考图槽
    #      「At MM:SS.mmm, <Subject N> (Sx) 画外音说：<d>…</d>。」（2026-12-02 统一口径），
    #      且该 <Subject N> 在详细描述里只出现在这一行（画面里没有他，他只是声源；图片另开一个 <Picture M> 槽）。
    def _offscreen_subject_voice(txt):
        for _m in re.finditer("At \\d{2}:\\d{2}\\.\\d{3},\\s*<Subject (\\d+)>\\s*\\(S\\d+\\)\\s*(?:画外音说|在画面外说|画外说)[：:]", txt):
            if len(re.findall("<Subject %s>" % _m.group(1), txt)) == 1:
                return True
        return False

    if re.search("心声|默念|内心", summary) and _D_TAG_RE.findall(detail):
        if not (_VOICE_HEART_RE.search(detail) or _VOICE_HEART_LZ_RE.search(detail)
                or _VOICEOVER_OFFICIAL_RE.search(detail) or _offscreen_subject_voice(detail)):
            bad.append("镜%d 摘要写了心声意图、正文也有台词，但没有用合法画外心声格式——"
                       "首选「At MM:SS.mmm, <Subject N> (Sx) 画外音说：<d>…</d>。」"
                       "（画外主体独立占一个图槽、画面里不出现它，2026-11-26 定稿）；"
                       "也可用「画面外传来…声音 (Sx)」不挂主体，或早点铺实测版"
                       "「At MM:SS.mmm, 画外 <Subject N> (Sx) 的心声，他嘴唇始终不动：<d>…」；"
                       "只写「紧闭着嘴默默的说」会被 H3 贴回嘴上念出来"
                       % i)

    # 🔴🔴 画外音声源必须绑定独立主体（2026-12-06 EP07 镜1 烧字根因，用户定）：
    # 旧判据 `_offscreen_subject_voice` 只在本镜摘要写了「心声/默念/内心」时才触发，
    # 旁白型画外音（摘要写「黑白旧影」「一只手翻合影」等场景描述）整条跳过——
    # 结果把画外音挂在画内出镜主体上（`<Subject 1> 画外音说` 且 <Subject 1> 还在画面里
    # 有眼睛/动作），H3 认定这张脸在说话，把台词烧成画面字幕（EP07 镜1「不是因为认错」）。
    # 硬规则：**任何** `画外音说` 台词挂的 Subject N，在详细描述的动作正文里必须一次都不出现
    # （即画面里没有他，他只是声源）；要画内人开口就改 `说：`，旁白就另开独立图槽的 Subject。
    # 统计口径：先剔掉全部 `画外音说` 台词行，再数剩余正文——同一主体说多句画外音仍只算声源。
    _VO_LINE_RE = re.compile(
        r"^At \d{2}:\d{2}\.\d{3},\s*<Subject\s*(\d+)\s*>\s*\(S\d+\)\s*"
        r"(?:画外音说|在画面外说|画外说)[：:].*$", re.M)
    _detail_wo_vo = _VO_LINE_RE.sub("", detail)
    for _m in _VO_LINE_RE.finditer(detail):
        _n = _m.group(1)
        _occ = len(re.findall(r"<Subject\s*%s\s*>" % _n, _detail_wo_vo))
        if _occ > 0:
            bad.append(
                "镜%d 画外音台词挂在 <Subject %s> 上，但这个主体在详细描述的动作正文里出现了 %d 次——"
                "说明它是**画内出镜主体**却在说画外音。H3 会把台词贴回这张脸、烧成画面字幕"
                "（EP07 镜1 根因）。二选一：① 让画内人开口→台词改 `说：`；"
                "② 旁白→另开一个独立 Subject（同一张参考图另占一个 <Picture> 槽），"
                "画内主体只做动作、声源主体只在摘要声明「在画面外」+ 台词行出现。"
                % (i, _n, _occ))

    # 🔴 画外主体位置只在摘要写一次（2026-12-02 用户定稿，白名单式跨段校验）：
    # 白名单只有一处合法位置声明——摘要站位句里的 `<Subject N> 在画面外。`
    # （摘要没有画面坐标时用它代替坐标，_audit_summary 已放行）。
    # 主体定义 / 延续分析 / 详细描述 / 整体音效 / 非叙事音乐里再写同一句，就是重复声明；
    # 镜8 实测：摘要写了、详细描述又写一遍时口型贴回画内人；删掉详细描述那行后才通过。
    # 合法句式白名单仅这两种（其余「画外音说」「画面外传来…声音」是台词格式，不是位置声明，不受此限）：
    #   `<Subject N> 在画面外。` / `<Subject N> (Sx) 在画面外。`
    # 位置声明必须以句号 / 空白 / 行尾收住；`…在画面外说：` 是台词引导句（旧格式兼容放行），
    # 不是位置声明，不得算重复。
    _POS_DECL_RE = re.compile(
        r"<Subject\s*(\d+)\s*>(?:\s*\(S\d+\))?\s*在画面外(?=[。．.\s]|$)")
    summary_off = {int(m.group(1)) for m in _POS_DECL_RE.finditer(summary)}
    for _sec_name in ("主体定义", "延续分析", "详细描述", "整体音效", "非叙事音乐"):
        _sec_txt = secs.get(_sec_name) or ""
        for _pm in _POS_DECL_RE.finditer(_sec_txt):
            _pn = int(_pm.group(1))
            if _pn in summary_off:
                bad.append("镜%d 「%s」重复写了画外位置声明「<Subject %d> 在画面外。」——"
                           "摘要已经声明过，位置只在摘要站位句写一次；"
                           "详细描述只写画内有什么、谁在做什么，不写谁在画外"
                           % (i, _sec_name, _pn))
            else:
                bad.append("镜%d 「%s」出现位置声明「<Subject %d> 在画面外。」，但摘要没有声明——"
                           "白名单只允许摘要站位句写主体位置（`<Subject N> 在画面外。`），"
                           "其他段一律不写"
                           % (i, _sec_name, _pn))

    # 🔴🔴 画外音同一人只绑一个主体（2026-12-11 用户定，硬）：同一个画外人说多句（或一行多句）
    # 画外音，只允许绑定一个 <Subject N>；不同人不同内容才各绑一个。判据：抽出详细描述里所有
    # `画外音说` 台词行挂的 Subject，经主体定义映射到 <Picture M>，再经 ctx["images"] 映射到真实
    # 参考图路径；两个不同 Subject 的画外音指向同一张图 = 同一个人被拆成多个主体 → 硬拦。
    # 无 images（旧脚本 / 非短剧）时退化为按 Picture 号判定，不影响画内多主体（画内人另有判据）。
    images = (ctx or {}).get("images") or []
    subj_pic = {int(m.group(1)): int(m.group(2))
                for m in re.finditer(r"<Subject\s*(\d+)\s*>\s*是\s*<Picture\s*(\d+)\s*>", secs.get("主体定义") or "")}
    detail = secs.get("详细描述") or ""
    vo_subj = {}
    for m in re.finditer(r"^At \d{2}:\d{2}\.\d{3},\s*<Subject\s*(\d+)\s*>\s*\(S\d+\)\s*"
                         r"(?:画外音说|在画面外说|画外说)[：:]", detail, re.M):
        vo_subj.setdefault(int(m.group(1)), 0)
        vo_subj[int(m.group(1))] += 1
    if len(vo_subj) >= 2:
        # Subject -> 真实图路径（缺 images 时用 Picture 号占位）
        def _img_key(n):
            pic = subj_pic.get(n)
            if pic is not None and 0 < pic <= len(images):
                return str(images[pic - 1])
            return ("pic", pic)
        buckets = {}
        for n in vo_subj:
            buckets.setdefault(_img_key(n), []).append(n)
        for key, ns in buckets.items():
            if len(ns) >= 2:
                bad.append(
                    "镜%d 画外音用了多个主体 %s 说同一个人的台词（同一张参考图 %s）——"
                    "同一个人说多句画外音只绑一个主体：合并成一个 <Subject N>，多句用不同 At 时间点、"
                    "同一主体逐句写 `<Subject N> (Sx) 画外音说：<d>…</d>`；不同人不同内容才各绑一个主体"
                    % (i, "、".join("<Subject %d>" % x for x in sorted(ns)),
                       key if isinstance(key, str) else "Picture %s" % key[1]))
    return bad


# 🔴 姿态 / 位置单向递进（2026-11-30 用户定）：同一主体在一镜内的位置锚点必须前后一致，
# 换锚点必须写移动词；建场句「坐在场景画面中央」与台词行「在沙发前站定」互相打架即属此类。
_STATE_ANCHORS = ("画面中央", "画面左侧", "画面右侧", "沙发前", "窗边", "茶几旁")
_STATE_MOVE_RE = re.compile("起身|站起|站起来|坐下|转身|走到|扑向|侧身|抬手|走过去|移步|避开")
_STATE_CONTAIN_RE = re.compile(r"(?:坐在|站在)\s*<Subject (\d+)>\s*的画面(中央|左侧|右侧)")
_STATE_BAD_SPLIT_RE = re.compile(
    r"(?:坐在|站在)画面(?:中央|左侧|右侧)[^，。\n]{0,8}[，,]\s*<Subject \d+>\s*作为.{0,16}(?:身后铺开|在身后)")
_STATE_DIALOGUE_LEAD_RE = re.compile(
    r"^At \d{2}:\d{2}\.\d{3},\s*<Subject \d+>\s*(?:\(S\d+\)\s*)?(.+?)说[：:]")
_STATE_POSE_RE = re.compile("站定|站在|坐在|坐着|坐下|站着|蹲下|跪下")


def _audit_state_consistency(i, body, ctx):
    """姿态 / 位置单向递进：建场包含关系 + 姿态链有承接 + 台词行不重复锚点。"""
    bad = []
    txt = _strip_d_tags(body)
    lines = [x.strip() for x in txt.split("\n") if x.strip()]

    # ① 建场包含关系：人物写在场景里，不拆成「坐在画面中央，<Subject 2> 作为客厅在身后铺开」
    for m in _STATE_BAD_SPLIT_RE.finditer(txt):
        n = re.search(r"<Subject (\d+)>", m.group(0))
        bad.append("镜%d 建场句把人物和场景拆成两套位置（%s…）——建场句须用包含关系："
                   "<Subject 1> 坐在 <Subject %s> 的画面中央（场景是容器、人物在其中）；"
                   "把人物与场景写成两套位置不合规：「坐在画面中央，<Subject %s> 作为场景在身后铺开」"
                   % (i, " ".join(m.group(0).split()),
                      n.group(1) if n else "1", n.group(1) if n else "2"))

    # ② 同一拍里同一主体挂了两个不同的画面锚点
    for line in lines:
        for m in re.finditer(r"<Subject (\d+)>((?:(?!<Subject \d+>)[^。\n]){0,90})", line):
            n = int(m.group(1))
            got = {a for a in _STATE_ANCHORS if a in m.group(2)}
            if len(got) > 1:
                bad.append("镜%d <Subject %d> 在同一拍里挂了互相冲突的位置锚点「%s」——"
                           "同一镜内位置必须单向递进，换位置写移动词，或删掉多余的锚点"
                           % (i, n, "、".join(sorted(got))))

    # ③ 台词引导句只写发话时的表情 / 语气，不重复建场已定的位置 / 姿态
    for line in lines:
        m = _STATE_DIALOGUE_LEAD_RE.match(line)
        if m is None:
            continue
        lead = m.group(1)
        hit = [a for a in _STATE_ANCHORS if a in lead]
        hit.extend(p.group(0) for p in _STATE_POSE_RE.finditer(lead))
        if hit:
            bad.append("镜%d 台词行的引导句里写了位置 / 姿态锚点「%s」——"
                       "建场句与动作拍已经把位置和姿态写死了，台词引导句只写表情 / 语气，"
                       "不重复「在沙发前站定」这类收尾拍；先写起身动作再开口，勿在台词行里换锚点"
                       % (i, "、".join(dict.fromkeys(hit))))

    # ④ 坐 → 站必须有显式承接动作（2026-12-05 修正：按主体追踪）
    # 旧实现是全文检测——同镜里「林母坐在办公椅」+「书禾站在桌前」这种正常对话场景会被误判成
    # 同一主体姿态冲突。姿态链只对**同一主体**成立：把文本按 <Subject N> 切段，逐主体检查。
    _segs = {}
    for mm in re.finditer(r"<Subject (\d+)>((?:(?!<Subject \d+>)[^。\n]){0,200})", txt):
        _segs.setdefault(int(mm.group(1)), []).append(mm.group(2))
    for _n, _parts in _segs.items():
        _blob = " ".join(_parts)
        if re.search("坐在|坐着", _blob) and re.search("站定|站在", _blob) \
                and not _STATE_MOVE_RE.search(_blob):
            bad.append("镜%d <Subject %d> 先写「坐」后写「站定 / 站在」，中间没有起身 / 站起 / 转身等"
                       "承接动作——同一主体姿态链必须单向递进，前后自相矛盾" % (i, _n))
    return bad


# 🔴 对话指向铁律（2026-12-04 用户定，**仅对话式**）：画内台词的说话人，开口时两眼必须落在
# 受话人（另一主体）脸上；只写 `说：` 不写落点，H3 会让说话人看镜头 / 看桌面 / 各说各的。
#
# 🔴 范式分类（2026-12-13 用户定）：同一条铁律要按片型分开套。用户原话——
#    「那个说话人必须看着对方的脸，那是因为我们是两个人在对话的这种情况。
#      但今天这种属于主播直播的情况，双人主播应该面向观众、面向镜头。
#      就是分成不同的类型吧：对话式的、直播式的、或者讲解式的。」
#   于是把「受话人在哪」抽成范式维度，三型各自一套判据：
#
#   | pattern     | 中文       | 受话人       | 视线落点                              | 典型片型             |
#   |-------------|------------|--------------|---------------------------------------|----------------------|
#   | `dialogue`  | 对话式     | 画内对方     | 必须落在对方脸上（缺即拦）            | 短剧对手戏（默认）   |
#   | `anchor`    | 直播式     | 镜头外观众   | 主体朝镜头（缺即拦）；**允许**穿插    | 双人主播 / 双人直播  |
#   |             |            |              | 瞥一眼对方、两人互动，那不算违规      |                      |
#   | `narration` | 讲解式     | 镜头外观众   | 主体朝镜头；允许看物件/看听众         | 单人讲解 / 教学      |
#
# 🔴 直播式的边界（2026-12-13 用户二次澄清，别做过头）：
#    「直播室的这种，可以看上对方在动作链设计里面啊，就是在说话的过程中双方对视一下呀，
#      或者互动这些都没问题的。但是就是面向观众，但是你在这个过程中可以转过去看一下对方，
#      看一下两个人之间的互动，这些都可以。」
#    → 要的是「主朝向观众、穿插互动」，不是「全程钉死在镜头上」。门禁只强制朝向镜头，
#      对视/互动交给动作链自由设计，不拦。
#
# 默认 `dialogue`，不传等于旧行为，历史脚本零影响。
_PATTERN_ALIAS = {
    "dialogue": "dialogue", "对话": "dialogue", "对话式": "dialogue", "对手戏": "dialogue",
    "anchor": "anchor", "直播": "anchor", "直播式": "anchor", "主播": "anchor", "双主播": "anchor",
    "narration": "narration", "讲解": "narration", "讲解式": "narration", "口播": "narration",
}
PATTERN_LABEL = {"dialogue": "对话式", "anchor": "直播式", "narration": "讲解式"}
# 直播式 / 讲解式必须写出的朝向镜头说法（身体朝向，不是头部动作）
_TO_CAMERA_RE = re.compile(
    r"(?:面向|朝向|看向|正对|对着)\s*(?:镜头|观众|画面外观众)"
    r"|(?:镜头前方|观众方向|镜头方向)")

_DIALOGUE_IN_RE = re.compile(
    r"^At \d{2}:\d{2}\.\d{3},\s*<Subject\s*(\d+)\s*>\s*\(S\d+\)\s*说[：:]")
_DIALOGUE_VO_RE = re.compile(
    r"^At \d{2}:\d{2}\.\d{3},\s*<Subject\s*(\d+)\s*>\s*\(S\d+\)\s*(?:画外音说|在画面外说|画外说)[：:]")
# 视线落点：说话人看向 / 看着 / 两眼落在 / 目光落在 / 盯着 / 转向 <Subject M>
_GAZE_TARGET_RE = re.compile(
    r"(?:两眼|目光|视线|眼神)?\s*(?:看向|看着|注视|盯着|转向|落在)\s*<Subject\s*(\d+)\s*>")


def norm_pattern(p):
    """范式归一化；未知值按默认 dialogue（fail-safe：旧脚本行为不变）。"""
    return _PATTERN_ALIAS.get(str(p or "").strip().lower(), "dialogue")


def _audit_dialogue_addressing(i, body, ctx):
    """画内台词「受话人落点」核验——**按范式分流**（2026-12-13 范式分类）。

    - `dialogue` 对话式：说话人开口时两眼必须落在另一主体脸上（2026-12-04 铁律）。
    - `anchor` 直播式：必须写出「面向镜头 / 视线朝向镜头前方」；且**视线落在对方主体之外**
      （双人主播互相对视＝说给搭档听，不是介绍给观众，属明确错误）。
    - `narration` 讲解式：必须写出朝向镜头；允许视线落到画面物件（本正则只认 <Subject N>，
      看物件天然不命中，故不额外拦）。
    - 画外音说 / 画外说：无受话人，三型一律豁免。
    - 全镜只有画外音、无画内台词：豁免（旁白收束镜）。
    - ref2va 分支（MV / 口播原音频驱动）：无对手戏概念，直接豁免。
    """
    bad = []
    if (ctx or {}).get("ref2va"):
        return bad
    pat = norm_pattern((ctx or {}).get("pattern"))
    label = PATTERN_LABEL[pat]
    lines = [ln.strip() for ln in (body or "").splitlines() if ln.strip()]
    in_speakers = set()
    for ln in lines:
        m = _DIALOGUE_IN_RE.match(ln)
        if m:
            in_speakers.add(int(m.group(1)))
    if not in_speakers:
        return bad  # 无画内台词（纯画外音 / 静场）
    gaze_targets = {int(m.group(1)) for m in _GAZE_TARGET_RE.finditer(body or "")}

    if pat == "dialogue":
        for n in sorted(in_speakers):
            others = {t for t in gaze_targets if t != n}
            if not others:
                bad.append("镜%d 画内台词由 <Subject %d> 说出，但本镜没有任何「<Subject %d> 看向/看着/两眼落在 "
                           "<Subject M>（M≠%d）」的视线落点——成片会看着镜头/桌面/别处自说自话。"
                           "在台词前的动作拍补一句：`At MM:SS.mmm, <Subject %d> 转头看着 <Subject M>。`，"
                           "M 填该句真正的受话人。"
                           "（若本镜其实是双人主播 / 讲解片型，请在 build_workflow 传 pattern='anchor' 或 "
                           "'narration'，照旁白式写单向注视。）" % (i, n, n, n, n))
        return bad

    # ---- 直播式 / 讲解式：受话人是镜头外的观众 ----
    if not _TO_CAMERA_RE.search(body or ""):
        bad.append("镜%d 是%s（受话人是镜头外的观众），但详细描述里没有写朝向镜头——"
                   "必须补一句身体朝向：「两人身体朝向镜头，两人的视线都朝向镜头前方」"
                   "（朝向只写身体朝向，点头与眼神细节省去）。%s"
                   % (i, label,
                      "双人主播尤其危险：不写这句，H3 会让两人全程互相对视、变成说给搭档听。" if pat == "anchor" else ""))
    # 直播式**允许**中途看向对方（用户 2026-12-13 原话：「在说话的过程中双方对视一下、
    # 或者互动这些都没问题，但是要面向观众；你在这个过程中可以转过去看一下对方，
    # 看一下两个人之间的互动，这些都可以」）。所以这里不拦对视，只提示一句写法边界：
    # 对视/互动是**穿插**，主体朝向仍是镜头；若整镜只写对视、没有朝向镜头，上面那条已经拦住了。
    return bad



# 🔴 指代锚定铁律（2026-12-05 用户定）：台词里「派人去请一个不在场的人」的代词，
# 必须在观众当下有锚点（身份名词或画面物件）；否则观众听不懂在说谁。
# 只拦这一类高危句式，不误伤「联系他」「不是他姐姐」「叫她陆太太」等正常指代。
_SEND_FOR_PRONOUN_RE = re.compile(
    r"(?:请|去请|找|去找|派人请|派人去请)\s*(?:他|她|那位|那个人|这人|那人)\s*(?:回来|过来|过来一下|回来一下|来|去)?(?=[。！？，\s]|$)"
)
_PRONOUN_ANCHOR_RE = re.compile(
    r"(?:师傅|主厨|厨师|经理|医生|老师|老板|董事长|总裁|辞职信|照片|合影|纸条|文件|简历|名片|陆太太|孟兰|书禾|青野|景辞)"
)
_D_TAG_RE = re.compile(r"<d>\[Chinese\](.*?)</d>")


def _audit_pronoun_anchor(i, body, ctx):
    """指代锚定：派人请不在场者的裸代词指令，本镜无身份锚点即拦（2026-12-05）。

    - 只拦「请/找/派人请 + 他/她/那位 + 趋向动词」这类高危句式。
    - 台词本身含身份名词（郑师傅/主厨）或画面描述含锚点物（辞职信/照片）→ 放行。
    - 「联系他」「叫她陆太太」「让他去请厨师」等非请回指令不拦。
    """
    bad = []
    if (ctx or {}).get("ref2va"):
        return bad
    body = body or ""
    spoken = " ".join(_D_TAG_RE.findall(body))  # 本镜台词文本
    anchors = bool(_PRONOUN_ANCHOR_RE.search(body))  # 台词 + 画面描述整体找锚点
    for ln in body.splitlines():
        m = _DIALOGUE_IN_RE.match(ln.strip()) or _DIALOGUE_VO_RE.match(ln.strip())
        if not m:
            continue
        for t in _D_TAG_RE.findall(ln):
            if _SEND_FOR_PRONOUN_RE.search(t) and not anchors:
                bad.append("镜%d 台词「%s」用「请/找 + 代词(他/她/那位)」派人去请一个不在场的人，"
                           "但本镜台词与画面都没有身份锚点——观众听不懂「他」是谁。"
                           "把代词换成身份名词（如「请郑师傅回来」），或在画面描述里给一个可辨认的锚点物"
                           "（桌上摊开的辞职信/照片入画，并写「无可辨认的字」）。" % (i, t[:32]))
    return bad


def _audit_object_interaction(i, body, ctx):
    """范式一（2026-12-05）：物体交互必须完整——取起一个实体物后必须有落点动作，物体不得悬浮。

    镜6 成片「照片悬浮空中」根因：提示词只写「递出一沓照片」，没写递到哪、放到哪。
    这里对每条动作拍检查：出现取物动词 + 物体，却在同一拍/后续拍里找不到落物动词 + 承托面，就拦。
    """
    bad = []
    lines = _nonempty_lines(body)
    all_text = " ".join(lines)
    has_take = bool(_TAKE_OBJ_RE.search(all_text))
    if not has_take:
        return bad
    # 全段只要有任一落物动词 + 承托面即认为动作链闭合（无需同一拍，允许后续拍完成）
    if _PLACE_OBJ_RE.search(all_text):
        return bad
    bad.append("镜%d 「详细描述」写了取用实体物（递出/拿出/抢过/抽出 照片/纸/笔/信…），"
               "却没有落点动作——物体会悬浮在半空（第6集镜6 照片悬浮根因）。"
               "必须补完整动作链：从哪取出 → 递到谁面前 → 放到具体承托面上（桌面/桌上/纸上），"
               "并写明承托面是场景图里已有的哪个物件。"
               % i)
    return bad


def _audit_detail_appearance(i, body, ctx):
    """铁律 17 配套：详细描述里不复述参考图外观，只写 <Subject N> 与动作。

    主体定义 / 延续分析已经禁写颜色款式；这里把同一条规则延伸到详细描述。
    台词 <d>…</d> 里人物说的话不算画面描述，先挖掉再查。
    """
    bad = []
    for ln in _nonempty_lines(body):
        probe = _DIALOG_RE.sub("", ln)
        for m in _APPEARANCE_DESC_RE.finditer(probe):
            bad.append("镜%d 「详细描述」复述了参考图外观「%s」——外观（颜色/款式/材质/发型/眼镜）"
                       "由参考图决定，文字复述一次就等于再下一遍指令，会覆盖参考图造成换色与漂移。"
                       "改法：只写 `<Subject N>` 标签 + 可拍动作，颜色款式一个字都不写（"
                       "按 01 册「详细描述里不复述外观」/ 04 册铁律 17）。"
                       % (i, m.group(0)))
            break
    return bad


def _audit_static_adjective(i, body, ctx):
    """范式四（2026-12-05）：不得书面状态形容词，必须写成可拍的动词动作。

    镜17/19「神色不动」根因：H3 是「可观测因果链」，状态词画不出来，只会生成僵住的脸。
    判据：出现「神色/神情/面色/眉眼… + 不动/平静/沉静…」或成语式整词就拦。

    2026-12-05 补洞：此前只扫 `At 00:xx` 开头的动作拍行，**场景描述段（At 之前的构图/站位句）
    整段漏检**——EP06 镜14「神情平静」就写在那一段，门禁报绿但画面确实僵。
    现在改为扫整段「详细描述」（台词 `<d>…</d>` 内容挖掉后再查，人物说「我很平静」是合法台词）。
    """
    bad = []
    for ln in _nonempty_lines(body):
        probe = _DIALOG_RE.sub("", ln)          # 台词里的人话不算画面描述
        if not probe.strip():
            continue
        for m in _STATIC_ADJ_RE.finditer(probe):
            # 状态形容词本身就是缺陷：H3 画不出「神色不动」，即便同拍另有动词也一样。
            # 不得用「同拍有动词就放行」——那会让镜17「神色不动、手指攥紧」蒙混过关。
            bad.append("镜%d 「详细描述」里用了书面状态词「%s」——"
                       "这类状态描述模型识别不了，只会生成僵住的脸（第6集镜17/19「神色不动」根因）。"
                       "改法（按优先级）：① 直接删掉不写，只留动作——表情交给参考图与场景自然呈现；"
                       "② 若确实要交代，用大白话说人话，如「脸上一点表情都没有」；"
                       "③ 或换成可拍动词动作：「收回视线、垂下眼、手指按住桌面」。"
                       "书面状态词一律不收，其余放行。"
                       % (i, m.group(0)))
            break
    return bad


# 🔴 范式十四：人话动作链（2026-12-06 用户定，镜4「攥着电话」/镜11「看也不看那封辞职信」/
# 镜20「两眼落在 <Subject 2> 脸上」根因）。详细描述只写「主体 + 可拍动词 + 对象/方位」的人话动作链。
# 三类拦法：① 书面视线落点；② 否定式状态描写（不是动作）；③ 部位状态堆叠/书面副词。
# 台词先挖掉——人物在 `<d>` 里说什么不受此约束。
_PLAIN_SIGHT_RE = re.compile(
    r"(?:两眼|双眼|眼睛|目光|视线)(?:落在|落到|停在|停住|移向|扫过)")
_NEG_STATE_RE = re.compile(
    r"(?:看也不看|看也没看|看都不看|理也不理|话也不说|一声不吭|头也不回)")
_PLAIN_BANNED_RE = re.compile(
    r"(?:攥|握|捏)(?:着)?(?:电话|手机|听筒)"
    r"|(?:嘴角|嘴唇|眉眼|眉头|下巴|下颌|肩膀|胸口|脸)"
    r"(?:紧抿|微皱|紧锁|拧紧|收紧|绷着|绷紧|绷起|扬起|往下压|向前收拢|起伏|微收|微抬|低垂|带着火|带着试探|发青|发红)"
    r"|(?:扬声|垂首|敛容|正色|颔首|抬眸|垂眸|眸光|眼下发青|眼睛发红|指尖细微颤动|手指僵在"
    r"|目光(?:抬起|移开|落在)|垂下眼|垂下眼|盯着不放)")


# 🔴 画内文字的否定式描述（2026-12-06 EP07 镜1 根因）：H3 没有负向字段，
# 写「纸页上是模糊旧影、没有任何可辨认的字」反而让纸页上长出对白字幕
# （成片烧进「不是因为认错」）。场景内自然文字允许，但只许正向写实际可见的内容；
# 「没有字 / 字迹模糊 / 看不清字」这类否定式一律不写。
_TEXT_NEG_RE = re.compile(
    r"(?:没有|看不到|看不见|无)(?:任何)?(?:可辨认|清晰|可读|清楚)?(?:的)?(?:字|文字|字幕|字迹)"
    r"|(?:字|文字|字幕|字迹)(?:模糊|看不清|不可辨认|无法辨认|不清楚)"
)


def _audit_plain_speech(i, body, ctx):
    """人话动作链（2026-12-06）：详细描述禁书面视线、否定状态、部位状态堆叠。

    用户原话判据：动作链是「做什么」，不是「状态描述 / 记事文」。
    人物眼睛已经看着 A，就不得再写「看也不看 B」——那是状态句，不是动作。
    """
    bad = []
    rules = (
        (_PLAIN_SIGHT_RE, "书面视线落点",
         "改成大白话「两眼看着<人物>的脸」「低头看着纸」；「落在」不是人说话。"),
        (_NEG_STATE_RE, "否定式状态描写",
         "直接删掉——人物已经看着对方，不必再交代没看另一样东西；那不是动作。"),
        (_PLAIN_BANNED_RE, "书面动作或部位状态",
         "改成大白话可拍动作（拿着电话 / 低下头 / 手指按住桌面），或直接删掉。"),
        (_TEXT_NEG_RE, "画内文字的否定式描述",
         "直接删掉——H3 没有负向字段，写「没有字」反而会生成字；场景内自然文字只写正向可见内容。"),
    )
    for ln in _nonempty_lines(body):
        probe = _DIALOG_RE.sub("", ln)
        if not probe.strip():
            continue
        for pat, label, fix in rules:
            m = pat.search(probe)
            if m:
                bad.append("镜%d 「详细描述」里的%s「%s」不是人话动作链——"
                           "%s" % (i, label, m.group(0), fix))
    return bad


# 🔴 简洁优先·返修换写法（2026-12-13 用户定，铁律）：
# 提示词是画面指令，不是问题补丁清单。返修一律「对原有提示词换一种方式描述」，
# 不许往原句后叠加重复的定位 / 限定句去堵漏——重复指令会让模型放大人物、压错家具。
# 判据只收可客观判定的一种：同一主体的完整站位句在详细描述里出现 ≥2 次。
_CONCISE_STATION_RE = re.compile(
    r"(<Subject (\d+)>) 站在(?: <Subject \d+> 的)?画面"
    r"(?:正中|中央|左侧|右侧|左|右)[^。；]{0,24}?"
    r"(?:地面上|地毯上|台面上|座位上|舞台上|舞台下方|前方|后方)")


def _audit_concise_rewrite(i, body, ctx):
    """简洁优先·返修换写法（2026-12-13）：同一主体的完整站位句只写一次。

    用户口径：返修是「对原有提示词换一种方式描述」，不是往原句后堆补丁。
    最典型的补丁式堆砌＝建场句已给主体定位，时间轴拍又完整复述一遍
    「<Subject M> 站在 <Subject N> 的画面…的地面上」——重复定位指令会让模型
    把人物放大、压到错误的前景家具上（EP13 镜14/15 比例失调类根因）。
    判据：挖掉台词后，同一 Subject 的完整站位句出现 ≥2 次即拦。
    """
    if (ctx or {}).get("audio_driven"):
        return []
    probe = _DIALOG_RE.sub("", body)
    hits = {}
    for m in _CONCISE_STATION_RE.finditer(probe):
        hits.setdefault(m.group(2), []).append(m.group(0))
    bad = []
    for n, found in sorted(hits.items(), key=lambda kv: int(kv[0])):
        if len(found) >= 2:
            bad.append(
                "镜%d 「<Subject %s>」的完整站位句写了 %d 次——"
                "简洁优先：站位在建场句写一次即可，返修要「换一种方式描述」，"
                "不许在时间轴拍重复复述定位去堵漏；重复定位指令会让模型放大人物、压到前景家具上。"
                % (i, n, len(found)))
    return bad


def _audit_scene_furniture_anchor(i, body, ctx):
    if (ctx or {}).get("audio_driven"):
        return []  # 音频驱动的场景是实拍参考图，家具由场景图本身带入，不需要文字登记清单
    """范式三（2026-12-05）：场景家具必须按场景图写，不得臆造场景图没有的家具。

    两道判据：
      ① 若本镜提供 `scene_elements`（场景图里实际存在的家具清单，由分镜作者看图登记），
         提示词里出现的家具名词必须都在该清单内——写了场景图没有的家具即拦（硬门禁）。
      ② 未提供清单时，退化为「场景图来源提示」：凡提到家具，须带场景图来源/方位锚点，
         否则提示一次（软提醒，因为无法核对清单）。
    镜9/19/22 根因：只写「桌后/桌面」，没锚定场景图里画面左侧那张大班台，H3 另造了桌。
    """
    bad = []
    # 台词内容只是对白真值，不是画面站位/家具描述——与静态词、程度副词审计同一口径，
    # 先把 <d>…</d> 挖掉再判（EP07 镜9 台词「你就在旁边」被误判为含糊站位根因）。
    text = " ".join(_nonempty_lines(_strip_d_tags(body)))
    # ③ 含糊站位（2026-12-05 补，镜19/21/22 根因）：与是否提到家具无关，先查。
    #    「站在一旁 / 在一边」没落到场景图锚点上，H3 只能自由发挥——最典型的结果
    #    就是给人物身前凭空补一张办公桌。要求同小句内出现绝对方位。
    for clause in re.split(r"[。；]", text):
        for m in _VAGUE_POS_RE.finditer(clause):
            if _ZONE_ABS_RE.search(clause):
                continue
            bad.append("镜%d 「详细描述」用了含糊站位「%s」——它没落到场景图任何锚点上，"
                       "H3 会自由发挥，最常见的就是给人物身前凭空补一张桌子"
                       "（第6集镜19/21/22「站在一旁」根因）。改成落到场景图锚点的写法："
                       "如「站在画面左侧大班台前」「站在画面右侧沙发旁」。"
                       % (i, m.group(0)))
            break
    found = {m.group(0) for m in _FURNITURE_RE.finditer(text)}
    if not found:
        return bad
    anchor = (ctx or {}).get("summary_text", "") + " " + text
    elements = (ctx or {}).get("scene_elements")
    if isinstance(elements, (list, tuple, set)):
        # 归一化：家具别名归到标准名
        aliases = {"办公桌": "桌", "大班台": "桌", "前台桌": "桌", "餐桌": "桌", "圆桌": "桌",
                   "桌子": "桌", "办公椅": "椅", "转椅": "椅", "椅子": "椅", "茶几": "茶几",
                   "矮几": "茶几", "书架": "柜", "书柜": "柜", "落地窗": "窗", "窗": "窗",
                   "台灯": "台灯", "落地灯": "台灯", "吊灯": "台灯"}
        norm = set()
        for e in elements:
            e = str(e).strip()
            norm.add(aliases.get(e, e))
        extra = sorted(f for f in found if aliases.get(f, f) not in norm)
        if extra:
            bad.append("镜%d 「详细描述」提到家具 %s，但本镜场景图元素清单里没有——"
                       "H3 会凭空造出场景图没有的家具（第6集镜9/19/22 办公桌根因）。"
                       "按场景图写：只用场景图里实际存在的家具；该镜场景图元素为 %s。"
                       % (i, "、".join(extra), "、".join(sorted(norm)) or "(空)"))
        # ② 补强：家具存在还不够，参与动作时必须写明它在场景图画面哪一侧，
        #    否则 H3 会把家具摆到别处、或在人物身前另造一件（镜9「坐办公椅却多出办公桌」根因）。
        if _ACTION_FURNITURE_RE.search(text) and not _SCENE_ANCHOR_RE.search(anchor):
            bad.append("镜%d 「详细描述」家具参与动作（坐/靠/按桌面/放桌面…），却没写它在场景图"
                       "画面哪一侧——H3 会凭空另造一件家具、或把桌子挪到人物身前"
                       "（第6集镜9 办公椅变出办公桌根因）。按场景图写清位置："
                       "如「坐在场景图画面左侧大班台后的办公椅上」「手指点住画面左侧大班台的桌面」。"
                       % i)
        return bad
    # 无清单：软提醒——提到家具却没场景图来源/方位锚点
    anchor = (ctx or {}).get("summary_text", "") + " " + text
    if not _SCENE_ANCHOR_RE.search(anchor):
        bad.append("镜%d 「详细描述」提到家具（桌/椅/沙发/柜/台灯…）却没按场景图锚定——"
                   "H3 会另造一件家具（第6集镜9/19/22 办公桌凭空产生根因）。"
                   "写清是场景图里已有的、位于画面哪一侧（如「画面左侧大班台的桌面」），"
                   "或给本镜登记 `scene_elements` 场景图元素清单以启用硬校验。"
                   % i)
    return bad


# 🔴 专业镜头语言（2026-12-05 用户定）：镜头描述是给摄影师的拍摄指令，不是观后感。
# 景别档位、占幅与取景说法集中在 `_audit_shot_terminology`；本函数只查取景范围矛盾。
# 景别 → 允许的取景范围（只用于判「明显矛盾」，不做严匹配，防误伤）
_SHOT_SIZE_RANGE = {
    "大特写": ("脸部", "脸", "眼部", "眼", "手部", "手", "局部", "嘴", "眉"),
    "特写": ("脸部", "脸", "眼部", "眼", "手部", "手", "局部", "嘴", "眉", "肩部以上"),
    "近景": ("肩部以上", "肩以上", "肩膀以上", "头部以上", "胸部以上"),
    "中近景": ("胸部以上", "胸口以上", "胸以上", "肩部以上", "腰部以上"),
    "中景": ("腰部以上", "腰以上", "上半身", "胸部以上", "膝部以上"),
    "中全景": ("膝部以上", "膝以上", "大腿以上", "腰部以上", "全身"),
    "全景": ("全身", "整个人", "膝部以上"),
}
_SIZE_RE = re.compile("|".join(sorted(_SHOT_SIZE_RANGE, key=len, reverse=True)))
_RANGE_RE = re.compile("肩部以上|肩以上|肩膀以上|头部以上|胸部以上|胸口以上|胸以上|腰部以上|腰以上|上半身|膝部以上|膝以上|大腿以上|全身|整个人|脸部|眼部|手部|局部")


def _audit_camera_language(i, body, ctx):
    """专业镜头语言（2026-12-05 用户定）。

    只查景别与取景范围明显矛盾（近景 + 腰部以上 / 全景 + 肩部以上）——
    模型会折中成怪构图。景别档位 / 占幅 / 取景说法由 `_audit_shot_terminology` 判。
    """
    bad = []
    for ln in _nonempty_lines(body):
        if "<d>" in ln:
            continue
        # 景别与取景范围矛盾（只在同一小句里同时出现时判）
        for seg in re.split("[。；]", ln):
            sm = _SIZE_RE.search(seg)
            rm = _RANGE_RE.search(seg)
            if not (sm and rm):
                continue
            size, rng = sm.group(0), rm.group(0)
            if rng not in _SHOT_SIZE_RANGE.get(size, ()):
                bad.append("镜%d 「详细描述」景别「%s」与取景范围「%s」对不上——"
                           "近景≈肩部以上、中近景≈胸部以上、中景≈腰部以上、中全景≈膝部以上、全景=全身。"
                           "两个都写但互相矛盾，模型会折中成一个既不像近景也不像中景的怪构图。"
                           "要么改景别，要么改取景范围。"
                           % (i, size, rng))
                break
    return bad


# 🔴 范式十五：特写景别与道具落点互斥（2026-12-06 用户定，镜24 笔掉地上/景别跳变/脸被切根因）。
# 眼部特写 / 大特写的取景范围只到眉眼，画面里根本没有桌面——同时写「盯着桌上那支笔/笔放在桌上」，
# 两个诉求互斥，H3 会自己把镜头拉成中景去找笔：笔掉到地上、景别从特写跳全身、脸被切一半。
# 判据：镜内景别是眼部/大特写，却出现桌面道具落点或全尺寸空间描述 → 拦。
_EYE_SCALE_RE = re.compile(r"(?:眼部(?:大)?特写|(?:大)?特写镜头)")
# 实体遮挡口鼻是画外音镜的合法收口型做法（竖起的纸页/扇子/披肩挡住下半张脸），不算桌面道具。
_OCCLUSION_RE = re.compile(
    r"(?:挡住|遮住|挡在)[^。；]{0,14}(?:口鼻|脸|下半张脸|下半脸|面部下方)")
_TABLE_PROP_RE = re.compile(
    r"(?:桌面|桌上|大班台|办公桌|桌子|地毯|地面|地上|笔记本|电脑|手机|纸张|纸页|信纸)")
_FULL_BODY_RE = re.compile(r"(?:全身|站着|坐下|鞋|腿|脚|腰部|胸部以上|膝部以上|手(?:里|中))")


def _audit_closeup_prop_conflict(i, body, ctx):
    """特写景别与道具落点互斥（2026-12-06）：眼部特写不许同时要求看清桌面道具。"""
    bad = []
    for ln in _nonempty_lines(body):
        if "<d>" in ln or not _EYE_SCALE_RE.search(ln):
            continue
        # 实体遮挡口鼻是画外音镜的合法收口型，整行放行——那不是「要拉远看桌上的笔」
        if _OCCLUSION_RE.search(ln):
            continue
        probe = ln
        pm = _TABLE_PROP_RE.search(probe)
        if pm:
            bad.append("镜%d 用了眼部/大特写景别，却在同一镜写桌面道具「%s」——"
                       "特写取景只到眉眼、画面里没有桌面，H3 会自己拉成中景去找笔："
                       "笔掉到地上、景别从特写跳全身、脸被切一半（EP06 镜24 根因）。"
                       "改法：① 道具交给画外音台词交代，画面只留眉眼；"
                       "② 或改成段内两镜，先给道具大特写再切眼部特写。"
                       % (i, pm.group(0)))
            break
        bm = _FULL_BODY_RE.search(ln)
        if bm:
            bad.append("镜%d 用了眼部/大特写景别，却写全尺寸身体部位「%s」——"
                       "特写取景只到眉眼，写全身/腿/脚会把镜头拉远，景别崩掉（EP06 镜24 根因）。"
                       "改法：删掉身体部位，只写眉眼与视线方向。"
                       % (i, bm.group(0)))
            break
    return bad


# 🔴 范式十一：空状态拍禁用（2026-12-05 用户定，镜10「眼皮都没抬、下巴微扬」被 TTS 念出根因）。
# 台词后的 At 拍若只有「部位 + 状态」而没有可拍动词，H3 会把它当可朗读短语念出来。
_DEAD_BEAT_RE = re.compile(
    r"(?:眼皮(?:都)?没抬|下巴微扬|嘴角(?:收紧|微扬|绷着)|嘴唇(?:抿紧|收紧)|"
    r"眉头(?:微皱|紧锁)|两眼(?:垂下|低垂)|目光(?:低垂|沉静))")
_VISIBLE_ACTION_RE = re.compile(
    r"(?:走到|转身|拿|放|摔|推|拉|递|接|按下|挂断|拿起|放下|站起|坐下|"
    r"转头|扭头|抬眼|看向|看着|落在|伸手|点头|摇头|走出|走入|攥|指)")


def _audit_dead_action_beat(i, body, ctx):
    """空状态拍（2026-12-05）：At 动作拍只有部位状态、无可拍动词即拦。

    这类短语会被 H3 当可朗读内容念出来，或画成僵住的脸（镜10「眼皮都没抬」实测）。
    """
    bad = []
    for ln in _nonempty_lines(body):
        if "<d>" in ln or not re.match(r"^At ", ln):
            continue
        m = _DEAD_BEAT_RE.search(ln)
        if not m:
            continue
        # 同一拍里有可拍动词则放行（状态 + 动作的组合是合法的）
        rest = ln[m.end():] + ln[:m.start()]
        if _VISIBLE_ACTION_RE.search(rest):
            continue
        bad.append("镜%d 动作拍「%s…」只有状态描写「%s」，没有可拍动词——"
                   "H3 会把这类短语当台词念出来，或画成僵住的脸（EP06 镜10「眼皮都没抬」根因）。"
                   "改法：① 直接删掉；② 换成可拍动词动作（转头 / 抬眼 / 放下手里的东西）。"
                   % (i, ln[:32], m.group(0)))
    return bad


# 🔴 范式十二：通话与画内对话切换链（2026-12-05 用户定，镜4 两人同念一句根因）。
# 电话还在耳边就对画内人开口，H3 无法区分通话对象与画内受话人，会让两个人嘴一起动。
_PHONE_RE = re.compile(r"(?:电话|手机)")
_HANGUP_RE = re.compile(r"(?:挂断|按断|拿开|放下(?:电话|手机)|结束通话|把电话从耳边)")


def _audit_call_handoff(i, body, ctx):
    """通话切换链（2026-12-05）：镜内既有电话通话、又有画内台词，中间必须有挂断动作。"""
    bad = []
    text = body or ""
    if not _PHONE_RE.search(text):
        return bad
    in_lines = [ln for ln in text.splitlines() if _DIALOGUE_IN_RE.match(ln.strip())]
    if not in_lines:
        return bad
    # 通话台词：说话主体建场句里带电话，或台词行附近出现电话
    if not _HANGUP_RE.search(text):
        bad.append("镜%d 场景里有电话通话，又有画内台词，但整段没有「挂断 / 拿开电话」动作——"
                   "H3 分不清通话对象与画内受话人，会让两个人嘴一起动（EP06 镜4 根因）。"
                   "在通话台词与画内台词之间补一拍：`At MM:SS.mmm, <Subject N> 把电话从耳边拿开、按下挂断键。`"
                   % i)
    return bad


# 🔴 范式十三：非说话主体不写面部动作（2026-12-05 用户定，镜11 两人同念根因）。
# 没说话的人一旦被写「嘴角/嘴唇/眉头/眼皮」类面部动作，H3 会驱动她的口型跟着动。
_FACE_ACTION_RE = re.compile(r"(?:嘴角|嘴唇|眼皮|眉头|下巴|眉眼|脸)(?:收紧|抿紧|微扬|下垂|低垂|绷着|压低|发白|微皱)")


def _audit_silent_face(i, body, ctx):
    """非说话主体的面部动作（2026-12-05）：同一镜里有台词时，未开口者的面部动作会驱动口型。"""
    bad = []
    lines = [ln.strip() for ln in (body or "").splitlines() if ln.strip()]
    speakers = set()
    for ln in lines:
        m = _DIALOGUE_IN_RE.match(ln) or _DIALOGUE_VO_RE.match(ln)
        if m:
            speakers.add(int(m.group(1)))
    if not speakers:
        return bad
    for ln in lines:
        if "<d>" in ln or not re.match(r"^At ", ln):
            continue
        fm = _FACE_ACTION_RE.search(ln)
        if not fm:
            continue
        sm = re.match(r"^At [\d:.]+,\s*<Subject\s*(\d+)\s*>", ln)
        if sm and int(sm.group(1)) in speakers:
            continue  # 说话人自己的表情合法
        bad.append("镜%d 动作拍「%s…」给未开口的 <Subject %s> 写了面部动作「%s」——"
                   "H3 会驱动她的口型跟着动，成片像两人同时念同一句（EP06 镜11 根因）。"
                   "删掉面部描写；要交代反应只写可拍动作（放下笔 / 手指按住桌沿）。"
                   % (i, ln[:30], sm.group(1) if sm else "?", fm.group(0)))
    return bad


def _audit_combat_prompt(i, body, ctx):
    """Combat Base V2/V3 打斗提示词硬校验。

    只管两条能从文本判定的作者硬规矩，其余（取词/招式合理性）归 fxai-combat-design：
      ① 打斗镜触发词必须挂 prfight2（终结加 prfin1，且须与 prfight2 同现）；
      ② 禁用 two people fighting 类笼统句——必须写出因果链。
    动作→对白的先后由正文时间轴保证（首个事件不带 At、台词行带 At），
    已有 _audit_detail 首个事件检查 + 台词独立行检查覆盖，此处不重复。
    """
    if not body:
        return []
    lines = _nonempty_lines(body)
    head = lines[0] if lines else ""
    # 触发词行只在 ref2va（六段式）分支出现；普通分支首行是风格句，不做战斗词判定。
    if not (ctx or {}).get("ref2va") or not _TRIGGER_CAM_RE.match(head):
        return []
    text = "\n".join(lines[1:])
    if not _COMBAT_STRONG_RE.search(text):
        return []  # 文戏镜，不套战斗规矩
    bad = []
    if not re.search(r"\bprfight2\b", head):
        bad.append("镜%d 正文有打斗但触发词行没挂 `prfight2`——作者明确：漏挂 = 打斗增强完全不生效，且文本看不出异常" % i)
    if _FINISH_RE.search(text) and not re.search(r"\bprfin1\b", head):
        bad.append("镜%d 正文出现终结/必杀，触发词行却没加 `prfin1`——重终结/特技受击须挂该词（与 prfight2 同现）" % i)
    if _VAGUE_FIGHT_RE.search(text):
        bad.append("镜%d 打斗写成笼统句——作者原文点名 `two people fighting` 类写法只会得到高速乱挥拳的『王八拳』；"
                   "须写清：谁先攻 → 做什么 → 落在哪 → 对方怎么躲/反应 → 下一招为何能接上" % i)
    return bad


_DANCE_RE = re.compile(r"舞蹈|跳舞|起舞|齐舞|舞步|律动|卡点|摆动身体|随节奏")
_FINISH_DANCE_RE = re.compile(r"收势|定格收尾|落定|回到站姿|站稳|停住不动|最后一拍停")


def _audit_dance_prompt(i, body, ctx):
    """舞蹈镜：必须有收势（H3 无收势会无限循环动作）。"""
    if not body or not _DANCE_RE.search(body):
        return []
    if _FINISH_DANCE_RE.search(body):
        return []
    return ["镜%d 舞蹈动作没有收势——H3 不知何时结束，会无限循环动作；"
            "必须写明最终定格姿态或回到站姿" % i]


# 🔴 画面感门禁（08 册统一判据，2026-12-12 加）：拦「把情绪结论当画面写」。
# 空档位置：现有门禁管动作范式 / 静态形容词 / 程度副词 / 含糊站位，
# 但「她很孤独」「画面唯美大气」这类结论句本就无可拍动词，不在那些正则覆盖内。
_VISUAL_VAGUE_RE = re.compile(
    r"(?:孤独|孤单|寂寞|悲伤|难过|忧伤|忧郁|绝望|压抑|沉重|开心|快乐|喜悦|幸福|愤怒|"
    r"唯美|大气|震撼|唯美大气|氛围感|高级感|电影感|质感|意境|诗意|苍凉|凄美|温馨|"
    r"感动|动人|深情|落寞|怅然|释然|温暖|凄清|荒凉)"
)
# 合法出现位置：首行风格句（含「电影感」等风格描述）、`<d>` 台词、延续分析里的情绪依据、
# 以及「按歌词情绪写清…」这类制作说明。只查「详细描述」正文行，且先挖掉台词。
_VISUAL_HAS_OBJECT_RE = re.compile(
    r"<Subject\s*\d+>|<Picture\s*\d+>|镜头|画面第一帧|"
    r"(?:手|眼|脸|头|肩|唇|嘴|眉|发|衣|指|膝|脚|背|身)"
)
# 风格句：触发词行 / 「目标视频采用…风格」/ `[Shot N]` 建场句——风格词在这些行合法
_VISUAL_STYLE_LINE_RE = re.compile(
    r"^camera motion\b|^目标视频(?:采用|是)|^\[Shot\s*\d+\]")


def _audit_visual_imagery(i, body, ctx):
    """画面感门禁：正文里的空泛情绪结论词须换成具象锚点（08 册判据 1/2/4）。

    只扫「详细描述」的叙事正文：跳过触发词行 / 风格句 / `[Shot N]` 建场行，
    挖掉 `<d>…</d>` 台词。命中情绪结论词、且该行没有可拍锚点即拦——
    有 `<Subject N>` 或身体部位的行即便带情绪词也放行（如「她露出释然的笑」）。
    """
    bad = []
    for ln in _nonempty_lines(_strip_d_tags(body or "")):
        if not ln.strip() or _VISUAL_STYLE_LINE_RE.match(ln):
            continue
        m = _VISUAL_VAGUE_RE.search(ln)
        if not m:
            continue
        if _VISUAL_HAS_OBJECT_RE.search(ln):
            continue
        bad.append("镜%d 「详细描述」正文把情绪结论「%s」当画面写——"
                   "画面感判据要求换成具象锚点：谁 + 可拍动作 + 有名字的实物 / 身体部位的状态变化，"
                   "情绪由画面自己长出（fxai-storyboard-previz/references/08-画面感判据.md）。"
                   % (i, m.group(0)))
    return bad


# 🔴 景别白名单（2026-12-12 用户定，单一程序事实源）：所有视频模型按电影术语体系理解镜头。
# 白名单内 = 合法景别；白名单外 = 程序拦。文档只留门禁入口与该文件指针。
_SHOT_WHITELIST = (
    "大特写", "特写", "近景", "中近景", "中景", "中全景", "全景",
    "extreme close-up", "extreme close up", "close-up", "close up",
    "close shot", "medium close-up", "medium close up",
    "medium shot", "medium full shot", "medium-wide shot", "medium-wide-shot",
    "medium wide shot", "full shot", "full-shot", "close-up insert", "insert shot",
)
_SHOT_WHITELIST_RE = re.compile("|".join(
    re.escape(x) for x in sorted(_SHOT_WHITELIST, key=len, reverse=True)), re.I)
# 进入白名单判定的表达结构：景别档位 / 占幅 / 取景说法。
_SHOT_EXPR_RE = re.compile(
    r"(?:大?远景|全景|中全景|中景|中近景|近景|大?特写|"
    r"(?:full|medium|wide|close|extreme)[-\s]*(?:wide\s*)?(?:shot|up)|"
    r"占(?:画面|画幅|屏幕)[^\s，。；]{0,12}|"
    r"框进|框住|框取|框在画面|取进画面|把[^。；，]{0,14}框在)", re.I)
# 不进入判定的结构白名单：否定式；纯场景运镜里的景别档位另按人物建场句收口。
_SHOT_STRUCT_RE = re.compile(
    r"占(?:画面|画幅|屏幕)[^\s，。；]{0,12}|"
    r"框进|框住|框取|框在画面|取进画面|把[^。；，]{0,14}框在", re.I)
_SHOT_NEG_RE = re.compile(r"(?:不使用|不用|禁用|勿用|不得|勿|非)\s*[^，。；]{0,8}", re.I)
_SHOT_PERSON_SETUP_RE = re.compile(
    r"^画面(?:第一|首)帧就是|^The first frame\b|"
    r"^A\s+[^。；\n]{0,40}?\b(?:shot|close-up)\b[^。；\n]{0,40}?\bframes?\b|"
    r"以[^，。；\n]{0,8}入画", re.I)
_SHOT_PERSON_REF_RE = re.compile(
    r"<Subject\s*\d+>|人物|主角|男女主|两人|双人|\bsubject\b|\bhe\b|\bshe\b", re.I)


def _audit_shot_terminology(i, body, ctx):
    """景别白名单门禁（唯一事实源）：白名单外表达须改回电影术语。

    占幅 / 取景说法按正文表达判定；景别档位只在人物建场 / 取景句判定，
    纯场景运镜里的远景空镜、否定句、台词与风格句不进入判定。
    """
    bad = []
    for ln in _nonempty_lines(_strip_d_tags(body or "")):
        if ln.startswith("[Shot") or ln.startswith("camera motion"):
            continue
        reported = False
        for m in _SHOT_EXPR_RE.finditer(ln):
            hit = m.group(0)
            if _SHOT_WHITELIST_RE.search(hit):
                continue
            before = ln[max(0, m.start() - 10):m.start()]
            if _SHOT_NEG_RE.search(before):
                continue
            is_struct = bool(_SHOT_STRUCT_RE.search(hit))
            is_person_setup = bool(_SHOT_PERSON_SETUP_RE.search(ln)
                                   and _SHOT_PERSON_REF_RE.search(ln))
            if not is_struct and not is_person_setup:
                continue
            bad.append("镜%d 景别表达「%s」不在白名单——提交文本只用电影标准术语：%s。"
                       "H3 按景别词执行，占幅只作人工验收判据。"
                       % (i, hit, " / ".join(_SHOT_WHITELIST[:7])))
            reported = True
            break
        if reported:
            continue
    return bad


# 🔴 拦「以台词内容锚定动作」的写法（2026-12-13 用户定）：
# 「说到××时 / 念到××时 / 讲到××时」会把台词原文片段塞进提示词，
# H3 会把片段也当待说台词，与 <d> 里的正式台词叠加成胡言乱语。
# 动作链用时间戳或「说句中段 / 说话中间 / 说句中途」这类不含台词原文的说法。
_SPEECH_CONTENT_TIME_RE = re.compile(r"(?:说|念|讲|喊|读|唱)[^。；\n]{0,24}?时")


def _audit_speech_content_time(i, body, ctx):
    """详细描述拦「说到××时」——动作时间锚用时间戳，不用台词原文。"""
    bad = []
    for ln in _nonempty_lines(body):
        if "<d>" in ln:
            continue
        m = _SPEECH_CONTENT_TIME_RE.search(ln)
        if not m:
            continue
        bad.append(
            "镜%d 详细描述禁用「以台词内容锚定动作」的写法（命中「%s」）——"
            "「说到××时 / 念到××时」会把台词原文片段塞进提示词，H3 会把片段也当待说台词，"
            "与 <d> 里的正式台词叠加成胡言乱语。动作链一律用时间戳或「说句中段 / 说话中间」，"
            "不得复述台词原文。"
            % (i, m.group(0))
        )
    return bad


# ================================================================ 剧情 MV（narrative profile）
_NARRATIVE_SING_RE = re.compile(
    "唇形(?:全程|逐字)?(?:严格)?(?:跟随|同步)|口型(?:全程)?(?:严格)?(?:跟随|同步开合)|"
    "逐字开合|面向镜头开口演唱|开口演唱|唱到音频|(?:S\\d)\\s*开口|"
    "双唇闭合换气|最后一个音符|歌声波形开合")
_NARRATIVE_NO_MOUTH_RE = re.compile("不张嘴|不开口|不对口型|不做口型|双唇(?:始终|保持)?(?:自然)?闭合|嘴唇(?:始终|保持)?闭|画外(?:演唱|人声|音|歌声)")
_NARRATIVE_PHYSICAL_RE = re.compile("手|指|眼|视线|目光|肩|头|身|走|站|坐|抬|放|握|转|望|看|靠|扶|拿|递|接|停|脚步|背影|身影")


def _audit_narrative_mode(i, body, ctx):
    """剧情 MV（profile='narrative'）专属：画面人物不张嘴、不对口型、只演剧情。

    非 narrative 模式直接放行。narrative 模式下：
      ① 拦演唱驱动措辞（唇形跟随 / 开口演唱 / 口型同步等）——画面人物不得跟唱；
      ② 摘要与详细描述须有「不张嘴 / 不对口型 / 画外演唱」声明之一；
      ③ 详细描述须落到具体人物动作或实物（画面感），不得只有情绪结论。
    台词类审计（<d> /(Sx)/ 开口时刻）在 narrative 模式无台词天然不触发，此处不重复。
    """
    if not (ctx or {}).get("narrative"):
        return []
    bad = []
    sec = (ctx or {}).get("_section") or ""
    flat = " ".join(_nonempty_lines(body or ""))
    m = _NARRATIVE_SING_RE.search(flat)
    if m:
        bad.append("镜%d 剧情 MV「%s」出现演唱驱动措辞「%s」——剧情 MV 画面人物全程不张嘴、"
                   "不对口型，歌声是画外原声；删除唇形/开口/收音等跟唱描写"
                   % (i, sec, m.group(0)))
    # 摘要与详细描述须声明画外/不张嘴；其余段不强制
    if sec in ("摘要", "详细描述") and not _NARRATIVE_NO_MOUTH_RE.search(flat):
        bad.append("镜%d 剧情 MV「%s」缺「不张嘴 / 不对口型 / 画外演唱」声明——"
                   "须写明歌声为画外音、画面人物不开口，防 H3 把画外演唱贴回人物嘴上"
                   % (i, sec))
    if sec == "详细描述" and not _NARRATIVE_PHYSICAL_RE.search(flat):
        bad.append("镜%d 剧情 MV「详细描述」无具体人物动作或实物锚点——"
                   "画面须落到可拍的动作/实物上应景于歌词，不得只写情绪结论"
                   % i)
    return bad


_AUDITORS = (
    ("主体定义", _audit_subject_defs),
    ("摘要", _audit_summary),
    ("延续分析", _audit_retention),
    ("详细描述", _audit_detail),
    ("详细描述", _audit_combat_prompt),
    ("详细描述", _audit_dance_prompt),
    ("详细描述", _audit_speech_lead_paradigm),
    ("详细描述", _audit_speech_content_time),
    ("详细描述", _audit_state_consistency),
    ("详细描述", _audit_dialogue_addressing),
    ("详细描述", _audit_pronoun_anchor),
    ("详细描述", _audit_object_interaction),
    ("详细描述", _audit_static_adjective),
    ("详细描述", _audit_detail_appearance),
    ("详细描述", _audit_plain_speech),
    ("详细描述", _audit_concise_rewrite),
    ("详细描述", _audit_scene_furniture_anchor),
    ("详细描述", _audit_camera_language),
    ("详细描述", _audit_closeup_prop_conflict),
    ("详细描述", _audit_dead_action_beat),
    ("详细描述", _audit_call_handoff),
    ("详细描述", _audit_silent_face),
    ("详细描述", _audit_visual_imagery),
    ("详细描述", _audit_shot_terminology),
    ("摘要", _audit_narrative_mode),
    ("详细描述", _audit_narrative_mode),
    ("整体音效", _audit_soundscape),
    ("非叙事音乐", _audit_music),
)


# ================================================================ 入口


def _audit_cross_shot_binding(shots):
    """🔴 跨镜人物主体绑定一致性（2026-12-05 用户定，硬门禁）。

    口径（2026-12-05 二次收敛）：`<Subject N>` 是**本镜局部**引用，各镜按 1,2,3 连续编号。
    身份词多为泛称（女子/男子），无法据此区分具体人物，因此：
      · 默认不按身份词做跨镜比对（会误报「女子用了不同图」）；同镜串位由「单图单主体」门禁覆盖；
      · 跨镜人物一致性靠写作纪律：同一人物始终用同一张参考图（图决定长相）；
      · 若 shots 提供可选 `ref_identity`（参考图路径→角色名映射），则严格校验同一角色只用一张图。
    场景 / 道具不参与。画外声音槽复用同一张图（同镜两 Subject 同图）不误判。返回违规列表。
    """
    img_to_ident = {}   # path -> {ident: set(shot_no)}
    ident_to_img = {}   # ident -> {path: set(shot_no)}
    for i, s in enumerate(shots, 1):
        if not isinstance(s, dict):
            continue
        prompt = s.get("prompt") or ""
        images = s.get("images") or []
        if isinstance(images, str):
            images = [x.strip() for x in images.split(",") if x.strip()]
        secs, _ = _split_sections(prompt)
        body = secs.get("主体定义", "")
        for line in body.splitlines():
            m = _SUBJ_DEF_LINE.match(line.strip())
            if not m:
                continue
            sn, pn, ident = int(m.group(1)), int(m.group(2)), m.group(3)
            if ident in _NON_VOCAL_KINDS or pn < 1 or pn > len(images):
                continue
            path = str(images[pn - 1]).strip()
            if not path:
                continue
            img_to_ident.setdefault(path, {}).setdefault(ident, set()).add(i)
            ident_to_img.setdefault(ident, {}).setdefault(path, set()).add(i)

    bad = []
    # 身份词多为泛称（女子/男子/老人），无法据此区分具体人物，故不按身份词做跨镜比对。
    # 真正能自动校验的串位是「同一参考图在同一镜内被绑成不同 Subject」——单图单主体门禁已覆盖。
    # 跨镜人物一致性靠写作纪律保证：同一人物始终用同一张参考图（图本身决定长相），
    # 门禁在 shots 提供可选 ref_identity 映射（参考图路径→角色名）时才做严格跨镜校验。
    ref_identity = None
    for s in shots:
        if isinstance(s, dict) and isinstance(s.get("ref_identity"), dict):
            ref_identity = s["ref_identity"]
            break
    if ref_identity:
        path_to_role = {}
        for path, role in ref_identity.items():
            path_to_role[str(path).strip()] = role
        role_to_path = {}
        for path, role in path_to_role.items():
            role_to_path.setdefault(role, set()).add(path)
        for path, role in sorted(path_to_role.items()):
            others = role_to_path.get(role) or set()
            if len(others) > 1:
                bad.append("跨镜人物绑定不一致：角色「%s」用了多张参考图 %s——"
                           "同一人物整集必须始终用同一张参考图，不许换脸"
                           % (role, "、".join(sorted(others))))
    return bad


def audit_short_drama_six_segment(shots, allow_chinese=True, forbidden_names=None,
                                  strict_binding=True, pattern="dialogue"):
    """逐镜检查六段式提示词是否符合白名单模板，返回违规条目列表（空列表 = 通过）。

    shots: list[dict]，每项含 "prompt"（六段式中文段名提示词）。

    allow_chinese=True（默认）：四段正文允许中文；
    False：仍按旧的「四段须全英文、中文只进 <d>」拦截。
    forbidden_names：项目角色真名清单（从项目配置传入），非 `<d>` 段落里一律不许出现。
    strict_binding=True（默认）：跨镜人物主体绑定硬门禁——同一参考图整集固定同一
    人物身份、同一人物整集用同一张参考图；`<Subject N>` 本身是本镜局部编号，各镜 1,2,3 连续。
    老脚本可显式 False 临时降级跨镜绑定门禁（仅用于历史成片复核），但本镜连续编号始终强制。
    pattern：片型范式（2026-12-13 用户定），决定「受话人在哪、视线该落哪」——
      · `dialogue` 对话式（默认）：对手戏，说话人视线必须落在对方脸上；
      · `anchor`   直播式：双人主播面向观众，必须朝镜头，且视线各自落在镜头上；
      · `narration` 讲解式：单人/多人讲解，必须朝镜头，允许看物件。
      单个 shot 里写 `pattern` 可覆盖本集默认（一集内混排对手戏与口播收束镜）。
    """
    bad = []
    for i, s in enumerate(shots, 1):
        prompt = (s.get("prompt") or "") if isinstance(s, dict) else ""
        if not prompt.strip():
            continue
        secs, idx = _split_sections(prompt)
        miss = [h for h in SEG_ORDER if h not in idx]
        if miss:
            bad.append("镜%d 六段不全，缺：%s（顺序应为 %s）"
                       % (i, "、".join(miss), " → ".join(SEG_ORDER)))
        else:
            if [idx[h] for h in SEG_ORDER] != sorted(idx[h] for h in SEG_ORDER):
                got = sorted(SEG_ORDER, key=lambda h: idx[h])
                bad.append("镜%d 六段顺序不对：当前 %s，应为 %s"
                           % (i, " → ".join(got), " → ".join(SEG_ORDER)))
        # 本镜 Subject 编号一律强制 1,2,3 连续（局部引用）；strict_binding 只控制跨镜身份绑定门禁。
        # summary_text / scene_elements 传给「场景家具锚定」检查：
        # 摘要里的场景图方位锚点也算数；scene_elements 是该镜场景图实际家具清单（可选）。
        ctx = {"summary_text": secs.get("摘要", ""),
               "scene_elements": s.get("scene_elements") if isinstance(s, dict) else None,
               "images": s.get("images") if isinstance(s, dict) else None,
               "pattern": norm_pattern((s.get("pattern") if isinstance(s, dict) else None) or pattern)}
        for name, fn in _AUDITORS:
            if name not in secs:
                continue
            bad.extend(fn(i, secs[name], ctx))
        bad.extend(_audit_cross_section(i, secs, ctx))
        bad.extend(_audit_no_character_names(i, secs, ctx, forbidden_names))
        if allow_chinese:
            continue
        for name in _ENGLISH_SECTIONS:
            body = _strip_d_tags(secs.get(name) or "")
            if not body.strip():
                continue
            hit = _CJK_RE.search(body)
            if not hit:
                continue
            spans = "".join(m.group(0) for m in _CJK_RE.finditer(body))[:24]
            bad.append("镜%d 「%s」段出现中文短语（%s…），该段须全英文，中文只进 <d>[Chinese]…</d>"
                       % (i, name, spans))
    if strict_binding:
        bad.extend(_audit_cross_shot_binding(shots))
    return bad


def audit_ref2va_six_segment(prompts, allow_chinese=True, label="段", forbidden_names=None,
                             profile="drama", pattern="dialogue"):
    """Ref2VA 分支（MV / 数字人口播）的六段式门禁 —— **与短剧共用同一套校验器**。

    短剧走中文段名、MV / 口播走英文段名，本模块用 `SEG_ALIAS` 归一化后跑同一套 `_AUDITORS`；
    差异只在两点（Ref2VA 的真实结构）：详细描述允许正文跨多行、场景主体允许场所名词。

    profile（2026-12-06 增）：
      · `drama`（默认）：短剧对白镜头口径，正文按「建场句 → 时间轴拍」范式、禁裸代词、
        <Audio> 行只认「参考音色」白名单句式。
      · `audio_driven`：MV / 口播的原音频驱动口径——时间轴按【起/承/合】与（人声结束）写、
        正文允许自然叙述代词、<Audio> 行写「整条最终音轨复用」。这三处不套短剧范式，
        其余（主体定义白名单、摘要、延续分析、音效、非叙事音乐、跨段一致、景别/取景、叠词等）
        照旧硬校验。
      · `narrative`：剧情 MV 口径——画面人物全程不张嘴、不对口型、只演剧情，歌声是画外原声。
        沿用 `audio_driven` 的宽松叙述分支，另加剧情专属校验：拦演唱驱动措辞（唇形跟随 /
        开口演唱 / 口型同步）、摘要与详细描述须含「不张嘴 / 画外演唱」声明、详细描述须落到
        可拍动作或实物；台词类审计在此模式无台词天然不触发。

    prompts: list[str] 或 list[dict{prompt}]。返回违规列表（空 = 通过）。
    forbidden_names：项目角色真名清单，非 `<d>` 段落里一律不许出现。
    """
    bad = []
    for i, p in enumerate(prompts, 1):
        _src = p if isinstance(p, dict) else None  # ★ 先留住原 dict，下面 p 会被换成纯文本
        if isinstance(p, dict):
            p = p.get("prompt") or ""
        if not (p or "").strip():
            bad.append("%s%d 提示词为空" % (label, i))
            continue
        secs, idx = _split_sections(p)
        miss = [h for h in SEG_ORDER if h not in idx]
        if miss:
            bad.append("%s%d 六段不全，缺：%s（顺序应为 %s）"
                       % (label, i, "、".join(miss), " → ".join(SEG_ORDER)))
        else:
            if [idx[h] for h in SEG_ORDER] != sorted(idx[h] for h in SEG_ORDER):
                got = sorted(SEG_ORDER, key=lambda h: idx[h])
                bad.append("%s%d 六段顺序不对：当前 %s，应为 %s"
                           % (label, i, " → ".join(got), " → ".join(SEG_ORDER)))
        _narrative = (profile == "narrative")
        ctx = {"ref2va": True,
               "audio_driven": (profile in ("audio_driven", "narrative")),
               "narrative": _narrative,
               "summary_text": secs.get("摘要", ""),
               "scene_elements": _src.get("scene_elements") if _src else None,
               "images": _src.get("images") if _src else None,
               "pattern": norm_pattern((_src.get("pattern") if _src else None) or pattern)}
        for name, fn in _AUDITORS:
            if name not in secs:
                continue
            ctx["_section"] = name
            bad.extend(fn(i, secs[name], ctx))
        bad.extend(_audit_cross_section(i, secs, ctx))
        bad.extend(_audit_no_character_names(i, secs, ctx, forbidden_names))
    return bad
