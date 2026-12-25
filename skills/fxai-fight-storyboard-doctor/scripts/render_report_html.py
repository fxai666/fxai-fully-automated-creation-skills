#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Render fight-storyboard review JSON into an offline, Chinese-language review page (审片建议单).

Exit codes: 0 = page written (warnings may be printed), 1 = file / JSON read error, 2 = validation errors.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from pathlib import Path

DEFAULT_LIMIT = 45
ROOM_LEVELS = ("高", "中", "低")
RECHECK_STATUSES = ("已落实", "部分落实", "未改动", "新问题")
NOTE_MAX = 28
NOTES_MAX = 3
# Dimension 6 (references/vfx-detail.md): checkpoints, role -> target level, hits -> level.
VFX_CHECKS = ("造型锚", "三段色", "边缘材质", "运动时序", "环境证据")
VFX_ROLES = {"招牌": 3, "常规": 2, "点缀": 1}
VFX_DIM_KEY = "特效"
# Shot pacing (references/camera-rhythm.md 第五节): 0–2 actions -> at most 1.5 s; longer shots need
# back-and-forth exchanges, about 0.75 s per action at most; casting / charging shots are exempt.
SHORT_MAX_ACTIONS = 2
SHORT_MAX_SEC = 1.5
SEC_PER_ACTION = 0.75
EXEMPT_KINDS = ("施法", "蓄力")
ADV_MIN, ADV_MAX = -2, 2
# Action wording (references/plain-action.md): phrases that state a purpose or use jargon instead of showing a movement.
WORDING_KINDS = ("战术说法", "行话术语", "笼统概括", "气势形容")
VAGUE_ACTION = re.compile(
    "|".join((
        r"(?:压缩|限制|缩小|削减|封锁|废掉)[^，。；]{0,8}(?:幅度|半径|空间|角度|距离|走位|动作)",
        r"封(?:死|住|锁)[^，。；]{0,6}(?:走位|退路|去路|角度|路线|空间|射界)",
        r"(?:拉开|控制|缩短|掌控)[^，。；]{0,4}距离",
        r"(?:打乱|瓦解|拆解|突破|撕开)[^，。；]{0,6}(?:合围|包围|阵型|节奏|防线|防御|攻势)",
        r"(?:夺回|抢占|掌握|占据|抢回)[^，。；]{0,3}(?:主动|先机|上风|优势|节奏)",
        r"牵制|压制|反制|化解|周旋|缠斗|制衡|包夹|合围|硬拼",
        r"卸力|卸劲|卸掉|听劲|借力|借势|发力|发劲|寸劲|重心",
        r"内线|内门|中门|空当|破绽|命门",
        r"试图|企图|意图",
        r"发动(?:攻击|进攻|攻势)|展开[^，。；]{0,4}(?:攻击|进攻|搏斗|厮杀|激战)|使出(?:绝招|大招|杀招)|激战|搏斗|过招|交手",
    ))
)
# Hit feedback (references/hit-feedback.md): every blow needs a visible result on the body, the gear or the ground.
IMPACT_RESULTS = ("轻挡", "重挡", "挡不住", "打中", "躲开", "没写结果")
IMPACT_PARTS = ("身体", "兵器", "脚下")
CONTACT = re.compile(r"挡住|挡下|挡开|连挡|架住|格挡|格开|招架|挡在(?:胸|身|头|脸|腰)|(?:打|砸|击|踢|扫|劈|刺|顶|撞|踹|捅|扎|砍|抽|命)中(?!间|央)")
REACTION = re.compile(
    r"退|滑|沉|弯|坠|跪|踉跄|趔趄|摔|倒(?!影|映)|仰|歪|弓|弹|撞回|撞上|脱手|掉|飞出|甩向|凹|裂|碎成|陷|抖|颤|发麻|晃|一缩|压低|压到|压得|站不稳"
)
# Things that should not appear inside shot cards / bodies / sound design (只写看得见听得见的白描).
PURITY_PATTERNS = [
    (re.compile(r"\d+(?:\.\d+)?\s*(?:秒|sec|s(?![A-Za-z]))", re.I), "写了秒数"),
    (re.compile(r"为了"), "有「为了……」解释"),
    (re.compile(r"观众"), "提到「观众」"),
    (re.compile(r"电影感|激烈|炫酷|帅气|凌厉无比|毁天灭地|杀气|气势汹汹|极具|震撼"), "用了抽象形容词，换成看得见的部位+方向+接触写法"),
    (re.compile(r"导演"), "提到「导演」"),
]


def _is_num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _text(v) -> bool:
    return isinstance(v, str) and v.strip() != ""


def normalize(data: dict, warnings: list[str]) -> None:
    """Map legacy field names onto the current schema so the page only deals with one shape."""
    meta = data.get("meta")
    if isinstance(meta, dict) and "core_observation" not in meta and "core_diagnosis" in meta:
        meta["core_observation"] = meta["core_diagnosis"]
    if "proof_pairs" not in data and "diffs" in data:
        data["proof_pairs"] = data["diffs"]
    for p in data.get("proof_pairs") or []:
        if isinstance(p, dict) and "advisory_notes" not in p and "red_notes" in p:
            p["advisory_notes"] = p["red_notes"]
    old = data.get("scores") or data.get("radar")
    if "dimensions" not in data and isinstance(old, list):
        dims = []
        for s in old:
            if not isinstance(s, dict):
                continue
            b = s.get("before")
            room = "中" if not _is_num(b) else ("高" if b < 40 else "中" if b < 70 else "低")
            dims.append({"label": s.get("label", ""), "room": room, "note": s.get("note", "")})
        data["dimensions"] = dims
        warnings.append("用的是旧字段 scores：已按 before 分数换算成提升空间（<40 高，<70 中，其余低），after 分数不再显示")


def vfx_level(hits: int) -> int:
    """0–1 hits -> L0, 2 -> L1, 3–4 -> L2, 5 -> L3."""
    return 0 if hits <= 1 else 1 if hits == 2 else 2 if hits <= 4 else 3


def vfx_severity(role: str, gap: int, consistent) -> str | None:
    if role == "招牌" and gap >= 2:
        return "P0"
    if (role in ("招牌", "常规") and gap >= 1) or consistent is False:
        return "P1"
    if gap >= 1:
        return "P2"
    return None


def impact_missing(result: str, has: list[str], key: bool) -> list[str]:
    """What the original still has to show for this blow, as short Chinese labels; empty = clear enough."""
    body, gear, ground = (part in has for part in IMPACT_PARTS)
    if result == "没写结果":
        return ["这一下的结果"]
    miss = []
    if result == "轻挡" and not has:
        miss.append("身体、兵器、脚下任意一处")
    elif result == "重挡" and not (body or ground):
        miss.append("身体或脚下")
    elif result == "挡不住":
        if not gear:
            miss.append("兵器")
        if not (body or ground):
            miss.append("身体或脚下")
    elif result == "打中" and not body:
        miss.append("身体")
    elif result == "躲开" and not (gear or ground):
        miss.append("落空的一下从哪里擦过、打到什么")
    if not miss and key and len(has) < 2:
        miss.append("再多一处（决胜一击至少两处）")
    return miss


def impact_severity(result: str, has: list[str], key: bool, missing: list[str]) -> str | None:
    if not missing:
        return None
    if key or (result == "打中" and not has):
        return "P0"
    return "P2" if result in ("轻挡", "躲开") else "P1"


def pace_of(dur, actions: int, exempt) -> str | None:
    """合适 / 偏松 / 拖沓 / 豁免, or None when the shot has no duration."""
    if not _is_num(dur):
        return None
    if exempt in EXEMPT_KINDS:
        return "豁免"
    if actions <= SHORT_MAX_ACTIONS:
        return "拖沓" if dur > SHORT_MAX_SEC else "合适"
    return "偏松" if dur > SEC_PER_ACTION * actions else "合适"


def check_beat(where: str, b: dict, errors: list[str], need_dur: bool) -> None:
    """Validate one shot's journey fields in place and store its computed pace."""
    b["pace"] = None
    if not _text(b.get("label")):
        errors.append(f"{where}缺少 label（节拍名，8 字以内）")
    adv = b.get("adv")
    if not _is_num(adv) or not (ADV_MIN <= adv <= ADV_MAX):
        errors.append(f"{where}的 adv（局势）必须是 -2 到 2 之间的数字，现在是 {adv!r}")
    ex = b.get("exempt")
    if ex in ("", None):
        b["exempt"] = None
    elif ex not in EXEMPT_KINDS:
        errors.append(f"{where}的 exempt 只能是 {' / '.join(EXEMPT_KINDS)} 或不填，现在是 {ex!r}")
        return
    dur, act = b.get("dur"), b.get("actions")
    if dur is None and act is None and not need_dur:
        return
    if not _is_num(dur) or dur <= 0:
        errors.append(f"{where}的 dur（估算秒数）必须是大于 0 的数字，现在是 {dur!r}")
        return
    if not isinstance(act, int) or isinstance(act, bool) or act < 0:
        errors.append(f"{where}的 actions（动作数）必须是 0 或正整数，现在是 {act!r}")
        return
    b["pace"] = pace_of(dur, act, b["exempt"])


def check_track(where: str, shots, errors: list[str]) -> None:
    """A journey track: every shot needs ref/label/adv; dur + actions all-or-none."""
    if not isinstance(shots, list) or not shots:
        errors.append(f"{where}.shots 为空")
        return
    for i, b in enumerate(shots, 1):
        if not isinstance(b, dict):
            errors.append(f"{where} 第 {i} 个镜头不是对象")
            continue
        if not _text(b.get("ref")):
            errors.append(f"{where} 第 {i} 个镜头缺少 ref（如「原镜 3」）")
        check_beat(f"{where}「{b.get('ref', i)}」", b, errors, need_dur=False)
    timed = [b for b in shots if isinstance(b, dict) and b.get("dur") is not None]
    if timed and len(timed) != len(shots):
        errors.append(f"{where}：要么每个镜头都填 dur 和 actions，要么都不填（原稿没写时长时按单元时长 ÷ 镜头数估算）")


def _lint(where: str, text, warnings: list[str]) -> None:
    if not isinstance(text, str):
        return
    for pat, why in PURITY_PATTERNS:
        m = pat.search(text)
        if m:
            warnings.append(f"{where}{why}（「{m.group(0)}」）：参考稿里只写看得见、听得见的东西")


def _lint_action(where: str, text, warnings: list[str]) -> None:
    """One warning per place, listing every phrase the model cannot turn into a movement."""
    if not isinstance(text, str):
        return
    hits = list(dict.fromkeys(m.group(0) for m in VAGUE_ACTION.finditer(text)))
    if hits:
        warnings.append(
            f"{where}有 AI 画不出来的动作说法（{'、'.join(f'「{h}」' for h in hits)}）：写成谁、哪个部位、往哪动、碰到什么，对照表见 plain-action.md 第三节"
        )


def _lint_feedback(where: str, text, warnings: list[str]) -> None:
    """Warn when a blow lands or is blocked but nothing from that sentence onwards reacts to it."""
    if not isinstance(text, str):
        return
    m = CONTACT.search(text)
    if not m:
        return
    start = max(text.rfind(c, 0, m.start()) for c in "。；\n") + 1
    if not REACTION.search(text, start):
        warnings.append(f"{where}写了「{m.group(0)}」，但看不到人或兵器有什么反应：补上手臂、膝盖、脚步或兵器怎么变，见 hit-feedback.md")


def validate_data(data) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    if not isinstance(data, dict):
        return ["顶层必须是 JSON 对象"], warnings
    normalize(data, warnings)

    # meta
    meta = data.get("meta")
    limit = DEFAULT_LIMIT
    if not isinstance(meta, dict):
        errors.append("缺少 meta 对象")
    else:
        if not _text(meta.get("title")):
            errors.append("meta.title 缺失或为空")
        if not _text(meta.get("core_observation")):
            errors.append("meta.core_observation 缺失或为空（旧字段名 core_diagnosis 也可以）")
        lim = meta.get("unit_limit_sec", DEFAULT_LIMIT)
        if not _is_num(lim) or lim <= 0:
            errors.append(f"meta.unit_limit_sec 必须是正数，现在是 {lim!r}")
        else:
            limit = lim
            meta["unit_limit_sec"] = lim

    # dimensions
    dims = data.get("dimensions")
    if not isinstance(dims, list) or not dims:
        errors.append("缺少 dimensions（五维提升空间数组）")
    else:
        if len(dims) not in (5, 6):
            warnings.append(f"dimensions 有 {len(dims)} 条，规范是 5 条（有特效时 6 条）")
        for i, d in enumerate(dims, 1):
            if not isinstance(d, dict) or not _text(d.get("label")):
                errors.append(f"dimensions 第 {i} 条缺少 label")
            elif d.get("room") not in ROOM_LEVELS:
                errors.append(f"dimensions「{d['label']}」的 room 只能是 高/中/低，现在是 {d.get('room')!r}")

    # recheck (optional)
    recheck = data.get("recheck")
    if recheck is not None:
        if not isinstance(recheck, list):
            errors.append("recheck 必须是数组；不是复诊就整个删掉")
        else:
            for i, r in enumerate(recheck, 1):
                if not isinstance(r, dict) or not _text(r.get("item")):
                    errors.append(f"recheck 第 {i} 条缺少 item")
                elif r.get("status") not in RECHECK_STATUSES:
                    warnings.append(f"recheck「{r['item']}」的 status 建议用 {' / '.join(RECHECK_STATUSES)}，现在是 {r.get('status')!r}")

    # seedance (optional)
    shot_nums_known: set[int] = set()
    sd_shots: list[dict] = []
    sd = data.get("seedance")
    if sd is not None:
        if not isinstance(sd, dict):
            errors.append("seedance 必须是对象；不需要参考稿时整个删掉")
        else:
            for g in sd.get("global_sections") or []:
                if isinstance(g, dict):
                    _lint_action(f"[{g.get('tag')}] ", g.get("text"), warnings)
            units = sd.get("units")
            if not isinstance(units, list) or not units:
                errors.append("seedance.units 为空；不需要参考稿时整个删掉 seedance")
            else:
                nums: list[int] = []
                for ui, u in enumerate(units, 1):
                    if not isinstance(u, dict):
                        errors.append(f"seedance.units 第 {ui} 项不是对象")
                        continue
                    name = f"单元 {u.get('unit_index', ui)}"
                    est = u.get("est_sec")
                    if not _is_num(est):
                        errors.append(f"{name} 的 est_sec 缺失或不是数字（现在是 {est!r}）")
                    elif est <= 0:
                        errors.append(f"{name} 的 est_sec 必须大于 0")
                    elif est > limit:
                        errors.append(f"{name} 估算 {est}s，超过单元上限 {limit}s：拆成多个单元或压缩内容")
                    shots = u.get("shots")
                    if not isinstance(shots, list) or not shots:
                        errors.append(f"{name} 没有镜头")
                        continue
                    dur_sum, dur_all = 0.0, True
                    for sh in shots:
                        if not isinstance(sh, dict) or not isinstance(sh.get("num"), int) or isinstance(sh.get("num"), bool):
                            errors.append(f"{name} 有镜头缺少整数 num")
                            continue
                        n = sh["num"]
                        nums.append(n)
                        sd_shots.append(sh)
                        if not _text(sh.get("card")) or not _text(sh.get("body")):
                            errors.append(f"镜头 {n} 缺少 card 或 body")
                        _lint(f"镜头 {n} ", f"{sh.get('card', '')}\n{sh.get('body', '')}", warnings)
                        _lint_action(f"镜头 {n} ", f"{sh.get('card', '')}\n{sh.get('body', '')}", warnings)
                        _lint_feedback(f"镜头 {n} ", sh.get("body"), warnings)
                        check_beat(f"镜头 {n} ", sh, errors, need_dur=True)
                        pace = sh.get("pace")
                        if pace is None:
                            dur_all = False
                            continue
                        dur_sum += sh["dur"]
                        if pace == "拖沓":
                            errors.append(
                                f"镜头 {n} 只有 {sh['actions']} 个动作却估了 {sh['dur']:g} 秒：压到 {SHORT_MAX_SEC:g} 秒以内，"
                                f"或写成来回交手（施法、蓄力镜头填 exempt）"
                            )
                        elif pace == "偏松":
                            warnings.append(
                                f"镜头 {n} 有 {sh['actions']} 个动作、估了 {sh['dur']:g} 秒，平均每个动作超过 {SEC_PER_ACTION:g} 秒，可能偏松"
                            )
                    if dur_all and _is_num(est) and abs(dur_sum - est) > max(1.5, est * 0.15):
                        warnings.append(f"{name} 的 est_sec 是 {est:g} 秒，但各镜 dur 合计 {dur_sum:g} 秒：两者应大致相等")
                    _lint(f"{name} 的声音设计", u.get("sound_design"), warnings)
                    _lint_action(f"{name} 的声音设计", u.get("sound_design"), warnings)
                    for ov in u.get("overrides") or []:
                        if isinstance(ov, dict):
                            _lint_action(f"{name} 的 [{ov.get('tag')}] ", ov.get("text"), warnings)
                        if isinstance(ov, dict) and ov.get("tag") != "导演备注":
                            _lint(f"{name} 的 [{ov.get('tag')}]", ov.get("text"), warnings)
                dup = sorted({n for n in nums if nums.count(n) > 1})
                if dup:
                    errors.append(f"镜号重复：{dup}（镜号全文连续，跨单元不重置）")
                elif nums and nums != list(range(nums[0], nums[0] + len(nums))):
                    errors.append(f"镜号必须全文连续递增，现在是 {nums}")
                shot_nums_known = set(nums)

    # rewrite_plain (optional)
    rp = data.get("rewrite_plain")
    if rp is not None and (not isinstance(rp, dict) or not _text(rp.get("text"))):
        errors.append("rewrite_plain 必须是带 text 的对象；不需要时整个删掉")

    # proof_pairs
    pairs = data.get("proof_pairs")
    if not isinstance(pairs, list) or not pairs:
        errors.append("缺少 proof_pairs（逐段建议数组，至少 1 段）")
    else:
        for i, p in enumerate(pairs, 1):
            if not isinstance(p, dict):
                errors.append(f"proof_pairs 第 {i} 段不是对象")
                continue
            where = f"proof_pairs 第 {i} 段「{p.get('stage_title', '')}」"
            if not _text(p.get("stage_title")):
                errors.append(f"proof_pairs 第 {i} 段缺少 stage_title")
            notes = p.get("advisory_notes") or []
            if not isinstance(notes, list):
                errors.append(f"{where}的 advisory_notes 必须是数组")
            else:
                if len(notes) > NOTES_MAX:
                    warnings.append(f"{where}有 {len(notes)} 条建议，规范是 1–{NOTES_MAX} 条")
                for n in notes:
                    if len(str(n)) > NOTE_MAX:
                        warnings.append(f"{where}有一条建议 {len(str(n))} 字，超过 {NOTE_MAX} 字：{n}")
            if isinstance(sd, dict):
                _lint_action(f"{where}的 after_text ", p.get("after_text"), warnings)
            sn = p.get("shot_nums") or []
            if not isinstance(sn, list):
                errors.append(f"{where}的 shot_nums 必须是数组")
            elif sn:
                if sd is None:
                    errors.append(f"{where}填了 shot_nums，但没有 seedance 参考稿")
                else:
                    missing = [n for n in sn if n not in shot_nums_known]
                    if missing:
                        errors.append(f"{where}的 shot_nums 指向不存在的镜号：{missing}")

    # journey (打斗历程: original first, then the reference plan)
    jr = data.get("journey")
    if not isinstance(jr, dict):
        errors.append("缺少 journey（打斗历程：原稿和参考方案逐镜的局势、时长、动作数）")
    else:
        before = jr.get("before")
        if not isinstance(before, dict):
            errors.append("缺少 journey.before（原稿的打斗历程）")
        else:
            check_track("journey.before", before.get("shots"), errors)
        after = jr.setdefault("after", {})
        if not isinstance(after, dict):
            errors.append("journey.after 必须是对象")
        elif after.get("shots"):
            check_track("journey.after", after["shots"], errors)
        elif sd_shots:
            after["shots"] = [
                {
                    "ref": f"镜 {sh['num']}",
                    "label": sh.get("label"),
                    "phase": sh.get("phase"),
                    "dur": sh.get("dur"),
                    "actions": sh.get("actions"),
                    "adv": sh.get("adv"),
                    "exempt": sh.get("exempt"),
                    "pace": sh.get("pace"),
                    "shot": sh["num"],
                }
                for sh in sd_shots
            ]
        elif rp is not None:
            errors.append("有 rewrite_plain 参考稿时要填 journey.after.shots（参考方案的打斗历程）")

    # wording_audit (action wording the model cannot draw; required with a draft)
    wording = data.get("wording_audit")
    if wording is None:
        if isinstance(sd, dict):
            errors.append("缺少 wording_audit（原稿里 AI 看不懂的动作说法，逐处一条；一处都没有就填 []）")
    elif not isinstance(wording, list):
        errors.append("wording_audit 必须是数组；一处都没有就填 []")
    else:
        for i, w in enumerate(wording, 1):
            if not isinstance(w, dict) or not _text(w.get("quote")):
                errors.append(f"wording_audit 第 {i} 条缺少 quote（原句照抄）")
                continue
            where = f"wording_audit「{w['quote']}」"
            if w.get("kind") not in WORDING_KINDS:
                errors.append(f"{where}的 kind 只能是 {' / '.join(WORDING_KINDS)}，现在是 {w.get('kind')!r}")
            for k, what in (("why", "AI 为什么看不懂"), ("plain", "直白写法")):
                if not _text(w.get(k)):
                    errors.append(f"{where}缺少 {k}（{what}）")
            if w.get("key") not in (True, False, None):
                errors.append(f"{where}的 key 只能是 true / false")
            _lint_action(f"{where}的直白写法", w.get("plain"), warnings)
            _lint(f"{where}的直白写法", w.get("plain"), warnings)
            ash = w.get("after_shots") or []
            if not isinstance(ash, list):
                errors.append(f"{where}的 after_shots 必须是数组")
            elif ash:
                missing = [n for n in ash if n not in shot_nums_known]
                if sd is None:
                    errors.append(f"{where}填了 after_shots，但没有 seedance 参考稿")
                elif missing:
                    errors.append(f"{where}的 after_shots 指向不存在的镜号：{missing}")
            w["severity"] = "P0" if w.get("key") is True else "P1"

    # impact_audit (does every blocked / landed / dodged blow show a visible result; required with a draft)
    impact = data.get("impact_audit")
    if impact is None:
        if isinstance(sd, dict):
            errors.append("缺少 impact_audit（原稿里每一次攻防的反馈，逐次一条；没有攻防就填 []）")
    elif not isinstance(impact, list):
        errors.append("impact_audit 必须是数组；没有攻防就填 []")
    else:
        for i, m in enumerate(impact, 1):
            if not isinstance(m, dict) or not _text(m.get("move")):
                errors.append(f"impact_audit 第 {i} 条缺少 move（谁打谁）")
                continue
            where = f"impact_audit「{m['move']}」"
            result, has, key = m.get("result"), m.get("has", []), m.get("key")
            ash = m.get("after_shots") or []
            if not isinstance(ash, list):
                errors.append(f"{where}的 after_shots 必须是数组")
            elif ash:
                missing_shots = [n for n in ash if n not in shot_nums_known]
                if sd is None:
                    errors.append(f"{where}填了 after_shots，但没有 seedance 参考稿")
                elif missing_shots:
                    errors.append(f"{where}的 after_shots 指向不存在的镜号：{missing_shots}")
            if result not in IMPACT_RESULTS:
                errors.append(f"{where}的 result 只能是 {' / '.join(IMPACT_RESULTS)}，现在是 {result!r}")
                continue
            if not isinstance(has, list) or any(h not in IMPACT_PARTS for h in has):
                errors.append(f"{where}的 has 只能从 {' / '.join(IMPACT_PARTS)} 里选，现在是 {has!r}")
                continue
            if key not in (True, False, None):
                errors.append(f"{where}的 key 只能是 true / false")
                continue
            if result == "没写结果" and has:
                errors.append(f"{where}的 result 是「没写结果」，has 就应该是 []；写到了反馈就改选别的结果")
                continue
            has = sorted(set(has), key=IMPACT_PARTS.index)
            missing = impact_missing(result, has, key is True)
            sev = impact_severity(result, has, key is True, missing)
            if missing and not _text(m.get("fix")):
                errors.append(f"{where}反馈不够（还缺{'、'.join(missing)}），要填 fix（可以补成的直白写法）")
            _lint_action(f"{where}的 fix ", m.get("fix"), warnings)
            _lint(f"{where}的 fix ", m.get("fix"), warnings)
            _lint_feedback(f"{where}的 fix ", m.get("fix"), warnings)
            m.update(has=has, missing=missing, severity=sev)
        force_dim = next((d for d in dims if isinstance(d, dict) and "力学" in str(d.get("label", ""))), None) if isinstance(dims, list) else None
        weak = sum(1 for m in impact if isinstance(m, dict) and m.get("severity") in ("P0", "P1"))
        if force_dim is not None and force_dim.get("room") == "低" and weak:
            warnings.append(f"「{force_dim['label']}」填的提升空间是 低，但 impact_audit 里有 {weak} 次攻防看不出轻重：至少应为 中")

    # vfx_audit (dimension 6, optional)
    vfx_dim = None
    if isinstance(dims, list):
        vfx_dim = next((d for d in dims if isinstance(d, dict) and VFX_DIM_KEY in str(d.get("label", ""))), None)
    audit = data.get("vfx_audit")
    if audit is None:
        if vfx_dim is not None:
            errors.append(f"dimensions 里有「{vfx_dim.get('label')}」，但缺少 vfx_audit（每个特效一条）")
    elif not isinstance(audit, list) or not audit:
        errors.append("vfx_audit 必须是非空数组；没有特效就整个删掉，同时删掉第 6 维")
    else:
        if vfx_dim is None:
            warnings.append("填了 vfx_audit，但 dimensions 里没有「特效描述精细度」这一维")
        worst = None
        n_err = len(errors)
        for i, v in enumerate(audit, 1):
            if not isinstance(v, dict) or not _text(v.get("effect")):
                errors.append(f"vfx_audit 第 {i} 条缺少 effect")
                continue
            where = f"vfx_audit「{v['effect']}」"
            role = v.get("role")
            if role not in VFX_ROLES:
                errors.append(f"{where}的 role 只能是 {' / '.join(VFX_ROLES)}，现在是 {role!r}")
                continue
            has = v.get("has", [])
            if not isinstance(has, list) or any(h not in VFX_CHECKS for h in has):
                errors.append(f"{where}的 has 只能从 {' / '.join(VFX_CHECKS)} 里选，现在是 {has!r}")
                continue
            if v.get("consistent") not in (True, False, None):
                errors.append(f"{where}的 consistent 只能是 true / false / null")
                continue
            ash = v.get("after_shots") or []
            if not isinstance(ash, list):
                errors.append(f"{where}的 after_shots 必须是数组")
            elif ash:
                if sd is None:
                    errors.append(f"{where}填了 after_shots，但没有 seedance 参考稿")
                else:
                    missing = [n for n in ash if n not in shot_nums_known]
                    if missing:
                        errors.append(f"{where}的 after_shots 指向不存在的镜号：{missing}")
            level = vfx_level(len(set(has)))
            target = VFX_ROLES[role]
            gap = max(0, target - level)
            sev = vfx_severity(role, gap, v.get("consistent"))
            v.update(has=sorted(set(has), key=VFX_CHECKS.index), level=level, target=target, gap=gap, severity=sev)
            rank = {"P0": 3, "P1": 2, "P2": 1, None: 0}[sev]
            worst = rank if worst is None else max(worst, rank)
        if len(errors) == n_err and vfx_dim is not None and worst is not None and vfx_dim.get("room") in ROOM_LEVELS:
            expect = "高" if worst == 3 else "中" if worst >= 1 else "低"
            if vfx_dim["room"] != expect:
                warnings.append(f"「{vfx_dim.get('label')}」填的提升空间是 {vfx_dim['room']}，按 vfx_audit 推算应为 {expect}（规则见 vfx-detail.md 第四节）")
    return errors, warnings


HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-CN" data-theme="light">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>__PAGE_TITLE__</title>
<style>
  :root {
    --bg: #f6f4ef;
    --card: #ffffff;
    --card-2: #faf9f6;
    --line: #e7e2d8;
    --line-2: #d6cfc2;
    --ink: #1d1b18;
    --ink-2: #514c45;
    --ink-3: #8a837a;

    /* One meaning per colour, used everywhere on the page */
    --hi: #b4532a;            /* 重点：重点建议 / 重点调整 / 原稿值得留意处 */
    --hi-bg: rgba(180, 83, 42, 0.08);
    --hi-line: rgba(180, 83, 42, 0.38);
    --mid: #9a6a12;           /* 可加强：节奏微调 / 可以加强 */
    --mid-bg: rgba(154, 106, 18, 0.09);
    --mid-line: rgba(154, 106, 18, 0.36);
    --lo: #17715f;            /* 不错 / 新增：进阶加分 / 已经不错 / 参考稿新增 */
    --lo-bg: rgba(23, 113, 95, 0.08);
    --lo-line: rgba(23, 113, 95, 0.36);

    /* journey chart: one series hue + fixed status fills (always paired with an icon and a label) */
    --series: #257de0;
    --st-good: #0aac23;
    --st-warn: #fbb315;
    --st-bad: #dc3c3d;
    --st-ex: #8a837a;
    --st-na: #d6cfc2;
    --band: rgba(0, 0, 0, 0.028);

    --radius: 12px;
    --font: "PingFang SC", "Microsoft YaHei", "Noto Sans SC", -apple-system, "Segoe UI", sans-serif;
    --font-serif: "Source Han Serif SC", "Noto Serif SC", "Songti SC", serif;
    --font-mono: "Cascadia Code", "JetBrains Mono", Consolas, monospace;
  }
  [data-theme="dark"] {
    --bg: #151412;
    --card: #1d1c19;
    --card-2: #191816;
    --line: #2e2b26;
    --line-2: #423d35;
    --ink: #eeebe5;
    --ink-2: #b3aca1;
    --ink-3: #7d776d;
    --hi: #e5915f;
    --hi-bg: rgba(229, 145, 95, 0.13);
    --hi-line: rgba(229, 145, 95, 0.45);
    --mid: #e0b45e;
    --mid-bg: rgba(224, 180, 94, 0.12);
    --mid-line: rgba(224, 180, 94, 0.42);
    --lo: #52c4a6;
    --lo-bg: rgba(82, 196, 166, 0.12);
    --lo-line: rgba(82, 196, 166, 0.42);
    --series: #338ced;
    --st-ex: #6b665d;
    --st-na: #423d35;
    --band: rgba(255, 255, 255, 0.035);
  }

  * { box-sizing: border-box; margin: 0; padding: 0; }
  html { scroll-behavior: smooth; }
  body {
    font-family: var(--font);
    background: var(--bg);
    color: var(--ink);
    font-size: 15px;
    line-height: 1.75;
    -webkit-font-smoothing: antialiased;
    padding-bottom: 72px;
  }
  .hidden { display: none !important; }
  .num { font-family: var(--font-mono); font-variant-numeric: tabular-nums; }
  button { font: inherit; }

  /* ---------- top bar ---------- */
  .topbar {
    position: sticky; top: 0; z-index: 40;
    background: color-mix(in srgb, var(--bg) 92%, transparent);
    backdrop-filter: blur(10px); -webkit-backdrop-filter: blur(10px);
    border-bottom: 1px solid var(--line);
  }
  .topbar-inner {
    max-width: 1080px; margin: 0 auto; padding: 10px 24px;
    display: flex; align-items: center; gap: 18px;
  }
  .brand { font-weight: 700; font-size: 14px; white-space: nowrap; }
  .brand small { font-weight: 400; color: var(--ink-3); margin-left: 6px; }
  .nav { display: flex; gap: 4px; flex: 1; overflow-x: auto; scrollbar-width: none; }
  .nav a {
    color: var(--ink-2); text-decoration: none; font-size: 13.5px;
    padding: 4px 10px; border-radius: 999px; white-space: nowrap;
  }
  .nav a:hover { background: var(--card); color: var(--ink); }
  .btn {
    border: 1px solid var(--line-2); background: var(--card); color: var(--ink);
    border-radius: 8px; padding: 6px 12px; font-size: 13px; font-weight: 600;
    cursor: pointer; white-space: nowrap;
  }
  .btn:hover { border-color: var(--ink-3); }
  .btn.primary { background: var(--ink); color: var(--card); border-color: var(--ink); }
  .btn.ghost { border-color: transparent; background: transparent; color: var(--ink-2); }

  /* ---------- layout ---------- */
  .page { max-width: 1080px; margin: 0 auto; padding: 32px 24px 0; display: flex; flex-direction: column; gap: 44px; }
  section { scroll-margin-top: 70px; }
  .sec-title { font-family: var(--font-serif); font-size: 22px; font-weight: 700; margin-bottom: 4px; }
  .sec-desc { color: var(--ink-3); font-size: 13.5px; margin-bottom: 16px; }
  .card { background: var(--card); border: 1px solid var(--line); border-radius: var(--radius); }

  /* ---------- pills & dots ---------- */
  .pill {
    display: inline-flex; align-items: center; gap: 6px;
    font-size: 12.5px; font-weight: 700; padding: 2px 10px; border-radius: 999px;
    border: 1px solid transparent; white-space: nowrap;
  }
  .pill::before { content: ""; width: 7px; height: 7px; border-radius: 50%; background: currentColor; }
  .pill.hi { color: var(--hi); background: var(--hi-bg); border-color: var(--hi-line); }
  .pill.mid { color: var(--mid); background: var(--mid-bg); border-color: var(--mid-line); }
  .pill.lo { color: var(--lo); background: var(--lo-bg); border-color: var(--lo-line); }
  .pill.plain { color: var(--ink-2); background: var(--card-2); border-color: var(--line); }
  .pill.plain::before { display: none; }
  .tag {
    display: inline-block; font-size: 12.5px; padding: 1px 9px; border-radius: 999px;
    color: var(--lo); background: var(--lo-bg); border: 1px solid var(--lo-line); font-weight: 600;
  }
  mark.m-hi { background: var(--hi-bg); color: inherit; border-bottom: 2px dotted var(--hi-line); padding: 0 2px; border-radius: 2px; }
  mark.m-lo { background: var(--lo-bg); color: inherit; border-bottom: 2px solid var(--lo-line); padding: 0 2px; border-radius: 2px; }

  /* ---------- overview ---------- */
  .doc-title { font-family: var(--font-serif); font-size: clamp(26px, 4vw, 34px); line-height: 1.25; font-weight: 700; }
  .doc-sub { color: var(--ink-2); margin-top: 4px; }
  .facts { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 14px; }
  .fact { font-size: 13px; background: var(--card); border: 1px solid var(--line); border-radius: 8px; padding: 3px 10px; }
  .fact span { color: var(--ink-3); margin-right: 6px; }

  .legend {
    margin-top: 16px; display: flex; flex-wrap: wrap; align-items: center; gap: 8px 16px;
    font-size: 13px; color: var(--ink-2);
    background: var(--card-2); border: 1px dashed var(--line-2); border-radius: 10px; padding: 9px 14px;
  }
  .legend b { color: var(--ink); font-weight: 700; }

  .verdict { padding: 22px 26px; margin-top: 18px; }
  .verdict-label { font-size: 13px; color: var(--ink-3); margin-bottom: 6px; }
  .verdict-text { font-family: var(--font-serif); font-size: 19px; line-height: 1.7; }

  .ov-grid { display: grid; grid-template-columns: minmax(0, 1.35fr) minmax(0, 1fr); gap: 16px; margin-top: 16px; }
  .box { padding: 18px 22px; }
  .box h3 { font-size: 15px; margin-bottom: 10px; }
  .todo { list-style: none; display: flex; flex-direction: column; gap: 10px; }
  .todo a {
    display: grid; grid-template-columns: auto 1fr; gap: 4px 10px; align-items: start;
    text-decoration: none; color: inherit; padding: 10px 12px; border-radius: 10px;
    border: 1px solid var(--line); background: var(--card-2);
  }
  .todo a:hover { border-color: var(--ink-3); }
  .todo .t-title { font-weight: 700; }
  .todo .t-meta { grid-column: 2; font-size: 13px; color: var(--ink-2); }
  .stats { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; }
  .stat { border-radius: 10px; padding: 10px; text-align: center; border: 1px solid var(--line); }
  .stat b { display: block; font-size: 26px; line-height: 1.2; font-family: var(--font-mono); }
  .stat span { font-size: 12.5px; }
  .stat.hi { color: var(--hi); background: var(--hi-bg); border-color: var(--hi-line); }
  .stat.mid { color: var(--mid); background: var(--mid-bg); border-color: var(--mid-line); }
  .stat.lo { color: var(--lo); background: var(--lo-bg); border-color: var(--lo-line); }
  .draft-info { margin-top: 12px; font-size: 13.5px; color: var(--ink-2); }
  .draft-info a { color: var(--lo); }

  .dims { width: 100%; border-collapse: collapse; }
  .dims td { padding: 11px 16px; border-top: 1px solid var(--line); vertical-align: top; }
  .dims tr:first-child td { border-top: none; }
  .dims .d-name { font-weight: 700; white-space: nowrap; width: 1%; }
  .dims .d-state { width: 1%; white-space: nowrap; }
  .dims .d-note { color: var(--ink-2); }
  .dims .d-extra { font-size: 12px; color: var(--ink-3); font-weight: 400; margin-left: 6px; }

  .notes3 { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; margin-top: 16px; }
  .note-card { padding: 16px 18px; }
  .note-card h4 { font-size: 14px; margin-bottom: 6px; }
  .note-card p { font-size: 14px; color: var(--ink-2); line-height: 1.7; }
  .note-card .tags { margin-top: 10px; display: flex; flex-wrap: wrap; gap: 6px; }
  .assume { margin-top: 12px; font-size: 13px; color: var(--ink-3); }
  .assume li { margin-left: 18px; }

  /* ---------- journey ---------- */
  .jr-legend { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 16px; font-size: 13px; color: var(--ink-2); margin-bottom: 14px; }
  .jr-key { display: inline-flex; align-items: center; gap: 6px; }
  .jr-sw { display: inline-block; width: 12px; height: 12px; border-radius: 3px; flex: none; }
  .jr-sw.good { background: var(--st-good); } .jr-sw.warn { background: var(--st-warn); }
  .jr-sw.bad { background: var(--st-bad); } .jr-sw.ex { background: var(--st-ex); } .jr-sw.na { background: var(--st-na); }
  .jr-list { display: flex; flex-direction: column; gap: 16px; }
  .jr-card { padding: 16px 20px 10px; }
  .jr-head { display: flex; align-items: center; gap: 8px 14px; flex-wrap: wrap; }
  .jr-head h3 { font-size: 16px; }
  .jr-chips { display: flex; gap: 6px; flex-wrap: wrap; }
  .jr-chips .fact { display: inline-flex; align-items: center; gap: 6px; }
  .jr-note { font-size: 14px; color: var(--ink-2); margin-top: 6px; }
  .jr-chart { position: relative; margin-top: 8px; }
  .jr-chart svg { display: block; width: 100%; height: auto; overflow: visible; }
  .jr-band { fill: transparent; }
  .jr-band.alt { fill: var(--band); }
  .jr-sep { stroke: var(--line); stroke-width: 1; }
  .jr-phase { font-size: 12px; fill: var(--ink-3); }
  .jr-grid { stroke: var(--line); stroke-width: 1; }
  .jr-zero { stroke: var(--ink-3); stroke-width: 1.5; stroke-dasharray: 6 4; }
  .jr-ylab, .jr-xlab { font-size: 12px; fill: var(--ink-3); font-variant-numeric: tabular-nums; }
  .jr-area { fill: var(--series); opacity: 0.1; }
  .jr-line { fill: none; stroke: var(--series); stroke-width: 2; stroke-linejoin: round; stroke-linecap: round; }
  .jr-dot { fill: var(--series); stroke: var(--card); stroke-width: 2; }
  .jr-mark { font-size: 12px; font-weight: 700; fill: var(--ink); }
  .jr-cross { stroke: var(--ink-3); stroke-width: 1; pointer-events: none; }
  .jr-hit { fill: transparent; cursor: crosshair; }
  .jr-fill.good { fill: var(--st-good); } .jr-fill.warn { fill: var(--st-warn); }
  .jr-fill.bad { fill: var(--st-bad); } .jr-fill.ex { fill: var(--st-ex); } .jr-fill.na { fill: var(--st-na); }
  .jr-blab { font-size: 12px; font-weight: 600; fill: #ffffff; pointer-events: none; }
  .jr-blab.warn { fill: #0b0b0b; }
  .jr-blab.na { fill: var(--ink-2); }
  .jr-block { outline: none; }
  .jr-block.dim { opacity: 0.45; }
  .jr-block:focus-visible rect { stroke: var(--ink); stroke-width: 2; }
  .jr-tip {
    position: absolute; z-index: 5; pointer-events: none; max-width: 280px;
    background: var(--card); border: 1px solid var(--line-2); border-radius: 8px; padding: 8px 12px;
    font-size: 13px; line-height: 1.6; color: var(--ink-2); box-shadow: 0 6px 18px rgba(0, 0, 0, 0.12);
  }
  .jr-tip b { display: block; color: var(--ink); font-size: 14px; }
  details.jr-table summary { cursor: pointer; font-size: 13px; color: var(--ink-3); padding: 6px 0; }
  details.jr-table .tbl { margin: 4px 0 8px; font-size: 13.5px; }
  details.jr-table td.n { font-variant-numeric: tabular-nums; white-space: nowrap; }

  /* ---------- recheck ---------- */
  .tbl { width: 100%; border-collapse: collapse; font-size: 14px; }
  .tbl th { text-align: left; font-size: 12.5px; color: var(--ink-3); font-weight: 600; padding: 10px 16px; background: var(--card-2); border-bottom: 1px solid var(--line); }
  .tbl td { padding: 11px 16px; border-top: 1px solid var(--line); vertical-align: top; }
  .tbl tr:first-child td { border-top: none; }

  /* ---------- advice cards ---------- */
  .filters { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 16px; }
  .filters button {
    border: 1px solid var(--line-2); background: var(--card); color: var(--ink-2);
    border-radius: 999px; padding: 4px 12px; font-size: 13px; cursor: pointer;
  }
  .filters button.on { background: var(--ink); color: var(--card); border-color: var(--ink); }
  .pairs { display: flex; flex-direction: column; gap: 18px; }
  .pair { overflow: hidden; border-left: 4px solid var(--line-2); scroll-margin-top: 76px; }
  .pair.hi { border-left-color: var(--hi); }
  .pair.mid { border-left-color: var(--mid); }
  .pair.lo { border-left-color: var(--lo); }
  .pair-head { padding: 14px 22px; display: flex; align-items: center; gap: 12px; flex-wrap: wrap; border-bottom: 1px solid var(--line); }
  .pair-no { font-family: var(--font-mono); color: var(--ink-3); font-size: 14px; }
  .pair-title { font-size: 16.5px; font-weight: 700; flex: 1; min-width: 200px; }
  .pair-cols { display: grid; grid-template-columns: 1fr 1fr; }
  .pair-col { padding: 18px 22px; display: flex; flex-direction: column; gap: 12px; }
  .pair-col.before { background: var(--card-2); border-right: 1px solid var(--line); }
  .col-label { font-size: 13px; font-weight: 700; display: flex; align-items: baseline; gap: 8px; }
  .col-label small { font-weight: 400; color: var(--ink-3); font-size: 12.5px; }
  .pair-col.before .col-label { color: var(--hi); }
  .pair-col.after .col-label { color: var(--lo); }
  .prose { font-size: 15px; line-height: 1.85; }
  .obs-wrap { border-top: 1px dashed var(--line-2); padding-top: 8px; }
  .obs { list-style: none; display: flex; flex-direction: column; gap: 6px; margin-top: 4px; }
  .obs-label, .gain-label { font-size: 12.5px; color: var(--ink-3); }
  .obs li { font-size: 14px; color: var(--ink-2); padding-left: 16px; position: relative; }
  .obs li::before { content: "·"; position: absolute; left: 4px; color: var(--hi); font-weight: 900; }
  .gains { border-top: 1px dashed var(--line-2); padding-top: 10px; display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }
  details.more { border-top: 1px solid var(--line); }
  details.more summary {
    list-style: none; cursor: pointer; padding: 10px 22px; font-size: 13.5px; color: var(--ink-2);
    display: flex; align-items: center; gap: 8px; user-select: none;
  }
  details.more summary::-webkit-details-marker { display: none; }
  details.more summary::before { content: "▸"; color: var(--ink-3); transition: transform .15s; }
  details.more[open] summary::before { transform: rotate(90deg); }
  .more-body { padding: 0 22px 18px; display: flex; flex-direction: column; gap: 10px; }
  .why { font-size: 14px; color: var(--ink-2); }
  .why b { color: var(--ink); }
  .mini { border: 1px solid var(--line); border-left: 3px solid var(--lo); border-radius: 8px; padding: 10px 14px; background: var(--card-2); }
  .mini .lens { font-size: 12.5px; color: var(--ink-3); line-height: 1.6; }
  .mini .act { font-size: 14px; margin-top: 4px; }

  /* ---------- wording ---------- */
  .wd-list { display: flex; flex-direction: column; gap: 12px; }
  .wd { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); overflow: hidden; }
  .wd > div { padding: 14px 20px; }
  .wd-from { border-right: 1px solid var(--line); }
  .wd-cap { display: flex; align-items: center; gap: 6px 8px; flex-wrap: wrap; font-size: 12.5px; color: var(--ink-3); margin-bottom: 6px; }
  .wd-quote { font-size: 15px; line-height: 1.75; }
  .wd-quote span { border-bottom: 2px dotted var(--hi-line); }
  .wd-why { font-size: 13.5px; color: var(--ink-2); margin-top: 6px; }
  .wd-plain { font-size: 15px; line-height: 1.75; }
  .wd-cap a { color: var(--lo); }
  .wd-none { padding: 16px 20px; font-size: 14.5px; color: var(--ink-2); }

  /* ---------- impact ---------- */
  .im-move { font-size: 15px; line-height: 1.75; font-weight: 600; }
  .im-checks { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 8px; }
  .im-ok h3 { font-size: 15px; padding: 14px 20px 6px; }
  .im-ok ul { list-style: none; padding: 0 20px 12px; }
  .im-ok li { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 10px; padding: 8px 0; border-top: 1px dashed var(--line); font-size: 14px; }
  .im-ok .im-ref { font-size: 12.5px; color: var(--ink-3); min-width: 88px; }
  .im-ok .im-what { flex: 1; min-width: 200px; }
  .im-ok .im-checks { margin-top: 0; }

  /* ---------- vfx ---------- */
  .vfx-help { font-size: 13.5px; color: var(--ink-2); padding: 14px 18px; margin-bottom: 14px; }
  .vfx-help b { color: var(--ink); }
  .vfx-list { display: flex; flex-direction: column; gap: 12px; }
  .vfx { padding: 16px 20px; display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 10px 18px; align-items: start; }
  .vfx-name { font-weight: 700; font-size: 15.5px; }
  .vfx-where { font-size: 13px; color: var(--ink-3); margin-left: 8px; font-weight: 400; }
  .ladder { display: flex; gap: 4px; align-items: center; }
  .rung { width: 54px; text-align: center; font-size: 11.5px; padding: 3px 0; border-radius: 6px; background: var(--card-2); color: var(--ink-3); border: 1px solid var(--line); position: relative; }
  .rung.now { background: var(--ink); color: var(--card); border-color: var(--ink); font-weight: 700; }
  .rung.target { border: 2px dashed var(--lo); color: var(--lo); font-weight: 700; }
  .rung.now.target { border: 2px solid var(--lo); background: var(--lo); color: var(--card); }
  .ladder-cap { font-size: 12px; color: var(--ink-3); margin-top: 4px; text-align: right; }
  .checks { grid-column: 1 / -1; display: flex; flex-wrap: wrap; gap: 6px; }
  .chk { font-size: 12.5px; padding: 2px 10px; border-radius: 999px; border: 1px solid var(--line-2); color: var(--ink-3); }
  .chk.ok { color: var(--lo); background: var(--lo-bg); border-color: var(--lo-line); font-weight: 600; }
  .chk.no { text-decoration: none; }
  .chk.bad { color: var(--hi); background: var(--hi-bg); border-color: var(--hi-line); }
  .vfx-note { grid-column: 1 / -1; font-size: 14px; color: var(--ink-2); }
  .vfx-note a { color: var(--lo); }

  /* ---------- draft ---------- */
  .draft-head { display: flex; align-items: flex-end; justify-content: space-between; gap: 12px; flex-wrap: wrap; margin-bottom: 14px; }
  .globals { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 0; }
  .glob { padding: 12px 20px; border-bottom: 1px solid var(--line); font-size: 14px; color: var(--ink-2); }
  .glob:nth-child(odd) { border-right: 1px solid var(--line); }
  .glob b { display: block; font-size: 12.5px; color: var(--ink-3); font-weight: 600; }
  .unit { border-top: 1px solid var(--line); }
  .unit-bar { padding: 12px 20px; background: var(--card-2); display: flex; align-items: center; gap: 14px; flex-wrap: wrap; border-bottom: 1px solid var(--line); }
  .unit-title { font-weight: 700; flex: 1; min-width: 180px; }
  .timebar { width: 180px; }
  .timebar-rail { height: 6px; border-radius: 999px; background: var(--line); overflow: hidden; }
  .timebar-fill { height: 100%; background: var(--lo); border-radius: 999px; }
  .timebar-cap { font-size: 12px; color: var(--ink-3); margin-top: 2px; }
  .override { padding: 10px 20px; font-size: 14px; color: var(--ink-2); border-bottom: 1px dashed var(--line); }
  .override b { color: var(--ink-3); font-size: 12.5px; margin-right: 6px; }
  .shot { display: grid; grid-template-columns: 44px minmax(0, 1fr); gap: 12px; padding: 16px 20px; border-bottom: 1px dashed var(--line); scroll-margin-top: 76px; }
  .shot-no { font-family: var(--font-mono); font-size: 13px; font-weight: 700; color: var(--card); background: var(--ink-2); border-radius: 6px; height: 26px; display: flex; align-items: center; justify-content: center; }
  .shot-card { font-size: 13px; color: var(--ink-3); line-height: 1.65; }
  .shot-card b, .shot-body b { font-size: 12px; color: var(--ink-3); margin-right: 6px; font-weight: 600; }
  .shot-body { font-size: 15px; margin-top: 6px; line-height: 1.8; }
  .sound { margin: 14px 20px 18px; padding: 12px 16px; border-radius: 0 8px 8px 0; background: var(--mid-bg); border-left: 3px solid var(--mid); font-size: 14px; }
  .sound b { display: block; font-size: 12.5px; color: var(--mid); }
  .plain-draft { padding: 18px 22px; white-space: pre-wrap; word-break: break-word; font-size: 14.5px; line-height: 1.85; }

  footer { max-width: 1080px; margin: 40px auto 0; padding: 16px 24px 0; border-top: 1px solid var(--line); font-size: 12.5px; color: var(--ink-3); }

  .toast {
    position: fixed; left: 50%; bottom: 24px; transform: translate(-50%, 10px);
    background: var(--ink); color: var(--card); padding: 9px 18px; border-radius: 999px;
    font-size: 13px; opacity: 0; pointer-events: none; transition: all .2s; z-index: 60;
  }
  .toast.show { opacity: 1; transform: translate(-50%, 0); }

  @media (max-width: 860px) {
    .ov-grid, .notes3, .pair-cols, .globals { grid-template-columns: 1fr; }
    .pair-col.before { border-right: none; border-bottom: 1px solid var(--line); }
    .glob:nth-child(odd) { border-right: none; }
    .vfx, .wd { grid-template-columns: 1fr; }
    .wd-from { border-right: none; border-bottom: 1px solid var(--line); }
    .ladder-cap { text-align: left; }
    .brand small { display: none; }
  }
  @media print {
    .topbar, .filters, .btn { display: none !important; }
    details.more { display: block; }
    body { background: #fff; }
  }
</style>
</head>
<body>

<header class="topbar">
  <div class="topbar-inner">
    <div class="brand">审片建议单<small id="brandTitle"></small></div>
    <nav class="nav" id="nav"></nav>
    <button class="btn ghost" id="themeBtn" type="button">夜间</button>
    <button class="btn primary" id="topCopyBtn" type="button">复制参考稿</button>
  </div>
</header>

<main class="page">
  <header id="head"></header>

  <section id="journey">
    <h2 class="sec-title">打斗历程</h2>
    <p class="sec-desc">先看原稿的局势起伏和镜头时长，再看参考方案。鼠标移到图上，或用 Tab 键逐个选中下方色条，可以看每个镜头的详情。</p>
    <div class="jr-legend" id="journeyLegend"></div>
    <div class="jr-list" id="journeyTracks"></div>
  </section>

  <section id="overview"></section>

  <section id="recheck" class="hidden">
    <h2 class="sec-title">上一轮建议落实情况</h2>
    <p class="sec-desc">复诊：先看上一轮的建议改了多少，再看下面的新建议。</p>
    <div class="card"><table class="tbl" id="recheckTable"></table></div>
  </section>

  <section id="advice">
    <h2 class="sec-title">逐段建议</h2>
    <p class="sec-desc">按原稿顺序排列。左边是原稿，右边是参考调整；展开每段底部可以看思路和对应镜头卡。</p>
    <div class="filters" id="filters"></div>
    <div class="pairs" id="pairs"></div>
  </section>

  <section id="wording" class="hidden">
    <h2 class="sec-title">动作描述检查</h2>
    <p class="sec-desc">AI 只会画身体和东西怎么动，看不懂战术话、行话和概括词。每条先列原稿里它看不懂的说法，再给可以直接照着画的写法。</p>
    <div class="wd-list" id="wordingList"></div>
  </section>

  <section id="impact" class="hidden">
    <h2 class="sec-title">攻防反馈检查</h2>
    <p class="sec-desc">每一下打过去，都要看得出是挡住、打中还是躲开，以及有多重。火星和气浪只说明碰到了，人和兵器怎么变才说明有多重。</p>
    <div class="wd-list" id="impactList"></div>
  </section>

  <section id="vfx" class="hidden">
    <h2 class="sec-title">特效描述检查</h2>
    <p class="sec-desc">特效只写"蓝色剑气"这类品类词，生成出来容易廉价、像贴图。下面逐个看每个特效写到了哪一级。</p>
    <div class="card vfx-help" id="vfxHelp"></div>
    <div class="vfx-list" id="vfxList"></div>
  </section>

  <section id="draft">
    <div class="draft-head">
      <div>
        <h2 class="sec-title" id="draftTitle">参考调整稿</h2>
        <p class="sec-desc" id="draftDesc" style="margin-bottom:0"></p>
      </div>
      <button class="btn primary" id="bottomCopyBtn" type="button">复制完整参考稿</button>
    </div>
    <div class="card" id="draftBody" style="overflow:hidden"></div>
  </section>
</main>

<footer>所有建议仅供参考，最终取舍由你决定。本建议单不检查 180° 轴线。</footer>
<div class="toast" id="toast">已复制</div>

<script id="diagnosis-data" type="application/json">__JSON_DATA__</script>
<script>
(function () {
  const DATA = JSON.parse(document.getElementById("diagnosis-data").textContent);
  const META = DATA.meta || {};
  const LIMIT = META.unit_limit_sec || 45;
  const SEV = { P0: { label: "重点建议", cls: "hi" }, P1: { label: "节奏微调", cls: "mid" }, P2: { label: "进阶加分", cls: "lo" } };
  const ROOM = { "高": { label: "重点调整", cls: "hi" }, "中": { label: "可以加强", cls: "mid" }, "低": { label: "已经不错", cls: "lo" } };
  const STATUS = { "已落实": "lo", "部分落实": "mid", "未改动": "plain", "新问题": "hi" };
  const LEVELS = ["L0 品类词", "L1 有雏形", "L2 基本可画", "L3 完整"];
  const CHECKS = ["造型锚", "三段色", "边缘材质", "运动时序", "环境证据"];

  const $ = id => document.getElementById(id);
  const esc = s => String(s == null ? "" : s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  const hl = (s, cls) => esc(s).replace(/==(.+?)==/g, `<mark class="${cls}">$1</mark>`);
  const sevOf = s => SEV[s] || { label: s || "", cls: "mid" };

  function toast(msg) {
    const t = $("toast"); t.textContent = msg; t.classList.add("show");
    clearTimeout(toast._t); toast._t = setTimeout(() => t.classList.remove("show"), 2200);
  }
  async function copyText(text, msg) {
    try {
      if (navigator.clipboard && navigator.clipboard.writeText) await navigator.clipboard.writeText(text);
      else {
        const ta = document.createElement("textarea"); ta.value = text; ta.style.position = "fixed"; ta.style.left = "-9999px";
        document.body.appendChild(ta); ta.select(); document.execCommand("copy"); document.body.removeChild(ta);
      }
      toast(msg || "已复制");
    } catch (e) { toast("复制失败，请手动选中复制"); }
  }

  /* theme: follow the system first, then the button */
  const root = document.documentElement;
  if (window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches) root.setAttribute("data-theme", "dark");
  const syncThemeBtn = () => { $("themeBtn").textContent = root.getAttribute("data-theme") === "dark" ? "日间" : "夜间"; };
  syncThemeBtn();
  $("themeBtn").addEventListener("click", () => {
    root.setAttribute("data-theme", root.getAttribute("data-theme") === "dark" ? "light" : "dark"); syncThemeBtn();
  });

  const pairs = DATA.proof_pairs || [];
  const units = (DATA.seedance && DATA.seedance.units) || [];
  const shotMap = {}; units.forEach(u => (u.shots || []).forEach(s => { shotMap[s.num] = s; }));
  const vfxList = DATA.vfx_audit || [];
  const wording = Array.isArray(DATA.wording_audit) ? DATA.wording_audit : null;
  const impact = Array.isArray(DATA.impact_audit) ? DATA.impact_audit : null;
  const hasDraft = units.length > 0 || !!(DATA.rewrite_plain && DATA.rewrite_plain.text);

  /* ---------- journey (打斗历程) ---------- */
  const PACE = {
    "合适": { cls: "good", icon: "✓", tip: "时长和动作数匹配" },
    "偏松": { cls: "warn", icon: "◐", tip: "平均每个动作超过 0.75 秒，可能偏松" },
    "拖沓": { cls: "bad", icon: "✕", tip: "只有 0–2 个动作却超过 1.5 秒，生成时容易放慢或重复动作" },
    "豁免": { cls: "ex", icon: "⏸", tip: "施法或蓄力镜头，不受时长限制" },
  };
  const ADV_MAX = 2, ADV_MIN = -2;
  const advWord = v => v >= 1.5 ? "主角明显占优" : v >= 0.5 ? "主角略占优" : v > -0.5 ? "均势" : v > -1.5 ? "主角略处下风" : "对手明显占优";
  const fmtSec = s => String(Math.round(s * 10) / 10);
  const JR = DATA.journey || {};
  const tracks = [
    { title: "原稿打斗历程", data: JR.before },
    { title: "参考方案打斗历程", data: JR.after },
  ].filter(t => t.data && (t.data.shots || []).length);

  function trackStats(shots) {
    const timed = shots.every(s => typeof s.dur === "number");
    const total = timed ? shots.reduce((a, s) => a + s.dur, 0) : null;
    const turns = [];
    // 反转: the side on top changes, compared with the last shot where someone was on top (passing through 均势 still counts)
    let lastSign = 0;
    shots.forEach((s, i) => {
      const sign = Math.sign(s.adv);
      if (i > 0) {
        if (sign !== 0 && lastSign !== 0 && sign !== lastSign) turns.push({ i, kind: "反转" });
        else if (Math.abs(s.adv - shots[i - 1].adv) >= 2) turns.push({ i, kind: "急转" });
      }
      if (sign !== 0) lastSign = sign;
    });
    const count = k => shots.filter(s => s.pace === k).length;
    return { timed, total, turns, slow: count("拖沓"), loose: count("偏松") };
  }

  function tipLines(s) {
    const out = [`${advWord(s.adv)}（${s.adv > 0 ? "+" : ""}${s.adv}）`, `${s.ref || ""}${s.label ? " · " + s.label : ""}`];
    const bits = [];
    if (s.phase) bits.push(s.phase);
    if (typeof s.dur === "number") bits.push(`约 ${fmtSec(s.dur)} 秒`);
    if (typeof s.actions === "number") bits.push(`${s.actions} 个动作`);
    if (bits.length) out.push(bits.join(" · "));
    const pc = PACE[s.pace];
    if (pc) out.push(`${pc.icon} ${s.pace}${s.exempt ? "（" + s.exempt + "）" : ""}：${pc.tip}`);
    return out;
  }

  const SVGNS = "http://www.w3.org/2000/svg";
  function node(tag, attrs, parent) {
    const e = document.createElementNS(SVGNS, tag);
    for (const k in attrs) e.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(e);
    return e;
  }
  const measureCtx = document.createElement("canvas").getContext("2d");
  function textW(s, px) {
    measureCtx.font = `600 ${px}px ${getComputedStyle(document.body).fontFamily}`;
    return measureCtx.measureText(s).width;
  }

  function drawTrack(box, track, sharedDomain) {
    const shots = track.data.shots;
    const st = trackStats(shots);
    const timed = st.timed;
    const dom = timed ? (sharedDomain || st.total) : shots.length;
    const W = Math.max(320, Math.round(box.clientWidth));
    const M = { l: 68, r: 12, t: 24 };
    const plotH = 150, gap = 12, stripH = 28, axisH = timed ? 22 : 4;
    const H = M.t + plotH + gap + stripH + axisH;
    const pw = W - M.l - M.r;
    const x = t => M.l + (t / dom) * pw;
    const y = v => M.t + 10 + ((ADV_MAX - v) / (ADV_MAX - ADV_MIN)) * (plotH - 20);
    let acc = 0;
    const spans = shots.map(s => { const d = timed ? s.dur : 1; const sp = { t0: acc, t1: acc + d }; acc += d; return sp; });

    box.replaceChildren();
    const svg = node("svg", { viewBox: `0 0 ${W} ${H}`, width: W, height: H, role: "img",
      "aria-label": `${track.title}：横轴是时间，纵轴是局势，下方色条是镜头` }, box);

    // phase bands
    for (let i = 0, band = 0; i < shots.length; ) {
      const ph = shots[i].phase || "";
      let j = i;
      while (j + 1 < shots.length && (shots[j + 1].phase || "") === ph) j++;
      const x0 = x(spans[i].t0), x1 = x(spans[j].t1);
      if (ph) {
        node("rect", { x: x0, y: M.t, width: x1 - x0, height: plotH, class: band % 2 ? "jr-band alt" : "jr-band" }, svg);
        if (i > 0) node("line", { x1: x0, x2: x0, y1: M.t - 18, y2: M.t + plotH, class: "jr-sep" }, svg);
        if (textW(ph, 12) + 8 <= x1 - x0) node("text", { x: x0 + 4, y: M.t - 7, class: "jr-phase" }, svg).textContent = ph;
        band++;
      }
      i = j + 1;
    }
    // grid, zero line, y labels
    [-2, -1, 1, 2].forEach(v => node("line", { x1: M.l, x2: M.l + pw, y1: y(v), y2: y(v), class: "jr-grid" }, svg));
    node("line", { x1: M.l, x2: M.l + pw, y1: y(0), y2: y(0), class: "jr-zero" }, svg);
    [[2, "主角占优"], [0, "均势"], [-2, "对手占优"]].forEach(([v, t]) =>
      node("text", { x: M.l - 8, y: y(v) + 4, class: "jr-ylab", "text-anchor": "end" }, svg).textContent = t);

    // area wash + line + dots
    const pts = shots.map((s, k) => [(x(spans[k].t0) + x(spans[k].t1)) / 2, y(s.adv)]);
    const last = pts[pts.length - 1];
    node("path", { d: `M${pts[0][0]},${y(0)} ` + pts.map(p => `L${p[0]},${p[1]}`).join(" ") + ` L${last[0]},${y(0)} Z`, class: "jr-area" }, svg);
    node("path", { d: "M" + pts.map(p => p.join(",")).join(" L"), class: "jr-line" }, svg);
    const cross = node("line", { x1: 0, x2: 0, y1: M.t, y2: M.t + plotH + gap + stripH, class: "jr-cross", visibility: "hidden" }, svg);
    pts.forEach(p => node("circle", { cx: p[0], cy: p[1], r: 4, class: "jr-dot" }, svg));
    // selective direct labels: turning points only
    st.turns.forEach(tn => {
      const p = pts[tn.i], up = shots[tn.i].adv >= 0;
      node("text", { x: p[0], y: up ? p[1] - 11 : p[1] + 20, class: "jr-mark", "text-anchor": "middle" }, svg).textContent = tn.kind;
    });

    // shot strip: width = duration, fill = pacing status (icon + label inside when it fits)
    const sy = M.t + plotH + gap;
    const blocks = shots.map((s, k) => {
      const x0 = x(spans[k].t0) + 1, w = Math.max(2, x(spans[k].t1) - x(spans[k].t0) - 2);
      const pc = PACE[s.pace], cls = pc ? pc.cls : "na";
      const g = node("g", { class: "jr-block", tabindex: 0, role: "img", "aria-label": tipLines(s).join("，") }, svg);
      node("rect", { x: x0, y: sy, width: w, height: stripH, rx: Math.min(4, w / 2), class: "jr-fill " + cls }, g);
      const short = String(s.ref || "").replace(/^原?镜头?\s*/, "");
      // narrow blocks (many short shots): drop the space, then the icon, then shrink the number
      const icon = pc ? pc.icon : "";
      const fit = [[icon ? `${short} ${icon}` : short, 12, 10], [short + icon, 11, 3], [short, 11, 2], [short, 9, 0.5]]
        .find(([s, px, pad]) => s && textW(s, px) + pad <= w);
      if (fit) node("text", { x: x0 + w / 2, y: sy + 18.5, "text-anchor": "middle", class: "jr-blab " + cls, style: `font-size:${fit[1]}px` }, g).textContent = fit[0];
      return g;
    });

    // x axis (seconds)
    if (timed) {
      const step = dom <= 8 ? 1 : dom <= 16 ? 2 : dom <= 40 ? 5 : 10;
      for (let t = 0; t <= dom + 1e-6; t += step) {
        node("text", { x: x(t), y: sy + stripH + 16, class: "jr-xlab", "text-anchor": t === 0 ? "start" : "middle" }, svg).textContent = t === 0 ? "0 秒" : String(t);
      }
    }

    // hover / focus layer
    const tip = document.createElement("div");
    tip.className = "jr-tip"; tip.hidden = true; box.appendChild(tip);
    const show = k => {
      const p = pts[k];
      cross.setAttribute("x1", p[0]); cross.setAttribute("x2", p[0]); cross.setAttribute("visibility", "visible");
      blocks.forEach((b, m) => b.classList.toggle("dim", m !== k));
      const lines = tipLines(shots[k]);
      const strong = document.createElement("b"); strong.textContent = lines[0];
      tip.replaceChildren(strong, ...lines.slice(1).map(l => { const d = document.createElement("div"); d.textContent = l; return d; }));
      tip.hidden = false;
      const scale = box.clientWidth / W;
      let left = p[0] * scale + 14;
      if (left + tip.offsetWidth > box.clientWidth) left = p[0] * scale - tip.offsetWidth - 14;
      tip.style.left = Math.max(0, left) + "px";
      tip.style.top = Math.max(0, p[1] * scale - 24) + "px";
    };
    const hide = () => { cross.setAttribute("visibility", "hidden"); blocks.forEach(b => b.classList.remove("dim")); tip.hidden = true; };
    const hit = node("rect", { x: M.l, y: M.t, width: pw, height: plotH + gap + stripH, class: "jr-hit" }, svg);
    hit.addEventListener("pointermove", e => {
      const r = svg.getBoundingClientRect();
      const px = (e.clientX - r.left) * (W / r.width);
      let k = spans.findIndex(sp => px <= x(sp.t1));
      if (k < 0) k = shots.length - 1;
      show(k);
    });
    hit.addEventListener("pointerleave", hide);
    blocks.forEach((b, k) => { b.addEventListener("focus", () => show(k)); b.addEventListener("blur", hide); });
  }

  function renderJourney() {
    if (!tracks.length) { $("journey").classList.add("hidden"); return; }
    const stats = tracks.map(t => trackStats(t.data.shots));
    const shared = stats.every(s => s.timed) ? Math.max(...stats.map(s => s.total)) : null;
    const anyTimed = stats.some(s => s.timed);
    $("journeyLegend").innerHTML = `
      <span class="jr-key"><svg width="24" height="10" aria-hidden="true"><line x1="1" y1="5" x2="23" y2="5" class="jr-line"/><circle cx="12" cy="5" r="3.5" class="jr-dot"/></svg>局势：越高主角越占优${JR.subject ? `（主角：${esc(JR.subject)}）` : ""}</span>
      ${anyTimed ? `<span>下方色条是镜头，宽度＝时长：</span>
      <span class="jr-key"><i class="jr-sw good"></i>✓ 合适</span>
      <span class="jr-key"><i class="jr-sw warn"></i>◐ 偏松</span>
      <span class="jr-key"><i class="jr-sw bad"></i>✕ 拖沓（0–2 个动作超过 1.5 秒）</span>
      <span class="jr-key"><i class="jr-sw ex"></i>⏸ 豁免（施法、蓄力）</span>` : `<span>下方色条是镜头（原稿没写时长，按顺序等宽排列）</span>`}
      ${shared ? `<span>两张图横轴是同一比例</span>` : ""}`;
    $("journeyTracks").innerHTML = tracks.map((t, k) => {
      const s = stats[k], shots = t.data.shots;
      const reversals = s.turns.filter(x => x.kind === "反转").length;
      const chips = [`${shots.length} 个镜头`, s.timed ? `约 ${fmtSec(s.total)} 秒` : "未写时长", `${reversals} 次反转`]
        .map(c => `<span class="fact">${c}</span>`).join("")
        + (s.slow ? `<span class="fact"><i class="jr-sw bad"></i>${s.slow} 个拖沓镜头</span>` : "")
        + (s.loose ? `<span class="fact"><i class="jr-sw warn"></i>${s.loose} 个偏松镜头</span>` : "");
      const rows = shots.map(b => `<tr><td>${esc(b.ref)}</td><td>${esc(b.label)}</td><td>${esc(b.phase || "")}</td>
        <td class="n">${typeof b.dur === "number" ? fmtSec(b.dur) + " 秒" : "—"}</td><td class="n">${typeof b.actions === "number" ? b.actions : "—"}</td>
        <td>${b.pace ? `${PACE[b.pace].icon} ${esc(b.pace)}${b.exempt ? "（" + esc(b.exempt) + "）" : ""}` : "—"}</td>
        <td class="n">${b.adv > 0 ? "+" : ""}${esc(b.adv)} ${advWord(b.adv)}</td></tr>`).join("");
      return `
      <div class="card jr-card">
        <div class="jr-head"><h3>${t.title}</h3><div class="jr-chips">${chips}</div></div>
        ${t.data.note ? `<p class="jr-note">${esc(t.data.note)}</p>` : ""}
        <div class="jr-chart" id="jr-chart-${k}"></div>
        <details class="jr-table"><summary>查看数据表</summary>
          <table class="tbl"><thead><tr><th>镜头</th><th>节拍</th><th>阶段</th><th>时长</th><th>动作数</th><th>节奏</th><th>局势</th></tr></thead><tbody>${rows}</tbody></table>
        </details>
      </div>`;
    }).join("");
    const draw = () => tracks.forEach((t, k) => drawTrack($(`jr-chart-${k}`), t, shared));
    draw();
    if (window.ResizeObserver) {
      let lastW = $("journeyTracks").clientWidth;
      new ResizeObserver(() => { const w = $("journeyTracks").clientWidth; if (w !== lastW) { lastW = w; draw(); } }).observe($("journeyTracks"));
    }
  }

  /* ---------- nav ---------- */
  function renderNav() {
    const items = [];
    if (tracks.length) items.push(["journey", "打斗历程"]);
    items.push(["overview", "总览"]);
    if ((DATA.recheck || []).length) items.push(["recheck", "复诊"]);
    items.push(["advice", "逐段建议"]);
    if (wording) items.push(["wording", "动作描述"]);
    if (impact) items.push(["impact", "攻防反馈"]);
    if (vfxList.length) items.push(["vfx", "特效检查"]);
    if (hasDraft) items.push(["draft", "参考稿"]);
    $("nav").innerHTML = items.map(([id, t]) => `<a href="#${id}">${t}</a>`).join("");
    $("brandTitle").textContent = META.title ? "· " + META.title : "";
  }

  /* ---------- overview ---------- */
  function renderOverview() {
    const facts = [["题材", META.genre], ["战局", META.matchup], ["媒介", META.medium], ["模式", META.mode]]
      .filter(f => f[1]).map(([k, v]) => `<span class="fact"><span>${k}</span>${esc(v)}</span>`).join("");

    const order = { P0: 0, P1: 1, P2: 2 };
    const todo = pairs.map((p, i) => ({ p, i })).filter(x => x.p.severity !== "P2")
      .sort((a, b) => (order[a.p.severity] ?? 1) - (order[b.p.severity] ?? 1) || a.i - b.i).slice(0, 3);
    const todoHtml = todo.length ? todo.map(({ p, i }) => {
      const s = sevOf(p.severity); const first = (p.advisory_notes || [])[0] || "";
      return `<li><a href="#pair-${i}"><span class="pill ${s.cls}">${esc(s.label)}</span>
        <span class="t-title">${esc(p.stage_title)}</span>
        <span class="t-meta">${esc(p.before_ref || "")}${first ? "：" + esc(first) : ""}</span></a></li>`;
    }).join("") : `<li class="draft-info">没有重点建议或节奏微调，可以直接看进阶加分。</li>`;

    const count = k => pairs.filter(p => p.severity === k).length;
    let draftInfo = "未附参考稿";
    if (units.length) {
      const total = units.reduce((s, u) => s + (u.est_sec || 0), 0);
      draftInfo = `参考稿：${units.length} 个生成单元，共约 ${total} 秒（每个单元上限 ${LIMIT} 秒）`;
    } else if (DATA.rewrite_plain) draftInfo = `参考稿：${esc(DATA.rewrite_plain.label || "参考调整稿")}`;

    const dims = (DATA.dimensions || []).map((d, i) => {
      const r = ROOM[d.room] || { label: d.room, cls: "plain" };
      const extra = i === 5 || /特效/.test(d.label) ? `<span class="d-extra">有特效时才看</span>` : "";
      return `<tr><td class="d-name">${esc(d.label)}${extra}</td>
        <td class="d-state"><span class="pill ${r.cls}">${esc(r.label)}</span></td>
        <td class="d-note">${esc(d.note || "")}</td></tr>`;
    }).join("");

    const gn = DATA.global_notes || {};
    const props = (gn.activated_props || []).map(p => `<span class="tag">${esc(p)}</span>`).join("");
    const notes = (gn.iq || gn.environment || gn.rhythm) ? `
      <div class="notes3">
        <div class="card note-card"><h4>战术动因</h4><p>${esc(gn.iq || "—")}</p></div>
        <div class="card note-card"><h4>环境互动</h4><p>${esc(gn.environment || "—")}</p>${props ? `<div class="tags">${props}</div>` : ""}</div>
        <div class="card note-card"><h4>慢镜、特写与声音</h4><p>${esc(gn.rhythm || "—")}</p></div>
      </div>` : "";

    const assume = (META.assumptions || []).length
      ? `<div class="assume">本次按以下前提审看：<ul>${META.assumptions.map(a => `<li>${esc(a)}</li>`).join("")}</ul></div>` : "";

    $("head").innerHTML = `
      <h1 class="doc-title">${esc(META.title)}</h1>
      ${META.subtitle ? `<p class="doc-sub">${esc(META.subtitle)}</p>` : ""}
      <div class="facts">${facts}</div>
      <div class="card verdict">
        <div class="verdict-label">一句话总观察</div>
        <p class="verdict-text">${esc(META.core_observation)}</p>
      </div>`;
    $("overview").innerHTML = `
      <h2 class="sec-title">总览</h2>
      <div class="legend">
        <span><b>怎么读：</b>颜色在全页含义一致</span>
        <span class="pill hi">重点建议 / 重点调整</span>
        <span class="pill mid">节奏微调 / 可以加强</span>
        <span class="pill lo">进阶加分 / 已经不错</span>
        <span><mark class="m-hi">暖色划线</mark> 原稿值得留意处</span>
        <span><mark class="m-lo">绿色划线</mark> 参考稿新增内容</span>
      </div>
      <div class="ov-grid">
        <div class="card box"><h3>建议先改这几处</h3><ol class="todo">${todoHtml}</ol></div>
        <div class="card box">
          <h3>建议数量</h3>
          <div class="stats">
            <div class="stat hi"><b>${count("P0")}</b><span>重点建议</span></div>
            <div class="stat mid"><b>${count("P1")}</b><span>节奏微调</span></div>
            <div class="stat lo"><b>${count("P2")}</b><span>进阶加分</span></div>
          </div>
          <p class="draft-info">${draftInfo}</p>
          ${wording && wording.length ? `<p class="draft-info">动作描述：${wording.length} 处说法 AI 看不懂，已换成直白写法，<a href="#wording">去看</a></p>` : ""}
          ${impact && impact.length ? `<p class="draft-info">攻防反馈：原稿 ${impact.length} 次攻防，${impact.filter(m => m.severity).length} 次看不出轻重，<a href="#impact">去看</a></p>` : ""}
          ${vfxList.length ? `<p class="draft-info">特效检查：${vfxList.length} 个特效，${vfxList.filter(v => v.severity).length} 个还可以写得更细，<a href="#vfx">去看</a></p>` : ""}
        </div>
      </div>
      <div class="card" style="margin-top:16px;overflow:hidden">
        <table class="dims">${dims}</table>
      </div>
      ${notes}
      ${assume}`;
  }

  /* ---------- recheck ---------- */
  function renderRecheck() {
    const rows = DATA.recheck || [];
    if (!rows.length) return;
    $("recheck").classList.remove("hidden");
    $("recheckTable").innerHTML = `<thead><tr><th>上一轮建议</th><th>落实情况</th><th>说明</th></tr></thead><tbody>${
      rows.map(r => `<tr><td>${esc(r.item)}</td><td><span class="pill ${STATUS[r.status] || "plain"}">${esc(r.status || "")}</span></td><td>${esc(r.note || "")}</td></tr>`).join("")
    }</tbody>`;
  }

  /* ---------- advice ---------- */
  function renderPairs() {
    $("pairs").innerHTML = pairs.map((p, i) => {
      const s = sevOf(p.severity);
      const notes = (p.advisory_notes || []);
      const linked = (p.shot_nums || []).map(n => shotMap[n]).filter(Boolean);
      const more = (p.why_note || linked.length) ? `
        <details class="more"><summary>为什么这样调${linked.length ? `，以及对应的 ${linked.length} 张镜头卡` : ""}</summary>
          <div class="more-body">
            ${p.why_note ? `<p class="why"><b>思路：</b>${esc(p.why_note)}</p>` : ""}
            ${linked.map(sh => `<div class="mini"><div class="lens">${esc(sh.card)}</div><div class="act">${esc(sh.body)}</div></div>`).join("")}
          </div></details>` : "";
      return `
      <article class="card pair ${s.cls}" id="pair-${i}" data-sev="${esc(p.severity || "")}">
        <div class="pair-head">
          <span class="pair-no">${esc(p.stage_no || String(i + 1).padStart(2, "0"))}</span>
          <h3 class="pair-title">${esc(p.stage_title)}</h3>
          ${s.label ? `<span class="pill ${s.cls}">${esc(s.label)}</span>` : ""}
        </div>
        <div class="pair-cols">
          <div class="pair-col before">
            <div class="col-label">原稿<small>${esc(p.before_ref || "")}</small></div>
            <p class="prose">${hl(p.before_text || "", "m-hi")}</p>
            ${notes.length ? `<div class="obs-wrap"><div class="obs-label">观察</div><ul class="obs">${notes.map(n => `<li>${esc(n)}</li>`).join("")}</ul></div>` : ""}
          </div>
          <div class="pair-col after">
            <div class="col-label">参考调整<small>${esc(p.after_ref || "")}</small></div>
            <p class="prose">${hl(p.after_text || "", "m-lo")}</p>
            ${(p.gain_tags || []).length ? `<div class="gains"><span class="gain-label">带来的变化</span>${p.gain_tags.map(t => `<span class="tag">${esc(t)}</span>`).join("")}</div>` : ""}
          </div>
        </div>
        ${more}
      </article>`;
    }).join("");

    const present = ["P0", "P1", "P2"].filter(k => pairs.some(p => p.severity === k));
    if (present.length < 2) { $("filters").classList.add("hidden"); return; }
    const opts = [["all", `全部 ${pairs.length}`]].concat(present.map(k => [k, `${SEV[k].label} ${pairs.filter(p => p.severity === k).length}`]));
    $("filters").innerHTML = opts.map(([k, t], i) => `<button type="button" data-f="${k}" class="${i ? "" : "on"}">${t}</button>`).join("");
    $("filters").addEventListener("click", e => {
      const b = e.target.closest("button"); if (!b) return;
      $("filters").querySelectorAll("button").forEach(x => x.classList.toggle("on", x === b));
      document.querySelectorAll(".pair").forEach(c => c.classList.toggle("hidden", b.dataset.f !== "all" && c.dataset.sev !== b.dataset.f));
    });
  }

  /* ---------- wording ---------- */
  function renderWording() {
    if (!wording) return;
    $("wording").classList.remove("hidden");
    if (!wording.length) {
      $("wordingList").innerHTML = `<div class="card wd-none">原稿的动作描述都能直接照着做，不用改。</div>`;
      return;
    }
    $("wordingList").innerHTML = wording.map(w => {
      const s = sevOf(w.severity);
      const after = (w.after_shots || []).filter(n => shotMap[n]).map(n => `<a href="#shot-${n}">镜 ${n}</a>`).join("、");
      return `
      <div class="card wd">
        <div class="wd-from">
          <div class="wd-cap"><span>${esc(w.where || "原稿")}</span><span class="pill plain">${esc(w.kind)}</span><span class="pill ${s.cls}">${esc(s.label)}</span></div>
          <p class="wd-quote"><span>${esc(w.quote)}</span></p>
          <p class="wd-why">AI 为什么看不懂：${esc(w.why)}</p>
        </div>
        <div>
          <div class="wd-cap"><span>直白写法</span>${after ? `<span>用在参考稿 ${after}</span>` : ""}</div>
          <p class="wd-plain">${esc(w.plain)}</p>
        </div>
      </div>`;
    }).join("");
  }

  /* ---------- impact ---------- */
  const PARTS = ["身体", "兵器", "脚下"];
  function renderImpact() {
    if (!impact) return;
    $("impact").classList.remove("hidden");
    if (!impact.length) {
      $("impactList").innerHTML = `<div class="card wd-none">原稿没有互相攻防的动作，这一项不用看。</div>`;
      return;
    }
    const checks = m => `<div class="im-checks">${PARTS.map(c => {
      const ok = (m.has || []).includes(c);
      return `<span class="chk ${ok ? "ok" : "no"}">${ok ? "✓" : "○"} ${c}</span>`;
    }).join("")}</div>`;
    const help = `
      <div class="card vfx-help" style="margin-bottom:0">
        <b>看三处：</b>身体（手臂、膝盖、头怎么动）· 兵器（弹开、压低、脱手，护甲和护盾也算）· 脚下（后退、滑开、撞到什么）。<br>
        <b>至少要有：</b>轻挡有任意一处；重挡要看到人后退、屈膝或手臂压弯；挡不住时兵器和人都要有变化；打中时身体要有反应；躲开要写清这一下从哪里擦过、打到什么。
      </div>`;
    const weak = impact.filter(m => m.severity).map(m => {
      const s = sevOf(m.severity);
      const after = (m.after_shots || []).filter(n => shotMap[n]).map(n => `<a href="#shot-${n}">镜 ${n}</a>`).join("、");
      return `
      <div class="card wd">
        <div class="wd-from">
          <div class="wd-cap"><span>${esc(m.where || "原稿")}</span><span class="pill plain">${esc(m.result)}</span><span class="pill ${s.cls}">${esc(s.label)}</span></div>
          <p class="im-move">${esc(m.move)}</p>
          ${checks(m)}
          <p class="wd-why">还缺：${esc((m.missing || []).join("、"))}${m.note ? `。${esc(m.note)}` : ""}</p>
        </div>
        <div>
          <div class="wd-cap"><span>可以补成</span>${after ? `<span>用在参考稿 ${after}</span>` : ""}</div>
          <p class="wd-plain">${esc(m.fix)}</p>
        </div>
      </div>`;
    }).join("");
    const fine = impact.filter(m => !m.severity);
    const ok = fine.length ? `
      <div class="card im-ok"><h3>这 ${fine.length} 次写得够清楚，可以保留</h3><ul>${fine.map(m => `
        <li><span class="im-ref">${esc(m.where || "原稿")}</span><span class="pill plain">${esc(m.result)}</span>
          <span class="im-what">${esc(m.move)}${m.note ? `：${esc(m.note)}` : ""}</span>${checks(m)}</li>`).join("")}</ul></div>` : "";
    $("impactList").innerHTML = help + weak + ok;
  }

  /* ---------- vfx ---------- */
  function renderVfx() {
    if (!vfxList.length) return;
    $("vfx").classList.remove("hidden");
    $("vfxHelp").innerHTML = `
      <b>五个检查点：</b>造型锚（像现实里的什么东西）· 三段色（高光芯 → 主色 → 边缘）· 边缘材质（怎么破、什么质感）·
      运动时序（怎么动、最后碎成什么）· 环境证据（让周围发生了什么）。<br>
      <b>等级：</b>命中 0–1 项为 L0，2 项 L1，3–4 项 L2，5 项 L3。<b>目标：</b>招牌技能 L3，常规技能 L2，点缀 L1。
      实心格是原稿现在的等级，绿色虚线格是建议目标。`;
    $("vfxList").innerHTML = vfxList.map(v => {
      const has = new Set(v.has || []);
      const rungs = LEVELS.map((name, i) => {
        const cls = ["rung", i === v.level ? "now" : "", i === v.target ? "target" : ""].join(" ");
        return `<span class="${cls}" title="${name}">${name.split(" ")[0]}</span>`;
      }).join("");
      const s = v.severity ? sevOf(v.severity) : { label: "已达标", cls: "lo" };
      const checks = CHECKS.map(c => `<span class="chk ${has.has(c) ? "ok" : "no"}">${has.has(c) ? "✓" : "○"} ${c}</span>`).join("")
        + (v.consistent === false ? `<span class="chk bad">✕ 跨镜不一致</span>` : v.consistent === true ? `<span class="chk ok">✓ 跨镜一致</span>` : "");
      const after = (v.after_shots || []).filter(n => shotMap[n]).map(n => `<a href="#shot-${n}">镜 ${n}</a>`).join("、");
      return `
      <div class="card vfx">
        <div>
          <span class="vfx-name">${esc(v.effect)}</span><span class="vfx-where">${esc(v.where || "")}</span>
          <div style="margin-top:6px;display:flex;gap:6px;flex-wrap:wrap">
            <span class="pill plain">${esc(v.role)}技能</span>
            <span class="pill ${s.cls}">${esc(s.label)}</span>
          </div>
        </div>
        <div>
          <div class="ladder">${rungs}</div>
          <div class="ladder-cap">现在 ${LEVELS[v.level]} · 目标 ${LEVELS[v.target]}</div>
        </div>
        <div class="checks">${checks}</div>
        ${(v.note || after) ? `<p class="vfx-note">${esc(v.note || "")}${after ? `${v.note ? " " : ""}参考稿写法见 ${after}。` : ""}</p>` : ""}
      </div>`;
    }).join("");
  }

  /* ---------- draft ---------- */
  const secPlain = list => (list || []).filter(s => s && s.text).map(s => `[${s.tag}]\n${s.text}`);
  function unitPlain(u, withGlobals) {
    const parts = withGlobals ? secPlain(DATA.seedance.global_sections) : [];
    parts.push(...secPlain(u.overrides));
    parts.push(`<\n${(u.shots || []).map(s => `${s.card}\n\n${s.body}`).join("\n\n")}\n>\n[声音设计]\n${u.sound_design || ""}`);
    return parts.join("\n\n");
  }
  const fullPlain = () => secPlain(DATA.seedance.global_sections).concat(units.map(u => unitPlain(u, false))).join("\n\n");

  function renderDraft() {
    if (!hasDraft) { $("draft").classList.add("hidden"); $("topCopyBtn").classList.add("hidden"); return; }
    if (!units.length) {
      const rp = DATA.rewrite_plain;
      $("draftTitle").textContent = rp.label || "参考调整稿";
      $("draftDesc").textContent = "纯文本参考稿，可整段复制。";
      $("draftBody").innerHTML = `<div class="plain-draft">${esc(rp.text)}</div>`;
      const h = () => copyText(rp.text, "已复制参考稿");
      $("topCopyBtn").addEventListener("click", h); $("bottomCopyBtn").addEventListener("click", h);
      return;
    }
    const sd = DATA.seedance;
    $("draftTitle").textContent = sd.version_label || "参考调整稿";
    $("draftDesc").textContent = `每个单元是一次视频生成，可以单独复制提交（会自动带上全局栏目）。单元上限 ${LIMIT} 秒。`;
    const globals = (sd.global_sections || []).map(g => `<div class="glob"><b>[${esc(g.tag)}]</b>${esc(g.text)}</div>`).join("");
    const unitHtml = units.map((u, idx) => {
      const pct = Math.min(100, Math.round((u.est_sec || 0) / LIMIT * 100));
      return `
      <div class="unit">
        <div class="unit-bar">
          <span class="unit-title">${esc(u.title || "单元 " + u.unit_index)}</span>
          <div class="timebar"><div class="timebar-rail"><div class="timebar-fill" style="width:${pct}%"></div></div>
            <div class="timebar-cap">约 ${u.est_sec} 秒 / 上限 ${LIMIT} 秒</div></div>
          <button class="btn" type="button" data-copy-u="${idx}">复制本单元</button>
        </div>
        ${(u.overrides || []).map(o => `<div class="override"><b>[${esc(o.tag)}]</b>${esc(o.text)}</div>`).join("")}
        ${(u.shots || []).map(s => `
          <div class="shot" id="shot-${s.num}">
            <div class="shot-no">${s.num}</div>
            <div>
              <div class="shot-card"><b>镜头卡</b>${esc(s.card)}</div>
              <div class="shot-body"><b>画面</b>${esc(s.body)}</div>
            </div>
          </div>`).join("")}
        <div class="sound"><b>声音设计</b>${esc(u.sound_design || "")}</div>
      </div>`;
    }).join("");
    $("draftBody").innerHTML = (globals ? `<div class="globals">${globals}</div>` : "") + unitHtml;
    document.querySelectorAll("[data-copy-u]").forEach(b => b.addEventListener("click", () => {
      const u = units[Number(b.dataset.copyU)];
      copyText(unitPlain(u, true), `已复制「${u.title || "单元 " + u.unit_index}」（含全局栏目）`);
    }));
    const all = () => copyText(fullPlain(), "已复制完整参考稿");
    $("topCopyBtn").addEventListener("click", all); $("bottomCopyBtn").addEventListener("click", all);
  }

  renderNav();
  renderOverview();
  renderJourney();
  renderRecheck();
  renderPairs();
  renderWording(); renderImpact();
  renderVfx();
  renderDraft();
})();
</script>
</body>
</html>
"""


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass

    parser = argparse.ArgumentParser(description="将打斗分镜审片建议 JSON 渲染为离线 HTML")
    parser.add_argument("input_json", help="diagnosis.json 路径")
    parser.add_argument("-o", "--output", help="输出 HTML 路径（默认同目录同名 .html）")
    args = parser.parse_args()

    in_path = Path(args.input_json).resolve()
    if not in_path.exists():
        print(f"错误：找不到输入文件 {in_path}", file=sys.stderr)
        return 1
    try:
        raw = in_path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        print(f"错误：{in_path.name} 不是 UTF-8 编码，请用 UTF-8 重新保存", file=sys.stderr)
        return 1
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as e:
        print(f"错误：JSON 语法有误，第 {e.lineno} 行第 {e.colno} 列：{e.msg}", file=sys.stderr)
        return 1

    errors, warnings = validate_data(data)
    for w in warnings:
        print(f"WARN: {w}", file=sys.stderr)
    if errors:
        print("ERROR: 校验未通过，没有生成页面：", file=sys.stderr)
        for e in errors:
            print(f"ERROR: {e}", file=sys.stderr)
        return 2

    out_path = Path(args.output).resolve() if args.output else in_path.with_suffix(".html")
    out_path.parent.mkdir(parents=True, exist_ok=True)

    title = f"{data['meta'].get('title', '打斗分镜')} · 审片建议单"
    # Escape every "<" so nothing inside the data can close or confuse the <script> block.
    safe_json = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    rendered = (
        HTML_TEMPLATE
        .replace("__PAGE_TITLE__", html.escape(title))
        .replace("__JSON_DATA__", safe_json)
    )
    out_path.write_text(rendered, encoding="utf-8")
    print(f"OK: {out_path}" + (f"（{len(warnings)} 条 WARN）" if warnings else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
