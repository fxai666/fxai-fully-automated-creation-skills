# -*- coding: utf-8 -*-
"""H3 六段式固定格式门禁（唯一公共入口 h3_format_gate.py）。

架构（2026-12-25 用户定稿）：
  ① 程序门禁只查固定格式与可数事实：六段段名与顺序、<Subject N>/<Picture M> 编号连续且一一对应、
     正文只引已定义 <Subject> 且不混入 <Picture>、<d> 成对闭合与 [Chinese] 与 At MM:SS.mmm, 行首与一行一句、
     延续分析固定模板行与 Picture 编号一致、三段主体标签集合一致、媒体标签数不超挂载参考图数、
     角色真名/称呼/裸代词引用标签化、非台词段中文落笔、本镜局部编号与跨镜参考图绑定。
  ② 白名单 / 黑名单词表与语义正则判据全部删除，不挂任何语义审计器：
     完整动作链（位置起点或 A→B 位移 + 做什么 + 怎么做过程 + 最后落点）、情绪用泪光/眼泪等可见物理现象表达、
     不写眉毛与嘴部自指与内部生理感受、场景不作抽象铺陈、不硬凑动作拍、摘要三槽（含位置、②不复读①、③按镜数）
     等通用规则范式写进规范册（03 册、公共规范 21/28 册等），由大模型经 model_review_gate 逐项复核终检。
  ③ 全管线转换与门禁唯一公共出口 = enforce_h3_conversion()。

禁字幕条款标准句字面量唯一事实源 = 本模块 _SUB_CLAUSE（其它代码引用本常量，规范册不手抄字面量）。
"""
import os as _os
import re
import sys as _sys



import os as _os


import re


import sys as _sys


_STD_SCRIPTS = _os.path.normpath(_os.path.join(
    _os.path.dirname(_os.path.abspath(__file__)), "..", "fxai-standard", "scripts"))


if _STD_SCRIPTS not in _sys.path:
    _sys.path.insert(0, _STD_SCRIPTS)


_COMMON_SCRIPTS = _os.path.normpath(_os.path.join(
    _os.path.dirname(_os.path.abspath(__file__)), "..", "fxai-common"))


if _COMMON_SCRIPTS not in _sys.path:
    _sys.path.insert(0, _COMMON_SCRIPTS)


try:
    import subject_registry as _subject_registry
except ImportError:
    _subject_registry = None


_H3_SCRIPTS = _os.path.normpath(_os.path.join(
    _os.path.dirname(_os.path.abspath(__file__)), "scripts"))


if _H3_SCRIPTS not in _sys.path:
    _sys.path.insert(0, _H3_SCRIPTS)


_SG_SCRIPTS = _os.path.normpath(_os.path.join(
    _os.path.dirname(_os.path.abspath(__file__)), "..", "fxai-scene-gen", "scripts"))


if _SG_SCRIPTS not in _sys.path:
    _sys.path.insert(0, _SG_SCRIPTS)


SEG_ORDER = [
    "主体定义",
    "摘要",
    "延续分析",
    "详细描述",
    "整体音效",
    "非叙事音乐",
]


SEG_ALIAS = {
    "subject_definitions": "主体定义",
    "summary": "摘要",
    "retention_analysis": "延续分析",
    "detailed_description": "详细描述",
    "overall_soundscape": "整体音效",
    "non_diegetic_music": "非叙事音乐",
}


# 场景属性统一清单（2026-12-27 用户定稿，全产线所有六段式提示词共用）：
# 主体定义列全 → 延续分析逐项原样复述 + 「完全保留」→ 详细描述正面锁定归属。
# 空间/构图 + 光照 + 影调（色温、色调、色彩平衡、曝光、亮度、对比度）
# + 光学（景深）+ 画质（锐度与清晰度、噪点与颗粒、运动模糊、画面质感）。
SCENE_ATTRS = ("场景环境、背景、空间层次、对比度、锐度与清晰度、噪点与颗粒、运动模糊、"
               "画面质感与画面中所有元素")


def scene_definition_body(pic):
    """主体定义段中场景行的唯一模板出口（不含 `<Subject N> ` 前缀），与 retention_body('场景') 共用 SCENE_ATTRS。"""
    return "是 <Picture %d> 中的场景，包括%s。" % (pic, SCENE_ATTRS)


_IDENT_WHITELIST = (
    "男子", "女子", "老人", "小孩", "男孩", "女孩",
    "男人", "女人", "人物", "场景", "道具", "动物",
)


_SUBJ_DEF_LINE = re.compile(
    "^<Subject (\\d+)> 是 <Picture (\\d+)> 中的(%s)(?:，包括%s)?。$"
    % ("|".join(_IDENT_WHITELIST), re.escape(SCENE_ATTRS))
)


_ANIMAL_IDENT_ROOTS = ("德国牧羊犬", "牧羊犬", "橘猫", "灰猫", "仓鼠", "花猫", "狸猫", "奶牛猫",
                       "金毛", "柯基", "猫", "狗", "犬", "鼠", "兔", "鸟", "鱼", "马", "牛", "羊",
                       "猴", "虎", "狮", "熊", "狐", "狼", "猪", "鸡", "鸭", "鹅", "龟")


def _norm_kind(kind):
    """身份词归一到四类：人物 / 动物 / 道具 / 场景。

    优先查全局主体类别登记（subject_categories），再按动物词根兜底；
    「女精灵 / 女机器人 / 女外星人」在登记里是人物类，不会误归动物或退化为泛称。
    """
    k = str(kind or "")
    if _subject_registry is not None:
        info = _subject_registry.category_info(k)
        if info and info.get("kind") in ("人物", "动物", "道具", "场景"):
            return info["kind"]
    if k == "场景":
        return "场景"
    if k == "道具":
        return "道具"
    if k == "动物" or any(r in k for r in _ANIMAL_IDENT_ROOTS):
        return "动物"
    return "人物"


_NON_VOCAL_KINDS = ("场景", "道具")


SUMMARY_ACTIONS = {
    "narrative": "演绎剧情",
    "singing": "演唱",
    "singing_story": "演唱并演绎剧情",
    "instrumental": "肢体表演",
    "talking": "讲解",
    "dialogue": "交谈",
    "perform": "表演",
}


def summary_scene_phrase(action="narrative", people=None, scene_no=None):
    """摘要第①句拼装辅助：目标视频展示 <主体列表> 在 <Subject M> 中<动作短语>。

    action 传 SUMMARY_ACTIONS 的常用键时取其默认短语；传任意自然语言动作短语原文时原样使用，
    不设动作词白名单。动作链与位置写得好不好由模型按规范范式复核，不由程序判词。
    """
    key = str(action or "").strip()
    if key in SUMMARY_ACTIONS:
        phrase = SUMMARY_ACTIONS[key]
    elif key and not key.isascii():
        phrase = key.rstrip("。.")
    else:
        phrase = SUMMARY_ACTIONS["narrative"]
    who = people or "<Subject 1>"
    if scene_no is None:
        return "目标视频展示 %s 在画面中%s。" % (who, phrase)
    return "目标视频展示 %s 在 <Subject %d> 中%s。" % (who, int(scene_no), phrase)


_SUMMARY_FLOW_RE = re.compile(r"^本段共\s*(?P<n>\d+)\s*镜")


def summary_interaction_phrase(beats, max_hanzi=120):
    """摘要第②句拼装辅助：从动作拍原文压缩一句「怎么做的 / 怎么交互」概览。

    不做动词白名单筛选、不剔位置；只剥掉时间戳、台词块和说话人标记，保留动作与位置原文。
    """
    clean = []
    for b in (beats or []):
        s = re.sub(r"<d>.*?</d>", "", str(b or ""), flags=re.S)
        s = re.sub(r"^\s*At\s+\d{2}:\d{2}\.\d{3},\s*", "", s)
        s = s.replace("(S1)", "").replace("(S2)", "").replace("(S3)", "").replace("(S4)", "")
        s = s.replace("说：", "。").strip(" ，。；,;")
        parts = [p.strip() for p in re.split(r"[，,。]", s) if p.strip()]
        if parts:
            clean.append("，".join(parts[:3]))
    if not clean:
        return ""
    line = "，".join(clean[:3]) + "。"
    if len(re.findall(r"[\u4e00-\u9fff]", line)) > max_hanzi and clean:
        line = clean[0] + "。"
    return line


def summary_flow_phrase(cam="", shot_count=1, cam_list=None):
    """摘要第③句拼装辅助：仅 2 个及以上 [Shot N] 时写镜头之间怎么衔接；单镜返回空串。"""
    n = max(1, int(shot_count or 1))
    if n < 2:
        return ""
    cams = []
    for c in (cam_list if cam_list else [cam]):
        s = re.sub(r"<[^>]+>", "", str(c or "")).strip(" ，。、；")
        if s:
            cams.append(s[:24])
    if not cams:
        return "本段共 %d 镜，按分镜景别与机位顺序切镜展开。" % n
    c1, c2 = cams[0], cams[-1]
    return "本段共 %d 镜，以%s切至%s展开。" % (n, c1, c2 if c2 != c1 else c1)


_SUMMARY_TASK_PREFIX_RE = re.compile(
    r"^\[(?:reference generation|video editing|video continuation|keyframe completion"
    r"|audio reuse|audio reference)(?:\s*\+\s*[a-z ]+)*\]")


_SUB_CLAUSE = "目标视频中不需要展示字幕/字幕条/对白文字。"


_APPEARS_IN = r"(?:\[[^\]]*\](?:[、,，]\s*\[[^\]]*\])*)"


def retention_body(kind, pic, retention="人物", features=""):
    """延续分析段正文**唯一模板出口**（规范与门禁同源，全产线只调本函数）。

    官方 `full-reference-en.txt` §4：`retention_analysis` 一行一个标签，
    「preserve the meaning established in `subject_definitions`」——
    因此延续分析的保留项与主体定义逐项一致（场景行共用 `SCENE_ATTRS`）。
    2026-12-26 用户定终版：人物写「人物造型[、具体特征]、五官发型、服装配饰等全部外观完全保留」，
    不写身份词；具体特征取自资产登记的固有身体特征（如机械机体 / 巨大舒展的羽毛翅膀 / 透明蝶翼），
    「五官发型」是头部整体外观（不拆眉眼鼻口耳逐项），其余外观决定权交回 `<Picture N>`，
    不写竖瞳 / 耳后银纹 / 发色 / 肤色 / 配饰款式 / 颜色。
      · 人物（有登记特征）：`<Picture 3>中人物造型、巨大舒展的羽毛翅膀、五官发型、服装配饰等全部外观完全保留。`
      · 人物（无登记特征）：`<Picture 2>中人物造型、五官发型、服装配饰等全部外观完全保留。`
      · 场景：`<Picture 5>中场景环境、背景、空间层次、对比度、锐度与清晰度、噪点与颗粒、运动模糊、画面质感与画面中所有元素等完全保留。`
      · 道具：`<Picture 6>中道具形制、材质、颜色与配件等完全保留。`
      · 动物：`<Picture 1>中动物种类、毛色体态、五官特征等完全保留。`
    """
    if kind == "场景":
        return "<Picture %d>中%s等完全保留。" % (pic, SCENE_ATTRS)
    if kind == "道具":
        return "<Picture %d>中道具形制、材质、颜色与配件等完全保留。" % pic
    if kind == "动物":
        return "<Picture %d>中动物种类、毛色体态、五官特征等完全保留。" % pic
    ret = str(retention or "人物").strip() or "人物"
    feats = [x.strip() for x in str(features or "").split("、") if x.strip()]
    mid = ("、" + "、".join(feats)) if feats else ""
    return "<Picture %d>中人物造型%s、五官发型、服装配饰等全部外观完全保留。" % (pic, mid)


_KEEP_PERSON_BODY = (
    r"<Picture (?P<pic>\d+)>中人物造型"
    r"(?:、(?P<feat>[^。]{1,60}?))?、五官发型、服装配饰等全部外观完全保留。"
)
_PERSON_CORES = ("女人", "男人", "女子", "男子", "老人", "小孩", "男孩", "女孩")


_PRESERVED_KINDS = (
    ("人物", re.compile(
        "^<Subject (\\d+)> \\(appears in " + _APPEARS_IN + "\\): fully_preserved - "
        + _KEEP_PERSON_BODY + "$")),
    ("场景", re.compile(
        "^<Subject (\\d+)> \\(appears in " + _APPEARS_IN + "\\): fully_preserved - "
        "<Picture (?P<pic>\\d+)>中" + re.escape(SCENE_ATTRS) + "等完全保留。$")),
    ("道具", re.compile(
        "^<Subject (\\d+)> \\(appears in " + _APPEARS_IN + "\\): fully_preserved - "
        "<Picture (?P<pic>\\d+)>中道具形制、材质、颜色与配件等完全保留。$")),
    ("动物", re.compile(
        "^<Subject (\\d+)> \\(appears in " + _APPEARS_IN + "\\): fully_preserved - "
        "<Picture (?P<pic>\\d+)>中动物种类、毛色体态、五官特征等完全保留。$")),
)


_ALIAS_REF = re.compile("\\(S(\\d+)\\)")


_MEDIA_TAG_RE = re.compile(r"<\s*(?:Picture|Image|Video|Audio)\s*(\d+)\s*>", re.IGNORECASE)


def _bound_slot(ctx, n):
    """本镜局部 <Subject N> → 资产登记的全局角色槽位（无绑定时恒等）。

    剧情 MV 按本镜出场主体从 1 局部连续编号（如镜1只有男人+场景 → <Subject 1>/<Subject 2>），
    而 identity_map / retention_map / signature_features 按全局角色顺序登记
    （1 机器人 / 2 外星人 / 3 精灵 / 4 男人）。门禁通过 `subject_binding` 把局部号映回登记号，
    既保证编号连续，又不放松身份词与固有特征核验。
    """
    b = (ctx or {}).get("subject_binding") or {}
    try:
        return int(b.get(int(n), int(n)))
    except (TypeError, ValueError, AttributeError):
        return int(n)


def _audit_media_sufficiency(i, prompt, images, label="镜"):
    """把服务端 FxAiMiniMaxImageToVideoV2._validate_media_tags 搬到门禁侧。

    images: 本镜实际挂载的参考图路径列表（len = 实际图片素材数）。
    数提示词里 <Picture N> 的最大序号，> 实际图片数即报「需要 N 实际 M」。
    与服务端同口径：序号取最大值，不要求连续；本管线只挂图片，故只校验 Picture/Image。
    images 为空/None 表示调用方未提供素材清单（如纯文本门禁），此时跳过本校验。
    """
    if not images:
        return []
    need = 0
    for m in _MEDIA_TAG_RE.finditer(prompt or ""):
        tag = re.sub(r"[^A-Za-z]", "", m.group(0)).lower()
        if tag in ("picture", "image"):
            need = max(need, int(m.group(1)))
    have = len(images)
    if need > have:
        return ["%s%d 提示词引用的素材不足：图片(Picture)需要 %d 个，实际只有 %d 个"
                "（提交到服务端 FxAiMiniMaxImageToVideoV2 会被 _validate_media_tags 拦下，整集白跑）"
                % (label, i, need, have)]
    return []


def _strip_d_tags(text):
    """去掉 `<d>…</d>` 对白标签（含其中文），门禁只看标签外的正文。"""
    return re.sub("<d>.*?</d>", "", text, flags=re.S)


_ROLE_TITLE_WORDS = (
    "父亲", "母亲", "爸爸", "妈妈", "爷爷", "奶奶", "外公", "外婆",
    "儿子", "女儿", "哥哥", "姐姐", "弟弟", "妹妹", "嫂子", "姐夫", "妹夫",
    "叔叔", "婶婶", "舅舅", "姑姑", "姨夫", "姨妈", "大爷", "大娘", "大叔", "大婶",
    "阿姨", "少爷", "小姐", "先生", "女士", "夫人", "老爷", "王爷", "侯爷",
    "公子", "姑娘", "老板", "老师", "大夫", "医生", "护士", "警察", "律师",
)


_ROLE_TITLE_RE = re.compile("|".join(sorted(_ROLE_TITLE_WORDS, key=len, reverse=True)))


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


def _cn_scene_no(no):
    try:
        n = int(no)
    except (TypeError, ValueError):
        return str(no)
    digits = "零一二三四五六七八九"
    if n < 10:
        return digits[n]
    if n < 20:
        return "十" + ("" if n == 10 else digits[n % 10])
    return digits[n // 10] + "十" + ("" if n % 10 == 0 else digits[n % 10])


def render_six_segment_md(prompt, title="提示词", intro="",
                          shots=None, params=None):
    """把六段式真值渲染成短剧同款人读版 Markdown（完整版式）。

    版式（与短剧 `六段式提示词.md` 对齐，见 fxai-face-edit 07 册）：
      # 标题 → > 说明 → ## 场景 N · 简述（起止秒） → 每段 ### 段名 + 独立代码块
      → ## 本片参数 表格（params 非空时）
    唯一事实源：段名与顺序取 SEG_ORDER，中英段名由 _split_sections 归一化。
    shots: [(场景号, 简述, 起止秒), ...]；为空则不输出场景节（兼容 MV 自写分镜标题）。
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
            head = "## 场景%s" % _cn_scene_no(no)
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


def _audit_summary_strict(i, secs, ctx):
    """摘要固定格式检查（程序只查格式槽位与标签，不查动作语义与位置词表）。

    固定格式：官方任务类型方括号前缀、非空、无 <Picture> 混入、无 (Sx) 说话人号、含 <Subject N> 引用、
    无连续句号；声明 summary_slots=3 时核对三槽句数骨架（单镜 ≥2 句、多镜且含镜头衔接句时核对镜数一致）。
    ①位置+干什么、②怎么做的/流程、③多镜衔接的具体语义质量全部由模型复核判 pass/fail。
    """
    lines = _nonempty_lines(secs.get("摘要", ""))
    body = " ".join(lines)
    if not body:
        return ["镜%d 「摘要」为空——须写 `[reference generation] 目标视频展示 <主体> 在 <场景Subject> 中<干什么>。<交互/流程概览句>`" % i]
    bad = []
    if len(lines) > 1:
        bad.append("镜%d 「摘要」换行分槽——摘要一行写完，不换行" % i)
    if body.count("目标视频展示") != 1:
        bad.append("镜%d 「摘要」「目标视频展示」须且只须出现一次，后续直接接续流程不复读前缀" % i)
    _prefix = _SUMMARY_TASK_PREFIX_RE.match(body)
    if not _prefix:
        bad.append("镜%d 「摘要」缺任务类型方括号前缀（如 `[reference generation]`）" % i)
    if "。。" in body:
        bad.append("镜%d 「摘要」出现连续句号「。。」" % i)
    if "<Picture" in body:
        bad.append("镜%d 「摘要」出现 <Picture> 标签——参考图编号只在「主体定义」写" % i)
    if _ALIAS_REF.search(body):
        bad.append("镜%d 「摘要」出现 (Sx) 说话人编号——(Sx) 只在详细描述开口处出现" % i)
    if not re.search(r"<Subject \d+>", body):
        bad.append("镜%d 「摘要」缺 <Subject N> 主体引用" % i)
    if (ctx or {}).get("summary_slots") == 3:
        _sents = [s.strip() for s in body.split("。") if s.strip()]
        _tail = [s for s in _sents[1:] if s != _SUB_CLAUSE.rstrip("。")
                 and "作为原声音频" not in s and "歌声为画外演唱" not in s
                 and "纯器乐" not in s and "不演唱" not in s
                 and "画面保持干净" not in s and "字幕与字幕条留空" not in s]
        if len(_tail) < 1:
            bad.append("镜%d 「摘要」三槽骨架缺句——除第①句场景动作句外还须有第②句交互/流程概览句" % i)
        _n_shots = len(set(re.findall(r"^\[Shot\s*(\d+)\]", secs.get("详细描述", ""), re.M)))
        for _s in _tail:
            _m = _SUMMARY_FLOW_RE.match(_s + "。")
            if _m:
                if int(_m.group(1)) != _n_shots:
                    bad.append("镜%d 「摘要」镜头衔接句写「共 %s 镜」与详细描述实际 %d 个 [Shot N] 不符" % (i, _m.group(1), _n_shots))
                if _n_shots < 2:
                    bad.append("镜%d 「摘要」单 [Shot 1] 无镜头之间衔接，不写镜头衔接句" % i)
    return bad


def _audit_subject_presence(i, secs, ctx):
    """🔴 本镜主体「定义即三段全在场」硬门禁（2026-12-24 用户定，入口执行链）。

    主体定义里的每个 `<Subject N>` 必须在「摘要」「延续分析」「详细描述」三段中
    全部出现，任何一段缺失即判错；反向也不许三段引用未定义的主体。
      · 只有本镜出场的主体才写进主体定义（不露面就不定义，禁止「定义了却没戏份」）；
      · 摘要 / 延续分析 / 详细描述三段的 `<Subject N>` 集合须与主体定义完全一致；
      · 延续分析 `(appears in [Shot ...])` 的镜号集合须与详细描述实际出场镜号一致。
    `<Audio N>` 不参与本判据（音频引用无需写进摘要）。
    """
    bad = []
    tags = lambda s: set(int(x) for x in re.findall(r"<Subject\s*(\d+)\s*>", s or ""))
    defs = tags(secs.get("主体定义", ""))
    keeps = tags(secs.get("延续分析", ""))
    summ = tags(secs.get("摘要", ""))
    detail = secs.get("详细描述", "") or ""
    det = tags(detail)
    # 按详细描述分镜块统计每个主体的实际出场镜号
    parts = re.split(r"(\[Shot\s*\d+\])", detail)
    shot_of = {}
    cur = None
    for part in parts:
        m = re.match(r"^\[Shot\s*(\d+)\]$", part.strip())
        if m:
            cur = int(m.group(1))
            continue
        if cur is not None:
            for n in tags(part):
                shot_of.setdefault(n, set()).add(cur)
    kind_of = {}
    for ln in _nonempty_lines(secs.get("延续分析", "")):
        sm = re.match(r"^<Subject\s*(\d+)\s*>", ln)
        if not sm:
            continue
        for k, rgx in _PRESERVED_KINDS:
            if rgx.match(ln):
                kind_of[int(sm.group(1))] = k
                break
    scene_nums = {n for n, k in kind_of.items() if k == "场景"}
    # 若未从延续分析判出场景，则按主体定义「是 <Picture N> 中的场景」兜底
    for ln in _nonempty_lines(secs.get("主体定义", "")):
        m = re.match(r"^<Subject\s*(\d+)\s*>\s*是\s*<Picture\s*\d+\s*>\s*中的场景(?:[，,].*)?。$", ln)
        if m:
            scene_nums.add(int(m.group(1)))
    for name, got in (("摘要", summ), ("延续分析", keeps), ("详细描述", det)):
        miss = sorted(defs - got)
        extra = sorted(got - defs)
        if miss or extra:
            bad.append(
                "镜%d 「主体定义」与「%s」主体集合不一致（定义 %s / %s %s）——"
                "主体定义中每个 <Subject N> 必须在摘要、延续分析、详细描述三段中都存在，"
                "且三段不得引用未定义主体（缺：%s；多：%s；<Audio N> 除外）"
                % (i, name,
                   ",".join(str(n) for n in sorted(defs)) or "无",
                   name, ",".join(str(n) for n in sorted(got)) or "无",
                   ", ".join("<Subject %d>" % n for n in miss) or "无",
                   ", ".join("<Subject %d>" % n for n in extra) or "无"))
    all_shots = set(int(x) for x in re.findall(r"\[Shot\s*(\d+)\]", detail))
    for ln in _nonempty_lines(secs.get("延续分析", "")):
        sm = re.match(r"^<Subject\s*(\d+)\s*>\s*\(appears in ([^)]*)\):", ln)
        if not sm:
            continue
        n = int(sm.group(1))
        want = set(int(x) for x in re.findall(r"\[Shot\s*(\d+)\]", sm.group(2)))
        got = all_shots if n in scene_nums else shot_of.get(n, set())
        if want != got:
            bad.append("镜%d 「延续分析」<Subject %d> 写 appears in %s，"
                       "但详细描述实际出场镜号为 %s——须与实际出场一致"
                       % (i, n, ",".join("[Shot %d]" % x for x in sorted(want)) or "无",
                          ",".join("[Shot %d]" % x for x in sorted(got)) or "无"))
    return bad


_PATTERN_ALIAS = {
    "dialogue": "dialogue", "对话": "dialogue", "对话式": "dialogue", "对手戏": "dialogue",
    "anchor": "anchor", "直播": "anchor", "直播式": "anchor", "主播": "anchor", "双主播": "anchor",
    "narration": "narration", "讲解": "narration", "讲解式": "narration", "口播": "narration",
}


def norm_pattern(p):
    """范式归一化；未知值按默认 dialogue（fail-safe：旧脚本行为不变）。"""
    return _PATTERN_ALIAS.get(str(p or "").strip().lower(), "dialogue")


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


_STRUCT_SUBJ_DEF_RE = re.compile(
    r"^<Subject\s*(\d+)\s*>\s*是\s*<Picture\s*(\d+)\s*>\s*中的(.+?)"
    r"(?:，包括" + re.escape(SCENE_ATTRS) + r")?[。.]?\s*$")


_STRUCT_RETAIN_RE = re.compile(r"^<Subject\s*(\d+)\s*>\s*\(appears in [^)]+\):\s*fully_preserved\s*-\s*(.+?)\s*$")


def _audit_subject_identity_lock(i, secs, ctx, label="镜"):
    """主体定义与延续分析必须复用角色资产登记的类型词与关键形态特征（入口硬判据）。

    2026-12-26 用户定：主体定义只描述人物特征（身体上与普通人的差异，如机械机体 /
    巨大舒展的羽毛翅膀 / 透明蝶翼 / 猫耳 / 鱼尾），中心语用「女人 / 男人」，
    不写「女性创作者 / 职场精英 / 护理者 / 精灵 / 天使」这类身份词；
    延续分析写「人物造型[、具体特征]、五官发型、服装配饰等全部外观完全保留」，
    不写身份，<Picture M> 编号与主体定义绑定一致。
    """
    bad = []
    defs = secs.get("主体定义", "")
    rets = secs.get("延续分析", "")
    idents, pics = {}, {}
    for ln in defs.splitlines():
        m = _STRUCT_SUBJ_DEF_RE.match(ln.strip())
        if m:
            n = int(m.group(1))
            pics[n] = int(m.group(2))
            idents[n] = m.group(3).strip().rstrip("。.")
    rmap = {}
    for ln in rets.splitlines():
        m = _STRUCT_RETAIN_RE.match(ln.strip())
        if m:
            rmap[int(m.group(1))] = m.group(2).strip()
    feats = (ctx or {}).get("signature_features") or {}
    for n, ident in idents.items():
        slot = _bound_slot(ctx, n)
        if _norm_kind(ident) != "人物":
            continue
        if not any(ident.endswith(core) for core in _PERSON_CORES):
            bad.append("%s%d 「主体定义」<Subject %d> 写了身份词「%s」——"
                       "主体定义只写人物特征与性别中心语（女人 / 男人），"
                       "如「女人」「带巨大舒展的羽毛翅膀的女人」「机械机体女人」，身份词一律不写"
                       % (label, i, n, ident))
        want_feats = [x.strip() for x in str(feats.get(slot) or "").split("、") if x.strip()]
        if want_feats and not any(f in ident for f in want_feats):
            bad.append("%s%d 「主体定义」<Subject %d>「%s」缺登记的固有特征「%s」——"
                       "须把身体特征写进主体定义" % (label, i, n, ident, "、".join(want_feats)))
        line = rmap.get(n)
        if line is None:
            bad.append("%s%d 「延续分析」缺 <Subject %d> 沿用行——主体定义写了「%s」，"
                       "延续分析须用「人物造型」模板锁定" % (label, i, n, ident))
            continue
        m = re.match(r"^" + _KEEP_PERSON_BODY + r"$", line)
        if not m:
            bad.append("%s%d 「延续分析」<Subject %d> 不符合人物造型模板（%s…）——"
                       "延续分析须逐字照抄 `<Picture N>中人物造型[、具体特征]、五官发型、服装配饰等全部外观完全保留。`"
                       % (label, i, n, line[:30]))
            continue
        got_feats = [x.strip() for x in (m.group("feat") or "").split("、") if x.strip()]
        if feats and (any(x not in got_feats for x in want_feats) or any(x not in want_feats for x in got_feats)):
            bad.append("%s%d 「延续分析」<Subject %d> 具体特征与资产登记「%s」不一致（写成「%s」）——"
                       "须照抄登记的固有特征，不遗漏、不自造"
                       % (label, i, n, "、".join(want_feats) or "（无）", "、".join(got_feats) or "（无）"))
        if int(m.group("pic")) != pics.get(n):
            bad.append("%s%d 「延续分析」<Subject %d> 写「<Picture %s>」，"
                       "但主体定义绑定的是 <Picture %s>——编号须与主体定义一致"
                       % (label, i, n, m.group("pic"), pics.get(n)))
    return bad


_TEN_SHOT_SIZES = ("大远景", "远景", "全景", "中全景", "中景", "中近景", "近景", "特写", "大特写")
_TEN_CAMERAS = ("低机位", "贴地", "仰角", "微仰角", "俯视", "航拍", "越肩", "前景", "纵深",
                "正面", "侧面", "背面", "齐胸", "平视", "环绕机位", "推轨")
_TEN_MOVES = ("向上摇升", "向下摇落", "推近", "拉远", "横移", "侧移跟拍", "贴地推进",
              "横向漂移", "持续慢推", "环绕漂移", "航拍下降", "平稳跟随", "上摇", "下摇",
              "固定机位", "镜头自")
_TEN_INERTIA = ("发丝", "头发", "衣摆", "衣角", "裙摆", "袖口", "流苏", "纱带", "羽毛",
                "白羽", "羽翼", "狐尾", "尾巴", "耳尖", "发尾", "衣料", "外套下摆")
_TEN_LIGHT = ("光", "影", "冷", "暖", "亮", "暗", "反射", "折射", "逆光", "景深",
              "光斑", "光带", "柔光", "高光", "阴影")
_TEN_GAZE = ("看着", "盯着", "目光", "眼神", "嘴角", "眉心", "脸", "视线", "神情")

# 2026-12-26 用户定：内置解说的 [Shot 2] 是「配音镜头（画外隐藏镜头 / 背景镜头）」，
# 镜头本身即画外镜头；台词行直接「说」，不写「画外音说」/「不生成可见画面」。
_VO_SHOT_MARKERS = ("配音镜头", "背景镜头", "画外隐藏镜头", "画面外隐藏镜头")


def _is_vo_shot_body(body):
    return "在画面外" in body and any(m in body for m in _VO_SHOT_MARKERS)


def _audit_fourview_refs(i, label, secs, ctx):
    """人物参考图必须是四视图资产（charview/*.png），不得用纯头像 avatar/000.png 顶替。

    02 册多参考 Ref2VA 要求「人物四视图 + 独立场景图」；纯头像缺少体型与服装，
    会把白底头像顶成首帧。仅当调用方显式 require_fourview=True 时启用（广告 / MV / 短剧共用）。
    """
    if not (ctx or {}).get("require_fourview"):
        return []
    images = (ctx or {}).get("images") or []
    if not images:
        return []
    bad = []
    for ln in _nonempty_lines(secs.get("主体定义", "")):
        m = _STRUCT_SUBJ_DEF_RE.match(ln)
        if not m:
            continue
        n, pic, ident = int(m.group(1)), int(m.group(2)), m.group(3).strip().rstrip("。.")
        if _norm_kind(ident) == "场景" or ident == "场景" or pic > len(images):
            continue
        ref = str(images[pic - 1] or "").strip().replace("\\", "/")
        if not ref.startswith("charview/"):
            bad.append("%s%d 「主体定义」<Subject %d> 绑定的人物参考图「%s」不是四视图"
                       "（charview/*.png）——Ref2VA 多参考须用四视图，纯头像/头像槽会污染首帧"
                       % (label, i, n, ref))
    return bad


def _audit_ten_book_detail(i, label, secs, ctx):
    """10 册详细描述可数事实门禁：触发词行 / 风格句 / 首帧实景 / 八要素 / 详细度下限 / 配音镜头。

    只查可数事实与固定槽位，不判语义好坏（语义仍由 model_review_gate 按规范全文复核）。
    """
    if not (ctx or {}).get("require_ten_book"):
        return []
    bad = []
    detail = secs.get("详细描述", "") or ""
    lines = _nonempty_lines(detail)
    if (ctx or {}).get("ban_trigger_words"):
        for tw in ("camera motion", "prfight2", "prfin1"):
            if re.search(r"^\s*%s\b" % re.escape(tw), detail, re.M):
                bad.append("%s%d 「详细描述」出现 LoRA 触发词「%s」——本产线未挂载任何相机/打斗 LoRA，"
                           "触发词行须全部去掉，首行直接写风格句" % (label, i, tw))
        if lines and not lines[0].startswith("[Shot"):
            if not re.search(r"[\u4e00-\u9fff]", lines[0]):
                bad.append("%s%d 「详细描述」首行须写可拍事实风格句（景别/机位 + 光位 + 影调 + 质感）" % (label, i))
        if len(lines) >= 2 and not lines[1].startswith("[Shot 1]"):
            bad.append("%s%d 「详细描述」第二行须以 [Shot 1] 起手（无触发词行时风格句占首行）" % (label, i))
    elif (ctx or {}).get("require_camera_motion"):
        if not lines or lines[0] != "camera motion":
            bad.append("%s%d 「详细描述」首行须独占触发词 `camera motion`（02 册 / 10 册五·5），当前为「%s…」"
                       % (label, i, lines[0][:24] if lines else "空"))
        if len(lines) < 2 or not re.search(r"[\u4e00-\u9fff]", lines[1]):
            bad.append("%s%d 「详细描述」第二行须写可拍事实风格句（景别/机位 + 光位 + 影调 + 质感）" % (label, i))
    if (ctx or {}).get("require_first_frame"):
        if "画面第一帧" not in detail or "实景" not in detail:
            bad.append("%s%d 「详细描述」缺首帧实景钉死句——须写「画面第一帧就是 <Subject N> 的实景：…」"
                       "（02 册 3.2.2 首帧污染 / 10 册五·5）" % (label, i))
    visible = []
    for k, body in enumerate(re.split(r"\[Shot\s*\d+\]", detail)[1:], 1):
        if _is_vo_shot_body(body):
            continue  # 配音镜头（画外隐藏镜头），不参与可见画面八要素
        visible.append((k, body))
    if not visible:
        bad.append("%s%d 「详细描述」没有可见画面镜——须至少保留 [Shot 1] 画面描述" % (label, i))
    for k, body in visible:
        miss = []
        if not re.search(r"\d{1,3}\s*mm", body):
            miss.append("焦段(\\d+mm)")
        if not any(x in body for x in _TEN_SHOT_SIZES):
            miss.append("景别")
        if not any(x in body for x in _TEN_CAMERAS):
            miss.append("机位/视角")
        if not any(x in body for x in _TEN_MOVES):
            miss.append("运镜起止")
        if not any(x in body for x in _TEN_INERTIA):
            miss.append("附属物惯性")
        if not any(x in body for x in _TEN_LIGHT):
            miss.append("光影/特效质感")
        if not any(x in body for x in _TEN_GAZE):
            miss.append("视线/神态落点")
        if miss:
            bad.append("%s%d 「详细描述」[Shot %d] 缺 10 册八要素：%s——补可拍细节，不写空话"
                       % (label, i, k, "、".join(miss)))
    min_chars = int((ctx or {}).get("detail_min_chars") or 0)
    if min_chars:
        n_hanzi = len(re.findall(r"[\u4e00-\u9fff]", _strip_d_tags(detail)))
        if n_hanzi < min_chars:
            bad.append("%s%d 「详细描述」中文 %d 字 < 10 册详细度下限 %d 字——"
                       "按八要素写足「起→过程→收」与因果接力链"
                       % (label, i, n_hanzi, min_chars))
    # 10 册五·运镜动词白名单 + 28 册四·禁令：情态副词 / 嘴部自指 / 导演备注
    for adv in ("缓缓", "徐徐", "微微", "猛地", "突然", "骤然", "顿时"):
        if adv in detail:
            bad.append("%s%d 「详细描述」出现情态副词「%s」——改用中性运镜动词＋可观察起止落点（10 册 / 28 册）"
                       % (label, i, adv))
    for meta in ("为下一镜", "给下一镜", "不留空镜", "为后期片尾定版留出"):
        if meta in detail:
            bad.append("%s%d 「详细描述」出现导演备注「%s」——只写画面正在发生的事，不写交代理由与构图说明（28 册四）"
                       % (label, i, meta))
    if "嘴角" in detail or "嘴角" in (secs.get("摘要", "") or ""):
        bad.append("%s%d 出现嘴部自指「嘴角」——28 册四禁嘴部自指，情绪与状态用可见物理动作表达" % (label, i))
    bad.extend(_audit_segment_timeline(i, secs.get("详细描述") or "",
                                       float((ctx or {}).get("segment_seconds") or 0), label))
    if (ctx or {}).get("require_offscreen_shot"):
        parts = re.split(r"(\[Shot\s*\d+\])", detail)
        off = None
        for j, part in enumerate(parts):
            if re.match(r"^\[Shot\s*(\d+)\]$", part.strip()):
                nxt = parts[j + 1] if j + 1 < len(parts) else ""
                if any(m in nxt for m in _VO_SHOT_MARKERS):
                    off = (int(part.strip()[6:-1]), nxt)
        if off is None:
            bad.append("%s%d 配音台词须单列 [Shot 2] 配音镜头（写「配音镜头（画外隐藏镜头），<Subject N> 在画面外。」）"
                       % (label, i))
        else:
            no, body = off
            if no != 2 or "在画面外" not in body:
                bad.append("%s%d 配音镜头须为 [Shot 2]，并写明「配音镜头（画外隐藏镜头），<Subject N> 在画面外。」"
                           % (label, i))
            for banned_meta in ("不生成可见画面", "镜头外独立镜头", "画外音说"):
                if banned_meta in body:
                    bad.append("%s%d 配音镜头不写「%s」——镜头本身即画外镜头，台词行直接「说」"
                               % (label, i, banned_meta))
            head = detail.split("[Shot 2]")[0]
            if re.search(r"^\s*At \d{2}:\d{2}\.\d{3},.*<d>", head, re.M):
                bad.append("%s%d 配音台词混入 [Shot 1] 画面镜——须单列 [Shot 2]" % (label, i))
    return bad


def _audit_structural_one(i, label, secs, ctx):
    """确定性结构硬校验（2026-12-23 用户定稿）——程序只做可数事实，不判语义。

    语义判据（可拍性、动作链、白名单句式、风格句、视线、场景、运镜、重复拍……）
    全部由「规范全文 + 模型复核」承担，见 `model_review_gate.py`；
    本函数只核对标签、编号、成对闭合、段落槽位这些程序能确定完成的本地事实。
    """
    bad = []
    defs = secs.get("主体定义", "")
    subj_nums, pic_nums = [], []
    for ln in defs.splitlines():
        m = _STRUCT_SUBJ_DEF_RE.match(ln.strip())
        if m:
            subj_nums.append(int(m.group(1)))
            pic_nums.append(int(m.group(2)))
    if len(subj_nums) != len(set(subj_nums)):
        bad.append("%s%d 主体定义 <Subject> 编号重复：%s" % (label, i, subj_nums))
    if len(pic_nums) != len(set(pic_nums)):
        bad.append("%s%d 主体定义 <Picture> 编号重复：%s" % (label, i, pic_nums))
    # 🔴 2026-12-24 用户定：本镜 <Subject N> / <Picture N> 必须从 1 连续编号到 K，不得跳号。
    # 全局角色编号只允许出现在上游分镜剧本；转换成 H3 提示词时按本镜出场主体从 1 重排，
    # 参考图同步裁剪。跳号会让「镜1只有一个男人却写 <Subject 4>/<Subject 5>」漏过门禁。
    if subj_nums and sorted(subj_nums) != list(range(1, max(subj_nums) + 1)):
        bad.append("%s%d 主体定义 <Subject> 编号跳号（当前 %s）——"
                   "本镜只列实际出场主体，须从 1 连续编号到 %d；"
                   "按本镜出场顺序局部重编号，并同步裁剪参考图"
                   % (label, i, sorted(subj_nums), len(subj_nums)))
    if pic_nums and sorted(pic_nums) != list(range(1, max(pic_nums) + 1)):
        bad.append("%s%d 主体定义 <Picture> 编号跳号（当前 %s）——须从 1 连续编号到 %d"
                   % (label, i, sorted(pic_nums), len(pic_nums)))
    if sorted(subj_nums) != sorted(pic_nums):
        bad.append("%s%d 主体定义 <Subject> 与 <Picture> 编号未一一对应：%s vs %s"
                   % (label, i, sorted(subj_nums), sorted(pic_nums)))
    defined_subjs = set(subj_nums)
    detail = secs.get("详细描述", "")
    marks = [int(x) for x in re.findall(r"\[Shot\s*(\d+)\]", detail)]
    if marks and marks != list(range(1, max(marks) + 1)):
        bad.append("%s%d 「详细描述」[Shot N] 编号须从 [Shot 1] 起连续递增、不跳号不重号（当前 %s）"
                   % (label, i, marks))
    for k, body in enumerate(re.split(r"\[Shot\s*\d+\]", detail)[1:], 1):
        if not re.search(r"[\u4e00-\u9fff]", body):
            bad.append("%s%d 「详细描述」[Shot %d] 块无中文内容——每镜镜头块须写实际描述，不得留空壳"
                       % (label, i, k))
    for name in SEG_ORDER:
        if name == "主体定义":
            continue
        body = secs.get(name, "")
        if name == "详细描述" and "<Picture" in body:
            bad.append("%s%d 「详细描述」正文出现 <Picture> 标签——正文只认 <Subject>，"
                       "参考图绑定只在「主体定义」段" % (label, i))
        for m in re.finditer(r"<Subject\s*(\d+)\s*>", body):
            n = int(m.group(1))
            if n not in defined_subjs:
                bad.append("%s%d 「%s」引用了未定义的 <Subject %d>——主体定义只列 %s"
                           % (label, i, name, n, sorted(defined_subjs) or "无"))
                break
        n_open = body.count("<d>")
        n_close = body.count("</d>")
        if n_open != n_close:
            bad.append("%s%d 「%s」<d> 标签未成对闭合（开 %d / 闭 %d）"
                       % (label, i, name, n_open, n_close))
        for ln in body.splitlines():
            if "<d>" not in ln:
                continue
            if not re.match(r"^\s*At \d{2}:\d{2}\.\d{3},", ln):
                bad.append("%s%d 「%s」台词行未以 `At MM:SS.mmm,` 起头（%s…）"
                           % (label, i, name, ln.strip()[:24]))
            if ln.count("<d>") > 1:
                bad.append("%s%d 「%s」一行内塞了 %d 句台词，违反一拍一行"
                           % (label, i, name, ln.count("<d>")))
            if "<d>[Chinese]" not in ln:
                bad.append("%s%d 「%s」<d> 缺语言标签 [Chinese]（%s…）"
                           % (label, i, name, ln.strip()[:24]))
    return bad


def _audit_segment_timeline(i, detail, seg_len, label="段"):
    """H3 每段独立相对时间轴校验：首锚 00:00.000 起、单调递增、不超本段时长。

    每个 H3 生成段是独立生成单元，禁止把全片连续绝对时间写进各段提示词。
    seg_len <= 0 表示调用方未提供本段时长，由 enforce_h3_conversion fail-closed 拦截。
    """
    bad = []
    if seg_len <= 0:
        return bad
    ats = [int(m.group(1)) * 60 + int(m.group(2)) + int(m.group(3)) / 1000.0
           for m in re.finditer(r"(?m)^\s*At (\d{2}):(\d{2})\.(\d{3}),", detail or "")]
    if not ats:
        return bad
    if abs(ats[0]) > 0.001:
        bad.append("%s%d 时间锚点须从 00:00.000 起（每段独立），当前首个 At %.3fs" % (label, i, ats[0]))
    for a, b in zip(ats, ats[1:]):
        if b < a - 0.001:
            bad.append("%s%d 时间锚点非递增：%.3fs → %.3fs" % (label, i, a, b))
    over = [x for x in ats if x > seg_len + 0.02]
    if over:
        bad.append("%s%d 时间锚点 %.3fs 超出本段时长 %.3fs（每段独立，不写全片连续时间）"
                   % (label, i, max(over), seg_len))
    return bad


def _audit_six_segment_one(i, prompt, label, ctx, forbidden_names=None, allow_chinese=True):
    """六段式单条固定格式校验核心（短剧 / MV / 口播 / 剧情 MV 共用）。

    程序只核固定格式与可数事实：六段段名与顺序、<Subject>/<Picture> 编号连续一一对应、
    标签引用范围、<d> 成对闭合与 [Chinese] / At 行首 / 一行一句、延续分析固定模板行、
    三段主体集合一致、媒体标签数不超挂载数、角色真名/裸代词标签化、非台词段中文落笔。
    一切语义质量（完整动作链、位置与过程、物理现象情绪表达、摘要三槽内容、场景动态）
    均交 model_review_gate 由大模型按规范范式判 pass/fail。
    """
    bad = []
    secs, idx = _split_sections(prompt)
    miss = [h for h in SEG_ORDER if h not in idx]
    if miss:
        bad.append("%s%d 六段不全，缺：%s（顺序应为 %s）"
                   % (label, i, "、".join(miss), " → ".join(SEG_ORDER)))
        return bad
    if [idx[h] for h in SEG_ORDER] != sorted(idx[h] for h in SEG_ORDER):
        got = sorted(SEG_ORDER, key=lambda h: idx[h])
        bad.append("%s%d 六段顺序不对：当前 %s，应为 %s"
                   % (label, i, " → ".join(got), " → ".join(SEG_ORDER)))
    ctx = dict(ctx or {})
    ctx["summary_text"] = secs.get("摘要", "")
    ctx["subjects"] = {}
    for _ln in secs.get("主体定义", "").splitlines():
        _sm = re.match(r"^<Subject\s*(\d+)\s*>\s*是\s*<Picture\s*(\d+)\s*>", _ln.strip())
        if _sm:
            ctx["subjects"][int(_sm.group(1))] = int(_sm.group(2))
    bad.extend(_audit_summary_strict(i, secs, ctx))
    bad.extend(_audit_structural_one(i, label, secs, ctx))
    bad.extend(_audit_retention(i, secs.get("延续分析", ""), ctx))
    bad.extend(_audit_subject_presence(i, secs, ctx))
    bad.extend(_audit_subject_identity_lock(i, secs, ctx, label=label))
    bad.extend(_audit_fourview_refs(i, label, secs, ctx))
    bad.extend(_audit_ten_book_detail(i, label, secs, ctx))
    bad.extend(_audit_no_character_names(i, secs, ctx, forbidden_names))
    detail_body = secs.get("详细描述") or ""
    if not re.search(r"\[Shot\s*\d+\]", detail_body):
        bad.append("%s%d 「详细描述」缺 [Shot 1] 镜头标记" % (label, i))
    for name in ("摘要", "详细描述", "整体音效", "非叙事音乐"):
        body = _strip_d_tags(secs.get(name) or "").strip()
        if name == "详细描述":
            parts = re.split(r"\[Shot\s*\d+\]", body, maxsplit=1)
            body = parts[1].strip() if len(parts) > 1 else ""
        if body and not re.search(r"[\u4e00-\u9fff]", body):
            bad.append("镜%d 「%s」段须用中文按公共规范 28 册语法句式落笔，不采用英文四段写法" % (i, name))
    return bad


def _path_subject_ctx(project, images):
    """按参考图路径（非角色名）读项目主体登记，返回局部编号→身份词/延续词/固有特征。"""
    import json as _json
    import os as _os
    ctx = {"identity_map": {}, "retention_map": {}, "signature_features": {}}
    if not project or not images:
        return ctx
    reg_file = _os.path.join(project, "assets", "主体登记", "主体类别.json")
    try:
        reg = (_json.load(open(reg_file, encoding="utf-8")) or {}).get("subjects") or {}
    except Exception:
        return ctx
    chars_file = _os.path.join(project, "assets", "人物清单.json")
    try:
        chars = _json.load(open(chars_file, encoding="utf-8")) or {}
    except Exception:
        chars = {}
    by_ref = {}
    for item in chars.values():
        if isinstance(item, dict):
            r = item.get("server_rel") or item.get("ref")
            if r:
                by_ref[r] = item
    for n, ref in enumerate(images, 1):
        key = str(ref or "").strip()
        e = reg.get(key) or {}
        if e.get("identity"):
            ctx["identity_map"][n] = e["identity"]
        if e.get("retention"):
            ctx["retention_map"][n] = e["retention"]
        item = by_ref.get(key) or {}
        feat = str(item.get("signature_features") or "").strip() or str(item.get("特征") or "").strip()
        if feat:
            ctx["signature_features"][n] = feat
    return ctx


def audit_short_drama_six_segment(shots, allow_chinese=True, forbidden_names=None,
                                  strict_binding=True, pattern="dialogue", with_advice=False,
                                  gender_map=None, require_prop_ref=False,
                                  identity_map=None, retention_map=None, signature_features=None,
                                  summary_action=None, summary_slots=3, registry_root=None,
                                  require_fourview=False, require_ten_book=False,
                                  require_camera_motion=False, require_first_frame=False,
                                  detail_min_chars=0, require_offscreen_shot=False,
                                  ban_trigger_words=True, segment_seconds=0):
    """短剧六段式固定格式门禁入口，返回违规列表（空列表 = 通过）。语义由模型复核终检。"""
    bad = []
    for i, s in enumerate(shots, 1):
        prompt = (s.get("prompt") or "") if isinstance(s, dict) else ""
        if not prompt.strip():
            continue
        ctx = {"scene_elements": s.get("scene_elements") if isinstance(s, dict) else None,
               "images": s.get("images") if isinstance(s, dict) else None,
               "pattern": norm_pattern((s.get("pattern") if isinstance(s, dict) else None) or pattern),
               "summary_action": (s.get("summary_action") if isinstance(s, dict) else None) or summary_action,
               "summary_slots": (s.get("summary_slots") if isinstance(s, dict) else None) or summary_slots,
               "gender_map": gender_map,
               "identity_map": identity_map,
               "retention_map": retention_map,
               "signature_features": signature_features,
               "require_fourview": require_fourview,
               "require_ten_book": require_ten_book,
               "require_camera_motion": require_camera_motion,
               "require_first_frame": require_first_frame,
               "detail_min_chars": detail_min_chars,
               "require_offscreen_shot": require_offscreen_shot,
               "ban_trigger_words": ban_trigger_words,
               "segment_seconds": segment_seconds}
        if registry_root:
            pctx = _path_subject_ctx(registry_root, ctx["images"])
            if pctx["identity_map"]:
                ctx["identity_map"] = pctx["identity_map"]
                ctx["retention_map"] = pctx["retention_map"]
                ctx["signature_features"] = pctx["signature_features"]
        bad.extend(_audit_six_segment_one(i, prompt, "镜", ctx,
                                          forbidden_names=forbidden_names,
                                          allow_chinese=allow_chinese))
        bad.extend(_audit_media_sufficiency(i, prompt, ctx["images"], label="镜"))
    if strict_binding:
        bad.extend(_audit_cross_shot_binding(shots))
    return bad


CONVERSION_REVIEW_ID = {
    "narrative": "mv_prompt",
    "audio_driven": "audio_prompt",
    "drama": "short_drama_prompt",
}


def load_conversion_rules():
    """加载 H3 转换规则全文（唯一事实源在技能包，不在产线侧另存副本）。"""
    import hashlib
    try:
        from load_h3_spec import get as _h3_get
        from film_spec_data import SPEC as _fsd_spec
        h3_main = str(_h3_get() or "").strip()
        film28 = str(_fsd_spec.get("28") or "").strip()
    except Exception as e:
        raise RuntimeError("H3 转换规则加载失败（fail-closed）：%s" % e)
    if not h3_main or not film28:
        raise RuntimeError("H3 转换规则为空（H3 主规范 / 公共规范 28 册），fail-closed")
    return {"h3_main": h3_main, "film_28": film28,
            "fingerprint": hashlib.sha256((h3_main + "\n" + film28).encode("utf-8")).hexdigest()[:16]}


# H3 全产线（广告 / 短剧 / 剧情 MV / 唱歌 MV / 数字人口播 …）共用的转换门禁口径。
# 不按产线分叉：任何走 H3 转换节点的视频生成，都受同一套固定格式与资产约定约束。
H3_COMMON_GATE = {
    "ban_trigger_words": True,     # 当前无 Camera Motion / Combat LoRA 挂载，触发词行一律不写
    "require_fourview": True,      # 人物参考一律四视图 charview/*.png，纯头像会污染首帧
    "require_ten_book": True,      # 10 册八要素 / 首帧实景 / 详细度下限
    "require_first_frame": True,
    "detail_min_chars": 600,
    "summary_slots": 3,
}


def enforce_h3_conversion(prompts, *, project=None, review_id=None, inputs=None,
                          spec_files=None, short_drama=False, shots=None,
                          require_review=True, raise_on_fail=True, **gate_kwargs):
    """全管线公共的「H3 转换 → 规则加载 → 门禁验收」唯一出口。

    prompts: list[str] 或 list[dict{prompt}]（short_drama=True 时也可直接传 shots）。
    project: 项目根目录，模型复核证据落 <project>/.workbuddy/模型复核/<review_id>/。
    review_id: 不传按 profile 自动分配（narrative→mv_prompt / audio_driven→audio_prompt /
      drama→short_drama_prompt），各产线证据互不覆盖。
    inputs: 复核输入文件；不传时由本出口把本次 prompts 统一落盘为输入单元，杜绝漏喂。
    require_review: 默认 True；False 仅供确定性自检，不进入提交链路。
    raise_on_fail: 默认 True，任一门禁不过即抛错阻断提交。
    """
    rules = load_conversion_rules()
    profile = gate_kwargs.pop("profile", "drama")
    for k, v in H3_COMMON_GATE.items():
        gate_kwargs.setdefault(k, v)
    bad = []
    seg_arg = gate_kwargs.get("segment_seconds", 0)
    seg_provided = bool(seg_arg) if not isinstance(seg_arg, (list, tuple)) else all(float(x or 0) > 0 for x in seg_arg)
    if isinstance(seg_arg, (list, tuple)):
        seg_list = [float(x or 0) for x in seg_arg]
        if len(seg_list) != len(prompts):
            bad.append("H3 每段独立时间轴缺段长：提示词 %d 段与段长 %d 项不一致"
                       % (len(prompts), len(seg_list)))
        else:
            for i, (p, sl) in enumerate(zip(prompts, seg_list), 1):
                _txt = (p.get("prompt") or "") if isinstance(p, dict) else (p or "")
                _secs, _ = _split_sections(_txt)
                bad.extend(_audit_segment_timeline(i, _secs.get("详细描述") or "", sl, "段"))
        gate_kwargs["segment_seconds"] = 0
    if short_drama:
        bad.extend(audit_short_drama_six_segment(
            shots if shots is not None else prompts, **gate_kwargs))
    else:
        bad.extend(audit_ref2va_six_segment(prompts, **gate_kwargs))
    if not seg_provided:
        has_anchor = any(re.search(
            r"(?m)^\s*At \d{2}:\d{2}\.\d{3},",
            (p.get("prompt") or "") if isinstance(p, dict) else (p or "")) for p in prompts)
        if has_anchor:
            bad.append("H3 独立生成段含时间锚但缺 segment_seconds（每段独立时间轴须给本段时长，fail-closed）")
    if require_review:
        if not project:
            bad.append("H3 转换层模型复核缺 project（fail-closed，须传项目根目录）")
        else:
            from model_review_gate import require_model_review as _require_review
            rid = review_id or CONVERSION_REVIEW_ID.get(profile, "short_drama_prompt")
            ins = list(inputs or [])
            if not ins:
                rd = _os.path.join(project, ".workbuddy", "模型复核", rid)
                if not _os.path.isdir(rd):
                    _os.makedirs(rd, exist_ok=True)
                dump = _os.path.join(rd, "待复核提示词.md")
                with open(dump, "w", encoding="utf-8", newline="\n") as f:
                    for k, p in enumerate(prompts or [], 1):
                        f.write("## 单元 %d\n\n```text\n%s\n```\n\n" % (
                            k, (p.get("prompt") or "") if isinstance(p, dict) else (p or "")))
                ins = [dump]
            rc = _require_review(project, rid, inputs=ins, spec_files=spec_files)
            if rc:
                bad.append("H3 转换层模型复核门禁未通过（review_id=%s，规则指纹=%s）"
                           % (rid, rules["fingerprint"]))
    if bad and raise_on_fail:
        raise RuntimeError("H3 转换层公共门禁未过（%d 项）：\n  - %s"
                           % (len(bad), "\n  - ".join(str(x) for x in bad[:30])))
    return bad


_STD_SCRIPTS = _os.path.normpath(_os.path.join(
    _os.path.dirname(_os.path.abspath(__file__)), "..", "fxai-standard", "scripts"))


_COMMON_SCRIPTS = _os.path.normpath(_os.path.join(
    _os.path.dirname(_os.path.abspath(__file__)), "..", "fxai-common"))


_H3_SCRIPTS = _os.path.normpath(_os.path.join(
    _os.path.dirname(_os.path.abspath(__file__)), "scripts"))


_SG_SCRIPTS = _os.path.normpath(_os.path.join(
    _os.path.dirname(_os.path.abspath(__file__)), "..", "fxai-scene-gen", "scripts"))

_PRESERVED_AUDIO_RE = re.compile(r"^<Audio (\d+)>: (fully_copy|reference|partially_copy|weak_reference) - .+$")


def _audit_media_exact(i, prompt, images, label="镜"):
    """可选硬拦：除图不够用外，还拦「主体定义里引用的 <Picture N> 数少于实际挂载图数」。"""
    if not images:
        return []
    refs = set(int(x) for x in re.findall(r"<Picture\s*(\d+)>", prompt or ""))
    if len(refs) != len(images):
        return ["%s%d 参考图挂载数（%d）与提示词引用的 <Picture> 数（%d）不一致" % (label, i, len(images), len(refs))]
    return []


def _audit_retention(i, body, ctx):
    """延续分析固定格式门禁：只核对每行是四类固定模板之一、Picture 编号与主体定义一致、无 (Sx)。"""
    if not body:
        return ["镜%d 「延续分析」段为空——每行照抄人物/场景/道具/动物固定保留模板" % i]
    bad = []
    pic_of = (ctx or {}).get("subjects") or {}
    for line in _nonempty_lines(body):
        if _PRESERVED_AUDIO_RE.match(line):
            if _ALIAS_REF.search(line):
                bad.append("镜%d 「延续分析」音频行带 (Sx)——音频行不写说话人编号" % i)
            continue
        hit = [(k, rgx.match(line)) for k, rgx in _PRESERVED_KINDS if rgx.match(line)]
        if not hit:
            bad.append("镜%d 「延续分析」不符合固定模板句式：%s…——人物用 `<Picture N>中人物造型[、具体特征]、五官发型、服装配饰等全部外观完全保留。`，"
                       "场景/道具/动物用各自固定保留模板，不带 (Sx) 与细化五官穿着词" % (i, line[:30]))
            continue
        if _ALIAS_REF.search(line):
            bad.append("镜%d 「延续分析」出现 (Sx)——延续分析只写 <Subject N>" % i)
        sm = re.match(r"^<Subject (\d+)>", line)
        if sm:
            n = int(sm.group(1))
            gd = hit[0][1].groupdict()
            got_pic = gd.get("pic")
            want_pic = pic_of.get(n)
            if want_pic is not None and got_pic and int(got_pic) != want_pic:
                bad.append("镜%d 「延续分析」<Subject %d> 写 <Picture %s>，与主体定义绑定的 <Picture %s> 不一致"
                           % (i, n, got_pic, want_pic))
    return bad


def audit_ref2va_six_segment(prompts, allow_chinese=True, label="段", forbidden_names=None,
                             profile="drama", pattern="dialogue", with_advice=False,
                             gender_map=None, signature_features=None, identity_map=None,
                             retention_map=None, summary_action=None,
                             subject_bindings=None, exact_media=False,
                             summary_slots=None, require_fourview=False, require_ten_book=False,
                             require_camera_motion=False, require_first_frame=False,
                             detail_min_chars=0, require_offscreen_shot=False,
                             ban_trigger_words=True, segment_seconds=0):
    """Ref2VA 分支（MV / 数字人口播）的六段式固定格式门禁——与短剧共用同一套固定格式校验核心。"""
    bad = []
    for i, p in enumerate(prompts, 1):
        _src = p if isinstance(p, dict) else None
        if isinstance(p, dict):
            p = p.get("prompt") or ""
        if not (p or "").strip():
            bad.append("%s%d 提示词为空" % (label, i))
            continue
        _bind = (subject_bindings[i - 1]
                 if isinstance(subject_bindings, (list, tuple)) and i - 1 < len(subject_bindings)
                 else None)
        _bind = (_src.get("subject_binding") if _src and _src.get("subject_binding") else _bind)
        ctx = {"ref2va": True,
               "audio_driven": (profile in ("audio_driven", "narrative")),
               "narrative": (profile == "narrative"),
               "summary_action": (_src.get("summary_action") if _src else None) or summary_action,
               "summary_slots": (_src.get("summary_slots") if _src else None) or summary_slots,
               "scene_elements": _src.get("scene_elements") if _src else None,
               "images": _src.get("images") if _src else None,
               "subject_binding": _bind,
               "gender_map": gender_map,
               "identity_map": identity_map,
               "retention_map": retention_map,
               "signature_features": (_src.get("signature_features") if _src and _src.get("signature_features")
                                      else signature_features),
               "pattern": norm_pattern((_src.get("pattern") if _src else None) or pattern),
               "require_fourview": require_fourview,
               "require_ten_book": require_ten_book,
               "require_camera_motion": require_camera_motion,
               "require_first_frame": require_first_frame,
               "detail_min_chars": detail_min_chars,
               "require_offscreen_shot": require_offscreen_shot,
               "ban_trigger_words": ban_trigger_words,
               "segment_seconds": segment_seconds}
        bad.extend(_audit_six_segment_one(i, p, label, ctx,
                                          forbidden_names=forbidden_names,
                                          allow_chinese=allow_chinese))
        _imgs = _src.get("images") if _src else None
        if _imgs is not None:
            bad.extend(_audit_media_sufficiency(i, p, _imgs, label))
            if exact_media:
                bad.extend(_audit_media_exact(i, p, _imgs, label))
    return bad

