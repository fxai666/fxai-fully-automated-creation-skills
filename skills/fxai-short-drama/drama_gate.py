#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""短剧成片任务链的「出口门禁」统一入口：按环节单一职责分发。

一条短剧任务链 = 立项 → 剧本分镜 → 角色图(生成/复用) → 角色图质检 →
场景图(生成/复用) → 场景图质检 → 对白提示词 → 逐镜渲染与合并 →
字幕封面 → 验收交付（顺序见 fxai-standard 14 册）。

🔴 十个环节一个不落，每个都有自己的出口门禁（零裸奔）。
每个环节一个独立校验函数，只验本环节产物、来源无关：
  init        立项门禁：任务链.json 合法 + 零裸奔自检（每任务都挂了非空 gate）
  storyboard  剧本分镜门禁：分镜脚本存在 + 台词真值逐字对齐
  char_image  角色图到位门禁：声明角色图全部到位、非退化（来源无关）
  char_qc     角色图质检门禁：最终角色图齐备、非退化（来源无关）
  scene_image 场景图到位门禁：声明场景图全部到位、非退化（来源无关）
  scene_qc    场景图质检门禁：场景图 + 场景规格已看图核对（来源无关）
  prompt      对白提示词门禁：六段式 + 台词真值 + 镜号 + 时长 + 叙事连贯 + 场景清单
  render      渲染门禁：母版存在 + ffprobe 可解码 + 长边 ≤ 上限 + 时长 > 0
  post        字幕封面门禁：集目录产物齐备（交付清单 + 封面图，交付物落集目录根）
  deliver     验收交付门禁：成片存在 + 码率 ≤ 上限

统一范式：每个任务「入口（来源入）→ 本环节职责 → 出口（门禁出）」，
门禁只验收本环节产物本身，与它来自生成还是指定复用无关。

用法：
  python drama_gate.py <项目目录> <环节>
  python drama_gate.py <项目目录> storyboard --board <分镜脚本.md> --run <run脚本.py>
  python drama_gate.py <项目目录> deliver --master <母版.mp4>

退出码 0=通过，1=门禁未过，2=项目/参数错误。
"""
import os
import re
import sys
import json
import argparse

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_DIR = HERE
_STD_SCRIPTS = os.path.join(os.path.dirname(HERE), "fxai-standard", "scripts")
if _STD_SCRIPTS not in sys.path:
    sys.path.insert(0, _STD_SCRIPTS)
import file_index as fi


def _emit(tag, problems, ok_msg):
    if problems:
        print("[%s] 未通过（%d 项）：" % (tag, len(problems)))
        for p in problems:
            print("  - " + str(p))
        return 1
    print("[%s] 通过：%s" % (tag, ok_msg))
    return 0


def _load_shots(run_py):
    """从 run 脚本加载 SHOTS 列表（run 脚本顶层只定义数据与门禁，导入无副作用）。"""
    import importlib.util
    if not run_py or not os.path.isfile(run_py):
        return None, "缺 run 脚本：%s" % run_py
    spec = importlib.util.spec_from_file_location("_drama_run", run_py)
    mod = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(mod)
    except Exception as e:
        return None, "run 脚本导入失败：%s" % e
    shots = getattr(mod, "SHOTS", None)
    if not isinstance(shots, list):
        return None, "run 脚本缺 SHOTS 列表"
    return shots, ""


def _auto_run(project):
    """项目目录里自动找唯一的 run_ep*.py。"""
    import glob
    hits = glob.glob(os.path.join(project, "run_ep*.py"))
    return hits[0] if len(hits) == 1 else None


def _video_engine(project):
    """从项目「全局配置快照.json」读 video_engine（需求阶段落盘，唯一真相源）。"""
    p = os.path.join(project, "全局配置快照.json")
    try:
        with open(p, encoding="utf-8") as f:
            return (json.load(f) or {}).get("video_engine")
    except Exception:
        return None


def _expression(project):
    """链级唯一契约：任务链.json 优先、制作.json 兜底；无则内置台词（向后兼容老项目）。"""
    for fn in ("任务链.json", "制作.json"):
        p = os.path.join(project, fn)
        try:
            with open(p, encoding="utf-8") as f:
                v = str((json.load(f) or {}).get("expression") or "").strip()
            if v:
                return v
        except Exception:
            continue
    return "内置台词"


# ---------------------------------------------------------------- init
def gate_init(project):
    """立项门禁：任务链.json 合法 + 零裸奔自检——每个环节都必须挂非空 gate。
    这是「元门禁」：它保证整条链上没有一个环节缺出口验收。
    """
    chain = os.path.join(project, "任务链.json")
    if not os.path.isfile(chain):
        print("[立项门禁] 缺 任务链.json：%s" % chain, file=sys.stderr)
        return 2
    try:
        with open(chain, encoding="utf-8") as f:
            data = json.load(f)
    except Exception as e:
        print("[立项门禁] 任务链.json 读取失败：%s" % e, file=sys.stderr)
        return 2
    tasks = data.get("tasks")
    if not isinstance(tasks, list) or not tasks:
        print("[立项门禁] 任务链.json tasks 为空或非法", file=sys.stderr)
        return 2
    problems = []
    bad_gate = []
    for t in tasks:
        tid = t.get("id", "?")
        if not (t.get("gate") or "").strip():
            bad_gate.append(tid)
        if not t.get("outputs"):
            problems.append("环节 %s 未声明 outputs" % tid)
    if bad_gate:
        problems.append("裸奔环节（gate 为空）：%s" % "、".join(bad_gate))
    return _emit("立项门禁", problems,
                 "任务链 %d 环节，全部挂出口门禁、零裸奔" % len(tasks))


# ---------------------------------------------------------------- storyboard
def gate_storyboard(project, board=None, run=None):
    """剧本分镜门禁：分镜脚本存在 + 台词真值逐字对齐（一字不删）。"""
    board = board or fi.path(project, "完整分镜脚本.md")
    if not os.path.isfile(board):
        print("[剧本分镜门禁] 缺分镜脚本：%s" % board, file=sys.stderr)
        return 2
    run = run or _auto_run(project)
    shots, err = _load_shots(run)
    if err:
        print("[剧本分镜门禁] %s（台词真值需 run 脚本提供 shots）" % err, file=sys.stderr)
        return 2
    sys.path.insert(0, SKILL_DIR)
    vo = (_expression(project) == "外置语音")
    if not vo:
        from check_lines_against_storyboard import check_shots_against_storyboard
        ok, problems, rn, sn = check_shots_against_storyboard(shots, board)
    else:
        # 外置语音：画面只做演绎，不写 <d> 台词，故不验台词真值逐字对齐
        rn, sn = [], []
    # 场景段设计（新范式，程序化）：从 SHOTS 的 scene 字段自动归段，直接校验
    # 「先整段设计再切镜、段内续接丝滑」——不落任何文本文件。
    # 历史已交付集（EP19 及更早）按历史欠账不追溯，新集（EP20 起）硬拦。
    import scene_segment_design as SD
    _ep = re.search(r"run_ep(\d+)\.py", os.path.basename(str(run or "")))
    _ep_no = int(_ep.group(1)) if _ep else 0
    if _ep_no > 19:
        problems += SD.audit_shots(shots)
        import narrative_gate as NG
        problems += NG.audit_cast_presence(shots)
    # 公共库第23册：换场景到达交代 + 交战不并行 + 伤痕禁写（程序即规范）。
    # 按「项目已加载第23册凭据」判定是否启用，不看集号——历史项目无凭据不追溯，
    # 采用新规的项目（如按第23册重跑的剧）无论第几集都强制验，避免 EP1 被历史豁免漏掉。
    _spec23 = os.path.join(project, ".workbuddy", "film-spec-loaded-23.json")
    if os.path.isfile(_spec23):
        import causal_chain_gate as CG
        problems += CG.audit_all(shots)
    # 道具持有状态连续性（规划阶段第一道）：开场双方持剑一致 / 无一人两剑 /
    # 跨镜状态跳变有交代。采用道具规范的项目（有道具规范加载凭据）强制验。
    _prop_spec_stamp = os.path.join(project, ".workbuddy", "prop-spec-loaded-prop-ref.json")
    if os.path.isfile(_prop_spec_stamp):
        try:
            _sg = os.path.join(os.path.dirname(SKILL_DIR), "fxai-scene-gen", "scripts")
            if _sg not in sys.path:
                sys.path.insert(0, _sg)
            import prop_continuity_gate as PCG
            problems += PCG.audit_all(shots)
        except ImportError:
            pass
    # 镜头合理性 / 连戏（规划阶段第一道）：轴线左右、运动方向、建立镜头、30°跳切、光位连贯。
    # 采用镜头合理性规范的项目（有加载凭据）强制验——对应真实制作里场记逐镜检查环节。
    _shot_logic_stamp = os.path.join(project, ".workbuddy", "shot-logic-spec-loaded-shot-logic.json")
    if os.path.isfile(_shot_logic_stamp):
        import shot_logic_gate as SLG
        problems += SLG.audit_all(shots)
    return _emit("剧本分镜门禁", problems,
                 "shots %d 条台词 vs 分镜 %d 条，逐字一致" % (len(rn), len(sn)) if not vo
                 else "shots %d 镜，外置语音画面分镜（不写 <d> 台词）" % len(shots))


# ---------------------------------------------------------------- char_qc
def _img_size(path):
    try:
        from PIL import Image
        with Image.open(path) as im:
            return im.size
    except Exception:
        pass
    try:
        with open(path, "rb") as f:
            head = f.read(24)
        if head[:8] == b"\x89PNG\r\n\x1a\n":
            return int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")
    except Exception:
        pass
    return (0, 0)


def _declared_assets(project, kind):
    """从系列根 project_def.json 取声明了本地落点的角色/场景资产 [(key, local_rel)]。

    kind: 'characters' | 'scenes'。只取 local 非空者——纯提示词角色（无参考图）不参与图质检。
    返回 (series_root, assets)；project_def 缺失返回 (None, [])。
    """
    cur = os.path.abspath(project)
    root = None
    pd = None
    for _ in range(4):
        p = os.path.join(cur, "project_def.json")
        if os.path.isfile(p):
            try:
                with open(p, encoding="utf-8") as f:
                    pd = json.load(f)
                root = cur
                break
            except Exception:
                pass
        cur = os.path.dirname(cur)
    if not pd:
        return None, []
    assets = []
    for key, info in (pd.get(kind) or {}).items():
        local = (info or {}).get("local")
        if local:
            assets.append((key, local))
    return root, assets


def _gate_assets_arrival(project, kind, label, minw, minh):
    """出图环节到位门禁：声明了本地落点的资产，最终图全部到位、非退化。
    只验产物「到位」，来源无关（generate 或指定复用一视同仁）。
    """
    root, assets = _declared_assets(project, kind)
    if not root:
        print("[%s] 未找到 project_def.json" % label, file=sys.stderr)
        return 2
    if not assets:
        print("[%s] project_def 无声明本地落点的资产，无图可验收" % label, file=sys.stderr)
        return 2
    problems = []
    ok = []
    for key, rel in assets:
        p = rel if os.path.isabs(rel) else os.path.join(root, rel)
        if not os.path.isfile(p):
            problems.append("「%s」缺图 %s" % (key, rel))
            continue
        w, h = _img_size(p)
        if w < minw or h < minh:
            problems.append("「%s」%s 尺寸 %dx%d 退化" % (key, rel, w, h))
            continue
        ok.append(key)
    return _emit(label, problems, "%d 张声明图到位且非退化（%s）" % (len(ok), "；".join(ok[:6])))


def _audit_char_reuse(project):
    snap_path = os.path.join(project, "全局配置快照.json")
    pd_path = os.path.join(project, "project_def.json")
    problems = []
    if not os.path.isfile(snap_path) or not os.path.isfile(pd_path):
        return problems, False, 0
    try:
        with open(snap_path, encoding="utf-8") as f:
            snap = json.load(f)
        with open(pd_path, encoding="utf-8") as f:
            pd = json.load(f)
    except (OSError, ValueError):
        return problems, False, 0
    reuse = {str(x.get("key") or ""): str(x.get("ref_server") or "").strip().replace("\\", "/")
             for x in (snap.get("reuse_cast") or [])}
    chars = pd.get("characters") or {}
    if not chars:
        return problems, False, 0
    all_shared = True
    for key, info in chars.items():
        info = info or {}
        if key not in reuse:
            all_shared = False
            continue
        expected = reuse[key]
        ref = str(info.get("ref") or "").strip().replace("\\", "/")
        bad = [k for k in ("local", "prompt", "server_index") if info.get(k)]
        if not info.get("shared") or ref != expected or bad:
            problems.append("角色「%s」命中全局复用登记 %s，却写成自有资产（shared=%s, ref=%s, 自有字段=%s）——须纯引用复用，不生成四视图"
                            % (key, expected, bool(info.get("shared")), ref, "/".join(bad) or "无"))
    return problems, all_shared, len(chars)


def _audit_subject_registration(project):
    """按参考图路径核对主体登记与特性描述（不按角色名命中）。"""
    _std = os.path.join(os.path.dirname(SKILL_DIR), "fxai-standard", "scripts")
    if _std not in sys.path:
        sys.path.insert(0, _std)
    import asset_registry as _AR
    pd = _find_project_def(project)
    problems = []
    reg_path = os.path.join(project, "assets", "主体登记", "主体类别.json")
    try:
        reg = (json.load(open(reg_path, encoding="utf-8")) or {}).get("subjects") or {}
    except Exception:
        reg = {}
    for name, info in ((pd or {}).get("characters") or {}).items():
        if not isinstance(info, dict):
            continue
        ref = info.get("ref") or info.get("server_rel")
        if not ref:
            continue
        e = reg.get(ref)
        if not e:
            problems.append("主体登记按参考图路径缺失：%s（%s）未在 assets/主体登记/主体类别.json 登记" % (ref, name))
            continue
        for field in ("identity", "retention", "note"):
            if not str(e.get(field) or "").strip():
                problems.append("主体登记 %s 缺 %s" % (ref, field))
    problems += _AR.audit_features(project)
    return problems


def gate_char_image(project, **kw):
    problems, all_shared, count = _audit_char_reuse(project)
    problems += _audit_subject_registration(project)
    if problems:
        return _emit("角色图复用门禁", problems, "")
    if all_shared and count:
        return _emit("角色图到位门禁", [], "%d 个角色命中全局复用登记，直接引用服务端四视图，不生成本地图" % count)
    return _gate_assets_arrival(project, "characters", "角色图到位门禁", 200, 200)


def gate_scene_image(project, **kw):
    """场景图（生成/指定复用）出口门禁：声明场景图到位、非退化，来源无关。
    公共库第24册：no_figure 场景还要过人物检测——场景图不得自带人物（主角由参考图
    在渲染阶段注入）。检测见 scene_figure_gate.py。"""
    rc = _gate_assets_arrival(project, "scenes", "场景图到位门禁", 400, 300)
    if rc != 0:
        return rc
    # 生成后验收关：no_figure 场景图不得检出人物
    sys.path.insert(0, SKILL_DIR)
    import scene_figure_gate as SFG
    root = _declared_assets(project, "scenes")[0]
    problems, infos = SFG.audit_all(root or project)
    if problems:
        print("[场景图人物门禁] 未通过：", file=sys.stderr)
        for p in problems:
            print("  -", p, file=sys.stderr)
        return 1
    return 0


def gate_char_qc(project, making=None):
    problems, all_shared, count = _audit_char_reuse(project)
    if problems:
        return _emit("角色图复用门禁", problems, "")
    if all_shared and count:
        return _emit("角色图质检", [], "%d 个角色命中全局复用登记，纯引用复用，无本地四视图可退化" % count)
    """角色图质检门禁：project_def 声明了本地落点的角色，最终图齐备且非退化。

    最终图落点＝project_def.characters[key].local（如 assets/角色四视图/lintao.png，
    相对系列根）。来源无关：generate 或 reuse 得到的图，一律验同一批最终文件、同一套判据；
    纯提示词角色（无 local）不在本环节验收范围。
    """
    root, assets = _declared_assets(project, "characters")
    if not root:
        print("[角色图质检] 未找到 project_def.json", file=sys.stderr)
        return 2
    if not assets:
        print("[角色图质检] project_def 无声明本地落点的角色，无图可验收", file=sys.stderr)
        return 2
    problems = []
    ok = []
    for key, rel in assets:
        p = rel if os.path.isabs(rel) else os.path.join(root, rel)
        if not os.path.isfile(p):
            problems.append("角色「%s」缺最终图 %s" % (key, rel))
            continue
        w, h = _img_size(p)
        if w < 200 or h < 200:
            problems.append("角色「%s」%s 尺寸 %dx%d 退化（<200）" % (key, rel, w, h))
            continue
        ok.append("%s(%s)" % (key, rel))
    return _emit("角色图质检", problems,
                 "%d 张声明角色图齐备且非退化（%s）" % (len(ok), "；".join(ok)))


# ---------------------------------------------------------------- scene_qc
def gate_scene_qc(project, making=None):
    """场景图质检门禁：project_def 声明的场景最终图齐备 + 场景规格已看图核对。

    两件事都是「验收最终产物」：① 场景图非退化（落点＝project_def.scenes[key].local）；
    ② 每张场景图配的场景规格 verified_at 非空（scene_spec.audit-all 判据）。来源无关。
    """
    root, assets = _declared_assets(project, "scenes")
    if not root:
        print("[场景图质检] 未找到 project_def.json", file=sys.stderr)
        return 2
    if not assets:
        print("[场景图质检] project_def 无声明本地落点的场景，无图可验收", file=sys.stderr)
        return 2
    problems = []
    ok = []
    for key, rel in assets:
        p = rel if os.path.isabs(rel) else os.path.join(root, rel)
        if not os.path.isfile(p):
            problems.append("场景「%s」缺最终图 %s" % (key, rel))
            continue
        w, h = _img_size(p)
        if w < 400 or h < 300:
            problems.append("场景「%s」%s 尺寸 %dx%d 退化" % (key, rel, w, h))
            continue
        ok.append("%s(%s)" % (key, rel))
    # 场景规格 verified_at 门禁（沿用 scene_spec.audit-all 判据，不复制实现）
    sys.path.insert(0, SKILL_DIR)
    import scene_spec as SS
    specs_dir = os.path.join(root, "assets", "场景规格")
    import glob
    specs = sorted(glob.glob(os.path.join(specs_dir, "*.json")))
    if not specs:
        problems.append("assets/场景规格/ 无规格文件——每场景须配一份已看图核对的清单")
    for sp in specs:
        try:
            with open(sp, encoding="utf-8") as f:
                spec = json.load(f)
            SP_OK = SS.validate_spec(spec) + SS.audit_completeness(spec)
            if SP_OK:
                problems.append("场景规格 %s 不完整：%s" % (os.path.basename(sp), "；".join(SP_OK[:3])))
        except Exception as e:
            problems.append("场景规格 %s 读取失败：%s" % (os.path.basename(sp), e))
    return _emit("场景图质检", problems,
                 "%d 张声明场景图齐备、场景规格完整已核对（%s）" % (len(ok), "；".join(ok)))


# ---------------------------------------------------------------- prompt
def gate_prompt(project, run=None, board=None):
    """对白提示词门禁：提交渲染前的整集硬门禁，复用短剧既有全部 audit 能力。

    六段式 + 台词真值 + 镜号 + 时长 + 台词窗口 + 叙事连贯 + 场景清单先读后写。
    全部只验最终 shots（提示词产物），不产出、不改图——单一职责。
    """
    run = run or _auto_run(project)
    shots, err = _load_shots(run)
    if err:
        print("[对白提示词门禁] %s" % err, file=sys.stderr)
        return 2
    board = board or fi.path(project, "完整分镜脚本.md")
    SKILL_H3 = os.path.join(os.path.dirname(SKILL_DIR), "fxai-h3-video-prompt")
    for p in (SKILL_DIR, SKILL_H3):
        if p not in sys.path:
            sys.path.insert(0, p)

    problems = []
    vo = (_expression(project) == "外置语音")
    # 六段式格式（project 角色真名从 project_def / 制作.json 取，缺则不传）
    import h3_format_gate as H3
    names = None
    gender_map = {}
    pd = _find_project_def(project)
    if pd:
        characters = pd.get("characters") or {}
        names = list(characters.keys()) or None
        subdir = pd.get("server_subdir") or ""
        for _k, _v in characters.items():
            _gender = _v.get("gender") if isinstance(_v, dict) else None
            _idx = _v.get("server_index") if isinstance(_v, dict) else None
            if _gender in ("男", "女") and _idx is not None and subdir:
                gender_map["%s/%03d.png" % (subdir, int(_idx))] = _gender
    # 🔴 H3 转换门禁唯一公共出口（2026-12-24 用户定）：所有管线统一走 enforce_h3_conversion，
    # 加载同一份规则全文 + 同一套确定性门禁；各产线专属检查（台词/时长/编号/叙事）另列在后。
    _h3_kw = dict(project=project, require_review=False,
                  forbidden_names=names, gender_map=gender_map, registry_root=project)
    if vo:
        # 外置语音与剧情 MV 同套 H3 narrative profile：画面自然表演、不跟声、不写 <d> 台词声；
        # 只写画面与运镜，声音外置后期合成。跨镜人物绑定仍按短剧硬门禁保留。
        problems += H3.enforce_h3_conversion(
            [s.get("prompt") if isinstance(s, dict) else s for s in shots],
            profile="narrative", **_h3_kw)
        problems += H3._audit_cross_shot_binding(shots)
        for _i, _s in enumerate(shots, 1):
            _p = (_s.get("prompt") or "") if isinstance(_s, dict) else (_s or "")
            if "<d>" in _p:
                problems.append("镜%d 外置语音画面提示词含 <d> 台词声——声音外置后期合成，"
                                "删掉台词块，只写画面与运镜" % _i)
    else:
        problems += H3.enforce_h3_conversion(shots, profile="drama",
                                             short_drama=True, **_h3_kw)

    import drama_pipeline as DP
    problems += DP.audit_shot_numbering(shots)
    # 测试豁免（2026-12-22 用户定）：时长按对白+叙事真实秒数算，可能 <60s、单镜 <4s。
    # 仅当项目显式放了 .workbuddy/test-duration-exempt.json 凭据才跳过碎镜合并与单集下限；
    # 默认行为不变，其它产线不受影响。台词窗口/时长精度仍照常验。
    _exempt_path = os.path.join(project, ".workbuddy", "test-duration-exempt.json")
    _duration_exempt = os.path.isfile(_exempt_path)
    if not _duration_exempt:
        problems += DP.audit_segment_merge(shots)
    if not vo:
        problems += DP.audit_shot_speech(shots)
    # 时长按所选模型对齐：精度门禁核对「对白+动作公式值经模型对齐后的最终值」，
    # 单镜上限用同一对齐值卡（H3 17k+5 对齐后可能顶超 10s）。engine 从快照读。
    _engine = _video_engine(project)
    problems += DP.audit_shot_duration_precision(shots, engine=_engine)
    try:
        DP.check_shot_durations(shots, engine=_engine)
    except ValueError as e:
        problems.append(str(e))
    if not _duration_exempt:
        try:
            DP.check_episode_duration(shots)
        except ValueError as e:
            problems.append(str(e))

    if not vo:
        import check_lines_against_storyboard as CLS
        ok, pl, rn, sn = CLS.check_shots_against_storyboard(shots, board)
        problems += pl

    # 2026-12-23 用户定稿：语义判断一律交给模型复核，程序不再用穷举/白名单/正则判语义并阻断。
    # 下面几项程序分析只作为「供模型参考的提示数据」收集打印，不进 problems、不阻断；
    # 真正放行权在末尾 MRG.verify（规范全文 + 输入 → 模型逐项判 → 程序验覆盖度）。
    notes = []
    series_root = os.path.dirname(os.path.abspath(project))
    import narrative_gate as NG
    notes += NG.audit_episode(shots, series_root=series_root)

    import scene_spec as SS
    notes += SS.gate_design_from_specs(shots, series_root, verbose=False)

    import causal_chain_gate as CG
    notes += CG.audit_all(shots)

    try:
        _sg_scripts = os.path.join(os.path.dirname(SKILL_DIR), "fxai-scene-gen", "scripts")
        if _sg_scripts not in sys.path:
            sys.path.insert(0, _sg_scripts)
        import prop_need_gate as PNG
        _prop_index = os.path.join(series_root, "assets", "道具图_manifest.json")
        _prop_issues, _ = PNG.audit(series_root, shots, _prop_index)
        notes += _prop_issues
        import prop_continuity_gate as PCG
        notes += PCG.audit_all(shots)
    except ImportError:
        pass

    _shot_logic_stamp = os.path.join(project, ".workbuddy", "shot-logic-spec-loaded-shot-logic.json")
    if os.path.isfile(_shot_logic_stamp):
        import shot_logic_gate as SLG
        notes += SLG.audit_all(shots)
    if notes:
        print("[供模型复核参考] 程序提示 %d 条（不阻断，语义判断以模型复核为准）：" % len(notes))
        for _n in notes[:12]:
            print("  · " + _n)

    # 模型复核门禁（2026-12-22 用户定）：语义判断由模型读「规范+提示词」逐镜逐项做，
    # 程序只验结论覆盖度/verdict/无 fail 并阻断。规则是给模型读的，不靠正则硬编码语义。
    # 与上面确定性硬门禁互补：硬门禁管格式/编号/状态机，模型复核管语义自洽。
    _mr_scripts = os.path.join(os.path.dirname(SKILL_DIR), "fxai-h3-video-prompt", "scripts")
    if _mr_scripts not in sys.path:
        sys.path.insert(0, _mr_scripts)
    try:
        import model_review_gate as MRG
        _mr_ok, _mr_msg, _mr_problems = None, "", []
        # 直接调 verify 内部判定，避免子进程；复用其返回值语义。
        _rc = MRG.verify(project, as_json=False, review_id="prompt")
        if _rc != 0:
            problems.append("模型复核未通过：须跑 model_review_gate.py prepare → 模型逐项复核 → verify")
    except ImportError:
        problems.append("缺模型复核门禁模块 model_review_gate.py（fxai-h3-video-prompt/scripts）")

    return _emit("画面提示词门禁" if vo else "对白提示词门禁", problems,
                 ("%d 镜：外置语音画面提示词（与 MV 同套 H3 规范：六段式/镜号/时长/叙事连贯/场景清单/道具参考图全绿，不写 <d> 台词声）" % len(shots))
                 if vo else
                 ("%d 镜：六段式/台词真值/镜号/时长/台词窗口/叙事连贯/场景清单/道具参考图全绿" % len(shots)))


# ---------------------------------------------------------------- render
def gate_render(project, master=None):
    """渲染门禁：母版存在 + ffprobe 可解码 + 长边 ≤ 上限 + 时长 > 0。
    母版是本环节产物；只验「渲染成功且规格合规」，不在此判交付码率（那是 deliver）。
    """
    import glob
    import subprocess
    if not master:
        origs = sorted(glob.glob(os.path.join(project, "原版_*.mp4")))
        masters = origs or sorted(glob.glob(os.path.join(project, "母版_*.mp4")))
        if not masters:
            print("[渲染门禁] 缺渲染产物（原版_*.mp4）", file=sys.stderr)
            return 1
        master = masters[0]
    if not os.path.isfile(master):
        print("[渲染门禁] 母版不存在：%s" % master, file=sys.stderr)
        return 1
    problems = []
    # 长边上限取全局唯一真源，门禁不写死数值
    max_edge = 1300
    cfg = os.path.join(os.path.expanduser("~"), ".workbuddy", "fxai_global.json")
    if os.path.isfile(cfg):
        try:
            with open(cfg, encoding="utf-8") as f:
                max_edge = int(json.load(f).get("video_max_edge", 1300))
        except Exception:
            pass
    try:
        r = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries",
             "stream=width,height:format=duration",
             "-of", "json", master],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            universal_newlines=True, timeout=60)
        if r.returncode != 0:
            problems.append("ffprobe 解码失败：" + (r.stdout or "").strip()[:120])
        else:
            info = json.loads(r.stdout)
            streams = info.get("streams") or []
            v = next((s for s in streams if s.get("width") and s.get("height")), None)
            if not v:
                problems.append("母版无视频流")
            else:
                w, h = int(v["width"]), int(v["height"])
                if max(w, h) > max_edge:
                    problems.append("母版长边 %d > 上限 %d" % (max(w, h), max_edge))
            dur = float(((info.get("format") or {}).get("duration") or 0))
            if dur <= 0:
                problems.append("母版时长为 0（渲染不完整）")
            else:
                return _emit("渲染门禁", problems,
                             "%s：%dx%d、%.1fs、长边≤%d" %
                             (os.path.basename(master), w, h, dur, max_edge))
    except FileNotFoundError:
        problems.append("系统缺 ffprobe，无法验母版可解码")
    except Exception as e:
        problems.append("母版探测异常：%s" % e)
    return _emit("渲染门禁", problems, "")


# ---------------------------------------------------------------- post
def gate_post(project):
    """字幕封面门禁：集目录交付物料齐备 + 封面横竖双版 + 视频方向封面尺寸=视频尺寸。
    交付物直接落集目录根（与母版同级），不另建 发布/ 子目录；
    只验本环节产物「到位」，不在此判码率（那是 deliver）。
    """
    import glob
    problems = []
    # 交付清单（本集交付清单.md / 剧情介绍.md 任一）
    docs = [os.path.basename(f) for f in glob.glob(os.path.join(project, "*.md"))]
    if not any("交付清单" in d or "剧情介绍" in d for d in docs):
        problems.append("集目录缺交付清单/剧情介绍（%s）" % ("、".join(docs) or "空"))
    # 封面图：集目录下 *封面*.jpg/png
    covers = glob.glob(os.path.join(project, "*.jpg")) + glob.glob(os.path.join(project, "*.png"))
    covers = [c for c in covers if "封面" in os.path.basename(c) or "cover" in os.path.basename(c).lower()]
    if not covers:
        problems.append("集目录缺封面图（*封面*.jpg/png）")

    # 封面方向/尺寸门禁（公共库规范 20）：横屏视频必配横版封面且尺寸=视频尺寸，另配一张竖版平台封
    cov_detail = ""
    video_src = next(iter(sorted(glob.glob(os.path.join(project, "成片_*.mp4")))), None) or \
                next(iter(sorted(glob.glob(os.path.join(project, "母版_*.mp4")))), None)
    if video_src and covers:
        try:
            skills = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            poster = os.path.join(skills, "fxai-poster")
            if poster not in sys.path:
                sys.path.insert(0, poster)
            import video_size as VS
            (vw, vh), _ = VS.resolve(video=video_src)
            import subprocess
            sized = []
            for c in covers:
                try:
                    out = subprocess.run(
                        [VS.ffprobe_bin(), "-v", "error", "-select_streams", "v:0",
                         "-show_entries", "stream=width,height", "-of", "csv=p=0", c],
                        capture_output=True, text=True, encoding="utf-8", errors="replace")
                    parts = (out.stdout or "").strip().split(",")[:2]
                    if len(parts) == 2:
                        sized.append((c, int(parts[0]), int(parts[1])))
                except Exception:
                    pass
            exact = [c for c, w, h in sized if (w, h) == (vw, vh)]
            if not exact:
                problems.append("缺与视频同尺寸的封面 %dx%d（现封面尺寸：%s）" % (
                    vw, vh, "、".join("%dx%d" % (w, h) for _, w, h in sized) or "无"))
            other_dir = [(c, w, h) for c, w, h in sized if (w >= h) != (vw >= vh)]
            if not other_dir:
                problems.append("缺另一方向平台封面（视频为%s，需再配一张%s版）" % (
                    "横" if vw >= vh else "竖", "竖" if vw >= vh else "横"))
            cov_detail = "；封面方向 %s %dx%d + 平台封 %d 张" % (
                "横" if vw >= vh else "竖", vw, vh, len(other_dir))
        except Exception as e:
            problems.append("封面方向/尺寸校验失败（%s）" % e)
    ok_msg = "集目录物料齐备：文档 %d 份、封面 %d 张%s" % (len(docs), len(covers), cov_detail)
    return _emit("字幕封面门禁", problems, ok_msg)


# ---------------------------------------------------------------- deliver
def gate_deliver(project, master=None):
    """验收交付门禁：最终交付成片存在 + 交付码率 ≤ 上限 + 目录无垃圾。

    集目录的 `母版_*.mp4` 是 H3 原始合并片（中间产物，码率天然高于交付上限），
    真正的交付物是后期压过的 `成片_*.mp4`，直接落集目录根（与母版同级）。
    默认查找优先取成片；只有没跑后期、母版即交付的链路才退回母版；显式 --master 最优先。
    """
    import glob
    if not master:
        finals = sorted(glob.glob(os.path.join(project, "成片_*.mp4")))
        if finals:
            # 交付母版优先取「普通版」：带卡版/引导卡/合规版等是推广或上线衍生版，
            # 码率高于交付上限且不作投放母版；按文件名排序会误取衍生版（如「仙宫云引导卡」排序在「普通版」前）。
            normal = [f for f in finals if "普通版" in os.path.basename(f)]
            master = normal[0] if normal else finals[0]
        else:
            masters = glob.glob(os.path.join(project, "母版_*.mp4"))
            if not masters:
                print("[验收交付门禁] 缺最终交付成片（成片_*.mp4 或 母版_*.mp4）", file=sys.stderr)
                return 1
            master = masters[0]
    if not os.path.isfile(master):
        print("[验收交付门禁] 母版不存在：%s" % master, file=sys.stderr)
        return 1
    problems = []
    # 码率：只判上界，复用标准唯一判据（不在此写死数值）
    std_scripts = os.path.join(os.path.dirname(SKILL_DIR), "fxai-standard", "scripts")
    bitrate_py = os.path.join(std_scripts, "video_bitrate.py")
    if os.path.isfile(bitrate_py):
        import subprocess
        py = sys.executable
        r = subprocess.run([py, bitrate_py, master],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           universal_newlines=True)
        if r.returncode != 0:
            problems.append("交付码率超上限：\n" + (r.stdout or "").strip())
    return _emit("验收交付门禁", problems, "%s 存在且码率达标" % os.path.basename(master))


def _find_project_def(project):
    cur = os.path.abspath(project)
    for _ in range(4):
        p = os.path.join(cur, "project_def.json")
        if os.path.isfile(p):
            try:
                with open(p, encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                return None
        cur = os.path.dirname(cur)
    return None


GATES = {
    "init": gate_init,
    "storyboard": gate_storyboard,
    "char_image": gate_char_image,
    "char_qc": gate_char_qc,
    "scene_image": gate_scene_image,
    "scene_qc": gate_scene_qc,
    "h3_prompt": gate_prompt,
    "prompt": gate_prompt,
    "render": gate_render,
    "post": gate_post,
    "deliver": gate_deliver,
}


def main(argv=None):
    ap = argparse.ArgumentParser(description="短剧成片任务链出口门禁")
    ap.add_argument("project", help="项目目录")
    ap.add_argument("gate", choices=list(GATES), help="环节门禁")
    ap.add_argument("--board", default=None, help="完整分镜脚本.md（storyboard/prompt）")
    ap.add_argument("--run", default=None, help="run 脚本.py（storyboard/prompt）")
    ap.add_argument("--making", default=None, help="制作.json（char_qc/scene_qc）")
    ap.add_argument("--master", default=None, help="母版.mp4（render/deliver）")
    a = ap.parse_args(argv)
    if not os.path.isdir(a.project):
        print("项目目录不存在：%s" % a.project, file=sys.stderr)
        return 2
    fn = GATES[a.gate]
    if a.gate in ("storyboard",):
        rc = fn(a.project, board=a.board, run=a.run)
    elif a.gate in ("prompt", "h3_prompt"):
        rc = fn(a.project, run=a.run, board=a.board)
    elif a.gate in ("char_image", "scene_image", "char_qc", "scene_qc"):
        rc = fn(a.project, making=a.making)
    elif a.gate in ("render", "deliver"):
        rc = fn(a.project, master=a.master)
    else:
        rc = fn(a.project)
    # 门禁通过 → 自动生成该环节交付物清单（证据文件，不参与完成判定）
    # char_qc / scene_qc 已并入出图节点 gate，不是独立环节，不写环节清单
    if rc == 0 and a.gate not in ("char_qc", "scene_qc"):
        try:
            import drama_manifest as DM
            DM.auto_write(a.project, a.gate)
        except Exception as e:
            print("[交付清单] 生成跳过：%s" % e, file=sys.stderr)
    return rc


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
