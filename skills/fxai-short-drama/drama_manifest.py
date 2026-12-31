#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""短剧任务链「环节交付物清单」生成器：单一职责——只登记每环节的产物与出口门禁结果。

🔴 提示词不改格式：`六段式提示词.md` 由 `export_shot_prompts.py` 按 H3 六段式
   生成保存，格式事实源在该脚本；本生成器只把它登记为 prompt 环节的产物，
   不生成、不改写其任何内容。

设计：
- 清单是「门禁通过的证据文件」，门禁通过后由 drama_gate.py 调 auto_write 自动生成；
  不加入任务链 outputs（否则 task_chain 先查产物会死锁）。
- 统一落点：<集目录>/交付清单/<序号>_<环节id>.md
- 只读任务链.json 取环节的 id/name/source/outputs/gate，不重复定义产物契约。

用法：
  python drama_manifest.py <集目录> write <环节id>         生成/刷新该环节清单
  python drama_manifest.py <集目录> write all             刷新全部有门禁的环节清单
  python drama_manifest.py <集目录> verify <环节id>        校验清单存在且产物到位
  python drama_manifest.py <集目录> verify all            校验全部清单

集成（脚本内调用）：
  drama_manifest.auto_write(project, gate_id)   # 门禁通过后写清单
"""
import os
import sys
import json
import glob
import argparse
import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
CHAIN = "任务链.json"
MD_DIR = "交付清单"
# 提示词格式事实源（只在清单里注明，不改其内容）
PROMPT_SRC = "export_shot_prompts.py"


def _load_chain(project):
    """取环节契约：优先任务链.json；老项目未建链时降级用 drama_init.build_tasks。"""
    p = os.path.join(project, CHAIN)
    if os.path.isfile(p):
        try:
            with open(p, encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    # 降级：从唯一真源取默认十环节契约（探测已落盘的母版尺寸）
    try:
        import drama_init as DI
        import glob
        w, h = 704, 1280
        masters = (glob.glob(os.path.join(project, "原版_*.mp4"))
                   or glob.glob(os.path.join(project, "母版_*.mp4")))
        if masters:
            import re
            m = re.search(r"(\d+)x(\d+)", os.path.basename(masters[0]))
            if m:
                w, h = int(m.group(1)), int(m.group(2))
        return {"tasks": DI.build_tasks(os.path.abspath(project), w, h)}
    except Exception:
        return None


def _find_task(data, tid):
    if not data:
        return None
    for i, t in enumerate(data.get("tasks") or []):
        if t.get("id") == tid:
            return i + 1, t
    return None


def _img_size(path):
    try:
        from PIL import Image
        with Image.open(path) as im:
            return "%dx%d" % im.size
    except Exception:
        pass
    try:
        with open(path, "rb") as f:
            head = f.read(24)
        if head[:8] == b"\x89PNG\r\n\x1a\n":
            return "%dx%d" % (int.from_bytes(head[16:20], "big"),
                              int.from_bytes(head[20:24], "big"))
    except Exception:
        pass
    return ""


def _video_spec(path):
    import subprocess
    try:
        r = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries",
             "stream=width,height:format=duration", "-of", "json", path],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            universal_newlines=True, timeout=60)
        if r.returncode != 0:
            return ""
        info = json.loads(r.stdout)
        v = next((s for s in (info.get("streams") or [])
                  if s.get("width") and s.get("height")), None)
        if not v:
            return ""
        dur = float(((info.get("format") or {}).get("duration") or 0))
        return "%dx%d, %.1fs" % (int(v["width"]), int(v["height"]), dur)
    except Exception:
        return ""


def _spec(rel, full):
    """产物规格：图片尺寸 / 视频分辨率+时长 / 文件大小 / 目录文件数。"""
    if os.path.isdir(full):
        n = sum(len(fs) for _, _, fs in os.walk(full))
        return "目录，%d 文件" % n
    if not os.path.isfile(full):
        return ""
    ext = os.path.splitext(full)[1].lower()
    if ext in (".png", ".jpg", ".jpeg", ".webp"):
        return _img_size(full)
    if ext in (".mp4", ".mov", ".mkv"):
        return _video_spec(full)
    try:
        return "%d B" % os.path.getsize(full)
    except Exception:
        return ""


def _gate_display(tid, gate_cmd):
    """门禁命令可读化：统一显示成 python drama_gate.py <集> <环节id>。"""
    return "python drama_gate.py <集目录> %s" % tid


def _prompt_note(tid):
    if tid not in ("prompt", "h3_prompt"):
        return ""
    return (
        "\n> 🔴 **提示词格式不变**：`六段式提示词.md` 由 `%s` 按 H3 六段式"
        "生成保存，段内标签/代码块/触发词行等格式事实源在该脚本。本清单只登记"
        "产物路径、不生成也不改写提示词内容。\n" % PROMPT_SRC
    )


def auto_write(project, gate_id):
    """门禁通过后自动写该环节清单。失败静默返回 False，不破坏门禁主流程。"""
    try:
        return write_manifest(project, gate_id, gate_passed=True, gate_verified=True)
    except Exception as e:
        print("[交付清单] %s 生成异常：%s" % (gate_id, e), file=sys.stderr)
        return False


def write_manifest(project, gate_id, gate_passed=False, gate_verified=False):
    """生成环节清单。gate_verified=True 仅用于门禁真实通过后的 auto_write。

    CLI 批量 write 不跑门禁，一律标「未验」，不伪造通过证据。
    """
    data = _load_chain(project)
    hit = _find_task(data, gate_id)
    if not hit:
        print("[交付清单] 任务链无环节：%s" % gate_id, file=sys.stderr)
        return False
    seq, task = hit
    ep = os.path.basename(os.path.abspath(project))
    md_dir = os.path.join(project, MD_DIR)
    os.makedirs(md_dir, exist_ok=True)
    out = os.path.join(md_dir, "%02d_%s.md" % (seq, gate_id))

    outputs = task.get("outputs") or []
    rows = []
    all_ok = True
    for o in outputs:
        full = o if os.path.isabs(o) else os.path.join(project, o)
        exists = os.path.exists(full)
        all_ok = all_ok and exists
        spec = _spec(o, full) if exists else ""
        rows.append((o, "到位" if exists else "缺失", spec))

    stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    if gate_verified:
        gate_mark = "通过（门禁实测）"
    elif gate_passed:
        gate_mark = "通过"
    else:
        gate_mark = "未验（批量刷新，未跑门禁）"
    status = "已交付" if (gate_verified and all_ok) else "未交付"

    L = []
    L.append("# 环节交付物清单 · %s（%s）\n" % (task.get("name") or gate_id, gate_id))
    L.append("> 由 `drama_manifest.py` 自动生成，登记本环节产物与出口门禁结果；规范见 `load_drama_spec.py 07`（任务链与门禁）。\n")
    L.append("- 集目录：`%s`" % ep)
    L.append("- 环节序号：%d / %d" % (seq, len(data.get("tasks") or [])))
    L.append("- 来源：`%s`" % (task.get("source") or ""))
    L.append("- 出口门禁：`%s` — **%s**" % (_gate_display(gate_id, task.get("gate")), gate_mark))
    L.append("- 生成时间：%s" % stamp)
    L.append("- 交付状态：**%s**\n" % status)
    L.append("## 本环节交付物\n")
    L.append("| # | 产物（相对集目录） | 状态 | 规格 |")
    L.append("|---|---|---|---|")
    if rows:
        for i, (o, st, spec) in enumerate(rows, 1):
            L.append("| %d | `%s` | %s | %s |" % (i, o, st, spec))
    else:
        L.append("| — | （本环节产物由门禁判据内联校验，无独立文件） | — | — |")
    L.append("")
    note = _prompt_note(gate_id)
    if note:
        L.append(note)
    L.append("---\n")
    L.append("门禁退出码 0＝通过；本清单在门禁通过后自动生成，是验收凭证，不参与 `task_chain.py` 的完成判定。\n")

    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(L))
    print("[交付清单] %s 已写：%s（%s）" % (gate_id, os.path.relpath(out, project), status))
    return True


def verify_manifest(project, gate_id):
    """校验清单存在且登记的产物到位。退出码语义：0=过，1=未过，2=参数错误。"""
    data = _load_chain(project)
    hit = _find_task(data, gate_id)
    if not hit:
        print("[交付清单] 任务链无环节：%s" % gate_id, file=sys.stderr)
        return 2
    _, task = hit
    md = os.path.join(project, MD_DIR, "*_%s.md" % gate_id)
    files = glob.glob(md)
    if not files:
        print("[交付清单] 缺环节清单：交付清单/*_%s.md" % gate_id, file=sys.stderr)
        return 1
    with open(files[0], encoding="utf-8") as f:
        txt = f.read()
    if "交付状态：**已交付**" not in txt:
        print("[交付清单] %s 清单状态非「已交付」" % gate_id, file=sys.stderr)
        return 1
    for o in task.get("outputs") or []:
        full = o if os.path.isabs(o) else os.path.join(project, o)
        if not os.path.exists(full):
            print("[交付清单] %s 产物缺失：%s" % (gate_id, o), file=sys.stderr)
            return 1
    print("[交付清单] %s 通过：清单齐备、产物到位" % gate_id)
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="短剧环节交付物清单")
    ap.add_argument("project", help="集目录")
    ap.add_argument("action", choices=["write", "verify"])
    ap.add_argument("gate", help="环节id，或 all")
    ap.add_argument("--verified", action="store_true",
                    help="write 时确认门禁已实测通过（默认未验，不伪造通过证据）")
    a = ap.parse_args(argv)
    if not os.path.isdir(a.project):
        print("项目目录不存在：%s" % a.project, file=sys.stderr)
        return 2
    data = _load_chain(a.project)
    if not data:
        print("环节契约不可用（缺 任务链.json 且无法降级）：%s" % a.project, file=sys.stderr)
        return 2

    if a.gate == "all":
        ids = [t.get("id") for t in (data.get("tasks") or []) if t.get("id")]
        rc = 0
        for tid in ids:
            if a.action == "write":
                write_manifest(a.project, tid, gate_verified=a.verified)
            else:
                r = verify_manifest(a.project, tid)
                rc = rc or r
        return rc

    if a.action == "write":
        ok = write_manifest(a.project, a.gate, gate_verified=a.verified)
        return 0 if ok else 1
    return verify_manifest(a.project, a.gate)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
