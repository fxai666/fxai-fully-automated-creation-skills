#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""用户级全局配置：所有技能共用的一份本机数据。

落点（唯一）：~/.workbuddy/fxai_global.json
可用环境变量 FXAI_GLOBAL_CONFIG 改落点（多宿主 / 测试用）。

规则：
- 本机路径（python 解释器、logo / 图标 / 头像、字体目录、项目空间根、素材库根、
  ComfyUI 安装目录）一律写在这里，技能源码与文档不得写死。
- 全局配置只存本机数据，不进分发包；包里只带 fxai_global.example.json 空模板。
- 读取一律走本模块，取不到时给通用兜底（当前解释器 / 系统字体目录 / 空串），不猜盘符。
- --init 用于安装环节：探测本机数据、合并写入全局配置，已存在的键不覆盖。

用法：
    from global_config import get, python_exe, brand_asset, font_dir
    python global_config.py --init                # 安装时采集并写入
    python global_config.py --show                # 打印当前采集口径
    python global_config.py --set-version 3.1     # 安装/升级时记录当前技能包版本到顶层 version（覆盖写）
"""
import argparse
import json
import os
import sys

CONFIG_NAME = "fxai_global.json"
ENCODINGS = ("utf-8-sig", "utf-8", "gb18030")

# 安装时需要采集的本机数据键（点路径）。logo / 图标 / 头像由安装者提供，不自动猜路径。
COLLECT_KEYS = (
    "python_exe",
    "brand.logo_ico",
    "brand.logo_svg",
    "brand.avatar_512",
    "brand.font_dir",
    "projects.root",
    "asset_library.root",
    "comfyui.root",
)


def config_path():
    p = os.environ.get("FXAI_GLOBAL_CONFIG", "").strip()
    if p:
        return os.path.abspath(os.path.expanduser(p))
    return os.path.join(os.path.expanduser("~"), ".workbuddy", CONFIG_NAME)


def load():
    """读整份配置；文件缺失或解码失败一律返回空字典，不抛异常。"""
    p = config_path()
    if not os.path.isfile(p):
        return {}
    for enc in ENCODINGS:
        try:
            with open(p, encoding=enc) as fh:
                data = json.load(fh)
            return data if isinstance(data, dict) else {}
        except (UnicodeDecodeError, ValueError):
            continue
        except OSError:
            return {}
    return {}


def get(key, default=None, cfg=None):
    """按键取值，支持点路径（如 brand.logo_ico）。缺键返回 default。"""
    c = cfg if cfg is not None else load()
    cur = c
    for part in key.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return default
        cur = cur[part]
    if cur in ("", None) and default is not None:
        return default
    return cur


def python_exe(cfg=None):
    """本机 Python 解释器：python_exe > whisper_py > 当前解释器。"""
    c = cfg if cfg is not None else load()
    return get("python_exe", "", c) or get("whisper_py", "", c) or sys.executable


def brand_asset(key, default="", cfg=None):
    """品牌资源路径：brand.<key>（logo_ico / logo_svg / avatar_512 / font_dir ...）。"""
    c = cfg if cfg is not None else load()
    return get("brand.%s" % key, default, c)


def projects_root(cfg=None):
    """项目空间根：环境变量 FXAI_PROJECTS_ROOT > projects.root > 空串。

    空串表示本机没配项目空间，调用方据此报错让人填，不自行猜盘符。
    """
    env = os.environ.get("FXAI_PROJECTS_ROOT", "").strip()
    if env:
        return os.path.abspath(os.path.expanduser(env))
    c = cfg if cfg is not None else load()
    return get("projects.root", "", c)


def asset_library_root(cfg=None):
    """应用级素材库根：asset_library.root > 空串（空串＝本机未建库）。"""
    c = cfg if cfg is not None else load()
    return get("asset_library.root", "", c)


def comfy_root(cfg=None):
    """ComfyUI 安装目录：环境变量 FXAI_COMFY_ROOT > comfyui.root > workflows.comfy_root > 空串。"""
    env = os.environ.get("FXAI_COMFY_ROOT", "").strip()
    if env:
        return os.path.abspath(os.path.expanduser(env))
    c = cfg if cfg is not None else load()
    return get("comfyui.root", "", c) or get("workflows.comfy_root", "", c)


def font_dir(cfg=None):
    """字体目录：brand.font_dir > 系统字体目录。"""
    c = cfg if cfg is not None else load()
    d = brand_asset("font_dir", "", c)
    if d:
        return d
    windir = (os.environ.get("WINDIR") or os.environ.get("SystemRoot")
              or os.environ.get("SYSTEMROOT") or "")
    return os.path.join(windir, "Fonts") if windir else ""


def avatars(cfg=None):
    """头像配置节：『头像』概念的唯一真相源（avatars）。

    有就取、没有就初始化：全局配置是本机私有、不随技能包分发，别人新装技能包时
    avatars 节点可能不存在。此处读到缺失即按模板补全并落盘（自愈），再返回，
    保证任何调用方都能拿到可用的头像配置，不猜路径、不套 role_pairs 的 views。
    """
    c = cfg if cfg is not None else load()
    av = c.get("avatars")
    if not isinstance(av, dict) or not av:
        c, _ = ensure_default_sections(c, write=True)
        av = c.get("avatars") or {}
    return av


def avatar_pair(cfg=None, key=""):
    """取头像组合：key 为空时用 avatars.default_pair；返回组合 dict（含 members/avatar 相对路径）。"""
    c = cfg if cfg is not None else load()
    av = avatars(c)
    pairs = av.get("pairs") or {}
    k = (key or av.get("default_pair") or "").strip()
    if k and k in pairs:
        return pairs[k]
    # 兼容 alias：按别名找到组合
    if k:
        for name, pair in pairs.items():
            if k in (pair.get("alias") or []):
                return pair
    return {}


def avatar_keyword(cfg=None):
    """触发『头像』取数的关键词（默认『头像』）。"""
    c = cfg if cfg is not None else load()
    return get("avatars.avatar_keyword", "头像", c) or "头像"


def default_avatars(cfg=None):
    """头像节默认模板：供初始化时补全缺失的 avatars 节点。
    相对路径 avatar/000.png / avatar/001.png 由 ComfyUI 服务端解析；
    avatar_local 由本机 comfyui.root 推导，换机重新 --init 即可刷新。
    """
    c = cfg if cfg is not None else load()
    root = comfy_root(c) or ""
    def loc(name):
        return (os.path.join(root, "fxai", "image", name).replace("\\", "/")
                if root else "")
    return {
        "note": "『头像』概念唯一真相源：提到头像时从本节取参考图；avatar/000=女主、avatar/001=男主；"
                "头像重生＝据真人头像复刻五官生成新角色四视图，与 role_pairs 的 views 现成套系复用是两个概念。",
        "default_pair": "男女主头像",
        "avatar_keyword": "头像",
        "pairs": {
            "男女主头像": {
                "alias": ["男女主头像", "主角头像", "我们的头像", "头像男女主", "男女主"],
                "usage": "用男女主头像重生角色时取本节：avatar/*.png 当面部参考生成四视图，不套 views 现成套系。",
                "mode": "regenerate",
                "members": [
                    {"key": "女主", "gender": "女", "picture_index": 1,
                     "avatar": "avatar/000.png", "avatar_local": loc("avatar/000.png"),
                     "anchor": "真人头像：黑色齐肩短发、珍珠耳坠、年轻东亚女性；五官由此头像复刻，古装造型由当歌穿搭段生成"},
                    {"key": "男主", "gender": "男", "picture_index": 2,
                     "avatar": "avatar/001.png", "avatar_local": loc("avatar/001.png"),
                     "anchor": "真人头像：黑框眼镜、短发、东亚中年男性；五官由此头像复刻，古装造型由当歌穿搭段生成"},
                ]
            }
        }
    }


# 程序依赖的关键节点缺省模板：全局配置本机私有、不随技能包分发，
# 新用户安装后这些节点可能整体缺失。読み取り口『有就取、没有就初始化』，
# 按本模板补齐；已有非空值一律不覆盖。
DEPENDENT_NODES = ("avatars", "role_pairs", "default_role_pair")


def _empty_node_defaults(cfg=None):
    """avatars 之外的程序依赖节点缺省值：结构正确即可，具体数据留给本机配置。
    role_pairs 缺省为空字典（＝无现成套系，人物图走生成逻辑），不臆造具体角色。
    """
    return {
        "role_pairs": {},
        "default_role_pair": "",
        "workflow_readiness": {
            "enabled": True,
            "fail_open": True,
            "overrides": {},
            "note": "附加模块就绪门。enabled=是否启用(关则全放行)；fail_open=探不到服务端时放行(绝不挡正常出图)；overrides=按模型/节点名强制就绪(true)或强制缺(false)。探测实现在 fxai-workflow/workflow_readiness.py。",
        },
    }


def ensure_default_sections(cfg=None, write=True):
    """初始化补全：全局配置里程序依赖的节点（avatars/role_pairs/default_role_pair…）
    缺失或结构残缺时按模板补齐，已有非空值不覆盖。

    返回 (配置dict, 本次补写的键路径列表)。新用户 --init 后即具备全部关键节点；
    读取口读到缺失也会自愈补全，保证程序不会因『全局配置私有、未随包分发』而崩溃。
    """
    c = cfg if cfg is not None else load()
    added = []

    # 1) 顶层节点：缺的按模板补（avatars 用完整模板；其余用结构缺省）
    top_tpl = dict(_empty_node_defaults(c))
    top_tpl["avatars"] = default_avatars(c)
    for node, tpl_val in top_tpl.items():
        cur = c.get(node)
        if cur in ("", None) or (isinstance(tpl_val, dict) and (not isinstance(cur, dict) or not cur)):
            c[node] = tpl_val
            added.append(node)

    # 2) avatars 内部键残缺也补（顶层已整体补过时这里自然齐全）
    tpl = default_avatars(c)
    av = c.get("avatars") or {}
    for k in ("note", "default_pair", "avatar_keyword"):
        if not av.get(k):
            av[k] = tpl[k]
            added.append("avatars." + k)
    pairs = av.get("pairs")
    if not isinstance(pairs, dict) or not pairs:
        av["pairs"] = tpl["pairs"]
        added.append("avatars.pairs")
    else:
        tpl_pair = tpl["pairs"][tpl["default_pair"]]
        pair = pairs.get(av.get("default_pair") or tpl["default_pair"])
        if not isinstance(pair, dict):
            pairs[tpl["default_pair"]] = tpl_pair
            added.append("avatars.pairs." + tpl["default_pair"])
        else:
            for k in ("alias", "usage", "mode", "members"):
                if not pair.get(k):
                    pair[k] = tpl_pair[k]
                    added.append("avatars.pairs.%s.%s" % (av.get("default_pair"), k))
            for m in (pair.get("members") or []):
                if m.get("avatar") and not m.get("avatar_local"):
                    root = comfy_root(c) or ""
                    if root:
                        m["avatar_local"] = os.path.join(
                            root, "fxai", "image", m["avatar"]).replace("\\", "/")
                        added.append("avatars.member.%s.avatar_local" % m.get("key"))

    if added and write:
        _save(c)
    return c, added


def role_pairs(cfg=None):
    """现成套系配置节：有就取、没有就初始化（空结构，走生成逻辑）。"""
    c = cfg if cfg is not None else load()
    rp = c.get("role_pairs")
    if not isinstance(rp, dict) or not rp:
        c, _ = ensure_default_sections(c, write=True)
        rp = c.get("role_pairs") or {}
    return rp


def _put(cfg, key, value):
    """按点路径写值；键已存在且非空时不覆盖。返回是否写入。"""
    parts = key.split(".")
    cur = cfg
    for part in parts[:-1]:
        nxt = cur.get(part)
        if not isinstance(nxt, dict):
            nxt = {}
            cur[part] = nxt
        cur = nxt
    old = cur.get(parts[-1])
    if old not in ("", None):
        return False
    cur[parts[-1]] = value
    return True


def collect():
    """探测可自动判定的本机数据；logo / 图标 / 头像留给安装者填。"""
    found = {"python_exe": sys.executable}
    d = font_dir(load())
    if d:
        found["brand.font_dir"] = d
    return found


def _save(cfg):
    """整份写回全局配置（UTF-8 + 末尾换行），目录不存在则建。"""
    p = config_path()
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as fh:
        json.dump(cfg, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    return p


# 顶层 version：与官网 upgrade/skill.json、自动更新器 fxai_update_state.json 的 version 同名，全链路一致。
SKILL_VERSION_KEY = "version"


def set_version(version):
    """安装/升级时记录当前技能包版本到顶层 version（覆盖写，便于升级后刷新）。返回 (路径, 版本)。"""
    version = (version or "").strip().lstrip("Vv")
    if not version:
        raise ValueError("版本号缺失")
    cfg = load()
    cfg[SKILL_VERSION_KEY] = version
    return _save(cfg), version


def init_config():
    """安装环节调用：补齐程序依赖节点（avatars/role_pairs/…）+ 合并采集结果。
    别人新装技能包、全局配置私有未随包分发时，这些节点靠这里初始化出来。
    打印待补键，返回 (路径, 写入键列表)。
    """
    cfg = load()
    cfg, added = ensure_default_sections(cfg, write=False)
    wrote = list(added)
    for key, val in collect().items():
        if _put(cfg, key, val):
            wrote.append(key)
    return _save(cfg), wrote


def main():
    ap = argparse.ArgumentParser(description="凤希AI 全局配置采集与查看")
    ap.add_argument("--init", action="store_true", help="采集本机数据并合并写入全局配置")
    ap.add_argument("--show", action="store_true", help="打印当前全局配置采集口径")
    ap.add_argument("--set-version", dest="set_version", metavar="VER", default=None,
                    help="记录当前技能包版本到全局配置（覆盖写）")
    a = ap.parse_args()
    ver = a.set_version
    if ver:
        p, v = set_version(ver)
        print("已记录技能包版本 %s → %s（键 %s）" % (v, p, SKILL_VERSION_KEY))
        return 0
    if a.init:
        p, wrote = init_config()
        print("全局配置：%s" % p)
        print("已写入：%s" % ("、".join(wrote) or "（无新增，键均已存在）"))
        cfg = load()
        missing = [k for k in COLLECT_KEYS if not get(k, "", cfg)]
        if missing:
            print("待安装者补填：%s" % "、".join(missing))
            print("补填方式：把文件实际路径写进全局配置对应键；logo / 图标 / 头像不得用生成图替代。")
        else:
            print("采集键齐全。")
        return 0
    if a.show:
        cfg = load()
        print("全局配置：%s" % config_path())
        print("  %-20s %s" % (SKILL_VERSION_KEY, get(SKILL_VERSION_KEY, "", cfg) or "（未填）"))
        for k in COLLECT_KEYS:
            print("  %-20s %s" % (k, get(k, "", cfg) or "（未填）"))
        print("  %-20s %s" % ("python_exe(生效)", python_exe(cfg)))
        print("  %-20s %s" % ("font_dir(生效)", font_dir(cfg)))
        return 0
    ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
