#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""剧情 MV 渲染节点（短剧工作流路线 · 唯一入口）

单一职责：读已定稿分镜与已质检素材 → 组装短剧 shots → 经 HTTP 提交短剧工作流
→ 合并母版落盘。只出母版（纯画面），不混音、不成片、不烧字幕、不叠封面。
音画合成交给后续环节（story_post.py：合并音频 / 人工审核 / 烧字幕 / 封面 / 成片）。

统一范式：来源入（前序已过门禁的分镜/人物图/场景图/音乐）→ 本环节职责
→ 门禁出（母版，由 story_render_gate.py 验最终产物）。

技术路线（用户 2026-12-14 定）：
  · 不把音乐.wav 传进视频生成工作流；画面人物自然表演，不写嘴部约束、不写台词。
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

# === 影视规范加载器：公共库正文内置程序，经加载器取用 ===
def _film_load():
    import os as _os
    d = _os.path.dirname(_os.path.abspath(__file__))
    for _ in range(6):
        c = _os.path.join(d, "fxai-standard", "scripts", "load_film_spec.py")
        if _os.path.isfile(c):
            s = _fi_util.spec_from_file_location("load_film_spec", c)
            m = _fi_util.module_from_spec(s); s.loader.exec_module(m)
            return m
        d = _os.path.dirname(d)
    raise RuntimeError("未找到 load_film_spec.py")
film = _film_load()

# === 剧情 MV 自有规范加载器：自有册正文内置程序，经加载器取用 ===
def _story_spec_load():
    import os as _os
    p = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "load_story_spec.py")
    s = _fi_util.spec_from_file_location("load_story_spec", p)
    m = _fi_util.module_from_spec(s); s.loader.exec_module(m)
    return m
story_spec = _story_spec_load()
# === /剧情 MV 自有规范加载器 ===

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
    os.path.normpath(os.path.join(HERE, "..", "..", "fxai-h3-video-prompt", "scripts")),
    os.path.normpath(os.path.join(HERE, "..", "..", "fxai-audio-video")),
    os.path.normpath(os.path.join(HERE, "..", "..", "fxai-standard", "scripts")),
):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# 提示词规范：程序入口固定先读，读完才允许组装提示词（缺规范即报错）。
# 公共库与自有册正文均已内置程序，统一经加载器取用，无 md 手册。
FILM_SPEC_KEYS = (("镜头设计语言（公共库）", "16"),)
STORY_SPEC_KEYS = (
    ("剧情表演提示词规范", "03"),
    ("镜头节奏与多节拍设计", "07"),
)


def print_specs():
    print("=" * 68)
    print("[提示词规范] 入口先读规范（每次执行固定从程序加载，读完再组装提示词）")
    for title, key in FILM_SPEC_KEYS:
        print("\n" + "-" * 68)
        print("【规范·%s】(程序内置·键%s·指纹%s)" % (title, key, film.fingerprint(key)))
        print("-" * 68)
        print(film.get(key).rstrip())
    for title, key in STORY_SPEC_KEYS:
        print("\n" + "-" * 68)
        print("【规范·%s】(程序内置·键%s·指纹%s)" % (title, key, story_spec.fingerprint(key)))
        print("-" * 68)
        print(story_spec.get(key).rstrip())
    print("=" * 68 + "\n")

import drama_pipeline as DP          # noqa: E402  短剧工作流唯一真相源
import export_shot_prompts as EXP    # noqa: E402  六段式提示词落盘（复用短剧标准格式）
import comfy_client as C             # noqa: E402  服务端一切操作只经 HTTP
import project_assets                # noqa: E402  成品资产登记唯一出口
import video_chain_naming as NAMING  # noqa: E402  全链路命名规范唯一登记入口
from h3_prompt_operator import subject_images_for     # noqa: E402  本镜局部编号→参考图顺序唯一出口
from h3_format_gate import enforce_h3_conversion   # noqa: E402

DEFAULT_SUBDIR = "shortdrama_yishengxiangyue"
# 提示词唯一生成入口在 h3_prompt_operator.py（H3提示词工程师）；本渲染脚本只读其产物。

# 场景物理音效（只写具体场景声；背景音乐一律「无」）。由 制作.json 的 scene_sfx 注入；
# 2026-12-24 用户定：禁兜底式 / 否定式元说明，未登记直接报错。
SCENE_SFX = {}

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
            # 打斗镜显式声明（战争/武侠题材）：由分镜剧本按镜给定，渲染只读透传，不按题材禁用
            "trigger_words": None, "is_fight": None, "finisher": None,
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
                elif key == "trigger_words":
                    rec["trigger_words"] = val   # 空串 = 本镜明确不挂；不写 = 走按镜判定
                elif key in ("is_fight", "finisher"):
                    rec[key] = ("true" in val.lower() or val in ("1", "是"))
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




def audit_prompts(shots, prompts, extra_per_shot=None, n_char=2, project=None, spec=None,
                  subject_maps=None):
    """走 h3 门禁 narrative profile；来源无关，只验最终提示词产物。

    2026-12-16：images 改用真实素材数（n_char 人物 + 1 场景 + 道具），
    与服务端 FxAiMiniMaxImageToVideoV2._validate_media_tags 同口径，提交前就能拦素材不足。
    2026-12-24：① 从项目 `assets/人物清单.json` 读角色类型词与关键形态特征一并交门禁；
      ② 本镜 <Subject N> 按实际出场主体从 1 连续编号，images 按 subject_map 同步裁剪，
      并交门禁 exact_media 硬验「不多挂一张、不少挂一张」。
    """
    ex = list(extra_per_shot or [0] * len(prompts))
    payload, bindings = [], []
    has_maps = bool(subject_maps and any(subject_maps))
    for i, p in enumerate(prompts):
        sm = subject_maps[i] if has_maps and i < len(subject_maps) else None
        bindings.append({int(k): int(v) for k, v in sm.items()} if sm else {})
        if sm:
            imgs = subject_images_for(sm, n_char)
        else:
            n = int(ex[i]) if i < len(ex) else 0
            imgs = ["char%d.png" % k for k in range(1, n_char + 1)] + ["scene.png"] \
                   + ["prop%d.png" % k for k in range(1, n + 1)]
        payload.append({"prompt": p, "images": imgs})
    idents, rets, features = {}, {}, {}
    if project:
        _cfg = spec if isinstance(spec, dict) else {}
        if not _cfg:
            _p = os.path.join(project, "制作.json")
            if os.path.isfile(_p):
                _cfg = json.load(open(_p, encoding="utf-8"))
        names = list(_cfg.get("characters") or (_cfg.get("char_rels") or {}).keys())
        _std = os.path.normpath(os.path.join(
            os.path.dirname(os.path.abspath(__file__)), "..", "..", "fxai-standard", "scripts"))
        if _std not in sys.path:
            sys.path.insert(0, _std)
        import subject_registry as _sr
        for i, nm in enumerate(names):
            prof = _sr.subject_profile(nm, project_root=project)
            idents[i + 1] = prof["identity"]
            rets[i + 1] = prof["retention"]
            _feat = prof.get("retention_features") or prof.get("signature_features")
            if _feat:
                features[i + 1] = _feat
    bad = enforce_h3_conversion(payload, project=project, profile="narrative",
                                summary_action="narrative", summary_slots=3,
                                identity_map=idents, retention_map=rets,
                                signature_features=features,
                                subject_bindings=bindings,
                                exact_media=has_maps, require_review=False)
    if bad:
        raise ValueError("剧情 MV 六段式门禁未过（%d 项）：\n  - %s"
                         % (len(bad), "\n  - ".join(str(x) for x in bad[:30])))
    return True


def load_h3_prompts(project, shots):
    path = os.path.join(project, "_h3_payload.json")
    if not os.path.isfile(path):
        raise FileNotFoundError("缺 H3提示词工程师内部产物：%s；先执行 H3提示词转换节点" % path)
    data = json.load(open(path, encoding="utf-8"))
    rows = data.get("prompts") or []
    if len(rows) != len(shots):
        raise ValueError("H3提示词条数 %d 与分镜 %d 不符" % (len(rows), len(shots)))
    prompts, extras, subject_maps = [], [], []
    for i, row in enumerate(rows, 1):
        p = str(row.get("prompt") or "").strip()
        if not p:
            raise ValueError("H3提示词第%d条为空" % i)
        if int(row.get("no") or 0) != shots[i - 1]["no"]:
            raise ValueError("H3提示词第%d条镜号不符" % i)
        prompts.append(p)
        extras.append(int(row.get("extras") or 0))
        sm = row.get("subject_map") or {}
        subject_maps.append({int(k): int(v) for k, v in sm.items()})
    print("[提示词] 读取 H3提示词工程师产物 %s（%d 条）" % (path, len(prompts)), flush=True)
    return prompts, extras, subject_maps


# ---------------------------------------------------------------- 服务端素材（只经 HTTP）
def ensure_server_refs(project_root, spec, shots, props=None):
    """人物图复用『角色生成』环节产出的四视图；道具图复用道具节点产物；场景图经 HTTP 上传。

    角色图真相源 = 制作.json.assets.char_rels（角色生成环节 gen_role.py 写入的四视图路径）。
    制作.json.char_rels 是立项时的头像路径（avatar/000.png），只作角色生成前的输入——
    头像没有角色服装信息，拿去渲染会生成现代装（2026-12-17 bug）。
    """
    sd = str(spec.get("server_subdir") or DEFAULT_SUBDIR).strip("/")
    if not C.is_valid_server_subdir(sd):
        raise ValueError("server_subdir=%r 不在服务端目录白名单" % sd)
    char_rels = project_assets.get(project_root, "char_rels")
    if not char_rels:
        story_mode = bool((spec.get("prompt_rules") or {}).get("story_mode"))
        if story_mode:
            raise ValueError(
                "剧情 MV 拒绝渲染：角色图环节未产出成品图（制作.json.assets.char_rels 缺失）。"
                "角色图须经环节双输入落定——指定复用现成套系，或生成四视图；"
                "制作.json.char_rels 仅为头像输入；渲染参考图只取角色图环节成品。"
            )
        char_rels = [str(x).replace("\\", "/") for x in (spec.get("char_rels") or {}).values() if x]
    if len(char_rels) < 2:
        raise ValueError("角色图环节未产出人物成品图（制作.json.assets.char_rels 不足两位人物）")

    by_dir = {}
    for rel in char_rels:
        by_dir.setdefault(rel.split("/")[0], set()).add(rel.split("/")[-1])
    for folder, names in by_dir.items():
        have = {p.replace("\\", "/").split("/")[-1] for p in C._list_files(folder)}
        miss = [n for n in names if n not in have]
        if miss:
            raise ValueError("共享人物图服务端取不到：%s/%s" % (folder, miss))

    scene_nums = sorted({int(s["scene"]) for s in shots})
    # 场景图：从本地 图片/场景N.png 上传并统一命名到项目目录（参考图门禁要求自有资产落项目目录、
    # 且与本地底图 md5 一致，防止别的项目同名覆盖）。场景图的「指定生成 or 生成」双输入在
    # 场景生成环节（gen_scene.py）落定——无论来源，成品都归档为 图片/场景N.png，这里来源无关。
    scene_rels = {}
    for n in scene_nums:
        local = os.path.join(project_root, "图片", "场景%d.png" % n)
        if not os.path.isfile(local):
            raise FileNotFoundError("缺场景图：" + local)
        name = "scene_%03d.png" % n
        rel = "%s/%s" % (sd, name)
        C.upload_image(local, subdir=sd, filename=name, overwrite=True)
        scene_rels[n] = rel
        print("[素材] 场景%d -> %s" % (n, rel), flush=True)

    have_scene = {p.replace("\\", "/").split("/")[-1] for p in C._list_files(sd)}
    miss = [r for r in scene_rels.values() if r.split("/")[-1] not in have_scene]
    if miss:
        raise ValueError("场景图上传后服务端核验不到：" + str(miss))

    prop_rels = []
    decls = [p for p in (props or []) if p.get("mode") == "ref"]
    cached = project_assets.get(project_root, "prop_rels")
    for i, p in enumerate(decls):
        rel = cached[i] if i < len(cached) else ""
        rel = str(rel).replace("\\", "/")
        if rel:
            folder, _, name = rel.partition("/")
            if not name:
                rel, folder, name = "", "", ""
            else:
                have = {x.replace("\\", "/").split("/")[-1] for x in C._list_files(folder)}
                if name not in have:
                    rel = ""
        if not rel:
            local = os.path.join(project_root, "图片", "道具%d.png" % (i + 1))
            if not os.path.isfile(local):
                raise FileNotFoundError("缺道具图：" + local)
            name = "prop_%03d.png" % (i + 1)
            C.upload_image(local, subdir=sd, filename=name, overwrite=True)
            rel = "%s/%s" % (sd, name)
        prop_rels.append(rel)
        print("[素材] 道具「%s」-> %s" % (p.get("name") or "道具%d" % (i + 1), rel), flush=True)
    return char_rels, scene_rels, prop_rels


# ---------------------------------------------------------------- 组装 shots
def build_shots(shots, prompts, char_rels, scene_rels, prop_rels=None, used_props=None,
                props=None, subject_maps=None):
    """组装短剧 shots。

    🔴 续接口径转换（不可省）：
      分镜剧本的 `relay: true` 写在**承接镜**上，表示「本镜从上一镜顺接而来」（与 head 文案一致）；
      短剧工作流 relay_plan 的 flag 写在**接缝前一段**上，表示「下一段拿本段末帧做第 0 帧」。
      两者差一位，必须按 `shot[i].relay = story[i+1].relay` 平移，否则跨场景处会把上一段的
      末帧钉到下一段的新场景上（实测 9 处串位告警的根因）。
    """
    out = []
    n = len(shots)
    n_char = len(char_rels)
    for i, s in enumerate(shots):
        sm = subject_maps[i] if subject_maps and i < len(subject_maps) else None
        if sm:
            # 按本镜局部 <Subject 1..K> 顺序裁剪参考图：镜1只有男人+场景 → [男人图, 场景图]，
            # 绝不把全套人物图挂给每个镜头（2026-12-24 用户定）。
            imgs = subject_images_for(sm, n_char,
                                      scene_rel=scene_rels[int(s["scene"])],
                                      char_rels=char_rels, prop_rels=prop_rels or [])
        else:
            imgs = list(char_rels) + [scene_rels[int(s["scene"])]]
        names = [str(p.get("name") or "") for p in ((used_props or [])[i] if used_props and i < len(used_props) else [])]
        decl_names = [str(p.get("name") or "") for p in (props or [])]
        for nm in names:
            if nm in decl_names:
                imgs.append(prop_rels[decl_names.index(nm)])
        next_relay = bool(shots[i + 1]["relay"]) if i + 1 < n else False
        row = {
            "no": s["no"],
            "duration": s["duration"],
            "segment_duration": s["duration"],
            "prompt": prompts[i],
            "images": imgs,
            "scene": scene_rels[int(s["scene"])],
            "relay": next_relay,
        }
        # 打斗镜显式声明透传（战争/武侠题材照样挂触发词）：分镜剧本写 trigger_words / is_fight 即以它为准；
        # 未写则走短剧管线按镜启发式。不在这里按题材一刀切。
        for _key in ("trigger_words", "is_fight", "finisher"):
            if s.get(_key) is not None:      # 未声明的镜不塞键，避免误触发显式分支
                row[_key] = s[_key]
        out.append(row)
    return out


# ---------------------------------------------------------------- 提示词落盘（复用短剧标准格式）
SIX_PROMPT_FILE = "六段式提示词.md"


def export_six_prompts(shots, payload, project_root, width, height):
    """按短剧技能标准格式落盘 `六段式提示词.md`，供资产管理器逐镜预览视频。

    复用 fxai-short-drama/export_shot_prompts.py::build_doc（单一实现）：
    标题 `## 场景一 · 名（Ns）`、段 `### 段名` + text 代码块 —— 资产管理器
    detail.js 靠场景顺序认段、场景一 → sucai/001.mp4 播逐段视频。
    """
    doc = EXP.build_doc(payload, project_root, board=fi.path(project_root, "分镜剧本.md"),
                        width=width, height=height, audio_mode="系统生成")
    out = fi.path(project_root, SIX_PROMPT_FILE, writing=True)
    with open(out, "w", encoding="utf-8") as f:
        f.write(doc)
    print("[提示词落盘] %s（%d 镜，复用短剧标准格式）" % (out, len(payload)), flush=True)
    return out


# ---------------------------------------------------------------- 落盘与混流
def strip_white_leader(src, ffprobe):
    ffmpeg = DP._ffmpeg_path()
    tmpdir = tempfile.mkdtemp(prefix="fxai_leader_")
    try:
        subprocess.check_call(
            [ffmpeg, "-v", "error", "-y", "-t", "2", "-i", src,
             "-vf", "signalstats,metadata=print:file=sig.txt", "-an", "-f", "null", "-"],
            cwd=tmpdir)
        vals = []
        with open(os.path.join(tmpdir, "sig.txt"), encoding="utf-8", errors="replace") as fp:
            for line in fp:
                if line.startswith("lavfi.signalstats.YAVG="):
                    vals.append(float(line.split("=", 1)[1].strip()))
        n = 0
        for v in vals:
            if v > 150.0:
                n += 1
            else:
                break
        if not n or n > 96:
            return src
        fr = subprocess.check_output(
            [ffprobe, "-v", "error", "-select_streams", "v:0",
             "-show_entries", "stream=r_frame_rate", "-of", "csv=p=0", src]).decode().strip()
        try:
            a, b = fr.split("/")[:2]
            fps = float(a) / float(b or 1)
        except (ValueError, ZeroDivisionError):
            fps = 24.0
        secs = n / fps
        out = os.path.join(tmpdir, "trimmed.mp4")
        subprocess.check_call(
            [ffmpeg, "-v", "error", "-y", "-ss", "%.6f" % secs, "-i", src,
             "-map", "0:v:0", "-map", "0:a:0?", "-c:v", "libx264", "-crf", "18",
             "-preset", "veryfast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
             "-movflags", "+faststart", out])
        shutil.copyfile(out, src)
        print("[母版] 去掉开头 %d 帧白底参考图（%.3fs）" % (n, secs), flush=True)
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)
    return src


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
        strip_white_leader(stage, ffprobe)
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

    print_specs()
    project = os.path.abspath(args.project)
    spec_path = os.path.join(project, "制作.json")
    board_path = fi.path(project, "分镜剧本.md")
    spec = json.load(open(spec_path, encoding="utf-8")) if os.path.isfile(spec_path) else {}
    props = [p for p in (spec.get("prop") or []) if isinstance(p, dict) and p.get("mode") == "ref"]
    SCENE_SFX.clear()
    for _k, _v in (spec.get("scene_sfx") or {}).items():
        try:
            SCENE_SFX[int(_k)] = str(_v)
        except (TypeError, ValueError):
            pass
    rcfg = spec.get("render") or {}
    ffprobe, ffmpeg = DP._ffprobe_path(), DP._ffmpeg_path()
    if not os.path.isfile(ffprobe) or not os.path.isfile(ffmpeg):
        raise RuntimeError("找不到 ffprobe/ffmpeg：%s / %s" % (ffprobe, ffmpeg))

    music = os.path.join(project, "音乐.wav")
    if not os.path.isfile(music):
        raise FileNotFoundError("缺音乐.wav（总时长基准 + 后期混流源）")
    total = probe_duration(music, ffprobe)
    tolerance = float(rcfg.get("duration_tolerance", 0.6))
    master = os.path.join(project, rcfg.get("master") or NAMING.master_video(1280, 768))
    out = os.path.join(project, rcfg.get("output") or NAMING.final_video(1280, 768))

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
    used_props = []
    for s in shots:
        body = " ".join([s.get("act") or "", s.get("cam") or "", s.get("camf") or "",
                         s.get("head") or "", s.get("img") or ""])
        used_props.append([p for p in props if p.get("name") and str(p["name"]) in body])
    # 时间轴与总时长已由 T4 story_scene_design.py --check 校验通过；本节点只读定稿，不复验。
    planned = round(sum(s["duration"] for s in shots), 3)
    print("[分段] 读 T4 定稿 %d 镜 / %.3fs；音乐 %.3fs" % (len(shots), planned, total), flush=True)

    prompts, prompt_extras, subject_maps = load_h3_prompts(project, shots)
    audit_prompts(shots, prompts, prompt_extras, len([x for x in (spec.get("char_rels") or {}).values() if x]) or 2,
                  project=project, spec=spec, subject_maps=subject_maps)
    print("[门禁] 剧情 MV 六段式 %d 段全部通过（H3提示词工程师产物）" % len(prompts))

    if args.dry_run:
        print("\n[DRY-RUN] 只解析与门禁，未上传、未提交、未生成视频。")
        print("[DRY-RUN] 首段提示词：\n" + prompts[0])
        return 0

    width = int((spec.get("size") or {}).get("mv_width") or 1280)
    height = int((spec.get("size") or {}).get("mv_height") or 768)

    if args.stage in ("", "refs", "submit"):
        char_rels, scene_rels, prop_rels = ensure_server_refs(project, spec, shots, props)
        payload = build_shots(shots, prompts, char_rels, scene_rels, prop_rels, used_props, props,
                              subject_maps=subject_maps)
        # 门禁验最终产物：短剧组装会注入禁字幕句/触发词行等，必须验组装后的提示词，禁只验源提示词。
        # 剧情 MV 也可以有打斗（战争/武侠题材）：触发词照常由短剧管线按镜判定，
        # 不按「剧情 MV」一刀切禁用；分镜可用 trigger_words / is_fight 显式指定（见 build_shots）。
        rows = json.loads(DP.build_lines_data(payload))
        audit_prompts(shots, [r[1] for r in rows], None, len(char_rels) or 2,
                      project=project, spec=spec, subject_maps=subject_maps)
        print("[组装] %d shots / %.3fs / 参考图 %s / 组装后门禁通过"
              % (len(payload), planned, payload[0]["images"]), flush=True)
        # 提交前先落盘提示词（短剧标准格式），供资产管理器逐镜预览；缺产物则本环节门禁不过。
        six_out = export_six_prompts(shots, payload, project, width, height)
        # 规范全文加载 + 确定性门禁 + 模型复核由任务链「H3提示词转换」通用管线节点
        # （h3_pipeline_node.py --gate）统一执行，本渲染端不重复挂载。

    if args.stage == "refs":
        print("[STAGE refs] 素材已就位，未提交工作流。")
        return 0

    build_kw = dict(
        width=width, height=height,
        audio_mode="系统生成", save_dir="sucai",
        # 剧情 MV 无对白：短剧对白版格式门禁/叙事连贯门禁不适用，
        # 改用上面已跑过的 h3 narrative profile 门禁，不放任裸奔。
        h3_format_gate=False, narrative_gate=False,
        scene_spec_gate=False, segment_merge_gate=False, export_six_prompt=False,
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
            # 但「参考图指纹」变了必须重提。指纹 = 路径 + 每张参考图的服务端内容 md5——
            # 2026-12-17 两次 bug：① 角色图从头像换成四视图；② 路径没变但服务端同名图被换成旧版
            # （男主擦镜版没上传，song_charview/001.png 还是戴眼镜旧图）。仅比路径发现不了②，
            # 故必须把内容 md5 纳入指纹：内容一变旧 PID 自动作废，绝不复用错图旧片。
            import hashlib, tempfile
            _fp_parts = []
            for _r in char_rels + [scene_rels[int(s["scene"])] for s in shots]:
                _fp_parts.append(_r)
                try:
                    _tmp = os.path.join(tempfile.gettempdir(),
                                        "fp_" + _r.replace("/", "_").replace(".png", "") + ".png")
                    C._download("image/" + _r.replace("/", "|", 1), _tmp)
                    _fp_parts.append(hashlib.md5(open(_tmp, "rb").read()).hexdigest())
                except Exception:
                    _fp_parts.append("nocontent")  # 取不到内容时用占位，路径仍参与指纹
            # 2026-12-17 第三次 bug（字幕错位返工）：只改歌词时间轴/分镜时间窗/H3提示词、
            # 参考图一张没换时，上面的图指纹不变 → 旧 PID 被复用 → 拿回旧画面，白跑。
            # 故把「分镜时间窗 + H3提示词正文」一并纳入指纹：上游任何提示词/刻度改动都作废旧 PID。
            for _s in shots:
                _fp_parts.append("shot%s:%s-%s:%s" % (
                    _s.get("no"), _s.get("start", ""), _s.get("end", ""), _s.get("duration", "")))
            _fp_parts.append(hashlib.md5("\n".join(prompts or []).encode("utf-8")).hexdigest())
            ref_fp = hashlib.md5("|".join([str(x) for x in _fp_parts]).encode("utf-8")).hexdigest()
            old_fp = str(rcfg.get("ref_fingerprint") or "").strip()
            reuse_pid = str(rcfg.get("pid") or "").strip()
            if reuse_pid and (not old_fp or old_fp != ref_fp):
                print("[失效] 参考图指纹%s（%s → %s），旧 PID=%s 作废，强制重新提交"
                      % ("未记录" if not old_fp else "变化", old_fp[:8] or "无", ref_fp[:8], reuse_pid),
                      flush=True)
                reuse_pid = ""
            if reuse_pid:
                pid = reuse_pid
                print("[复用] 使用已提交 PID=%s，跳过重复提交，直接等合并结果。" % pid, flush=True)
            else:
                pid = DP.submit_workflow(DP.build_workflow(payload, **build_kw))
                print("[提交] 全量生成，PID=%s" % pid, flush=True)
            rcfg["ref_fingerprint"] = ref_fp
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
