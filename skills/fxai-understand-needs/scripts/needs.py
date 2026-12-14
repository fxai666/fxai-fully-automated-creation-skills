"""
理解需求（通用类 NeedsFlow）：一切「从头生成的创作」共用的开场第一步。

凡从头创作（MV/剧情MV/短剧/小说/公众号文章/口播/广告…），开场先走本步：
接收用户原始需求 → 对话澄清 → 完整理解意图/目标/注意事项 → 盘点能力缺口 →
落盘 需求.md 与 需求理解.md。可反复对话，用户确认后才放行下游。

封装成类供各创作技能与任务链统一复用，避免每套管线各写一份。
程序即规则：本类实现"落盘/对话轮次/确认/门禁/系统提示词/链首节点"的判据；
对话怎么问、理解对不对这类程序判不了的部分，交 references/01 手册。

命令行：
  python needs.py <项目> write   --brief <文本> [--theme <主题>] [--chars <角色,...>]   # 落盘 需求.md
  python needs.py <项目> understand --text <文本>          # 落盘 需求理解.md（模型理解后写入）
  python needs.py <项目> dialog  --text <文本>             # 追加一轮对话记录（澄清过程）
  python needs.py <项目> confirm                           # 用户确认：置 需求确认.json confirmed=true
  python needs.py <项目> gate                              # 门禁：需求/理解/确认齐全且已确认，退出0；否则1
  python needs.py <项目> prompt                            # 打印系统提示词 + 用户原始需求（供链执行器调用）

作为类复用：
  from needs import NeedsFlow
  NeedsFlow(project).write(brief, theme, chars)      # 落盘原始需求
  NeedsFlow(project).understand(text)                # 落盘理解结论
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

# 固定文件名（逻辑名，经适配器映射物理名）
BRIEF_FILE = "需求.md"
UNDERSTAND_FILE = "需求理解.md"
CONFIRM_FILE = "需求确认.json"

# 默认系统提示词：链执行器与直接调用共用一份，避免多处漂移。
DEFAULT_SYS_PROMPT = (
    "你是创作执行者。动手前先完整理解用户的创作需求，再开始创作。"
    "理解要回答清楚：①用户想要什么（题材/主角/故事/情绪/成片形态）；"
    "②想达到什么目的（用途/受众/要传达的核心）；"
    "③注意事项与硬约束（时长/画幅/禁忌/必须出现的元素）；"
    "④能力缺口：这条需求要用哪些技能、现有是否覆盖、缺什么先补什么。"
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

    # ---- 落盘：理解结论 / 对话记录 ----
    def understand(self, text):
        """落盘 需求理解.md：模型理解四要素后的结论。"""
        self._write(UNDERSTAND_FILE, text)
        return self._path(UNDERSTAND_FILE)

    def understanding(self):
        return self._read(UNDERSTAND_FILE)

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

    # ---- 门禁：需求 + 理解 + 确认 ----
    def gate(self):
        """验三件齐全且用户已确认。返回 (是否通过, 说明)。"""
        missing = []
        for logical in (BRIEF_FILE, UNDERSTAND_FILE):
            p = self._path(logical)
            if not os.path.isfile(p) or os.path.getsize(p) < 16:
                missing.append(logical)
        if not self.confirmed():
            missing.append("用户确认（%s confirmed=true）" % CONFIRM_FILE)
        if missing:
            return False, "缺：" + "、".join(missing)
        return True, "需求已理解并经用户确认，放行创作"

    # ---- 系统提示词 + 用户原始需求 ----
    def sys_prompt(self):
        base = self._prompt_override or DEFAULT_SYS_PROMPT
        brief = self.brief()
        if brief:
            base += "\n\n【用户原始需求】\n" + brief
        return base

    # ---- 生成标准链首节点 ----
    def first_node(self, name="理解需求", spec=None, gate_cmd=""):
        """各创作技能立项脚本调用，产出统一格式的链首节点 dict。"""
        node = {
            "id": "intent",
            "name": name,
            "source": "generate",
            "run": "",
            "outputs": [BRIEF_FILE, UNDERSTAND_FILE, CONFIRM_FILE],
            "spec": spec or ["fxai-understand-needs/references/01-对话澄清与确认.md"],
            "sys_prompt": self._prompt_override or DEFAULT_SYS_PROMPT,
            "gate": gate_cmd,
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
    if action == "understand":
        flow.understand(kw.get("text", ""))
        print("[needs] 已落盘 %s" % UNDERSTAND_FILE)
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
