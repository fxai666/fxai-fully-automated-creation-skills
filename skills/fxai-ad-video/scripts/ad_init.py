#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""广告片立项：建目录 + 需求.md(用户原始需求) + 制作.json + project_def.json
+ 广告立项单.md(骨架) + 任务链.json + 文件索引.json。

架构与 fxai-story-mv/scripts/story_init.py 同构（任务链程序化管线）：
- 立项只产出音乐/画面之前的任务产物，并把用户原始需求落盘 需求.md，供链首
  「理解需求」由执行器拼进系统提示词递给模型。
- 任务链每个环节单一职责：来源入 → 职责(run) → 门禁出(gate，验最终产物)
  → 交付验收落盘。广告策划独立成环节，配独立角色与门禁。
- 交互名一律用任务名称（name 字段），序号/id 只在程序内部作索引。

用法：
  python ad_init.py --project=<项目名> --brief=<用户原始需求> [--orientation=landscape|portrait]
                    [--route=<A|B|C|D>] [--duration=<秒>] [--brand=<品牌名>]
"""
import os
import sys
import json
import re
import argparse
import importlib.util as _iu

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_DIR = os.path.dirname(HERE)
PARENT = os.path.dirname(SKILL_DIR)          # skills 根


# === 动态加载相邻公共模块（跨技能，只读）===
def _load(name, relpath, key=None):
    d = SKILL_DIR
    for _ in range(8):
        c = os.path.join(d, relpath)
        if os.path.isfile(c):
            s = _iu.spec_from_file_location(key or name, c)
            m = _iu.module_from_spec(s)
            s.loader.exec_module(m)
            return m
        d = os.path.dirname(d)
    raise RuntimeError("未找到 %s（%s）" % (name, relpath))


fi = _load("file_index", os.path.join("fxai-standard", "scripts", "file_index.py"), "ad_fi")
FN = _load("ad_file_names", os.path.join("fxai-ad-video", "scripts", "ad_file_names.py"), "ad_fn")
ADSPEC = _load("load_ad_spec", os.path.join("fxai-ad-video", "scripts", "load_ad_spec.py"),
               "ad_spec_loader_init")
ADFEED = _load("load_ad_feed", os.path.join("fxai-ad-video", "scripts", "load_ad_feed.py"),
               "ad_feed_loader_init")
FEEDER = _load("feeder_registry", os.path.join("fxai-standard", "scripts", "feeder_registry.py"),
               "ad_feeder_registry")
ADVIS = _load("ad_visual_chain", os.path.join("fxai-ad-visual-design", "scripts", "ad_visual_chain.py"),
              "ad_visual_chain")
H3_NODE = _load("h3_pipeline_node", os.path.join("fxai-h3-video-prompt", "scripts", "h3_pipeline_node.py"),
                "h3_pipeline_node")
NAMING = _load("video_chain_naming", os.path.join("fxai-standard", "scripts", "video_chain_naming.py"),
               "video_chain_naming")
RSD = _load("render_out_dirs", os.path.join("fxai-standard", "scripts", "render_out_dirs.py"),
            "ad_render_out_dirs")
NeedsFlow = _load("needs", os.path.join("fxai-understand-needs", "scripts", "needs.py"),
                  "ad_needs").NeedsFlow


def _workspace():
    for env in ("FXAI_WORKSPACE", "FXAI_AD_WORKSPACE", "FXAI_WORKSPACE_ROOT"):
        ws = os.environ.get(env) or ""
        if ws and os.path.isdir(ws):
            return ws
    raise RuntimeError("未定位工作区：请设 FXAI_WORKSPACE=<工作区目录>（含 config.json）")


def _sound_mode(narrative, sound_mode):
    """默认口径：未明确要求外置配音时一律内置语音（模型出声）；解说式→内置解说，其余→内置台词。"""
    mode = ADVIS.normalize_sound_mode(sound_mode)
    if mode:
        return mode
    return "内置解说" if narrative == "解说式" else "内置台词"


def write_making(path, orientation, route, duration, brand, narrative="", sound_mode=""):
    w, h = FN.default_size(orientation)
    mode = _sound_mode(narrative, sound_mode)
    data = {
        "pipeline": "ad-video",
        "video_size": [w, h],
        "orientation": orientation,
        "route": route or "",
        "narrative_mode": narrative or "",
        "sound_mode": mode,
        "duration_target": duration or 0,
        "brand": brand or "",
        "prompt_rules": {"no_text_in_frame": True},
        "char_sources": {},     # 逐对象来源登记（生成/复用）——B 维度来源范式
        "scene_sources": {},
        "nodes": [],
    }
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")


def write_project_def(path, project, brief, orientation, route, duration, brand,
                      narrative="", sound_mode="", slug=""):
    slug, server_sd, video_sd = RSD.project_dirs(
        project, category="ad", skill="fxai-ad-video", slug=slug)
    mode = _sound_mode(narrative, sound_mode)
    data = {
        "title": project,
        "slug": slug,
        "type": "ad",
        "server_subdir": server_sd,
        "video_subdir": video_sd,
        "theme": brief or project,
        "route": route or "",
        "narrative_mode": narrative or "",
        "sound_mode": mode,
        "duration_target": duration or 0,
        "brand": brand or "",
        "orientation": orientation,
        "source": {"global_config": "fxai_global.json"},
        "note": "广告片项目定义；制作路线/时长/品牌在立项单定死，下游按单一职责各环节推进。",
    }
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")


def write_ad_brief(path, project, brand, route, duration, orientation, narrative="", sound_mode=""):
    """落盘广告立项单骨架（人工节点产物；七字段由执行器在 立项 环节填全）。

    骨架取自 specs/ 下独立的广告立项单数据文件（经加载器 get_template 取），
    不在此重写一遍——模板与项目产物单一真相源，且每个模板只维护自己那份。
    """
    text = ADSPEC.get_template("广告立项单")
    text = text.replace("<项目名>", project)
    if brand:
        text = text.replace("<主体名>", brand)
    if duration:
        text = text.replace("<目标秒数>", "%ss" % duration)
    if route:
        text = text.replace("<A 产品演示 / B 品牌蒙太奇 / C 静图运镜旅拍 / D 氛围片>", route)
    if narrative:
        text = text.replace("<解说式 / 剧情式>（解说式=画外旁白与画面同步；剧情式=角色镜内台词自己说）", narrative)
        line = "后期配音" if ADVIS.normalize_sound_mode(sound_mode) == "外置配音" else "系统生成音"
        text = text.replace("<系统生成音 / 后期配音>（由叙事模式派生：剧情式→系统生成音，解说式→后期配音）", line)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text if text.endswith("\n") else text + "\n")


def write_chain(path, gcfg, project, orientation, narrative="", sound_mode=""):
    """登记广告片任务链（单一职责 + 统一范式 + 任务名黑盒封装）。

    序列：理解需求 → 立项 → 广告策划 → 口播脚本 → 场景设计 → 分镜设计 →
    H3提示词转换 → 素材生成 → 配音节拍 → 画面混排 → 后期包装 → 成片组装 → 广告视觉设计 → 收尾清理 → 验收交付

    设计三段（场景设计 → 分镜设计 → H3提示词转换）与短剧 / 剧情 MV 同构，两种叙事模式
    共用；立项把 narrative_mode 写进链级契约，下游生成段按模式整链分流（解说式=剧情
    MV 提供声音型、剧情式=短剧人物对话模式，均经 task_entry.py 按任务名分发）。

    - run/gate 一律经 task_entry.py <任务名> run|gate（工具封装在入口内部，链条只见任务名）。
    - 广告策划是独立环节：独立 run + 独立门禁 + 独立角色（广告策略总监）。
    - 每环节 gate 不得空；质检并入出图节点门禁，不单设质检节点。
    """
    py = gcfg.get("python_exe") or sys.executable
    ENTRY = os.path.join(HERE, "task_entry.py")
    NEED = os.path.join(PARENT, "fxai-understand-needs", "scripts", "needs.py")
    q = lambda s: '"%s"' % str(s).replace('"', '\\"')
    Q = q(py)
    E = q(ENTRY)

    # 任务名黑盒封装：链条只见「task_entry.py <任务名> run|gate」，工具关在入口内部。
    def run(task):  return "%s %s %s run" % (Q, E, q(task))
    def gate(task): return "%s %s %s gate" % (Q, E, q(task))

    # 规范加载命令：广告规范已固化进程序（无 md 手册），spec 字段给加载命令而非 md 路径。
    # chain_run 执行当场输出"应读规范：<命令>"，执行者跑命令取规范全文。
    LOAD = os.path.join(HERE, "load_ad_spec.py")
    def SP(*keys):  return "%s %s %s" % (Q, q(LOAD), " ".join(keys))
    def TPL(name):  return "%s %s --template %s" % (Q, q(LOAD), q(name))
    STD_LOAD = os.path.join(PARENT, "fxai-standard", "scripts", "load_std_spec.py")
    MASTER_BUILD = os.path.join(PARENT, "fxai-common", "master_build.py")
    def SSP(*keys):  return "%s %s %s" % (Q, q(STD_LOAD), " ".join(keys))

    # 供料层加载命令：每环节开工时 chain_run 真实执行，把该环节要消费的物料喂给模型。
    # 数据按单一职责拆在 feeders/，加载器动态聚合；链条只写读取命令，不见供料正文。
    FEED = os.path.join(HERE, "load_ad_feed.py")
    def FEE(sid, role):
        rows = [{"layer": "ad_feed", "stage": sid, "role": role,
                 "when": "本环节开工必读：要消费的内容/物料/数据/规范 + 公共锁",
                 "读取命令": "%s %s --feeds-for %s" % (Q, q(FEED), q(sid)),
                 "加载凭据命令": "%s %s --stamp %s <项目根>" % (Q, q(FEED), q(sid)),
                 "验资料命令": "%s %s --check-stamp %s <项目根>" % (Q, q(FEED), q(sid))}]
        pub = ADFEED.STAGES_DATA.get(sid)
        for pf in (getattr(pub, "PUBLIC_FEEDS", []) if pub else []):
            f = FEEDER.layer_feed(pf["layer"], pf["stage"], pf.get("role", ""), pf.get("when", ""))
            if f:
                rows.append(f)
        return rows

    # 广告法合规禁用词清单：生成文案/台词前前置注入，两处共用同一份 ad_compliance.py 签名。
    COMP = os.path.join(HERE, "ad_compliance.py")
    def COMP_FEE(role):
        return {"layer": "ad_compliance", "stage": "banned_words", "role": role,
                "when": "生成文案/台词前必读：广告法禁用词清单（前置注入，写入即命中门禁）",
                "读取命令": "%s %s --list ." % (Q, q(COMP)),
                "加载凭据命令": "%s %s --stamp <项目根>" % (Q, q(COMP)),
                "验资料命令": "%s %s --check-stamp <项目根>" % (Q, q(COMP))}

    proj_dir = os.path.dirname(os.path.abspath(path))
    V_FINAL = FN.video_name(FN.VIDEO_BASE_FINAL, proj_dir, orientation)

    # 链首「理解需求」：全管线通用 NeedsFlow，用户确认后门禁才放行。
    intent = NeedsFlow(".").first_node(
        name="理解需求",
        spec=["fxai-understand-needs/load_needs_spec.py 01"],
        gate_cmd="%s %s . gate" % (Q, q(NEED)),
        role="广告需求分析师",
    )
    # 供料层：链首在通用规范直读（first_node 已带 needs_spec feeds）之外，追加本产线物料
    intent["feeds"] = intent.get("feeds", []) + FEE("intent", "广告需求分析师")

    tasks = [
        intent,
        {"id": "init", "name": "立项", "source": "generate", "run": run("立项"),
         "outputs": [FN.AD_BRIEF, FN.MAKING_NAME, FN.PROJECT_DEF, FN.CHAIN_NAME],
         "spec": [SP("01"), TPL("广告立项单")], "feeds": FEE("init", "制片人"),
         "gate": gate("立项")},
        {"id": "planning", "name": "广告策划", "source": "generate", "run": run("广告策划"),
         "outputs": [FN.AD_PLANNING],
         "spec": [SP("07", "08", "10"), TPL("广告策划案")], "feeds": FEE("planning", "广告策略总监"),
         "gate": gate("广告策划"), "role": "广告策略总监"},
        {"id": "script", "name": "口播脚本", "source": "generate", "run": run("口播脚本"),
         "outputs": [FN.VOICE_SCRIPT],
         "spec": [SP("01", "10"), TPL("口播稿")], "feeds": FEE("script", "广告文案"),
         "gate": gate("口播脚本"), "role": "广告文案"},
        {"id": "scene_design", "name": "场景设计", "source": "generate", "run": run("场景设计"),
         "outputs": [FN.SCENE_DESIGN],
         "spec": [SP("02", "10"), TPL("场景设计")], "feeds": FEE("scene_design", "摄影指导"),
         "gate": gate("场景设计"), "role": "摄影指导"},
        {"id": "storyboard", "name": "分镜设计", "source": "generate", "run": run("分镜设计"),
         "outputs": [FN.STORYBOARD_TABLE],
         "spec": [SP("02", "10"), TPL("分镜表")], "feeds": FEE("storyboard", "分镜师"),
         "gate": gate("分镜设计"), "role": "分镜师"},
        H3_NODE.node(
            py=py,
            run="%s %s --apply ." % (Q, q(os.path.join(HERE, "ad_h3_convert.py"))),
            name=NAMING.standard("h3_prompt")["name"],
            outputs=[FN.SIX_PROMPT],
            intermediates=["_tmp/_h3_payload.json"],
            profile="narrative", review_id="ad_prompt",
            上报目标="storyboard", role="提示词审核官", 生成角色="H3提示词工程师",
            feeds=FEE("h3_prompt", "H3提示词工程师"),
        ),
        {"id": "material", "name": "素材生成", "source": "mixed", "run": run("素材生成"),
         "outputs": [FN.SCENE_IMAGE_1],
         "spec": [SP("03")], "feeds": FEE("material", "美术指导"),
         "gate": gate("素材生成"), "role": "美术指导"},
        {"id": "voice", "name": "配音节拍", "source": "generate", "run": run("配音节拍"),
         "outputs": [FN.VOICE_TIMECODE],
         "spec": [SP("04")], "feeds": FEE("voice", "录音师"),
         "gate": gate("配音节拍"), "role": "录音师"},
        {"id": "visual", "name": "画面混排", "source": "generate", "run": run("画面混排"),
         "outputs": [FN.TIMELINE],
         "intermediates": [FN.video_name(FN.VIDEO_BASE_MASTER, proj_dir, orientation)],
         "spec": [SP("06"), TPL("时间线"), SSP("10")], "feeds": FEE("visual", "剪辑师"),
         "gate": gate("画面混排"), "role": "剪辑师"},
        {"id": "master", "name": "母版生成", "source": "generate",
         "run": "%s %s ." % (Q, q(MASTER_BUILD)),
         "outputs": [FN.video_name(FN.VIDEO_BASE_MASTER, proj_dir, orientation)],
         "spec": ["%s %s --help" % (Q, q(MASTER_BUILD))],
         "gate": "%s %s . --verify" % (Q, q(MASTER_BUILD)), "role": "渲染执行"},
        {"id": "package", "name": "后期包装", "source": "generate", "run": run("后期包装"),
         "outputs": [FN.BRAND_INFO, FN.INFOCARD, FN.COVER_JSON],
         "spec": [SP("05"), TPL("品牌信息"), TPL("信息贴片")], "feeds": FEE("package", "视觉设计师"),
         "gate": gate("后期包装"), "role": "视觉设计师"},
        {"id": "assemble", "name": "成片组装", "source": "generate", "run": run("成片组装"),
         "outputs": [V_FINAL],
         "spec": [SP("06")], "feeds": FEE("assemble", "剪辑师"),
         "gate": gate("成片组装"), "role": "剪辑师"},
        ADVIS.node(*FN.default_size(orientation)),
        {"id": "cleanup", "name": "收尾清理", "source": "generate", "run": run("收尾清理"),
         # 下划线中间产物：声明 outputs 让产物契约非空；chain_run 的产物检查跳过 `_` 前缀，
         # gate 走 clean_project --verify 验净，不依赖产物存在。
         "outputs": ["_清理验收.json"],
         "spec": ["fxai-project-clean/scripts/load_fxai-project-clean_spec.py 01"], "feeds": FEE("cleanup", "制片人"),
         "gate": gate("收尾清理"), "role": "制片人"},
        {"id": "deliver", "name": "验收交付", "source": "generate", "run": run("验收交付"),
         "outputs": [V_FINAL, FN.DELIVERY_MD],
         "spec": [SP("06"), TPL("交付清单"), SSP("01")], "feeds": FEE("deliver", "交付质检官"),
         "gate": gate("验收交付"), "role": "交付质检官"},
    ]

    DEFAULT_ROLE = {
        "init": "制片人", "planning": "广告策略总监", "script": "广告文案",
        "scene_design": "摄影指导", "storyboard": "分镜师", "h3_prompt": "H3提示词工程师",
        "material": "美术指导", "voice": "录音师",
        "visual": "剪辑师", "package": "视觉设计师", "assemble": "剪辑师",
        "ad_visual": "视觉设计师", "cleanup": "制片人", "deliver": "交付质检官",
    }
    for i, t in enumerate(tasks):
        t.setdefault("上报目标", tasks[i - 1]["id"] if i else "")
        t.setdefault("role", DEFAULT_ROLE.get(t.get("id"), ""))
        t["status"] = "pending"
        t["started_at"] = ""
        t["finished_at"] = ""
        t["gate_result"] = ""
        # 文案生成（口播脚本）与台词生成（H3提示词转换）两处前置注入同一份禁用词清单
        if t.get("id") in ("script", "h3_prompt"):
            t.setdefault("feeds", []).append(COMP_FEE(t["role"]))

    # ── 规范/模板也走工具式直读 ────────────────────────────────────────────
    # spec 字段是"人读路牌"（next/status 展示）。其中本技能的可执行加载命令
    # （load_ad_spec.py ...）同时登记为一条 feed：chain_run 在 run 时真实执行它，
    # 把规范/模板全文注入提交给模型——与物料供料同一套工具直读机制。
    # 这样每环节三类内容（用户需求 / 物料数据 / 规范模板）全部程序直读提交。
    # 其它技能的 md 手册（understand-needs / standard / project-clean）不属本技能
    # 程序数据，保持路牌指针、各技能各自维护，不在此重复注入。
    for t in tasks:
        spec_cmds = [s for s in (t.get("spec") or [])
                     if isinstance(s, str) and "load_ad_spec.py" in s]
        for c in spec_cmds:
            tail = c.split("load_ad_spec.py", 1)[-1] if "load_ad_spec.py" in c else c
            m = re.search(r"--template\s+\"?([^\"\s]+)\"?", tail)
            if m:
                toks = ["template:" + m.group(1)]
            else:
                toks = re.findall(r"(?<![A-Za-z0-9_])(?:0[1-9]|1[0-9])(?![A-Za-z0-9_])", tail)
            if not toks:
                continue
            t.setdefault("feeds", []).append({
                "layer": "ad_spec", "stage": t.get("id", ""),
                "role": t.get("role", ""),
                "when": "本环节规范/模板：程序直读全文提交模型（工具式）",
                "读取命令": c,
                "加载凭据命令": " && ".join(
                    "%s %s --stamp %s <项目根>" % (Q, q(LOAD), tk) for tk in toks),
                "验资料命令": " && ".join(
                    "%s %s --check-stamp %s <项目根>" % (Q, q(LOAD), tk) for tk in toks),
            })

    mode = _sound_mode(narrative, sound_mode)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump({"pipeline": "ad-video", "narrative_mode": narrative or "",
                   "sound_mode": mode, "tasks": tasks},
                  f, ensure_ascii=False, indent=2)
        f.write("\n")


def load_global():
    p = os.path.join(os.path.expanduser("~"), ".workbuddy", "fxai_global.json")
    if not os.path.isfile(p):
        return {}
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", required=True, help="项目名（工作区下的目录名）")
    ap.add_argument("--brief", default="", help="用户原始需求文本（原样落盘 需求.md）")
    ap.add_argument("--orientation", default="landscape", choices=("landscape", "portrait"))
    ap.add_argument("--route", default="", help="制作路线 A/B/C/D（可空，立项环节定）")
    ap.add_argument("--narrative", default="", choices=("", "解说式", "剧情式"),
                    help="叙事模式：解说式=画外旁白，剧情式=角色镜内台词")
    ap.add_argument("--sound-mode", default="", choices=ADVIS.SOUND_MODES,
                    help="声音三模式：内置台词 / 外置配音 / 内置解说")
    ap.add_argument("--duration", default=0, type=float, help="目标时长秒数")
    ap.add_argument("--brand", default="", help="客户/品牌名")
    ap.add_argument("--slug", default="", help="项目真实 token（字母/数字/下划线，用于派生 server_subdir）")
    args = ap.parse_args()

    ws = _workspace()
    proj = os.path.join(ws, args.project)
    os.makedirs(proj, exist_ok=True)
    gcfg = load_global()

    # 需求.md + 确认状态初始化（链首「理解需求」的输入源）
    NeedsFlow(proj).write(args.brief, args.project)

    write_making(os.path.join(proj, FN.MAKING_NAME), args.orientation,
                 args.route, args.duration, args.brand, args.narrative, args.sound_mode)
    write_project_def(os.path.join(proj, FN.PROJECT_DEF), args.project, args.brief,
                      args.orientation, args.route, args.duration, args.brand,
                      args.narrative, args.sound_mode, args.slug)
    write_ad_brief(os.path.join(proj, FN.AD_BRIEF), args.project, args.brand,
                   args.route, args.duration, args.orientation, args.narrative, args.sound_mode)
    write_chain(os.path.join(proj, FN.CHAIN_NAME), gcfg, args.project, args.orientation,
                args.narrative, args.sound_mode)

    # 文件索引：把任务链声明的文本创作文档登记为逻辑名 -> 物理名映射
    fi.build(proj)
    renamed = fi.rename(proj, apply=True)
    for logical, physical in renamed:
        print("[ad_init] 物理改名：%s -> %s" % (logical, physical))

    print("[ad_init] 立项完成：%s" % proj)
    print("[ad_init] 任务链：%s（chain_run.py status / next 查下一步）"
          % os.path.join(proj, FN.CHAIN_NAME))
    print("[ad_init] 第一步：理解需求——执行器把 需求.md 拼进系统提示词，"
          "理解意图/目标/注意事项后落盘 需求理解.md，用户确认才放行。")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
