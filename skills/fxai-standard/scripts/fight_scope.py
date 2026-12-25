# -*- coding: utf-8 -*-
"""打斗镜判定（fxai 公共真源 · 设计阶段条件供料用）。

作用：任务链在「设计阶段」判断当前项目是否含打斗镜——含才加载"打斗专用供料层"，
不含则跳过，避免把打斗规则无条件喂给文戏/日常题材项目。

边界：
- 本文件只服务「设计阶段的条件供料加载」。
- 门禁阶段由 causal_chain_gate.audit_combat_parallel 按 is_fight/交战词逐镜判定。
- 审片阶段由 fxai-fight-storyboard-doctor 独立技能承担（打斗专属技能，按需调用）。
  三阶段共用同一套打斗判定词表口径（本文件为词表真源）。

词表合并自短剧 drama_pipeline 的招式级判定与 causal_chain_gate 的交战判定，
纯标准库、不联网、不写盘、无第三方依赖。

用法：
  python fight_scope.py <项目目录>       # 输出 {\"fight\": bool, \"hits\": [...]} 与 FIGHT/NO_FIGHT
  python fight_scope.py --text \"文本\"     # 判定一段文本
退出码：0=含打斗（或查询成功）；1=不含打斗；2=用法错误。
"""
from __future__ import print_function
import json
import os
import re
import sys

# 招式/兵器/身体对抗级强信号（与 drama_pipeline._FIGHT_RE 对齐）
FIGHT_RE = re.compile(
    r"交手|对招|过招|拆招|接招|出招|一招|招式|连击|格挡|架住|架刀|硬接|硬挡|"
    r"劈砍|劈下|劈落|横斩|直刺|刺出|挑开|撩开|横扫|上架|卸力|沉肩|沉腰|"
    r"弓步|马步|虚步|腾挪|闪身|侧闪|后撤步|翻滚|翻身|旋身|"
    r"擒拿|锁住|绞住|绊倒|投技|压制|逼退|抢攻|反击|反手|"
    r"兵刃|兵器|剑锋|剑尖|刀锋|刀光|剑光|枪尖|棍梢|长枪|朴刀|长剑|短刀|"
    r"巨斧|战斧|长戟|铁鞭|钢鞭|铁锏|盾牌|匕首|飞钩|铁叉|"
    r"拳风|掌风|重拳|飞踢|侧踢|回旋踢|肘击|膝撞|近身缠斗|缠斗|肉搏|厮打|"
    r"围攻|合围|包抄|群起|群殴|抢中线|"
    r"交锋|对冲|相向|搏斗|对打|近身|"
    r"杀招|绝招|必杀|终结一击|致命一击|最后一击")
FINISH_RE = re.compile(r"终结|绝招|杀招|必杀|致命一击|最后一击|一击定胜负|一击制敌|收招")

# 只扫「创作文本」产物（按文件名关键字），避免把规范/验收文本算进来
_SCAN_HINTS = ("需求", "分镜", "提示词", "故事线")
_EXCLUDE_DIRS = {".workbuddy", "__pycache__", "node_modules"}
_EXCLUDE_NAME_HINTS = ("交付验收", "验收表", "清单")


def _candidate_files(project):
    out = []
    for root, dirs, files in os.walk(project):
        dirs[:] = [d for d in dirs if d not in _EXCLUDE_DIRS]
        for fn in files:
            if not fn.lower().endswith((".md", ".json")):
                continue
            if any(h in fn for h in _EXCLUDE_NAME_HINTS):
                continue
            if any(h in fn for h in _SCAN_HINTS):
                out.append(os.path.join(root, fn))
    return out


def detect_text(text):
    """判定一段文本，返回 (是否含打斗, 命中词列表)。"""
    hits = set()
    hits.update(m.group(0) for m in FIGHT_RE.finditer(text or ""))
    hits.update(m.group(0) for m in FINISH_RE.finditer(text or ""))
    return bool(hits), sorted(hits)


def detect(project):
    """扫描项目创作文本，返回 (是否含打斗镜, 命中词列表)。"""
    hits = set()
    for path in _candidate_files(project):
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                text = f.read()
        except OSError:
            continue
        _yes, words = detect_text(text)
        hits.update(words)
    return bool(hits), sorted(hits)


def main():
    a = sys.argv[1:]
    if a and a[0] == "--text":
        if len(a) < 2:
            print("用法：python fight_scope.py --text \"文本\"", file=sys.stderr)
            return 2
        yes, hits = detect_text(a[1])
    else:
        if len(a) < 1:
            print("用法：python fight_scope.py <项目目录> | --text \"文本\"", file=sys.stderr)
            return 2
        project = a[0]
        if not os.path.isdir(project):
            print("项目目录不存在：%s" % project, file=sys.stderr)
            return 2
        yes, hits = detect(project)
    print(json.dumps({"fight": yes, "hits": hits[:30], "hit_count": len(hits)},
                     ensure_ascii=False))
    print("FIGHT" if yes else "NO_FIGHT")
    return 0 if yes else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        raise SystemExit(main())
    except BrokenPipeError:
        import os as _os
        try:
            _os.dup2(_os.open(_os.devnull, _os.O_WRONLY), 1)
        except OSError:
            pass
        raise SystemExit(0)
