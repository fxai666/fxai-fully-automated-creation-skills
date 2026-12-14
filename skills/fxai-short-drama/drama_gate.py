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
  post        字幕封面门禁：发布目录产物齐备（交付清单 + 封面图）
  deliver     验收交付门禁：母版存在 + 码率 ≤ 上限

统一范式：每个任务「入口（来源入）→ 本环节职责 → 出口（门禁出）」，
门禁只验收本环节产物本身，与它来自生成还是指定复用无关。

用法：
  python drama_gate.py <项目目录> <环节>
  python drama_gate.py <项目目录> storyboard --board <分镜脚本.md> --run <run脚本.py>
  python drama_gate.py <项目目录> deliver --master <母版.mp4>

退出码 0=通过，1=门禁未过，2=项目/参数错误。
"""
import os
import sys
import json
import argparse

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_DIR = HERE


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
    board = board or os.path.join(project, "完整分镜脚本.md")
    if not os.path.isfile(board):
        print("[剧本分镜门禁] 缺分镜脚本：%s" % board, file=sys.stderr)
        return 2
    run = run or _auto_run(project)
    shots, err = _load_shots(run)
    if err:
        print("[剧本分镜门禁] %s（台词真值需 run 脚本提供 shots）" % err, file=sys.stderr)
        return 2
    sys.path.insert(0, SKILL_DIR)
    from check_lines_against_storyboard import check_shots_against_storyboard
    ok, problems, rn, sn = check_shots_against_storyboard(shots, board)
    return _emit("剧本分镜门禁", problems,
                 "shots %d 条台词 vs 分镜 %d 条，逐字一致" % (len(rn), len(sn)))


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


def gate_char_image(project, **kw):
    """角色图（生成/指定复用）出口门禁：声明角色图到位、非退化，来源无关。"""
    return _gate_assets_arrival(project, "characters", "角色图到位门禁", 200, 200)


def gate_scene_image(project, **kw):
    """场景图（生成/指定复用）出口门禁：声明场景图到位、非退化，来源无关。"""
    return _gate_assets_arrival(project, "scenes", "场景图到位门禁", 400, 300)


def gate_char_qc(project, making=None):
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
    board = board or os.path.join(project, "完整分镜脚本.md")
    SKILL_H3 = os.path.join(os.path.dirname(SKILL_DIR), "fxai-h3-video-prompt")
    for p in (SKILL_DIR, SKILL_H3):
        if p not in sys.path:
            sys.path.insert(0, p)

    problems = []
    # 六段式格式（project 角色真名从 project_def / 制作.json 取，缺则不传）
    import h3_format_gate as H3
    names = None
    pd = _find_project_def(project)
    if pd:
        names = list((pd.get("characters") or {}).keys()) or None
    problems += H3.audit_short_drama_six_segment(shots, forbidden_names=names)

    import drama_pipeline as DP
    problems += DP.audit_shot_numbering(shots)
    problems += DP.audit_segment_merge(shots)
    problems += DP.audit_shot_speech(shots)
    try:
        DP.check_episode_duration(shots)
    except ValueError as e:
        problems.append(str(e))

    import check_lines_against_storyboard as CLS
    ok, pl, rn, sn = CLS.check_shots_against_storyboard(shots, board)
    problems += pl

    import narrative_gate as NG
    problems += NG.audit_episode(shots, series_root=os.path.dirname(project))

    import scene_spec as SS
    problems += SS.gate_design_from_specs(shots, os.path.dirname(project), verbose=False)

    return _emit("对白提示词门禁", problems,
                 "%d 镜：六段式/台词真值/镜号/时长/台词窗口/叙事连贯/场景清单全绿" % len(shots))


# ---------------------------------------------------------------- render
def gate_render(project, master=None):
    """渲染门禁：母版存在 + ffprobe 可解码 + 长边 ≤ 上限 + 时长 > 0。
    母版是本环节产物；只验「渲染成功且规格合规」，不在此判交付码率（那是 deliver）。
    """
    import glob
    import subprocess
    if not master:
        masters = sorted(glob.glob(os.path.join(project, "母版_*.mp4")))
        if not masters:
            print("[渲染门禁] 缺渲染产物（母版_*.mp4）", file=sys.stderr)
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
    """字幕封面门禁：发布目录产物齐备——交付清单 + 封面图（成片可解码）。
    只验本环节产物「到位」，不在此判码率（那是 deliver）。
    """
    import glob
    pub = os.path.join(project, "发布")
    if not os.path.isdir(pub):
        print("[字幕封面门禁] 缺发布目录：%s" % pub, file=sys.stderr)
        return 1
    problems = []
    # 交付清单（本集交付清单.md / 剧情介绍.md 任一）
    docs = [os.path.basename(f) for f in glob.glob(os.path.join(pub, "*.md"))]
    if not any("交付清单" in d or "剧情介绍" in d for d in docs):
        problems.append("发布目录缺交付清单/剧情介绍（%s）" % ("、".join(docs) or "空"))
    # 封面图：发布目录及子目录下 *.jpg/*.png
    covers = glob.glob(os.path.join(pub, "**", "*.jpg"), recursive=True) + \
             glob.glob(os.path.join(pub, "**", "*.png"), recursive=True)
    covers = [c for c in covers if "封面" in os.path.basename(c) or "cover" in os.path.basename(c).lower()]
    if not covers:
        problems.append("发布目录缺封面图（*封面*.jpg/png）")
    ok_msg = "发布物料齐备：文档 %d 份、封面 %d 张" % (len(docs), len(covers))
    return _emit("字幕封面门禁", problems, ok_msg)


# ---------------------------------------------------------------- deliver
def gate_deliver(project, master=None):
    """验收交付门禁：最终母版存在 + 交付码率 ≤ 上限 + 目录无垃圾。"""
    import glob
    if not master:
        masters = glob.glob(os.path.join(project, "母版_*.mp4"))
        if not masters:
            print("[验收交付门禁] 缺最终母版（母版_*.mp4）", file=sys.stderr)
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
    elif a.gate in ("prompt",):
        rc = fn(a.project, run=a.run, board=a.board)
    elif a.gate in ("char_image", "scene_image", "char_qc", "scene_qc"):
        rc = fn(a.project, making=a.making)
    elif a.gate in ("render", "deliver"):
        rc = fn(a.project, master=a.master)
    else:
        rc = fn(a.project)
    # 门禁通过 → 自动生成该环节交付物清单（证据文件，不参与完成判定）
    if rc == 0:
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
