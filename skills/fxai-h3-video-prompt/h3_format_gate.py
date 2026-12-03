# -*- coding: utf-8 -*-
"""H3 六段式提示词格式门禁（短剧 / 漫剧 / 多参考 Ref2VA）——**句式范式式**。

判定方式：先把每段抽象成「句子骨架 + 槽位约束」的范式（见 PARADIGMS），
再按范式校验句子落位、主体打头、动作拍 / 台词拍这几种真正能写的结构；
不再靠零散词表正反穷举。范式即规范，见
`fxai-short-drama/references/01-提示词规范.md` 的「句式范式」。

六段逐段校验：

  段① 主体定义  _audit_subject_defs
      白名单句式：`<Subject N> 是 <Picture M> 中的<身份词>。`
      身份词只取自白名单枚举，编号从 1 连续、不重复定义。
      另允许 `<Audio N>` 行：绑定说话人时写成 `… <Subject N> (Sx)`，Sx 与详细描述一致。
  段② 摘要      _audit_summary
      白名单三句骨架（短剧）：`[reference generation] <站位句>。目标视频是 <Subject N> <本镜动作>。`
      `此场景不需要生成字幕和字幕条。` 站位句限主体打头 + 位置动词 + 画面坐标，动作句限一句概览。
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
        "dialogue_beat": re.compile(r"^At \d{2}:\d{2}\.\d{3},\s*<Subject\s*\d+\s*>\s*\(S\d+\).*(?:说|says?)[：:]\s*<d>", re.I),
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
# `[reference generation] <站位句。>目标视频是 <一句概览动作。>[此场景不需要生成字幕和字幕条。]`
# 整段必须匹配这个骨架才放行；站位句每句主体打头、动作句只写一句概览（不收过程终点）。
# **只约束短剧分支**；Ref2VA（MV / 广告 / 口播）摘要另带段落标签与音频声明，不套这套骨架。
_SUMMARY_TEMPLATE_RE = re.compile(
    r"^\[reference generation[^\]]*\]\s*"
    r"(?P<station>[\s\S]*?。)\s*"
    r"(?P<goal>目标视频(?:是|展示|采用)(?:(?!收在)[^。])+。)"
    r"(?:\s*(?P<nosub>此场景不需要生成(?:字幕和字幕条|任何文字、字幕或字幕条|字幕)。))?\s*$"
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

_PRESERVED_KINDS = (
    ("人物", re.compile(
        "^<Subject (\\d+)> \\(appears in \\[[^\\]]*\\]\\): fully_preserved - "
        "人物身份、五官发型、以及参考图中的全部穿着与配件完全沿用 <Picture \\d+>；"
        "不新增、不替换图里没有的任何服饰细节。$")),
    ("场景", re.compile(
        "^<Subject (\\d+)> \\(appears in \\[[^\\]]*\\]\\): fully_preserved - "
        "场景环境、背景与画面中已有元素完全沿用 <Picture \\d+>；"
        "不新增参考图里没有的任何内容。$")),
    ("道具", re.compile(
        "^<Subject (\\d+)> \\(appears in \\[[^\\]]*\\]\\): fully_preserved - "
        "道具形制、材质与颜色完全沿用 <Picture \\d+>；"
        "不新增参考图里没有的任何部件。$")),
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

# 段内多镜（2026-12-01 用户定，见 references/03-中文对白镜头.md §5.7.1）：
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
_TRIGGER_CAM_RE = re.compile("^camera motion\\b")
_FIRST_FRAME_RE = re.compile("(第一帧|首帧|画面开头)")
_EXPR_RE = re.compile(
    "(笑|笑意|眼神|目光|神情|眉眼|嘴角|眼眶|抿唇|挑眉|抬眼|垂眼|眯眼|对视|相视|视线|眉眼弯|撇嘴|皱眉|扬眉"
    "|瞳孔|牙关|咬[着]?牙|眼睛(?:亮|发|睁|红)|脸色|面无表情|嘴唇(?:抿|抖|发白)|愣|发狠|屏住呼吸|睫毛(?:湿|颤)|下颌|喉结"
    "|smil|grin|laugh|frown|gaze|glance|stare|eyes|brow|lip|expression|look|smirk)", re.I)
_GAZE_RE = re.compile("(对视|相视|视线|看向他|看向她|看他|看她|目光|迎上)")

# 肢体语言（动作 / 手势 / 身体姿态）——短剧与多参考共用：人物不会动＝纸片人
_BODY_RE = re.compile(
    "(伸手|摊手|摆手|挥手|招手|握手|抬手|扶手|摸|捧|攥|捏|递|接|推|拉|扶|拍|指|抱|背|扛|拎|提"
    "|跪下|走|跑|跳|蹲下|转身|俯身|侧身|前倾|后仰|弯腰|挺身|挪|移步|倾身|起身|坐下|躺下|趴下|靠过去"
    "|肩膀(?:绷|一|抽|耸)|胸膛|手腕|手指|膝盖|重心|脚步|把头|扶正|摔|爬起|摩挲|回头|点头|摇头"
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
    r"|(?:无需|不必|不用|不要再|不要画|不要生成|不要出现|禁止|严禁)(?:任何)?"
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


# ================================================================ 段① 主体定义


def _audit_subject_defs(i, body, ctx):
    """段① 白名单：`<Subject N> 是 <Picture M> 中的<身份词>。` + `<Audio N>` 绑定行。"""
    bad = []
    if not body:
        return ["镜%d 「主体定义」段为空——白名单句式：`<Subject N> 是 <Picture M> 中的<身份词>。`，身份词只能取 %s"
                % (i, " / ".join(_IDENT_WHITELIST))]
    seen = {}
    kinds = {}
    audio_spk = {}
    for line in _nonempty_lines(body):
        am = _AUDIO_DEF_LINE.match(line)
        if am:
            # 🔴 整行白名单：音色绑定只有一种标准写法，不许同义重复、不许自造修饰
            sm = _AUDIO_DEF_STD.match(line)
            if not sm:
                bad.append("镜%d 「主体定义」<Audio %s> 行不符合白名单句式（%s…）——"
                           "只能写一句 `<Audio N> 是 <Subject M> (Sx) 的参考音色。`，"
                           "不要把「是…参考音色」和「作为…音色参考」叠在一句里，也不加其它修饰"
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
    nums = sorted(int(k) for k in seen)
    if nums and nums != list(range(1, len(nums) + 1)):
        bad.append("镜%d 「主体定义」主体编号不连续（当前 %s）——须从 <Subject 1> 起顺序编号"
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
                "`[reference generation] <站位句>。目标视频是 <Subject N> <本镜动作>。"
                "此场景不需要生成字幕和字幕条。`"
                "图与人的对应关系写在主体定义里，摘要不重复挂 Picture" % i]
    bad = []
    flat = " ".join(_nonempty_lines(body))
    # 🔴 白名单三句骨架（2026-11-30 用户定）：整段必须匹配才放行，不匹配就给正面模板。
    # 只约束短剧分支；Ref2VA（MV / 口播）的摘要按官方 §3 还带段落标签与音频声明，走下面的引导句检查。
    tm = None
    if not (ctx or {}).get("ref2va"):
        tm = _SUMMARY_TEMPLATE_RE.match(flat)
        if tm is None:
            bad.append("镜%d 「摘要」不符合白名单三句骨架——整段须逐字填满："
                       "`[reference generation] <站位句>。目标视频是 <Subject N> <本镜动作>。"
                       "此场景不需要生成字幕和字幕条。` 当前：%s"
                       % (i, flat[:56]))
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
                "以及参考图中的全部穿着与配件完全沿用 <Picture N>；不新增、不替换图里没有的任何服饰细节。`\n"
                "        场景：`<Subject N> (appears in [Shot 1]): fully_preserved - 场景环境、"
                "背景与画面中已有元素完全沿用 <Picture N>；不新增参考图里没有的任何内容。`" % i]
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
        if hit:
            if _ALIAS_REF.search(line):
                bad.append("镜%d 「延续分析」出现 (Sx)——官方明确要求延续分析里不写 (Sx)，该段只写 <Subject N>"
                           % i)
            continue
        bad.append("镜%d 「延续分析」不符合白名单句式（%s…）——只能照抄两类模板之一（%s），"
                   "面部 / 衣着 / 颜色等具体外观一个字都不写，也不带 (Sx) 说话人编号"
                   % (i, line[:34], kinds_hint))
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
    for _sent in re.split("[。；\\n]", _no_dialogue):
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
    if used and used != list(range(1, len(used) + 1)):
        miss = [x for x in range(1, max(used) + 1) if x not in used]
        bad.append("镜%d 「详细描述」说话人编号是 %s，跳了 %s——编号从 S1 起按开口先后连续排，"
                   "中间不许空号（官方 §5.1 “stable (S1), (S2), and subsequent IDs”）"
                   % (i, "、".join("S%d" % x for x in used), "、".join("S%d" % x for x in miss)))

    # 首个事件不写时刻（2026-11-26 修正）：判据只落在「`[Shot 1]` 那一行本身」和「显式打 00:00.000」两处。
    # 切点制下动作行本来就该带 At，第一个动作也允许直接并进 [Shot 1] 行里写，
    # 所以不能拿「[Shot 1] 之后的第一条 At」当判据（会误杀镜11 这种写法）。
    for _l in body_text.split("\n"):
        _l = _l.strip()
        if _l.startswith("[Shot"):
            if _AT_RE.search(_l):
                bad.append("镜%d 「详细描述」`[Shot 1]` 那一行带了时刻（%s）——首个事件不写时刻，"
                           "动作直接写在 [Shot 1] 行里，从第二个事件起才用 `At MM:SS.mmm,` 起头"
                           % (i, _AT_RE.search(_l).group(0)))
            break
    if "At 00:00.000" in body_text:
        bad.append("镜%d 「详细描述」给开场打了 `At 00:00.000`——首个事件不写时刻" % i)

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
                   "台词行 `At MM:SS.mmm, <Subject N> (Sx) <表演句>说：<d>[Chinese]…</d>。`；"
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
    for _l in _lines:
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
                       "改成「看着 <Subject %s>说：」，不要写「看着 <Subject %s>，说：」"
                       % (i, _m.group(1), _next, _m.group(1), _m.group(1)))

    # 🔴 详细描述整段按范式校验（2026-11-28 用户定）：
    # 风格句 → [Shot 1] 建场句 → 之后的每一拍只能落到「动作拍 / 台词拍」两种句式上。
    # 视线句、场景副词收尾拍、画外声音、镜头运镜句交给各自专项规则，不在这里重复拦。
    _shot_at = next((_k for _k, _l in enumerate(_lines) if _l.startswith("[Shot")), None)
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
    # 2026-12-01：改为**按 [Shot N] 分段各自校验**（段内多镜每镜景别不同，不能拿 [Shot 1] 的景别管整段）。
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
        bad.append("镜%d 「详细描述」整段没有情绪表情描写（笑 / 眼神 / 神情 / 眉眼 / 嘴角 / 眼眶…）——"
                   "人物会一脸空白地站着，必须按本镜情绪写清脸上在发生什么" % i)
    if not _BODY_RE.search(body_text):
        bad.append("镜%d 「详细描述」整段没有肢体语言描写（伸手 / 攥 / 跪 / 转身 / 扶…）——"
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
    if _SPEECH_INTENT_RE.search(summary):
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

    # 🔴 画外主体位置只在摘要写一次（2026-12-02 用户定稿，白名单式跨段校验）：
    # 白名单只有一处合法位置声明——摘要站位句里的 `<Subject N> 在画面外。`
    # （摘要没有画面坐标时用它代替坐标，_audit_summary 已放行）。
    # 主体定义 / 延续分析 / 详细描述 / 整体音效 / 非叙事音乐里再写同一句，就是重复声明；
    # 镜8 实测：摘要写了、详细描述又写一遍时口型贴回画内人；删掉详细描述那行后才通过。
    # 合法句式白名单仅这两种（其余「画外音说」「画面外传来…声音」是台词格式，不是位置声明，不受此限）：
    #   `<Subject N> 在画面外。` / `<Subject N> (Sx) 在画面外。`
    # 位置声明必须以句号 / 空白 / 行尾收住；`…在画面外说：` 是台词引导句（旧格式兼容放行），
    # 不是位置声明，不能算重复。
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
                           "详细描述只写画内有什么、谁在做什么，不再写谁在画外"
                           % (i, _sec_name, _pn))
            else:
                bad.append("镜%d 「%s」出现位置声明「<Subject %d> 在画面外。」，但摘要没有声明——"
                           "白名单只允许摘要站位句写主体位置（`<Subject N> 在画面外。`），"
                           "其他段一律不写"
                           % (i, _sec_name, _pn))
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
                       "不重复「在沙发前站定」这类收尾拍；先写起身动作再开口，不要在台词行里换锚点"
                       % (i, "、".join(dict.fromkeys(hit))))

    # ④ 坐 → 站必须有显式承接动作
    if re.search("坐在|坐着", txt) and re.search("站定|站在", txt) and not _STATE_MOVE_RE.search(txt):
        bad.append("镜%d 同一主体先写「坐」后写「站定 / 站在」，中间没有起身 / 站起 / 转身等承接动作——"
                   "姿态链必须单向递进，前后自相矛盾" % i)
    return bad


_AUDITORS = (
    ("主体定义", _audit_subject_defs),
    ("摘要", _audit_summary),
    ("延续分析", _audit_retention),
    ("详细描述", _audit_detail),
    ("详细描述", _audit_state_consistency),
    ("整体音效", _audit_soundscape),
    ("非叙事音乐", _audit_music),
)


# ================================================================ 入口


def audit_short_drama_six_segment(shots, allow_chinese=True, forbidden_names=None):
    """逐镜检查六段式提示词是否符合白名单模板，返回违规条目列表（空列表 = 通过）。

    shots: list[dict]，每项含 "prompt"（六段式中文段名提示词）。

    allow_chinese=True（默认）：四段正文允许中文；
    False：仍按旧的「四段须全英文、中文只进 <d>」拦截。
    forbidden_names：项目角色真名清单（从项目配置传入），非 `<d>` 段落里一律不许出现。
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
        ctx = {}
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
    return bad


def audit_ref2va_six_segment(prompts, allow_chinese=True, label="段", forbidden_names=None):
    """Ref2VA 分支（MV / 数字人口播）的六段式门禁 —— **与短剧共用同一套校验器**。

    短剧走中文段名、MV / 口播走英文段名，本模块用 `SEG_ALIAS` 归一化后跑同一套 `_AUDITORS`；
    差异只在两点（Ref2VA 的真实结构）：详细描述允许正文跨多行、场景主体允许场所名词。

    prompts: list[str] 或 list[dict{prompt}]。返回违规列表（空 = 通过）。
    forbidden_names：项目角色真名清单，非 `<d>` 段落里一律不许出现。
    """
    bad = []
    for i, p in enumerate(prompts, 1):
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
        ctx = {"ref2va": True}
        for name, fn in _AUDITORS:
            if name not in secs:
                continue
            bad.extend(fn(i, secs[name], ctx))
        bad.extend(_audit_cross_section(i, secs, ctx))
        bad.extend(_audit_no_character_names(i, secs, ctx, forbidden_names))
    return bad
