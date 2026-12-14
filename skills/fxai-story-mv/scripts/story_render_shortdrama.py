#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""剧情 MV 渲染节点（短剧工作流路线 · 唯一入口）

单一职责：读已定稿分镜与已质检素材 → 组装短剧 shots → 经 HTTP 提交短剧工作流
→ 合并母版落盘。只出母版（纯画面），不混音、不成片、不烧字幕、不叠封面。
音画合成交给后续环节（story_post.py：合并音频 / 人工审核 / 烧字幕 / 封面 / 成片）。

统一范式：来源入（前序已过门禁的分镜/人物图/场景图/音乐）→ 本环节职责
→ 门禁出（母版，由 story_render_gate.py 验最终产物）。

技术路线（用户 2026-12-14 定）：
  · 不把音乐.wav 传进视频生成工作流；画面人物不张嘴、不说话、不对口型。
  · 走 fxai-short-drama 的 shortdrama 工作流，audio_mode=系统生成。
  · 提示词六段式，无 <d>、无 <Audio>；整体音效只写场景物理声，非叙事音乐固定「无」。
  · 场景分段从分镜剧本读取，不硬编码段数；shot 总时长必须等于音乐.wav 时长。
  · 母版落盘即止；删音轨、替换音乐、环境音效对齐交由「合并音频」环节。

用法：
  python story_render_shortdrama.py <项目目录> --dry-run          # 只解析+门禁，不上传/不提交
  python story_render_shortdrama.py <项目目录>                     # 全量执行
  python story_render_shortdrama.py <项目目录> --pid <已提交ID>     # 续跑：跳过提交，等结果并落母版
"""
import os

# === 文件索引适配器：读写统一走 文件索引.json 映射（一次接线，改名只动字典）===
import importlib.util as _fi_util

def _fi_load():
    import os as _os
    d = _os.path.dirname(_os.path.abspath(__file__))
    for _ in range(6):
        c = _os.path.join(d, "fxai-standard", "scripts", "file_index.py")
        if _os.path.isfile(c):
            s = _fi_util.spec_from_file_location("file_index", c)
            m = _fi_util.module_from_spec(s); s.loader.exec_module(m)
            return m
        d = _os.path.dirname(d)
    raise RuntimeError("未找到 file_index.py")
fi = _fi_load()
# === /文件索引适配器 ===

import re
import sys
import json
import shutil
import tempfile
import argparse
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
for _p in (
    os.path.normpath(os.path.join(HERE, "..", "..", "fxai-short-drama")),
    os.path.normpath(os.path.join(HERE, "..", "..", "fxai-workflow")),
    os.path.normpath(os.path.join(HERE, "..", "..", "fxai-h3-video-prompt")),
    os.path.normpath(os.path.join(HERE, "..", "..", "fxai-audio-video")),
):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import drama_pipeline as DP          # noqa: E402  短剧工作流唯一真相源
import export_shot_prompts as EXP    # noqa: E402  六段式提示词落盘（复用短剧标准格式）
import comfy_client as C             # noqa: E402  服务端一切操作只经 HTTP
from h3_format_gate import audit_ref2va_six_segment   # noqa: E402
from audio_video import KEEP_PERSON_TPL, KEEP_SCENE_TPL  # noqa: E402

DEFAULT_SUBDIR = "shortdrama_yishengxiangyue"
NO_MOUTH = "画面人物全程不张嘴、不对口型，双唇保持自然闭合"
# 短剧路线提示词是纯画面指令：全文禁一切音频语义词（背景音乐无、人不开口、音频后期混入）。
AUDIO_WORDS = ("歌声", "演唱", "画外演唱", "画外音", "画外", "人声", "伴奏", "音色",
               "声音参考", "<Audio", "<S1", "<S2", "(S1)", "(S2)")

# 场景物理音效（只写具体场景声；背景音乐一律「无」）。未登记场景回落到「无额外音效」。
SCENE_SFX = {
    1: "雨声落在潮湿路面与橱窗玻璃上，伞沿滴水声，远处车流声很轻。",
    2: "便利店咖啡机的低鸣，杯碟轻碰声，店内空调底噪。",
    3: "海浪拍岸声，持续的海风声，远处零星海鸟声。",
    4: "汤锅咕嘟声，蒸汽的轻微嘶声，瓷杯放在台面上的轻响。",
    5: "纸张翻动声，纸箱摩擦声，角落小灯细微的电流声。",
    6: "窗外远处车声很轻，台灯细微电流声，被角布料摩擦声。",
    7: "风吹落叶的沙沙声，脚步踩过落叶的脆响。",
    8: "风吹院墙花草的沙沙声，茶杯轻碰小几的脆响。",
    9: "室内极轻的机器低鸣，金属关节转动的细微摩擦声。",
    10: "街道远处车流声，风掠过行道树的沙沙声。",
    11: "远处车流声很轻，夜风掠过窗沿的细微声响。",
    12: "屋檐残水滴落声，远处晨鸟声，空气清透无杂音。",
}
FALLBACK_SFX = "场景自然声，无额外音效。"

# 双人对手戏固定拍库（与 fxai-mv-pipeline/produce_song.py::_STORY_DUET_BEATS 同一份，
# 固化于 fxai-acting-design 02/03/08/09：主动方目光戏 + 接收方延迟反应）。
# 只在分镜本身缺眼神互动时按段号轮换补入，不改分镜原文。
_STORY_DUET_BEATS = [
    "<Subject 1> 抬起眼迎上 <Subject 2> 的目光、眼睫颤了一下，<Subject 2> 低头抿住唇、停半拍再抬起眼接住这道目光",
    "<Subject 1> 迎上 <Subject 2> 的目光、眉心收拢，<Subject 2> 侧过脸避开、咬住下唇、再把脸转回来迎上这道目光",
    "<Subject 2> 先转头迎向 <Subject 1> 的目光、嘴唇动了动又闭住，<Subject 1> 目光跟过去、喉结滚动一下、停住等",
    "<Subject 1> 把目光移到两人中间的地面、睫毛落下，<Subject 2> 转头盯住 <Subject 1> 的侧脸、眼白泛起水光",
    "<Subject 2> 伸手替 <Subject 1> 拂开贴在脸侧的头发、指尖停在耳后，两人目光相接、<Subject 1> 眼睫颤了颤、肩线松下来",
    "<Subject 1> 向前迈半步、低头迎向 <Subject 2> 的目光，<Subject 2> 后退小半步抬起脸接住目光、手指攥住袖口",
]
_GAZE_RE = re.compile("对视|相视|视线|看向他|看向她|看他|看她|目光|迎上")

_HEAD_RE = re.compile(
    r"^##\s*分镜\s*(\d+)\s*[｜|]\s*(.*?)（\s*([\d.]+)\s*s\s*[-~]\s*([\d.]+)\s*s\s*）")
_KV_RE = re.compile(r"^-\s*([A-Za-z_]+)\s*[:：]\s*(.*)$")


# ---------------------------------------------------------------- 解析
def parse_storyboard(path):
    """只读 T4 定稿的分镜剧本：段数、时长、场景图、动作、首帧、续接。不硬编码 23。

    🔴 零越界：设计校验（时间轴连续/总时长/每镜≤10s/场景编排/续接链）归 T4
    `story_scene_design.py --check`，本节点不重复校验，只读定稿并组装。
    """
    if not os.path.isfile(path):
        raise FileNotFoundError("缺分镜剧本：" + path)
    text = open(path, encoding="utf-8").read()
    lines = text.splitlines()
    marks = [(i, _HEAD_RE.match(ln)) for i, ln in enumerate(lines)]
    marks = [(i, m) for i, m in marks if m]
    if not marks:
        raise ValueError("分镜剧本里找不到「## 分镜 N｜…（X.XXs - Y.YYs）」标题")
    shots = []
    for k, (start_line, m) in enumerate(marks):
        end_line = marks[k + 1][0] if k + 1 < len(marks) else len(lines)
        block = lines[start_line + 1:end_line]
        rec = {
            "no": int(m.group(1)),
            "name": m.group(2).strip(),
            "start": float(m.group(3)),
            "end": float(m.group(4)),
            "img": "", "sdesc": "", "cam": "", "camf": "",
            "act": "", "head": "", "relay": False, "scene": 0,
        }
        for ln in block:
            s = ln.strip()
            if s.startswith("引用场景图"):
                rec["scene"] = int(re.sub(r"\D", "", s) or 0)
                continue
            kv = _KV_RE.match(s)
            if kv:
                key, val = kv.group(1), kv.group(2).strip()
                if key in ("img", "sdesc", "cam", "camf", "act", "head"):
                    rec[key] = val
                elif key == "relay":
                    rec["relay"] = ("true" in val.lower() or val in ("1", "是"))
        # 时长只做读取，不做校验——设计校验归 T4，本节点不越界复验
        rec["duration"] = round(rec["end"] - rec["start"], 3)
        shots.append(rec)
    if not shots:
        raise ValueError("分镜剧本无有效分镜")
    return shots


def load_performance_card(path):
    """读既有《表演设计卡.md》：段号 → 具象动作（起；反应拍）。缺文件返回空表。"""
    out = {}
    if not os.path.isfile(path):
        return out
    lines = open(path, encoding="utf-8").read().splitlines()
    cur = None
    for ln in lines:
        m = re.match(r"^##\s*段(\d+)\b", ln.strip())
        if m:
            cur = int(m.group(1))
            continue
        if cur is not None and ln.strip().startswith("- 具象动作："):
            out[cur] = ln.strip().split("：", 1)[1].strip()
            cur = None
    return out


def probe_duration(path, ffprobe):
    out = subprocess.check_output(
        [ffprobe, "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", path])
    return float(out.decode().strip())


def fmt_at(seconds):
    ms = int(round(float(seconds) * 1000))
    m, rem = divmod(ms, 60000)
    s, milli = divmod(rem, 1000)
    return "At %02d:%02d.%03d," % (m, s, milli)


# ---------------------------------------------------------------- 提示词
def build_prompt(shot):
    """六段式剧情提示词：无 <d>、无 <Audio>；场景音效落到具体声音；非叙事音乐无。"""
    dur = float(shot["duration"])
    act = shot["act"].strip().rstrip("。；，,;")
    head = shot["head"].strip()
    cam, camf = shot["cam"].strip(), shot["camf"].strip()
    sfx = SCENE_SFX.get(int(shot["scene"]), FALLBACK_SFX)
    people = "<Subject 1>、<Subject 2>"

    subj = [
        "<Subject 1> 是 <Picture 1> 中的人物。",
        "<Subject 2> 是 <Picture 2> 中的人物。",
        "<Subject 3> 是 <Picture 3> 中的场景。",
    ]
    retain = [
        "<Subject 1> (appears in [Shot 1]): fully_preserved - " + (KEEP_PERSON_TPL % 1),
        "<Subject 2> (appears in [Shot 1]): fully_preserved - " + (KEEP_PERSON_TPL % 2),
        "<Subject 3> (appears in [Shot 1]): fully_preserved - " + (KEEP_SCENE_TPL % 3),
    ]
    summary = (
        "[reference generation] %s 站在 <Subject 3> 的画面中央。"
        "目标视频展示 %s 在 <Subject 3> 中演剧情：%s。%s。"
        % (people, people, act or "人物以肢体动作推进故事", NO_MOUTH)
    )

    perf = str(shot.get("perf") or "").strip()
    beats = [x.strip() for x in re.split("[；;]", perf or act) if x.strip()]
    while len(beats) < 3:
        beats.append("两人保持当前姿态，双唇自然闭合")
    beats = beats[:3]
    if not _GAZE_RE.search(act + head + perf):
        beats[2] = beats[2].rstrip("，。；,;") + "；" + _STORY_DUET_BEATS[(int(shot["no"]) - 1) % len(_STORY_DUET_BEATS)]
    t1, t2, t3 = round(dur * 0.36, 2), round(dur * 0.70, 2), round(dur * 0.96, 2)
    timeline = (
        (head + "\n" if head else "")
        + "（%s）——【起】%s；\n" % (NO_MOUTH, beats[0])
        + "%s ——【承】%s；\n" % (fmt_at(t1), beats[1])
        + "%s ——【合】%s；\n" % (fmt_at(t2), beats[2])
        + "%s 动作渐停，画面安静定格，双唇始终闭合。" % fmt_at(t3)
    )
    detail = (
        "camera motion\n"
        "目标视频采用电影感、自然主义的故事片风格，画面人物全程不张嘴、不对口型。\n"
        "[Shot 1] 本段共 %.2f 秒，严格按以下时间轴表演：\n%s\n"
        "%s，%s，构图全程保持人物同框：%s 始终同时出现在同一画面内，"
        "人物处于画面构图合理位置，构图随运镜自然变化。"
        % (dur, timeline, cam, camf, people)
    )
    prompt = (
        "主体定义:\n" + "\n".join(subj) + "\n"
        "\n摘要:\n" + summary + "\n"
        "\n延续分析:\n" + "\n".join(retain) + "\n"
        "\n详细描述:\n" + detail + "\n"
        "\n整体音效:\n" + sfx + "\n"
        "\n非叙事音乐:\n无"
    )
    bad = []
    if "<d>" in prompt or "</d>" in prompt:
        bad.append("提示词出现 <d> 台词块（剧情 MV 人物不得说话）")
    # 零音频描述：除「整体音效」段（场景物理声白名单）外，全文禁一切音频语义词。
    body = prompt
    _sfx = re.search(r"整体音效:\n.*?(?=\n\n非叙事音乐:)", prompt, re.S)
    if _sfx:
        body = body.replace(_sfx.group(0), "")
    for w in AUDIO_WORDS:
        if w in body:
            bad.append("提示词含音频语义词「%s」（短剧路线纯画面指令，禁音频描述）" % w)
    if bad:
        raise ValueError("镜%d 提示词契约未过：%s" % (shot["no"], "；".join(bad)))
    return prompt


def audit_prompts(shots, prompts):
    """走 h3 门禁 narrative profile；来源无关，只验最终提示词产物。"""
    payload = [{"prompt": p, "images": ["a.png", "b.png", "c.png"]}
               for p in prompts]
    bad = audit_ref2va_six_segment(payload, profile="narrative")
    if bad:
        raise ValueError("剧情 MV 六段式门禁未过（%d 项）：\n  - %s"
                         % (len(bad), "\n  - ".join(str(x) for x in bad[:30])))
    return True


# ---------------------------------------------------------------- 服务端素材（只经 HTTP）
def ensure_server_refs(project_root, spec, shots):
    """人物图直接复用制作.json 登记的服务端相对路径；场景图经 HTTP 上传本项目目录。"""
    sd = str(spec.get("server_subdir") or DEFAULT_SUBDIR).strip("/")
    if not C.is_valid_server_subdir(sd):
        raise ValueError("server_subdir=%r 不在服务端目录白名单" % sd)
    char_rels = [str(x).replace("\\", "/") for x in (spec.get("char_rels") or {}).values() if x]
    if len(char_rels) < 2:
        raise ValueError("制作.json.char_rels 须登记两位人物的服务端相对路径")

    # 校验共享人物图确实在服务端（只读，经 HTTP）
    by_dir = {}
    for rel in char_rels:
        by_dir.setdefault(rel.split("/")[0], set()).add(rel.split("/")[-1])
    for folder, names in by_dir.items():
        # _list_files 返回带目录前缀的相对路径（如 views/000.png），统一取 basename 比对。
        have = {p.replace("\\", "/").split("/")[-1] for p in C._list_files(folder)}
        miss = [n for n in names if n not in have]
        if miss:
            raise ValueError("共享人物图服务端取不到：%s/%s" % (folder, miss))

    scene_nums = sorted({int(s["scene"]) for s in shots})
    scene_rels = {}
    for n in scene_nums:
        local = os.path.join(project_root, "图片", "场景%d.png" % n)
        if not os.path.isfile(local):
            raise FileNotFoundError("缺场景图：" + local)
        name = "scene_%03d.png" % n
        rel = "%s/%s" % (sd, name)
        C.upload_image(local, subdir=sd, filename=name, overwrite=True)
        scene_rels[n] = rel
        print("[素材] 场景%d -> %s（经 HTTP 上传，复用已质检最终图）" % (n, rel), flush=True)

    have = {p.replace("\\", "/").split("/")[-1] for p in C._list_files(sd)}
    miss = [r for r in scene_rels.values() if r.split("/")[-1] not in have]
    if miss:
        raise ValueError("场景图上传后服务端核验不到：" + str(miss))
    return char_rels, scene_rels


# ---------------------------------------------------------------- 组装 shots
def build_shots(shots, prompts, char_rels, scene_rels):
    """组装短剧 shots。

    🔴 续接口径转换（不可省）：
      分镜剧本的 `relay: true` 写在**承接镜**上，表示「本镜从上一镜顺接而来」（与 head 文案一致）；
      短剧工作流 relay_plan 的 flag 写在**接缝前一段**上，表示「下一段拿本段末帧做第 0 帧」。
      两者差一位，必须按 `shot[i].relay = story[i+1].relay` 平移，否则跨场景处会把上一段的
      末帧钉到下一段的新场景上（实测 9 处串位告警的根因）。
    """
    out = []
    n = len(shots)
    for i, s in enumerate(shots):
        imgs = [char_rels[0], char_rels[1], scene_rels[int(s["scene"])]]
        next_relay = bool(shots[i + 1]["relay"]) if i + 1 < n else False
        out.append({
            "no": s["no"],
            "duration": s["duration"],
            "segment_duration": s["duration"],
            "prompt": prompts[i],
            "images": imgs,
            "scene": scene_rels[int(s["scene"])],
            "relay": next_relay,
        })
    return out


# ---------------------------------------------------------------- 提示词落盘（复用短剧标准格式）
SIX_PROMPT_FILE = "镜头六段式提示词.md"


def export_six_prompts(shots, payload, project_root, width, height):
    """按短剧技能标准格式落盘 `镜头六段式提示词.md`，供资产管理器逐镜预览视频。

    复用 fxai-short-drama/export_shot_prompts.py::build_doc（单一实现）：
    标题 `## 镜头N · 名（Ns）`、段 `### 段名` + text 代码块 —— 资产管理器
    detail.js 靠「镜头N」认镜号、镜号 N → sucai/00N.mp4 播逐镜视频。
    """
    doc = EXP.build_doc(payload, project_root, board=fi.path(project_root, "分镜剧本.md"),
                        width=width, height=height, audio_mode="系统生成")
    out = fi.path(project_root, SIX_PROMPT_FILE, writing=True)
    with open(out, "w", encoding="utf-8") as f:
        f.write(doc)
    print("[提示词落盘] %s（%d 镜，复用短剧标准格式）" % (out, len(payload)), flush=True)
    return out


# ---------------------------------------------------------------- 落盘与混流
def download_master(project_root, pid, master, ffprobe, min_seconds):
    # 阻塞等整集渲染+合并到终态（短剧标准接口，无限等），提交后须等终态再落盘。
    url = DP.wait_for_merged(pid)
    if not url or "merged" not in str(url):
        raise RuntimeError("未拿到 merged 令牌（渲染失败或终态无合并片）：%r" % url)
    fd, stage = tempfile.mkstemp(prefix="fxai_storymv_", suffix=".mp4")
    os.close(fd)
    os.remove(stage)
    try:
        C._download(url, stage)
        dur = probe_duration(stage, ffprobe)
        if dur < float(min_seconds):
            raise RuntimeError("落盘时长 %.2fs < %.2fs，疑似拿到短片而非整片" % (dur, min_seconds))
        size = os.path.getsize(stage)
        if size < 1024 * 1024:
            raise RuntimeError("合并片体积仅 %d 字节，疑似无效" % size)
        shutil.copyfile(stage, master)
        print("[母版] %s（%.2fs / %.1fMB）" % (master, dur, size / 1048576.0), flush=True)
    finally:
        if os.path.exists(stage):
            os.remove(stage)          # 系统临时区，当轮即清；不进项目目录
    return master


def mix_music(master, music, out, total, ffmpeg, ffprobe, mix_cfg):
    """保留系统场景音效 + 混入音乐.wav；输出时长严格对齐音乐总时长。"""
    keep_sfx = bool(mix_cfg.get("keep_scene_sfx", True))
    w_sfx = float(mix_cfg.get("sfx_weight", 0.45))
    w_mus = float(mix_cfg.get("music_weight", 1.0))
    j = json.loads(subprocess.check_output(
        [ffprobe, "-v", "error", "-show_streams", "-of", "json", master]).decode())
    has_audio = any(str(st.get("codec_type")) == "audio" for st in (j.get("streams") or []))
    d = "%.3f" % total
    if has_audio and keep_sfx:
        fc = ("[0:a]apad,atrim=0:%s,asetpts=PTS-STARTPTS[sfx];"
              "[1:a]apad,atrim=0:%s,asetpts=PTS-STARTPTS[music];"
              "[sfx][music]amix=inputs=2:duration=longest:weights='%s %s':normalize=0,"
              "alimiter=limit=0.95[a]") % (d, d, w_sfx, w_mus)
    else:
        fc = ("[1:a]apad,atrim=0:%s,asetpts=PTS-STARTPTS[music],"
              "alimiter=limit=0.95[a]") % d
    cmd = [ffmpeg, "-y", "-i", master, "-i", music,
           "-filter_complex", fc, "-map", "0:v:0", "-map", "[a]",
           "-t", d, "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
           "-movflags", "+faststart", out]
    print("[混流] 保留场景音效=%s，音乐权重=%.2f" % (keep_sfx, w_mus), flush=True)
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    got = probe_duration(out, ffprobe)
    if abs(got - total) > 1.0:
        raise RuntimeError("成片时长 %.2fs 与音乐 %.2fs 偏差 >1s" % (got, total))
    print("[成片] %s（%.2fs）" % (out, got), flush=True)
    return out


# ---------------------------------------------------------------- 主流程
def main(argv=None):
    ap = argparse.ArgumentParser(description="剧情 MV 渲染（短剧工作流路线）")
    ap.add_argument("project", help="项目目录（含 制作.json / 分镜剧本.md / 音乐.wav）")
    ap.add_argument("--dry-run", action="store_true", help="只解析+门禁，不上传/不提交/不混流")
    ap.add_argument("--pid", default="", help="已提交 prompt_id：跳过组装提交，续跑落盘混流")
    # 渲染节点的几种提交方式（同一环节、不同参数；互斥，交给 submit_rework 判跑法）：
    ap.add_argument("--scenes", default=None,
                    help="指定场景渲染：1 起场景号，逗号/顿号/范围，如 '6,2,9' 或 '5-7'")
    ap.add_argument("--start-index", type=int, default=None,
                    help="连续区间起点（0-based）。如 10 = 从第11镜起；"
                         "单用即从该镜到末尾（续跑），配 --end-index 限定区间")
    ap.add_argument("--end-index", type=int, default=-1,
                    help="连续区间终点（0-based，-1=到末尾）；须配 --start-index")
    ap.add_argument("--resume-from", type=int, default=None,
                    help="续跑：从断点镜号往后（0-based，与 shot_progress.next_index 同口径）")
    ap.add_argument("--single-shot", type=int, default=None,
                    help="单镜渲染：1 起镜号")
    ap.add_argument("--stage", default="", help="只跑指定阶段：refs / submit / finish（默认全跑）")
    args = ap.parse_args(argv)

    project = os.path.abspath(args.project)
    spec_path = os.path.join(project, "制作.json")
    board_path = fi.path(project, "分镜剧本.md")
    spec = json.load(open(spec_path, encoding="utf-8")) if os.path.isfile(spec_path) else {}
    rcfg = spec.get("render") or {}
    ffprobe, ffmpeg = DP._ffprobe_path(), DP._ffmpeg_path()
    if not os.path.isfile(ffprobe) or not os.path.isfile(ffmpeg):
        raise RuntimeError("找不到 ffprobe/ffmpeg：%s / %s" % (ffprobe, ffmpeg))

    music = os.path.join(project, "音乐.wav")
    if not os.path.isfile(music):
        raise FileNotFoundError("缺音乐.wav（总时长基准 + 后期混流源）")
    total = probe_duration(music, ffprobe)
    tolerance = float(rcfg.get("duration_tolerance", 0.6))
    master = os.path.join(project, rcfg.get("master") or "母版_1280x768.mp4")
    out = os.path.join(project, rcfg.get("output") or "成片_1280x768.mp4")

    # 收尾模式：只等结果 + 落盘 + 混流（--pid 显式给，或 --stage finish 从 制作.json 读）
    finish_pid = str(args.pid or "").strip()
    if not finish_pid and args.stage == "finish":
        finish_pid = str(rcfg.get("pid") or "").strip()
    if finish_pid:
        download_master(project, finish_pid, master, ffprobe, total - tolerance)
        # 渲染环节只落母版（纯画面）；音画合成交给后续「合并音频/烧字幕/封面/成片」各环节。
        print("完成：母版 %s（未混音、未成片，交由后续环节）" % master)
        return 0

    shots = parse_storyboard(board_path)
    perf = load_performance_card(fi.path(project, "表演设计卡.md"))
    for s in shots:
        s["perf"] = perf.get(s["no"], "")
    # 时间轴与总时长已由 T4 story_scene_design.py --check 校验通过；本节点只读定稿，不复验。
    planned = round(sum(s["duration"] for s in shots), 3)
    print("[分段] 读 T4 定稿 %d 镜 / %.3fs；音乐 %.3fs" % (len(shots), planned, total), flush=True)

    prompts = [build_prompt(s) for s in shots]
    audit_prompts(shots, prompts)
    print("[门禁] 剧情 MV 六段式 %d 段全部通过（无 <d> / 无 <Audio> / 非叙事音乐=无）" % len(prompts))

    if args.dry_run:
        print("\n[DRY-RUN] 只解析与门禁，未上传、未提交、未生成视频。")
        print("[DRY-RUN] 首段提示词：\n" + prompts[0])
        return 0

    width = int((spec.get("size") or {}).get("mv_width") or 1280)
    height = int((spec.get("size") or {}).get("mv_height") or 768)

    if args.stage in ("", "refs", "submit"):
        char_rels, scene_rels = ensure_server_refs(project, spec, shots)
        payload = build_shots(shots, prompts, char_rels, scene_rels)
        # 门禁验最终产物：短剧组装会注入禁字幕句等，必须验组装后的提示词，禁只验源提示词。
        rows = json.loads(DP.build_lines_data(payload))
        audit_prompts(shots, [r[1] for r in rows])
        print("[组装] %d shots / %.3fs / 参考图 %s / 组装后门禁通过"
              % (len(payload), planned, payload[0]["images"]), flush=True)
        # 提交前先落盘提示词（短剧标准格式），供资产管理器逐镜预览；缺产物则本环节门禁不过。
        export_six_prompts(shots, payload, project, width, height)

    if args.stage == "refs":
        print("[STAGE refs] 素材已就位，未提交工作流。")
        return 0

    build_kw = dict(
        width=width, height=height,
        audio_mode="系统生成", save_dir="sucai",
        # 剧情 MV 无对白：短剧对白版格式门禁/叙事连贯门禁不适用，
        # 改用上面已跑过的 h3 narrative profile 门禁，不放任裸奔。
        h3_format_gate=False, narrative_gate=False,
        scene_spec_gate=False, export_six_prompt=False,
        min_episode_seconds=None,
        ep_dir=project, pattern="narration",
    )
    if args.stage in ("", "submit"):
        # 渲染节点的几种提交方式：全量 / 指定场景 / 连续区间 / 续跑 / 单镜。
        # 参数互斥与跑法判定交给引擎 submit_rework（rework.plan_mode 唯一真相源），
        # 本节点只负责把参数透传、落 PID 凭据，不自造判据。
        modes = dict(
            scenes=args.scenes, start_index=args.start_index,
            end_index=args.end_index if args.start_index is not None else -1,
            resume_from=args.resume_from, single_shot=args.single_shot,
        )
        is_rework = any(v is not None for v in
                        (modes["scenes"], modes["start_index"],
                         modes["resume_from"], modes["single_shot"]))
        if is_rework:
            # 指定场景/区间/续跑/单镜：清掉旧 pid 避免幂等复用（旧任务可能已失效）。
            rcfg["pid"] = ""
            pid, plan = DP.submit_rework(payload, **modes, **build_kw)
            print("[提交] %s → 索引 %s~%s，新 PID=%s"
                  % (plan["mode"], plan["start_index"], plan["end_index"], pid), flush=True)
        else:
            # 全量：已提交过的 PID 记在 制作.json.render.pid，重跑复用，禁重复提交同一集。
            reuse_pid = str(rcfg.get("pid") or "").strip()
            if reuse_pid:
                pid = reuse_pid
                print("[复用] 使用已提交 PID=%s，跳过重复提交，直接等合并结果。" % pid, flush=True)
            else:
                pid = DP.submit_workflow(DP.build_workflow(payload, **build_kw))
                print("[提交] 全量生成，PID=%s" % pid, flush=True)
        rcfg["pid"] = pid
        spec["render"] = rcfg
        with open(spec_path, "w", encoding="utf-8") as _f:
            json.dump(spec, _f, ensure_ascii=False, indent=2)
        print("[凭据] PID=%s 已记入 制作.json.render.pid" % pid, flush=True)
        print("PROMPT_ID=%s" % pid, flush=True)
    else:
        pid = ""

    if args.stage in ("", "submit", "finish"):
        if not pid:
            raise ValueError("stage=finish 必须给 --pid")
        download_master(project, pid, master, ffprobe, total - tolerance)
        # 渲染环节只落母版（纯画面）；音画合成交给后续各环节。
    print("完成：母版 %s（未混音、未成片，交由后续环节）" % master)
    return 0


if __name__ == "__main__":
    sys.exit(main())
