# -*- coding: utf-8 -*-
"""道具资产登记（CRUD）——道具图生成后登记到项目配置，其他环节统一从这里读。

登记位置：项目根 `制作.json` 的 `assets.prop_registry`（结构化，含 name/rel/local/size/scope/usage）。
与 `fxai-standard/scripts/project_assets.py` 的 `prop_rels`（纯路径列表）并存：
  - prop_rels       = 纯 rel 路径列表，供 H3 多参考拼 images 用（下游只读）；
  - prop_registry   = 结构化登记（本模块），供增/查/改/删 + 门禁判定 scope 用。

CLI：
  python prop_assets.py add      --root <项目根> --json '<道具条目json或数组>'
  python prop_assets.py list     --root <项目根>
  python prop_assets.py get      --root <项目根> --name <道具名>
  python prop_assets.py update   --root <项目根> --name <道具名> --set '<字段json>'
  python prop_assets.py delete   --root <项目根> --name <道具名>
  python prop_assets.py rels     --root <项目根>          # 输出所有已登记道具的 rel 列表
  python prop_assets.py sync-rels --root <项目根>          # 把登记同步到 prop_rels（供 H3 挂图）
"""
from __future__ import print_function

import argparse
import io
import json
import os
import sys

KEY = 'prop_registry'
MANIFEST = '制作.json'


def _read(path):
    if not os.path.isfile(path):
        return {}
    try:
        with io.open(path, encoding='utf-8') as f:
            obj = json.load(f)
        return obj if isinstance(obj, dict) else {}
    except (OSError, ValueError):
        return {}


def _cfg_path(root):
    return os.path.join(root, MANIFEST)


def _write(root, cfg):
    path = _cfg_path(root)
    tmp = path + '.tmp'
    with io.open(tmp, 'w', encoding='utf-8', newline='\n') as f:
        f.write(json.dumps(cfg, ensure_ascii=False, indent=2) + '\n')
    os.replace(tmp, path)


def load(root):
    """读全部道具登记，返回 list[dict]。"""
    cfg = _read(_cfg_path(root))
    reg = (cfg.get('assets') or {}).get(KEY) or []
    return reg if isinstance(reg, list) else list(reg.values())


def get(root, name):
    """按道具名查（精确名，或 name 在别名里）。返回 dict 或 None。"""
    for item in load(root):
        if item.get('name') == name or name in (item.get('aliases') or []):
            return item
    return None


def add(root, item):
    """新增一件道具登记。同名则拒绝（用 update 改）。"""
    if not isinstance(item, dict) or not item.get('name'):
        raise ValueError('道具条目必须有 name')
    if get(root, item['name']):
        raise ValueError('道具「%s」已登记，改请用 update' % item['name'])
    cfg = _read(_cfg_path(root))
    if not cfg:
        # 项目配置还不存在时建最小骨架（由程序建，不手改）
        cfg = {'assets': {}}
    assets = cfg.get('assets') or {}
    reg = assets.get(KEY) or []
    reg.append(item)
    assets[KEY] = reg
    cfg['assets'] = assets
    _write(root, cfg)
    return item


def update(root, name, patch):
    """改一件道具登记（合并 patch）。"""
    cfg = _read(_cfg_path(root))
    assets = cfg.get('assets') or {}
    reg = assets.get(KEY) or []
    hit = False
    for i, item in enumerate(reg):
        if item.get('name') == name or name in (item.get('aliases') or []):
            merged = dict(item)
            merged.update(patch)
            reg[i] = merged
            hit = True
            break
    if not hit:
        raise ValueError('道具「%s」未登记' % name)
    assets[KEY] = reg
    cfg['assets'] = assets
    _write(root, cfg)
    return reg[i]


def delete(root, name):
    """删一件道具登记。"""
    cfg = _read(_cfg_path(root))
    assets = cfg.get('assets') or {}
    reg = assets.get(KEY) or []
    new = [x for x in reg if not (x.get('name') == name or name in (x.get('aliases') or []))]
    if len(new) == len(reg):
        raise ValueError('道具「%s」未登记' % name)
    assets[KEY] = new
    cfg['assets'] = assets
    _write(root, cfg)
    return True


def rels(root):
    """所有已登记道具的 rel 路径列表（供 H3 多参考拼 images）。"""
    return [x['rel'] for x in load(root) if x.get('rel')]


def sync_rels(root):
    """把登记同步到 project_assets 的 prop_rels（纯路径列表，H3 挂图下游读它）。"""
    try:
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                        'fxai-standard', 'scripts'))
        import project_assets as PA
    except ImportError:
        PA = None
    if PA:
        return PA.save(root, 'prop_rels', rels(root))
    cfg = _read(_cfg_path(root))
    assets = cfg.get('assets') or {}
    assets['prop_rels'] = rels(root)
    cfg['assets'] = assets
    _write(root, cfg)
    return assets['prop_rels']


def main():
    p = argparse.ArgumentParser(description='道具资产登记（CRUD）')
    sub = p.add_subparsers(dest='cmd')
    for cmd in ('add', 'list', 'get', 'update', 'delete', 'rels', 'sync-rels'):
        sp = sub.add_parser(cmd)
        sp.add_argument('--root', required=True)
        if cmd == 'add':
            sp.add_argument('--json', required=True, help='道具条目 json（对象或数组）')
        if cmd in ('get', 'update', 'delete'):
            sp.add_argument('--name', required=True)
        if cmd == 'update':
            sp.add_argument('--set', required=True, help='要改的字段 json')
    a = p.parse_args()
    root = a.root
    if a.cmd == 'add':
        data = json.loads(a.json)
        items = data if isinstance(data, list) else [data]
        for it in items:
            add(root, it)
            print('已登记道具:', it['name'])
    elif a.cmd == 'list':
        for it in load(root):
            print(json.dumps(it, ensure_ascii=False))
    elif a.cmd == 'get':
        it = get(root, a.name)
        print(json.dumps(it, ensure_ascii=False, indent=2) if it else '未登记: ' + a.name)
    elif a.cmd == 'update':
        print('已更新:', json.dumps(update(root, a.name, json.loads(a.set)), ensure_ascii=False))
    elif a.cmd == 'delete':
        delete(root, a.name)
        print('已删除:', a.name)
    elif a.cmd == 'rels':
        print('\n'.join(rels(root)))
    elif a.cmd == 'sync-rels':
        print('prop_rels 已同步:', sync_rels(root))
    else:
        p.print_help()
    return 0


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.exit(main())
