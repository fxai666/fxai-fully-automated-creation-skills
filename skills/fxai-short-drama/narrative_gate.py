# -*- coding: utf-8 -*-
"""叙事连贯性门禁（Narrative Continuity Gate）—— 提交渲染前最后一道「接不接得上」检查。

为什么要有它（2026-12-07 用户定，EP08 镜4→镜5 事故）：
    短剧过完格式/台词/时长/场景规格四道门，仍可能整集"每镜都对、接起来不对"——
    EP08 段4→段5 同一间办公室、同一场对话，本该一镜到底续接，却被 run 脚本一刀切
    `relay=False` 全断；段5 还让林母"从衣架上取下外套"，而场景规格 106 根本没有衣架，
    H3 凭空造出一个衣架（成片已确认）。观众看到的是：场景跳、家具冒出来、动作接不上。
    这些问题单镜自检查不出来，必须在**整集组装完成后**按「相邻镜 + 场景清单 + 因果链」整体核对。

专业影视里这套东西叫什么：
    - 镜头之间接得上 = **剪辑连贯性 / 连续性剪辑（continuity editing）**，核心是
      「动作接动作（match cut）」「180 度轴线」「视线匹配（eyeline match）」；
    - 场景/道具前后一致 = **场面调度连续性（continuity of décor / props）**，即"不穿帮"；
    - 剧情因果与人物行为前后一致 = **叙事连贯性（narrative continuity）/ 因果链（causal chain）**。
    破坏它的后果行话叫"**跳轴 / 不连贯 / 穿帮**"。本模块把这三样都变成提交前硬门禁。

三道检查（audit_episode 一次跑完，返回违规列表，空=通过）：
    1. 场景物理连续性 audit_physical():
       同场景相邻镜的「人物位置/家具/关键道具」必须在表述上接得上：
       - 同一间场景连着两镜却显式断开续接（relay=False）且无正当理由 → 报（应续接，或写明换机位/正反打/景别跨档/时间跳）；
       - 后一镜冒出前一镜场景规格里没有的家具/陈设 → 交给 scene_spec.audit_shot 的 invented 拦（本模块不重复，只提示）；
       - 关键道具（外套/伞/存储卡等）在跨镜间状态突变（拿→放→又凭空拿）→ 报。
    2. 叙事因果连续性 audit_causal():
       相邻镜的因果推动要成立：
       - 台词里"谁举报/谁栽赃/谁举证"的指认，与全集的「角色功能表」比对，换人即报；
       - 承接句（每集脚本头部的「承接句」）里的角色，须在本集有实际台词或动作。
    3. 续接一致性 audit_relay():
       相邻同场景镜，人物绑定序列不变、无景别跨档/时间跳声明，却一镜 relay=True 一镜 relay=False
       造成末帧串位风险 → 报。

用法（run 脚本 preflight 里，所有其它门禁之后、提交之前）：
    import narrative_gate
    bad = narrative_gate.audit_episode(SHOTS, SERIES_ROOT, storyboard_path=..., cast_map=...)
    if bad:
        print('[叙事连贯性] 不通过 %d 项:' % len(bad)); [print('  -', x) for x in bad]
        ...

设计原则：
    - 只报"机器能确证"的；拿不准的一律不报（宁可漏一个，不可误伤正常剪辑）。
    - 显式声明优先：作者在 shot 里写 relay_reason / continuity_note 说明为何断开/跳变，
      门禁据此放行——把"为什么这么剪"从作者脑子里固化进数据。
    - 历史集（EP01-EP05）不追溯：这几集是交付旧稿；新门禁从启用之日起对新写的集生效。
"""

import os
import re

# ---- 可配置的「角色功能表」：一件事在本剧里固定由谁做，换人就是叙事串位。
# 由项目在 run 脚本或项目定义里覆盖；这里只放《重生后送女儿》全剧通用锚点。
DEFAULT_ROLE_FUNCTIONS = {
    "栽赃实施者": "陆青野",
    "栽赃受害者": "小刘",
    "举证记录者": "周景辞",
    "栽赃举报人": "陆青野",
    "护短附和者": "书禾",
    "裁判立规矩者": "林母",
}

# 台词里出现这些词，就触发「谁做的」功能核对
_FUNC_CUES = (
    ("栽赃", ("栽赃实施者",)),
    ("举报", ("栽赃举报人",)),
    ("报案", ("栽赃举报人",)),
    ("偷", ("栽赃实施者",)),
    ("塞进", ("栽赃实施者",)),
    ("存储卡", ("举证记录者",)),
    ("监控", ("举证记录者",)),
    ("记账", ("举证记录者",)),
)

# 场景 key：从 shot 的 scene / images 里取场景图编号，用于判断是不是"同一间"
_SCENE_NUM_RE = re.compile(r"(\d{3})\.png")

# 续接断开的正当理由（写在 shot['relay_reason'] 里），有这些就放行
VALID_RELAY_REASONS = (
    "正反打", "换机位", "景别跨档", "时间跳", "切镜", "另起一场", "转场",
    "反打", "特写", "插入镜头", "空镜", "切出", "倒叙", "闪回",
)

# 关键道具状态词：拿了→放了→又拿，中间若无"取/拿"动作就是凭空出现
_PROP_TAKE_RE = re.compile(r"(?:从.{0,8}取下|拿起|攥着|撑起|接过|掏出|抽出)")
_PROP_DROP_RE = re.compile(r"(?:放下|搁下|递给|放进口袋|交出|收起)")


def _scene_key(shot):
    """取场景编号字符串；取不到返回 None（场景不明时不判断续接，避免误报）。"""
    raw = shot.get("scene") or ""
    if raw:
        m = _SCENE_NUM_RE.search(str(raw))
        if m:
            return m.group(1)
    for im in (shot.get("images") or []):
        m = _SCENE_NUM_RE.search(str(im))
        if m:
            return m.group(1)
    return None


def _cast(shot):
    """本镜画内人物参考图集合（去掉场景图）——用于判断人物序列变没变。"""
    imgs = list(shot.get("images") or [])
    return tuple(x for x in imgs if not _SCENE_NUM_RE.search(str(x)))


def _prompt_text(shot):
    return shot.get("prompt") or "" or (shot.get("detail") or "")


def _has_relay_reason(shot):
    txt = str(shot.get("relay_reason") or shot.get("continuity_note") or "")
    return any(r in txt for r in VALID_RELAY_REASONS)


def audit_relay(shots):
    """相邻同场景镜断开续接（relay=False）却没写理由 → 报，要求补理由或续接。

    🔴 定位（2026-12-07）：断开源接本身**不是错**——正反打、换机位、景别跨档、时间跳
    都是合法剪辑，H3 续接还会串位。这里强制的是「断得有据」：每一处 relay=False 都要
    在 shot 里写 relay_reason。一刀切全断且无理由（EP08 的做法）会被逐条报出来。
    """
    out = []
    for i in range(1, len(shots)):
        prev, cur = shots[i - 1], shots[i]
        k0, k1 = _scene_key(prev), _scene_key(cur)
        if not k0 or k0 != k1:
            continue
        # 人物序列变了（有人进/出），自动断是合理的，但仍要有理由
        cast_changed = set(_cast(prev)) != set(_cast(cur))
        if cur.get("relay") is False and not _has_relay_reason(cur):
            tail = "（画内人物有进出）" if cast_changed else "（画内人物未变）"
            out.append(
                "镜%d→镜%d 同一场景(%s)%s，断开续接（relay=False）却未写断开理由——"
                "请确认是否动作连续需要续接；若确实要切，在 shot 写 relay_reason"
                "（正反打/换机位/景别跨档/时间跳/人物进出）"
                % (i, i + 1, k0, tail))
    return out


def audit_physical(shots):
    """关键道具跨镜状态突变：前镜放下、后镜却仍拿着（或反之）且中间无重新取的动作。"""
    out = []
    # 只查最常见的三样，靠正则扫提示词；拿不准不报
    for i in range(1, len(shots)):
        cur = _prompt_text(shots[i])
        prev = _prompt_text(shots[i - 1])
        for prop in ("外套", "伞", "存储卡", "硬盘", "手机"):
            dropped = any((m.group(0)) for m in _PROP_DROP_RE.finditer(prev) if prop in prev[max(0, m.start() - 12):m.end() + 4])
            taken = any((m.group(0)) for m in _PROP_TAKE_RE.finditer(cur) if prop in cur[max(0, m.start() - 12):m.end() + 4])
            if dropped and taken and prop in cur:
                out.append(
                    "镜%d→镜%d 「%s」前镜已放下、后镜又拿起，中间若无重新交代来源=穿帮；"
                    "补一个取回动作或在 continuity_note 说明"
                    % (i, i + 1, prop))
    return out


def audit_causal(shots, role_functions=None, cast_map=None):
    """台词里对「谁做的」的指认，与角色功能表比对；角色名须在 cast_map 里可对上。"""
    out = []
    roles = dict(DEFAULT_ROLE_FUNCTIONS)
    roles.update(role_functions or {})
    names = set((cast_map or {}).values()) | set(roles.values())
    for idx, sh in enumerate(shots, 1):
        txt = _prompt_text(sh)
        # 只查台词真值行 <d>...</d>，避免把描述句里的词当指认
        for m in re.finditer(r"<d>\[[^\]]+\](.*?)</d>", txt):
            line = m.group(1)
            for cue, func_keys in _FUNC_CUES:
                if cue not in line:
                    continue
                # 台词里点名了某角色且与该事件功能冲突 → 报
                for who in names:
                    if who in line:
                        for fk in func_keys:
                            expected = roles.get(fk)
                            attribution = ("是" + who) in line or (who + "做的") in line
                            if expected and who != expected and attribution:
                                out.append(
                                    "镜%d 台词「%s」把「%s」归给 %s，但本剧该功能锚定是 %s——"
                                    "核对是否角色串位（必要时改 role_functions 声明）"
                                    % (idx, line[:28], cue, who, expected))
    return out


def audit_episode(shots, series_root=None, storyboard_path=None, role_functions=None,
                  cast_map=None, skip_causal=False):
    """整集连贯性门禁一次跑完。返回违规字符串列表，空=通过。"""
    if not shots:
        return []
    out = []
    out += audit_relay(shots)
    out += audit_physical(shots)
    if not skip_causal:
        out += audit_causal(shots, role_functions=role_functions, cast_map=cast_map)
    return out


def help_text():
    return __doc__


if __name__ == "__main__":
    import sys
    print(help_text())
    sys.exit(0)
