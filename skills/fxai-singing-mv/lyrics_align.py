# -*- coding: utf-8 -*-
"""兼容转发：对齐内核真相源已迁至 fxai-audio-align/lyrics_align.py。

本文件仅为老管线（produce_song.py）保持 import 路径不断，零逻辑；
直接加载新技能的同名模块并挂到 sys.modules，所有符号（含下划线）完整转发。
新代码请直接 import fxai-audio-align 下的实现。
"""
import os as _os
import sys as _sys
import importlib.util as _u

_NEW = _os.path.normpath(_os.path.join(
    _os.path.dirname(_os.path.abspath(__file__)), "..", "fxai-audio-align", "lyrics_align.py"))
_spec = _u.spec_from_file_location("lyrics_align", _NEW)
_mod = _u.module_from_spec(_spec)
_sys.modules[__name__] = _mod
_spec.loader.exec_module(_mod)
