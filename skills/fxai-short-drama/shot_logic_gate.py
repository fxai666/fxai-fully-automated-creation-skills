# -*- coding: utf-8 -*-
"""镜头合理性门禁（连戏 / Continuity · 程序化，零文本产物）。

对应真实影视制作里场记（Script Supervisor）逐镜检查的那张清单。判据唯一真源在
shot_logic_spec_data.py 的 CHECKS / *_SIGNALS / *_EXEMPT / SHOT_SIZES，本门禁不另抄一套。

只实现旧门禁没查的缺口项（how=implemented），已有门禁覆盖的（covered）不重复实现：
  audit_axis          180°轴线：同场戏同一角色左右跳变无越轴交代（AXIS）
  audit_direction     运动/出入画方向无故反向（DIRECTION）
  audit_establishing  新场景首镜缺建立镜头（ESTABLISH，warn）
  audit_30deg         相邻镜景别相同且机位未变=跳切风险（30DEG，warn）
  audit_light_time    同场戏光线/色温跨镜跳变（TIME_LIGHT，warn）
  audit_ride_posture  御剑镜写蹲姿且无竞速豁免（RIDE_POSTURE，error）
  audit_sword_cast    发剑气镜写摸剑放气且无合法发剑动作（SWORD_CAST，error）

设计原则（沿用 narrative_gate/causal_chain_gate）：只报机器能确证的；显式声明优先；
拿不准不报。解析不到信号一律跳过，交给人工目检。

挂链：drama_gate.gate_storyboard（规划阶段）/ gate_prompt（提示词阶段），按项目规范凭据启用。
用法：python shot_logic_gate.py <run脚本.py> [--json]
"""
from __future__ import print_function

import argparse
import io
import json
import os
import re
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import shot_logic_spec_data as SPD

LEFT = SPD.LEFT_SIGNALS
RIGHT = SPD.RIGHT_SIGNALS
CROSS_EXEMPT = SPD.CROSSING_EXEMPT
MOVE_R = SPD.MOVE_RIGHT
MOVE_L = SPD.MOVE_LEFT
TURN_EXEMPT = SPD.TURN_EXEMPT
SIZES = SPD.SHOT_SIZES
EST_SIZES = SPD.ESTABLISH_SIZES
EST_EXEMPT = SPD.ESTABLISH_EXEMPT
LIGHT_DIR_MAP = SPD.LIGHT_DIR_MAP
LIGHT_EXEMPT = SPD.LIGHT_CHANGE_EXEMPT
RIDE_CROUCH = SPD.RIDE_CROUCH_SIGNALS
RIDE_UPRIGHT = SPD.RIDE_UPRIGHT_SIGNALS
RIDE_CROUCH_EXEMPT = SPD.RIDE_CROUCH_EXEMPT
RIDE_STATE = SPD.RIDE_STATE_SIGNALS
CAST_TOUCH = SPD.CAST_TOUCH_SIGNALS
CAST_QI = SPD.CAST_QI_SIGNALS
CAST_LEGIT = SPD.CAST_LEGIT_SIGNALS
CAST_HANDS_OFF = SPD.CAST_HANDS_OFF

# 机位/运镜角度词（用于 30° 规则近似：两镜机位描述集合相同视为未变化）
CAM_ANGLES = ("低机位", "高机位", "平视", "仰拍", "俯拍", "过肩", "横移", "环绕",
              "快推", "缓推", "缓拉", "快拉", "对拉", "跟拍", "固定机位", "推镜", "拉镜")
# 明确换机位/切镜声明（命中即认为机位有变化，30° 规则放行）
CAM_CHANGE = ("换机位", "切镜", "转中景", "转近景", "转特写", "景别由", "机位由", "改机位")

_ROLE_HINT = ("女子", "男子", "女人", "男人", "少侠", "侠女", "人物", "侠客", "剑客")


def _load_shots(path):
    with io.open(path, encoding="utf-8") as f:
        src = f.read()
    ns = {"__name__": "_shot_logic_shots", "__file__": path}
    try:
        exec(compile(src, path, "exec"), ns)
    except SystemExit:
        pass
    return ns.get("SHOTS", [])


def _detail(shot):
    p = shot.get("prompt") or ""
    m = re.search(r"详细描述:\s*(.*?)(?:\n整体音效:|\Z)", p, re.S)
    return m.group(1) if m else p


def _scene_key(shot):
    raw = str(shot.get("scene") or "")
    m = re.search(r"(\d{3})", raw)
    if m:
        return m.group(1), raw
    for im in (shot.get("images") or []):
        m = re.search(r"(\d{3})", str(im))
        if m:
            return m.group(1), str(im)
    return "", raw


def _roles(shots):
    for sh in shots:
        p = sh.get("prompt") or ""
        m = re.search(r"主体定义:\s*(.*?)(?:\n摘要:)", p, re.S)
        if not m:
            continue
        roles = set()
        for line in m.group(1).splitlines():
            mm = re.search(r"<Subject (\d+)> 是 <Picture \d+> 中的([^。]+)", line)
            if mm and any(h in mm.group(2) for h in _ROLE_HINT):
                roles.add(int(mm.group(1)))
        if roles:
            return roles
    return {1, 2}


def _size(shot):
    """取本镜景别：优先 [Shot N] 句，退回 style 句。"""
    d = _detail(shot)
    for line in d.splitlines():
        if "[Shot" in line:
            for s in SIZES:
                if s in line:
                    return s
    for s in SIZES:
        if s in d:
            return s
    return None


def _cam_angles(shot):
    d = _detail(shot)
    return frozenset(a for a in CAM_ANGLES if a in d)


def _sides(shot, roles):
    """逐句按 <Subject N> 归属，取每个角色明确的画面左/右侧。返回 {role:'left'/'right'}。"""
    out = {}
    for sent in re.split(r"[。；\n]", _detail(shot)):
        cur = None
        for part in re.split(r"(<Subject \d+>)", sent):
            mm = re.match(r"<Subject (\d+)>", part)
            if mm:
                cur = int(mm.group(1))
                continue
            if cur not in roles:
                continue
            if cur in out:
                continue
            # 信号须紧跟该主体片段；限定片段长度，避免跨句误取
            seg = part[:40]
            if any(s in seg for s in LEFT):
                out[cur] = "left"
            elif any(s in seg for s in RIGHT):
                out[cur] = "right"
    return out


def _motion(shot):
    d = _detail(shot)
    m = set()
    if any(s in d for s in MOVE_R):
        m.add("R")
    if any(s in d for s in MOVE_L):
        m.add("L")
    if (m == {"R", "L"}) and any(t in d for t in TURN_EXEMPT):
        return set()  # 有转身交代的同镜双向，视为合法
    return m


def _lights(shot):
    """只取光位方向类（归一化：轮廓光=逆光=back）；色温/签名色不参与连贯性判据。"""
    d = _detail(shot)
    return frozenset(cls for word, cls in LIGHT_DIR_MAP.items() if word in d)


def _exempt(shot, key):
    """显式声明字段 truthy 即放行该项（显式声明优先）。"""
    return bool(shot.get(key))


# ---------------------------------------------------------------- 1 轴线
def audit_axis(shots):
    out = []
    roles = _roles(shots)
    prev_side = {}
    prev_scene = {}
    for i, sh in enumerate(shots, 1):
        k, _ = _scene_key(sh)
        sides = _sides(sh, roles)
        for r, side in sides.items():
            old = prev_side.get(r)
            old_scene = prev_scene.get(r)
            if old and old_scene == k and old != side:  # 同场戏左右互换
                if _exempt(sh, "axis_exempt") or _exempt(sh, "crossing_note"):
                    continue
                txt = _detail(sh)
                if any(e in txt for e in CROSS_EXEMPT):
                    continue
                out.append(
                    "镜%d <Subject %d> 画面方位由「%s」跳到「%s」（同一场戏 %s）——越轴："
                    "观众会觉得两人位置对调、空间错乱。把机位保持在轴线同一侧；"
                    "确需换边写明「%s」之一作过渡。"
                    % (i, r, "画左" if old == "left" else "画右",
                       "画左" if side == "left" else "画右", k or "同场景",
                       "、".join(CROSS_EXEMPT[:4])))
            prev_side[r] = side
            prev_scene[r] = k
    return out


# ---------------------------------------------------------------- 2 运动方向
def audit_direction(shots):
    out = []
    prev_scene, prev_motion = {}, {}
    for i, sh in enumerate(shots, 1):
        k, _ = _scene_key(sh)
        m = _motion(sh)
        old_m = prev_motion.get(k)
        if old_m and m and old_m != m and not (old_m & m):  # 同场景运动方向整个翻转
            if _exempt(sh, "direction_exempt"):
                pass
            else:
                txt = _detail(sh)
                if not any(t in txt for t in TURN_EXEMPT) and not any(c in txt for c in CROSS_EXEMPT):
                    out.append(
                        "镜%d 运动方向由「%s」翻转为「%s」（同一场戏 %s）——"
                        "出画入画方向无交代会让观众读成「突然回头/空间错乱」。"
                        "统一同场戏运动方向；要反向写「转身/折返」交代，或用中性镜头过渡。"
                        % (i, "→画右" if "R" in old_m else "→画左",
                           "→画右" if "R" in m else "→画左", k or "同场景"))
        prev_motion[k] = m
    return out


# ---------------------------------------------------------------- 3 建立镜头
def audit_establishing(shots):
    out = []
    seen_scene = set()
    for i, sh in enumerate(shots, 1):
        k, raw = _scene_key(sh)
        if not k or k in seen_scene:
            continue
        seen_scene.add(k)
        if i == 1:
            continue  # 全片第一镜本身就是开场建立，另论
        txt = _detail(sh)
        if any(e in txt for e in EST_EXEMPT):
            continue
        if _exempt(sh, "establish_exempt"):
            continue
        sz = _size(sh)
        if sz and sz in EST_SIZES:
            continue
        out.append(
            "镜%d 进入新场景「%s」首镜景别为「%s」，前面没有建立镜头——"
            "观众不知道这两个人此刻在什么空间关系里（谁左谁右、离多远）。"
            "第一镜给一个大远景/全景交代空间，或写「承接上镜…」明确空间已建立。"
            % (i, raw or k, sz or "未标明景别"))
    return out


# ---------------------------------------------------------------- 4 30度规则
def audit_30deg(shots):
    out = []
    for i in range(1, len(shots)):
        a, b = shots[i - 1], shots[i]
        sa, sb = _size(a), _size(b)
        if not sa or not sb or sa != sb:
            continue  # 景别有变化，安全
        ca, cb = _cam_angles(a), _cam_angles(b)
        txt = _detail(b)
        if ca != cb or any(c in txt for c in CAM_CHANGE):
            continue
        ka, _ = _scene_key(a)
        kb, _ = _scene_key(b)
        if ka != kb:
            continue
        if _exempt(b, "cam_exempt"):
            continue
        out.append(
            "镜%d→镜%d 都是「%s」景别、机位/运镜描述也几乎相同（%s）——"
            "剪起来像原地跳一下（跳切 / 30°规则）。相邻镜换个景别（中景→近景）"
            "或换机位角度（>30°），别只把镜头稍微挪一点。"
            % (i, i + 1, sa, "/".join(sorted(ca)) or "均未标机位"))
    return out


# ---------------------------------------------------------------- 5 光线/时间
def audit_light_time(shots):
    out = []
    prev_scene, prev_light = {}, {}
    for i, sh in enumerate(shots, 1):
        k, _ = _scene_key(sh)
        cur = _lights(sh)
        old = prev_light.get(k)
        if old and cur and old != cur and not (old & cur):  # 光位/色温完全不同
            txt = _detail(sh)
            if not any(e in txt for e in LIGHT_EXEMPT) and not _exempt(sh, "light_exempt"):
                out.append(
                    "镜%d 同一场戏（%s）光位/色温由「%s」跳到「%s」——"
                    "光线连贯性断裂，观众会觉得不是同一时刻。沿用同一光位/色温；"
                    "确需变化写「云开/日落/时间推进」交代。"
                    % (i, k or "同场景",
                       "/".join(sorted(old)), "/".join(sorted(cur))))
        prev_light[k] = cur
    return out


# ---------------------------------------------------------------- 6 御剑姿态（直立站剑）
def audit_ride_posture(shots):
    """御剑镜写了蹲姿信号（双膝屈曲/身体前倾压低/半蹲）且无竞速豁免、无直立声明，报。

    地面打斗的合法屈膝不查——只有本镜出现御剑态信号才纳入。
    """
    out = []
    for i, sh in enumerate(shots, 1):
        txt = _detail(sh)
        if not any(s in txt for s in RIDE_STATE):
            continue  # 非御剑镜，跳过
        crouch = [s for s in RIDE_CROUCH if s in txt]
        if not crouch:
            continue  # 没写蹲姿
        if any(e in txt for e in RIDE_CROUCH_EXEMPT):
            continue  # 竞速/俯冲短镜显式豁免
        if any(u in txt for u in RIDE_UPRIGHT):
            continue  # 又写了恢复直立，视为有交代
        if _exempt(sh, "posture_exempt"):
            continue
        out.append(
            "镜%d 是御剑镜却写了蹲姿信号「%s」——H3 会生成全程蹲在剑上（半蹲/深蹲），"
            "观众公认出戏。御剑基准姿态是直立站在剑上：双脚一前一后踏剑身中段、腰背挺稳、膝盖放松。"
            "改成直立站姿；确需低伏只限「竞速/俯冲」短镜（≤2s）并写明理由。"
            % (i, "、".join(crouch[:3])))
    return out


# ---------------------------------------------------------------- 7 发剑动作（禁摸剑放气）
def audit_sword_cast(shots):
    """发剑气镜写了摸剑信号（摸剑柄/捋剑身/够脚下的剑）且无合法发剑动作，报。

    「剑气沿刃面脱离」若没同时写清手中握剑在做挥砍动作，H3 会生成手摸剑放气。
    """
    out = []
    for i, sh in enumerate(shots, 1):
        txt = _detail(sh)
        if not any(q in txt for q in CAST_QI):
            continue  # 本镜无发剑气，跳过
        touch = [s for s in CAST_TOUCH if s in txt]
        if not touch:
            continue
        # 合法豁免：明确写了剑指/结印、或握剑挥砍、或双手不碰剑（意念控制）
        if any(leg in txt for leg in CAST_LEGIT):
            continue
        if any(off in txt for off in CAST_HANDS_OFF):
            continue
        if _exempt(sh, "cast_exempt"):
            continue
        out.append(
            "镜%d 有发剑气动作却写了摸剑信号「%s」——H3 会生成手摸剑柄/捋剑身就冒剑气，"
            "违背御剑「手不碰脚下剑」的设定。改成剑指/并指一挥推出剑气，或写清手中握剑做挥砍、"
            "剑气沿刃面随剑势飞出。"
            % (i, "、".join(touch[:3])))
    return out


def audit_all(shots):
    out = []
    out += audit_axis(shots)
    out += audit_direction(shots)
    out += audit_establishing(shots)
    out += audit_30deg(shots)
    out += audit_light_time(shots)
    out += audit_ride_posture(shots)
    out += audit_sword_cast(shots)
    return out


def summary_table(shots):
    """每镜的解析快照，供 --json 目检门禁为何报/为何不报。"""
    roles = _roles(shots)
    rows = []
    for i, sh in enumerate(shots, 1):
        k, raw = _scene_key(sh)
        rows.append({
            "镜": i, "场景": k or raw or "?", "景别": _size(sh),
            "方位": {"S%d" % r: s for r, s in _sides(sh, roles).items()},
            "运动": sorted(_motion(sh)), "光线": sorted(_lights(sh)),
            "机位": sorted(_cam_angles(sh)),
        })
    return rows


def main():
    p = argparse.ArgumentParser(description="镜头合理性门禁（连戏/Continuity）")
    p.add_argument("run", nargs="?", help="SHOTS 真值源 .py")
    p.add_argument("--json", action="store_true", help="JSON 输出（含逐镜解析快照）")
    p.add_argument("--list", action="store_true", help="只打印检查清单")
    a = p.parse_args()
    if a.list:
        for c in SPD.CHECKS:
            print("%-14s [%s] %s <- %s" % (c["id"], c["how"], c["name"], c["gate"]))
        return 0
    shots = _load_shots(a.run)
    bad = audit_all(shots)
    if a.json:
        print(json.dumps({"snapshot": summary_table(shots), "issues": bad},
                         ensure_ascii=False, indent=2))
    else:
        print("=== 镜头合理性门禁（连戏 · %d 项清单，本门禁实现 %d 项）==="
              % (len(SPD.CHECKS), len(SPD.IMPLEMENTED)))
        if bad:
            print("\n未通过（%d 项）：" % len(bad))
            for e in bad:
                print("  - " + e)
        else:
            print("通过：轴线/方向无无故跳变、新场景有建立镜头、相邻景别有变化、同场戏光线一致、"
                  "御剑直立站剑、发剑用剑指/挥剑（无摸剑放气）")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
