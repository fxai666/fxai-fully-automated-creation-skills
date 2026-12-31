#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""角色替换任务链立项：建目录 + 需求.md + 交付清单.json(骨架) + 任务链.json。

用法：
  python swap_init.py --name <项目名> --src <源片> --mode <模式> --brief "<原始需求>" [--ref <参考图>] [--workspace <工作区根>]

把角色替换登记成一条创作管线（pipeline=role-swap），生成 8 节点任务链：
  理解需求 → 立项建档 → 素材检测 → 提示词定稿 → 渲染出片 → 原片对比 → 收尾清理 → 验收交付

立项落盘（与 MV 同一套命名 / 逻辑名规范，见 fxai-standard/scripts/load_std_spec.py 14 第三节）：
- 生成 文件索引.json：创作文档按「逻辑名」引用，物理名带交付链序号（04_提示词定稿_01_提示词.md）。
- 逻辑名 提示词.md 落全局 H3 六段式标准骨架，格式与其它管理器一致。
- 交付验收文件名由 chain_run.py 按任务链位置补零两位生成（01_…_交付验收.md）。

职责边界（与 fxai-standard/scripts/load_std_spec.py 14、15 一致）：
- 本脚本只做立项落盘，不跑任何门禁、不写节点状态（状态由 chain_run.py 执行当场写回）。
- 门禁命令里所有路径写绝对真实路径（全局 python_exe + 技能根），保证 chain_run.py 直接可执行。
- 具名模式差异只体现在 交付清单.json 的 需求.工作流模式 与提示词节点 spec，节点骨架全模式通用。
"""
import os
import sys
import json
import argparse
import importlib.util as _util

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_DIR = os.path.dirname(HERE)                       # fxai-face-edit
SKILLS_ROOT = os.path.dirname(SKILL_DIR)                # skills 根
STD = SKILLS_ROOT                                       # fxai-standard 等与本级平级


def _load(name, path):
    s = _util.spec_from_file_location(name, path)
    m = _util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


# 理解需求通用类（链首节点唯一实现）
NeedsFlow = _load("needs_flow", os.path.join(
    SKILLS_ROOT, "fxai-understand-needs", "scripts", "needs.py")).NeedsFlow

# 文件索引适配器（逻辑名 ↔ 带链序号物理名），与 MV 同一套命名规范
FI = _load("file_index_swap", os.path.join(
    SKILLS_ROOT, "fxai-standard", "scripts", "file_index.py"))


def load_global():
    p = os.path.join(os.path.expanduser("~"), ".workbuddy", "fxai_global.json")
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def workspace(default=""):
    ws = default or os.environ.get("FXAI_WORKSPACE", "")
    if ws and os.path.isdir(ws):
        return ws
    raise RuntimeError("未定位工作区：请传 --workspace <含项目分类的目录> 或设 FXAI_WORKSPACE")


def write_delivery(path, name, mode, src, ref, brief):
    """最小合规骨架：需求.工作流模式 必填；原始素材登记 source=reuse 路径。"""
    from datetime import datetime, timedelta
    now = (datetime.now() + timedelta(hours=8)).strftime("%Y-%m-%dT%H:%M:%S+08:00")
    raw = {"原片": os.path.basename(src), "来源": src}
    if ref:
        raw["参考图"] = os.path.basename(ref)
        raw["参考图来源"] = ref
    data = {
        "项目名": name,
        "创建时间": now,
        "状态": "进行中",
        "需求": {
            "工作流模式": mode,
            "原始需求": (brief or "").strip(),
        },
        "原始素材": raw,
        "生成链路": {"脚本": "fxai-face-edit/scripts/char_swap.py"},
    }
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")


def write_making(path, src, ref):
    """来源登记锚点（14 册第三节契约）：素材逐对象标 reuse，不含出图管线的生成配置。"""
    sources = {"原片": {"mode": "reuse", "rel": src}}
    if ref:
        sources["参考图"] = {"mode": "reuse", "rel": ref}
    data = {"char_sources": {}, "scene_sources": {}, "material_sources": sources}
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")


def build_tasks(py, proj, src, mode, prompt_rel, ref, sticker=False):
    """8 节点任务链；--sticker 时在验收交付前追加仙宫云贴片节点。

    gate/run 全用绝对路径，chain_run.py 可直接执行。
    """
    q = lambda s: '"%s"' % str(s).replace('"', '\\"')
    Q = q(py)
    gate = lambda sub: os.path.join(SKILLS_ROOT, "fxai-standard", "scripts", sub)
    shot = lambda sub: os.path.join(HERE, sub)
    MB = os.path.join(SKILLS_ROOT, "fxai-common", "master_build.py")

    # 程序化规范供料：规范全文内嵌在 ../specs/spec_*.py，加载器按 key 吐全文。
    # 每个节点声明 feeds（读取命令/加载凭据/验资料），chain_run.py 执行时程序直读，
    # 模型不必再翻任何 MD 手册。MD 路牌 spec 保留仅为人类溯源，不再是执行依赖。
    loader = shot("load_swap_spec.py")
    LD = q(loader)

    def feeds(stage, keys, role="执行者"):
        """每个 key 生成一条供料条目：读取命令吐全文 + 独立落/验加载凭据。"""
        out = []
        for key in keys:
            out.append({
                "layer": "swap_spec", "stage": "%s/%s" % (stage, key), "role": role,
                "when": "角色替换链规范（程序直读，开工必读；替代翻 MD 手册）",
                "读取命令": "%s %s %s" % (Q, LD, key),
                "加载凭据命令": "%s %s --stamp %s <项目根>" % (Q, LD, key),
                "验资料命令": "%s %s --check-stamp %s <项目根>" % (Q, LD, key),
            })
        return out

    def spec_cmd(keys):
        """spec 路牌改为程序供料命令（零 MD 路径，执行依赖全走 feeds）。"""
        return ["%s %s %s" % (Q, LD, k) for k in keys]

    # 渲染闭环命令：shot_pipeline.py 内部完成 切段→替换→嵌回→接缝→全片质检→重跑。
    # --ref 传实参考图；口播唇形同步不传参考图时用空哨兵 " "（节点8 返回 None，不换人）。
    ref_arg = ref if ref else " "
    render_cmd = ("%s %s %s --ref %s --prompt %s --work-dir 临时文件/镜头 \
--out 成片.mp4 --subdir 视频替换"
                  % (Q, q(shot("shot_pipeline.py")), q(src), q(ref_arg),
                     q(prompt_rel)))
    # 原片对比：make_compare.py 按源片画幅自动选 横屏 vstack / 竖屏 hstack，
    # 直接输出 原片对比.mp4 + <对比片>.meta.json（同源指纹）。规则全在程序里。
    compare_cmd = "%s %s --source %s --result 成片.mp4 --out 原片对比.mp4" % (
        Q, q(shot("make_compare.py")), q(src))

    p_needs = os.path.join(SKILLS_ROOT, "fxai-understand-needs", "scripts", "needs.py")
    intent = NeedsFlow(proj).first_node(
        name="理解需求",
        spec=["fxai-understand-needs/load_needs_spec.py 01"],
        gate_cmd="%s %s . gate" % (Q, q(p_needs)),
    )
    tasks = [
        intent,
        {"id": "init", "name": "立项建档", "source": "generate", "run": "",
         "outputs": ["需求.md", "交付清单.json", "任务链.json", "制作.json", "文件索引.json"],
         "spec": spec_cmd(["07", "12"]),
         "feeds": feeds("立项建档", ["07", "12"]),
         "gate": "%s %s . files 需求.md 交付清单.json 任务链.json 制作.json 文件索引.json" % (Q, q(gate("chain_gate.py")))},
        {"id": "material", "name": "素材检测", "source": "reuse",
         "run": "%s %s %s --out-dir ." % (Q, q(shot("shot_gate.py")), q(src)),
         "outputs": ["gate.json"],
         "spec": spec_cmd(["06", "12"]),
         "feeds": feeds("素材检测", ["06", "12"]),
         "gate": "%s %s . files gate.json" % (Q, q(gate("chain_gate.py")))},
        # 提示词按全局 H3 六段式标准格式落盘（逻辑名）；门禁校验六段齐全 + 无【】占位符。
        # 骨架由建链脚本用公共渲染器落标准版式，AI/人只替换段内真值、不改版式。
        {"id": "prompt", "name": "提示词定稿", "source": "generate", "run": "",
         "outputs": [prompt_rel],
         "spec": spec_cmd(["12", "h3-02"]),
         "feeds": feeds("提示词定稿", ["12", "h3-02"]),
         "gate": "%s %s . %s" % (Q, q(shot("swap_prompt_gate.py")), q(prompt_rel))},
        {"id": "render", "name": "渲染出片", "source": "generate",
         "run": render_cmd,
         "outputs": ["成片.mp4"],
         "spec": spec_cmd(["06", "12"]),
         "feeds": feeds("渲染出片", ["06", "12"]),
         "gate": "%s %s . video 成片.mp4" % (Q, q(gate("chain_gate.py")))},
        {"id": "master", "name": "母版生成", "source": "generate",
         "run": "%s %s 成片.mp4" % (Q, q(MB)),
         "outputs": ["母版_<宽>x<高>.mp4"],
         "spec": ["%s %s --help" % (Q, q(MB))],
         "gate": "%s %s 成片.mp4 --verify" % (Q, q(MB))},
        # 原片对比：run 生成对比片 + 同源指纹，gate 用 --verify 校验与当前成片同源
        # （成片重出后旧对比片判过期）。画幅方向、帧数、音轨规则全在 make_compare.py 里。
        # 两个产物都写进 outputs：白名单据此保留，不会被收尾清理误删。
        {"id": "compare", "name": "原片对比", "source": "generate",
         "run": compare_cmd,
         "outputs": ["原片对比.mp4", "原片对比.mp4.meta.json"],
         "spec": spec_cmd(["07", "std-01"]),
         "feeds": feeds("原片对比", ["07", "std-01"]),
         "gate": "%s %s --verify 原片对比.mp4" % (Q, q(shot("make_compare.py")))},
        {"id": "cleanup", "name": "收尾清理", "source": "generate",
         "run": "%s %s . --apply" % (Q, q(os.path.join(
             SKILLS_ROOT, "fxai-project-clean", "scripts", "clean_project.py"))),
         "outputs": ["交付清单.json"],
         "spec": spec_cmd(["clean-01"]),
         "feeds": feeds("收尾清理", ["clean-01"]),
         "gate": "%s %s . --verify" % (Q, q(os.path.join(
             SKILLS_ROOT, "fxai-project-clean", "scripts", "clean_project.py")))},
    ]
    # 仙宫云信息贴片：按需环节（--sticker 才进链）。独立技能 fxai-xiangongyun-infocard，
    # swap_sticker.py 为薄封装；命名按公共规范 成片_<宽>x<高>_仙宫云.mp4（MP4）。
    # 位置在「收尾清理」之后、「验收交付」之前：贴片产物不被清理误删，交付时纳入验收。
    if sticker:
        tasks.append(
            {"id": "sticker", "name": "仙宫云贴片", "source": "generate",
             "run": "%s %s %s" % (Q, q(shot("swap_sticker.py")), q(proj)),
             "outputs": ["成片_<宽>x<高>_仙宫云.mp4"],
             "spec": spec_cmd(["12"]),
             "feeds": feeds("仙宫云贴片", ["12"]),
             "gate": "%s %s %s --verify" % (Q, q(shot("swap_sticker.py")), q(proj))})
    tasks.append(
        {"id": "deliver", "name": "验收交付", "source": "generate", "run": "",
         "outputs": ["成片.mp4", "母版_<宽>x<高>.mp4"],
         "spec": spec_cmd(["12", "07"]) + ["%s %s 01" % (Q, q(gate("load_std_spec.py")))],
         "feeds": feeds("验收交付", ["12", "07"]),
         "gate": "%s %s . --strict" % (Q, q(gate("check_project_clean.py")))})
    for t in tasks:
        t["status"] = "pending"
        t["started_at"] = ""
        t["finished_at"] = ""
        t["gate_result"] = ""
    return {"pipeline": "role-swap", "chain_prefix": "", "tasks": tasks}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True, help="项目名（工作区下的目录名）")
    ap.add_argument("--src", required=True, help="源片路径（绝对路径，服务端可读）")
    ap.add_argument("--mode", required=True, help="工作流模式：默认角色替换/只换脸/主体替换/全场景替换/口播唇形同步")
    ap.add_argument("--brief", default="", help="用户原始需求，原样落盘 需求.md")
    ap.add_argument("--ref", default="", help="参考图路径（可选；口播唇形同步不传）")
    ap.add_argument("--workspace", default="", help="工作区根（含项目分类的绝对路径；或用 FXAI_WORKSPACE 环境变量）")
    ap.add_argument("--prompt-file", default="提示词.md", help="项目内提示词相对路径")
    ap.add_argument("--sticker", action="store_true",
                    help="追加仙宫云信息贴片环节（按需；默认不加，链仍 8 节点）")
    args = ap.parse_args()

    ws = workspace(args.workspace)
    proj = os.path.join(ws, args.name)
    os.makedirs(proj, exist_ok=True)
    gcfg = load_global()
    py = gcfg.get("python_exe") or sys.executable

    # 链首通用件落盘需求（confirmed=false，待用户确认）
    NeedsFlow(proj).write(args.brief, args.name)
    write_delivery(os.path.join(proj, "交付清单.json"), args.name, args.mode,
                   args.src, args.ref, args.brief)
    write_making(os.path.join(proj, "制作.json"), args.src, args.ref)
    chain = build_tasks(py, proj, args.src, args.mode, args.prompt_file, args.ref,
                        sticker=args.sticker)
    with open(os.path.join(proj, "任务链.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(chain, f, ensure_ascii=False, indent=2)
        f.write("\n")

    # 逻辑名 → 带链序号物理名映射（与 MV 同一套 file_index 规范；须在任务链落盘后建）
    FI.build(proj)
    # 逻辑名 提示词按模式落对应 H3 六段式骨架（已存在不覆盖）；骨架按 mode 分发
    pg = _load("swap_prompt_gate", os.path.join(HERE, "swap_prompt_gate.py"))
    pg.main(["--emit", proj, args.prompt_file, "--mode", args.mode])

    # fxai_project 建档（项目清单 _fxai_project.json）
    try:
        fxp = _load("fxai_project", os.path.join(
            SKILLS_ROOT, "fxai-standard", "scripts", "fxai_project.py"))
        fxp.cmd_init(proj, argparse.Namespace(
            root=proj, title=args.name, category=None, skill="fxai-face-edit",
            summary=None))
    except Exception as e:
        print("[swap_init] 项目清单建档跳过：%s" % e, file=sys.stderr)

    print("[swap_init] 立项完成：%s" % proj)
    print("[swap_init] 模式：%s" % args.mode)
    print("[swap_init] 任务链：%s（%d 节点，chain_run.py status / next 查下一步）"
          % (os.path.join(proj, "任务链.json"), len(chain["tasks"])))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
