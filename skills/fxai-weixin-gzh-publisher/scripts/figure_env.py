# -*- coding: utf-8 -*-
"""出图环境：PY 取 FXAI_PYTHON 或全局配置 python_exe，字体走 figure_lib 白名单。"""

import os
import sys
import json


def _default_py():
    p = os.path.expanduser("~/.workbuddy/fxai_global.json")
    if os.path.isfile(p):
        try:
            v = json.load(open(p, encoding="utf-8")).get("python_exe")
            if v and os.path.isfile(v):
                return v
        except (OSError, ValueError):
            pass
    return sys.executable


PY = os.environ.get("FXAI_PYTHON") or _default_py()

# 字体白名单目录（figure_lib.font() 内部已按此取 Noto Sans SC）
FONT_DIR = os.path.join(os.environ.get("WINDIR") or r"C:\Windows", "Fonts")

HERE = os.path.dirname(os.path.abspath(__file__))   # .../fxai-weixin-gzh-publisher/scripts
MAKE_COVER = os.path.join(HERE, "make_cover.py")
EXPORT_FIG = os.path.join(HERE, "export_figures.py")
MD2HTML = os.path.join(HERE, "md2html.py")


def py():
    """返回带 Pillow 的解释器路径，供 subprocess 调用。"""
    return PY
