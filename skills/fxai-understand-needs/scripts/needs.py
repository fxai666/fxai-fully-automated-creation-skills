"""
理解需求（通用类 NeedsFlow）：一切「从头生成的创作」共用的开场第一步。

凡从头创作（MV/剧情MV/短剧/小说/公众号文章/口播/广告…），开场先走本步：
接收用户原始需求 → 对话澄清 → 完整理解意图/目标/注意事项 → 盘点能力缺口 →
落盘 需求.md 与 需求理解.md。可反复对话，用户确认后才放行下游。

封装成类供各创作技能与任务链统一复用，全管线共用这一份。
程序即规则：本类实现"落盘/对话轮次/确认/门禁/系统提示词/链首节点"的判据；
对话怎么问、理解对不对这类程序判不了的部分，交 scripts/load_fxai-understand-needs_spec.py 01 手册。

命令行：
  python needs.py <项目> write   --brief <文本> [--theme <主题>] [--chars <角色,...>]   # 落盘 需求.md
  python needs.py <项目> config                            # 读全局能力盘点(fxai-common/capabilities)：阵容/复用判定/画幅/已有服务/现成资产，落盘 全局配置快照.json
  python needs.py <项目> understand [--want <文本>] [--purpose <文本>] [--constraints <文本>] [--gap <文本>] [--direction <文本>]
                                                          # 按程序内 Markdown 模板落盘 需求理解.md
  python needs.py <项目> dialog  --text <文本>             # 追加一轮对话记录（澄清过程）
  python needs.py <项目> confirm                           # 用户确认：置 需求确认.json confirmed=true
  python needs.py <项目> gate                              # 门禁：需全局配置快照+需求+理解+确认齐全且已确认，退出0；否则1
  python needs.py <项目> prompt                            # 打印系统提示词 + 用户原始需求（供链执行器调用）

作为类复用：
  from needs import NeedsFlow
  NeedsFlow(project).write(brief, theme, chars)      # 落盘原始需求
  NeedsFlow(project).load_config()                   # 读全局能力盘点：阵容/复用判定/画幅/已有服务/现成资产，落盘全局配置快照
  NeedsFlow(project).understand(want=..., purpose=..., constraints=..., gap=..., direction=...)
                                                     # 按程序内 Markdown 模板落盘理解结论
  NeedsFlow(project).dialog(text)                    # 追加对话轮
  NeedsFlow(project).confirm()                       # 用户确认
  NeedsFlow(project).gate()                          # -> (bool, 说明)
  NeedsFlow(project).sys_prompt()                    # -> 系统提示词 + 用户原始需求
  NeedsFlow(project).first_node(name, spec, gate)    # -> 标准链首「理解需求」节点 dict

退出码：gate 通过 0 / 未通过 1；其他动作成功 0；参数错误 2。
"""
import os
import sys
import json
import re
from datetime import datetime

# === 文件索引适配器：读写统一走 文件索引.json 映射 ===
import importlib.util as _fi_util


def _fi_load():
    import os as _os
    d = _os.path.dirname(_os.path.abspath(__file__))
    for _ in range(7):
        c = _os.path.join(d, "fxai-standard", "scripts", "file_index.py")
        if _os.path.isfile(c):
            s = _fi_util.spec_from_file_location("file_index_needs", c)
            m = _fi_util.module_from_spec(s)
            s.loader.exec_module(m)
            return m
        d = _os.path.dirname(d)
    return None


fi = _fi_load()


def _common_mod(name, alias):
    import os as _os
    d = _os.path.dirname(_os.path.abspath(__file__))
    for _ in range(7):
        c = _os.path.join(d, "fxai-common", name)
        if _os.path.isfile(c):
            s = _fi_util.spec_from_file_location(alias, c)
            m = _fi_util.module_from_spec(s)
            s.loader.exec_module(m)
            return m
        d = _os.path.dirname(d)
    return None


caps = _common_mod("capabilities.py", "caps_needs")
cr = _common_mod("cast_reuse.py", "cr_needs")
_fnames = _common_mod("file_names.py", "fnames_needs")

# 固定文件名（逻辑名，经适配器映射物理名）——唯一真相源 fxai-common/file_names.py
BRIEF_FILE = _fnames.REQUIRE if _fnames else "需求.md"
CONFIG_FILE = _fnames.CONFIG_SNAPSHOT if _fnames else "全局配置快照.json"
UNDERSTAND_FILE = _fnames.UNDERSTAND if _fnames else "需求理解.md"
CONFIRM_FILE = _fnames.CONFIRM if _fnames else "需求确认.json"

# 理解结论落盘模板：Markdown 结构化标签，程序拼装、门禁校验，落盘只走模板。
UNDERSTAND_TEMPLATE = [
    ("title", "# 需求理解"),
    ("want", "## ①想要什么"),
    ("purpose", "## ②目的"),
    ("constraints", "## ③注意事项与硬约束"),
    ("gap", "## ④能力缺口"),
    ("direction", "## ⑤创作方向（歌词与场景相互设计）"),
]
UNDERSTAND_HEADINGS = [h for _, h in UNDERSTAND_TEMPLATE]

# Show Bible 两根支柱：创作方向段必须同时立住音乐基调与场景蓝图。
# 这两项是解开「先有歌词还是先有场景」循环的上游——需求阶段不定，后面就各自为政。
BIBLE_MUSIC_TOKENS = ("音乐", "曲风", "基调", "调性", "风格", "BPM", "旋律")
BIBLE_SCENE_TOKENS = ("场景", "画面", "镜头", "地点", "意境", "屋", "厅", "园", "台", "廊")


def bible_direction_gaps(text):
    """检查⑤创作方向段是否含 Show Bible 的音乐基调与场景蓝图两根支柱。返回缺项列表。"""
    section = ""
    marker = UNDERSTAND_TEMPLATE[-1][1]  # "## ⑤创作方向（歌词与场景相互设计）"
    if marker in (text or ""):
        section = text.split(marker, 1)[1]
    else:
        # 兼容旧标题写法：找含「创作方向」的那一行往后取
        for line in (text or "").splitlines():
            if "创作方向" in line and line.lstrip().startswith("#"):
                section = (text or "").split(line, 1)[1]
                break
    gaps = []
    if not any(t in section for t in BIBLE_MUSIC_TOKENS):
        gaps.append("音乐基调（曲风/基调/风格）")
    if not any(t in section for t in BIBLE_SCENE_TOKENS):
        gaps.append("场景蓝图（场景/地点/意境）")
    return gaps

# 全局配置：单一事实源在宿主配置根，本程序只读不写。路径由 HOME 推导，不写死盘符。
GLOBAL_CONFIG_REL = os.path.join(".workbuddy", "fxai_global.json")


def _global_config_path():
    home = os.path.expanduser("~")
    p = os.path.join(home, GLOBAL_CONFIG_REL)
    if os.path.isfile(p):
        return p
    override = os.environ.get("FXAI_GLOBAL_CONFIG", "")
    if override and os.path.isfile(override):
        return override
    return ""


def _read_global():
    p = _global_config_path()
    if not p:
        return None, "全局配置未找到：~/%s（或环境变量 FXAI_GLOBAL_CONFIG）" % GLOBAL_CONFIG_REL
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f), p
    except (OSError, ValueError) as e:
        return None, "全局配置读取失败：%s" % e


def _extract_cast(cfg):
    key = cfg.get("default_role_pair", "")
    pairs = cfg.get("role_pairs", {})
    pair = pairs.get(key, {})
    members = []
    for m in pair.get("members", []):
        members.append({
            "key": m.get("key", ""),
            "gender": m.get("gender", ""),
            "picture_index": m.get("picture_index", 0),
            "ref_server": m.get("ref_server", ""),
            "ref_single_view": m.get("ref_single_view", ""),
            "anchor": m.get("anchor", ""),
        })
    return {
        "default_role_pair": key,
        "aliases": pair.get("alias", []),
        "casting_rule": pair.get("casting_rule", ""),
        "members": members,
    }


def _extract_layout(cfg, cfg_path):
    proj_root = cfg.get("projects", {}).get("root", "")
    max_edge = 0
    if proj_root:
        pc = os.path.join(proj_root, "MV", "config.json")
        if os.path.isfile(pc):
            try:
                with open(pc, encoding="utf-8") as f:
                    max_edge = int(json.load(f).get("defaults", {}).get("video_max_edge", 0))
            except (OSError, ValueError):
                max_edge = 0
    return {
        "max_edge": max_edge,
        "orientation_rule": "二选一：横屏 / 竖屏；只用最大分辨率 max_edge 约束长边，不用固定宽高默认值",
        "max_edge_source": os.path.join(proj_root, "MV", "config.json") if max_edge else "未提供，需人指定",
        "global_config_path": cfg_path,
    }

# 默认系统提示词：链执行器与直接调用共用一份，统一从这里取。
DEFAULT_SYS_PROMPT = (
    "你是创作执行者，任务是执行任务链程序给出的当前节点，不是自己翻手册决定动作。"
    "开工先 chain_run.py <项目> next，按程序吐出的规范(spec)/职责(run)/门禁(gate)执行，"
    "产物走文件索引逻辑名落盘，最后 chain_run.py run 由程序写状态；"
    "目录与文件名统一由程序建、按文件索引落盘（chain_stray 一票否决裸落盘）。"
    "动手前先完整理解用户的创作需求，再开始创作。"
    "第零步先读全局配置：执行 config 动作读宿主全局配置fxai_global.json，"
    "把默认主角与宠物阵容（default_role_pair 的 members）、画幅规则、现成套系复用判定、"
    "已有配音/转写/人声分离/音色克隆/生图服务、发布版工作流/素材库/字体等能力"
    "一次性落盘成 全局配置快照.json（全局能力盘点见 fxai-common/capabilities.py）。"
    "角色选角一律从这份快照取——已在配置登记的角色（如机器人女主、机器人搭档男主、宠物池）"
    "直接按 members 顺序与 picture_index 用，已登记角色按已覆盖处理。"
    "快照 cast.members 盘点到多位成员时，整支主角团默认都是可调动的创作素材："
    "按剧情需要调度全员、给每位安排戏份与高光；默认按整支团队编排，"
    "仅当用户明确限定时才收窄。先看清手上有什么牌，再用这些牌去设计剧情创意。"
    "快照 cast_reuse.hit=true 表示命中现成套系：人物图纯引用复用这些 views 参考图，"
    "需求理解里只写复用与缺口处置的结论，从头生成的措辞留给生成环节，"
    "只需登记角色来自哪套现成阵容；这些已有能力也不列进能力缺口，缺口只写真缺的能力；"
    "场景图不受此判定影响，仍按创作需要设计。命中套系仍写生成类措辞的，闸门会拦下。"
    "『头像』与『复用』是两个概念：需求提到『头像』（含别名）时，人物参考图一律从全局配置快照的 "
    "avatars 节取（默认 avatar/000=女主、avatar/001=男主），走『重生』路线——把这些真人头像当面部参考"
    "复刻五官、按当歌穿搭生成新角色四视图（generate），现成套系只走 generate 重出；"
    "此时理解结论应写『用男女主头像重生古装形象/生成四视图』这类措辞，属正确，不被复用冲突闸门拦；"
    "立项用 --avatars 取角色，制作.json 打 avatar_regenerate 标记，cast_reuse 判定自动落空。"
    "理解要回答清楚：①用户想要什么（题材/主角/故事/情绪/成片形态）；"
    "②想达到什么目的（用途/受众/要传达的核心）；"
    "③注意事项与硬约束：画幅只按『最大分辨率 max_edge + 横屏或竖屏二选一』确认，"
    "画幅只按 max_edge + 横/竖推导；视频生成引擎在需求阶段明确并落进全局配置快照的 video_engine"
    "（如 MiniMax H3），这是后续分镜逐镜时长按引擎网格对齐的唯一真相源，未明确则门禁不放行；"
    "时长/禁忌/必须出现的元素照常列；"
    "④能力缺口：这条需求要用哪些技能、现有是否覆盖、缺什么先补什么。"
    "理解还要给出创作方向：把用户的原始想法转化成一条可执行的创作主线——"
    "先定创作方向（题材基调与情绪），再据此设计歌词与场景；"
    "歌词与场景是相互的：先有创作方向，再想写什么样的歌词、配什么样的场景，"
    "每个场景对应哪段歌词一并考虑，不把场景清单当成缺失项去问用户。"
    "需求含糊处先与用户对话澄清，把理解结论写入 需求理解.md；"
    "经用户确认后本步才算通过，后续所有环节以理解结论为准。"
)


def _now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class NeedsFlow:
    """从头创作的第一步：理解需求。各管线共用的通用实现。"""

    def __init__(self, project, sys_prompt=""):
        self.project = os.path.abspath(project)
        self._prompt_override = sys_prompt.strip()

    # ---- 路径（经文件索引适配器）----
    def _path(self, logical, writing=False):
        if fi is not None:
            return fi.path(self.project, logical, writing=writing)
        return os.path.join(self.project, logical)

    def _read(self, logical):
        p = self._path(logical)
        if not os.path.isfile(p):
            return ""
        with open(p, encoding="utf-8") as f:
            return f.read().strip()

    def _write(self, logical, text):
        p = self._path(logical, writing=True)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            f.write(text.strip() + "\n")
        return p

    # ---- 落盘：用户原始需求 ----
    def write(self, brief, theme="", chars=None):
        """落盘 需求.md：用户原始输入原样保留，主题/角色作结构化补充。"""
        parts = [
            "# 创作需求（用户原始输入）",
            "",
            "## 用户原始需求",
            (brief or "").strip() or "（待对话澄清）",
            "",
            "## 主题",
            (theme or "").strip(),
            "",
            "## 角色",
            ", ".join(chars or []),
            "",
        ]
        self._write(BRIEF_FILE, "\n".join(parts))
        # 确认状态初始化：新需求进来，标记回到未确认。
        self._reset_confirm()
        return self._path(BRIEF_FILE)

    def brief(self):
        return self._read(BRIEF_FILE)

    # ---- 落盘：全局配置快照（选角与画幅的唯一来源）----
    def _cast_names(self, cfg=None):
        names = []
        brief = self.brief()
        m = re.search(r"^##\s*角色\s*\n(.+)$", brief, re.M)
        if m:
            names = [x.strip() for x in m.group(1).split(",") if x.strip()]
        if not names:
            mk = self._path("制作.json")
            if os.path.isfile(mk):
                try:
                    with open(mk, encoding="utf-8") as f:
                        names = [str(x).strip() for x in (json.load(f).get("characters") or []) if str(x).strip()]
                except (OSError, ValueError):
                    names = []
        if not names and cr is not None:
            brief = self.brief()
            names = [k for k in cr._registered_by_name(cfg) if k and k in brief]
        return names

    def load_config(self, names=None):
        cfg, src = _read_global()
        if cfg is None:
            return None, src
        if caps is not None:
            snapshot = caps.scan(self.project, cfg)
            snapshot["source"] = src
            names = list(names or []) or self._cast_names(cfg)
            if names and cr is not None:
                hits, missing = cr.resolve_reuse_refs(names, cfg)
                snapshot["reuse_cast"] = [
                    {"key": n, "ref_server": hits[n], "mode": "reuse"}
                    for n in names if n in hits
                ]
                if not missing:
                    snapshot["cast_reuse"] = {
                        "hit": True,
                        "refs": [{"role": n, "ref": hits[n]} for n in names],
                        "note": "命中全局已登记复用四视图（role_pairs + avatars mode=reuse）：人物图纯引用复用，不生成四视图",
                    }
        else:
            snapshot = {
                "source": src,
                "cast": _extract_cast(cfg),
                "layout": _extract_layout(cfg, src),
                "cast_reuse": {"hit": False, "refs": [], "note": "能力盘点模块不可用，按生成逻辑"},
            }
        self._write(CONFIG_FILE, json.dumps(snapshot, ensure_ascii=False, indent=2))
        return snapshot, src

    def config_snapshot(self):
        text = self._read(CONFIG_FILE)
        if not text:
            return None
        try:
            return json.loads(text)
        except ValueError:
            return None

    # ---- 落盘：理解结论 / 对话记录 ----
    @staticmethod
    def _split_legacy(text):
        """把旧式【标签】纯文本拆进模板字段，兼容 understand --text 旧调用。"""
        fields = {}
        cur = None
        for line in (text or "").splitlines():
            m = re.match(r"^【([^】]+)】\s*(.*)$", line.strip())
            if m:
                cur = m.group(1)
                fields[cur] = m.group(2)
            elif cur:
                fields[cur] += "\n" + line.strip()
        return fields

    def understand(self, text="", **fields):
        """落盘 需求理解.md：按程序内 Markdown 模板拼装，禁裸文本直写。

        优先用具名字段（want/purpose/constraints/gap/direction）；
        只给 text 时按【标签】拆进字段，无标签的整段归入「想要什么」。
        """
        if not fields and (text or "").strip():
            fields = self._split_legacy(text)
        label_map = {
            "want": ["想要什么", "全局配置快照"],
            "purpose": ["目的"],
            "constraints": ["注意事项与硬约束", "硬约束", "注意事项"],
            "gap": ["能力缺口"],
            "direction": ["创作方向", "创作方向→歌词与场景相互设计"],
        }
        picked = {}
        for key, aliases in label_map.items():
            val = (fields.get(key) or "").strip()
            if not val:
                for a in aliases:
                    if (fields.get(a) or "").strip():
                        val = fields[a].strip()
                        break
            picked[key] = val
        parts = [UNDERSTAND_HEADINGS[0], ""]
        for key, heading in UNDERSTAND_TEMPLATE[1:]:
            parts += [heading, "", picked.get(key) or "（待澄清）", ""]
        self._write(UNDERSTAND_FILE, "\n".join(parts))
        return self._path(UNDERSTAND_FILE)

    def understanding(self):
        return self._read(UNDERSTAND_FILE)

    def reuse_conflicts(self, text=None):
        """命中现成套系时，返回理解文档里的生成类矛盾措辞；无/未命中返回空列表。"""
        if caps is None:
            return []
        return caps.reuse_conflicts(text if text is not None else self.understanding(),
                                    caps=self.config_snapshot(), project=self.project)

    def dialog(self, text):
        """把一轮澄清对话追加进 需求理解.md 的对话记录段。"""
        stamp = _now()
        block = "\n\n### 对话 %s\n\n%s\n" % (stamp, (text or "").strip())
        p = self._path(UNDERSTAND_FILE, writing=True)
        old = self.understanding()
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            f.write((old + block).strip() + "\n")
        return p

    # ---- 用户确认 ----
    def _confirm_path(self):
        return self._path(CONFIRM_FILE, writing=True)

    def _reset_confirm(self):
        data = {"confirmed": False, "confirmed_at": "", "note": ""}
        p = self._confirm_path()
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.write("\n")

    def confirm(self, note=""):
        """用户确认：置 confirmed=true。对话澄清完成、用户点头后调用。"""
        data = {"confirmed": True, "confirmed_at": _now(), "note": note or ""}
        p = self._confirm_path()
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.write("\n")
        return p

    def confirmed(self):
        p = self._path(CONFIRM_FILE)
        if not os.path.isfile(p):
            return False
        try:
            with open(p, encoding="utf-8") as f:
                return bool(json.load(f).get("confirmed"))
        except (OSError, ValueError):
            return False

    # ---- 视频引擎真相源：需求阶段明确，下游按时长算法对齐 ----
    def video_engine(self):
        """从全局配置快照读视频引擎（规则：需求阶段必须明确且已登记，否则下游时长算法缺位）。"""
        text = self._read(CONFIG_FILE)
        try:
            snap = json.loads(text)
        except (OSError, ValueError):
            return ""
        return str(snap.get("video_engine") or "").strip()

    # ---- 门禁：需求 + 理解 + 确认 ----
    def gate(self):
        """验三件齐全且用户已确认。返回 (是否通过, 说明)。"""
        missing = []
        for logical in (CONFIG_FILE, BRIEF_FILE, UNDERSTAND_FILE):
            p = self._path(logical)
            if not os.path.isfile(p) or os.path.getsize(p) < 16:
                missing.append(logical)
        if not self.confirmed():
            missing.append("用户确认（%s confirmed=true）" % CONFIRM_FILE)
        if missing:
            return False, "缺：" + "、".join(missing)
        text = self.understanding()
        absent = [h for h in UNDERSTAND_HEADINGS if h not in text]
        if absent:
            return False, "%s 未按 Markdown 模板落盘，缺标题：%s" % (UNDERSTAND_FILE, "、".join(absent))
        conflicts = self.reuse_conflicts(text)
        if conflicts:
            return False, ("%s 命中现成套系却仍写生成类措辞：%s；"
                           "角色应写为纯引用复用（不生成四视图、不写服装/形制设定）") % (
                               UNDERSTAND_FILE, "、".join(conflicts))
        gaps = bible_direction_gaps(text)
        if gaps:
            return False, ("%s 的创作方向缺 Show Bible 支柱：%s——需求阶段须立住音乐基调与场景蓝图，"
                           "作歌词/音乐/场景的共同上游") % (UNDERSTAND_FILE, "、".join(gaps))
        # 视频引擎真相源：需求阶段必须明确且已登记，下游（分镜时长按引擎网格对齐）才不缺算法。
        eng = self.video_engine()
        known = list(getattr(caps, "SUPPORTED_VIDEO_ENGINES", ())) if caps else []
        if not eng:
            return False, ("%s 缺 video_engine（视频生成引擎）——需求阶段必须明确用哪个引擎，"
                           "分镜时长才能按对应网格算法对齐（已登记：%s）"
                           % (CONFIG_FILE, "、".join(known) or "见 capabilities"))
        if known and eng not in known:
            return False, ("%s 的 video_engine=%r 未登记（已登记：%s）——"
                           "未登记引擎无时长网格算法，分镜无法对齐，先在 capabilities 登记或改用已登记引擎"
                           % (CONFIG_FILE, eng, "、".join(known)))
        return True, ("全局能力已盘点、需求按 Show Bible 模板理解并经用户确认，"
                      "视频引擎=%s 已登记，放行创作" % eng)

    # ---- 系统提示词 + 用户原始需求 ----
    def sys_prompt(self):
        base = self._prompt_override or DEFAULT_SYS_PROMPT
        brief = self.brief()
        if brief:
            base += "\n\n【用户原始需求】\n" + brief
        return base

    # ---- 生成标准链首节点 ----
    def first_node(self, name="理解需求", spec=None, gate_cmd="", role=""):
        """各创作技能立项脚本调用，产出统一格式的链首节点 dict。

        role：把守理解需求节点的审核角色名，产线特化（剧情MV需求分析师 / 短剧需求分析师…），
        由各产线立项脚本传入；留空则保持兼容。
        规范数据源：公共手册已内置 specs/spec_01.py，spec 路牌改走 load_needs_spec.py 01，
        feeds 由程序直读该册正文喂给模型，MD 手册留作人读源。
        """
        here = os.path.dirname(os.path.abspath(__file__))
        loader = os.path.normpath(os.path.join(here, "..", "load_needs_spec.py"))
        py = '"%s"' % sys.executable.replace('"', '\\"')
        ld = '"%s"' % loader.replace('"', '\\"')
        read_cmd = "%s %s 01" % (py, ld)
        spec_cmd = read_cmd
        sp = []
        for s in (spec or []):
            sp.append(spec_cmd if "fxai-understand-needs/scripts/load_fxai-understand-needs_spec.py 01" in s else s)
        if not sp:
            sp = [spec_cmd]
        feeds = [{
            "layer": "needs_spec", "stage": "01", "role": "执行者",
            "when": "理解需求环节规范（程序直读，开工必读）",
            "读取命令": read_cmd,
            "加载凭据命令": "%s %s --stamp 01 <项目根>" % (py, ld),
            "验资料命令": "%s %s --check-stamp 01 <项目根>" % (py, ld),
        }]
        node = {
            "id": "intent",
            "name": name,
            "source": "generate",
            "run": "",
            "outputs": [CONFIG_FILE, BRIEF_FILE, UNDERSTAND_FILE, CONFIRM_FILE],
            "spec": sp,
            "feeds": feeds,
            "sys_prompt": self._prompt_override or DEFAULT_SYS_PROMPT,
            "gate": gate_cmd,
            "role": role,
            "upstream_contract": {
                "layer": "创意层（通用供料层）",
                "handoff": "创意方案包.md + 产线派单卡.md 经 需求.md 注入",
                "digest": "上游只提供指导性需求，场景数/镜数/镜长/资产/门禁按本产线真相源消化",
            },
        }
        return node


def _main(argv):
    if len(argv) < 3:
        print(__doc__, file=sys.stderr)
        return 2
    project, action = argv[1], argv[2]
    flow = NeedsFlow(project)
    opts = argv[3:]
    kw = {}
    i = 0
    while i < len(opts):
        if opts[i].startswith("--") and i + 1 < len(opts):
            kw[opts[i][2:]] = opts[i + 1]
            i += 2
        elif opts[i].startswith("--"):
            kw[opts[i][2:]] = True
            i += 1
        else:
            i += 1

    if action == "write":
        flow.write(kw.get("brief", ""), kw.get("theme", ""),
                   (kw.get("chars") or "").split(",") if kw.get("chars") else [])
        print("[needs] 已落盘 %s（未确认）" % BRIEF_FILE)
        return 0
    if action == "config":
        snap, src = flow.load_config((kw.get("chars") or "").split(",") if kw.get("chars") else None)
        if snap is None:
            print("[needs] 读配置失败：%s" % src, file=sys.stderr)
            return 1
        cast = snap["cast"]
        layout = snap["layout"]
        print("[needs] 已落盘 %s，来源 %s" % (CONFIG_FILE, src))
        print("[needs] 默认阵容：%s" % cast["default_role_pair"])
        for m in cast["members"]:
            print("  %d. %s（%s）ref=%s" % (
                m["picture_index"], m["key"], m["gender"], m["ref_server"]))
        print("[needs] 画幅：max_edge=%s（%s）；%s" % (
            layout["max_edge"], layout.get("max_edge_source", ""), layout["orientation_rule"]))
        reuse = snap.get("cast_reuse") or {}
        print("[needs] 现成套系：%s" % (
            "命中，人物图纯引用复用（不生成四视图）" if reuse.get("hit") else reuse.get("note", "未命中")))
        svc = snap.get("services") or {}
        if svc:
            print("[needs] 已有能力：生图=%s 配音=%s 转写=%s 分离=%s 克隆=%s" % (
                bool((svc.get("image_video") or {}).get("comfy_url")),
                (svc.get("tts") or {}).get("default_engine") or "无",
                bool((svc.get("transcribe") or {}).get("local_url") or (svc.get("transcribe") or {}).get("cloud_url")),
                svc.get("vocal_separation", False),
                bool((svc.get("voice_clone_rvc") or {}).get("local_url"))))
        return 0
    if action == "understand":
        fields = {k: v for k, v in kw.items()
                  if k in ("want", "purpose", "constraints", "gap", "direction") and isinstance(v, str)}
        flow.understand(kw.get("text", "") if isinstance(kw.get("text"), str) else "", **fields)
        print("[needs] 已按 Markdown 模板落盘 %s" % UNDERSTAND_FILE)
        return 0
    if action == "dialog":
        flow.dialog(kw.get("text", ""))
        print("[needs] 已追加一轮对话")
        return 0
    if action == "confirm":
        flow.confirm(kw.get("note", "") if isinstance(kw.get("note"), str) else "")
        print("[needs] 用户已确认")
        return 0
    if action == "gate":
        ok, msg = flow.gate()
        print("[needs] 门禁%s：%s" % ("通过" if ok else "未过", msg))
        return 0 if ok else 1
    if action == "prompt":
        print(flow.sys_prompt())
        return 0
    print("未知动作：%s" % action, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(_main(sys.argv))
