#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""fxai-standard 规范体检：过程叙述 / 否定式 / 本机绝对路径 / SKILL.md 体积 /
路由三要素 / 项目清单契约 / 垃圾文件。

用法：
    python check_standard.py <技能目录> [--junk] [--fix]
    python check_standard.py --skills-root <技能根目录> [--junk] [--fix]

--fix 只补「项目清单」指针段（幂等，已含 fxai_project.py 即跳过）。
判据见 scripts/load_std_spec.py 04；只有 ERROR 一个层级，任一命中即失败；
退出码：有 ERROR 返回 1，否则 0。
"""
import argparse
import os
import re
import sys

sys.dont_write_bytecode = True

# SKILL.md 体积闸门：按文件字节数判定（右键属性即得，不必跑脚本）
# 中英混排实测字节/字符比 1.68~1.70，12288 B ≈ 7200 字符；纯中文 12288 B ≈ 4090 汉字
MAX_SKILL_BYTES = 12 * 1024    # 超此即 ERROR
SCAN_SUFFIX = (".md", ".py", ".json", ".js", ".sh")

# 过程叙述判定词（行内命中即 ERROR；存量放行见 EXEMPT_CTX / ALLOW_MARKS）
NARRATIVE = [  # std:allow
    "已修", "踩坑", "试错", "症状", "复测",
    "实测数据", "演示产物", "成果演示", "上一版",
    "以前", "原来", "不再", "导致", "后来我们", "后来发现", "改成现在这样",
    "用户发现", "用户点名", "用户反馈",
    "示例", "样例", "范例", "示范", "范句",
    "心得",
]

# 否定式措辞：一律写成正面白名单——只写「应该怎么做」，给方法/逻辑/经验，不写「不许怎么做」。
# 命中词覆盖禁/阻/免/勿各类否定词；只走语境与 std:allow 的存量放行，不设"更温和否定词"通道。
NEGATION = [  # std:allow
    "不要", "不能", "不宜", "不得", "禁用", "禁止", "切勿", "勿", "避免", "杜绝",
    "不许", "不准", "不应", "不该", "严禁", "切忌", "绝不", "永不", "不可",
]
# 描述性否定词组：陈述事实而非给人下禁令（缺一不可/不可达/拿不准等），先剔除再判。
# 祈使禁令语境下的同一词照判（如「边界不可越」「人物不可拉伸」）。
NEGATION_EXEMPT = (  # std:allow
    "门禁用", "拿不准", "该不该", "不该出现却出现", "缺一不可", "皆不可", "非写不可",
    "不可执行", "不可领取", "不可达", "不可序列化", "不可解码", "不可撤销", "不可用",
    "不可绕过", "不可误伤", "不可读", "不可解析", "不可恢复", "不可逆", "不可见",
    "不可信", "不可靠", "不可比", "不可控", "不可知", "不可预见", "不可分", "不可怕",
    "不可同时", "不可兼得", "不可避免", "不可抗力", "不可思议",
)

# 成句示范标记（ERROR）：文档里给「可直接照抄的整句」= 模板源，会被逐条套（02 册总则）。
# 规则只写判据与词级短语；枚举表的可用性标记（✅/❌ 运镜名）不算成句。
DEMO_MARK = ["正确写法", "错误写法", "写法示例", "正确示例", "错误示例", "照抄以下", "照此写"]  # std:allow

# 规范数据文件（specs/*.py、*_spec_data.py）里的事例块标记（ERROR）：
# 02 册总则「只写最终执行规则与判据，不附现成句子 / 事例」同样约束规范数据册；
# 此前文档措辞判据只作用于 .md，规范正文全在 .py 字符串常量里，导致事例块长期漏检。
SPEC_EXAMPLE_MARKS = (  # std:allow
    "正例（", "反例（", "改写前后对照", "取自 EP", "| 例子 |",
    "✅ 新（", "❌ 旧（", "✅ 正例", "⛔ 反例",
    "**正例", "**反例", "### 正例", "### 反例",
    "| 官方样例实例 |", "范本口径：", "反面：",
)
SPEC_DATA_RE = re.compile(r"(?:^|/)specs/.*\.py$|(?:^|/)[^/]*spec_data\.py$")

# 程序即规则（第一优先 ERROR）：判据本体一旦程序化，文档不得再复述特征串。
# 命中即说明「同一规则程序与文字各写一份」，须删文档里的复述、只留指向程序的指针。
# 这些是断言式判据串（含括号/等号/参数），不是函数名指针，文档不该逐字重写。
PROGRAM_ECHO_MARKS = (  # std:allow
    "def embed(", "def verify(", "def decoded_frames(", "def delivery_venc(",
    "def is_clean(", "def residual_gib(", "def self_heal(",
    "def gpu_self_heal(", "def _heal_and_retry(",
    "DELIVERY_TOTAL_KBPS = 1800", 'term.get("status") == "error"',
    "gpu_gate(url=url", "assert_frames(out, n)",
)
PROGRAM_ECHO_HINT = "程序即规则：判据已由程序判，文档复述须删（保留指向程序的指针）"

# 删除通道（ERROR）：文件 os.remove、目录 shutil.rmtree，一律永久删除。
# 回收站 API 会把文件塞进回收站——程序显式请求可撤销时，系统「不送回收站」设置不生效。
TRASH_API = ("send2trash", "movehere", "fof_allowundo", "ifileoperation",
             "shell32", "winshell")  # std:allow
# 禁止性表述放行：文档里点名这些 API 讲「禁用」属规则正文，不算调用。
TRASH_EXEMPT = ("禁用", "不得", "勿")

# 语境放行：行内含这些词时不判过程叙述（平台用词 / 词表 / 功能名等合法表述）
EXEMPT_CTX = (
    "用词", "词表", "措辞", "标签", "话题", "可选", "枚举", "话术", "提示语",
    "感受词", "关键词", "违禁", "判据", "命中", "功能名", "接口名", "叙述", "规则",
)

# 标记放行（存量兼容）：行尾加隐藏标记显式放过；新增规则不再占用此通道
ALLOW_MARKS = ("<!-- std:allow -->", "# std:allow")

# 打包资产：正文即变更记录，不进正文判据
ASSET_SKIP = ("更新日志.md",)

# 垃圾文件 / 目录（--junk 时检查）
# 备份一律不留：本地归档、`_backup/`、带日期戳的 .bak / .orig / .rej / .old 副本都算垃圾。
JUNK_DIRS = {"__pycache__", ".ipynb_checkpoints", "_backup"}
JUNK_FILES = (".pyc", ".pyo", ".bak", ".DS_Store", "Thumbs.db")
JUNK_FILE_RE = re.compile(r"\.(bak|orig|rej|old)([_-].*)?$", re.I)

# 路由三要素
ROUTE_TABLE_KEYS = ("文件", "什么时候读")
ROUTE_ONLY_LINE_KEYS = ("只读对应的那一册", "其余一律不读", "只读对应")

# ---------- 路径可移植 ----------
# 盘符绝对路径写进技能包即不可移植：字体 / 浏览器 / 私钥 / 输出目录一律按环境解析。
ABS_PATH_RE = re.compile(r"(?<![A-Za-z0-9_/.:])[A-Za-z]:[\\/][A-Za-z][^\s\"'`,;)\]}]*")
# 系统目录缺省值放行（OS 定义，非本机物理路径）：根目录与其下子路径同样放行，
# 字体目录 C:/Windows/Fonts/... 是各机同位的系统路径，不属于本机私有盘符。
SYS_ROOT_OK = {"c:\\windows", "c:/windows"}
SYS_PREFIX_OK = ("c:\\windows\\", "c:/windows/")
PATH_HINT = "本机绝对路径（按环境变量 / 技能目录 / 工作区相对路径解析）"

# ---------- 项目清单契约 ----------
# 产出型技能 → 清单 category。新技能接入清单时在此登记一行（键=技能目录名）。
PRODUCERS = {
    "fxai-short-drama": "drama",
    "fxai-singing-mv": "mv",
    "fxai-story-mv": "mv",
    "fxai-ad-video": "ad",
    "fxai-poster": "image",
    "fxai-comfyui-image-gen": "image",
    "fxai-face-edit": "remake",
    "fxai-yue2": "music",
    "fxai-vocal-separate": "music",
    "fxai-rvc-convert": "music",
    "fxai-novel-writing": "novel",
    "fxai-digital-human-video": "voiceover",
    "fxai-voiceover": "voiceover",
    "fxai-slide-video": "slide",
    "fxai-weixin-gzh-publisher": "wechat",
    "fxai-video-upscale": "other",
    "fxai-video-postprocess": "other",
    "fxai-video-transition": "other",
    "fxai-workflow-tutorial": "other",
    "fxai-creative-dev": "other",
}
EPISODIC = ("drama", "anime")

# SKILL.md 里必须出现的接入证据：脚本名 + init 调用；建档时机单独判（同属 ERROR）
MANIFEST_KEYS = ("fxai_project.py", " init ")
MANIFEST_HINT = (
    "项目清单契约未接入：SKILL.md 缺 fxai_project.py 的 init 调用"
    "（跑 --fix 自动补齐）"
)
PRODUCER_HINT = "疑似产出型技能，未登记到 check_standard.py 的 PRODUCERS，清单契约未校验"
WHEN_HINT = "清单段落缺「建档」时机说明（口径：产物目录建好即建档、每完成一段更新）"

# ---------- GPU 提交前门禁契约 ----------
# 判据落在真正提交的东西上：公共层 POST /prompt 之前须调门禁，门禁实现须随本技能出包。
# 规则正文见 scripts/load_std_spec.py 01「GPU 提交前门禁」。
GATE_SCRIPT_REL = os.path.join("scripts", "check_gpu_gate.py")
GATE_IMPL_MARKS = ("def gate(", "/fxai/guard/recover")
GATE_CALL_MARK = "gpu_gate(url=url"
PROMPT_SUBMIT_MARK = '+ "/prompt"'
GATE_IMPL_HINT = "GPU 提交前门禁实现缺失或不完整：scripts/check_gpu_gate.py 须提供 gate() 与同步硬回收"
GATE_MISSING_HINT = "GPU 提交前门禁未接线：comfy_client.py 的 POST /prompt 之前须调用 gpu_gate()"
GATE_ORDER_HINT = "GPU 提交前门禁接线位置有误：gpu_gate() 出现在 POST /prompt 之后"

# ---------- 500 / 显存自愈契约 ----------
# 探测优先、阈值短路、硬件实况判因、自愈一次重投须同时落在实现与提交点两处。
# 规则正文见 scripts/load_std_spec.py 01「GPU 提交前门禁」。
HEAL_IMPL_MARKS = (
    "def self_heal(", "def is_clean(", "def residual_gib(",
    "def looks_like_memory_error(", "/fxai/guard/status",
    "释放前探测", "跳过（释放前探测已低于阈值）",
    "recover_calls", "SKIP_RECOVER_GIB",
    '"hardware": hw', '"error_log": st.get("error_log")',
    '"models_loaded": st.get("models_loaded")',
    "looks_like_memory_error(err_log)", "looks_like_memory_error(last_error)",
)
HEAL_SHORT_MARK = "跳过（释放前探测已低于阈值）"
HEAL_UNLOAD_MARK = "rec = unload(base, reason)"
HEAL_CLIENT_MARKS = (
    "def gpu_self_heal(", "G.self_heal(", "def _heal_and_retry(",
    "heal_rounds", "heal_used",
)
HEAL_FIVEXX_MARK = "e.code >= 500"
HEAL_FIVEXX_CALL = "if gpu_self_heal(url=url"
HEAL_NET_RETRY_MARK = "net_try += 1"
HEAL_TERMINAL_MARK = 'term.get("status") == "error"'
HEAL_TERMINAL_CALL = "_heal_and_retry(wf, timeout"
HEAL_IMPL_HINT = ("500/显存自愈实现不完整：scripts/check_gpu_gate.py 须提供 self_heal() "
                  "与释放前探测短路、硬件实况判因")
HEAL_PROBE_HINT = ("500/显存自愈实现顺序有误：gate() 须先探测短路放行，再按需卸载全部模型")
HEAL_CLIENT_HINT = ("500/显存自愈未接线：comfy_client.py 须提供 gpu_self_heal() "
                    "与 _heal_and_retry() 并在 5xx / 执行期错误两处调用")
HEAL_ORDER_HINT = ("500/显存自愈接线位置有误：5xx 分支须在计网络重试次数之前"
                   "调用 gpu_self_heal()")

# ---------- 视频帧数验收契约 ----------
# 判据落在真正产视频的脚本上：共用实现与对比片生成脚本两处同查。
# 规则正文见 scripts/load_std_spec.py 01「视频帧数验收」。
FRAME_IMPL_REL = os.path.join("scripts", "video_frames.py")
FRAME_IMPL_MARKS = ("def decoded_frames(", "-count_frames")
FRAME_CALL_MARK = "assert_frames(out, n)"
FRAME_GEN_MARK = "run(cmd)"
FRAME_IMPL_HINT = "视频帧数验收实现缺失或不完整：scripts/video_frames.py 须提供 decoded_frames() 与 -count_frames 实测"
FRAME_MISSING_HINT = "视频帧数验收未接线：make_compare.py 生成对比片后须调 assert_frames()"
FRAME_ORDER_HINT = "视频帧数验收接线位置有误：assert_frames() 出现在生成命令之前"

# ---------- AIGC 隐式标识契约 ----------
# 判据落在共用实现上：写入与回读验收两函数缺一即 ERROR。
# 规则正文见 scripts/load_std_spec.py 01「成片品牌标识」。
AIGC_IMPL_MARKS = ("def embed(", "def verify(", "+use_metadata_tags",
                   '"AIGC"', 'raise RuntimeError')
AIGC_IMPL_HINT = ("AIGC 隐式标识能力缺失或不完整：fxai-common/aigc_mark.py 须同时提供 "
                  "embed() 写入与 verify() 回读验收")

# ---------- 交付编码契约 ----------
# 规则正文见 scripts/load_std_spec.py 12，判据说明见 04 册。
BITRATE_IMPL_MARKS = ("DELIVERY_TOTAL_KBPS = 1800", "def delivery_venc(",
                      "def assert_delivery_bitrate(")
BITRATE_IMPL_HINT = ("交付编码出口缺失或不完整：fxai-common/video_encode.py 须提供 "
                     "上限 1800 kbps 常量、delivery_venc() 与 assert_delivery_bitrate()")
BITRATE_CALL_MARKS = ("delivery_venc(", "encode_delivery_2pass(")
BITRATE_TARGETS = {
    "fxai-singing-mv": ("../fxai-audio-align/lyrics_align.py",),
    "fxai-digital-human-video": ("dh_video.py", "scripts/overlay_titles.py"),
    "fxai-short-drama": ("drama_pipeline.py",),
    "fxai-slide-video": ("sv_media.py",),
    "fxai-ad-video": ("scripts/ad_assemble.py",),
    "fxai-video-editing": ("scripts/build_highlight.py",),
    "fxai-common": ("rework.py",),
    "fxai-video-postprocess": ("scripts/post_process.py",),
}


def check_delivery_bitrate_contract(root, name, errors):
    """最终成片编码必须走统一出口：公共实现与各产线接线两处同查。"""
    if name == "fxai-common":
        path = os.path.join(root, "video_encode.py")
        text = _read_text(path)
        if not os.path.isfile(path) or any(m not in text for m in BITRATE_IMPL_MARKS):
            errors.append(BITRATE_IMPL_HINT)
    for rel in BITRATE_TARGETS.get(name, ()):
        path = os.path.join(root, *rel.split("/"))
        if not os.path.isfile(path):
            errors.append("交付编码契约受检脚本缺失：%s/%s" % (name, rel))
            continue
        text = _read_text(path)
        if not any(m in text for m in BITRATE_CALL_MARKS):
            errors.append("交付编码未接线：%s/%s 须调 delivery_venc() 或 "
                          "encode_delivery_2pass()" % (name, rel))


def _read_text(path):
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def check_gpu_gate_contract(root, name, errors):
    """门禁是代码行为：提交点接线与门禁实现两处同时受检。"""
    if name == "fxai-standard":
        path = os.path.join(root, GATE_SCRIPT_REL)
        text = _read_text(path)
        if not os.path.isfile(path) or any(m not in text for m in GATE_IMPL_MARKS):
            errors.append(GATE_IMPL_HINT)
        return
    if name == "fxai-workflow":
        path = os.path.join(root, "comfy_client.py")
        if not os.path.isfile(path):
            return
        text = _read_text(path)
        submit_at = text.find(PROMPT_SUBMIT_MARK)
        if submit_at < 0:
            return
        call_at = text.find(GATE_CALL_MARK)
        if call_at < 0:
            errors.append(GATE_MISSING_HINT)
        elif call_at > submit_at:
            errors.append(GATE_ORDER_HINT)


def check_gpu_self_heal_contract(root, name, errors):
    """探测优先与自愈重投是代码行为：实现与提交点两处同时受检。"""
    if name == "fxai-standard":
        path = os.path.join(root, GATE_SCRIPT_REL)
        text = _read_text(path)
        if not os.path.isfile(path) or any(m not in text for m in HEAL_IMPL_MARKS):
            errors.append(HEAL_IMPL_HINT)
        short_at = text.find(HEAL_SHORT_MARK)
        unload_at = text.find(HEAL_UNLOAD_MARK, short_at if short_at >= 0 else 0)
        if short_at < 0 or unload_at < 0:
            errors.append(HEAL_PROBE_HINT)
        return
    if name == "fxai-workflow":
        path = os.path.join(root, "comfy_client.py")
        if not os.path.isfile(path):
            return
        text = _read_text(path)
        if any(m not in text for m in HEAL_CLIENT_MARKS):
            errors.append(HEAL_CLIENT_HINT)
            return
        fivexx_at = text.find(HEAL_FIVEXX_MARK)
        call_at = text.find(HEAL_FIVEXX_CALL, fivexx_at if fivexx_at >= 0 else 0)
        net_at = text.find(HEAL_NET_RETRY_MARK)
        if fivexx_at < 0 or call_at < 0 or net_at < 0 or call_at > net_at:
            errors.append(HEAL_ORDER_HINT)
        term_at = text.find(HEAL_TERMINAL_MARK)
        term_heal_at = text.find(HEAL_TERMINAL_CALL, term_at if term_at >= 0 else 0)
        if term_at < 0 or term_heal_at < 0 or term_heal_at - term_at > 400:
            errors.append(HEAL_CLIENT_HINT)


def check_video_frame_contract(root, name, errors):
    """帧数判据落在真正产视频的脚本上：共用实现与对比片生成脚本两处同查。"""
    if name == "fxai-standard":
        path = os.path.join(root, FRAME_IMPL_REL)
        text = _read_text(path)
        if not os.path.isfile(path) or any(m not in text for m in FRAME_IMPL_MARKS):
            errors.append(FRAME_IMPL_HINT)
        return
    if name == "fxai-face-edit":
        path = os.path.join(root, "scripts", "make_compare.py")
        if not os.path.isfile(path):
            return
        text = _read_text(path)
        gen_at = text.find(FRAME_GEN_MARK)
        if gen_at < 0:
            return
        call_at = text.find(FRAME_CALL_MARK)
        if call_at < 0:
            errors.append(FRAME_MISSING_HINT)
        elif call_at < gen_at:
            errors.append(FRAME_ORDER_HINT)


def check_aigc_mark_contract(root, name, errors):
    """AIGC 隐式标识判据查共用实现：写入与回读验收两函数同在。"""
    if name != "fxai-common":
        return
    path = os.path.join(root, "aigc_mark.py")
    text = _read_text(path)
    if not os.path.isfile(path) or any(m not in text for m in AIGC_IMPL_MARKS):
        errors.append(AIGC_IMPL_HINT)


def iter_files(root):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d != ".git"]
        for name in sorted(filenames):
            if name.endswith(SCAN_SUFFIX):
                yield os.path.join(dirpath, name)


def line_exempt(line):
    if any(mark in line for mark in ALLOW_MARKS):
        return True
    return any(word in line for word in EXEMPT_CTX)


def check_program_echo(path, rel, errors):
    """程序即规则：文档正文复述了程序判据特征串即 ERROR。

    只在 *.md 上判（脚本是规则的唯一落点，不算复述）；行尾 std:allow 豁免。
    这样把纪律固化进体检程序本身：任何技能把已程序化的判据写回文档，立即拦下。
    """
    if not rel.endswith(".md"):
        return
    try:
        with open(path, encoding="utf-8") as f:
            lines = f.read().splitlines()
    except OSError:
        return
    for lineno, line in enumerate(lines, 1):
        if line_exempt(line):
            continue
        for mark in PROGRAM_ECHO_MARKS:
            if mark in line:
                errors.append("%s:%d: %s「%s」" % (rel, lineno, PROGRAM_ECHO_HINT, mark))
                break


def check_text(path, rel, errors, notes):
    if os.path.basename(path) in ASSET_SKIP:
        return
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            lines = f.read().splitlines()
    except OSError as exc:
        errors.append("%s: 读取失败 %s" % (rel, exc))
        return
    # assets/ 下是喂给模型的模板内容（提示词 / caption），不是技能说明文档：
    # 文档措辞判据（叙述 / 否定 / 成句）不适用；本机绝对路径判据仍查。
    is_asset = rel.replace("\\", "/").startswith("assets/")
    # 文档措辞判据（叙述 / 否定 / 成句）只作用于给人看的说明文档 .md。
    # 程序源码 .py 里的否定词是报错文案 / 判据正则（如 _SHOT_NEG_RE 要匹配的禁用词），
    # 属程序逻辑、不是写作禁令清单，故豁免；绝对路径 / 回收站 API 判据仍对所有文件生效。
    is_doc = rel.endswith(".md") and not is_asset
    is_spec_data = SPEC_DATA_RE.search(rel) is not None and not is_asset
    for lineno, line in enumerate(lines, 1):
        if any(mark in line for mark in ALLOW_MARKS):
            continue
        if is_spec_data or is_doc:
            for mark in SPEC_EXAMPLE_MARKS:
                if mark in line:
                    errors.append("%s:%d: 规范附事例「%s」（只写判据，见 02 册总则）" % (rel, lineno, mark))
                    break
        if is_doc and not line_exempt(line):
            for word in NARRATIVE:
                if word in line:
                    errors.append("%s:%d: 过程叙述「%s」" % (rel, lineno, word))
        if is_doc:
            probe = line
            for word in NEGATION_EXEMPT:
                probe = probe.replace(word, "")
            for word in NEGATION:
                if word in probe:
                    errors.append("%s:%d: 否定式「%s」" % (rel, lineno, word))
            for word in DEMO_MARK:
                if word in line:
                    errors.append("%s:%d: 成句示范「%s」（改判据，见 02 册总则）" % (rel, lineno, word))
        lowline = line.lower()
        if any(w in lowline for w in TRASH_API) and not any(m in line for m in TRASH_EXEMPT):
            errors.append("%s:%d: 回收站删除 API（改走永久删除：os.remove / shutil.rmtree）" % (rel, lineno))
        for m in ABS_PATH_RE.finditer(line):
            hit = m.group(0).rstrip(".,:;")
            low = hit.lower()
            if low in SYS_ROOT_OK or low.startswith(SYS_PREFIX_OK):
                continue
            if any(c in hit for c in "*([+?|^$"):  # 正则字面量，非路径
                continue
            errors.append("%s:%d: %s「%s」" % (rel, lineno, PATH_HINT, hit))


def read_skill_md(root):
    path = os.path.join(root, "SKILL.md")
    if not os.path.isfile(path):
        return None, path
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            return f.read(), path
    except OSError:
        return None, path


def check_skill_md(root, errors, notes):
    text, path = read_skill_md(root)
    if text is None:
        errors.append("缺 SKILL.md")
        return
    try:
        size = os.path.getsize(path)  # 与资源管理器显示一致，不必解码全文
    except OSError:
        size = len(text.encode("utf-8"))
    if size > MAX_SKILL_BYTES:
        errors.append(
            "SKILL.md %d B 超上限（%d KB，约 %d 字符）：细节降级到 references，别压表述"
            % (size, MAX_SKILL_BYTES // 1024, len(text))
        )
    lines = text.splitlines()
    has_table = any(
        all(key in line for key in ROUTE_TABLE_KEYS) and line.lstrip().startswith("|")
        for line in lines
    )
    if not has_table:
        errors.append("路由三要素缺失：文件清单表（列头含「文件 | 什么时候读」）")
    if not any(any(key in line for key in ROUTE_ONLY_LINE_KEYS) for line in lines):
        errors.append("路由三要素缺失：未写「只读对应的那一册，其余一律不读」")


def manifest_block(skill, cat):
    """清单指针段：追加到 SKILL.md 末尾。技能侧只调脚本，不手写 JSON。"""
    if cat in EPISODIC:
        tail = ('python "$P" episode "<项目>" --no 1 --name <集名> --dir "1、<目录名>" '
                '--script 2 --image 0 --audio 0 --video 0')
    else:
        tail = 'python "$P" stage "<项目>" --script 2 --image 0 --audio 0 --video 0'
    return (
        "\n## 项目清单（页面按它显示进度）\n\n"
        "产物目录建好即建档、每完成一段更新；结构与全部子命令见 "
        "fxai-standard `scripts/load_std_spec.py 01`。\n\n"
        "```bash\n"
        "P=~/.workbuddy/skills/fxai-standard/scripts/fxai_project.py\n"
        'python "$P" init    "<项目>" --title <名称> --category %s --skill %s\n'
        "%s\n"
        'python "$P" memory  "<项目>" --add "<一条结论>" --tag 决策\n'
        "```\n\n"
        "记忆随建档生成，开工先读它；写法见 "
        "fxai-standard `scripts/load_std_spec.py 01`「项目记忆」。\n" % (cat, skill, tail)
    )


def check_manifest_contract(root, name, errors, notes, fix=False):
    """产出型技能必须把清单契约写进 SKILL.md：脚本指针 + init 调用 + 建档时机。"""
    text, path = read_skill_md(root)
    if text is None:
        return
    cat = PRODUCERS.get(name)
    if cat is None:
        if ("产物只落" in text or "交付物" in text) and "fxai_project.py" not in text:
            errors.append(PRODUCER_HINT)
        return
    missing = [k for k in MANIFEST_KEYS if k not in text]
    if not missing:
        if "建档" not in text:
            errors.append(WHEN_HINT)
        return
    if not fix:
        errors.append("%s（缺：%s）" % (MANIFEST_HINT, " / ".join(missing)))
        return
    # 已有清单段落却不含脚本指针：段落可能已手写，改写留给人工，规避追加成两段
    if "## 项目清单" in text:
        errors.append("SKILL.md 已有「项目清单」段落但缺 fxai_project.py 指针，需人工修正该段")
        return
    block = manifest_block(name, cat)
    new = text.rstrip() + "\n" + block
    new_size = len(new.encode("utf-8"))
    if new_size > MAX_SKILL_BYTES:
        errors.append(
            "补清单指针后 SKILL.md 达 %d B，超上限 %d KB（精简正文后重跑 --fix）"
            % (new_size, MAX_SKILL_BYTES // 1024)
        )
        return
    try:
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(new)
    except OSError as exc:
        errors.append("SKILL.md 写入失败：%s" % exc)
        return
    notes.append(
        "已补项目清单指针（%d B → %d B）" % (len(text.encode("utf-8")), new_size)
    )


def check_category_registry(errors, notes):
    """PRODUCERS 的类别取值须落在 categories.json 里。"""
    try:
        import catkit
    except ImportError:
        errors.append('类别表未加载：scripts/catkit.py 缺失')
        return
    cats = list(catkit.categories())
    default_skill = catkit.skill_to_category()
    for skill, cat in sorted(PRODUCERS.items()):
        if cat not in cats:
            errors.append('%s 登记的类别「%s」不在 categories.json（%s）'
                          % (skill, cat, ' / '.join(cats)))
        elif skill in default_skill and default_skill[skill] != cat:
            errors.append('%s 登记为 %s，类别表里 %s 的默认技能是 %s'
                          % (skill, cat, cat, default_skill[skill]))


def check_junk(root, errors, notes):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d != ".git"]
        for name in dirnames:
            if name in JUNK_DIRS:
                errors.append("垃圾目录：%s" % os.path.relpath(os.path.join(dirpath, name), root))
        for name in filenames:
            if name.endswith(JUNK_FILES) or JUNK_FILE_RE.search(name):
                errors.append("垃圾文件：%s" % os.path.relpath(os.path.join(dirpath, name), root))


def check_chrome_component(root, name, errors):
    """浏览器探测安装只归 fxai-standard，一处实现多处指针（见 11 册）。"""
    if name == "fxai-standard":
        return
    scripts = os.path.join(root, "scripts")
    if not os.path.isdir(scripts):
        return
    for entry in sorted(os.listdir(scripts)):
        if entry.lower().endswith(".py") and "chrome" in entry.lower():
            errors.append(
                "重复实现：scripts/%s；浏览器检测与补装统一调 "
                "fxai-standard/scripts/ensure_chrome.py，本技能只留指针" % entry
            )


def check_film_spec_gate_contract(errors):
    """公共规范 28 册范式 ↔ 模型复核终检契约（2026-12-25 用户定）。

    程序门禁只留固定格式与可数事实；句法语义（主体中心 / 事件推动 / 落点收束 /
    动作链四要素 / 情绪物理现象）一律写成通用自然语言范式，由模型复核按规范全文终检：
      ① 28 册范式正文在，且写明「模型复核终检 + 固定格式程序门禁」；
      ② 旧程序语义门禁 film_spec_gate.py 已废弃，不得存在或回挂；
      ③ 模型复核清单 subject_process_end / action_chain 绑定 28 册 + 21 册 + 03 册，
         并明确判「位置起点 + 怎么做过程 + 落点」与「眉毛 / 嘴部自指 / 憋气 / 眼泪物理现象」；
      ④ 模型复核门禁在链：prepare / verify / 规范分册绑定校验齐全。
    任一环断开即 ERROR，防止「语义规则写了、模型复核不执行」或「程序词表门禁回潮」。
    """
    std_scripts = os.path.dirname(os.path.abspath(__file__))
    skills_root = os.path.dirname(os.path.dirname(std_scripts))
    data = os.path.join(std_scripts, "film_spec_data.py")
    h3_dir = os.path.join(skills_root, "fxai-h3-video-prompt")
    h3_gate = os.path.join(h3_dir, "h3_format_gate.py")
    old_gate = os.path.join(std_scripts, "film_spec_gate.py")
    mrsd = os.path.join(h3_dir, "scripts", "specs", "model_review_spec_data.py")
    mrg = os.path.join(h3_dir, "scripts", "model_review_gate.py")

    if os.path.isfile(old_gate):
        errors.append("程序语义门禁 film_spec_gate.py 已废弃（语义范式交模型复核终检），须删除")
    if not os.path.isfile(data):
        errors.append("公共规范数据缺失：film_spec_data.py")
        spec28 = ""
    else:
        try:
            import importlib.util as _ilu
            _sp = _ilu.spec_from_file_location("_std_film_spec_data", data)
            _md = _ilu.module_from_spec(_sp)
            _sp.loader.exec_module(_md)
            spec28 = _md.SPEC.get("28", "")
        except Exception as exc:
            spec28 = ""
            errors.append("film_spec_data.SPEC 读取失败：%s" % exc)
        if not spec28:
            errors.append("公共规范 28 册缺失于 film_spec_data.SPEC")
        else:
            for mark in ("模型复核终检", "subject_process_end", "action_chain", "R1", "R9"):
                if mark not in spec28:
                    errors.append("28 册范式缺模型复核终检口径标记：%s" % mark)
            for i in range(1, 10):
                if "R%d" % i not in spec28:
                    errors.append("28 册范式缺判据编号 R%d" % i)
            for bad_phrase in ("film_spec_gate.RULES", "pattern 词表"):
                if bad_phrase in spec28:
                    errors.append("28 册范式回潮为程序词表门禁表述：%s" % bad_phrase)

    if not os.path.isfile(h3_gate):
        errors.append("H3 门禁入口缺失：h3_format_gate.py")
    else:
        txt = _read_text(h3_gate)
        for banned in ("_audit_film_spec_28", "film_spec_gate", "load_shootable",
                       "prop_spec_data", "RULES = {"):
            if banned in txt:
                errors.append("H3 入口回挂程序语义门禁：%s（语义须交模型复核终检）" % banned)
        if "须用中文按公共规范 28 册语法句式落笔" not in txt:
            errors.append("H3 入口缺中文正文口径判据（28 册语法句式落笔）")

    if not os.path.isfile(mrsd):
        errors.append("模型复核检查清单缺失：model_review_spec_data.py")
    else:
        try:
            import importlib.util as _ilu
            _sp = _ilu.spec_from_file_location("_std_mrsd", mrsd)
            _md = _ilu.module_from_spec(_sp)
            _sp.loader.exec_module(_md)
            items = {x[0]: x for x in _md.SHOT_ITEMS}
            keys = _md.ITEM_SPEC_KEYS
            for iid in ("subject_process_end", "action_chain"):
                if iid not in items:
                    errors.append("模型复核清单缺检查项：%s" % iid)
                    continue
                q = items[iid][1]
                for mark in ("位置", "落点", "动作链"):
                    if mark not in q:
                        errors.append("模型复核项 %s 缺完整动作链判据标记：%s" % (iid, mark))
                if iid == "action_chain":
                    for mark in ("眉毛", "眼泪", "憋气", "铺开"):
                        if mark not in q:
                            errors.append("模型复核项 action_chain 缺情绪物理现象/禁写判据：%s" % mark)
                for k in ("film_28", "film_21", "03"):
                    if k not in keys.get(iid, []):
                        errors.append("模型复核项 %s 未绑定规范册 %s" % (iid, k))
            if "summary_single_action" in items:
                q = items["summary_single_action"][1]
                for mark in ("三槽", "位置", "复读"):
                    if mark not in q:
                        errors.append("模型复核项 summary_single_action 缺三槽判据标记：%s" % mark)
                for k in ("03", "film_19"):
                    if k not in keys.get("summary_single_action", []):
                        errors.append("模型复核项 summary_single_action 未绑定规范册 %s" % k)
            else:
                errors.append("模型复核清单缺检查项：summary_single_action")
            for iid in ("sight_expression", "scene_dynamic_only", "summary_no_repeat_space"):
                if iid not in items:
                    errors.append("模型复核清单缺检查项：%s" % iid)
                elif "03" not in keys.get(iid, []):
                    errors.append("模型复核项 %s 未绑定 03 册动作链范式" % iid)
        except Exception as exc:
            errors.append("model_review_spec_data 读取失败：%s" % exc)

    if not os.path.isfile(mrg):
        errors.append("模型复核门禁缺失：model_review_gate.py")
    else:
        mt = _read_text(mrg)
        for fn in ("def prepare(", "def verify(", "def _check_spec_binding(",
                   "def _spec_sections(", "def require_model_review("):
            if fn not in mt:
                errors.append("model_review_gate.py 缺函数：%s" % fn)
        for mark in ("film_spec_data", "spec_", "spec_fingerprint", "inputs_fingerprint"):
            if mark not in mt:
                errors.append("model_review_gate.py 缺规范/输入指纹绑定：%s" % mark)


def check_h3_prompt_gate_entry(errors):
    """H3 提示词入口：纯固定格式程序门禁 + 语义交模型复核终检（2026-12-25 用户定）。

    `fxai-h3-video-prompt` 是「任意素材 → H3 六段式提示词」的唯一公共技能：
      · 程序入口只查固定格式与可数事实（六段齐全与顺序、Subject/Picture 编号连续对应、
        <d> 闭合与 At 行首、延续分析模板行、摘要三槽句数骨架、角色真名标签化、跨镜绑定）；
      · 全部语义白名单 / 黑名单 / 语义正则审计器已从程序入口删除，不得回潮；
      · 语义质量由模型复核按规范全文终检：enforce_h3_conversion 统一出口在链，
        MRG 打包规范全文与检查清单，require_review 默认开启；
      · 各产线提交端必须走 enforce_h3_conversion，不得直调底层 audit_*。
    任一环断开即 ERROR，防止「程序重新写词表判语义」或「提交绕过模型复核」。
    """
    skills_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    h3_dir = os.path.join(skills_root, "fxai-h3-video-prompt")
    gate = os.path.join(h3_dir, "h3_format_gate.py")
    if not os.path.isfile(gate):
        errors.append("H3 公共门禁入口缺失：h3_format_gate.py")
        return
    txt = _read_text(gate)

    # 1) 保留的固定格式 / 可数事实判据必须在链
    fixed_required = [
        ("def _audit_summary_strict(", "bad.extend(_audit_summary_strict(",
         "摘要三槽句数骨架硬判据"),
        ("def _audit_subject_presence(", "bad.extend(_audit_subject_presence(",
         "本镜主体出场一致性硬判据"),
        ("def _audit_no_character_names(", "bad.extend(_audit_no_character_names(",
         "角色真名/称呼/裸代词标签化硬判据"),
        ("def _audit_media_exact(", "if exact_media:",
         "本镜 <Subject> 连续编号 + 参考图数量一致硬拦"),
        ("def _audit_retention(", "bad.extend(_audit_retention(",
         "延续分析模板行硬判据"),
        ("def _audit_cross_shot_binding(", "bad.extend(_audit_cross_shot_binding(",
         "跨镜 ref_identity 绑定一致性硬判据"),
    ]
    for def_mark, call_mark, label in fixed_required:
        if def_mark not in txt or call_mark not in txt:
            errors.append("H3 固定格式硬判据缺失或未挂入口（%s）" % label)
    if "def retention_body(" not in txt:
        errors.append("H3 延续分析唯一模板出口缺失：h3_format_gate.retention_body()")
    if "编号跳号" not in txt:
        errors.append("H3 门禁缺「本镜 <Subject> 连续编号 + 参考图数量一致」硬拦")
    if "def _audit_structural_one(" not in txt or "def _audit_six_segment_one(" not in txt:
        errors.append("H3 六段固定格式骨架入口缺失（_audit_structural_one / _audit_six_segment_one）")
    if "def audit_short_drama_six_segment(" not in txt or "def audit_ref2va_six_segment(" not in txt:
        errors.append("H3 公共门禁双入口缺失（audit_short_drama_six_segment / audit_ref2va_six_segment）")
    if "def enforce_h3_conversion(" not in txt:
        errors.append("H3 全管线唯一公共出口缺失：enforce_h3_conversion()")

    # 2) 程序不得回挂语义白/黑名单与语义正则审计器
    banned_semantic = (
        "_audit_film_spec_28", "_audit_no_fine_detail", "_audit_detail_purity",
        "_audit_detail_camera_and_space", "_audit_gaze_actionable", "_audit_written_micro",
        "_audit_plain_speech", "_audit_soundscape_purity", "_audit_prop_reference",
        "_audit_dead_action_beat", "_audit_static_adjective", "_audit_speech_lead_paradigm",
        "_audit_scene_furniture_anchor", "_SUMMARY_POSITION_RE", "_SUMMARY_SCENE_ANCHOR_RE",
        "_SUMMARY_ACTION_RE", "_SUMMARY_ACTION_VERB_RE", "_SUMMARY_CAM_TERM_RE",
        "_DETAIL_CONTROL_RE", "_SOUND_META_RE", "_WRITTEN_MICRO_RE", "_PLAIN_BANNED_RE",
        "_EYE_STATE_RE", "_GOAL_WHITELIST_RE", "_STATION_SENTENCE_RE", "_AUDITORS",
    )
    for banned in banned_semantic:
        if banned in txt:
            errors.append("H3 程序入口回挂语义词表/正则审计器：%s（语义须交模型复核终检）" % banned)

    # 3) 延续分析模板口径
    if "五官发型、服装、配饰、配件等完全保留" in txt:
        errors.append("H3 延续分析仍用逐项枚举五官/穿着的旧模板（人物须统一「身份、[具体特征、]面容、发型、服装等全部外观完全保留」，其余全交参考图）")
    if "等标志性外观完全保留" in txt or "，其余与<Picture" in txt:
        errors.append("H3 延续分析仍用「标志性外观 / 其余与<Picture N>一致」冗余句式（人物须统一「<Picture N>中<类别词>身份、[具体特征、]面容、发型、服装等全部外观完全保留。」）")
    if "<Picture %d>中%s身份%s、面容、发型、服装等全部外观完全保留。" not in txt:
        errors.append("H3 延续分析缺人物统一模板出口（<Picture N>中<类别词>身份、[具体特征、]面容、发型、服装等全部外观完全保留。）")

    # 4) 摘要三槽唯一出口（不维护动作白名单 / 位置禁写正则）
    if "def summary_scene_phrase(" not in txt or "def summary_interaction_phrase(" not in txt \
            or "def summary_flow_phrase(" not in txt:
        errors.append("H3 摘要三槽唯一出口缺失（summary_scene_phrase / summary_interaction_phrase / summary_flow_phrase）")
    op_path = os.path.join(h3_dir, "scripts", "h3_prompt_operator.py")
    if os.path.isfile(op_path):
        _op = _read_text(op_path)
        for fn in ("summary_scene_phrase(", "summary_interaction_phrase(", "summary_flow_phrase("):
            if fn not in _op:
                errors.append("H3 公共转换端摘要未走唯一出口：%s" % fn)
        if "的画面中央" in _op or " 中演绎剧情。" in _op:
            errors.append("H3 公共转换端摘要仍硬写「演绎剧情」或具体画面位置（须统一走 summary_scene_phrase()）")
        if ('head = "画面第一帧就是 "' in _op or 'head.startswith("画面第一帧就是")' in _op
                or 'comp = ("构图保持人物在画面合理位置' in _op or 'comp = ("构图全程保持人物同框' in _op):
            errors.append("H3 公共转换端仍把 head 流程控制字段 / 空话构图兜底拼进详细描述")
        if "def camera_line(" not in _op or "def spatial_anchor_sentence(" not in _op:
            errors.append("H3 公共转换端缺镜头语言三槽与空间坐标锚定出口（camera_line / spatial_anchor_sentence）")
        if ("def renumber_subjects(" not in _op or "subject_map" not in _op
                or "无额外音效" in _op or "场景自然声" in _op):
            errors.append("H3 公共转换端未按本镜出场主体局部连续重编号 / 仍带「无额外音效」兜底元说明")
        if "def add_gaze(" in _op or "def add_expression(" in _op or "def append_to_first_beat(" in _op:
            errors.append("H3 公共转换端仍保留自动硬塞表情/视线动作的函数（add_gaze / add_expression）")

    # 5) 模型复核在链：enforce_h3_conversion 默认 require_review=True 并调 require_model_review
    if "def enforce_h3_conversion(" in txt:
        i = txt.find("def enforce_h3_conversion(")
        j = txt.find("\n\n\n", i)
        body = txt[i:j if j > 0 else i + 4000]
        if "require_review=True" not in body:
            errors.append("enforce_h3_conversion 默认未开启模型复核（require_review 须默认 True）")
        if "model_review_gate" not in body or ("require_model_review(" not in body and "_require_review(" not in body):
            errors.append("enforce_h3_conversion 未调用模型复核门禁 require_model_review()")

    # 6) 各管线提交端统一出口
    render_path = os.path.join(skills_root, "fxai-story-mv", "scripts", "story_render_shortdrama.py")
    if os.path.isfile(render_path):
        _rp = _read_text(render_path)
        if "subject_maps=subject_maps" not in _rp or "FALLBACK_SFX" in _rp or "无额外音效" in _rp:
            errors.append("剧情 MV 提交端未按本镜映射裁剪参考图 / 仍带兜底音效元说明")
    node_path = os.path.join(h3_dir, "scripts", "h3_pipeline_node.py")
    if not os.path.isfile(node_path):
        errors.append("H3 转换通用管线节点缺失：h3_pipeline_node.py")
    else:
        _nd = _read_text(node_path)
        if ("def default_run(" not in _nd or "def default_spec(" not in _nd
                or "def default_feeds(" not in _nd or "GATE.enforce_h3_conversion(" not in _nd
                or "def gate(" not in _nd):
            errors.append("H3 转换通用管线节点未封装「输入→转换→规则加载+门禁+模型复核」整节")
        if "def _upstream_storyboard(" in _nd or "def _audit_upstream_binding(" in _nd:
            errors.append("H3 转换通用节点不得自造产线专属判据（须统一调公共门禁 enforce_h3_conversion）")
    for label, path in (
        ("剧情 MV 立项任务链", os.path.join(skills_root, "fxai-story-mv", "scripts", "story_init.py")),
        ("剧情 MV 任务入口", os.path.join(skills_root, "fxai-story-mv", "scripts", "task_entry.py")),
        ("唱歌 MV 任务入口", os.path.join(skills_root, "fxai-singing-mv", "scripts", "task_entry.py")),
    ):
        if os.path.isfile(path) and "h3_pipeline_node" not in _read_text(path):
            errors.append("%s 未引入 H3 转换通用管线节点（须由节点壳统一封装转换+门禁验收）" % label)
    required = [
        ("H3 公共转换端", os.path.join(h3_dir, "scripts", "h3_prompt_operator.py")),
        ("剧情 MV 提交端", os.path.join(skills_root, "fxai-story-mv", "scripts", "story_render_shortdrama.py")),
        ("短剧提示词门禁", os.path.join(skills_root, "fxai-short-drama", "drama_gate.py")),
        ("短剧渲染提交端", os.path.join(skills_root, "fxai-short-drama", "drama_pipeline.py")),
        ("广告 MV 提交端", os.path.join(skills_root, "fxai-ad-video", "scripts", "ad_drama_video.py")),
        ("唱歌 MV 提交端", os.path.join(skills_root, "fxai-singing-mv", "singing_core.py")),
        ("MV/口播公共转换端", os.path.join(skills_root, "fxai-audio-video", "audio_video.py")),
        ("数字人口播提交端", os.path.join(skills_root, "fxai-digital-human-video", "dh_video.py")),
        ("数字人分镜预检", os.path.join(skills_root, "fxai-digital-human-video", "scripts", "preflight.py")),
    ]
    for label, path in required:
        if not os.path.isfile(path):
            errors.append("%s缺失：%s" % (label, path))
            continue
        body = _read_text(path)
        if "enforce_h3_conversion(" not in body:
            errors.append("%s未走 H3 门禁唯一公共出口 enforce_h3_conversion（全管线须一致）" % label)
        if ("audit_ref2va_six_segment(" in body or "audit_short_drama_six_segment(" in body) \
                and label not in ("H3 公共转换端",):
            errors.append("%s 直接调底层 H3 门禁函数（须经 enforce_h3_conversion 统一加载规则全文）" % label)


def check_general_spec_scope(errors):
    """通用规范边界 ↔ 打斗专项归属 ↔ 中文正文口径（2026-12-23 用户定）。

    通用 = 任何类型视频都要用到的语法句式范式；打斗专属写法一律归 fxai-combat-design。
    防止「战斗发力链 / 战斗范本四段 / 英文四段」回潮进公共规范或 H3 写作规范。
    """
    std_scripts = os.path.dirname(os.path.abspath(__file__))
    skills_root = os.path.dirname(os.path.dirname(std_scripts))
    data = os.path.join(std_scripts, "film_spec_data.py")
    combat_doc = os.path.join(skills_root, "fxai-combat-design",
                              "references", "11-战斗动作力学与一镜到底镜头范式.md")
    spec03 = os.path.join(skills_root, "fxai-h3-video-prompt",
                          "scripts", "specs", "spec_03.py")
    h3_gate = os.path.join(skills_root, "fxai-h3-video-prompt", "h3_format_gate.py")

    # 公共规范 21 / 22 / 28 册不得写进打斗专属的实质条文（指向打斗层的指针不算）
    combat_marks = ("腰胯 / 肩背启动", "范本四段）", "入戏（前景擦镜",
                    "《万潮听令》", "爆发判定点：给一个明确时刻",
                    "动作—镜头—特效耦合：写「谁引导谁」")
    try:
        import importlib.util as _ilu
        _sp = _ilu.spec_from_file_location("_std_scope_film_spec_data", data)
        _md = _ilu.module_from_spec(_sp)
        _sp.loader.exec_module(_md)
        for sid in ("21", "22", "28"):
            body = _md.SPEC.get(sid, "")
            for mark in combat_marks:
                if mark in body:
                    errors.append("公共规范 %s 册混入打斗专属条文「%s」，须迁至 fxai-combat-design/references/11" % (sid, mark))
    except Exception as exc:
        errors.append("公共规范边界检查读 film_spec_data.SPEC 失败：%s" % exc)

    # 打斗专属迁出落点必须在，且指向登记
    if not os.path.isfile(combat_doc):
        errors.append("打斗专属范式缺失：fxai-combat-design/references/11-战斗动作力学与一镜到底镜头范式.md")
    else:
        body = _read_text(combat_doc)
        for mark in ("发力链", "范本四段", "动作—镜头—特效耦合"):
            if mark not in body:
                errors.append("打斗专项 11 册缺迁出条文：%s" % mark)
        skill_md = os.path.join(skills_root, "fxai-combat-design", "SKILL.md")
        if "references/11-战斗动作力学与一镜到底镜头范式.md" not in _read_text(skill_md):
            errors.append("fxai-combat-design/SKILL.md 未登记 11 册")

    # 中文正文口径：英文四段旧口径不得回潮
    if os.path.isfile(spec03):
        body = _read_text(spec03)
        if "四段正文（摘要 / 详细描述 / 整体音效 / 非叙事音乐）全部英文" in body:
            errors.append("H3 写作规范 03 册回潮为英文四段口径")
    if os.path.isfile(h3_gate):
        body = _read_text(h3_gate)
        for mark in ("_ENGLISH_SECTIONS", "该段须全英文"):
            if mark in body:
                errors.append("H3 门禁回潮为英文四段分支：%s" % mark)
        if "须用中文按公共规范 28 册语法句式落笔" not in body:
            errors.append("H3 门禁入口缺中文正文口径判据（英文四段回潮防护）")


def check_api_gate(root, errors, notes):
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "fxai-common"))
    import api_guard
    for path in iter_files(root):
        if not path.endswith(".py"):
            continue
        try:
            with open(path, encoding="utf-8") as f:
                code = f.read()
        except (OSError, UnicodeDecodeError):
            continue
        for item in api_guard.audit_code(path, code):
            errors.append(item)


def audit(root, junk=False, fix=False):
    """只有 ERROR 一个层级：命中即失败；notes 仅承载「已自动补段」这类进度回执。"""
    name = os.path.basename(root.rstrip("\\/"))
    errors, notes = [], []
    check_skill_md(root, errors, notes)
    check_manifest_contract(root, name, errors, notes, fix=fix)
    check_category_registry(errors, notes)
    check_chrome_component(root, name, errors)
    check_gpu_gate_contract(root, name, errors)
    check_gpu_self_heal_contract(root, name, errors)
    check_video_frame_contract(root, name, errors)
    check_aigc_mark_contract(root, name, errors)
    check_delivery_bitrate_contract(root, name, errors)
    check_film_spec_gate_contract(errors)
    check_h3_prompt_gate_entry(errors)
    check_general_spec_scope(errors)
    check_api_gate(root, errors, notes)
    for path in iter_files(root):
        rel = os.path.relpath(path, root).replace("\\", "/")
        if rel.startswith("scripts/") and rel.endswith("check_standard.py"):
            continue  # 体检工具自身携带判定词表，跳过
        check_program_echo(path, rel, errors)  # 程序即规则：第一优先，文档复述程序判据即 ERROR
        check_text(path, rel, errors, notes)
    if junk:
        check_junk(root, errors, notes)
    return name, errors, notes


def report(name, errors, notes):
    for item in errors:
        print("[ERROR] %s" % item)
    for item in notes:
        print("[NOTE] %s" % item)
    print("----")
    print("%s: ERROR %d" % (name, len(errors)))


def main():
    ap = argparse.ArgumentParser(description="fxai-standard 规范体检")
    ap.add_argument("skill_dir", nargs="?", help="技能目录（含 SKILL.md）")
    ap.add_argument("--skills-root", help="批量：扫该目录下全部 fxai-* 技能")
    ap.add_argument("--junk", action="store_true", help="加查垃圾文件与孤儿目录")
    ap.add_argument("--fix", action="store_true", help="自动补项目清单指针段（幂等）")
    ap.add_argument("--workflow-audit", action="store_true",
                    help="出包前加查：fxai-workflow 的全部工作流依赖是否登记齐全（别名/指纹/安装源）")
    args = ap.parse_args()

    if args.skills_root:
        base = os.path.abspath(args.skills_root)
        if not os.path.isdir(base):
            print("目录不存在：%s" % base)
            return 2
        targets = [
            os.path.join(base, d) for d in sorted(os.listdir(base))
            if d.startswith("fxai-") and os.path.isdir(os.path.join(base, d))
        ]
        if not targets:
            print("未找到 fxai-* 技能：%s" % base)
            return 2
        bad = 0
        for root in targets:
            name, errors, notes = audit(root, junk=args.junk, fix=args.fix)
            print("%-32s ERROR %-2d" % (name, len(errors)))
            for item in errors:
                print("    [ERROR] %s" % item)
            for item in notes:
                print("    [NOTE] %s" % item)
            if errors:
                bad += 1
        print("----")
        print("合计 %d 个技能，%d 个有 ERROR" % (len(targets), bad))
        return 1 if bad else 0

    if not args.skill_dir:
        ap.print_help()
        return 2
    root = os.path.abspath(args.skill_dir)
    if not os.path.isdir(root):
        print("目录不存在：%s" % root)
        return 2
    name, errors, notes = audit(root, junk=args.junk, fix=args.fix)
    report(name, errors, notes)
    if args.workflow_audit and name == "fxai-workflow":
        try:
            home = os.path.expanduser("~")
            wf_dir = os.path.join(home, ".workbuddy", "skills", "fxai-workflow")
            if wf_dir not in sys.path:
                sys.path.insert(0, wf_dir)
            import workflow_readiness as WR
            rep = WR.audit()
            print(WR.format_audit(rep))
            if not rep["pass"]:
                errors = list(errors) + ["工作流发布检查：%d 项未登记/占位节点" % len(rep["errors"])]
        except Exception as e:
            notes.append("工作流发布检查跳过：%r" % (e,))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
