# -*- coding: utf-8 -*-
"""公共字幕色系集 —— 色系的唯一真相源与独立可调用入口。

色系 = 整套颜色：文字字芯、光晕、流光光带、星点/星芒与描边的颜色组合
（薄荷青、粉紫流光、樱粉、冰蓝、香槟金、奶油暖黄、经典白）。
色系与动效模板正交（动效模板归 fxai-huazi/templates/presets.js）：
所有动态字幕模板、花字模板、ASS 静态字幕都按 theme 名共用这一份色系；
换色只换 theme，任意模板即刻套用同一套色系，动效保持不变。

独立调用方法：
    list_themes()                      -> 全部色系清单
    get_theme("mint")                  -> 薄荷青整套颜色（core/glow/glow2/trail/sparkle/outline）
    resolve_theme("mint", override)    -> 色系 + 自定义颜色覆盖
    ass_colors("mint")                 -> ASS 主字色/描边（与 subtitle_style.py 同源）
    huazi_theme("mint")                -> 花字渲染器可直接使用的 theme 名
    add_theme(...)                     -> 按命名规范新增色系并校验
    export_themes_js()                 -> 由公共色表导出 fxai-huazi/templates/themes.js

色系命名规范（新增色系统一遵守）：
    key      : 小写英文 + 连字符（^[a-z][a-z0-9-]*$），语义色系名，如 mint / pink-purple / ice；
               与 ASS 配色对应时保持同名，两套引擎按同一个名字取色
    label    : 「中文色系名（适用场景）」，如「薄荷青（解说/全局默认款）」
    颜色字段 : label + core / glow / glow2 / trail / sparkle / outline，值统一 #rrggbb 小写
    落地步骤 : 调 add_theme() 校验写入 COLOR_THEMES，再跑 --export-js 同步花字色系表

薄荷青（mint）的 core / outline 由 fxai-common/subtitle_style.py 的 STYLE_PRESETS
直接派生，ASS 薄荷青与花字薄荷青同色由代码保证。

命令行：
    python subtitle_style_set.py --list
    python subtitle_style_set.py --get mint
    python subtitle_style_set.py --export-js
"""
import argparse
import json
import os
import re
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import subtitle_style as _st  # noqa: E402  ASS 配色与字号档位真相源

_SKILLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_HUAZI_THEMES = os.path.join(_SKILLS, "fxai-huazi", "templates", "themes.js")
DEFAULT_OUTLINE = "#0e3f3a"
DEFAULT_THEME = _st.DEFAULT_STYLE  # 薄荷青，与 ASS 全局默认同源


def _bgr_to_hex(bgr):
    """ASS &H00BBGGRR -> CSS #RRGGBB。"""
    s = str(bgr).replace("&H", "").replace("&h", "").lstrip("Hh")[-6:].rjust(6, "0")
    return ("#" + s[4:6] + s[2:4] + s[0:2]).lower()


_ASS_HEX = {k: {"core": _bgr_to_hex(v["primary"]),
                "outline": _bgr_to_hex(v["outline"])}
            for k, v in _st.STYLE_PRESETS.items()}

# 色系表：公共唯一真相源。core 在薄荷青上与 ASS 薄荷青派生同色，
# 其余色系的 outline 取自对应 ASS 描边，保证字幕与花字配色语汇一致。
COLOR_ACCENTS = {
    "pink-purple": {"label": "粉紫流光（参考款）", "core": "#fff4fc", "glow": "#ff74e2",
                    "glow2": "#a478ff", "trail": "#e6f6ff", "sparkle": "#ffffff"},
    "sakura": {"label": "樱粉（甜美/情感）", "core": "#fff5f8", "glow": "#ff8fbe",
               "glow2": "#ff5f9e", "trail": "#fff0f6", "sparkle": "#ffffff"},
    "ice": {"label": "冰蓝（清冷/空灵）", "core": "#f2fbff", "glow": "#62d8ff",
            "glow2": "#7f9bff", "trail": "#e6faff", "sparkle": "#ffffff"},
    "mint": {"label": "薄荷青（解说/全局默认款）", "core": None, "glow": "#6bf0c4",
             "glow2": "#5cc9ff", "trail": "#e8fff6", "sparkle": "#ffffff"},
    "gold": {"label": "香槟金（大气/副歌感）", "core": "#fff9e8", "glow": "#ffd46b",
             "glow2": "#ff9f45", "trail": "#fff3d4", "sparkle": "#fffbe8"},
    "cream": {"label": "奶油暖黄（温馨/怀旧向）", "core": "#fffaf0", "glow": "#ffdca0",
              "glow2": "#f0a868", "trail": "#fff4e2", "sparkle": "#ffffff"},
    "white": {"label": "经典白（纯净/克制）", "core": "#ffffff", "glow": "#d9ecff",
              "glow2": "#b9d2ff", "trail": "#ffffff", "sparkle": "#ffffff"},
}

COLOR_THEMES = {}
for _name, _acc in COLOR_ACCENTS.items():
    _derived = _ASS_HEX.get(_name, {})
    COLOR_THEMES[_name] = {
        "label": _acc["label"],
        "core": (_derived.get("core") if _name == "mint" else _acc["core"]) or "#ffffff",
        "glow": _acc["glow"], "glow2": _acc["glow2"],
        "trail": _acc["trail"], "sparkle": _acc["sparkle"],
        "outline": _derived.get("outline", DEFAULT_OUTLINE),
    }

_THEME_NAME_RE = re.compile(r"^[a-z][a-z0-9-]*$")
_COLOR_RE = re.compile(r"^#[0-9a-f]{6}$")
_COLOR_FIELDS = ("core", "glow", "glow2", "trail", "sparkle", "outline")


def list_themes():
    """返回全部色系清单。"""
    return [dict(v) for v in COLOR_THEMES.values()]


def get_theme(name):
    """按色系名取整套颜色；未知色系直接报错。"""
    s = str(name or "").strip()
    if s not in COLOR_THEMES:
        raise ValueError("未知色系 %r；可选 %s" % (s, ", ".join(sorted(COLOR_THEMES))))
    return dict(COLOR_THEMES[s])


def add_theme(name, label, core, glow, glow2, trail, sparkle, outline=None):
    """按命名规范新增色系：校验 key 与颜色值后写入公共色系表。"""
    if not _THEME_NAME_RE.match(str(name or "")):
        raise ValueError("色系 key 须为小写英文+连字符：%r" % name)
    colors = {"label": label, "core": core, "glow": glow, "glow2": glow2,
              "trail": trail, "sparkle": sparkle,
              "outline": outline or DEFAULT_OUTLINE}
    for k in _COLOR_FIELDS:
        if not _COLOR_RE.match(str(colors[k] or "")):
            raise ValueError("色系 %r 的 %s 须为 #rrggbb 小写：%r" % (name, k, colors[k]))
    COLOR_THEMES[name] = colors
    return dict(colors)


def resolve_theme(name, override=None):
    """色系 + 自定义颜色覆盖（color 为 core 的别名）。"""
    base = get_theme(name)
    o = dict(override or {})
    if "color" in o:
        o.setdefault("core", o["color"])
        o.pop("color")
    base.update({k: v for k, v in o.items() if k in _COLOR_FIELDS and v is not None})
    return base


def ass_colors(name):
    """返回 ASS 主字色/描边（与 subtitle_style.STYLE_PRESETS 同源）。"""
    s = str(name or _st.DEFAULT_STYLE).strip()
    st = _st.STYLE_PRESETS.get(s)
    if not st:
        raise ValueError("ASS 无此配色 %r；可选 %s" % (s, ", ".join(sorted(_st.STYLE_PRESETS))))
    return {"primary": st["primary"], "outline": st["outline"],
            "primary_hex": _ASS_HEX[s]["core"], "outline_hex": _ASS_HEX[s]["outline"]}


def huazi_theme(name):
    """返回花字渲染器可直接使用的 theme 名（与公共色系名一致）。"""
    return get_theme(name) and str(name).strip()


def export_themes_js(path=None):
    """由公共色表导出 fxai-huazi/templates/themes.js（色系唯一真相源同步）。"""
    js = (
        "// 由 fxai-common/subtitle_style_set.py --export-js 生成，色系唯一真相源在公共色系集。\n"
        "// 颜色全部可覆盖（timeline.colors / line.colors / CLI --color --glow --trail）。\n"
        "const THEMES = " + json.dumps(COLOR_THEMES, ensure_ascii=False, indent=2) + ";\n\n"
        "function hexRgb(s) {\n"
        "  const m = /^#?([0-9a-f]{6}|[0-9a-f]{3})$/i.exec(String(s || '').trim());\n"
        "  if (!m) return null;\n"
        "  let h = m[1];\n"
        "  if (h.length === 3) h = h.split('').map(c => c + c).join('');\n"
        "  return [parseInt(h.slice(0, 2), 16), parseInt(h.slice(2, 4), 16), parseInt(h.slice(4, 6), 16)];\n"
        "}\n\n"
        "function rgba(hex, a) {\n"
        "  const c = hexRgb(hex) || [255, 255, 255];\n"
        "  return `rgba(${c[0]},${c[1]},${c[2]},${a})`;\n"
        "}\n\n"
        "function resolveTheme(name, override) {\n"
        "  const base = THEMES[name] || THEMES['pink-purple'];\n"
        "  const o = override || {};\n"
        "  return {\n"
        "    name: name && THEMES[name] ? name : 'pink-purple',\n"
        "    label: base.label,\n"
        "    core: o.core || o.color || base.core,\n"
        "    glow: o.glow || base.glow,\n"
        "    glow2: o.glow2 || base.glow2,\n"
        "    trail: o.trail || base.trail,\n"
        "    sparkle: o.sparkle || base.sparkle,\n"
        "    outline: o.outline || base.outline || '#0e3f3a'\n"
        "  };\n"
        "}\n\n"
        "module.exports = { THEMES, resolveTheme, rgba, hexRgb };\n"
    )
    out = path or _HUAZI_THEMES
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write(js)
    return os.path.abspath(out)


def main():
    ap = argparse.ArgumentParser(description="公共字幕色系集（模板通用颜色）")
    ap.add_argument("--list", action="store_true", help="列出全部色系")
    ap.add_argument("--get", help="取单套色系完整颜色")
    ap.add_argument("--export-js", nargs="?", const="", help="导出花字色系 themes.js")
    a = ap.parse_args()
    if a.get:
        print(json.dumps(get_theme(a.get), ensure_ascii=False, indent=2))
    else:
        print(json.dumps(list_themes(), ensure_ascii=False, indent=2))
    if a.export_js is not None:
        print("EXPORT_THEMES_JS", export_themes_js(a.export_js or None))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
