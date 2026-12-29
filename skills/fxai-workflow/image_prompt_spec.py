# -*- coding: utf-8 -*-
# =====================================================================
# 图片提示词生成规范 + 提示词质检（程序化，唯一真相源）
# ---------------------------------------------------------------------
# 按模型 slug 区分（qwen21 / h3），生图入口每次调用都读这里：
#   prompt_spec(model)                          取该模型的提示词规范（要素/字数/标签/画布）
#   check_prompt_quality(prompt, model, ...)    按规范质检提示词，返回报告
# 命令行：
#   python image_prompt_spec.py --model h3 --spec
#   python image_prompt_spec.py --model h3 --text "提示词全文"
# 不读任何 MD 文档；规范改这里即可，生图与质检同时生效。
# =====================================================================

import argparse
import json
import os
import re
import sys

_WF = os.path.dirname(os.path.abspath(__file__))
if _WF not in sys.path:
    sys.path.insert(0, _WF)
import comfy_client as C

# ---------- 要素判据（正则，任一命中即算覆盖该要素） ----------
_PERSON_PAT = (
    r"女子|男子|女孩|男孩|少女|少年|姑娘|小伙|老人|老妇|孩子|儿童|女性|男性|人物|角色|模特|"
    r"美女|帅哥|新娘|新郎|姑娘|先生|女士|少年|少女|青年|姑娘|汉子|学生|少女"
)
_SUBJECT_PAT = (
    r"一[位名个只座片株条头匹艘辆棵朵块根张幅]|" + _PERSON_PAT +
    r"|主体|主角|猫|狗|鸟|鱼|马|牛|羊|兔|花|树|山|河|湖|海|建筑|房子|汽车|船|桥|"
    r"天空|街道|房间|桌面|食物|产品|logo|标志|器物"
)
_DETAIL_PAT = (
    r"外貌|脸型|鹅蛋脸|瓜子脸|圆脸|五官|眉眼|眼睛|鼻梁|嘴唇|唇色|皮肤|白皙|清秀|俊朗|秀丽|"
    r"发髻|长发|短发|马尾|刘海|卷发|黑发|银发|发丝|碎发|材质|色泽|颜色|纹理|质感|形态|"
    r"轮廓|线条|造型|形状|表面|雕花|绣花|纹样|图案|肌理|褶皱"
)
_WEAR_PAT = (
    r"西装|西服|外套|夹克|风衣|大衣|羽绒|衬衫|卫衣|毛衣|针织|T恤|t恤|POLO|马甲|背心|"
    r"连衣裙|长裙|短裙|半裙|礼服|旗袍|汉服|套装|制服|上衣|上装|下装|裤子|牛仔|短裤|"
    r"鞋|靴|高跟鞋|运动鞋|凉鞋|球鞋|配饰|首饰|耳饰|耳环|项链|手链|手表|围巾|腰带|帽子|"
    r"发带|发饰|发簪|胸针|丝带|披帛|衣袖|裙摆|衣料|衣服|衣着|长袖|短袖"
)
_HAIR_PAT = (
    r"发型|头型|头发|辫|马尾|刘海|短发|长发|卷发|盘发|编发|丸子头|寸头|中分|齐肩|披发|"
    r"扎发|发髻|碎发|黑长直|大波浪|披肩发|直发|发丝"
)
_ACTION_PAT = (
    r"站|坐|卧|躺|走|跑|行|望|看|微笑|笑|神情|表情|姿态|侧身|回眸|撑|举|拿|握|托|倚|靠|"
    r"俯|仰|蹲|跪|身姿|动作|安静|恬静|温柔|优雅|凝视|低头|抬头|伸手|抱着|牵着|望向|望向"
)
_SCENE_PAT = (
    r"背景|环境|身后|远处|周围|旁边|桥|河|湖|海|山|天空|云|树|花|草|林|街|路|城|建筑|"
    r"白墙|瓦|屋|房|窗|门|水面|岸|雾|雨|雪|风|室内|室外|地面|桌面|墙|庭院|巷|田野|码头"
)
_LIGHT_PAT = (
    r"光|阳光|晨|清晨|黄昏|傍晚|夜|灯|烛|阴影|柔和|通透|氛围|色调|冷暖|雾气|薄雾|逆光|"
    r"侧光|顶光|暖|冷|明暗|光影"
)
_QUALITY_PAT = (
    r"高清|超清|细节|锐利|清晰|景深|构图|镜头|特写|全身|半身|近景|远景|中景|视角|仰视|"
    r"俯视|平视|画质|质感|8K|4K|电影级|写实|胶片|超高清"
)

# 通用要素骨架（模型共用，个别模型可在 elements 里覆盖）
_ELEMENTS = [
    {"key": "主体", "need": "always", "pat": _SUBJECT_PAT,
     "hint": "写清画面主体是谁/是什么（如：一位二十出头的年轻女子 / 一只橘猫 / 一盏青瓷茶壶）"},
    {"key": "细节描写", "need": "always", "pat": _DETAIL_PAT,
     "hint": "写具体可见细节：人物写脸型五官/肤色/发型；物体写材质/颜色/纹理/造型"},
    {"key": "服装配饰", "need": "person", "pat": _WEAR_PAT,
     "hint": "人物必须写服装与配饰（上装/下装/鞋/首饰/发饰等）"},
    {"key": "发型", "need": "person", "pat": _HAIR_PAT,
     "hint": "人物必须写发型（如：乌黑长发挽成发髻、鬓边垂几缕碎发）"},
    {"key": "姿态神情", "need": "person", "pat": _ACTION_PAT,
     "hint": "人物必须写姿态与神情（如：微微侧身望向远方，神情温柔恬静）"},
    {"key": "环境背景", "need": "always", "pat": _SCENE_PAT,
     "hint": "写清所处环境与背景（场景、陈设、远景元素）"},
    {"key": "光线氛围", "need": "recommend", "pat": _LIGHT_PAT,
     "hint": "建议写光线与氛围（如：晨光柔和、薄雾轻笼、暖色调）"},
    {"key": "画质构图", "need": "recommend", "pat": _QUALITY_PAT,
     "hint": "建议写画质与构图（如：构图精致、浅景深、超高清细节）"},
]

_BASE = {
    "language": "zh",
    "ref_format": "<imageN>",
    "min_chars": 40,
    "recommended_chars": 80,
    "max_chars": 1000,
    "elements": _ELEMENTS,
}

# ---------- 各模型规范 ----------
PROMPT_SPEC = {
    "qwen21": dict(
        _BASE,
        label="千问2.1",
        ref_format="<imageN>",
        size_rule={"align": 16, "min_side": 512, "max_side": 4096,
                   "note": "画布按 16 对齐；单张参考图/多参考图均按标签锚定"},
        rules=[
            "中文整段自然语言描述，具体到可见细节，不写空泛形容词",
            "只写正面描述，不写否定/缺陷描述（负面分支另有固定词表）",
            "人物必须写：外貌细节 + 服装配饰 + 发型 + 姿态神情",
            "多参考图用 <imageN> 逐张锚定，标签后写清该图在做什么/什么状态",
            "传 N 张参考图就必须有 1..N 全部标签，编号=参考图顺序",
        ],
    ),
    "h3": dict(
        _BASE,
        label="MiniMax H3",
        ref_format="<Picture N>",
        size_rule={"align": C.image_model_spec("h3")["size_step"],
                   "min_side": C.image_model_spec("h3")["size_min"],
                   "max_side": C.image_model_spec("h3")["size_max"],
                   "effective_mp": list(C.image_model_spec("h3")["effective_mp"]),
                   "native_mp": C.image_model_spec("h3")["native_mp"],
                   "note": "调用方传目标尺寸，生图技能内部提到 16MP 原生档，出图后缩回目标尺寸"},
        rules=[
            "中文整段自然语言描述，具体到可见细节，不写空泛形容词",
            "只写正面描述，不写否定/缺陷描述（负向分支被置零、不参与计算）",
            "人物必须写：外貌细节（脸型五官/肤色/发型）+ 服装配饰 + 姿态神情",
            "多参考图用 <Picture N> 逐张锚定（<imageN> 写法节点自动归一），"
            "标签后写清该图在做什么/什么状态，禁止文字重述身份",
            "采样固定 6 步 / CFG 1.0 / euler + simple",
        ],
    ),
}


def prompt_spec(model=None):
    """按模型 slug 取提示词规范。model=None → 该任务默认图片模型。"""
    m = model or C.image_model_spec(None)["model"]
    spec = PROMPT_SPEC.get(m)
    if not spec:
        raise ValueError("无图片提示词规范：%r，已登记模型: %s" % (m, ", ".join(PROMPT_SPEC)))
    return dict(spec, model=m)


def _is_person(prompt, role=None):
    if role and C._role_ref(role):
        return True
    return bool(re.search(_PERSON_PAT, prompt or ""))


def check_prompt_quality(prompt, model=None, role=None, ref_count=0, strict=True,
                         outfit_in_ref=False):
    """按该模型提示词规范做质检。

    返回 dict：verdict(PASS/WARN/FAIL)、score(0~100)、missing(缺的必需要素)、
    warnings(建议项/字数提醒)、covered(已覆盖要素)、summary、model。
    strict=True 时仅影响调用方是否抛错，本函数只返回报告不抛错。
    outfit_in_ref=True：参考图已含穿搭/发型（三视图/四视图/人物图），这两项由参考图承载，
    不强制写进提示词（与多图零描写口径一致）。
    """
    spec = prompt_spec(model)
    text = (prompt or "").strip()
    person = _is_person(text, role)
    covered, missing, warnings = [], [], []
    score = 100
    for el in spec["elements"]:
        need = el["need"]
        if need == "person" and not person:
            continue
        if outfit_in_ref and el["key"] in ("服装配饰", "发型"):
            covered.append(el["key"])
            continue
        hit = bool(re.search(el["pat"], text))
        if hit:
            covered.append(el["key"])
            continue
        if need in ("always", "person"):
            missing.append({"key": el["key"], "hint": el["hint"]})
            score -= 25
        else:
            warnings.append({"key": el["key"], "hint": el["hint"]})
            score -= 10
    if len(text) < spec["min_chars"]:
        missing.append({"key": "字数不足",
                        "hint": "提示词至少 %d 字，建议 %d 字以上：把外貌/服装/姿态/环境/光线写具体"
                                % (spec["min_chars"], spec["recommended_chars"])})
        score -= 20
    elif len(text) < spec["recommended_chars"]:
        warnings.append({"key": "字数偏短",
                         "hint": "提示词 %d 字，建议写到 %d 字以上细节更稳"
                                 % (len(text), spec["recommended_chars"])})
        score -= 5
    if len(text) > spec["max_chars"]:
        warnings.append({"key": "字数偏长",
                         "hint": "提示词 %d 字超过建议上限 %d 字，建议精简"
                                 % (len(text), spec["max_chars"])})
        score -= 5
    score = max(0, min(100, score))
    if missing:
        verdict = "FAIL"
    elif warnings:
        verdict = "WARN"
    else:
        verdict = "PASS"
    parts = []
    if missing:
        parts.append("缺必需要素：" + "、".join(x["key"] for x in missing))
    if warnings:
        parts.append("建议补充：" + "、".join(x["key"] for x in warnings))
    if not parts:
        parts.append("要素齐全、字数达标")
    return {
        "verdict": verdict,
        "score": score,
        "model": spec["model"],
        "label": spec["label"],
        "covered": covered,
        "missing": missing,
        "warnings": warnings,
        "summary": "；".join(parts),
    }


def format_failure(rep):
    """把 FAIL 报告拼成可读的报错文本（带每条缺失的写法提示）。"""
    lines = ["提示词质检未过（%s 规范，%d 分）：%s" % (rep["label"], rep["score"], rep["summary"])]
    for m in rep["missing"]:
        lines.append("  · %s：%s" % (m["key"], m["hint"]))
    for w in rep["warnings"]:
        lines.append("  · 建议 %s：%s" % (w["key"], w["hint"]))
    spec = prompt_spec(rep["model"])
    lines.append("  规范要点：")
    for r in spec["rules"]:
        lines.append("    - " + r)
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description="图片提示词规范与质检（程序化）")
    ap.add_argument("--model", default=None, help="模型 slug：qwen21 / h3")
    ap.add_argument("--spec", action="store_true", help="打印该模型的提示词规范（JSON）")
    ap.add_argument("--text", default=None, help="待质检的提示词全文")
    ap.add_argument("--role", default=None, help="角色参考参数（woman/man/both/自定义）")
    ap.add_argument("--ref-count", type=int, default=0)
    a = ap.parse_args()
    if a.spec:
        print(json.dumps(prompt_spec(a.model), ensure_ascii=False, indent=2))
        return 0
    if a.text is None:
        ap.error("缺少 --text 或 --spec")
    rep = check_prompt_quality(a.text, a.model, role=a.role, ref_count=a.ref_count)
    print(json.dumps(rep, ensure_ascii=False, indent=2))
    return 0 if rep["verdict"] == "PASS" else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
