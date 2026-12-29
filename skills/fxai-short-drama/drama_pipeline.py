# -*- coding: utf-8 -*-
"""\nfxai-short-drama 短剧自动化管线（唯一真相源）\n\n把「一集短剧的分镜+对白」变成「批量生成的多镜头视频并合并成片」。\n视频工作流复用共享 fxai-workflow/shortdrama-minimax-filmdrama-api.json（Ref2VA 多参考 + For 循环批量 + 视频合并；与 fxai-singing-mv 同一套 fxai_ 占位符工作流，统一放在 skills/fxai-workflow/ 公共目录）。\n\n规则：\n- 不写死任何本机绝对路径（如 <某ComfyUI本机路径>、<某数据目录>）。机器相关路径放 config.local.json；不再自带 config.local.json。\n- 地址/模板只认全局配置 comfy_url，不读环境变量（临时换服务器走 comfy_client 的 url 参数）。\n\n节点配置：\n- 993 FxAiGeneratorController.结束索引 必须 = -1（生成全部分段；模板默认 0 会截断）\n- 1155 FxAiMiniMaxImageToVideoV2.音频模式：宠物/卡通项目用 '系统生成'（无引用音频）\n\n产物查询：fxai-toolkit 节点不写 /history，用 POST /fxai/tasks/result 按 prompt_id 查。\n\n生成速度（16G 显存）：\n- 单卡 RTX 5060 Ti（16G）≈ 1 秒视频 / 1 分钟生成。即总时长 N 秒 ≈ 预计 N 分钟。\n  见 estimate_minutes() 与 GEN_SPEED_NOTE。\n"""

# >>> 交付码率统一出口（fxai-standard/scripts/load_std_spec.py 12）>>>
import os as _os
import sys as _sys
_VC_ROOT = _os.path.normpath(_os.path.join(
    _os.path.dirname(_os.path.abspath(__file__)), '../fxai-common'))
if _VC_ROOT not in _sys.path:
    _sys.path.insert(0, _VC_ROOT)
import video_encode as _venc
import relay_plan as _relay      # 场景续接自动判定（fxai-common）
import rework as _rework         # 指定场景序号校验 / 三种跑法判定（fxai-common）

# 单镜时长上下限真源在 scene_segment_design（独立门禁环节），此处只导入、不写死。
_SD = _os.path.dirname(_os.path.abspath(__file__))
if _SD not in _sys.path:
    _sys.path.insert(0, _SD)
import scene_segment_design as _seg
import subtitle_style as _sub_style   # ASS 字号/样式唯一真相源（横屏按宽区间 32/36、竖屏按宽区间 32/40）
# <<< 交付码率统一出口 <<<
import json
import os
import re
import shutil
import sys
import time
import subprocess
import datetime
import urllib.request
import urllib.error

# 共享 ComfyUI 客户端（与 fxai-* 技能同级的公共目录 fxai-workflow/），用于 HTTP 上传/下载
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "fxai-workflow"))
import comfy_client as C

# H3 六段式格式门禁（与 fxai-h3-video-prompt 共用，唯一事实源，见 h3_format_gate.py）
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "fxai-h3-video-prompt"))
# 禁字幕标准句唯一事实源在 h3_format_gate._SUB_CLAUSE，此处只引用、不另抄字面量
from h3_format_gate import _SUB_CLAUSE as SUMMARY_NO_SUBTITLE_LINE

SKILL_DIR = os.path.dirname(os.path.abspath(__file__))


# ------------------------- 机器相关配置（不写死绝对路径） -------------------------
def _load_config():
    """读全局配置 ~/.workbuddy/fxai_global.json（与公共层 comfy_client 同一份）。

    配置只走全局 fxai_global.json，技能包不带 config.local.json。
    FXAI_GLOBAL_CONFIG 只用来改「这份全局配置本身的路径」，不是地址开关。
    """

    p = os.environ.get(
        "FXAI_GLOBAL_CONFIG",
        os.path.join(os.path.expanduser("~"), ".workbuddy", "fxai_global.json"))
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f) or {}
    except Exception:
        return {}


_CFG = _load_config()

# ComfyUI 地址：只认全局配置 comfy_url，没有才回落到本机 8188（不读环境变量）
C.prefer_local(quiet=True)                     # 本机在跑就用本机（与 fxai-workflow 同一策略）
COMFY = C.comfy_url()                          # 规范化：去尾斜杠/反斜杠；不传覆盖 = 用上面选定的地址


def _load_watcher():
    """载入全局广播监听技能（fxai-comfyui-watcher）；没有就返回 None（自动回落轮询）。"""
    import importlib.util
    path = os.path.join(os.path.dirname(SKILL_DIR), "fxai-comfyui-watcher",
                        "scripts", "comfy_watch.py")
    if not os.path.exists(path):
        return None
    try:
        spec = importlib.util.spec_from_file_location("fxai_comfy_watch", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    except Exception:
        return None

# 工作流模板：默认用共享 fxai-workflow（统一 fxai_ 前缀）
DEFAULT_WORKFLOW = (
    _CFG.get("workflow")
    or os.path.join(SKILL_DIR, "..", "fxai-workflow", "shortdrama-minimax-filmdrama-api.json")
)

# 服务器模式：资源全部在 ComfyUI 服务端 fxai/image/ 下，按相对路径引用，不经本机根目录。

# 生成速度（16G 显存）
GEN_SPEED_NOTE = (
    "16G 显存显卡：约 1 秒视频 / 1 分钟生成。"
    "总时长 N 秒 ≈ 预计 N 分钟；提交后按此估算等待，超时默认 90 分钟。"
)


def estimate_minutes(total_seconds):
    """按 16G 显存经验估生成耗时（分钟）。返回 int。"""
    return int(round(total_seconds))


# 单集时长下限 60 秒（平台最低要求）
MIN_EPISODE_SECONDS = 60
MAX_EPISODE_SECONDS = 180


def episode_seconds(shots):
    """返回本集已规划总时长（秒）= 各镜头 duration 之和。"""
    return sum(float(s.get("duration", 0)) for s in shots)


# ------------------------- 段内多镜：碎镜合并硬门禁 -------------------------
# 2026-12-01 用户定：相邻两镜合计 ≤10s，且同场景 → 必须合并成一个生成段、用段内切镜
# （`[Shot 2] At MM:SS.mmm, the camera cuts to …`）完成，整段连续切镜，拆成两个 3s/4s 的碎镜即拦。
# 规则原文见 fxai-h3-video-prompt/load_h3_spec.py 03 §5.7.1。
SEGMENT_MAX_SECONDS = 10           # H3 单段上限
FRAGMENT_SECONDS = 4               # ≤4s 视为碎镜（单独成段一律算违规）


def _shot_scene_key(s):
    """取该镜的场景标识：优先 scene 字段，其次 images 最后一张（人物在前、场景在后）。"""
    if not isinstance(s, dict):
        return ""
    for k in ("scene", "场景图", "场景"):
        v = s.get(k)
        if v:
            return str(v).strip()
    imgs = s.get("images") or []
    if isinstance(imgs, str):
        imgs = [x.strip() for x in imgs.split(",") if x.strip()]
    if len(imgs) >= 2:
        return str(imgs[-1]).strip()
    return ""


def audit_segment_merge(shots, max_seconds=SEGMENT_MAX_SECONDS, fragment=FRAGMENT_SECONDS):
    """校验「碎镜必须合并 + 单段不超上限」：返回违规说明列表（空 = 通过）。

    三条判据（任一命中即违规）：
      ① 单镜时长 > max_seconds（默认 10s，H3 单段硬上限）——超长段会 CUDA OOM / VRAM grow failed，
         必须拆成多个 ≤max_seconds 的段（台词按语义分配、时码段内重映射，不删一字）；
      ② 单镜时长 ≤ fragment（4s）——3s/4s 的碎镜不允许单独成段；
      ③ 相邻两镜**同场景**且时长合计 ≤ max_seconds（10s）——本可以合并成一段段内切镜。
    换场景 / 换人物组合不判违规（那是两场戏，本来就该分两段）。
    max_seconds 可在调用处覆盖（改默认值），本仓库默认 10s。
    """
    bad = []
    n = len(shots)
    for i, s in enumerate(shots):
        d = float(s.get("duration") or 0)
        if d > max_seconds:
            bad.append(
                "第%d镜时长 %ds，超过单段上限 %ds（H3 硬上限，超时会 CUDA OOM）——"
                "必须拆成多个 ≤%ds 的段（台词按语义分配、时码段内重映射，不删一字）"
                % (i + 1, d, max_seconds, max_seconds))
        if d <= fragment:
            # 🔴 2026-12-13 收紧语义：碎镜必须合并的前提是「有相邻同场景镜可并」。
            # 孤立短镜（前后都换场景/独立开场画面镜）无法与别人合并，不属于该拦的情况——
            # 例：EP13 镜1 控制台 3s 画面镜，下一镜换宴会厅场景，强行拦会误报。
            _k = _shot_scene_key(s)
            _mergeable = False
            for _nb in (shots[i - 1] if i > 0 else None, shots[i + 1] if i < n - 1 else None):
                if _nb is None:
                    continue
                _kn = _shot_scene_key(_nb)
                if _k and _kn and _k == _kn and d + float(_nb.get("duration") or 0) <= max_seconds:
                    _mergeable = True
                    break
            if _mergeable:
                bad.append(
                    "第%d镜只有 %ds（≤%ds 碎镜）——必须与相邻同场景镜合并成一个生成段，"
                    "段内用 `[Shot 2] At MM:SS.mmm, the camera cuts to …` 切镜"
                    % (i + 1, d, fragment))
    for i in range(n - 1):
        a, b = shots[i], shots[i + 1]
        da, db = float(a.get("duration") or 0), float(b.get("duration") or 0)
        if da + db > max_seconds:
            continue
        ka, kb = _shot_scene_key(a), _shot_scene_key(b)
        if not ka or ka != kb:
            continue          # 换场景，本来就该分两段
        bad.append(
            "第%d、%d镜同场景（%s）且合计 %ds ≤%ds——必须合并成一个生成段、段内切镜，"
            "整段连续切镜，拆成两个 %ds/%ds 的碎镜即拦（规则见 load_h3_spec.py 03 §5.7.1）"
            % (i + 1, i + 2, ka.split("/")[-1], da + db, max_seconds, da, db))
    return bad


def check_segment_merge(shots, max_seconds=SEGMENT_MAX_SECONDS, fragment=FRAGMENT_SECONDS):
    """audit_segment_merge 的抛错版：不通过直接 raise，校验通过才提交渲染。"""
    bad = audit_segment_merge(shots, max_seconds=max_seconds, fragment=fragment)
    if bad:
        raise ValueError(
            "碎镜合并门禁不通过（%d 项）——相邻同场景镜合计 ≤%ds 必须合并成一段段内切镜：\n  - %s"
            % (len(bad), max_seconds, "\n  - ".join(bad)))
    return True


def audit_shot_numbering(shots):
    """校验镜头序号：no 字段须为整数、从 1 起、连续、无重复无缺号。返回违规说明列表。"""
    bad = []
    nums = []
    for i, s in enumerate(shots):
        raw = s.get("no")
        if not isinstance(raw, int) or isinstance(raw, bool):
            bad.append("第%d 个镜头缺 no 或 no 不是整数：%r" % (i + 1, raw))
            nums.append(None)
        else:
            nums.append(raw)
    valid = [n for n in nums if n is not None]
    if len(valid) != len(set(valid)):
        dup = sorted({n for n in valid if valid.count(n) > 1})
        bad.append("镜号重复：%s" % dup)
    known = [n for n in nums if n is not None]
    if known:
        expected = list(range(1, len(known) + 1))
        if sorted(known) != expected:
            missing = sorted(set(expected) - set(known))
            extra = sorted(set(known) - set(expected))
            bad.append("镜号必须从 1 连续到 %d：实际 %s（缺号 %s，越界 %s）"
                       % (len(known), known, missing or "无", extra or "无"))
        for i, n in enumerate(known):
            if n != i + 1:
                bad.append("第%d 个镜头的 no=%d，应为 %d（镜号须按出现顺序连续）" % (i + 1, n, i + 1))
                break
    return bad


def audit_segment_files(save_dir, expected_count):
    """校验待合并分镜片段的连续性：sucai 目录须恰好有 000..expected_count-1 纯数字片段。

    merger 取「前 N 个数字命名文件」，缺号时会自动用后面的残留补位 -> 整段错位。
    所以合并前必须确认 000..N-1 无缺号、且没有多余数字段插在前面。
    返回违规说明列表（空 = 可以安全合并）。
    """
    import glob as _glob
    bad = []
    if not os.path.isdir(save_dir):
        return ["片段目录不存在：%s" % save_dir]
    names = [os.path.basename(p) for p in _glob.glob(os.path.join(save_dir, "*.mp4"))]
    digits = sorted({int(os.path.splitext(f)[0]) for f in names
                     if re.fullmatch(r"\d+", os.path.splitext(f)[0])})
    # merger 取前 N 个数字文件（files[:max_count]），故只需 000..N-1 齐全；
    # 尾部残留（N 及之后）不会被合并，忽略。
    missing = [n for n in range(expected_count) if n not in digits]
    if missing:
        bad.append("分镜片段缺号（合并会取后续残留补位 -> 整段错位）：缺 %s，须补齐 000..%03d 共 %d 镜"
                   % (["%03d" % n for n in missing], expected_count - 1, expected_count))
    return bad


def check_segment_files(save_dir, expected_count):
    """audit_segment_files 的抛错版：合并前调用，片段不连续直接 raise。"""
    bad = audit_segment_files(save_dir, expected_count)
    if bad:
        raise ValueError("分镜片段连续性校验不通过（校验通过才合并）：\n  - " + "\n  - ".join(bad))
    return True


def check_shot_numbering(shots):
    """audit_shot_numbering 的抛错版：不通过直接 raise，校验通过才提交渲染。"""
    bad = audit_shot_numbering(shots)
    if bad:
        raise ValueError(
            "镜号连续性门禁不通过（%d 项）：\n  - %s\n"
            "镜号 no 必须从 1 起、按出现顺序连续、无重复无缺号；合并/删镜后请重排。"
            % (len(bad), "\n  - ".join(bad)))
    return True


def check_episode_duration(shots, min_seconds=MIN_EPISODE_SECONDS, max_seconds=MAX_EPISODE_SECONDS):
    """规划阶段校验单集总时长上下限，不达标直接抛错——必须在 build_workflow 之前调用。

    返回本集总时长（秒）。对应上下限传 None 关闭该项校验。
    """
    total = episode_seconds(shots)
    if min_seconds is not None and total < min_seconds:
        gap = min_seconds - total
        need_more = -(-gap // 10)   # 每镜 ≤10s，向上取整得出还差几镜
        raise ValueError(
            "单集时长 %ds < 下限 %ds，禁用提交渲染（成片后才发现要重跑整集）"  # std:allow
            "：还差 %d 秒 —— 按台词需用秒数补 %d 镜（镜长随台词定，单镜头上限 10 秒）；"
            "台词原文保留，时间轴按 speech_seconds() 逐句累加。" % (total, min_seconds, gap, need_more))
    if max_seconds is not None and total > max_seconds:
        raise ValueError(
            "单集时长 %ds > 上限 %ds，禁用提交渲染"  # std:allow
            "：按事件边界动态拆成两集，后续集数整体顺延（N→N+1）；"
            "不压缩台词、不硬塞，不为拆集改变既有因果链。见 04 册「动态拆集」。" % (total, max_seconds))
    return total


def model_actual_seconds(req_sec, engine=None):
    """请求时长 → 所选视频模型**实际生成**时长（前期规划/上限校验用，唯一出口）。

    规则（2026-12-22 用户定）：前期算镜头时长时，先按「对白秒+串行动作拍秒」算出请求时长
    （并行镜只有对白秒），再按所选模型把它换算成实际生成时长——单镜上限必须用这个**实际值**卡，不能用请求值，
    否则「请求 9.9s 看似 <10s、实际 H3 对齐后 10.13s 超 10s」这类漏检。

    按 engine 判断，复用公共封装，不重写各模型的帧网格算法：
    - MiniMax H3：复用 `fxai-audio-video.audio_video.h3_actual_seconds`（四舍五入就近选档 17k+5 @24fps，装不下台词窗时升一档）。
    - 其它/未声明 engine：原样返回（不改其它产线行为）。

    engine 从项目「全局配置快照.json」的 video_engine 读（需求阶段落盘，唯一真相源）。
    """
    try:
        d = float(req_sec)
    except (TypeError, ValueError):
        return req_sec
    eng = str(engine or "")
    if not eng or "h3" not in eng.lower():
        return d
    av_root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "fxai-audio-video")
    if av_root not in sys.path:
        sys.path.insert(0, av_root)
    import audio_video as _av
    return _av.h3_actual_seconds(d)


def check_shot_durations(shots, min_seconds=None, max_seconds=None, engine=None):
    """规划阶段校验每个分镜时长上下限，越界直接抛错——提交前与 check_episode_duration 一起跑。

    min_seconds / max_seconds 默认取 scene_segment_design 的真源常量（3s / 10s），
    传 None 关该项；返回通过的分镜数。下限所有分镜都不允许破，不留例外。

    engine（可选）：传了则用「模型实际生成时长」（model_actual_seconds）卡上限，
    而非请求时长——H3 的 17k+5 就近选档可能把请求 9.9s 定到 10.13s 超限。
    不传则维持原行为（对其它产线零影响）。
    """
    lo = _seg.SHOT_MIN_SECONDS if min_seconds is None else min_seconds
    hi = _seg.SHOT_MAX_SECONDS if max_seconds is None else max_seconds
    bad = []
    for i, s in enumerate(shots or []):
        try:
            d = float(s.get("duration"))
        except (TypeError, ValueError):
            bad.append("第%d镜 duration 缺失或非数值" % (i + 1))
            continue
        actual = model_actual_seconds(d, engine) if engine else d
        if lo is not None and d < lo:
            bad.append("第%d镜 %.1fs < 单镜下限 %ss" % (i + 1, d, lo))
        if hi is not None and actual > hi:
            if engine and abs(actual - d) > 1e-6:
                bad.append("第%d镜 请求%.2fs 按%s实际对齐后 %.3fs > 单镜上限 %ss（须减动作拍）"
                           % (i + 1, d, engine, actual, hi))
            else:
                bad.append("第%d镜 %.1fs > 单镜上限 %ss" % (i + 1, d, hi))
    if bad:
        raise ValueError("单镜时长越界（%s~%ss），禁用提交渲染：\n  - %s" % (
            lo, hi, "\n  - ".join(bad)))
    return len(shots or [])


# ------------------------- 台词语速（排时间轴用）-------------------------
SPEECH_CHARS_PER_SECOND = 3.8
SPEECH_BREATH_SECONDS = 0.2        # 每两句之间的气口
# 时长精算范式（2026-12-22 用户定，2026-12-23 补并行/串行口径）：
#   action_timing="concurrent"（边说边做、动作为辅助）→ 时长 = 对白秒，不叠加动作拍；
#   action_timing="sequential"（说完再做 / 做完再说，缺省兼容存量）→ 时长 = 对白秒 + 串行动作拍秒。
# 动作拍按量级分四级；这是结构性分级（动作量级与时序），不是"遇到一个词加一个词"的黑名单。
ACTION_BEAT_SECONDS = {
    "micro": 0.8,      # 视线/侧头/喘气等微动作
    "limb": 1.2,       # 单肢动作：按柄/握剑/蓄力/归鞘/拾剑
    "whole": 1.8,      # 全身位移：蹬离/腾空/挥剑/劈剑/对冲/落地/后撤
    "setpiece": 2.5,   # 大招与特效对撞：剑气对冲/命中爆点/冲击波
}
PUNCT_RE = re.compile(r"[\s，。！？、；：…—·\"'“”()（）,.!?;:]")

# 时间轴行两种口径（切点制为准，旧区间制兼容读取）
#   切点制：`At 00:03.500, ……`  —— 只给起点，终点 = 下一条起点（末条 = 镜时长）；[Shot 1] 首句不写时刻
#   旧制：  `0.00 秒到 3.50 秒，……` —— 自带终点，仅为老分镜可读，新分镜一律用 At
_AT_LINE_RE = re.compile(r"^At\s+(\d{1,3}):(\d{1,2}(?:\.\d{1,3})?)\s*[,，]\s*")
_LEGACY_LINE_RE = re.compile(r"^(\d+\.\d+)\s*秒到\s*(\d+\.\d+)\s*秒\s*[，,]\s*")


def speech_seconds(text, rate=None):
    """一句台词说完需要几秒（不含气口）。rate=None 用 SPEECH_CHARS_PER_SECOND。"""
    rate = SPEECH_CHARS_PER_SECOND if rate is None else rate
    if rate <= 0:
        return 0.0
    return len(PUNCT_RE.sub("", text or "")) / rate


def _shot_rate(shot, rate=None):
    """单镜语速：镜级 rate / "语速" 动态覆写；未声明用全局标准值。"""
    v = None
    if isinstance(shot, dict):
        v = shot.get("rate")
        if v is None:
            v = shot.get("语速")
    if v is None:
        v = rate
    return SPEECH_CHARS_PER_SECOND if v is None else float(v)


def fmt_at(seconds):
    """秒 → 切点写法 `At 00:03.500,`（MM:SS.mmm）。"""
    total_ms = int(round(float(seconds) * 1000))
    m, rem = divmod(total_ms, 60000)
    s_, ms = divmod(rem, 1000)
    return "At %02d:%02d.%03d," % (m, s_, ms)


def timeline_marks(prompt, duration=None):
    """抽出一条提示词里的时间轴标记 → [(start, end, line), ...]。

    切点制（`At MM:SS.mmm,`）只给起点，终点由**下一条起点**补，末条补到镜时长；
    区间制（`X.XX 秒到 Y.YY 秒，`）自带终点。两种可混排（按出现顺序）。

    🔴 `[Shot 1]` 首个事件**不写时刻**，所以「详细描述里第一个时间轴标记之前的
    正文」会作为 **0 起点那一条**补进来（含首句台词）——否则首句没有窗口可校验。
    末条且 duration 缺失时 end=None，调用方跳过该条的时长校验。
    """
    lines = str(prompt or "").splitlines()
    # head 只收「详细描述」标题之后的正文；没有该标题就收全文
    start_at = 0
    for k, ln in enumerate(lines):
        if ln.strip() in ("详细描述", "detailed_description:") or ln.strip().startswith("详细描述"):
            start_at = k + 1
            break
    marks, head = [], []
    for ln in (x.strip() for x in lines[start_at:]):
        if not ln:
            continue
        ma = _AT_LINE_RE.match(ln)
        if ma:
            marks.append([int(ma.group(1)) * 60 + float(ma.group(2)), None, ln])
            continue
        ml = _LEGACY_LINE_RE.match(ln)
        if ml:
            marks.append([float(ml.group(1)), float(ml.group(2)), ln])
            continue
        if not marks:
            head.append(ln)
    # 首个事件不写时刻：把标题下正文补成 0 起点那一条
    if head:
        first = marks[0][0] if marks else (float(duration) if duration is not None else None)
        if first is None or first > 0:
            marks.insert(0, [0.0, first, "\n".join(head)])
    for k, mk in enumerate(marks):
        if mk[1] is not None:
            continue
        if k + 1 < len(marks):
            mk[1] = marks[k + 1][0]
        elif duration is not None:
            mk[1] = float(duration)
    return [tuple(x) for x in marks]


def audit_shot_speech(shots, rate=None, breath=None):
    """两件事：①每句台词在自己那段时间窗里装不装得下（字数/语速 + 气口）；
    ②切点是否递增、是否落在镜时长内。

    时间轴按切点制读（`At 00:03.500, ……`）；老分镜的 `X.XX 秒到 Y.YY 秒，` 仍可读（终点自带）。
    返回问题条目列表，空列表 = 通过。
    """
    breath = SPEECH_BREATH_SECONDS if breath is None else breath
    bad = []
    for i, s in enumerate(shots, 1):
        rate = _shot_rate(s, rate)
        if rate <= 0:
            continue
        try:
            dur = float(s.get("duration")) if s.get("duration") is not None else None
        except (TypeError, ValueError):
            dur = None
        segs = timeline_marks(s.get("prompt", ""), dur)
        # ③ 切点递增 + 落在镜时长内
        for k, (st, en, line) in enumerate(segs):
            if k and st <= segs[k - 1][0]:
                bad.append("镜%d 时间轴切点没有递增（%.2fs 之后又出现 %.2fs）：%s"
                           % (i, segs[k - 1][0], st, line[:34]))
            if dur is not None and st >= dur:
                # 末事件切点恰好等于镜时长合法（演到片尾的动作/收束），中间切点必须 < dur。
                is_last = (k == len(segs) - 1)
                if not (is_last and abs(st - dur) < 0.011):
                    bad.append("镜%d 时间轴切点 %.2fs 超出本镜时长 %.2fs：%s" % (i, st, dur, line[:34]))
        for k, (st, en, line) in enumerate(segs):
            txt = re.search(r"<d>\s*\[Chinese\]\s*(.*?)\s*</d>", line)
            if txt:
                if en is None:
                    continue          # 末条缺镜时长，无法判，不误拦
                need = speech_seconds(txt.group(1), rate) + breath
                # H3 按 17k+5 帧网格四舍五入就近对齐，可能比请求秒短不到半帧（≈0.021s），
                # 属于帧网格量化误差，不按「装不下」误拦。
                if need > en - st + 0.5 / 24.0 + 1e-6:
                    bad.append("镜%d [%.2f-%.2f]s 给了 %.1fs 只装得下 %.1fs（%d 字 ÷ %.1f 字每秒 + 气口 %.1fs）：%s"
                               % (i, st, en, en - st, need,
                                  len(PUNCT_RE.sub("", txt.group(1))), rate, breath, txt.group(1)[:24]))
                continue
    return bad


def shot_formula_duration(shot, rate=None, breath=None):
    """按精算范式算本镜时长——逐句对白秒 + 串行动作拍秒，不取整。

    判据（2026-12-22 用户定；2026-12-23 补并行/串行口径）：
    - `action_timing="concurrent"`（边说边做 / 动作为辅助，解说口播讲解类）：
      时长 = Σ对白秒；与说话同时发生的动作拍**不额外计入**，否则台词说完后模型会自己
      补话。说话窗内的动作由文本时间轴同步演示，动作拍仍照常写进提示词。
    - `action_timing="sequential"`（说完再做 / 做完再说，缺省兼容存量）：
      时长 = Σ对白秒 + Σ串行动作拍秒（查 ACTION_BEAT_SECONDS，四级结构化量级，非文本词表）。
    - 逐拍混排：`beats` 项可为 `{"level": "micro|limb|whole|setpiece",
      "timing": "concurrent|sequential"}`；拍级 timing 覆盖镜级 action_timing。
    - 无 `beats` 的存量镜：回退旧口径（末事件切点 + 末句台词秒），不影响其他产线。
    - 返回 None 表示本镜无对白无动作拍可算，保持作者编排。
    """
    import math
    rate = _shot_rate(shot, rate)
    breath = SPEECH_BREATH_SECONDS if breath is None else breath
    beats = shot.get("beats")
    if beats:
        timing = str(shot.get("action_timing") or "sequential").strip().lower()
        if timing not in ("concurrent", "sequential"):
            raise ValueError("action_timing 只能是 concurrent / sequential，收到 %r" % timing)
        total = 0.0
        # 对白：正文里所有 <d> 台词逐句累加（字数/语速 + 气口）
        for m in re.finditer(r"<d>\s*\[Chinese\]\s*(.*?)\s*</d>", shot.get("prompt", ""), re.S):
            total += speech_seconds(m.group(1), rate) + breath
        # 过程叙事：只累加与说话串行的动作拍（结构化分级，非文本猜词）
        for b in beats:
            if isinstance(b, dict):
                bt = str(b.get("timing") or timing).strip().lower()
                if bt not in ("concurrent", "sequential"):
                    raise ValueError("动作拍 timing 只能是 concurrent / sequential，收到 %r" % bt)
                if bt == "sequential":
                    total += ACTION_BEAT_SECONDS.get(b.get("level") or b.get("kind"), 0.0)
            elif timing == "sequential":
                total += ACTION_BEAT_SECONDS.get(b, 0.0)
        return math.ceil(total * 100) / 100.0
    # ---- 无 beats：旧口径兼容，不影响未声明的其他产线 ----
    dur = float(shot.get("duration") or 0)
    segs = timeline_marks(shot.get("prompt", ""), dur)
    if not segs:
        return None
    st, _en, line = segs[-1]
    m = re.search(r"<d>\s*\[Chinese\]\s*(.*?)\s*</d>", line)
    need = speech_seconds(m.group(1), rate) + breath if m else 0.0
    return math.ceil((st + need) * 100) / 100.0


def audit_shot_duration_precision(shots, rate=None, breath=None, engine=None):
    """时长精度门禁：每镜 duration 须等于「台词+动作公式值经所选模型对齐后的值」。

    规则（2026-12-22 用户定，2026-12-23 补并行/串行）：对白秒+串行动作拍秒算出请求时长（内部推导），真值源 duration
    写的是**按模型对齐后的最终值**——H3 复用 model_actual_seconds（17k+5 就近选档，装不下台词窗时升一档）。
    传 engine 时核对对齐值；不传则核对裸公式值（其它产线/老项目零影响）。
    差超过 0.01s 即拦——堵「照搬剧本整数时码、不按台词公式算时长」的粗放写法。
    无时间轴可算的镜（静场）跳过，不误伤。
    """
    bad = []
    for i, s in enumerate(shots, 1):
        f = shot_formula_duration(s, _shot_rate(s, rate), breath)
        if f is None:
            continue
        try:
            d = float(s.get("duration"))
        except (TypeError, ValueError):
            continue
        target = model_actual_seconds(f, engine) if engine else f
        if abs(d - target) > 0.01:
            if engine and abs(target - f) > 1e-6:
                bad.append("镜%d 时长 %.2fs 不对：对白+动作公式值 %.2fs 按%s对齐后应为 %.2fs"
                           "（以模型最终对齐值为准）" % (i, d, f, engine, target))
            else:
                bad.append("镜%d 时长 %.2fs 不是按台词+动作公式算出的 %.2fs——"
                           "实际算出来是多少就是多少，禁止向上取整或照搬剧本整数时码"
                           % (i, d, f))
    return bad


# ------------------------- 字幕策略 -------------------------
# 所有负向内容（禁字幕 / 乱码字 / 宠物版禁人类）一律并进摘要末句（指令区）。

# ---------- 摘要段末尾禁字幕句（唯一抑制点，含对白字幕 + 乱码字） ----------
# SUMMARY_NO_SUBTITLE_LINE 从 h3_format_gate._SUB_CLAUSE 导入（见文件顶部），此处不再定义。
# 范围严格止于「字幕 + 乱码字形」，不扩写成「任何文字」——招牌/店招/纸张文字是剧情道具。
# 旧版句子（遇到就地升级，老提示词/老导出件也能补全）：按长度先长后短替换。
_OLD_SUBTITLE_SENTS = (
    "此场景不要生成字幕和字幕条，"
    "不要生成乱码文字和扭曲不清的字形。",  # std:allow
    "此场景不需要叠加和生成字幕、字幕条，"
    "不要出现乱码文字或扭曲不清的字形。",  # std:allow
    # 2026-12-06 前：三个对象全列 + 「生成和叠加」
    "此场景不需要生成和叠加字幕、字幕条和对白字幕，"
    "不要出现乱码文字或扭曲不清的字形。",  # std:allow
    # 2026-12-06 口语化：旧句「生成与叠加」→ 新句「生成和叠加」
    "此场景不需要生成与叠加字幕、字幕条和对白字幕，"
    "不要出现乱码文字或扭曲不清的字形。",  # std:allow
    # 2026-12-04 一次扩写版：「字幕条」重复两次，已并入上面的合并句
    "此场景不需要生成字幕和字幕条，画面上不要出现叠加的字幕条、对白字幕，"  # std:allow
    "也不要出现乱码文字或扭曲不清的字形。",  # std:allow
    # 2026-11-30 初版短句
    "此场景不需要生成字幕和字幕条。",
)
_SUMMARY_NO_SUBTITLE_RE = re.compile(
    "此场景禁止叠加|此场景不需要生成|此场景不需要叠加|此画面不需要生成|不要生成字幕|不要出现字幕|不要添加字幕|不生成字幕")  # std:allow
_SUMMARY_HEAD_RE = re.compile(r"^[ \t]*(?:摘要|summary)[ \t]*[:：]?[ \t]*$", re.M)

# ---------- 全动物阵容（宠物/卡通版）：同样并进摘要末句 ----------
# 用在 no_humans=True（宠物/动物版短剧）：把真人/人群排除在动物短剧画面之外。
SUMMARY_NO_HUMANS_LINE = (
    "本片角色全部是拟人化动物，画面里只有拟人化动物角色，"
    "不要出现人类、真人、人物剪影或人群。"  # std:allow
)  # std:allow


def ensure_summary_tail(prompt, sentence):
    """把一句约束接在「摘要」段正文末尾（幂等）。不另起段、不加任何段标题。"""
    if not prompt or not sentence or sentence in prompt:
        return prompt
    m = _SUMMARY_HEAD_RE.search(prompt)
    if not m:
        return prompt
    tail = prompt[m.end():]
    nxt = _SEC_HEAD_RE.search(tail)
    body = tail[:nxt.start()] if nxt else tail
    rest = tail[nxt.start():] if nxt else ""
    lead = re.match(r"[ \t]*\r?\n", body)
    lead = lead.group(0) if lead else "\n"
    core = body.strip()
    if not core:
        return prompt
    return prompt[:m.end()] + lead + core + sentence + "\n" + rest


def ensure_summary_no_subtitle(prompt):
    """把禁字幕句追加/升级到「摘要」段末尾（幂等）。"""
    if not prompt:
        return prompt
    # 已是最新合并句：原样返回
    if SUMMARY_NO_SUBTITLE_LINE in prompt:
        return prompt
    # 旧版句子：就地升级为合并句（老提示词/老导出件也能补全；先长后短，防半截残留）
    for _old in _OLD_SUBTITLE_SENTS:
        if _old in prompt:
            return prompt.replace(_old, SUMMARY_NO_SUBTITLE_LINE)
    # 摘要里已有别的禁字幕表述（手写）：不重复注入
    if _SUMMARY_NO_SUBTITLE_RE.search(prompt):
        return prompt
    return ensure_summary_tail(prompt, SUMMARY_NO_SUBTITLE_LINE)


_AUDIO_BIND_RE = re.compile(r"^<Audio\s+\d+>\s*是\s*<Subject\s+\d+>.*参考音色", re.M)
_AUDIO_USE_RE = re.compile(r"^<Audio\s+\d+>:\s*(fully_copy|reference|partially_copy|weak_reference)\b", re.M)
_TASK_TAG_RE = re.compile(r"^\[([^\]]*)\]")


def ensure_summary_audio_reference(prompt):
    """有音色参考时，把摘要任务标签补成 `[reference generation + audio reference/reuse]`（幂等）。

    判定：主体定义有 `<Audio N> 是 <Subject …> 参考音色` 行 = 有音色参考；
    用途取延续分析的 `<Audio N>: <kind> - …`（默认 reference）；
    fully_copy → audio reuse，其余 → audio reference。
    已是正确标签则原样返回；裸 `[reference generation]` 补上；用途写反则纠正；
    没有音色参考的提示词不改动。
    """
    if not prompt:
        return prompt
    if not _AUDIO_BIND_RE.search(prompt):
        return prompt
    use = _AUDIO_USE_RE.search(prompt)
    kind = use.group(1) if use else "reference"
    need = "audio reuse" if kind == "fully_copy" else "audio reference"
    wrong = "audio reference" if need == "audio reuse" else "audio reuse"

    m = _SUMMARY_HEAD_RE.search(prompt)
    if not m:
        return prompt
    tail = prompt[m.end():]
    nxt = _SEC_HEAD_RE.search(tail)
    body = tail[:nxt.start()] if nxt else tail
    rest = tail[nxt.start():] if nxt else ""
    tm = _TASK_TAG_RE.match(body.strip())
    if not tm:
        return prompt
    old_tag = tm.group(1)
    if need in old_tag:
        return prompt
    parts = [p.strip() for p in old_tag.split("+") if p.strip() and p.strip() != wrong]
    new_tag = " + ".join(parts + [need])
    new_body = body.replace("[" + old_tag + "]", "[" + new_tag + "]", 1)
    return prompt[:m.end()] + body[:len(body) - len(body.lstrip())] + new_body + rest


# 负面提示词候选值（模板暴露 negative 字段时注入；build_workflow 默认 None，不自动喂）。
# 字幕类 + 乱码类通用；人类类只配 no_humans=True 的宠物版，真人出镜的项目传 None。
DEFAULT_NEGATIVE_PROMPT = (
    "字幕,字幕条,软字幕,台词字幕,对白字幕,乱码文字,"
    "人类,真人,人物,人群,路人,人类剪影,"
    "subtitles,caption,dialogue caption,garbled text,human,people,person"
)

# 节点 1155（FxAiMiniMaxImageToVideoV2）可能暴露的负面提示词字段名（按实际模板而定）。
_NEG_FIELD_CANDIDATES = ["负面提示词", "反向提示词", "negative_prompt", "negative", "neg_prompt", "反义提示词"]


def _inject_negative_prompt(wf, negative_prompt):
    '把负面提示词写进视频生成节点（若模板暴露了对应字段）。返回是否成功注入。\n\n注意：双采版模板 1155 节点默认未暴露 negative 输入框，此时本函数不生效。\n抑制字幕的主路径是**摘要末句**（ensure_summary_no_subtitle / SUMMARY_NO_SUBTITLE_LINE）。\n'





    if not negative_prompt:
        return False
    node = wf.get("1155", {}).get("inputs", {})
    for key in _NEG_FIELD_CANDIDATES:
        if key in node:
            node[key] = negative_prompt
            return True
    return False


# ------------------------- ComfyUI 在线检测 -------------------------
def check_comfyui(timeout=5):
    try:
        urllib.request.urlopen(COMFY + "/system_stats", timeout=timeout)
        return True
    except Exception:
        return False


def wait_for_comfyui(max_wait=1800, poll=10):
    t0 = time.time()
    while time.time() - t0 < max_wait:
        if check_comfyui(5):
            return True
        time.sleep(poll)
    return False


def require_comfyui():
    if not check_comfyui(5):
        print("⚠️ ComfyUI 还没启动，这活儿暂时干不了。请先通过【凤希本地AI控制台】启动，"
              "或运行 python main.py --listen 0.0.0.0 --port 8188。启动好了我后台自动等它在线再继续。")
        if not wait_for_comfyui():
            raise RuntimeError("ComfyUI 未在线")


# ------------------------- 项目档案（可分享约定） -------------------------
def project_asset_path(project_root, rel):
    """项目档案里的资源绝对路径。rel 形如 '角色四视图/xiaojuzi.png' 或 'drama/ep4/scene_office.png'。"""
    return os.path.join(project_root, "assets", rel) if not os.path.isabs(rel) else rel


def save_manifest(project_root, manifest, name="scenes_manifest.json"):
    """把场景/角色资源映射写入项目档案（project_root/assets/<name> 或 project_root/<name>）。"""
    out = os.path.join(project_root, name)
    json.dump(manifest, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    return out


def sync_project_to_comfyui(project_root, rels, subdir=None):
    """
    把项目档案里的本地备份参考图经 HTTP 重新上传到 ComfyUI 服务端（覆盖模式）。
    仅用于「重做旧项目 / 服务端资源被清、需从本地备份恢复」的场景；
    正常生图流程无需依赖它（生图已在服务端完成，直接引用生成下来的相对路径即可）。

    - rels: 服务端相对路径列表，如 ["shortdrama_xjz/000.png", "shortdrama_xjz/001.png"]
            （与 manifest 中存储的相对路径一致；本地备份位于 project_root/assets/<rel>）
    - 上传到服务端 fxai/image/<subdir>/：subdir 取 rel 的第一段（即本系列的 server_subdir，如 shortdrama_xjz），
      文件名取 rel 末段，overwrite=True 直接覆盖同名文件（不递增）。
    - 本地备份路径经 project_def 的 server_index→local 映射解析（本系列本地真值在 assets/角色四视图/<名>.png 等，
      与服务器 rel 并非同名）；找不到 project_def 或映射缺失时，退化为 project_root/assets/<rel>。
    - 本地备份不存在的 rel 记入 missing 返回（不报错），便于调用方区分「待生成」与「待回传」。
    返回 missing 列表（rel 字符串）。
    """
    missing = []
    # 用统一资产清单建立 server_index -> 本地资产路径 反查表
    _sr, _pd = load_project_def(project_root)
    _sr = _sr or os.path.abspath(project_root)
    idx_to_local = {}
    _groups = load_asset_groups(project_root)
    for _grp in ("characters", "scenes", "props"):
        for _k, _info in (_groups.get(_grp) or {}).items():
            try:
                idx_to_local[int(_info.get("server_index", -1))] = (_sr, _info.get("local", ""))
            except Exception:
                pass
    for rel in rels:
        rel = (rel or "").replace("\\", "/").strip("/")
        if not rel:
            continue
        parts = rel.split("/")
        sd = parts[0] if len(parts) > 1 else (subdir or "shortdrama")
        name = parts[-1]
        base, _ = os.path.splitext(name)
        idx = None
        try:
            idx = int(base)
        except Exception:
            idx = None
        src = None
        if idx is not None and idx in idx_to_local:
            _lr, _lrel = idx_to_local[idx]
            src = os.path.join(_lr, _lrel) if _lrel else None
        if not src or not os.path.exists(src):
            # 退化：直接按 rel 拼 assets/
            src2 = project_asset_path(project_root, rel)
            if os.path.exists(src2):
                src = src2
        if not src or not os.path.exists(src):
            missing.append(rel)
            continue
        try:
            C.upload_image(src, subdir=sd, filename=name, overwrite=True)
            print(f"已回传 {rel} -> 服务端 {sd}/{name}（覆盖）")
        except Exception as e:
            missing.append(rel)
            print(f"⚠️ 回传失败 {rel}: {e}")
    return missing


# ------------------------- 项目定义（系列级，向上查找） -------------------------
def load_project_def(project_root):
    """
    向上查找本系列的 project_def.json，返回 (series_root, def_dict)。找不到返回 (None, None)。
    project_def 放在「短剧系列根目录」（如 小橘子升职记/），分集子文件夹向上即可找到；
    独立一次性短剧则放在自己的项目根。def 记录 server_subdir（本系列服务端目录令牌）
    与 角色/场景 → server_index + 本地资产路径 的映射，是本地与服务器资源的对齐基准。
    """

    cur = os.path.abspath(project_root)
    for _ in range(6):
        cand = os.path.join(cur, "project_def.json")
        if os.path.exists(cand):
            try:
                return cur, json.load(open(cand, encoding="utf-8"))
            except Exception:
                return cur, None
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        cur = parent
    return None, None


def _common_asset_registry(project_root):
    """返回公共资产清单模块与其项目根（独立清单文件所在目录）；不可用返回 (None, None)。"""
    try:
        _std = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            "fxai-standard", "scripts")
        if _std not in sys.path:
            sys.path.insert(0, _std)
        import asset_registry as AR
        cur = os.path.abspath(project_root)
        found = None
        for _ in range(6):
            if any(os.path.isfile(os.path.join(cur, rel)) for rel in AR.FILE_OF.values()):
                found = cur
                break
            parent = os.path.dirname(cur)
            if parent == cur:
                break
            cur = parent
        return AR, (found or os.path.abspath(project_root))
    except Exception:
        return None, None


def load_asset_groups(project_root):
    """读统一资产清单（人物/场景/道具），返回 {characters|scenes|props: {key: info}}。

    资产登记归公共能力 asset_registry，每类资产各有独立清单文件；project_def.json
    只留项目元数据。独立清单缺失时回退老 project_def 区块，兼容存量项目。
    """
    AR, base = _common_asset_registry(project_root)
    if AR:
        return {grp: AR.load(base, kind) for kind, grp in
                (("character", "characters"), ("scene", "scenes"), ("prop", "props"))}
    _, pd = load_project_def(project_root)
    pd = pd or {}
    return {grp: dict(pd.get(grp) or {}) for grp in ("characters", "scenes", "props")}


def save_asset_records(project_root, records):
    """把改动写回统一资产清单（每类独立文件）。records: [(kind, key, rec), ...]"""
    if not records:
        return
    AR, base = _common_asset_registry(project_root)
    if not AR:
        return
    for kind, key, rec in records:
        if AR.get(base, key):
            AR.update(base, key, rec)
        else:
            AR.add(base, kind, rec)


def init_project(series_root, title, slug, total_episodes=None, overwrite=False):
    """【建项目入口】生成 project_def.json 骨架，把本项目独立素材目录写死进去。

    - server_subdir 由 slug 派生：`shortdrama_<slug>`。**slug 必填**（没有 slug 就没有目录名，
      不允许建项目），且只能含字母/数字/下划线 —— 服务端文件接口会剥离斜杠，嵌套目录不可用。
    - 目录名的语义：本项目的角色三视图/四视图、场景图、一切素材全部放这一个服务端目录下，
      生成时由 subdir 参数传进工作流，落 <server_subdir>/<server_index>.png。
    - 已存在 project_def.json 时默认不覆盖；overwrite=True 才覆盖，覆盖前自动备份 .bak。
    返回 (project_def 路径, server_subdir)。
    """
    if not slug or not re.fullmatch(r"[A-Za-z0-9_]+", str(slug)):
        raise ValueError(
            "slug 必填，且只能含字母/数字/下划线（用于派生服务端素材目录名 shortdrama_<slug>，只收字母数字下划线）")
    sd = "shortdrama_%s" % slug
    root = os.path.abspath(series_root)
    os.makedirs(root, exist_ok=True)
    path = os.path.join(root, "project_def.json")
    if os.path.exists(path) and not overwrite:
        raise FileExistsError("已存在 %s；要覆盖请传 overwrite=True" % path)
    if os.path.exists(path):
        shutil.copyfile(path, path + ".bak")
    pd = {
        "title": title,
        "slug": slug,
        "type": "short_drama_series",
        "server_subdir": sd,
        "note": "本系列所有角色/场景资源统一存于 ComfyUI 服务端 fxai/image/%s/（单层目录，接口会剥离斜杠）。"
                "生成素材时 subdir 传该目录名，落 <server_subdir>/<server_index>.png；本项目的图只写本项目目录。"
                % sd,
        "total_episodes": int(total_episodes or 0),
        "characters": {},
        "scenes": {},
        "episodes": [],
    }
    json.dump(pd, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print("已建项目《%s》：服务端素材目录 %s/（角色、场景、三/四视图全部放这一个目录）" % (title, sd))
    return path, sd


def shared_rel_of(info, sd=None):
    """【共享资产直引】返回该条目应直引的公用 rel（如 views/000.png）；不是共享条目返回 ""。

    规则（2026-11-23 用户定稿，**默认就是引用**）：
      - **凡是全局共享的素材资源**（全局 role_pairs 的现成四视图、公用目录 views/ avatar/
        mv_scene/ 等已在别的链路做好的图），**一律直接引用原路径，不拷进项目目录、不上传、
        不登记指纹、不重画**，渲染时直接读原路径，省去同步与重复占用。
      - 判据按顺序：
        ① 显式 `shared: true` + 给了 `ref` → 共享（老写法仍兼容，且不受 sd 影响）；
        ② **默认判据**：`ref` 带目录前缀、前缀 ≠ 本项目 `server_subdir`，且本项目**没有它的副本**
           （`local` 为空）→ 共享直引。等价说法：条目只写「引用哪儿」不写「自己存哪儿」，
           它就不进项目目录。
        ③ 排除自有资产：自有角色的 `ref` 也可能指向公用头像库（`avatar/000.png`），那只是
           **生成成品时的参考图**，条目自带 `local` + `server_index`，成品落本项目目录 ——
           有 local 的一律不算共享（这条不排除，会把每个自有角色都误判成共享，整集不生图）。
      - 共享条目只写 name / shared(可省) / ref / source / desc，不写 server_index / server_file /
        local / md5 / bytes —— 真值在公用目录，再录一遍只会随对方更新而 stale。
    """
    if not isinstance(info, dict):
        return ""
    ref = (info.get("ref") or "").replace("\\", "/").strip("/")
    if not ref:
        return ""
    if info.get("shared"):
        return ref
    if not sd or "/" not in ref:
        return ""            # 不知道本项目目录（或 ref 没有前缀）就不猜，只认显式 shared
    if ref.split("/")[0] == sd:
        return ""            # 指向本项目目录 → 自有
    if info.get("local"):
        return ""            # 项目里有副本 → 自有资产，ref 只是生成参考图
    return ref


def upload_project_assets(project_root, overwrite=True, subdir=None):
    """
    按 project_def 把本系列本地资产覆盖上传到 ComfyUI 服务端对应 server_subdir（每项目独立目录）。
    带 shared=true 的共享资产一律跳过：它们本来就在公用目录里，不进本项目目录。
    用途：① 首次把本地备份灌入服务器（建立本系列的 shortdrama_<slug> 目录）；
          ② 重做旧项目 / 服务端资源被清，从本地备份恢复。
    上传顺序按 server_index 升序，空目录时递增命名即得到 000..N；
    若服务端已加载「覆盖参数」接口（重启后），则以 filename=<server_index>.png 强制精确覆盖。
    返回 [(key, server_subdir/filename), ...]。
    """

    series_root, pd = load_project_def(project_root)
    if not pd:
        raise RuntimeError("未找到 project_def.json（向上查找失败）。请先在本系列根建 project_def.json。")
    sd = subdir or pd.get("server_subdir") or "shortdrama"
    done = []
    groups = load_asset_groups(project_root)
    for grp in ("characters", "scenes", "props"):
        for key, info in (groups.get(grp) or {}).items():
            _sr = shared_rel_of(info, sd)
            if _sr:
                print(f"跳过共享资产 {key}：直接引用 {_sr}（不拷进项目目录、不上传）")
                continue
            local = os.path.join(series_root, info.get("local", ""))
            sidx = int(info.get("server_index", 0))
            fname = info.get("server_file") or f"{sidx:03d}.png"
            if not os.path.exists(local):
                print(f"⚠️ 本地资产缺失，跳过 {key}: {local}")
                continue
            C.upload_image(local, subdir=sd, filename=fname, overwrite=overwrite)
            done.append((key, f"{sd}/{fname}"))
            print(f"已上传 {key} -> 服务端 {sd}/{fname}（覆盖={overwrite}）")
    # 上传即登记：把服务端落点与本地指纹固定写回 project_def，不让台账靠猜
    if done:
        register_assets(project_root, only=[k for k, _ in done], check_server=False)
    return done


def register_assets(project_root, only=None, check_server=False, quiet=False):
    """【项目资产总账 · 唯一写入口】把每个角色/场景的服务端落点与指纹固定写回 project_def。

    每个角色/场景在 project_def 里是一条对象记录（键值对），固定包含这几个字段：
        name        中文名
        server_index 服务器编号（决定默认文件名）
        server_file  服务端文件名（如 000.png）
        server_path  服务端完整 rel 路径（如 shortdrama_qsl/000.png），引用/校验一律用它
        local        本地真值副本路径
        md5          本地真值的指纹（覆盖检测的基准）
        bytes        本地真值字节数
        synced_at    最后一次与服务端对齐的时间
    —— 以后查「凤希在服务端叫什么、在哪个目录、是不是我们那张」，只读 project_def，
       不用再翻服务端目录、更不用靠编号去猜（2026-11-14 整集人物错乱就是靠猜编号出的错）。

    - only: 只登记指定 key（如 ["fengxi"]），不给 = 全量
    - check_server=True 时顺带回读服务端同名文件比 md5，不一致标 stale=True
      （默认 False：刚生成完服务端就是新的，回读纯属浪费；体检时再开）
    返回 {"ok": [...], "stale": [...], "missing": [...]}
    """
    series_root, pd = load_project_def(project_root)
    if not pd:
        raise RuntimeError("未找到 project_def.json（向上查找失败）。请先在本系列根建 project_def.json。")
    sd = pd.get("server_subdir") or "shortdrama"
    _only = set(only or [])
    now = time.strftime("%Y-%m-%d %H:%M:%S")
    res = {"ok": [], "stale": [], "missing": [], "shared": []}
    import tempfile
    tmpdir = tempfile.gettempdir()

    groups = load_asset_groups(project_root)
    changed = []
    for grp, kind in (("characters", "character"), ("scenes", "scene"), ("props", "prop")):
        for key, info in (groups.get(grp) or {}).items():
            if _only and key not in _only:
                continue
            if not isinstance(info, dict):
                continue
            changed.append((kind, key, info))
            # 共享资产：真值在公用目录里，本项目只留引用，不登记指纹、不回读比对
            _sr = shared_rel_of(info, sd)
            if _sr:
                info["server_path"] = _sr
                info["synced_at"] = now
                res["shared"].append(key)
                if not quiet:
                    print("[登记] %s 为共享资产，直引 %s（不落本项目目录）" % (key, _sr))
                continue
            try:
                sidx = int(info.get("server_index", -1))
            except Exception:
                continue
            if sidx < 0:
                continue
            # server_file 已有值则沿用（给将来「独立文件名」留口），否则按编号
            sfile = info.get("server_file") or ("%03d.png" % sidx)
            srel = "%s/%s" % (sd, sfile)
            info["server_file"] = sfile
            info["server_path"] = srel
            info["synced_at"] = now
            local = os.path.join(series_root, info["local"]) if info.get("local") else ""
            if not local or not os.path.exists(local):
                info["stale"] = True
                res["missing"].append(key)
                if not quiet:
                    print("[登记] %s 本地真值缺失，只登记落点：%s" % (key, srel))
                continue
            info["md5"] = _file_md5(local)
            info["bytes"] = os.path.getsize(local)
            if check_server:
                tmp = os.path.join(tmpdir, "fxai_reg_" + sfile)
                try:
                    C._download("image/" + srel.replace("/", "|", 1), tmp)
                    if _file_md5(tmp) == info["md5"]:
                        info["stale"] = False
                        res["ok"].append(key)
                    else:
                        info["stale"] = True
                        res["stale"].append(key)
                        if not quiet:
                            print("[登记] ⚠ %s 服务端内容与本地不一致（%s）" % (key, srel))
                except Exception as e:
                    info["stale"] = True
                    res["stale"].append(key)
                    if not quiet:
                        print("[登记] ⚠ %s 回读失败：%s" % (key, str(e)[:60]))
            else:
                info.pop("stale", None)
                res["ok"].append(key)

    save_asset_records(project_root, changed)
    if not quiet:
        print("[登记] 已写入统一资产清单：%d 条（自有 %d / 共享直引 %d｜缺本地 %d，服务端不一致 %d）"
              % (len(res["ok"]) + len(res["stale"]) + len(res["missing"]) + len(res["shared"]),
                 len(res["ok"]) + len(res["stale"]) + len(res["missing"]),
                 len(res["shared"]), len(res["missing"]), len(res["stale"])))
    return res


def asset_registry(project_root):
    """导出「项目资产生成清单」（对象/键值对），供交付清单、文档、门禁共用。

    返回 {"series": 剧名, "server_subdir": 目录, "generated_at": 时间,
          "characters": {key: {...}}, "scenes": {key: {...}}}
    每条只保留稳定字段：name / server_index / server_file / server_path / local / md5 / bytes / synced_at
    """
    series_root, pd = load_project_def(project_root)
    if not pd:
        raise RuntimeError("未找到 project_def.json（向上查找失败）。")
    keep = ("name", "server_index", "server_file", "server_path", "local", "md5", "bytes", "synced_at",
            "shared", "ref", "source")
    out = {"series": pd.get("title"), "server_subdir": pd.get("server_subdir"),
           "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
           "characters": {}, "scenes": {}, "props": {}}
    groups = load_asset_groups(project_root)
    for grp in ("characters", "scenes", "props"):
        for key, info in (groups.get(grp) or {}).items():
            if isinstance(info, dict):
                out[grp][key] = {k: info.get(k) for k in keep}
    return out


def server_subdir_of(project_root):
    """返回本系列的服务器目录令牌（project_def.server_subdir），找不到返回默认 'shortdrama'。"""
    _, pd = load_project_def(project_root)
    return (pd or {}).get("server_subdir") or "shortdrama"


def _file_md5(path, chunk=1 << 20):
    import hashlib
    h = hashlib.md5()
    with open(path, "rb") as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def verify_project_assets(project_root, rels, check_content=True, quiet=False):
    """【提交渲染前的参考图门禁】核对每张参考图确实属于本项目、且服务端内容没被人换过。

    查四件事：
      ① rel 必须带目录前缀：自有资产前缀 == 本项目 project_def.server_subdir；
        **共享资产例外**——凡 project_def 条目 `ref` 指向公用目录（前缀 ≠ 本项目目录）且本项目不留副本的，
        都算共享直引（2026-11-23 用户定稿：全局共享素材一律直接引用，不拷进项目目录），
        只要该 rel 在共享条目上登记过即可，无需落本项目目录；
      ② 该文件在服务端确实存在；
      ③ 自有资产：服务端该文件与本地 assets 对应的角色/场景图 md5 一致 —— 防「别的项目按同名覆盖」
         （2026-11-14 本系列 000-008 被另一项目素材整体覆盖，整集人物错乱，就是这个没拦住）；
         共享资产：只验服务端取得到（本地无副本，不做内容比对）；
      ④ 本地没有可对照底图时跳过内容比对，只做 ①②（并在日志里点名）。

    返回 bad 列表；空列表 = 通过。非空即停，逐条修好参考图后提交渲染。
    """
    sd = server_subdir_of(project_root)
    bad = []
    try:
        server = set(C._list_files(sd))
    except Exception as e:
        server = set()
        bad.append("列不出服务端目录 %s：%s" % (sd, str(e)[:80]))
    series_root, pd = load_project_def(project_root)
    series_root = series_root or os.path.abspath(project_root)
    idx2local = {}
    path2info = {}
    shared_rels = set()
    groups = load_asset_groups(project_root)
    # 人物 / 场景 / 道具一律从统一资产清单读取（每类独立文件），不耦合 project_def
    for grp in ("characters", "scenes", "props"):
        for _k, info in (groups.get(grp) or {}).items():
            if not isinstance(info, dict):
                continue
            # 固定用途目录（song_ref_scene / song_ref_prop 等）在 comfy_client 服务端白名单内，
            # 且已由统一资产清单 asset_registry 登记 → 视为合法直引，不要求塞进 project_def。
            _srel = str(info.get("server_path") or info.get("server_rel") or info.get("ref") or "").replace("\\", "/")
            if _srel and _srel.split("/")[0] in C.SERVER_SUBDIR_WHITELIST:
                shared_rels.add(_srel)
            _sr = shared_rel_of(info, sd)
            if _sr:
                shared_rels.add(_sr)
                path2info[_sr] = info
                continue
            if info.get("local"):
                try:
                    idx2local[int(info.get("server_index", -1))] = os.path.join(series_root, info["local"])
                except Exception:
                    pass
            # 优先按登记的服务端相对路径精确认领（不靠编号猜）
            _srel = info.get("server_path") or info.get("server_rel")
            if _srel:
                path2info[_srel.replace("\\", "/")] = info
    import tempfile
    seen, checked = set(), 0
    n_shared = 0
    for rel in rels:
        r = (rel or "").replace("\\", "/").strip("/")
        if not r or r in seen:
            continue
        seen.add(r)
        if "/" not in r:
            bad.append("%s 没有目录前缀（自有资产应为 %s/…，共享资产应为 views/… 这类公用路径）" % (rel, sd))
            continue
        if r.split("/")[0] != sd:
            if r not in shared_rels:
                bad.append("%s 落在 %s/，既不是本项目目录 %s/，也没在 project_def 登记为共享资产"
                           % (rel, r.split("/")[0], sd))
                continue
            # 共享资产：真值在公用目录，只验服务端取得到
            n_shared += 1
            if not check_content:
                continue
            tmp = os.path.join(tempfile.gettempdir(), "fxai_verify_" + r.replace("/", "_"))
            try:
                C._download("image/" + r.replace("/", "|", 1), tmp)
            except Exception as e:
                bad.append("%s 是共享资产但在服务端取不到：%s" % (rel, str(e)[:60]))
            # 统一资产清单里带 local + md5 的条目，仍要比本地指纹，防止登记与成图脱节
            _info = path2info.get(r) or {}
            if _info.get("local") and _info.get("md5"):
                _lp = os.path.join(series_root, _info["local"])
                if not os.path.isfile(_lp):
                    bad.append("%s 登记本地 %s 不存在" % (r, _info["local"]))
                else:
                    import hashlib as _hl
                    _h = _hl.md5()
                    with open(_lp, "rb") as _f:
                        for _b in iter(lambda: _f.read(1 << 20), b""):
                            _h.update(_b)
                    if _h.hexdigest() != _info["md5"]:
                        bad.append("%s 本地 %s 与登记 md5 不一致——须重核资产" % (r, _info["local"]))
            continue
        if server and r not in server:
            bad.append("%s 服务端不存在" % rel)
            continue
        if not check_content:
            continue
        info = path2info.get(r)
        if info is not None:
            local = os.path.join(series_root, info["local"]) if info.get("local") else None
        else:
            base = os.path.splitext(r.split("/")[-1])[0]
            try:
                idx = int(base)
            except Exception:
                idx = None
            local = idx2local.get(idx) if idx is not None else None
            if not quiet:
                print("[门禁] %s 未在 project_def 登记，按编号回退认领" % rel)
        if not local or not os.path.exists(local):
            if not quiet:
                print("[门禁] %s 无本地底图可对照，跳过内容比对" % rel)
            continue
        tmp = os.path.join(tempfile.gettempdir(), "fxai_verify_" + r.replace("/", "_"))
        try:
            C._download("image/" + r.replace("/", "|", 1), tmp)
            # 基准优先用登记表里固定下来的 md5，没有才现算本地
            want = (info or {}).get("md5") or _file_md5(local)
            if want != _file_md5(tmp):
                bad.append("%s 服务端内容与本地不一致（可能被别的项目按同名覆盖）" % rel)
            else:
                checked += 1
        except Exception as e:
            bad.append("%s 内容校验失败：%s" % (rel, str(e)[:60]))
    if bad:
        print("❌ 参考图门禁未通过：")
        for b in bad:
            print("   -", b)
    elif not quiet:
        print("✅ 参考图门禁通过：共 %d 张（自有 %d 张落 %s/ 并比过 %d 张 md5｜共享直引 %d 张，只验服务端取得到）"
              % (len(seen), len(seen) - n_shared, sd, checked, n_shared))
    return bad


def gen_project_assets(project_root, force=False, prompts=None, timeout=600, only=None):
    """
    按 project_def 为本系列在服务器端生图（每项目独立目录 shortdrama_<slug>）。
    关键对齐规则：每个角色/场景用 project_def 里的 prompt 生成，并显式传
    subdir=server_subdir、num=server_index —— 服务端文件精确落到
    shortdrama_<slug>/<server_index>.png，与上传/引用完全同名对齐，不靠递增乱序。
    - prompts: 可选 {group: {key: prompt}}，覆盖 project_def 里的 prompt（便于分集临时指定）。
    - only:   可选 [key, ...]，只重做指定角色/场景（如 only=["fengxi"] 只重画女主四视图），
              其余一概不动。给了 only 时对命中的 key 强制重生成并覆盖，不用再传 force。
    - force=False 时本地已存在备份则跳过（不重复生图）；force=True 强制重生成并覆盖服务端。
    - 角色一律生成四视图；project_def 角色条目的 `ref` 指我们自己的参考图（自有角色必填，锁脸锁身段），空则按提示词纯生成。
    - 生成后下载备份到 series_root/assets/<角色四视图|场景图>/<本地名>，写回 project_def 的 local。
    依赖 fxai-fourview-gen / fxai-scene-gen 技能（懒加载，与本技能同级）。
    """

    series_root, pd = load_project_def(project_root)
    if not pd:
        raise RuntimeError("未找到 project_def.json（向上查找失败）。请先在本系列根建 project_def.json。")
    sd = pd.get("server_subdir") or "shortdrama"
    _only = set(only or [])

    def _want(k):
        return (not _only) or (k in _only)

    skill_dir = os.path.dirname(os.path.abspath(__file__))
    for d in (os.path.join(skill_dir, "..", "fxai-fourview-gen"),
              os.path.join(skill_dir, "..", "fxai-scene-gen")):
        if os.path.isdir(d):
            sys.path.insert(0, d)
    import fourview_gen, scene_gen
    prompts = prompts or {}
    done = []

    def _backup(mod, key, local):
        out = getattr(mod, "OUT_DIR", None)
        if not out:
            return False
        src = os.path.join(out, key + ".png")
        if not os.path.exists(src):
            return False
        os.makedirs(os.path.dirname(local), exist_ok=True)
        shutil.copyfile(src, local)
        return True

    groups = load_asset_groups(project_root)
    # 角色四视图（一律四视图；自有角色靠统一资产清单里的 ref 指到我们自己的参考图）
    for key, info in (groups.get("characters") or {}).items():
        if not _want(key):
            continue
        _sr = shared_rel_of(info, sd)
        if _sr:
            print(f"跳过共享资产 {key}：直引 {_sr}（已有四视图，不重画）")
            continue
        local = os.path.join(series_root, info.get("local", ""))
        if os.path.exists(local) and not force and not _only:
            continue
        prompt = (prompts.get("characters", {}) or {}).get(key) or info.get("prompt")
        if not prompt:
            print(f"⚠️ 角色 {key} 无 prompt，跳过（请在资产清单或 prompts 提供）")
            continue
        sidx = int(info.get("server_index", 0))
        fourview_gen.gen_char_view(prompt, ref=info.get("ref", ""), views=info.get("views", 4),
                                   subdir=sd, num=sidx, tag=key, timeout=timeout)
        if _backup(fourview_gen, key, local):
            done.append((key, f"{sd}/{sidx:03d}.png"))
            print(f"已生成角色 {key} -> 服务端 {sd}/{sidx:03d}.png（本地备份 {local}）")
    # 场景图
    for key, info in (groups.get("scenes") or {}).items():
        if not _want(key):
            continue
        _sr = shared_rel_of(info, sd)
        if _sr:
            print(f"跳过共享资产 {key}：直引 {_sr}（已有场景图，不重画）")
            continue
        local = os.path.join(series_root, info.get("local", ""))
        if os.path.exists(local) and not force and not _only:
            continue
        prompt = (prompts.get("scenes", {}) or {}).get(key) or info.get("prompt")
        if not prompt:
            print(f"⚠️ 场景 {key} 无 prompt，跳过（请在资产清单或 prompts 提供）")
            continue
        sidx = int(info.get("server_index", 0))
        scene_gen.gen_scene_image(prompt, role=info.get("role", None), subdir=sd, num=sidx,
                                  tag=key, timeout=timeout)
        if _backup(scene_gen, key, local):
            done.append((key, f"{sd}/{sidx:03d}.png"))
            print(f"已生成场景 {key} -> 服务端 {sd}/{sidx:03d}.png（本地备份 {local}）")
    # 生成即登记：服务端文件名/路径/本地指纹一次性固定进统一资产清单
    if done:
        register_assets(project_root, only=[k for k, _ in done], check_server=False)
    return done


# ------------------------- lines_data 组装 -------------------------
# ------------------------- 触发词自动挂载（Combat V2 + Camera Motion）-------------------------
# 规则唯一权威来源：fxai-h3-video-prompt/load_h3_spec.py 07
#   camera motion  运镜 LoRA 总开关（永远排最前）
# Combat Base V2/V3 触发词：
#   prfight2       打斗镜基础词（有交手就挂）
#   prfin1         重终结 / 特技受击附加，必须与 prfight2 同现
# camera motion 属 Camera Motion LoRA，与战斗词可叠加，仍排最前。
TRIGGER_CAMERA = "camera motion"
TRIGGER_FIGHT = "prfight2"
TRIGGER_FINISH = "prfin1"
_TRIGGER_ORDER = (TRIGGER_CAMERA, TRIGGER_FIGHT, TRIGGER_FINISH)

# 2026-12-26 用户定（全产线公共口径）：当前 H3 工作流未挂载 Camera Motion / Combat LoRA，
# 触发词写了也不生效，只会污染提示词；公共转换层统一关闭触发词注入并清理历史触发词行。
# 待工作流真正挂上对应 LoRA 且填好 trigger_words 后，再把此开关改回 True。
TRIGGER_WORDS_ENABLED = False


def strip_trigger_words(prompt):
    """清掉「详细描述」首行的 LoRA 触发词行（camera motion / prfight2 / prfin1）。"""
    return re.sub(
        r"(?m)^[ \t]*(?:camera motion|prfight2|prfin1)"
        r"(?:[ \t]*,[ \t]*(?:camera motion|prfight2|prfin1))*[ \t]*\r?\n?",
        "", prompt or "")

# 六段式段落标题（中英两套：短剧管线用中文名，MV/口播管线用英文名）
_SEC_HEAD = (r"subject_definitions|summary|retention_analysis|detailed_description|"
             r"overall_soundscape|non_diegetic_music|主体定义|摘要|延续分析|详细描述|整体音效|非叙事音乐")
_DESC_HEAD_RE = re.compile(r"^[ \t]*(?:detailed_description|详细描述)[ \t]*[:：]?[ \t]*$", re.M)
_SEC_HEAD_RE = re.compile(r"^[ \t]*(?:%s)[ \t]*[:：]?[ \t]*$" % _SEC_HEAD, re.M)

# 打斗镜启发式关键词：只认「招式 / 兵器 / 身体对抗」这类强信号，
# 「端起酒杯 / 推开窗」这类日常动作归到文戏——误挂 prfight2 会让文戏镜凭空多出打斗动作。
_FIGHT_RE = re.compile(
    r"交手|对招|过招|拆招|接招|出招|一招|招式|连击|格挡|架住|架刀|硬接|硬挡|"
    r"劈砍|劈下|劈落|横斩|直刺|刺出|挑开|撩开|横扫|上架|卸力|沉肩|沉腰|"
    r"弓步|马步|虚步|腾挪|闪身|侧闪|后撤步|翻滚|翻身|旋身|"
    r"擒拿|锁住|绞住|绊倒|摔|投技|压制|逼退|抢攻|反击|反手|"
    r"兵刃|兵器|剑锋|剑尖|刀锋|刀光|剑光|枪尖|棍梢|长枪|朴刀|长剑|短刀|"
    r"锤|巨斧|战斧|长戟|铁鞭|钢鞭|铁锏|盾牌|盾|匕首|飞钩|铁叉|"
    r"拳风|掌风|重拳|飞踢|侧踢|回旋踢|肘击|膝撞|近身缠斗|缠斗|肉搏|厮打|"
    # 「围拢」只表示围过来聚在一起，全家福/宠物围拢这类日常群像极常见，不是打斗信号；
    # 真围攻仍由「围攻/合围/包抄/群起/群殴」命中，剧情 MV 的战争/武侠题材照常挂触发词。
    r"围攻|合围|包抄|群起|群殴|抢中线|"
    r"杀招|绝招|必杀|终结一击|致命一击|最后一击")
_FINISH_RE = re.compile(r"终结|绝招|杀招|必杀|致命一击|最后一击|一击定胜负|一击制敌|收招")
_SLOW_RE = re.compile(r"慢镜|慢动作|升格|高速摄影|时间放慢|缓缓放大|极慢|慢速")


def _order_triggers(words):
    """去重 + 按标准顺序（camera motion → prfight2 → prfin1）重排；
    非标准词原样保留在末尾，不丢。"""
    migrated = []
    for x in words:
        if x == "prfight1":
            x = TRIGGER_FIGHT
        elif x == "prslow1":
            continue                                # 作者词表无此词，直接丢
        migrated.append(x)
    seen, out = set(), []
    for w in _TRIGGER_ORDER:
        for x in migrated:
            if x == w and w not in seen:
                seen.add(w)
                out.append(w)
    for x in migrated:
        if x not in seen:
            seen.add(x)
            out.append(x)
    return out


def _desc_body(prompt):
    """取「详细描述 / detailed_description」段的正文；取不到就退化成整条提示词。"""
    m = _DESC_HEAD_RE.search(prompt)
    if not m:
        return prompt
    tail = prompt[m.end():]
    nxt = _SEC_HEAD_RE.search(tail)
    return tail[:nxt.start()] if nxt else tail


def resolve_trigger_words(shot):
    """判定本镜该挂哪些触发词，返回按标准顺序排列的 list（空 list = 不挂，即纯文戏镜）。

    TRIGGER_WORDS_ENABLED=False（全产线未挂 LoRA）时恒返回空列表，不注入任何触发词。

    判定优先级（高 → 低）：
    1. shot["trigger_words"]：显式指定，str（逗号分隔）或 list。
       - None / 缺省 → 落到下一级自动判定；
       - "" / [] → 明确表示「本镜不挂」，由人给值。
    2. shot["is_fight"] / shot["finisher"]：显式布尔开关，覆盖启发式；
       is_fight=False 明确表示文戏镜。
    3. 启发式：扫提示词「详细描述」段正文里的打斗 / 终结关键词（保守，只认强信号）。
       注意：**「终结」命中即隐含打斗镜**——终结镜正文写的是「擦身 / 落地 / 定格 / 群敌溃散」
       这类结果，打斗词密度天然低，只靠 `_FIGHT_RE` 会整镜漏挂。
    """
    if not TRIGGER_WORDS_ENABLED:
        return []
    explicit = shot.get("trigger_words", None)
    if explicit is not None:
        if isinstance(explicit, str):
            words = [w.strip() for w in explicit.split(",") if w.strip()]
        else:
            words = [str(w).strip() for w in explicit if str(w).strip()]
        return _order_triggers(words)

    if "is_fight" in shot and shot.get("is_fight") is False:
        return []                                   # 显式文戏镜
    if ("is_fight" in shot) or ("finisher" in shot):
        is_fight = bool(shot.get("is_fight"))
        finisher = bool(shot.get("finisher"))
    else:
        body = _desc_body(shot.get("prompt", "") or "")
        _f = bool(_FIGHT_RE.search(body))
        _fin = bool(_FINISH_RE.search(body))
        # 「终结」命中即隐含打斗镜：终结技是打斗的终结。
        # 一打多清场的终结镜正文写的是「群敌失去立足点跌出画面 / 兵器脱手」这类**结果**，
        # 打斗关键词密度天然低——_FIGHT_RE 没命中时也要按 _fin 保留整镜的触发词。
        is_fight = _f or _fin
        finisher = _fin
    if not is_fight:
        return []
    words = [TRIGGER_CAMERA, TRIGGER_FIGHT]
    if finisher:
        words.append(TRIGGER_FINISH)                # prfin1 必须与 prfight2 同现
    return _order_triggers(words)


_TRIGGER_LINE_RE = re.compile(
    r"^[ \t]*(?:camera motion|prfight2|prfin1)"
    r"(?:[ \t]*,[ \t]*(?:camera motion|prfight2|prfin1))*[ \t]*$", re.M)


def inject_trigger_words(prompt, words):
    """把触发词行插进「详细描述 / detailed_description」标题的下一行（独占一行）。

    - TRIGGER_WORDS_ENABLED=False → 清掉已有触发词行并返回（当前全产线无 LoRA 挂载）。
    - words 为空 → 原样返回（纯文戏镜整行不写）。
    - 提示词里已有触发词行 → 就地合并（补齐缺的词、去重、按标准顺序重排），不另起一行。
    - 找不到该标题 → 退回插在整条提示词最前，并打印提示（正常六段式不会走到这一步）。
    """
    if not TRIGGER_WORDS_ENABLED:
        return strip_trigger_words(prompt)
    if not words:
        return prompt
    line = ", ".join(words)
    m = _TRIGGER_LINE_RE.search(prompt)
    if m:
        merged = _order_triggers([w.strip() for w in m.group(0).split(",") if w.strip()] + list(words))
        return prompt[:m.start()] + ", ".join(merged) + prompt[m.end():]
    h = _DESC_HEAD_RE.search(prompt)
    if h:
        return prompt[:h.end()] + "\n" + line + prompt[h.end():]
    print("⚠️ [触发词] 提示词里找不到「详细描述 / detailed_description」标题，触发词行改插在最前：%s" % line)
    return line + "\n" + prompt


def build_lines_data(shots, suppress_subtitles=True, no_humans=False, dynamic_action_check=True, world_constraint=None, auto_triggers=True, allow_audio=False,
                     auto_relay=True, relay_flags=None,
                     relay_run_limit=_relay.RELAY_RUN_LIMIT, relay_max_run=None):
    '\nshots: list of dict\n    duration : int (秒)\n    prompt   : str (六段式提示词，无引用模式下不含 <Audio>)\n    images   : list[str] 相对 fxai/image/ 的路径，逗号分隔拼进第3元素\n返回 JSON 字符串\n\nsuppress_subtitles: 默认 True。把禁字幕句追加到每条「摘要」段末尾（唯一注入点），\n    内容含：不需要叠加和生成字幕/字幕条 + 不出现乱码文字或扭曲字形。\n    🔴 2026-12-04 二次收敛：「字幕条」在句中只出现一次，不再写「生成…字幕条，\n    画面上不要出现叠加的字幕条」那种两处重复；2026-12-10 三次收敛：动作顺序改\n    「叠加和生成」，对象列「字幕、字幕条」——「字幕」本就覆盖对白字幕。\n    负向内容并入摘要（指令区）才管用。\nno_humans: 宠物/动物版短剧用 True。把「只有拟人化动物、不要出现人类/真人/人群」\n    接在每条「摘要」段末尾（与禁字幕句同一位置）。\ndynamic_action_check: 默认 True。轻量校验每条镜头的「摘要/详细描述」是否含动态动词\n    （走/跑/敲/搭/烤/追/扔/拍手/蹦跳…）。H3 不会自动给背景动物编动作，缺动态描述时\n    背景动物会像贴图静止——此检查在组装阶段就提醒补上（见 SKILL.md 三之二）。\nauto_relay: 默认 True。自动续接需同时过三道门（2026-12-05 用户定）：\n    ① 相邻两镜同一场景；② 人物绑定序列不变（没人进/出、Subject 位没换位）；\n    ③ 连续续接次数 < relay_run_limit（默认 4，即最多 3 次）。\n    任一不满足→前一段自动断（第 4 项 False）。场景标识取 shot 的「场景/场景图/scene」\n    字段，没有则取 images 最后一张；人物绑定序列 = images 去掉最后一张场景图后的有序元组。\nrelay_flags: 逐镜显式覆盖（True/False/None），None = 按自动规则推断；\n    也可在 shot 里写 relay / 场景续接 / 续接 单镜覆盖。显式优先，最后一段恒不续。\nrelay_run_limit: 连续续接次数上限（开区间），默认 4——第 4 次不再勾，提示回分镜层切机位/换场景。\nrelay_max_run: 旧名兼容（=limit-1），传了就覆盖 relay_run_limit。\n'  # std:allow














        # auto_triggers: 默认 True。自动给打斗镜挂触发词（Combat V2 + Camera Motion），
        # 落在「详细描述 / detailed_description」第一行；纯文戏镜整行不写。判定优先级：
        # shot["trigger_words"]（显式，"" / [] = 明确不挂） > shot["is_fight"]/["finisher"]/["slow"]
        # （显式布尔） > 关键词启发式。规则见 fxai-h3-video-prompt/load_h3_spec.py 07。

    rows = []
    _keys = []          # 每镜的场景标识（判「同场景」用）
    _subj = []          # 每镜的人物绑定序列（判「人物进出 / Subject 位换人」用）
    _explicit = []      # 每镜的显式续接开关（shot 里写了 relay/场景续接 才非 None）
    for s in shots:
        dur = float(s["duration"])
        prompt = s["prompt"]
        imgs = s["images"]
        # 无引用模式硬性校验：<Audio> 只属音色参考/原音频模式（allow_audio=True）
        if "<Audio" in prompt and not allow_audio:
            raise ValueError("无引用音频模式下提示词只写画面与动作，音频段留给音色参考模式；请改用 audio_mode='音色参考' 并在提示词写 Audio 段")
        # 轻量校验：内心独白/OS 包进 <d> 会被 TTS 念出来，提醒改掉（不阻断）
        import re as _re
        if _re.search(r"(内心|独白|\bOS\b)", prompt) and "<d>" in prompt:
            print("⚠️ 提示词疑似把「内心独白/OS」写进了 <d> 对白标签，会被念出声。请改成动作/表情描写（见 SKILL.md 第三章）。")
        # 轻量校验：宠物/动物版若提示词里出现「会画出真人」的正面表述，提醒确认（不阻断）。
        # 我们自己注入的禁人类句是口语否定句（「画面里不要出现人类」），属正确写法，  # std:allow
        # 校验时按否定语境（不要/无/没有/禁用/规避/不含/空无/绝对/任何 紧邻人类词前）排除，只抓正面表述。  # std:allow
        if no_humans:
            _human_re = _re.compile(r"(人类|真人|人物|人群|路人|人类角色|男人|女人|人员)")
            for _m in _human_re.finditer(prompt):
                _ctx = prompt[max(0, _m.start() - 12):_m.start()]
                if _re.search(r"(不|无|没有|禁用|规避|不含|空无|绝对|任何)", _ctx):  # std:allow
                    continue   # 否定语境，属排除人类，跳过
                print("⚠️ [no_humans] 提示词里出现正面的人类相关表述「%s」，可能引真人入画，宠物版应只出现动物。"
                      % _m.group())
        # 轻量校验：场景参与者/动物要"动起来"
        # H3 不会自动给背景动物编动作；若摘要与详细描述都缺动态动词，背景动物会像贴图静止。
        if dynamic_action_check:
            _dyn_verbs = ("走|跑|动|敲|端|搭|烤|追|扔|拍|蹦|跳|晒|野|散|收|游|玩|聊|笑|闹|"
                          "挪|转|挥|举|坐|趴|扑|窜|聚|围|忙|喝|吃|睡|望|指|摆|晃|爬|"
                          "交头接耳|追逐|打闹|加油|欢呼|打盹|溜达|闲逛|嬉戏")
            _sum = _re.search(r"摘要\s*([\s\S]*?)(?=延续分析|详细描述)", prompt)
            _desc = _re.search(r"详细描述\s*([\s\S]*?)(?=整体音效|非叙事音乐)", prompt)
            _scene = "".join([(_sum.group(1) if _sum else ""), (_desc.group(1) if _desc else "")])
            if _scene and not _re.search(_dyn_verbs, _scene):
                print("⚠️ [动态] 该镜头「摘要/详细描述」里没检测到动态动作描写"
                      "（走/跑/敲/搭/烤/追/扔/拍手/蹦跳…），背景动物可能静止不动。"
                      "请在场景描述里加上「场景中的动物在做什么」（见 SKILL.md 三之二）。")
        # 触发词自动挂载：打斗镜 / 显式指定才挂；纯文戏镜整行不写。
        # 规则见 fxai-h3-video-prompt/load_h3_spec.py 07
        if auto_triggers:
            _tw = resolve_trigger_words(s)
            if _tw:
                prompt = inject_trigger_words(prompt, _tw)
        if suppress_subtitles:
            # 禁字幕只走「摘要末句」一个注入点。
            prompt = ensure_summary_no_subtitle(prompt)
        if allow_audio:
            prompt = ensure_summary_audio_reference(prompt)
        if no_humans:
            # 宠物版禁人类同样并进摘要末句
            prompt = ensure_summary_tail(prompt, SUMMARY_NO_HUMANS_LINE)
        if world_constraint:
            prompt = prompt + "\n\nworld_setting:\n" + world_constraint
        rows.append([dur, prompt, ",".join(imgs)])
        _keys.append(_relay.scene_key(s))
        _subj.append(_relay.subject_key(s))
        _explicit.append(_relay.explicit_flag(s))
    # 场景续接智能判定（2026-12-05）：同场景 + 人物绑定不变 + 未超连续上限 → 勾续接。
    # 勾在接缝的前一段（保存节点写 <段号+1>.pt，下一段拿它做第 0 帧硬锚定）。
    _limit = (int(relay_max_run) + 1) if relay_max_run is not None else int(relay_run_limit)
    _flags, _reasons = _relay.plan_ex(
        _keys,
        explicit=(relay_flags if relay_flags is not None else _explicit),
        auto=auto_relay, subjects=_subj, relay_run_limit=_limit)
    _relay.apply(rows, _keys, explicit=_flags, auto=False)
    _smart_breaks = []
    for _i, _why in enumerate(_reasons):
        if _why == "subject_change":
            _smart_breaks.append("段%d→段%d 人物进/出或 Subject 位变化" % (_i + 1, _i + 2))
        elif _why == "run_limit":
            _smart_breaks.append("段%d→段%d 同一场景连续续接已达 %d 次（上限<%d>），强制切镜"
                                 % (_i + 1, _i + 2, _limit - 1, _limit))
    if _smart_breaks:
        print("[续接智能判定] 自动断开 %d 处：\n  %s\n  回分镜层给这些镜写换机位/景别切换或另起场景；"
              "真要一镜到底就在 shot 里显式 relay: true。"
              % (len(_smart_breaks), "\n  ".join(_smart_breaks)))

    # 🔴 续接主体串位检查（2026-12-05 用户定）：勾了续接的相邻镜，下一段拿上段末帧做
    # 第 0 帧硬锚定；若同一 Subject 位置在两段绑了不同参考图，末帧的人会被钉到下段别人的
    # 身上 → 成片人物串位（EP06 段5-20 实测 18 处）。 detections here → warn loudly.
    # 只比对两段都出现的 Subject 位置（离场角色跳过）；场景位末帧整帧钉属预期，不比。
    try:
        _flags = [r[3] if len(r) > 3 else False for r in rows]
        _warn = []
        for _i in range(len(rows) - 1):
            if not _flags[_i]:
                continue
            _a = str(rows[_i][2]).split(",") if len(rows[_i]) > 2 else []
            _b = str(rows[_i + 1][2]).split(",") if len(rows[_i + 1]) > 2 else []
            for _pos in range(min(len(_a), len(_b))):
                _pa, _pb = _a[_pos], _b[_pos]
                if _pa and _pb and _pa != _pb:
                    _warn.append("段%d→段%d Subject%d: %s→%s"
                                 % (_i + 1, _i + 2, _pos + 1, _pa, _pb))
        if _warn:
            print("⚠️ [续接主体串位] %d 处：勾了场景续接的相邻镜，同一 Subject 位绑了不同参考图，"
                  "末帧会把上段的人钉到下段别人身上。应从根上修：①正反打/换机位/景别跨档/时间跳"
                  "的镜显式 relay=False 断开续接；②真正要续的镜统一角色 Subject 编号。\n  %s"
                  % (len(_warn), "\n  ".join(_warn)))
    except Exception:
        pass  # 检查失败不影响主流程
    return json.dumps(rows, ensure_ascii=False)


# ------------------------- 工作流组装 -------------------------


def _assert_scene_wiring(wf):
    """把「index 直传真实索引 → 实际场景索引回灌保存与续接」做成提交前硬门。

    2026-12-21 口径（与界面一致）：循环开始 743 的 index 已输出真实场景索引，
    数据解析 1126 的「行索引」直接接 743.index，不再走「生成控制器算索引列表
    → 数据解析查表」老链路。返修填值落到 743.指定序号。
    只写文档挡不住连错线：这里对 API 模板逐键检查，缺一条就拒绝提交。
    """
    checks = (
        ("743.指定序号", wf.get("743", {}).get("inputs", {}).get("指定序号"), "-1"),
        ("1126.行索引", wf.get("1126", {}).get("inputs", {}).get("行索引"), ["743", 1]),
        ("1160.视频序号", wf.get("1160", {}).get("inputs", {}).get("视频序号"), ["1126", 6]),
        ("1155.续接段序号", wf.get("1155", {}).get("inputs", {}).get("续接段序号"), ["1126", 6]),
    )
    bad = [name for name, got, want in checks if got != want]
    # 老查表线必须断开：1126 还在接「指定场景索引列表」就说明模板没同步到新模式
    if "指定场景索引列表" in wf.get("1126", {}).get("inputs", {}):
        bad.append("1126.指定场景索引列表(应断开)")
    if bad:
        raise RuntimeError("指定场景映射链路不完整：%s。请先在根目录工作流接好再提交。" % "、".join(bad))


def _apply_seed(wf, seed=None):
    """随机种子：每次提交生成一个基种子，循环内按镜号递增 → 每镜种子不同。

    seed=None（默认）程序生成随机基种子；显式传整数则固定该基种子（仍每镜+索引递增，可复现）。
    服务端 RandomNoise 里 0 不是随机值，只是固定种子 0，随机必须由本地生成。
    """
    import random as _random
    noise_id = next((k for k, v in wf.items() if v.get("class_type") == "RandomNoise"), None)
    if noise_id is None:
        return
    base = _random.randint(1, 2 ** 31 - 1) if seed is None else int(seed)
    loop_id = next((k for k, v in wf.items()
                    if v.get("class_type") == "FxAiForLoopStart"), None)
    if loop_id is None:
        wf[noise_id]["inputs"]["noise_seed"] = base
        return
    used = {int(k) for k in wf if str(k).isdigit()}
    math_id = str(max(used) + 1)
    while math_id in wf:
        math_id = str(int(math_id) + 1)
    wf[math_id] = {
        "class_type": "FxAiMathInt",
        "inputs": {"a": [loop_id, 1], "b": base, "operation": "add"},
    }
    wf[noise_id]["inputs"]["noise_seed"] = [math_id, 0]
    print("[随机种子] 基种子 %d，循环内按镜号递增（每镜一个种子）" % base, flush=True)


def build_workflow(shots,
                   workflow_path=None,
                   width=1280, height=768, fps=24,
                   audio_mode="系统生成",
                   save_dir="sucai",
                   start_index=0, end_index=-1,
                   single_shot=None,
                   scene_indices=None,
                   segment_duration=None,
                   suppress_subtitles=True,
                   no_humans=False,
                   dynamic_action_check=True,
                   auto_triggers=True,
                   relay_run_limit=_relay.RELAY_RUN_LIMIT,
                   relay_max_run=None,
                   h3_format_gate=True,
                   pattern="dialogue",
                   scene_spec_gate=True,
                   segment_merge_gate=True,
                   shot_number_gate=True,
                   narrative_gate=True,
                   negative_prompt=None,
                   world_constraint=None,
                   min_episode_seconds=None,
                   export_six_prompt=True,
                   ep_dir=None,
                   seed=None,
                   second_pass_drop_keyframes=False):
    '组装短剧生成工作流。\n\nsingle_shot: 只重生成某一个镜头（用户口语"第N个镜头"，1-based）。\n    例如 single_shot=1 表示只重第1个镜头，内部自动设为 开始索引=结束索引=0（0-based）。\n    🔴 产物即整集（2026-12-03 更正）：merger 按**保存目录**把全部段重新合并，单镜渲完后返回的 merged\n    是**整集**（含新镜），直接用 rework_shot 覆盖母版即可，**不需要**本地拼接（详见 06 册「单镜头重生成」）。\n    若 start_index/end_index 已显式指定则 single_shot 被忽略。\n\nscene_indices: 指定生成某几场（1-based，逗号分隔字符串或整数列表，如 "6,2,9" 或 [6,2,9]）。\n    填写后按写明的场景逐个生成，开始索引/结束索引与 single_shot 不参与。\n\npattern: 片型范式（2026-12-13 用户定），决定「受话人在哪、说话人视线该落哪」。\n    · dialogue  对话式（默认）：短剧对手戏，说话人视线必须落在对方脸上；\n    · anchor    直播式：双人主播 / 双人直播，两人面向观众面向镜头，视线各自落在镜头上；\n    · narration 讲解式：单人 / 多人讲解，面向镜头，允许视线落到画面物件。\n    单个 shot 里写 pattern 可覆盖本集默认（一集内可混排对手戏与口播收束镜）。\n    用户原话：「说话人必须看着对方的脸，那是因为两个人在对话。今天这种属于主播直播，\n    双人主播应该面向观众、面向镜头。就是分成不同的类型：对话式的、直播式的、讲解式的。」\n'







    # ---------- 参考图门禁（2026-11-14 固化，硬） ----------
    # 提交渲染前核对每张参考图：① 必须落在本项目 project_def.server_subdir 下；② 服务端存在；
    # ③ 服务端内容与本地 assets 底图 md5 一致。防「别的项目按同名覆盖」造成整集人物错乱
    # （2026-11-14 本系列 000-008 被另一项目素材整体覆盖，整集人物错乱，即此）。
    # 不在任何项目目录内（找不到 project_def）→ 跳过，不影响 MV 等其它调用方。
    _rels = []
    for _s in shots:
        for _r in (_s.get("images") or []):
            if _r:
                _rels.append(_r)
    if _rels:
        _gate_root = ep_dir or os.getcwd()
        if C.project_asset_subdir(_gate_root):
            _bad_rel = verify_project_assets(_gate_root, _rels, quiet=True)
            if _bad_rel:
                raise ValueError(
                    "参考图门禁未通过，拒绝提交渲染（问题 %d 项）：\n  %s\n"
                    "逐条修好后重跑，参考图校验通过才出片。"
                    % (len(_bad_rel), "\n  ".join(_bad_rel)))
            print("[门禁] ✅ 参考图 %d 张：全部在本项目目录内，服务端内容与本地底图一致"
                  % len(set(_rels)))

    # 可选的单集时长校验：默认关闭（本函数是通用入口，别的能力/技能也会走它）。
    # 短剧线路请走 render_episode（默认 min_episode_seconds=60），
    # 或直接传 min_episode_seconds=60 -> 不达标直接抛错，不提交渲染。
    if min_episode_seconds:
        planned = check_episode_duration(shots, min_episode_seconds)
        print("[时长校验] 本集已规划 %ds（下限 %ss / 上限 %ss，达标）" % (planned, min_episode_seconds, MAX_EPISODE_SECONDS))

    # 台词装不装得下（第4轮）：每句要 字数/SPEECH_CHARS_PER_SECOND + SPEECH_BREATH_SECONDS 秒，塞不进它自己的时间轴区间就抛错。
    _speech_bad = audit_shot_speech(shots)
    for msg in _speech_bad:
        print("[台词校验] ✗ %s" % msg)
    if _speech_bad:
        raise ValueError(
            "有 %d 句台词在其时间轴区间里排不下（按 %.1f 字每秒 + %.1fs 气口算）：\n  %s\n"
            "把该句挪到更长的区间，或按 speech_seconds() 重算该段时长。"
            % (len(_speech_bad), SPEECH_CHARS_PER_SECOND, SPEECH_BREATH_SECONDS,
               "\n  ".join(_speech_bad)))

    # 🔴 碎镜合并硬门禁（2026-12-01 用户定，不可绕过）：
    #   单镜 ≤4s 算碎镜；相邻两镜同场景且合计 ≤10s 也必须合并。
    #   合并方式不是「把两句台词塞进一个 [Shot 1]」，而是段内切镜：
    #   `[Shot 2] At MM:SS.mmm, the camera cuts to …`（load_h3_spec.py 03 §5.7.1）。
    if segment_merge_gate:
        check_segment_merge(shots)
        print("[碎镜门禁] ✅ 无 3-4s 碎镜、无「同场景合计 ≤10s」的未合并相邻镜")

    # 镜号连续性硬门禁：no 从 1 起连续、无重复无缺号（合并/删镜后必须重排）
    if shot_number_gate:
        check_shot_numbering(shots)
        print("[镜号门禁] ✅ no 从 1 起连续到 %d，无重复无缺号" % len(shots))

    # H3 六段式提示词格式门禁（2026-11-14 固化，2026-11-23 改为**白名单式** + 六段逐段校验，硬）：
    #   判定方式：每段一份模板结构（白名单），只有整段/整行匹配模板才放行，按白名单判定。
    #   六段齐全有序 / 主体定义白名单身份句（含 <Audio N> 绑定行借号且不重编号）/ 摘要三个必需构件齐全 /
    #   延续分析整行照抄类目模板 /
    #   详细描述两行+主体全称不缩写+仅会开口的主体带 (Sx)+号固定且从 S1 连续+台词带语种 /
    #   整体音效落到具体声音 / 非叙事音乐写出音乐特征或「无」/ 跨段主体一致性。
    #   六段各一个独立校验函数，任一段不合规都单独报错（一段都不空转）。
    #   说话人编号口径（官方 §2.4 / §5.1 / §5.4）：按目标视频里实际开口先后从 S1 连续发号；
    #   号一旦定下整条视频内不变，音频绑定只复用该号、不另发号，没绑音频的说话人照样顺排。
    # 模板唯一事实源：load_drama_spec.py 01（镜头提示词规范）「六段白名单模板」。
    # 文章只写「该怎么做」；以下「不允许的写法」在此拦截，命中即拒绝提交渲染。
    # ---------- 场景清单·先读后写（2026-12-11 用户定，硬门禁） ----------
    # 写任何设计/任何镜头前，程序强制先读该镜场景的登记清单（assets/场景规格/<序号>.json），
    # 再按清单里登记的物件/方位/状态编排——读清单由程序执行、无法跳过，不靠人记得。
    # 无清单 / 清单未经成图核对（verified_at 空）/ 家具无中生有 / 方位擦边写反 → 全部拒绝提交。
    # 只有能定位系列根时才跑（MV 等无 project_def 的调用方跳过）；显式 scene_spec_gate=False 才关。
    if scene_spec_gate:
        try:
            _sr, _ = load_project_def(ep_dir or os.getcwd())
        except Exception:
            _sr = None
        if _sr:
            try:
                import scene_spec as _ss
            except Exception as e:
                raise RuntimeError(
                    "场景清单门禁加载失败（%s）——先读后写是硬性提交前置，门禁加载通过才提交渲染。" % str(e)[:120])
            _sp_bad = _ss.gate_design_from_specs(shots, _sr, verbose=True)
            if _sp_bad:
                raise RuntimeError(
                    "场景清单·先读后写门禁未过（%d 项），校验通过才提交渲染。逐镜先读清单再按清单编排：\n  %s"
                    % (len(_sp_bad), "\n  ".join(str(x) for x in _sp_bad[:20])))

    # fail-closed：门禁模块加载失败即判不通过，只有加载成功才放行。
    if h3_format_gate:
        try:
            from h3_format_gate import enforce_h3_conversion
        except Exception as e:
            raise RuntimeError(
                "H3 六段式格式门禁加载失败（%s）——门禁是硬性提交前置，门禁通过才提交渲染。"
                "检查 %s/h3_format_gate.py"
                % (str(e)[:120], os.path.join(SKILL_DIR, "..", "fxai-h3-video-prompt")))
        # 🔴 角色名 / 称呼全局硬拦（2026-11-30 用户定）：项目角色真名从项目配置读入，
        # 门禁模块本身不硬编码任何项目的角色名；<d> 台词内按真值保留。
        _forbidden_names = None
        try:
            _proj_cfg = os.path.join(ep_dir or os.getcwd(), "_fxai_project.json")
            if os.path.isfile(_proj_cfg):
                with open(_proj_cfg, encoding="utf-8") as _f:
                    _cfg = json.load(_f)
                _forbidden_names = _cfg.get("names") or _cfg.get("角色名")
        except Exception:
            _forbidden_names = None
        _reg_root = ep_dir or os.getcwd()
        _fmt_bad = enforce_h3_conversion(shots, project=_reg_root,
                                         profile="drama", short_drama=True,
                                         require_review=False,
                                         forbidden_names=_forbidden_names,
                                         pattern=pattern, registry_root=_reg_root)
        for msg in _fmt_bad:
            print("[格式门禁] ✗ %s" % msg)
        if _fmt_bad:
            raise ValueError(
                "有 %d 处提示词格式违规（六段逐段校验：主体定义、摘要、延续分析、详细描述、"
                "整体音效、非叙事音乐各段合规后才提交）：\n  %s\n"
                "改完再提交渲染。"
                % (len(_fmt_bad), "\n  ".join(_fmt_bad)))

    # 🔴 叙事连贯性门禁（2026-12-07 整集定 / 2026-12-11 返修细化，硬）：单镜全绿不等于接起来对。
    #   整片：跑全量 audit_episode。
    #   返修（single_shot/scene_indices 非空）：须跑返修门禁——返修镜必须与前/后镜衔接连贯
    #   （用户 EP10 镜8 三轮返修根因：只看本镜、没比对镜7/镜9，律师/书禾凭空消失）。
    #   改跑 audit_rework_continuity：只查返修镜及其接缝 + 同场景前后镜人物在场一致性，
    #   整集历史欠账不涉及返修镜的不挡路。显式 narrative_gate=False 才整段跳过。
    if narrative_gate:
        try:
            import narrative_gate as _ng
        except Exception as e:
            raise RuntimeError(
                "叙事连贯性门禁加载失败（%s）——门禁是硬性提交前置，门禁通过才提交渲染。"
                % str(e)[:120])
        _rework_nums = None
        if single_shot is not None:
            _rework_nums = [int(single_shot)]
        elif scene_indices is not None:
            _rework_nums = [int(x) for x in _rework.parse_scene_order(scene_indices)]
        if _rework_nums is None:
            _ng_bad = _ng.audit_episode(
                shots, ep_dir or os.getcwd(),
                # 项目可覆盖角色功能锚点（谁栽赃/谁举报/谁举证），不覆盖则用全剧默认值
                role_functions=None, cast_map=None)
            _ng_scope = "叙事连贯性"
        else:
            # 强制导出前后镜衔接对照（用户 2026-12-11 定：返修必须结合前后镜）
            print("[返修前后镜对照]\n" + _ng.rework_context_report(shots, _rework_nums))
            _ng_bad = _ng.audit_rework_continuity(
                shots, _rework_nums, ep_dir or os.getcwd(),
                role_functions=None, cast_map=None)
            _ng_scope = "返修前后镜衔接"
        for msg in _ng_bad:
            print("[%s] ✗ %s" % (_ng_scope, msg))
        if _ng_bad:
            raise ValueError(
                "有 %d 处%s不连贯，拒绝提交渲染：\n  %s\n"
                "逐条修好后重跑：返修镜须与前后镜人物在场一致、续接断开写 relay_reason、"
                "道具状态补交代，角色串位改回功能锚定。"
                % (len(_ng_bad), _ng_scope, "\n  ".join(_ng_bad)))
        print("[%s] ✅ 无无据续接断裂 / 续接镜人物突变 / 道具状态突变 / 点名缺席 / 角色功能串位；"
              "上方前后镜对照须人工核对人物/站位/道具" % _ng_scope)

    require_comfyui()
    wf = json.load(open(workflow_path or DEFAULT_WORKFLOW, encoding="utf-8"))

    _apply_seed(wf, seed)
    if second_pass_drop_keyframes:
        for v in wf.values():
            if v.get("class_type") == "FxAiMiniMaxResampleCond":
                v.setdefault("inputs", {})["剥离K帧"] = True
        print("[二采K帧] 已开启剥离，文本与参考图/音频保留", flush=True)

    # 单镜头重生成：开始=结束=同一索引（0-based）
    if single_shot is not None:
        idx = int(single_shot) - 1
        start_index = idx
        end_index = idx

    # 指定生成某几场：先校验 1 基场景号，再检查模板映射链路，任一不过拒绝提交。
    if scene_indices is not None:
        nums = _rework.validate_scene_indices(scene_indices, total=len(shots))
        _assert_scene_wiring(wf)
        # 2026-12-21 口径：指定序号填到循环开始 743（index 输出真实索引），
        # 不再填生成控制器 993 的「指定场景序号」（老查表链路已退役）。
        wf["743"]["inputs"]["指定序号"] = ",".join(map(str, nums))

    # 1) 多场景数据（suppress_subtitles 在每条提示词末尾追加「画面字幕排除」约束；
    # no_humans 在宠物/动物版时追加"画面只出现动物"约束；
    # auto_triggers 给打斗镜自动挂触发词（camera motion / prfight2…）到「详细描述」第一行）
    wf["1130"]["inputs"]["lines_data"] = build_lines_data(
        shots, suppress_subtitles=suppress_subtitles, no_humans=no_humans,
        dynamic_action_check=dynamic_action_check, world_constraint=world_constraint,
        auto_triggers=auto_triggers, relay_run_limit=relay_run_limit,
        relay_max_run=relay_max_run,
        allow_audio=str(audio_mode or "系统生成") != "系统生成")

    # 2) 生成控制器：尺寸/帧率 + 结束索引=-1（核心）
    # 视频最大边长封顶：全局配置 video_max_edge（默认 1300），经公共层 C.MAX_EDGE 统一。
    # 所有视频管线共用这一个上限，按上限规格提交（长边 1920 是 1300 的 2.2 倍像素量，
    # 16G 卡会巨慢且可能炸片）。按长边等比缩放 + 对齐基数下取整，保持宽高比不变。
    _cap = int(getattr(C, "MAX_EDGE", 1300))
    if max(int(width), int(height)) > _cap:
        _scale = _cap / float(max(int(width), int(height)))
        width, height = int(int(width) * _scale), int(int(height) * _scale)
        _base = int(wf["993"]["inputs"].get("长宽对齐基数", 32) or 32)
        width = max(_base, (int(width) // _base) * _base)
        height = max(_base, (int(height) // _base) * _base)
        print("[分辨率封顶] 视频最大边长 %d，等比缩放后 %d×%d" % (_cap, width, height))
    ctl = wf["993"]["inputs"]
    ctl["宽度"] = width
    ctl["高度"] = height
    ctl["帧率"] = fps
    ctl["开始索引"] = start_index
    ctl["结束索引"] = end_index   # -1 = 跑完全部分段，不截断
    # 🔴 循环起点同步（2026-12-23 修）：FxAiForLoopStart 的 initial_value1 只是透传变量，
    # 真正决定首轮索引的是 743.start_index；模板默认写死 0，只改 993.开始索引会从第 1 镜重跑。
    if "743" in wf and "start_index" in wf["743"].get("inputs", {}):
        wf["743"]["inputs"]["start_index"] = start_index
    if segment_duration is not None:
        ctl["场景分段时长"] = float(segment_duration)   # 不给则保留模板默认的 lines_data 联动

    # 3) 音频模式（宠物/卡通=系统生成，真人=音色参考/原音频）
    if audio_mode:
        wf["1155"]["inputs"]["音频模式"] = audio_mode

    # 4) 负面提示词：尽力注入到视频生成节点（模板暴露负面字段才生效；否则靠摘要末句抑制）
    if negative_prompt:
        ok = _inject_negative_prompt(wf, negative_prompt)
        if not ok:
            print("⚠️ 当前工作流 1155 节点未暴露负面提示词字段，已退回用「摘要末句」抑制字幕。"
                  "如需原生负面提示词，请在工作流里手动加一个负面输入框。")

    # 5) 保存目录
    wf["1160"]["inputs"]["保存目录"] = save_dir

    # 6) 每集必交付：六段式提示词组装完成即落盘，不留到事后补
    if export_six_prompt:
        _export_six_prompt(shots, ep_dir=ep_dir or _caller_ep_dir(),
                           world_constraint=world_constraint,
                           width=width, height=height, audio_mode=audio_mode)
    return wf


def _caller_ep_dir():
    """自动定位「集目录」：沿调用栈找第一个不是本模块、且带剧集特征文件的目录。

    集目录特征：`assets_map.json` / `完整分镜脚本.md` / `project_def.json` 任一存在。
    非剧集调用（如纯 MV）基本不会命中，命中不了就静默跳过导出。
    """
    mine = os.path.dirname(os.path.abspath(__file__))
    try:
        f = sys._getframe()
        for _ in range(40):
            f = f.f_back
            if f is None:
                break
            path = f.f_code.co_filename
            if not path or path.startswith("<"):
                continue
            d = os.path.dirname(os.path.abspath(path))
            if d == mine:
                continue
            for probe in ("assets_map.json", "完整分镜脚本.md", "project_def.json"):
                if os.path.isfile(os.path.join(d, probe)):
                    return d
    except Exception:
        pass
    return None


def _export_six_prompt(shots, ep_dir, world_constraint="", width=1280, height=768,
                       audio_mode="系统生成"):
    """按文件索引逻辑名 `六段式提示词.md` 写物理名（每集必交付项，失败只告警不拦渲染）。"""
    if not ep_dir:
        return None
    try:
        sys.path.insert(0, SKILL_DIR)
        import export_shot_prompts as EXP
        out = EXP.export_md(shots, ep_dir, w1=world_constraint or "",
                            width=width, height=height, audio_mode=audio_mode)
        total = sum(float(s["duration"]) for s in shots)
        print("[六段式] 已导出 %d 镜 / %g 秒 -> %s" % (len(shots), total, out), flush=True)
        return out
    except Exception as e:
        print("[六段式] 导出失败（不拦渲染）：%r" % (e,), flush=True)
        return None


# ------------------------- 提交与产物查询 -------------------------
def _shot_query_mod():
    """载入公共层分镜进度查询（fxai-workflow/shot_query.py），失败返回 None。"""
    import importlib.util
    path = os.path.join(SKILL_DIR, "..", "fxai-workflow", "shot_query.py")
    path = os.path.abspath(path)
    if not os.path.exists(path):
        return None
    try:
        spec = importlib.util.spec_from_file_location("fxai_shot_query", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    except Exception:
        return None


def submit_workflow(wf):
    # 短剧这条提交链上的任务全是视频生成：提交前走公共显存门禁（清上一轮残留模型）。
    # 判据唯一实现在 fxai-standard/scripts/check_gpu_gate.py，这里只调公共层封装 comfy_client.gpu_gate()，
    # 不在短剧里复制第二份。生图/配乐等其它技能各自走 comfy_client 的 kind 分流，不受此处影响。
    C.gpu_gate(url=COMFY, tag="短剧")
    data = json.dumps({"prompt": wf}).encode("utf-8")
    req = urllib.request.Request(
        COMFY + "/prompt", data=data, headers={"Content-Type": "application/json"}
    )
    r = json.load(urllib.request.urlopen(req, timeout=60))
    pid = r.get("prompt_id")
    # 提交即落工作流快照：/history 是内存态，服务重启后查不回来，断线续跑靠这份快照
    if pid:
        try:
            sq = _shot_query_mod()
            if sq is not None:
                p = sq.save_snapshot(pid, wf, server=COMFY)
                print("[快照] 已存工作流快照（供 resume 续跑）:", p, flush=True)
        except Exception as e:
            print("[快照] 写入失败（不拦提交）: %r" % (e,), flush=True)
    return pid


def _relay_http(path, payload=None, method="GET", timeout=30):
    """调 ComfyUI 服务端 /fxai/scene-relay/* 接口；抽帧与 PT 落盘全在服务端，本地不碰磁盘。

    单独一层是为了测试可 mock，且与 query_task_result_raw 的 HTTP 口径一致。
    """
    url = COMFY + path
    if method == "POST":
        data = json.dumps(payload or {}).encode("utf-8")
        req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    else:
        req = urllib.request.Request(url)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


def delete_relay(seg):
    """删某段续接接点（全程走接口，幂等）。
    seg = 读端段号，对应服务端 scene_relay/<seg>.pt。返回接口结果 dict。
    """
    return _relay_http("/fxai/scene-relay/delete", {"seg": int(seg)}, method="POST")


def ensure_relay_for_rework(shots, mode, seg, save_dir="sucai", force=False):
    """返修提交前补续接接点（全程服务端接口）。

    只在「指定场景(不连续)」模式触发：那段的上一段不在本次提交里生成，接点可能缺失。
    连续区间 / 续跑 / 单镜 / 整片不触发——上一段在同一次提交里，接点由保存节点自然写入。

    seg 是读端段号（0 起）。有接点且 seg 配对正确就跳过；否则从服务端上一段成片
    `fxai/video/<save_dir>/<seg-1 补零3位>.mp4` 造接点。force=True 无条件重建。

    返回 dict：action = not_applicable / no_prev / skipped / created / rebuilt。
    """
    seg = int(seg)
    if mode != "指定场景(不连续)":
        return {"action": "not_applicable", "seg": seg, "mode": mode}
    # 🔴 死规矩（2026-12-09 EP09 镜16）：本镜显式断开续接（relay=False）时保持断开，补接点即拦。
    # 判据：无条件补接点会覆盖提示词里 relay=False 的断开设定——
    # 读端把上一镜末帧（人物可能画错）钉成第 0 帧，成片出现「三个女子 / 母亲没出现」。
    # 提示词写着断开却仍然续接，就是这里漏判。显式断开优先于补接点。
    try:
        _cur = shots[seg] if 0 <= seg < len(shots) else None
        if _cur is not None and _relay.explicit_flag(_cur) is False:
            print("[凤希AI] 返修续接：第 %d 段提示词显式断开（relay=False），跳过补接点" % (seg + 1), flush=True)
            return {"action": "not_applicable", "seg": seg, "mode": mode, "reason": "relay_false"}
    except Exception:
        pass
    if seg <= 0:
        return {"action": "no_prev", "seg": seg, "mode": mode}

    try:
        st = _relay_http("/fxai/scene-relay/status?seg=%d" % seg)
        meta = st.get("relay") or {}
        exists = bool(st.get("exists")) and int(meta.get("seg") or -1) == seg
        if exists and not force:
            print("[凤希AI] 返修续接：第 %d 段接点已存在，跳过（要重建加 force）" % (seg + 1), flush=True)
            return {"action": "skipped", "seg": seg, "relay": meta}
        prev = "fxai/video/%s/%03d.mp4" % (str(save_dir).strip("/"), seg - 1)
        res = _relay_http("/fxai/scene-relay/ensure",
                          {"seg": seg, "video": prev, "force": bool(force)}, method="POST")
        action = res.get("action") or ("rebuilt" if exists else "created")
        print("[凤希AI] 返修续接：第 %d 段接点 %s（来自 %s）"
              % (seg + 1, action, prev), flush=True)
        return {"action": action, "seg": seg, "source": prev, "relay": res.get("relay")}
    except Exception as e:
        raise RuntimeError("返修续接接点自动补齐失败（服务端 /fxai/scene-relay）：%s: %s"
                           % (type(e).__name__, e))


def submit_rework(shots, *, scenes=None, start_index=None, end_index=-1,
                  resume_from=None, single_shot=None, relay_force=False, **build_kw):
    """统一提交入口：程序判跑法并走对应通道，调用方不用自己选。

    scenes="6,2,9" → 不连续→指定场景通道；scenes="5,6,7" → 连成一段→连续通道；
    start_index/end_index → 连续通道；resume_from → 从断点往后；single_shot → 单镜。
    多个跑法参数同时给直接拒绝。返回 (pid, plan)。
    """
    picked = [name for name, v in (("scenes", scenes), ("start_index", start_index),
                                   ("resume_from", resume_from), ("single_shot", single_shot))
              if v is not None]
    if len(picked) > 1:
        raise ValueError("跑法参数互斥，只能给一个：%s" % "、".join(picked))

    if single_shot is not None:
        n = int(single_shot) - 1
        plan = {"mode": "单镜头", "scenes": [], "scene_arg": "",
                "start_index": n, "end_index": n, "one_submission": True}
        kw = dict(build_kw, single_shot=single_shot)
    else:
        plan = _rework.plan_mode(scenes=scenes, start_index=start_index,
                                 end_index=end_index, resume_from=resume_from)
        if plan["mode"] == "指定场景(不连续)":
            kw = dict(build_kw, scene_indices=plan["scenes"])
        else:
            kw = dict(build_kw, start_index=plan["start_index"], end_index=plan["end_index"])

    detail = ("第%s场" % "、".join(map(str, plan["scenes"])) if plan["scenes"]
              else "索引%d~%s" % (plan["start_index"], plan["end_index"]))
    print("[提交门禁] 跑法=%s（%s），一次提交" % (plan["mode"], detail), flush=True)

    # 🔴 返修续接自动补齐（只在指定场景不连续时）：这些场次的上一段不在本次提交里，
    # 若该段需要续接而接点缺失，先让服务端从已有成片造 PT，再提交本场生成。
    if plan["mode"] == "指定场景(不连续)":
        save_dir = build_kw.get("save_dir", "sucai")
        for s in plan["scenes"]:
            seg = int(s) - 1                       # 1 基场景号 → 读端 0 起段号
            ensure_relay_for_rework(shots, plan["mode"], seg, save_dir=save_dir, force=relay_force)

    return submit_workflow(build_workflow(shots, **kw)), plan


def query_task_result_raw(prompt_id, timeout=30):
    """单次查询 /fxai/tasks/result（fxai-toolkit 节点不写 /history，结果存服务器任务库）。"""
    url = COMFY + "/fxai/tasks/result"
    body = json.dumps({"prompt_ids": prompt_id}).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=timeout))


def _find_merged(obj):
    """递归在任务结果里找包含 merged 目录名的路径（=最终合并片）。"""
    if isinstance(obj, str):
        return obj if "merged" in obj else None
    if isinstance(obj, dict):
        for v in obj.values():
            r = _find_merged(v)
            if r:
                return r
    if isinstance(obj, list):
        for v in obj:
            r = _find_merged(v)
            if r:
                return r
    return None


# 等待过程默认**安静**：进度只在记录里，不往对话/终端刷；要实时看就置 True。
WAIT_VERBOSE = False


def wait_for_merged(prompt_id, timeout=None, poll=20):
    """等整集渲染+合并完成，返回 merged 路径（None=未拿到终态）。

    🔴 timeout=None 或 0 = **无限等终态**（默认）；只有显式正数才限时（排障/测试用）。
    终态没来就一直等，不因为挂钟时间到而把仍在渲染的任务判失败。

    优先走全局广播监听（技能 fxai-comfyui-watcher）：逐镜打印「第 N/M 个场景开始/已生成」，
    完成事件一到就返回；监听起不来或异常时回落到结果表轮询。
    """
    w = _load_watcher()
    if w is not None:
        try:
            lis = w.Listener(COMFY)
            if WAIT_VERBOSE:
                print("[短剧] 广播监听已连上 %s（clientId=%s）" % (COMFY, lis.cid), flush=True)
            try:
                t = lis.wait(prompt_id, timeout=timeout, verbose=WAIT_VERBOSE, tag="短剧",
                             idle_fallback=90)
            finally:
                lis.close()
            if t and t.get("status") == "success":
                for _ in range(4):                      # 完成后取一次 url 令牌
                    try:
                        path = _find_merged(query_task_result_raw(prompt_id))
                    except Exception:
                        path = None
                    if path:
                        return path
                    time.sleep(4)
                return None
            if t and t.get("status") in ("error", "interrupted"):
                print("[短剧] 任务未成功：%s" % (t.get("error") or t.get("status")), flush=True)
                return None
        except Exception as e:
            print("[短剧] 广播监听起不来，回落轮询：%r" % (e,), flush=True)
    t0 = time.time()
    while (timeout is None or timeout <= 0) or (time.time() - t0 < timeout):
        try:
            path = _find_merged(query_task_result_raw(prompt_id))
            if path:
                return path
        except Exception:
            pass
        time.sleep(poll)
    return None


def gen_episode(shots, **kw):
    """组装+提交+等待合并完成，返回 (prompt_id, merged路径)。"""
    wf = build_workflow(shots, **kw)
    pid = submit_workflow(wf)
    print("提交 prompt_id:", pid, flush=True)
    res = wait_for_merged(pid)
    return pid, res


# ------------------------- 后期字幕烧录（复用 fxai-lyric-subtitle 技能） -------------------------
def _lyric_subtitle_script():
    """定位 fxai-lyric-subtitle 技能的烧录脚本（与 fxai-short-drama 同级的 skills 目录下）。"""
    if os.environ.get("LYRIC_SUBTITLE_SCRIPT"):
        return os.environ["LYRIC_SUBTITLE_SCRIPT"]
    cands = [
        os.path.join(SKILL_DIR, "..", "fxai-lyric-subtitle", "scripts", "gen_lyric_subtitle.py"),
        os.path.join(SKILL_DIR, "..", "..", "fxai-lyric-subtitle", "scripts", "gen_lyric_subtitle.py"),
    ]
    for c in cands:
        if os.path.exists(c):
            return os.path.abspath(c)
    return None


def burn_subtitles(merged_mp4, script_txt,
                   out_name=None, out_dir=None,
                   karaoke=False, no_burn=False,
                   python_exe=None, transcript=None):
    '\n后期给成片烧录字幕（MV 同款方案，最稳）。\n\n流程（委托 fxai-lyric-subtitle 技能脚本）：\n  抽音轨 → whisper 提时间戳 → 与我们的台词做强制对齐（显示文字一律用我们的台词，ASR 只给时间戳）\n  → 生成 SRT/ASS → (可选) ffmpeg(libass) 烧录。\n\n关键：显示的字幕文字 = 我们的台词 script_txt（不会用 ASR 识别错的字）；\n同时输出 _alignment_record.json（每行 {lyric:我们的词, whisper:模型听到的}），\n方便后期人工对照挑错别字。\n\n参数：\n  merged_mp4 : H3 生成的合并成片（画面应已无字幕）\n  script_txt : 台词文本路径，每行一句（按对话顺序，与音频对齐）\n  out_name   : 输出名（默认 <原文件名>_sub）\n  out_dir    : 输出目录（默认与成片同目录）\n  karaoke    : 是否做平均卡拉OK变色（默认 False=普通字幕）\n  no_burn    : 只生成 SRT/ASS 不烧录\n  transcript : 已有 whisper 分段文件可跳过识别\n返回：烧录后视频路径（no_burn 时返回 .ass 路径）。\n依赖：fxai-lyric-subtitle 技能 + 凤希AI伴侣的 whisper / 带 libass 的 ffmpeg（见其 config.json）。\n'





















    script = _lyric_subtitle_script()
    if not script:
        raise RuntimeError("找不到 fxai-lyric-subtitle 技能脚本，无法烧录字幕。"
                           "请确认已安装该技能，或用环境变量 LYRIC_SUBTITLE_SCRIPT 指定路径。")
    if not os.path.exists(script_txt):
        raise FileNotFoundError("台词文本不存在: " + script_txt)
    py = python_exe or sys.executable
    out_dir = out_dir or os.path.dirname(os.path.abspath(merged_mp4))
    out_name = out_name or (os.path.splitext(os.path.basename(merged_mp4))[0] + "_sub")
    cmd = [py, script, "--video", merged_mp4, "--lyrics", script_txt,
           "--out-dir", out_dir, "--out-name", out_name]
    if karaoke:
        cmd.append("--karaoke")
    if no_burn:
        cmd.append("--no-burn")
    if transcript:
        cmd += ["--transcript", transcript]
    print("▶ 烧录字幕:", " ".join(cmd), flush=True)
    subprocess.run(cmd, check=True)
    if no_burn:
        return os.path.join(out_dir, out_name + ".ass")
    return os.path.join(out_dir, out_name + ".mp4")


# ------------------------- 提交骨架（写 pid + 写 manifest） -------------------------
def render_episode(project_root, ep, shots, **kw):
    """组装+提交+等待合并+写 ep{N}_pid.txt + 写回 manifest。返回 (pid, merged)。
    world_constraint 默认从本系列 project_def.json 的 world_constraint 字段自动取（全动物世界观句），
    也可在 kw 里显式覆盖。
    """
    kw.setdefault("world_constraint", (load_project_def(project_root)[1] or {}).get("world_constraint"))
    # 短剧线路默认卡单集时长下限（60 秒），规划阶段就拦。
    kw.setdefault("min_episode_seconds", MIN_EPISODE_SECONDS)
    wf = build_workflow(shots, **kw)
    pid = submit_workflow(wf)
    pid_file = os.path.join(project_root, f"ep{ep}_pid.txt")
    with open(pid_file, "w", encoding="utf-8") as f:
        f.write(pid)
    print("提交 prompt_id:", pid, "->", pid_file, flush=True)
    merged = wait_for_merged(pid)
    if merged:
        # 2026-12-04 固化：出片后第一时间走技能固定落盘入口，回写令牌后立刻下载落盘。
        acceptance_raw(project_root, ep, pid=pid)
    _write_ep_manifest(project_root, ep, pid, merged)
    return pid, merged


def _write_ep_manifest(project_root, ep, pid, merged):
    mpath = os.path.join(project_root, "scenes_manifest.json")
    m = json.load(open(mpath, encoding="utf-8")) if os.path.exists(mpath) else {}
    m[f"ep{ep}_prompt_id"] = pid
    m["merged_url"] = merged or ""
    m["updated"] = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    json.dump(m, open(mpath, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"[归档] {mpath} 已更新（ep{ep}_prompt_id / merged_url）")


# ------------------------- 验收+烧录 SOP（短剧：镜头锚定对齐，不依赖 MV 三段式补齐） -------------------------
# ffmpeg/ffprobe 基准：以软件安装目录（fxai_global.json software_install_dir）为准，
# 不读可能指向目录的环境变量（目录会让 subprocess 报 WinError 5）。
# 候选优先级：全局配置 fxai_global.json 的 ffmpeg_path/ffprobe_path（真实文件）
#             > env FFMPEG_PATH/FFPROBE_PATH（仅当是真实文件，目录直接忽略）
#             > software_install_dir/ffmpeg/<name>
def _global_cfg():
    '软件安装/数据目录等同全局配置，直接复用模块顶部已加载的那一份，只读一次文件。'
    return _CFG


_GLOBAL = _global_cfg()


def _software_install_dir():
    return _CFG.get("software_install_dir") or _GLOBAL.get("software_install_dir") or ""


def _resolve_bin(name):
    '在候选路径里返回第一个真实存在的可执行文件；忽略指向目录/不存在的 env 覆盖。'
    env_key = "FFMPEG_PATH" if name == "ffmpeg.exe" else "FFPROBE_PATH"
    cfg_key = "ffmpeg_path" if name == "ffmpeg.exe" else "ffprobe_path"
    cands = []
    sid = _software_install_dir()
    if sid:
        cands.append(os.path.join(sid, "ffmpeg", name))
    # env 覆盖：仅当是真实文件才采用（过滤指向目录的 FFMPEG_PATH，防 WinError 5）
    env = os.environ.get(env_key)
    if env and os.path.isfile(env):
        cands.insert(0, env)
    # 全局配置显式指定（真实文件才采用）
    cfgp = _CFG.get(cfg_key)
    if cfgp and os.path.isfile(cfgp):
        cands.insert(0, cfgp)
    for c in cands:
        if c and os.path.isfile(c):
            return c
    return cands[0] if cands else name


def _ffmpeg_path():
    return _resolve_bin("ffmpeg.exe")


def _ffprobe_path():
    return _resolve_bin("ffprobe.exe")


# ---- 字幕固定字号（唯一真相源：fxai-common/subtitle_style.py）----
# 横屏按宽区间 32/36 / 竖屏按画面宽区间 ≤960→32 / >960→40 离散档；ASS 表头、字号、PlayRes 全由公共模块生成。
# 旧写法 SRT + force_style='FontSize=NN' 已作废（SRT 无 PlayRes，libass 按 288 基准放大）。
SUBTITLE_FIXED_SIZE = _sub_style.SUBTITLE_FIXED_SIZE
SUBTITLE_STYLE = None  # 仅兼容旧调用签名；传任意值都忽略，字号一律取公共模块固定档


def fetch_merged_url(pid):
    """按 prompt_id 查任务结果，返回 merged 令牌（含 'merged' 的路径字符串）。"""
    res = query_task_result_raw(pid)
    return _find_merged(res) or ""


def verify_video(raw):
    """ffprobe 验收：返回 (时长秒 float, 有音轨 bool)。"""
    ffprobe = _ffprobe_path()
    dur = subprocess.check_output(
        [ffprobe, "-v", "error", "-show_entries", "format=duration",
         "-of", "default=nw=1:nk=1", raw]).decode().strip()
    streams = subprocess.check_output(
        [ffprobe, "-v", "error", "-show_entries", "stream=codec_type",
         "-of", "csv=p=0", raw]).decode().split()
    print(f"[验收] 时长={dur}s  视频={'video' in streams} 音频={'audio' in streams}")
    return float(dur), "audio" in streams


def probe_video_size(raw):
    """读成片实际分辨率，返回 (宽, 高)。命名中的分辨率以成片实测为准，不用 project_def.canvas 目标规格。"""
    ffprobe = _ffprobe_path()
    out = subprocess.check_output(
        [ffprobe, "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=width,height", "-of", "csv=p=0", raw]
    ).decode().strip().splitlines()[0]
    w, h = [int(x) for x in out.split(",")[:2]]
    return w, h


def extract_audio(raw, out):
    subprocess.run([_ffmpeg_path(), "-y", "-i", raw, "-vn",
                    "-acodec", "pcm_s16le", "-ar", "44100", "-ac", "1", out], check=True)
    print(f"[验收] 音轨已抽 -> {out}")


def _srt2ass_script():
    """定位 fxai-lyric-subtitle/scripts/srt2ass.py（SRT→ASS 固定档转换）。"""
    p = os.path.join(os.path.dirname(SKILL_DIR), "fxai-lyric-subtitle", "scripts", "srt2ass.py")
    if not os.path.isfile(p):
        raise RuntimeError("找不到 srt2ass.py，无法按固定字号转换字幕：" + p)
    return p


def _video_w_h(path):
    """ffprobe 读视频真实宽高，返回 (w, h)；ASS 的 PlayRes 必须等于它。"""
    probe = _resolve_bin("ffprobe.exe")
    out = subprocess.check_output(
        [probe, "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=width,height", "-of", "csv=p=0", path]).decode().strip()
    w, h = [int(x) for x in out.split(",")[:2]]
    return w, h


def srt_to_fixed_ass(srt, video, out_ass=None):
    """SRT → ASS，PlayRes = 视频真实分辨率，字号取离散档横屏按宽区间 32/36、竖屏按宽区间 32/40（不按比例）。

    这是字幕字号的唯一入口：任何烧录前都必须先过这里，字号只从离散档位取。
    返回 (ass_path, fontsize)。
    """
    script = _srt2ass_script()
    w, h = _video_w_h(video)
    land = w >= h
    size = "%dx%d" % (w, h)
    out_ass = out_ass or os.path.splitext(srt)[0] + ".ass"
    # 短剧沿用白字黑边预设；字号/PlayRes 与 MV、SRT 同标准，由公共模块写死。
    subprocess.run([sys.executable, script, srt, out_ass, "--size", size,
                    "--style", "white"], check=True)
    txt = open(out_ass, encoding="utf-8").read()
    fs = _sub_style.assert_fixed_header(txt, w, h)
    print(f"[字幕字号] 固定档 {fs}（{'横屏' if land else '竖屏'}）｜PlayRes {size}｜不按比例")
    return out_ass, fs


def burn_subtitles_local(raw, srt, out, style=None, denoise=False):
    """libass 烧录（字幕字号只取固定档，按分辨率比例缩放即拦）。

    流程：SRT → ASS（PlayRes=真实分辨率，字号横屏按宽区间 32/36、竖屏按宽区间 32/40）→ 烧 ASS。
    ASS 与输出同目录 + cwd=输出目录 + 文件名相对，规避 Windows 盘符冒号被当滤镜分隔符。
    style 参数保留仅为兼容旧调用，已忽略（旧 SRT+force_style 是比例缩放根因，已作废）。
    denoise=True 时叠加轻度去噪（视频 hqdn3d + 音频 afftdn）。
    """
    ass_path, _fs = srt_to_fixed_ass(srt, raw, os.path.splitext(out)[0] + ".ass")
    ass_name = os.path.basename(ass_path)
    vf = f"subtitles=filename={ass_name}"          # ASS 自带 PlayRes，force_style 已弃用
    if denoise:
        vf += ",hqdn3d=2:1:3:3"
    cmd = [_ffmpeg_path(), "-y", "-i", raw,
           "-vf", vf] + _venc.delivery_venc(audio_copy=False, audio_bps=192000) + [out]
    if denoise:
        cmd += ["-af", "afftdn=n=12"]
    subprocess.run(cmd, check=True, cwd=os.path.dirname(os.path.abspath(out)))
    print(f"[烧录] 完成 -> {out}" + ("（已叠加去噪）" if denoise else ""))


def enforce_subtitle_limits(srt_path, max_sec=None, max_chars=None, min_sec=0.6):
    """🔴 字幕单条上限门禁：

    竖屏 4.0 秒 / 16 字，横屏 6.0 秒 / 24 字（fxai-lyric-subtitle.SKILL.md 的唯一真相源）。
    长句委托 split_for_subtitle 按字数切分，时间按字数比例分配；字数少但原句长的条按语义
    中点递归二分，直到全片合规。幂等：已合规的 SRT 原样保留。写盘前自检，超限直接抛错不落盘。
    """
    _lyric = os.path.join(os.path.dirname(SKILL_DIR), "fxai-lyric-subtitle", "scripts")
    if _lyric not in sys.path:
        sys.path.insert(0, _lyric)
    from gen_lyric_subtitle import split_for_subtitle  # noqa: WPS433（延迟导入，防技能缺失时全模块不可用）

    sec, mcs = (float(max_sec), int(max_chars)) if (max_sec and max_chars) else (4.0, 16)

    def _t(x):
        h, m, s = x.strip().replace(",", ".").split(":")
        return int(h) * 3600 + int(m) * 60 + float(s)

    def _fmt(x):
        h = int(x // 3600)
        m = int((x % 3600) // 60)
        s = x - h * 3600 - m * 60
        return ("%02d:%02d:%06.3f" % (h, m, s)).replace(".", ",")

    txt = open(srt_path, encoding="utf-8").read().strip()
    segs = []
    for block in txt.split("\n\n"):
        lines = [l for l in block.strip().split("\n") if l.strip()]
        if len(lines) < 3:
            continue
        a, z = lines[1].split("-->")
        segs.append((_t(a), _t(z), "".join(lines[2:])))
    if not segs:
        raise RuntimeError("[字幕门禁] SRT 为空：" + srt_path)

    cut = split_for_subtitle(segs, max_sec=sec, max_chars=mcs)

    def _bisect(items):
        out = []
        for a, b, c in items:
            d = b - a
            n = len(c)
            if d <= sec + 1e-6 or n < 2:
                out.append((a, b, c))
                continue
            best = None
            for k in range(1, n):
                t = a + d * k / n
                if t - a <= sec + 1e-6 and b - t <= sec + 1e-6 and t - a >= min_sec and b - t >= min_sec:
                    # 优先在语义停顿处切，其次靠近字数中点
                    cand = (0 if c[k - 1] in "，。！？、；： " else 1, abs(k - n / 2.0), k, t)
                    if best is None or cand < best:
                        best = cand
            if best is None:
                out.append((a, b, c))  # 无法再切（条本身≤min_sec 的极端情况），交给下方自检报错
                continue
            k, t = best[2], best[3]
            out += _bisect([(a, t, c[:k]), (t, b, c[k:])])
        return out

    fixed = _bisect([(a, b, c) for a, b, c, _ in cut])
    bad = []
    for i, (a, b, c) in enumerate(fixed, 1):
        if b - a > sec + 1e-6:
            bad.append("第%d条 %.2fs 超 %.1fs：%s" % (i, b - a, sec, c[:16]))
        if b - a < min_sec - 1e-6:
            bad.append("第%d条 %.2fs 不足 %.1fs：%s" % (i, b - a, min_sec, c[:16]))
        if len(c) > mcs:
            bad.append("第%d条 %d字 超 %d字：%s" % (i, len(c), mcs, c[:16]))
        if i > 1 and a < fixed[i - 2][1] - 1e-6:
            bad.append("第%d条与前条重叠" % i)
    if bad:
        raise RuntimeError("[字幕门禁] 切分后仍不合格，拒绝烧录：\n  " + "\n  ".join(bad))
    body = "\n\n".join("%d\n%s --> %s\n%s" % (i, _fmt(a), _fmt(b), c)
                       for i, (a, b, c) in enumerate(fixed, 1)) + "\n"
    changed = len(fixed) != len(segs)
    open(srt_path, "w", encoding="utf-8").write(body)
    print("[字幕门禁] 单条上限 %.1fs/%d字：%d -> %d 条%s"
          % (sec, mcs, len(segs), len(fixed), "（已切分）" if changed else "（原样合规）"))
    return fixed


def resolve_episode_dir(project_root, ep):
    """定位第 ep 集的目录（形如 ``1、回家``）。找不到直接报错，不静默退回系列根。"""
    import glob as _glob
    pd_path = os.path.join(project_root, "project_def.json")
    if os.path.exists(pd_path):
        try:
            pd = json.load(open(pd_path, encoding="utf-8"))
            for item in (pd.get("episodes") or []):
                label = item.get("dir") or item.get("folder") or item.get("name") if isinstance(item, dict) else item
                if label and re.match(r"^%d[、.]" % ep, str(label)):
                    path = os.path.join(project_root, str(label))
                    if os.path.isdir(path):
                        return path
        except Exception:
            pass
    for path in sorted(_glob.glob(os.path.join(project_root, "%d、*" % ep))):
        if os.path.isdir(path):
            return path
    raise RuntimeError(
        "找不到第 %d 集的目录（期望形如 '%d、集名'）：%s。母版只放集目录。"
        % (ep, ep, project_root))


def _pid_file_of(project_root, ep, for_write=False):
    """pid 文件定位（2026-12-03 修）：**优先集目录** `N、集名/ep{N}_pid.txt`（与 run_*.py 的 submit 一致），
    集目录里没有才退回系列根。写模式直接返回集目录路径（不落系列根）。"""
    name = "ep%d_pid.txt" % ep
    try:
        cand = os.path.join(resolve_episode_dir(project_root, ep), name)
        if for_write or os.path.exists(cand):
            return cand
    except Exception:
        pass
    return os.path.join(project_root, name)


def acceptance_raw(project_root, ep, title_hint=None, min_seconds=None, pid=None):
    """默认落盘（2026-12-01 用户定）：只下载合并裸片 + 验收 + 写 manifest，到此为止。

    🔴 不生成 SRT、不烧字幕、不叠封面、不做上线后期。产物是画面干净的**无字幕母版**，
    供人工目检 / 单镜返修。后期手动调用「fxai-video-postprocess」技能的默认「普通字幕成片」模板；
    明确要提交平台才显式用「上线合规处理」模板；字幕对齐也在那一侧按需做。

    min_seconds（2026-12-03 加，单镜返修保护）：给了就在覆盖母版**之前**校验时长，
    实测低于该值即删掉临时文件并报错——防止把单镜裸片（几秒）当成整集母版覆盖掉。

    返回裸片绝对路径。
    """
    if pid is None:
        pid_file = _pid_file_of(project_root, ep)
        pid = open(pid_file, encoding="utf-8").read().strip()
        if not pid:
            raise RuntimeError(f"未读到 prompt_id：{pid_file}")
    print("[prompt_id]", pid)

    merged_url = fetch_merged_url(pid)
    if not merged_url or "merged" not in merged_url:
        raise RuntimeError(f"未拿到 merged url（渲染可能未完成或超时）：{merged_url}")
    print("[查得] merged url =", merged_url)

    ep_dir = resolve_episode_dir(project_root, ep)
    stage = os.path.join(ep_dir, f"fxai_ep{ep}_raw.mp4")
    C._download(merged_url, stage)
    print("[下载] 完成 ->", stage)
    dur, has_audio = verify_video(stage)
    if min_seconds is not None and dur < float(min_seconds):
        try:
            os.remove(stage)
        except OSError:
            pass
        raise RuntimeError(
            "落盘时长 %.2fs 低于下限 %.1fs——拿到的大概率是单镜裸片而不是整集合并片，"
            "已删除临时文件、未覆盖母版。请确认服务端已把全部段合并回整集后重试。"
            % (dur, float(min_seconds)))
    w, h = probe_video_size(stage)
    raw = os.path.join(ep_dir, f"母版_{w}x{h}.mp4")
    os.replace(stage, raw)
    print("[命名] 母版按实测分辨率归位 ->", raw)

    mpath = os.path.join(project_root, "scenes_manifest.json")
    m = json.load(open(mpath, encoding="utf-8")) if os.path.exists(mpath) else {}
    _prev_pid = m.get(f"ep{ep}_prompt_id")
    if _prev_pid and _prev_pid != pid:
        m[f"ep{ep}_rework_prompt_id"] = pid
        m[f"ep{ep}_rework_merged"] = merged_url
        print("[归档] 识别为返修落盘：保留整集 ep%d_prompt_id，返修 pid 记到 ep%d_rework_prompt_id" % (ep, ep))
    else:
        m[f"ep{ep}_prompt_id"] = pid
    m["merged_url"] = merged_url
    m[f"ep{ep}_raw"] = os.path.relpath(raw, project_root).replace("\\", "/")
    m["updated"] = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    json.dump(m, open(mpath, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print("[归档] scenes_manifest.json 已更新（merged_url / ep%d_raw）" % ep)

    print("\n== 合并成片已落盘（无字幕母版，短剧侧到此为止）==")
    print("成片:", raw)
    print("请人工目检每个分镜是否合格；不合格走单镜返修后重新落盘。")
    print("后期手动单独跑：默认「fxai-video-postprocess / 普通字幕成片」出普通版（烧字幕 + 封面铺片头 10 帧）；明确要提交平台才加 --template compliance 出上线版。")
    return raw


def _probe_video_meta(raw):
    """ffprobe 取母版规格：dict(w,h,fps,nb_frames,duration,size_mb,bitrate_kbps)。"""
    ffprobe = _ffprobe_path()
    j = json.loads(subprocess.check_output(
        [ffprobe, "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=width,height,r_frame_rate,nb_frames",
         "-show_entries", "format=duration,size,bit_rate",
         "-of", "json", raw]).decode())
    st = (j.get("streams") or [{}])[0]
    fm = j.get("format") or {}
    num, den = (st.get("r_frame_rate") or "24/1").split("/")
    fps = float(num) / float(den or 1)
    return {
        "w": int(st.get("width") or 0),
        "h": int(st.get("height") or 0),
        "fps": fps,
        "nb_frames": int(st.get("nb_frames") or 0),
        "duration": float(fm.get("duration") or 0),
        "size_mb": float(fm.get("size") or 0) / 1048576.0,
        "bitrate_kbps": float(fm.get("bit_rate") or 0) / 1000.0,
    }


def sync_delivery_spec(project_root, ep, raw=None):
    """把母版实测规格回写到本集交付清单（`发布/本集交付清单.md`）的母版行。

    2026-12-03 用户定：单镜返修换了母版后，交付清单同步更新为新时长与新大小。
    只替换表格里 `母版_*.mp4` 那一行的最后一列；找不到清单或该行时只告警、不抛错。
    """
    import glob
    ep_dir = resolve_episode_dir(project_root, ep)
    if raw is None:
        cands = sorted(glob.glob(os.path.join(ep_dir, "母版_*.mp4")))
        if not cands:
            print("[清单] 未找到母版，跳过同步")
            return False
        raw = cands[0]
    md_path = os.path.join(ep_dir, "发布", "本集交付清单.md")
    if not os.path.isfile(md_path):
        print("[清单] 无交付清单，跳过同步:", md_path)
        return False
    meta = _probe_video_meta(raw)
    spec = "MP4 / H.264+AAC / %d×%d / %dfps / %d 帧 / %.2fs / %.1fMB" % (
        meta["w"], meta["h"], round(meta["fps"]), meta["nb_frames"],
        meta["duration"], meta["size_mb"])
    txt = open(md_path, encoding="utf-8").read()
    base = os.path.basename(raw)
    # 匹配整行表格，只替换**最后一个单元格**（规格列），不动前面的用途列
    pat = re.compile(r"^(\|[^\n]*`" + re.escape(base) + r"`[^\n]*\|)[^|\n]*\|[ \t]*$", re.M)
    new, n = pat.subn(lambda m: m.group(1) + " " + spec + " |", txt)
    if not n:
        print("[清单] 未匹配到母版行（%s），请手工核对" % base)
        return False
    open(md_path, "w", encoding="utf-8", newline="").write(new)
    print("[清单] 已同步母版规格 -> %s" % spec)
    return True


def rework_shot(project_root, ep, shot_no, shots, *, width=704, height=1280,
                audio_mode="系统生成", timeout=None, min_seconds=None,
                world_constraint=None, ep_dir=None, **build_kw):
    """单镜返修一站式（2026-12-03 用户定）：提交单镜 → 等整集合并 → 覆盖母版 → 写 manifest → 同步交付清单。

    🔴 关键认知：服务端 merger 按**保存目录**把全部段重新合并，所以单镜渲完后产出的 merged
    就是**整集**（含新镜），直接覆盖母版即可，**不需要**本地 `rework.splice_segment` 拼回。
    返修后必须落盘替换母版并同步交付清单——只把单镜裸片下到临时目录等于没交付。

    min_seconds：默认 `max(30, 0.5×现有母版时长)`，防止拿到单镜裸片就覆盖母版。
    返回新母版绝对路径。
    """
    import glob
    ep_dir = ep_dir or resolve_episode_dir(project_root, ep)
    if min_seconds is None:
        old = sorted(glob.glob(os.path.join(ep_dir, "母版_*.mp4")))
        if old:
            try:
                od, _ = verify_video(old[0])
                min_seconds = max(30.0, od * 0.5)
            except Exception:
                min_seconds = 30.0
        else:
            min_seconds = 30.0
    wf = build_workflow(shots, width=width, height=height, audio_mode=audio_mode,
                        world_constraint=world_constraint, ep_dir=ep_dir,
                        single_shot=shot_no, **build_kw)
    pid = submit_workflow(wf)
    pid_file = _pid_file_of(project_root, ep, for_write=True)
    with open(pid_file, "w", encoding="utf-8") as f:
        f.write(pid)
    print("[指定生成] 镜%d 已提交 pid=%s -> %s" % (shot_no, pid, pid_file), flush=True)
    merged = wait_for_merged(pid, timeout=timeout)
    if not merged:
        raise RuntimeError("单镜返修未拿到整集合并终态：pid=%s（不是超时——见台账 / 队列确认任务状态）" % pid)
    print("[返修] 整集合并完成 ->", merged, flush=True)
    raw = acceptance_raw(project_root, ep, min_seconds=min_seconds)

    mpath = os.path.join(project_root, "scenes_manifest.json")
    m = json.load(open(mpath, encoding="utf-8")) if os.path.exists(mpath) else {}
    hist = m.get("ep%d_rework" % ep) or {}
    hist.update({
        "shots": sorted(set(list(hist.get("shots") or []) + [shot_no])),
        "pid": pid, "merged": merged,
        "method": "单镜返修：服务端按保存目录整体重合并，产物即整集，直接覆盖母版",
        "updated": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    })
    m["ep%d_rework" % ep] = hist
    json.dump(m, open(mpath, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    sync_delivery_spec(project_root, ep, raw)
    return raw


def rework_scenes(project_root, ep, scenes, shots, *, width=704, height=1280,
                  audio_mode="系统生成", timeout=None, min_seconds=None,
                  world_constraint=None, ep_dir=None, relay_force=False, **build_kw):
    """指定生成某几场的一站式收尾：一次提交 → 等整集 → 覆盖母版 → 写 manifest → 同步交付清单。

    与 rework_shot 同一套收尾判据：母版被替换 + 本集交付清单规格同步，缺一不可。
    scenes 是 1 基场景号（逗号串或列表），顺序按填写顺序生成。
    """
    import glob
    ep_dir = ep_dir or resolve_episode_dir(project_root, ep)
    nums = _rework.validate_scene_indices(scenes, total=len(shots))
    # 返修续接自动补齐：只在「指定场景不连续」时；连成一段的场景号走连续通道，不补。
    _ordered = sorted(nums)
    if _ordered != list(range(_ordered[0], _ordered[-1] + 1)):
        _save_dir = build_kw.get("save_dir", "sucai")
        for _s in nums:
            ensure_relay_for_rework(shots, "指定场景(不连续)", int(_s) - 1,
                                    save_dir=_save_dir, force=relay_force)
    if min_seconds is None:
        old = sorted(glob.glob(os.path.join(ep_dir, "母版_*.mp4")))
        if old:
            try:
                od, _ = verify_video(old[0])
                min_seconds = max(30.0, od * 0.5)
            except Exception:
                min_seconds = 30.0
        else:
            min_seconds = 30.0
    wf = build_workflow(shots, width=width, height=height, audio_mode=audio_mode,
                        world_constraint=world_constraint, ep_dir=ep_dir,
                        scene_indices=nums, single_shot=None, **build_kw)
    pid = submit_workflow(wf)
    pid_file = _pid_file_of(project_root, ep, for_write=True)
    with open(pid_file, "w", encoding="utf-8") as f:
        f.write(pid)
    print("[指定生成] 第 %s 场已提交 pid=%s -> %s"
          % ("、".join(map(str, nums)), pid, pid_file), flush=True)
    merged = wait_for_merged(pid, timeout=timeout)
    if not merged:
        raise RuntimeError("指定生成未拿到整集合并终态：pid=%s" % pid)
    print("[指定生成] 整集合并完成 ->", merged, flush=True)
    raw = acceptance_raw(project_root, ep, min_seconds=min_seconds)

    mpath = os.path.join(project_root, "scenes_manifest.json")
    m = json.load(open(mpath, encoding="utf-8")) if os.path.exists(mpath) else {}
    hist = m.get("ep%d_rework" % ep) or {}
    hist.update({
        "shots": nums,
        "pid": pid, "merged": merged,
        "method": "指定场景：一次提交多场，服务端按保存目录整体重合并，产物即整集",
        "updated": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    })
    m["ep%d_rework" % ep] = hist
    json.dump(m, open(mpath, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    sync_delivery_spec(project_root, ep, raw)
    return raw


def acceptance_burn(project_root, ep, shots, title_hint=None, style=None, denoise=False):
    """短剧验收+烧录一体化（镜头锚定对齐，不依赖 MV 三段式补齐 distribute_by_char）。

    🔴 显式后期链路，默认不跑（2026-12-01 用户定）：短剧生成完毕默认只调 acceptance_raw。
    仅在人工明确要求「在短剧侧烧字幕」时才调用本函数；上线成品走「fxai-video-postprocess」技能。
    流程：读 ep{N}_pid.txt -> 查 merged 令牌 -> HTTP 下载 -> ffprobe 验收 -> 段映射 ->
    抽音轨 -> gen_subtitle_aligned.align_standard 镜头锚定词级对齐 -> libass 烧录 -> 写回 manifest。
    - shots: 本集镜头列表（含 duration + <d> 台词），用于段映射与镜头锚定对齐。
    - title_hint: 成片文件名里的集名（如 '裁员风波'）。
    - denoise: True 时烧录叠加轻度去噪（需软件目录 ffmpeg 的 full_build 滤镜）。
    ffmpeg/ffprobe 基准以软件安装目录（fxai_global.json software_install_dir）为准，
    不写死本机绝对路径。
    返回 (成片路径, 字幕路径)。
    """
    sys.path.insert(0, SKILL_DIR)
    import gen_subtitle_aligned as SA

    pid_file = _pid_file_of(project_root, ep)
    pid = open(pid_file, encoding="utf-8").read().strip()
    if not pid:
        raise RuntimeError(f"未读到 prompt_id：{pid_file}")
    print("[prompt_id]", pid)

    merged_url = fetch_merged_url(pid)
    if not merged_url or "merged" not in merged_url:
        raise RuntimeError(f"未拿到 merged url（渲染可能未完成或超时）：{merged_url}")
    print("[查得] merged url =", merged_url)

    raw = os.path.join(project_root, f"fxai_ep{ep}_raw.mp4")
    C._download(merged_url, raw)
    print("[下载] 完成 ->", raw)

    verify_video(raw)
    # 段映射（仅参考，不卡验收）
    bounds = SA.shot_boundaries(shots)
    print(f"[段映射] 镜数={len(shots)} 累计={bounds[-1]:.3f}s")

    audio = os.path.join(project_root, f"audio_ep{ep}.wav")
    extract_audio(raw, audio)

    srt = os.path.join(project_root, f"subtitles_ep{ep}_word.srt")
    SA.align_standard(shots, srt, audio_path=audio)   # 短剧用镜头锚定，不用 MV 三段式补齐
    print("[对齐] 字幕 ->", srt)

    # 🔴 字幕上屏去标点门禁（2026-11-26 用户定）：每条字幕只留实义字，带标点即拦、不烧。
    _srt_bad = SA.audit_subtitle_file(srt)
    if _srt_bad:
        raise RuntimeError("[字幕门禁] SRT 含标点，拒绝烧录：\n  " + "\n  ".join(_srt_bad))
    print("[字幕门禁] ✅ 无标点")

    # 🔴 单条时长/字数上限门禁（2026-11-30 补）：长句按竖屏档 4.0s/16字自动切分
    enforce_subtitle_limits(srt, max_sec=4.0, max_chars=16)
    print("[字幕门禁] ✅ 单条 ≤4.0s / ≤16 字")

    if title_hint:
        final = os.path.join(project_root, f"成片_ep{ep}_{title_hint}_sub.mp4")
    else:
        final = os.path.join(project_root, f"成片_ep{ep}_sub.mp4")
    burn_subtitles_local(raw, srt, final, style=style, denoise=denoise)

    mpath = os.path.join(project_root, "scenes_manifest.json")
    m = json.load(open(mpath, encoding="utf-8")) if os.path.exists(mpath) else {}
    m[f"ep{ep}_prompt_id"] = pid
    m["merged_url"] = merged_url
    m["final_video"] = os.path.basename(final)
    m["subtitle"] = os.path.basename(srt)
    m["updated"] = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    json.dump(m, open(mpath, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print("[归档] scenes_manifest.json 已更新（final_video / subtitle）")

    print("\n== 验收+烧录完成 ==")
    print("成片:", final)
    print("字幕:", srt)
    print("请人工目检成片是否混入真人（本环境无法读图）。")
    return final, srt


# ------------------------- CLI -------------------------
if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser(description="fxai-short-drama 短剧管线")
    p.add_argument("--check", action="store_true", help="只检测 ComfyUI 与模板")
    p.add_argument("--lines-data", default=None, help="shots JSON 路径（list of {duration,prompt,images}）")
    p.add_argument("--audio-mode", default="系统生成", choices=["系统生成", "音色参考", "原音频"])
    p.add_argument("--save-dir", default="sucai")
    p.add_argument("--width", type=int, default=1280)
    p.add_argument("--height", type=int, default=768)
    p.add_argument("--segment-duration", type=float, default=None, help="场景分段时长（秒），不填则按 lines_data 联动")
    p.add_argument("--no-suppress-subtitles", action="store_true",
                   help="关闭「生成阶段画面字幕排除」约束（默认开启，字幕统一后期烧录）")
    p.add_argument("--no-format-gate", action="store_true",
                   help="关闭 H3 六段式提示词格式门禁（默认开启：主体定义只指认、六段正文按 28 册中文语法句式复查）")
    p.add_argument("--negative-prompt", default=None,
                   help="负面提示词（若工作流 1155 节点暴露负面字段则注入；默认不单独传，用内置 ANTI_SUBTITLE）")
    # 后期字幕烧录模式
    p.add_argument("--burn", action="store_true", help="烧录字幕模式：对已成片叠加字幕（需 --merged + --lyrics）")
    p.add_argument("--merged", default=None, help="--burn 模式：H3 合并成片路径")
    p.add_argument("--lyrics", default=None, help="--burn 模式：台词文本路径（每行一句，作为字幕真值）")
    p.add_argument("--out-dir", default=None, help="--burn 模式：输出目录（默认与成片同目录）")
    p.add_argument("--out-name", default=None, help="--burn 模式：输出名（默认 <成片名>_sub）")
    p.add_argument("--karaoke", action="store_true", help="--burn 模式：做平均卡拉OK逐字变色")
    p.add_argument("--no-burn", action="store_true", help="--burn 模式：只生成 SRT/ASS 不烧录")
    # 单镜头重生成（"只重某一级"）：开始索引=结束索引=同一镜头（1-based 第N个镜头）
    p.add_argument("--single-shot", type=int, default=None,
                   help="只重生成某一个镜头（1-based 第N个镜头）。例如 --single-shot 1 = 只重第1个镜头"
                        "（内部设为 开始索引=结束索引=该镜头下标）。注意：双采版 merger 整体合并，"
                        "单镜头产物是『单镜头视频』，不会自动替换回完整成片，需再用 ffmpeg 拼回。")
    p.add_argument("--scene", "--scenes", dest="scene_indices", default=None,
                   help="指定生成某几场（1-based，逗号分隔），如 --scene 6,2,9。"
                        "只跑写明的这几场，开始索引/结束索引与 --single-shot 不参与。")
    p.add_argument("--start-index", type=int, default=0, help="连续生成起点（0-based）")
    p.add_argument("--end-index", type=int, default=-1, help="连续生成终点（0-based，-1=全部）")
    args = p.parse_args()

    if args.burn:
        if not args.merged or not args.lyrics:
            print("ERROR: --burn 需要同时提供 --merged 与 --lyrics", file=sys.stderr)
            sys.exit(1)
        out = burn_subtitles(args.merged, args.lyrics,
                             out_name=args.out_name, out_dir=args.out_dir,
                             karaoke=args.karaoke, no_burn=args.no_burn)
        print("烧录产物:", out)
        sys.exit(0)

    if args.check:
        print("ComfyUI:", "online" if check_comfyui() else "OFFLINE")
        print("模板存在:", os.path.exists(DEFAULT_WORKFLOW))
        print("资源模式:", "服务器模式（fxai/image/ 相对路径，无本机根目录）")
        if args.negative_prompt:
            print("负面提示词(将尝试注入):", args.negative_prompt)

    # 提交模式：传入 shots JSON（--lines-data）即组装+提交+等待合并
    if args.lines_data:
        shots = json.load(open(args.lines_data, encoding="utf-8"))
        wf = build_workflow(
            shots,
            audio_mode=args.audio_mode,
            save_dir=args.save_dir,
            width=args.width, height=args.height,
            segment_duration=args.segment_duration,
            suppress_subtitles=not args.no_suppress_subtitles,
            negative_prompt=args.negative_prompt,
            single_shot=args.single_shot,
            scene_indices=args.scene_indices,
            start_index=args.start_index,
            end_index=args.end_index,
            h3_format_gate=not args.no_format_gate,
        )
        pid = submit_workflow(wf)
        print("提交 prompt_id:", pid, flush=True)
        res = wait_for_merged(pid)
        print("MERGED:", res)
        sys.exit(0)
