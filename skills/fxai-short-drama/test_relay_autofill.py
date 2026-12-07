# -*- coding: utf-8 -*-
"""返修链路自动补续接接点：离线单元测试（mock HTTP，不碰服务端）。

覆盖：只在指定场景(不连续)触发；连续/续跑/单镜不触发；幂等（有就跳过）；
force 强制；段号从 0 起、video 指向上一段成片；接口报错明确抛出。
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import drama_pipeline as D

CALLS = []
STATUS = {}          # seg -> meta dict（None = 接点不存在）
RAISE = None


def fake_http(path, payload=None, method="GET"):
    CALLS.append((method, path, payload))
    if RAISE:
        raise RAISE
    if path.startswith("/fxai/scene-relay/status"):
        seg = int(path.split("seg=")[1]) if "seg=" in path else -1
        meta = STATUS.get(seg)
        return {"success": True, "exists": meta is not None, "seg": seg, "relay": meta}
    if path == "/fxai/scene-relay/ensure":
        seg = int(payload["seg"])
        existed = seg in STATUS
        STATUS[seg] = {"seg": seg, "from_seg": seg - 1, "source": payload["video"], "frames": 1}
        action = "rebuilt" if existed else "created"
        return {"success": True, "action": action, "seg": seg, "path": "scene_relay/%d.pt" % seg,
                "relay": STATUS[seg]}
    return {}


def reset():
    global CALLS, STATUS, RAISE
    CALLS, STATUS, RAISE = [], {}, None


def shots(n):
    return [{"duration": 5, "prompt": "镜%d" % (i + 1),
             "images": ["char.png", "scene.png"]} for i in range(n)]


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    assert cond, name


D._relay_http = fake_http

# 1. 指定场景(不连续)：目标段需要续接、接点缺失 → 自动造
reset()
STATUS[1] = {"seg": 1, "from_seg": 0, "source": "001.mp4", "frames": 1}  # 段2已有接点
r = D.ensure_relay_for_rework(shots(9), mode="指定场景(不连续)", seg=5, save_dir="sucai")
check("不连续+缺接点→ensure 被调用", ("POST", "/fxai/scene-relay/ensure", None) in
      [(m, p, None) for m, p, _ in CALLS])
ens = [p for m, path, p in CALLS if path == "/fxai/scene-relay/ensure"]
check("ensure 段号 5（0 起）", ens and ens[0]["seg"] == 5)
check("video 指向上一段成片 004.mp4", ens and ens[0]["video"] == "fxai/video/sucai/004.mp4")
check("返回 action=created", r.get("action") == "created")

# 2. 幂等：接点存在且配对正确 → 只 status，不 ensure
reset()
STATUS[5] = {"seg": 5, "from_seg": 4, "source": "004.mp4", "frames": 1}
r = D.ensure_relay_for_rework(shots(9), mode="指定场景(不连续)", seg=5, save_dir="sucai")
check("有接点→跳过（action=skipped）", r.get("action") == "skipped")
check("有接点→未调 ensure", not any(p == "/fxai/scene-relay/ensure" for _, p, _ in CALLS))

# 3. force：接点存在也强制重建
reset()
STATUS[5] = {"seg": 5, "from_seg": 4, "source": "004.mp4", "frames": 1}
r = D.ensure_relay_for_rework(shots(9), mode="指定场景(不连续)", seg=5, save_dir="sucai", force=True)
check("force→重建（action=rebuilt）", r.get("action") == "rebuilt")
check("force→payload.force=True",
      any(p and p.get("force") is True for m, path, p in CALLS if path == "/fxai/scene-relay/ensure"))

# 4. 连续区间 / 续跑 / 单镜：一律不触发
for mode in ("连续区间", "续跑", "单镜头", "整片"):
    reset()
    r = D.ensure_relay_for_rework(shots(9), mode=mode, seg=5, save_dir="sucai")
    check("%s→不调任何接口" % mode, not CALLS)
    check("%s→action=not_applicable" % mode, r.get("action") == "not_applicable")

# 5. 段 0（第一段）没有上一段，不造接点
reset()
r = D.ensure_relay_for_rework(shots(9), mode="指定场景(不连续)", seg=0, save_dir="sucai")
check("段0→不造接点", r.get("action") == "no_prev")
check("段0→未调 ensure", not any(p == "/fxai/scene-relay/ensure" for _, p, _ in CALLS))

# 6. 接口报错明确抛出
reset()
RAISE = RuntimeError("server down")
try:
    D.ensure_relay_for_rework(shots(9), mode="指定场景(不连续)", seg=5)
    check("接口报错→抛出", False)
except RuntimeError as e:
    check("接口报错→抛出", "server down" in str(e))

print("\nALL PASS")
