# -*- coding: utf-8 -*-
"""场景续接计划：决定 lines_data 每一行（= 每一段）是否勾选「场景续接」。

口径（2026-11-28 定，2026-12-05 用户补全智能判定，节点侧已定型）：
- 勾在**接缝的前一段**：本段勾了 → 保存节点把末尾 1 帧写 `<段号+1>.pt`，下一段读它做第 0 帧硬锚定。
- H3 的 K 帧钉的是**整帧**，所以自动续接要同时满足三道门：同场景 + 人物绑定序列不变
  （没人进/出、Subject 位没换）+ 连续续接未超上限（默认 3 次）；换场景、人物进出、
  正反打换 Subject 位、续接链过长都必须断（2026-11-27 换场景实测带旧房间；2026-12-05
  EP06 人物串位实测）。
- **显式优先**：段数据里写 relay / 场景续接 / 续接 就按它来；没写才走上述自动判定。
- 只服务**多参考 / 影视剧场**链；多场景整类不续接（写端显式 False、读端不接段序号），
  调用方自己决定用不用本模块，本模块不做链路判断。

段数据（shot / 行）认这些键：
- 场景标识：`场景` / `场景图` / `scene` / `scene_key`；没有就取 `images`/`素材` 的**最后一张**
  （我们的约定：人物图在前、场景图在后）。
- 显式开关：`relay` / `场景续接` / `启用场景续接` / `续接` / `scene_relay`。

用法：
    import relay_plan
    flags = relay_plan.plan(keys, explicit=[...], auto=True)
    relay_plan.apply(rows, keys)          # rows 就地补第 4 项
"""

_TRUE_WORDS = {"1", "true", "yes", "y", "on", "开", "开启", "是", "要", "续接", "同场景"}

# 显式开关字段（顺序即优先级）
_FLAG_KEYS = ("场景续接", "启用场景续接", "续接", "scene_relay", "relay")
# 场景标识字段
_SCENE_KEYS = ("场景", "场景图", "scene", "scene_key", "scene_image", "背景")
# 图片列表字段
_IMG_KEYS = ("images", "素材", "图片", "imgs")


def to_bool(v):
    """把各种写法的开关值统一成 bool（1/0、"true"、"是"、True…）。"""
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return v != 0
    if isinstance(v, str):
        return v.strip().lower() in _TRUE_WORDS
    return bool(v)


def explicit_flag(item):
    """读段数据里的显式续接开关。没写返回 None（= 交给自动推断）。"""
    if not isinstance(item, dict):
        return None
    for k in _FLAG_KEYS:
        if k in item and item[k] is not None:
            v = item[k]
            if isinstance(v, str) and not v.strip():
                continue
            return to_bool(v)
    return None


def _images_of(item):
    if isinstance(item, dict):
        for k in _IMG_KEYS:
            v = item.get(k)
            if not v:
                continue
            if isinstance(v, (list, tuple)):
                return [str(x).strip() for x in v if str(x).strip()]
            return [s.strip() for s in str(v).split(",") if s.strip()]
        return []
    if isinstance(item, (list, tuple)):
        return [str(x).strip() for x in item if str(x).strip()]
    if isinstance(item, str):
        return [s.strip() for s in item.split(",") if s.strip()]
    return []


def scene_key(item):
    """取这一段的场景标识。拿不到返回 ""（= 不参与自动续接）。

    - 段数据里有显式场景字段 → 用它（最可靠）；
    - 否则取图片列表**最后一张**（约定：人物图在前、场景图在后）；
    - 图片不足 2 张、或最后一张与第一张相同 → 判不出「哪张是场景」，返回 ""，
      宁可不动（要续就显式写 relay: true），免得把「同一张人物图」当成同场景误续。
    """
    if isinstance(item, dict):
        for k in _SCENE_KEYS:
            v = item.get(k)
            if v:
                return str(v).strip()
    imgs = _images_of(item)
    if len(imgs) < 2 or imgs[-1] == imgs[0]:
        return ""
    return imgs[-1]


def subject_key(item):
    """取本段的人物绑定序列（用于判「人物有没有进出 / Subject 位有没有换人」）。

    约定 images 里人物图在前、场景图在最后；所以去掉最后一张场景图后，
    剩下的**有序**元组就是本段的主体绑定。用有序而非集合：换机位使 A/B 互换
    Subject 位时也必须断续接，否则末帧会把 A 钉到 B 的位上（串位）。
    拿不到人物（单人图 / 纯场景）返回空元组，自动判定跳过人物检查。
    """
    imgs = _images_of(item)
    if len(imgs) < 2:
        return ()
    return tuple(imgs[:-1])


# 自动续接的三道门（2026-12-05 定，2026-12-13 按用户口径收紧，2026-12-20 用户放宽链长）：
#   ① 同场景；② 人物只进不出或只出不进（整批换人才断）；③ 连续续接次数 < RELAY_RUN_LIMIT。
# 全局唯一真源：一条续接链最多 RELAY_RUN_LIMIT 个镜头（最长 4 镜成链、最多 3 次续接）。
# 要调链长只改 RELAY_RUN_LIMIT 一处，所有调用方与门禁从它派生，不写死。
# 显式 relay 永远优先；自动断开的接缝会被调用方打印原因，方便回分镜层改设计。
RELAY_RUN_LIMIT = 4
MAX_RELAY_RUN = RELAY_RUN_LIMIT - 1   # 兼容旧名：连续续接次数上限（开区间）


def _resolve_limit(relay_run_limit, max_run):
    """兼容旧 max_run 参数；新口径一律用 relay_run_limit（连续次数 < RELAY_RUN_LIMIT，即 4 镜成链）。"""
    if max_run is not None:
        return max(2, int(max_run) + 1)
    return max(2, int(relay_run_limit or RELAY_RUN_LIMIT))


def plan_ex(keys, explicit=None, auto=True, subjects=None,
            relay_run_limit=RELAY_RUN_LIMIT, max_run=None):
    """算续接标记并返回原因。返回 (flags, reasons)，长度都等于段数。

    keys: 每段场景标识；subjects: 每段人物绑定序列（subject_key() 的输出，可缺省）。
    explicit: 与 keys 等长，True/False/None；None = 走自动。
    relay_run_limit: 一条续接链的镜头数上限，默认 RELAY_RUN_LIMIT=4 → 最多 4 镜成链、3 次续接。
    reasons 取值：relay / scene_change / subject_change / run_limit / explicit / auto_off / last。
    """
    keys = list(keys or [])
    n = len(keys)
    flags = [False] * n
    reasons = ["last"] * n
    run = 0
    limit = _resolve_limit(relay_run_limit, max_run)
    for i in range(n - 1):
        if explicit and i < len(explicit) and explicit[i] is not None:
            flags[i] = bool(explicit[i])
            reasons[i] = "explicit"
            run = run + 1 if flags[i] else 0
            continue
        if not auto:
            reasons[i] = "auto_off"
            run = 0
            continue
        k1, k2 = keys[i], keys[i + 1]
        if not (k1 and k2 and k1 == k2):
            reasons[i] = "scene_change"
            run = 0
            continue
        s1 = subjects[i] if subjects and i < len(subjects) else None
        s2 = subjects[i + 1] if subjects and i + 1 < len(subjects) else None
        if s1 is not None and s2 is not None:
            _a, _b = set(s1), set(s2)
            if not (_a <= _b or _b <= _a):
                reasons[i] = "subject_change"
                run = 0
                continue
        # 用户口径：连续次数 < limit 才允许；run 是已勾的连续次数，本次是第 run+1 次
        if not (run + 1 < limit):
            reasons[i] = "run_limit"
            run = 0
            continue
        flags[i] = True
        reasons[i] = "relay"
        run += 1
    if n:
        flags[-1] = False
        reasons[-1] = "last"
    return flags, reasons


def plan(keys, explicit=None, auto=True, subjects=None,
         relay_run_limit=RELAY_RUN_LIMIT, max_run=None):
    """算每段是否勾选续接（只取 plan_ex 的 flags，兼容旧调用）。"""
    flags, _ = plan_ex(keys, explicit=explicit, auto=auto, subjects=subjects,
                       relay_run_limit=relay_run_limit, max_run=max_run)
    return flags


def plan_shots(shots, auto=True, relay_run_limit=RELAY_RUN_LIMIT, max_run=None):
    """从段字典列表统一算 (flags, reasons)，短剧 / 剧情 MV / 广告共用同一入口。

    段字典认 `scene`/`场景`（显式场景标识优先）、`images`/`素材`（人物在前、场景在后）、
    以及 `relay`/`场景续接`/`续接` 等显式开关；三道门与链长上限全部由 plan_ex 唯一实现。
    """
    shots = list(shots or [])
    return plan_ex([scene_key(s) for s in shots],
                   explicit=[explicit_flag(s) for s in shots],
                   auto=auto,
                   subjects=[subject_key(s) for s in shots],
                   relay_run_limit=relay_run_limit, max_run=max_run)


def apply(rows, keys, explicit=None, auto=True, subjects=None,
          relay_run_limit=RELAY_RUN_LIMIT, max_run=None):
    """把续接标记补成 rows 的第 4 项（就地改，返回同一个 rows）。

    rows 形如 [[时长, 提示词, "图1,图2"], ...]；补完是 [..., True/False]。
    场景加载器（FxAiScreenManager）读第 4 项；老数据只有 3 项按关闭处理，所以这里恒补齐。
    """
    flags = plan(keys, explicit=explicit, auto=auto, subjects=subjects,
                 relay_run_limit=relay_run_limit, max_run=max_run)
    for r, f in zip(rows, flags):
        while len(r) < 3:
            r.append("")
        if len(r) >= 4:
            r[3] = bool(f)
        else:
            r.append(bool(f))
    return rows
