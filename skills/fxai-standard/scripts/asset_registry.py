# -*- coding: utf-8 -*-
"""统一资产清单（CRUD）——人物 / 场景 / 道具各有独立清单文件，跨管线通用。

解耦原则：三类资产各有自己的清单文件，不耦合到 project_def.json 或 制作.json；
程序按 kind 固定路由读写，所有管线（短剧 / 剧情 MV / 广告 / 数字人等）共用这一套、
共用同一套文件名与字段口径。

登记位置（按 kind 固定路由，见 FILE_OF）：
  - character → <项目根>/assets/人物清单.json
  - scene     → <项目根>/assets/场景清单.json
  - prop      → <项目根>/assets/道具清单.json

三类资产共用一个全局编号空间 server_index（000,001,002...），按编号取图、按名查资产。
条目字段：name / server_index / server_rel（或 ref）/ local / shared / md5 / bytes / synced_at。
shared=true 或 ref 指向公用目录且无 local 的条目按共享直引处理，不拷进项目目录。

老项目兼容：独立清单文件不存在时，character/scene 回退读 project_def.json 的
characters/scenes 区块；写入一律落独立清单文件。migrate 命令可把老区块导入独立文件。

CLI：
  python asset_registry.py list    --root <项目根> [--kind character|scene|prop|all]
  python asset_registry.py get     --root <项目根> --name <名>
  python asset_registry.py add     --root <项目根> --kind <类型> --json '<条目json>'
        （不传 server_index 时自动分配下一个空号）
  python asset_registry.py update  --root <项目根> --name <名> --set '<字段json>'
  python asset_registry.py delete  --root <项目根> --name <名>
  python asset_registry.py refs    --root <项目根> [--kind ...]   # 输出 server_rel 列表
  python asset_registry.py migrate --root <项目根>                # 老 project_def 区块导入独立清单
"""
from __future__ import print_function

import argparse
import io
import json
import os
import sys

KINDS = ('character', 'scene', 'prop')
FILE_OF = {
    'character': os.path.join('assets', '人物清单.json'),
    'scene': os.path.join('assets', '场景清单.json'),
    'prop': os.path.join('assets', '道具清单.json'),
}
PROP_FILE = FILE_OF['prop']
LEGACY_SECTION = {'character': 'characters', 'scene': 'scenes'}
SECTION = LEGACY_SECTION


def path_of(root, kind):
    """按 kind 返回该资产独立清单文件路径（程序固定路由）。"""
    if kind not in FILE_OF:
        raise ValueError('未知资产类型 %s（可用 %s）' % (kind, ','.join(KINDS)))
    return os.path.join(root, FILE_OF[kind])


def _read_json(path):
    if not os.path.isfile(path):
        return None
    try:
        with io.open(path, encoding='utf-8') as f:
            obj = json.load(f)
        return obj if isinstance(obj, dict) else None
    except (OSError, ValueError):
        return None


def _legacy_bucket(root, kind):
    sec = LEGACY_SECTION.get(kind)
    if not sec:
        return None
    pd = _read_json(os.path.join(root, 'project_def.json'))
    if not pd:
        return None
    bucket = pd.get(sec)
    return bucket if isinstance(bucket, dict) else None


def _bucket(root, kind):
    """取该 kind 的资产字典：独立清单优先，缺失时回退老 project_def 区块。"""
    data = _read_json(path_of(root, kind))
    if data is not None:
        return dict(data)
    return dict(_legacy_bucket(root, kind) or {})


def _write(root, kind, bucket):
    path = path_of(root, kind)
    d = os.path.dirname(path)
    if d and not os.path.isdir(d):
        os.makedirs(d)
    tmp = path + '.tmp'
    with io.open(tmp, 'w', encoding='utf-8', newline='\n') as f:
        f.write(json.dumps(bucket, ensure_ascii=False, indent=2) + '\n')
    os.replace(tmp, path)


def next_index(root):
    """分配下一个全局 server_index（跨所有清单文件取最大值 +1，保证编号唯一）。"""
    used = []
    for k in KINDS:
        for v in _bucket(root, k).values():
            if isinstance(v, dict) and v.get('server_index') is not None:
                used.append(int(v['server_index']))
    return max(used) + 1 if used else 0


def load(root, kind='all'):
    """返回 {kind: {name: item}} 或某 kind 的字典。"""
    if kind != 'all':
        if kind not in FILE_OF:
            raise ValueError('未知资产类型 %s' % kind)
        return _bucket(root, kind)
    return {k: _bucket(root, k) for k in KINDS}


def _find(root, name):
    """返回 (kind, key, item)；未找到返回 (None, None, None)。"""
    for k in KINDS:
        for key, item in _bucket(root, k).items():
            if isinstance(item, dict) and (item.get('name') == name or key == name):
                return k, key, item
    return None, None, None


def get(root, name):
    return _find(root, name)[2]


def feature_of(root, name):
    """角色资产登记「特征」字段——与普通人类基线对比后、同阵容内独占的区别性固有标志。

    提炼口径（按优先级）：① 生图提示词（anchor / 形象设定）优先；② 无提示词时用参考图识别。
    以普通人类为参照找出非人特征，再与同阵容其他角色交叉去重，只留能区分角色的独占标志
    （如「带翅膀」「机械机体」），且只写大面形状外观级标志；五官细节（竖瞳 / 耳后银纹 / 尖耳 / 额头光纹）
    与多人共有的标志记「共有非人特征」，不进本字段。
    服装 / 发型 / 穿搭 / 颜色 / 配饰一律不进本字段。
    特征只在资产登记这一层维护，下游主体定义 / 门禁 / 提示词转换统一调本出口取用，
    不各自解析清单、不各自拼类型词。
    """
    item = get(root, name) or {}
    return str(item.get('特征') or '').strip()


def feature_evidence_of(root, name):
    """「特征」的提炼依据（提示词原文或图片识别结论），供审核与溯源。"""
    item = get(root, name) or {}
    return str(item.get('特征依据') or '').strip()


def shared_features_of(root, name):
    """相对普通人有别、但同阵容多人共有的非人标志，不进主体定义特征位。"""
    item = get(root, name) or {}
    return str(item.get('共有非人特征') or '').strip()


def _require_features(item, kind, name):
    """登记硬要求：人物 / 场景必须带特色描述与特征依据，人物还须显式写「特征」字段。"""
    if kind not in ('character', 'scene'):
        return
    miss = []
    if not str(item.get('特色描述') or '').strip():
        miss.append('特色描述')
    if not str(item.get('特征依据') or '').strip():
        miss.append('特征依据')
    if kind == 'character' and '特征' not in item:
        miss.append('特征（无独占标志填 ""）')
    if miss:
        raise ValueError('资产「%s」（%s）登记缺字段：%s；须从形象锚点 / 参考图提炼并写入'
                         % (name, kind, '、'.join(miss)))


def audit_features(root, kind='all'):
    """逐条核对资产登记是否带特色描述与特征依据，返回违规列表。"""
    bad = []
    for k in (KINDS if kind == 'all' else (kind,)):
        for name, item in _bucket(root, k).items():
            if not isinstance(item, dict):
                continue
            try:
                _require_features(item, k, item.get('name') or name)
            except ValueError as e:
                bad.append(str(e))
    return bad


def add(root, kind, item):
    """新增资产。kind=character|scene|prop；item 必须有 name；server_index 缺省跨文件自动分配。"""
    if kind not in FILE_OF:
        raise ValueError('未知资产类型 %s（可用 %s）' % (kind, ','.join(KINDS)))
    if not isinstance(item, dict) or not item.get('name'):
        raise ValueError('资产条目必须有 name')
    _require_features(item, kind, item['name'])
    bucket = _bucket(root, kind)
    if any((v.get('name') if isinstance(v, dict) else k) == item['name'] for k, v in bucket.items()):
        raise ValueError('资产「%s」已登记（%s），改请用 update' % (item['name'], kind))
    rec = dict(item)
    if rec.get('server_index') is None:
        rec['server_index'] = next_index(root)
    key = rec.get('key') or rec['name']
    rec.pop('key', None)
    bucket[key] = rec
    _write(root, kind, bucket)
    return rec


def update(root, name, patch):
    kind, key, item = _find(root, name)
    if not item:
        raise ValueError('资产「%s」未登记' % name)
    bucket = _bucket(root, kind)
    item.update(patch)
    _require_features(item, kind, item.get('name') or name)
    bucket[key] = item
    _write(root, kind, bucket)
    return item


def delete(root, name):
    kind, key, item = _find(root, name)
    if not item:
        raise ValueError('资产「%s」未登记' % name)
    bucket = _bucket(root, kind)
    del bucket[key]
    _write(root, kind, bucket)
    return True


def refs(root, kind='all'):
    """所有资产的 server_rel 列表（跨清单文件，按 server_index 排序），供程序挂参考图。"""
    out = []
    kinds = KINDS if kind == 'all' else (kind,)
    for k in kinds:
        for v in _bucket(root, k).values():
            if isinstance(v, dict):
                rel = v.get('server_rel') or v.get('ref')
                if rel:
                    out.append((int(v.get('server_index', 999)), v.get('name', ''), rel))
    return [(rel, name) for _, name, rel in sorted(out)]


def migrate(root, kinds=None):
    """把老 project_def.json 的 characters/scenes 区块导入独立清单（幂等，保留老区块不改）。"""
    done = {}
    for k in (kinds or KINDS):
        legacy = _legacy_bucket(root, k)
        if not legacy:
            continue
        cur = _read_json(path_of(root, k)) or {}
        nxt = next_index(root)
        added = []
        for name, item in legacy.items():
            if name not in cur and isinstance(item, dict):
                rec = dict(item)
                rec.setdefault('name', name)
                if rec.get('server_index') is None:
                    rec['server_index'] = nxt
                    nxt += 1
                cur[name] = rec
                added.append(name)
        if added:
            _write(root, k, cur)
        done[k] = added
    return done


def main():
    p = argparse.ArgumentParser(description='统一资产清单（人物/场景/道具 CRUD）')
    sub = p.add_subparsers(dest='cmd')
    for cmd in ('list', 'get', 'add', 'update', 'delete', 'refs', 'migrate'):
        sp = sub.add_parser(cmd)
        sp.add_argument('--root', required=True)
        if cmd in ('list', 'refs'):
            sp.add_argument('--kind', choices=KINDS + ('all',), default='all')
        if cmd in ('get', 'update', 'delete'):
            sp.add_argument('--name', required=True)
        if cmd == 'add':
            sp.add_argument('--kind', choices=KINDS, required=True)
            sp.add_argument('--json', required=True)
        if cmd == 'update':
            sp.add_argument('--set', required=True)
        if cmd == 'migrate':
            sp.add_argument('--kind', choices=KINDS, default=None)
    a = p.parse_args()
    root = a.root
    if a.cmd == 'list':
        data = load(root, a.kind)
        print(json.dumps(data, ensure_ascii=False, indent=2))
    elif a.cmd == 'get':
        it = get(root, a.name)
        print(json.dumps(it, ensure_ascii=False, indent=2) if it else '未登记: ' + a.name)
    elif a.cmd == 'add':
        rec = add(root, a.kind, json.loads(a.json))
        print('已登记[%s]: %s (server_index=%s)' % (a.kind, rec['name'], rec['server_index']))
    elif a.cmd == 'update':
        print('已更新:', json.dumps(update(root, a.name, json.loads(a.set)), ensure_ascii=False))
    elif a.cmd == 'delete':
        delete(root, a.name)
        print('已删除:', a.name)
    elif a.cmd == 'refs':
        for rel, name in refs(root, a.kind):
            print('%s  %s' % (rel, name))
    elif a.cmd == 'migrate':
        print('已迁移:', json.dumps(migrate(root, a.kind), ensure_ascii=False))
    else:
        p.print_help()
    return 0


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.exit(main())
