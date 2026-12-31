#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""道具参考图规范加载器（程序即规范，对外唯一出口）。

用法：
    python load_prop_spec.py                       输出规范全文 + 尺寸表
    python load_prop_spec.py --list                列键与指纹
    python load_prop_spec.py --size <道具名/描述>   查该道具该用什么尺寸（动态算）
    python load_prop_spec.py --stamp <项目根>        写规范加载凭据
    python load_prop_spec.py --check-stamp <项目根>  验规范已加载（指纹一致）
"""
from __future__ import print_function

import argparse
import hashlib
import io
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(HERE, "scripts")
if DATA_DIR not in sys.path:
    sys.path.insert(0, DATA_DIR)

from prop_spec_data import (
    LABEL, TEXT, SIZE_RULES, TYPE_KEYWORDS, BG_WHITE, BG_CONTRAST,
    PROP_DEF_TPL, PROP_KEEP_TPL, KEEP_PROP_RE, prop_type, prop_size,
    SCENE_SPEC_TEXT,
)

KEY = 'prop-ref'


def get():
    return TEXT


def fingerprint():
    payload = TEXT + json.dumps(SIZE_RULES, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(payload.encode('utf-8')).hexdigest()[:16]


def _stamp_path(project):
    return os.path.join(project, '.workbuddy', 'prop-spec-loaded-%s.json' % KEY)


def cmd_stamp(project):
    path = _stamp_path(project)
    d = os.path.dirname(path)
    if not os.path.isdir(d):
        os.makedirs(d)
    payload = {
        'key': KEY, 'label': LABEL, 'fingerprint': fingerprint(),
        'source': 'fxai-scene-gen/load_prop_spec.py',
    }
    with io.open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write(json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2) + '\n')
    print('已写入规范加载凭据：' + path)
    return 0


def cmd_check_stamp(project):
    path = _stamp_path(project)
    if not os.path.isfile(path):
        print('FAIL 缺少规范加载凭据：%s —— 出道具图前必须先跑 --stamp' % path, file=sys.stderr)
        return 1
    try:
        with io.open(path, 'r', encoding='utf-8') as f:
            data = json.load(f)
    except Exception as exc:
        print('FAIL 凭据不可解析：%s' % exc, file=sys.stderr)
        return 1
    want = fingerprint()
    if data.get('fingerprint') != want:
        print('FAIL 规范指纹不一致（需重跑 --stamp）：凭据 %s / 当前 %s'
              % (data.get('fingerprint'), want), file=sys.stderr)
        return 1
    print('PASS 规范 %s（%s）已加载，指纹 %s' % (KEY, LABEL, want))
    return 0


def main():
    p = argparse.ArgumentParser(description='道具参考图规范加载器（程序即规范）')
    p.add_argument('--list', action='store_true')
    p.add_argument('--size', metavar='道具名/描述')
    p.add_argument('--scene-spec', action='store_true')
    p.add_argument('--stamp', metavar='项目根')
    p.add_argument('--check-stamp', metavar='项目根')
    a = p.parse_args()
    if a.list:
        print('%s  %-22s 指纹 %s' % (KEY, LABEL, fingerprint()))
        return 0
    if a.size:
        typ, (w, h) = prop_type(a.size)
        print('%s -> 类型 %s -> 尺寸 %dx%d' % (a.size, typ, w, h))
        return 0
    if a.scene_spec:
        print('===== 场景规格说明已加载 =====\n')
        print(SCENE_SPEC_TEXT.rstrip())
        return 0
    if a.stamp:
        return cmd_stamp(a.stamp)
    if a.check_stamp:
        return cmd_check_stamp(a.check_stamp)
    print('===== 道具参考图规范已加载 · 指纹 %s =====' % fingerprint())
    print('（本输出即规范全文，直接消费，不必再翻手册）\n')
    print(get().rstrip())
    print('\n----- 动态尺寸表（按道具类型）-----')
    print(json.dumps(SIZE_RULES, ensure_ascii=False, sort_keys=True, indent=2))
    print('\n----- 挂链模板 -----')
    print(json.dumps({'定义': PROP_DEF_TPL, '保留句': PROP_KEEP_TPL},
                     ensure_ascii=False, sort_keys=True, indent=2))
    return 0


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    sys.exit(main())
