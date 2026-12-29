#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""生成并校验「意图路由索引」（scripts/route_index_data.py）。

数据源（只取技能目录自身，不引用任何打包/分发产物）：
  1. 包根 SKILL.md 第二节清单：分组归属与技能全集
  2. 各技能目录 SKILL.md 的 frontmatter description：触发词、产出、边界指向

用法
  python -B gen_route_index.py                 # 重新生成索引数据
  python -B gen_route_index.py --check         # 只校验，索引与数据源一致则退出码 0
  python -B gen_route_index.py --skills-root <dir> --out <py>
"""
from __future__ import print_function

import argparse
import io
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_SKILLS_ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
DEFAULT_OUT = os.path.abspath(os.path.join(HERE, 'route_index_data.py'))

TITLE_TMPL = '# 意图路由索引（%d 技能）'
INTRO = [
    '> 🔴 创意先行（最高优先级路由）：用户从零提出创作意图（「做条带货视频 / 做个卖货视频 / 电商带货 / 帮我做一首 MV / 帮我做个短剧 / 帮我生成一个广告 / 做条宣传片 / 做个口播视频 / 做个 PPT 视频 / 用这几张图这段话出个作品」）或给了素材只说需求（「不知道怎么做 / 你来创意 / 帮我们进行创意 / 根据这些来生成一个 XX」）时，首次一律命中 `fxai-creative-dev` 五步出方案，确认后 `launch` 接续对应下游产线；若已给全规格、分镜与创意方向并明确点名直接执行，或只要单点产物（一句文案 / 一首歌 / 一张图 / 一次换脸），则直奔对应能力。禁止直接跳到制作管线或按工作区旧 config 猜角色，角色真相源为 `~/.workbuddy/fxai_global.json`。创意层统一归为供料层：方案包与派单卡只提供故事/意象/人物/道具/轴线等指导性供料，各产线按自身规则消化，场景数/镜长/资产登记/门禁以本产线真相源为准，禁止把创意建议写死覆盖管线算法。带货/卖货视频先命中创意层并挂载商品供料层，确认后按出镜形态分派到现有生成产线。',
    '> 用户说要做某件事时，先在本表按「意图 / 触发」找到技能，再读该技能的 `SKILL.md` 拿命令与参数。',
    '> 本表只回答「用哪个技能、产出什么、边界去哪」，命令细节不在此重复。',
    '> 本数据由 `scripts/gen_route_index.py` 从各技能 `SKILL.md` 的 description 生成；改过 description 后重跑，`--check` 校验一致性。',
]


def read_text(path):
    with io.open(path, 'r', encoding='utf-8') as f:
        return f.read()


def parse_groups(pack_md):
    """解析包根清单的分组与技能顺序。"""
    groups = []
    cur = None
    for line in pack_md.splitlines():
        m = re.match(r'^###\s+(.+?)\s*$', line)
        if m:
            cur = {'title': m.group(1).strip(), 'skills': []}
            groups.append(cur)
            continue
        m = re.match(r'^-\s+`(fxai-[A-Za-z0-9_-]+)`', line)
        if m and cur is not None:
            cur['skills'].append(m.group(1))
    return [g for g in groups if g['skills']]


def skill_description(skills_root, skill_id):
    path = os.path.join(skills_root, skill_id, 'SKILL.md')
    if not os.path.exists(path):
        return ''
    m = re.search(r'^description:[ \t]*(.+)$', read_text(path), re.M)
    return m.group(1).strip() if m else ''


def first_sentence(text, limit=60):
    text = text.strip()
    for sep in ['。当用户', '；当用户', '。用于', '；用于', '。当需要', '；当需要']:
        if sep in text:
            text = text.split(sep)[0]
            break
    text = text.strip('。 ')
    if len(text) > limit:
        text = text[:limit].rstrip('，、 ') + '…'
    return text


def clip(text, limit):
    text = text.strip().strip('。 ')
    if len(text) > limit:
        text = text[:limit].rstrip('，、； ') + '…'
    return text


def triggers_from_description(desc):
    """从 description 的「当…」片段抽触发词，按 /、切分取前 3 个。"""
    m = re.search(r'当(?:用户|需要|要|新建|修改)[^。]*', desc)
    seg = m.group(0) if m else desc
    out = []
    for block in re.findall(r'「([^」]+)」', seg):
        for t in re.split(r'[/、]', block):
            t = t.strip()
            if t and t not in out:
                out.append(t)
    return out[:3]


def bound_targets(desc, skill_id, valid_ids):
    """边界列从 description 指向的其它技能抽，只认包内真技能。"""
    targets = []
    for tid in re.findall(r'fxai-[A-Za-z0-9_-]+', desc):
        if tid != skill_id and tid in valid_ids and tid not in targets:
            targets.append(tid)
    return '→ ' + ' / '.join(targets[:3]) if targets else '—'


def build_index(skills_root):
    pack_md_path = os.path.join(skills_root, 'SKILL.md')
    groups = parse_groups(read_text(pack_md_path))
    valid_ids = set(sum([g['skills'] for g in groups], []))

    lines = [TITLE_TMPL % len(valid_ids), '']
    lines.extend(INTRO)
    lines.append('')

    seen = set()
    for g in groups:
        rows = []
        for sid in g['skills']:
            if sid in seen:
                continue
            seen.add(sid)
            desc = skill_description(skills_root, sid)
            says = triggers_from_description(desc)
            one = clip(first_sentence(desc, 42), 42)
            bound = bound_targets(desc, sid, valid_ids)
            intent = '、'.join(says) if says else '—'
            one = one or '（见该技能 SKILL.md）'
            rows.append('| %s | `%s` | %s | %s |' % (intent, sid, one, bound))
        if not rows:
            continue
        lines.append('## %s' % g['title'])
        lines.append('')
        lines.append('| 意图 / 触发 | 技能 | 产出 | 边界 / 下一步 |')
        lines.append('|---|---|---|---|')
        lines.extend(rows)
        lines.append('')

    lines.append('## 使用口径')
    lines.append('')
    lines.append('- 命中技能后只读该技能的 `SKILL.md`，按其命令与参数执行；本表不提供命令。')
    lines.append('- 表内没有的意图：回包根 `SKILL.md` 清单核对技能目录，或问用户要哪一类产出。')
    lines.append('- 技能 `description` 改动后重跑本脚本，`--check` 退出码 0 才算索引与数据源一致。')
    lines.append('')
    return '\n'.join(lines)


def main():
    ap = argparse.ArgumentParser(description='生成或校验意图路由索引')
    ap.add_argument('--skills-root', default=DEFAULT_SKILLS_ROOT)
    ap.add_argument('--out', default=DEFAULT_OUT)
    ap.add_argument('--check', action='store_true', help='只校验，不写文件')
    args = ap.parse_args()

    content = build_index(args.skills_root)

    if args.check:
        if not os.path.exists(args.out):
            print('缺少索引数据：%s' % args.out)
            return 1
        import importlib.util
        sp = importlib.util.spec_from_file_location('_route_index_check', args.out)
        mod = importlib.util.module_from_spec(sp)
        sp.loader.exec_module(mod)
        if getattr(mod, 'TEXT', '').strip() == content.strip():
            print('索引数据与数据源一致（%d 行）' % len(content.splitlines()))
            return 0
        print('索引数据与数据源不一致，重跑 gen_route_index.py 重新生成')
        return 1

    data = 'LABEL = "意图路由索引"\n\nTEXT = r"""%s"""\n' % content
    with io.open(args.out, 'w', encoding='utf-8', newline='\n') as f:
        f.write(data)
    print('已写入 %s（%d 行）' % (args.out, len(content.splitlines())))
    return 0


if __name__ == '__main__':
    sys.exit(main())
