# -*- coding: utf-8 -*-
"""主体类别登记（全模型通用 · 人物 / 道具类别唯一真相源）。

用户定（2026-12-23）：主体定义类型范式（对应 28 册 §一 R9）：
    `<Subject N> 是 <Picture M> 中的<实体类型>。`
    类型位 = `[性别 / 种族 / 属性限定] + [物种 / 物类中心语]`
    中心语必须是物种或物类实体（人 / 外星人 / 狗 / 剑 / 场景…），性别、种族限定可自由组合
    （女外星人 / 外星人女人 / 外星人女性皆可）；叙事身份词（女主 / 男主 / 主角 / 反派…）
    不是类型，禁止出现在类型位；外观 / 衣着 / 材质同样不进类型位。
    词位完全开放，门禁按结构判定，不靠允许词表或禁止词表。

配置落点：
- 全局类别：`<用户根>/fxai_global.json` 的 `subject_categories` 节；
- 项目登记：`<系列根>/assets/主体登记/主体类别.json`，把具体参考图路径绑到类型词。

写 H3 六段式 / 做语义复核时：
- 主体定义与延续分析都用同一类型词，不把机器人写成「男人」、不把外星人写成「女子」。
"""
import argparse
import json
import os
import re
import sys

_STD_SCRIPTS = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                             "..", "fxai-standard", "scripts"))
if _STD_SCRIPTS not in sys.path:
    sys.path.insert(0, _STD_SCRIPTS)
try:
    import asset_registry as _asset_registry   # 资产登记独立能力：特征字段唯一出口
except Exception:
    _asset_registry = None

GLOBAL_CONFIG = os.path.join(os.path.expanduser("~"), ".workbuddy", "fxai_global.json")
REG_DIR = os.path.join("assets", "主体登记")
REG_FILE = "主体类别.json"

# 全局默认类别词表（全局配置可覆盖 / 增补）。identity=主体定义身份词，retention=延续分析类别词。
DEFAULT_CATEGORIES = {
    "女人": {"kind": "人物", "identity": "女人", "retention": "女人", "aliases": ["女性", "女子"]},
    "男人": {"kind": "人物", "identity": "男人", "retention": "男人", "aliases": ["男性", "男子"]},
    "外星人": {"kind": "人物", "identity": "外星人", "retention": "外星人", "aliases": []},
    "女外星人": {"kind": "人物", "identity": "女外星人", "retention": "女外星人",
                 "aliases": ["外星人女人", "外星人女性", "外星女性"]},
    "机器人": {"kind": "人物", "identity": "机器人", "retention": "机器人", "aliases": ["机械人"]},
    "女机器人": {"kind": "人物", "identity": "女机器人", "retention": "女机器人", "aliases": ["女性机器人"]},
    "男机器人": {"kind": "人物", "identity": "男机器人", "retention": "男机器人", "aliases": ["男性机器人"]},
    "猫": {"kind": "动物", "identity": "猫", "retention": "猫", "aliases": ["猫咪"]},
    "狗": {"kind": "动物", "identity": "狗", "retention": "狗", "aliases": ["小狗"]},
    "怪物": {"kind": "动物", "identity": "怪物", "retention": "怪物", "aliases": ["怪兽"]},
    "剑": {"kind": "道具", "identity": "剑", "retention": "剑", "aliases": ["长剑", "单柄剑"]},
    "刀": {"kind": "道具", "identity": "刀", "retention": "刀", "aliases": ["长刀"]},
    "刀鞘": {"kind": "道具", "identity": "刀鞘", "retention": "刀鞘", "aliases": ["剑鞘"]},
    "玻璃罐": {"kind": "道具", "identity": "玻璃罐", "retention": "玻璃罐", "aliases": []},
    "陶碗": {"kind": "道具", "identity": "陶碗", "retention": "陶碗", "aliases": []},
    "麻袋": {"kind": "道具", "identity": "麻袋", "retention": "麻袋", "aliases": []},
    "场景": {"kind": "场景", "identity": "场景", "retention": "场景", "aliases": []},
}


def load_categories():
    """全局类别词表（默认词表 + fxai_global.json 覆盖/增补）。"""
    out = json.loads(json.dumps(DEFAULT_CATEGORIES, ensure_ascii=False))
    if os.path.isfile(GLOBAL_CONFIG):
        try:
            d = json.load(open(GLOBAL_CONFIG, encoding="utf-8"))
            for k, v in (d.get("subject_categories") or {}).items():
                cur = out.setdefault(k, {"kind": "人物", "identity": k, "retention": k, "aliases": []})
                if isinstance(v, dict):
                    cur.update(v)
        except Exception:
            pass
    return out


def category_info(name, categories=None):
    """按类别名或别名取类别定义；未登记返回 None。"""
    cats = categories or load_categories()
    if name in cats:
        return cats[name]
    for k, v in cats.items():
        if name in (v.get("aliases") or []):
            return v
    return None


def reg_path(project_root):
    return os.path.join(project_root, REG_DIR, REG_FILE)


def load_registry(project_root):
    """项目主体登记：{参考图相对路径: {category, identity, retention, note}}。"""
    p = reg_path(project_root)
    return json.load(open(p, encoding="utf-8")) if os.path.isfile(p) else {"version": 1, "subjects": {}}


def save_registry(project_root, data):
    p = reg_path(project_root)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    json.dump(data, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    return p


def register(project_root, ref, category, *, identity=None, retention=None, note=""):
    """把一个参考图路径登记到类别；身份词/延续词默认取全局类别词表，note 必填特色描述。"""
    if not str(note or "").strip():
        raise ValueError("主体登记 %s 缺特色描述 note——须写该主体区别于其他主体的特性特征" % ref)
    cats = load_categories()
    info = category_info(category, cats)
    if not info:
        raise ValueError("未登记的类别：%s（先登记进 fxai_global.json 的 subject_categories）" % category)
    data = load_registry(project_root)
    data.setdefault("subjects", {})[ref] = {
        "category": category,
        "kind": info.get("kind", "人物"),
        "identity": identity or info["identity"],
        "retention": retention or info["retention"],
        "note": note,
    }
    save_registry(project_root, data)
    return data["subjects"][ref]


def lookup(project_root, ref, categories=None):
    """按参考图路径取登记条目；未登记返回 None。"""
    return load_registry(project_root).get("subjects", {}).get(ref)


def identity_for(project_root, ref, default="人物"):
    """主体定义用的身份词。"""
    e = lookup(project_root, ref)
    return e["identity"] if e else default


def retention_for(project_root, ref, default="人物"):
    """延续分析用的类别词。"""
    e = lookup(project_root, ref)
    return e["retention"] if e else default


# ---------------------------------------------------------------- 角色属性 → 主体类型
# 角色登记（项目 assets/人物清单.json / 全局 fxai_global.json）保存的是叙事身份（机器人女主 /
# 精灵女主 / 男主），不是主体定义类型位。这里统一把它们解析成 28 册 R9 要求的
# `[性别/种族/属性限定] + [物种/物类中心语]` 与关键物种形态特征，供 H3 主体定义与延续分析共用。

ANIMAL_ROOTS = ("德国牧羊犬", "牧羊犬", "橘猫", "灰猫", "仓鼠", "花猫", "狸猫", "奶牛猫",
                "金毛", "柯基", "猫", "狗", "犬", "鼠", "兔", "鸟", "鱼", "马", "牛", "羊",
                "猴", "虎", "狮", "熊", "狐", "狼", "猪", "鸡", "鸭", "鹅", "龟")
ANIMAL_MARK = "拟人化动物"
# 物种词根（长词优先）：只从 anchor 的**肯定**描述里取，先剔除「不是机器人」这类否定短语。
_SPECIES_ROOTS = ("机器人", "外星人", "精灵", "人类")
_NEG_SPECIES = re.compile(r"不是(?:机器人|外星人|精灵|人类)|非(?:机器人|外星人|精灵|人类)")
_EXPLICIT_TYPE = re.compile(r"对应主体定义类型范式[：:]\s*([^（(\s，,。；;]+)")


def _animal_root(text):
    for root in ANIMAL_ROOTS:
        if root in str(text or ""):
            return root
    return ""


def load_global_members():
    """全局角色库的所有成员登记，按 key 归并（avatars.pairs + role_pairs）。"""
    out = {}
    if not os.path.isfile(GLOBAL_CONFIG):
        return out
    try:
        g = json.load(open(GLOBAL_CONFIG, encoding="utf-8"))
    except Exception:
        return out
    for pair in list(((g.get("avatars") or {}).get("pairs") or {}).values()) \
            + list((g.get("role_pairs") or {}).values()):
        for m in (pair.get("members") or []):
            key = str(m.get("key") or "").strip()
            if not key:
                continue
            cur = out.setdefault(key, {})
            for field in ("gender", "subject_type", "特征", "特征依据", "共有非人特征",
                          "retention", "signature_features", "anchor"):
                if not cur.get(field) and m.get(field):
                    cur[field] = m[field]
            if not cur.get("ref") and (m.get("ref_server") or m.get("avatar") or m.get("fourview")):
                cur["ref"] = m.get("ref_server") or m.get("avatar") or m.get("fourview")
    return out


def load_project_characters(project_root):
    """项目统一资产登记 `assets/人物清单.json`（按角色名索引）。"""
    if not project_root:
        return {}
    p = os.path.join(project_root, "assets", "人物清单.json")
    if not os.path.isfile(p):
        return {}
    try:
        d = json.load(open(p, encoding="utf-8"))
    except Exception:
        return {}
    return d if isinstance(d, dict) else {}


def _infer_identity(name, anchor, gender, categories):
    """从叙事身份名 + anchor + 性别派生 R9 类型词；无法判定时回落「人物」。"""
    a = str(anchor or "")
    n = str(name or "")
    # anchor 里若显式写明「对应主体定义类型范式：女精灵」，直接采信
    m = _EXPLICIT_TYPE.search(a)
    if m:
        return m.group(1)
    # 名字本身就是登记类别词或别名
    info = category_info(n, categories)
    if info:
        return info["identity"]
    # 先剔除否定短语（「真人男性，不是机器人」不得判成机器人）
    pos = _NEG_SPECIES.sub("", a)
    species = ""
    for root in _SPECIES_ROOTS:
        if root in pos or root in n:
            species = root
            break
    g = "女" if str(gender or "").strip() in ("女", "女性") else (
        "男" if str(gender or "").strip() in ("男", "男性") else "")
    if not g:
        if "女主" in n or "女人" in n or "女性" in n:
            g = "女"
        elif "男主" in n or "男人" in n or "男性" in n:
            g = "男"
    candidates = []
    if g and species:
        candidates += [g + species, species + g]
    if species:
        candidates.append(species)
    if g:
        candidates.append(g + "人")
    for c in candidates:
        ci = category_info(c, categories)
        if ci:
            return ci["identity"]
    return "人物"


def subject_profile(name, anchor="", project_root=None):
    """角色 → 结构化主体属性，供主体定义 / 延续分析 / 门禁共用。

    返回 dict：
      kind                 人物 / 动物 / 道具 / 场景
      identity             主体定义类型位 = 登记「特征」 + 基础类型词（如「带翅膀的女精灵」）；
                           只带区别于其他角色的固有标志，服装 / 发型 / 穿搭 / 颜色 / 配饰不进
      base_identity        基础类型词（不带特征，如「女精灵」）
      feature_tag          资产登记「特征」字段原值（如「带翅膀」）
      retention            延续分析类别词（保持基础类型词，不随主体定义特征改动）
      signature_features   关键物种形态特征（如蝶翼），只进延续分析
      gender               登记性别（女 / 男 / 宠物 / 空）
      anchor               原始形象锚点
    优先级：项目 assets/人物清单.json > 全局角色库成员登记 > 全局 subject_categories > anchor 推导。
    """
    n = str(name or "").strip()
    a = str(anchor or "").strip()
    cats = load_categories()
    proj = load_project_characters(project_root).get(n) or {}
    glob = load_global_members().get(n) or {}
    entry = {}
    for field in ("gender", "subject_type", "特征", "特征依据", "共有非人特征",
                  "retention", "signature_features", "anchor"):
        entry[field] = proj.get(field) or glob.get(field) or ""
    a = a or entry["anchor"]

    # 动物判定优先：拟人化动物标记或角色名里的动物词根；
    # 资产已显式登记非动物 subject_type 时以登记为准（如「猫娘女主」「九尾妖狐女主」登记为「女人」）
    _explicit = str(entry.get("subject_type") or "").strip()
    _explicit_cat = category_info(_explicit, cats) if _explicit else None
    _non_animal = bool(_explicit_cat and _explicit_cat.get("kind") != "动物")
    if not _non_animal and (ANIMAL_MARK in a or _animal_root(n)):
        ident = _animal_root(n) or _animal_root(a) or "动物"
        return {"kind": "动物", "identity": ident, "retention": ident,
                "signature_features": entry["signature_features"],
                "gender": entry["gender"] or "宠物", "anchor": a}
    if "道具" in n:
        return {"kind": "道具", "identity": "道具", "retention": "道具",
                "signature_features": "", "gender": "", "anchor": a}
    if n == "场景" or "场景" in n:
        return {"kind": "场景", "identity": "场景", "retention": "场景",
                "signature_features": "", "gender": "", "anchor": a}

    ident = entry["subject_type"] or _infer_identity(n, a, entry["gender"], cats)
    ci = category_info(ident, cats) or {}
    kind = ci.get("kind") or "人物"
    ret = entry["retention"] or ci.get("retention") or ident
    # 资产登记「特征」：优先生图提示词、无则图片识别，与普通人类基线对比并交叉去重后的
    # 大面标志性外观（如「带翅膀」「机械机体」）；五官细节 / 竖瞳 / 耳后银纹 / 服装 / 发型 / 穿搭 / 颜色 / 配饰不登记。
    # 主体定义 = 特征 + 基础类型词（「带翅膀的女精灵」），全链路统一从这一处派生；
    # 延续分析类别词（retention）与关键形态特征（signature_features）保持原登记不变。
    tag = str(entry["特征"] or "").strip()
    evidence = str(entry.get("特征依据") or "").strip()
    shared = str(entry.get("共有非人特征") or "").strip()
    # 项目级特征以资产登记独立能力为唯一出口，全局角色库作兜底
    if _asset_registry is not None and project_root:
        tag = _asset_registry.feature_of(project_root, n) or tag
        evidence = _asset_registry.feature_evidence_of(project_root, n) or evidence
        shared = _asset_registry.shared_features_of(project_root, n) or shared
    definition = (tag + ("" if tag.endswith("的") else "的") + ident) if tag else ident
    # 延续分析「特性」唯一出口：优先取登记的关键形态特征（更具体），
    # 缺省才回退「特征」字段（主体定义派生身份词用的区别性标志），避免语义重复叠加：
    #   精灵 →「巨大舒展的半透明蝶翼」（不重复写「带翅膀」）；
    #   外星人 → 空（无独占大面形状标志，外观全交参考图）；机器人 →「机械机体」；男主 → 空。
    retention_features = str(entry["signature_features"] or "").strip() or tag
    return {"kind": kind, "identity": definition, "base_identity": ident,
            "feature_tag": tag, "feature_evidence": evidence, "shared_features": shared,
            "retention": ret,
            "signature_features": entry["signature_features"],
            "retention_features": retention_features,
            "gender": entry["gender"], "anchor": a}


def apply_to_prompt(prompt, images, project_root, *, default_identity="人物", default_retention="人物"):
    """把登记类别写进 H3 六段式的主体定义与延续分析（幂等，逐图替换）。

    images: 相对 fxai/image/ 的路径列表，第 i 个对应 <Subject i+1> / <Picture i+1>。
    """
    text = prompt
    for i, ref in enumerate(images or [], 1):
        tag = "<Subject %d>" % i
        pic = "<Picture %d>" % i
        e = lookup(project_root, ref)
        ident = e["identity"] if e else default_identity
        ret = e["retention"] if e else default_retention
        # 主体定义：<Subject N> 是 <Picture N> 中的<身份词>。
        text = re.sub(r"(%s\s+是\s+%s\s+中的)[^。\n]+(。)" % (re.escape(tag), re.escape(pic)),
                      lambda m: m.group(1) + ident + m.group(2), text)
        # 延续分析：把「人物身份」这类泛称换成登记类别（仅当该行未被显式改写时）
        text = re.sub(r"(%s\s*\(appears in [^)]+\):\s*fully_preserved\s*-\s*)人物身份" % re.escape(tag),
                      lambda m: m.group(1) + ("保持这个%s的" % ret) if e else m.group(0), text)
    return text


def main():
    ap = argparse.ArgumentParser(description="主体类别登记（全局词表 + 项目参考图绑定）")
    sub = ap.add_subparsers(dest="cmd")
    sub.add_parser("categories")
    sub.add_parser("show")
    a = sub.add_parser("register")
    a.add_argument("--root", required=True)
    a.add_argument("--ref", required=True)
    a.add_argument("--category", required=True)
    a.add_argument("--identity")
    a.add_argument("--retention")
    a.add_argument("--note", default="", help="该主体特色描述（必填）")
    args = ap.parse_args()
    if args.cmd == "categories":
        print(json.dumps(load_categories(), ensure_ascii=False, indent=2))
    elif args.cmd == "show":
        print(json.dumps(load_registry(args.root), ensure_ascii=False, indent=2))
    elif args.cmd == "register":
        print(json.dumps(register(args.root, args.ref, args.category,
                                  identity=args.identity, retention=args.retention,
                                  note=args.note), ensure_ascii=False, indent=2))
    else:
        ap.print_help()


if __name__ == "__main__":
    main()
