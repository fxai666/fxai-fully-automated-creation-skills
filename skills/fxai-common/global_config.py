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
    """安装环节调用：合并采集结果，打印待补键，返回 (路径, 写入键列表)。"""
    cfg = load()
    wrote = []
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
