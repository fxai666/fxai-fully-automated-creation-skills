#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""项目记忆空间：每个项目目录自带 `.workbuddy/memory/`，口径与日志都随项目走。

用法:
    python project_memory.py init   <项目根>          # 建目录 + MEMORY.md 指向 _fxai_memory.md
    python project_memory.py check  <项目根> [--json] # 校验空间存在且正文未分叉（退出码 0/1）
    python project_memory.py log    <项目根> --text "一句话"   # 追加到 <项目根>/.workbuddy/memory/YYYY-MM-DD.md
    python project_memory.py audit  <工作区根> [--json]        # 查工作区记忆里是否混进项目口径
    python project_memory.py repair <项目根>          # 链接断了/正文分叉时按真身重建

口径：记忆真身 = `<项目根>/_fxai_memory.md`（脚本维护，门禁可读）；
      `<项目根>/.workbuddy/memory/MEMORY.md` 是指向它的**相对符号链接**（不复制、不双写），
      项目日志一律落 `<项目根>/.workbuddy/memory/YYYY-MM-DD.md`。
      工作区 `<A>/.workbuddy/memory/` 只留跨项目判据，出现项目专有路径即判错层。

退出码：0 通过 / 1 不合规 / 2 参数或环境错误
"""
import argparse
import hashlib
import io
import json
import os
import re
import sys

sys.dont_write_bytecode = True

REAL = '_fxai_memory.md'
SPACE = os.path.join('.workbuddy', 'memory')
MEMORY_MD = 'MEMORY.md'
LOG_RE = re.compile(r'^\d{4}-\d{2}-\d{2}\.md$')
KEEP_LOGS = 2
LOG_SPACES = (os.path.join('.workbuddy', 'memory'), os.path.join('.workbuddy-ai', 'memory'))


def _abs(root, *parts):
    return os.path.join(os.path.abspath(root), *parts)


def _md5(path):
    h = hashlib.md5()
    with open(path, 'rb') as fp:
        for chunk in iter(lambda: fp.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def link_state(path):
    """返回 (kind, target)：symlink / hardlink / copy / missing。"""
    if not os.path.lexists(path):
        return 'missing', None
    if os.path.islink(path):
        return 'symlink', os.readlink(path)
    real = _abs(os.path.dirname(os.path.dirname(os.path.dirname(path))), REAL)
    if os.path.isfile(real):
        try:
            if os.stat(path).st_ino == os.stat(real).st_ino:
                return 'hardlink', real
        except OSError:
            pass
        if _md5(path) == _md5(real):
            return 'copy', real
    return 'diverged', real


def _write_skeleton(real_path):
    with io.open(real_path, 'w', encoding='utf-8') as fp:
        fp.write(u'# 项目记忆（%s）\n\n'
                 u'> 本文件是项目口径真身，由 `fxai_project.py memory` 维护；'
                 u'日志写 `.workbuddy/memory/YYYY-MM-DD.md`。\n\n'
                 u'## 约定\n\n## 决策\n\n## 待办\n' % os.path.basename(os.path.dirname(real_path)))


def _link(target_rel, link_path, real_path):
    """优先相对符号链接（真身被整体替换也不会断），退硬链接，最后退复制。"""
    for fn in ('symlink', 'hardlink'):
        try:
            if os.path.lexists(link_path):
                os.remove(link_path)
            if fn == 'symlink':
                os.symlink(target_rel, link_path)
            else:
                os.link(real_path, link_path)
            return fn
        except (OSError, NotImplementedError, AttributeError):
            continue
    with open(real_path, 'rb') as src, open(link_path, 'wb') as dst:
        dst.write(src.read())
    return 'copy'


def init(root, repair=False):
    """建项目记忆空间；已存在则不覆盖日志，只补齐缺失项。返回动作列表。"""
    root = os.path.abspath(root)
    acts = []
    if not os.path.isdir(root):
        raise SystemExit('项目目录不存在：%s' % root)
    space = _abs(root, SPACE)
    if not os.path.isdir(space):
        os.makedirs(space)
        acts.append('建目录 %s' % SPACE)
    real = _abs(root, REAL)
    if not os.path.isfile(real):
        _write_skeleton(real)
        acts.append('建口径骨架 %s' % REAL)
    link = _abs(root, SPACE, MEMORY_MD)
    kind, _ = link_state(link)
    if kind in ('missing', 'diverged') or repair:
        how = _link(os.path.join('..', '..', REAL), link, real)
        acts.append('%s MEMORY.md（%s）' % ('重建' if kind != 'missing' else '建', how))
    return acts


def check(root):
    """返回 (ok, msg, detail)。"""
    root = os.path.abspath(root)
    real = _abs(root, REAL)
    space = _abs(root, SPACE)
    detail = {'root': root, 'space': SPACE, 'real': REAL}
    if not os.path.isfile(real):
        return False, '%s 缺失：项目未建档（先跑 fxai_project.py init）' % REAL, detail
    if not os.path.isdir(space):
        return False, '%s 缺失：项目记忆空间须在项目目录内（project_memory.py init）' % SPACE, detail
    link = _abs(root, SPACE, MEMORY_MD)
    kind, target = link_state(link)
    detail.update({'link': kind, 'target': target})
    if kind == 'missing':
        return False, '%s/%s 缺失' % (SPACE.replace('\\', '/'), MEMORY_MD), detail
    if kind == 'diverged':
        return False, 'MEMORY.md 与 %s 正文分叉（双写），跑 project_memory.py repair 重建链接' % REAL, detail
    if os.path.getsize(real) == 0:
        return False, '%s 为空' % REAL, detail
    logs = [f for f in os.listdir(space) if LOG_RE.match(f)] if os.path.isdir(space) else []
    detail['logs'] = logs
    return True, '空间就绪（链接=%s，日志 %d 份）' % (kind, len(logs)), detail


PROJ_REF_RE = re.compile(r'(?:K|I|J|H|G|F|E|D|C):[\\/].+|[\u4e00-\u9fa5\w\-]+/[\u4e00-\u9fa5\w\-]+/')


def audit(workspace):
    """工作区记忆只装跨项目通用口径：出现 <工作区>/<子目录>/ 形式的项目路径即判错层。"""
    ws = os.path.abspath(workspace)
    space = _abs(ws, SPACE)
    hits = []
    if not os.path.isdir(space):
        return 0, '工作区记忆目录不存在（无需审计）', {'workspace': ws, 'hits': []}
    subs = set()
    for name in os.listdir(ws):
        p = os.path.join(ws, name)
        if os.path.isdir(p) and not name.startswith('.'):
            subs.add(name)
    for fn in sorted(os.listdir(space)):
        if not fn.lower().endswith('.md'):
            continue
        path = os.path.join(space, fn)
        try:
            with io.open(path, 'r', encoding='utf-8') as fp:
                lines = fp.readlines()
        except Exception:
            continue
        for i, ln in enumerate(lines, 1):
            for sub in subs:
                if sub in ln and ('/' in ln or '\\' in ln):
                    hits.append({'file': fn, 'line': i, 'text': ln.strip()[:120], 'project': sub})
                    break
    if hits:
        return 1, '工作区记忆混入 %d 条项目口径（应搬进项目 .workbuddy/memory/）' % len(hits), \
               {'workspace': ws, 'hits': hits}
    return 0, '干净：工作区只留跨项目判据', {'workspace': ws, 'hits': []}


def prune(root, keep=KEEP_LOGS):
    """日文件只保留最新 keep 份，更早的永久删除。返回删掉的文件名列表。"""
    removed = []
    for sp in LOG_SPACES:
        d = _abs(root, sp)
        if not os.path.isdir(d):
            continue
        logs = sorted(f for f in os.listdir(d) if LOG_RE.match(f))
        old = logs[:-keep] if keep > 0 else logs
        for f in old:
            os.remove(os.path.join(d, f))
            removed.append(os.path.join(d, f))
    return removed


def append_log(root, text):
    import datetime
    root = os.path.abspath(root)
    init(root)
    day = datetime.date.today().isoformat()
    path = _abs(root, SPACE, day + '.md')
    new = not os.path.isfile(path)
    with io.open(path, 'a', encoding='utf-8') as fp:
        if new:
            fp.write(u'# %s 项目日志\n\n' % day)
        fp.write(u'- %s\n' % text.strip())
    prune(root)
    return path


def main(argv):
    ap = argparse.ArgumentParser(description='项目记忆空间（随项目走）')
    sub = ap.add_subparsers(dest='cmd')
    for name in ('init', 'check', 'repair', 'audit'):
        p = sub.add_parser(name)
        p.add_argument('root')
        p.add_argument('--json', action='store_true')
    p = sub.add_parser('log')
    p.add_argument('root')
    p.add_argument('--text', required=True)
    p = sub.add_parser('prune')
    p.add_argument('root')
    p.add_argument('--keep', type=int, default=KEEP_LOGS)
    a = ap.parse_args(argv[1:])
    if not a.cmd:
        print(__doc__)
        return 2
    if a.cmd == 'prune':
        rm = prune(a.root, a.keep)
        print('已清理 %d 份旧日志' % len(rm))
        for x in rm:
            print('  - %s' % x)
        return 0
    if a.cmd == 'audit':
        rc, msg, detail = audit(a.root)
    elif a.cmd == 'check':
        ok, msg, detail = check(a.root)
        rc = 0 if ok else 1
    elif a.cmd == 'log':
        path = append_log(a.root, a.text)
        print('已追加：%s' % path)
        return 0
    else:
        acts = init(a.root, repair=(a.cmd == 'repair'))
        msg = '；'.join(acts) if acts else '已就绪，无需变更'
        detail, rc = {'root': os.path.abspath(a.root), 'acts': acts}, 0
    if getattr(a, 'json', False):
        print(json.dumps({'ok': rc == 0, 'msg': msg, 'detail': detail}, ensure_ascii=False, indent=1))
    else:
        print(('OK   ' if rc == 0 else 'FAIL ') + msg)
    return rc


if __name__ == '__main__':
    sys.exit(main(sys.argv))
