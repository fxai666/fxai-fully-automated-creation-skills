# -*- coding: utf-8 -*-
"""道具持有状态连续性门禁（程序化，零文本产物）。

根治「开场一方无剑、中途凭空有剑、13-14s 剑在脚下看不见、交锋段既脚踏又手持（一人两剑）」——
这是设计因果链缺口，不是渲染问题。判据唯一真源在 prop_spec_data.py 的 HOLD_* / LEGAL_HOLD_TRANSITIONS /
MUTEX_HOLD_PAIRS / HOLD_SIGNALS，本门禁不另抄一套。

三道判据：
  1. audit_mutex          物理互斥：同角色同镜不能既 underfoot 又 in_hand（一人两剑）
  2. audit_transitions    跨镜状态跳变必须有交代动作（拔剑/踏上/脱手/拾起…），否则=凭空出现/消失
  3. audit_opening        开场一致：第1镜一方 absent 而后全片持剑交锋 → 设计层就错了

挂链：drama_gate.gate_storyboard（规划阶段）与 gate_prompt（提示词阶段）各拦一次。
用法：python prop_continuity_gate.py <run脚本.py> [--json]
"""
from __future__ import print_function

import argparse
import io
import json
import os
import re
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
for _p in (_HERE, os.path.join(os.path.dirname(_HERE), "fxai-standard", "scripts")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import prop_spec_data as PSD

# 从规范读判据（唯一真源）
SHEATHED = PSD.HOLD_SHEATHED
ABSENT = PSD.HOLD_ABSENT
IN_HAND = PSD.HOLD_IN_HAND
UNDERFOOT = PSD.HOLD_UNDERFOOT
AIRBORNE = PSD.HOLD_AIRBORNE
SIGNALS = PSD.HOLD_SIGNALS
LEGAL = PSD.LEGAL_HOLD_TRANSITIONS
MUTEX = PSD.MUTEX_HOLD_PAIRS
DISTINCT = PSD.HOLD_DISTINCT_SIGNALS
ALL_STATES = (UNDERFOOT, AIRBORNE, SHEATHED, ABSENT, IN_HAND)  # 判定顺序：特殊态在前

_ROLE_HINT = ('女子', '男子', '女人', '男人', '少侠', '侠女', '女子', '人物', '侠客', '剑客')
_COLLECTIVE = ('两人', '双方', '二人', '彼此', '各自', '两人同时')


def _load_shots(path):
    with io.open(path, encoding='utf-8') as f:
        src = f.read()
    ns = {'__name__': '_prop_continuity_shots', '__file__': path}
    try:
        exec(compile(src, path, 'exec'), ns)
    except SystemExit:
        pass
    return ns.get('SHOTS', [])


def _detail(shot):
    """取「详细描述」段；无六段式结构则退回整段 prompt。"""
    p = shot.get('prompt') or ''
    m = re.search(r'详细描述:\s*(.*?)(?:\n整体音效:|\Z)', p, re.S)
    return m.group(1) if m else p


def _roles(shots):
    """从主体定义段解析角色（人）的 Subject 编号；道具/场景不持有剑。解析不到默认 {1,2}。"""
    for sh in shots:
        p = sh.get('prompt') or ''
        m = re.search(r'主体定义:\s*(.*?)(?:\n摘要:)', p, re.S)
        if not m:
            continue
        roles = set()
        for line in m.group(1).splitlines():
            mm = re.search(r'<Subject (\d+)> 是 <Picture \d+> 中的([^。]+)', line)
            if mm and any(h in mm.group(2) for h in _ROLE_HINT):
                roles.add(int(mm.group(1)))
        if roles:
            return roles
    return {1, 2}


def _subject_segments(detail, roles):
    """句子内按 <Subject N> 切段：每段归给紧邻其前的主语；无主语的「两人/双方」段归给所有主体。

    片段级归属避免两种误报：① 同句两个 Subject 时，后者的动作被摊给前者；
    ②「看着自己空手」只属 <Subject 2>，不该因同句有「两人」就扩散给两人。
    """
    seg = {r: [] for r in roles}
    for sent in re.split(r'[。；\n]', detail):
        if not sent.strip():
            continue
        cur = None
        for part in re.split(r'(<Subject \d+>)', sent):
            mm = re.match(r'<Subject (\d+)>', part)
            if mm:
                cur = int(mm.group(1))
                continue
            if not part.strip():
                continue
            if cur in roles:
                seg[cur].append(part)
            elif any(k in part for k in _COLLECTIVE):
                for r in roles:
                    seg[r].append(part)
            # 无主语且无「两人」的片段（风格句/时间轴）不归属，避免误报
    return {r: '\n'.join(v) for r, v in seg.items()}


def _states_in(text):
    """命中确定信号即认定状态；可多状态并存（如先手持后脱手）。

    否定优先：文本含「不另持剑/双手空着」等明确否定信号时，抑制 in_hand——
    否则「不另持剑」字面含「持剑」会把御剑态误判成一人两剑。
    """
    found = set()
    negate_hand = any(s in text for s in PSD.HOLD_NEGATE_IN_HAND)
    for st in ALL_STATES:
        if st == IN_HAND and negate_hand:
            continue
        for sig in SIGNALS.get(st, ()):
            if sig in text:
                found.add(st)
                break
    return found


def _explicit_states(shot):
    """显式 hold / prop_states 字段优先（人写的规划意图），返回 {role: set} 或 None。"""
    for key in PSD.HOLD_EXPLICIT_KEYS:
        if key not in shot:
            continue
        raw = shot[key]
        if isinstance(raw, dict):
            out = {}
            for r, v in raw.items():
                try:
                    r = int(r)
                except (ValueError, TypeError):
                    continue
                if isinstance(v, str):
                    out[r] = {v} if v in ALL_STATES else set()
                elif isinstance(v, (list, tuple, set)):
                    out[r] = set(x for x in v if x in ALL_STATES)
            return out
    return None


def _scan(shots):
    """返回 (per_shot, texts, roles)：每镜每角色的状态集合与该镜文本。"""
    roles = _roles(shots)
    per_shot, texts = {}, {}
    for i, sh in enumerate(shots, 1):
        detail = _detail(sh)
        explicit = _explicit_states(sh)
        segs = _subject_segments(detail, roles)
        st = {}
        tx = {}
        for r in roles:
            tx[r] = segs.get(r, '')
            if explicit is not None:
                st[r] = explicit.get(r, set())
            else:
                st[r] = _states_in(tx[r])
        per_shot[i], texts[i] = st, tx
    return per_shot, texts, roles


def audit_mutex(shots, per_shot=None, texts=None, roles=None):
    """物理互斥：同角色同镜不能既脚踏飞剑又手持剑（一人两剑）。"""
    if per_shot is None:
        per_shot, texts, roles = _scan(shots)
    out = []
    for i in sorted(per_shot):
        for r in sorted(per_shot[i]):
            states = per_shot[i][r]
            for a, b in MUTEX:
                if a in states and b in states:
                    t = texts[i].get(r, '') if texts else ''
                    if any(s in t for s in DISTINCT):
                        continue  # 明确写了「另一把剑」，允许
                    out.append(
                        "镜%d <Subject %d> 同镜既「%s」又「%s」——一人两剑物理矛盾："
                        "脚踏飞剑时手里不能再持剑交锋。二选一：①收剑踏剑、落台后再握剑交锋（写清转换）；"
                        "②明确写「另一把剑」并在主体定义里另立道具。"
                        % (i, r, a, b))
    return out


def audit_transitions(shots, per_shot=None, texts=None, roles=None):
    """跨镜状态跳变必须有交代动作；无交代=道具凭空出现/消失。"""
    if per_shot is None:
        per_shot, texts, roles = _scan(shots)
    out = []
    prev = {}
    for i in sorted(per_shot):
        for r in sorted(per_shot[i]):
            cur = per_shot[i][r]
            if not cur:
                continue
            old = prev.get(r)
            if not old:
                prev[r] = cur
                continue
            if cur & old:
                prev[r] = cur  # 有交集视为延续（含中途脱手等末态变化）
                continue
            t = texts[i].get(r, '') if texts else ''
            bad_pairs = []
            for p in old:
                for c in cur:
                    req = LEGAL.get((p, c))
                    if req is None:
                        bad_pairs.append((p, c, '非法跳变（无此转换范式）'))
                    elif not any(w in t for w in req):
                        bad_pairs.append((p, c, '缺交代动作「%s」' % "、".join(req)))
            if bad_pairs:
                desc = "；".join("%s→%s %s" % (p, c, why) for p, c, why in bad_pairs)
                out.append(
                    "镜%d <Subject %d> 持剑状态跨镜跳变无交代：%s。"
                    "本镜须写清转换动作（无剑→有剑写拔剑/出鞘；手持→脚踏写收剑踏上飞剑；"
                    "脚踏→手持写跃起握剑/落台；脱手→手持写拾起），否则 H3 每镜自由发挥，"
                    "观众看到剑凭空出现或消失。" % (i, r, desc))
            prev[r] = cur
    return out


def audit_opening(shots, per_shot=None, texts=None, roles=None):
    """开场一致：第1镜一方 absent 而后全片持剑交锋 → 设计层就错了。"""
    if per_shot is None:
        per_shot, texts, roles = _scan(shots)
    out = []
    first = per_shot.get(1, {})
    for r in sorted(first):
        if ABSENT not in first[r]:
            continue
        later = [i for i in sorted(per_shot) if i > 1 and IN_HAND in per_shot[i].get(r, set())]
        if not later:
            continue
        out.append(
            "镜1 <Subject %d> 状态为「未携带/双手负后」，但第 %s 镜起持剑交锋——"
            "开场一方有剑一方无剑，中段剑才凭空出现，是分镜设计层的因果缺口（不是渲染问题）。"
            "在第1镜就让双方持剑状态一致（按剑柄/未出鞘也可），或用一句取剑/解剑动作交代。"
            % (r, "、".join(str(x) for x in later[:4])))
    return out


def audit_all(shots):
    per_shot, texts, roles = _scan(shots)
    out = []
    out += audit_mutex(shots, per_shot, texts, roles)
    out += audit_transitions(shots, per_shot, texts, roles)
    out += audit_opening(shots, per_shot, texts, roles)
    return out


def main():
    p = argparse.ArgumentParser(description="道具持有状态连续性门禁")
    p.add_argument('run', help='SHOTS 真值源 .py')
    p.add_argument('--json', action='store_true', help='JSON 输出（含逐镜状态）')
    a = p.parse_args()
    shots = _load_shots(a.run)
    per_shot, texts, roles = _scan(shots)
    bad = audit_all(shots)
    if a.json:
        dump = {
            'roles': sorted(roles),
            'states': {str(i): {str(r): sorted(per_shot[i][r]) for r in sorted(per_shot[i])}
                       for i in sorted(per_shot)},
            'issues': bad,
        }
        print(json.dumps(dump, ensure_ascii=False, indent=2))
    else:
        print("=== 道具持有状态连续性（角色 %s）===" % sorted(roles))
        for i in sorted(per_shot):
            print("  镜%-2d %s" % (i, "  ".join(
                "S%d=%s" % (r, "/".join(sorted(per_shot[i][r])) or "?")
                for r in sorted(per_shot[i]))))
        if bad:
            print("\n[道具连续性门禁] 未通过（%d 项）：" % len(bad))
            for e in bad:
                print("  - " + e)
            return 1
        print("\n[道具连续性门禁] 通过：无一人两剑、跨镜状态跳变均有交代、开场持剑状态一致")
    return 1 if bad else 0


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    sys.exit(main())
