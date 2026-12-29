# -*- coding: utf-8 -*-
"""作品类型 → 目标合集的程序化推断器（用户 2026-12-23 立规，当日二次修订）。

规则来源（程序即规则，不凭记忆、不靠文本手册）：
  用户 2026-12-23：「主要还是根据我们文件夹的那个名称去识别我们对应的类型……短剧类的
  就是以剧情的名字作为它的那个分类；实操教学也分为全自动化创作教学，除了工作流的……」。
  第一判据 = 项目所在的顶层分类文件夹名，第二判据 = 项目实际内容（题材/路线归属/教程词），
  两者互相印证；不得一律套「AI原创音乐MV」，也不得把剧情短剧套进「AI创意短片」。

  类型 → 目标合集（与 config/collections.json 的 _type_map / canonical 对齐）：
    - 音乐 MV 类（MV/剧情式MV/音乐 + 明确音乐 MV 证据）      → AI原创音乐MV（照旧）
    - 剧情短剧类（短剧目录，连载剧名系列）                   → 剧名本身（不套品类合集）
    - 带货 / 创意短片（带货视频/创意目录，非连载剧情短剧）    → AI创意短片
    - 工作流教学（工作流教学目录 / ComfyUI 工作流实操）      → ComfyUI工作流教学
    - 全自动化创作教学（软件教学目录 / 全自动化创作体系教学） → 全自动化创作教学

用法：
    python -B work_type.py <project_dir>              # 输出完整推断 JSON（含证据）
    python -B work_type.py <project_dir> --collection # 只输出目标合集名
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

# 类型 → canonical 合集名（与 config/collections.json 的 canonical 对齐）
COLLECTION_BY_TYPE = {
    "music_mv": "AI原创音乐MV",
    "creative_short": "AI创意短片",
    "workflow_tutorial": "ComfyUI工作流教学",
    "automation_tutorial": "全自动化创作教学",
    "drama_series": None,  # 动态：用剧名本身作合集
}

# 已确认过的剧名别名（历史发布单里剧名与目录名不完全一致时对齐用）
KNOWN_DRAMA_SERIES = {
    "小橘子升职记": "小橘子升职记",
    "老板，这波更新值不值": "老板，这波更新值不值",
}

# 顶层分类文件夹 → 默认类型（用户「主要根据文件夹名称识别」）
DIR_TYPE_MAP = {
    "短剧": "drama_series",
    "带货视频": "creative_short",
    "创意": "creative_short",
    "MV": "music_mv",
    "剧情式MV": "music_mv",
    "音乐": "music_mv",
    "工作流教学": "workflow_tutorial",
    "软件教学": "automation_tutorial",
}

FEATURE_FILES = [
    "01_理解需求_02_需求理解.md",
    "01_理解需求_01_需求.md",
    "剧情介绍.md",
    "平台文案.json",
    "需求确认.json",
    "制作.json",
]
PRIMARY_LINE_RE = re.compile(r"^(题材|路线归属|目的|创作方向|归属|类型)\s*[：:]")
MV_NEG_RE = re.compile(r"(非|不是|不属于|不含|不做|排除)\s*(剧情\s*)?(音乐\s*)?MV", re.I)
MV_STRONG_RE = re.compile(r"(原创\s*音乐\s*MV|剧情\s*MV|音乐\s*MV|AI\s*音乐\s*MV|MV\s*成品|音乐\s*短片|演唱|民谣|歌词|单曲|歌曲|配乐\s*MV)", re.I)
MV_WORD_RE = re.compile(r"\bMV\b|音乐MV|MV欣赏", re.I)
AUTO_TUTORIAL_RE = re.compile(r"(全自动化创作|自动化创作体系|技能包部署|AI伴侣全自动|全自动创作|全自动.*教学)", re.I)
WORKFLOW_TUTORIAL_RE = re.compile(r"(ComfyUI|工作流|节点|操作演示|操作教程|单场景|双采流|一镜到底|超分|RelayVSR|工作流教学)", re.I)
TUTORIAL_RE = re.compile(r"(教程|操作演示|工作流教学|教学|复现要点|手把手)", re.I)
EPISODE_RE = re.compile(r"[\s_\-]*(第\s*[0-9一二三四五六七八九十]+\s*[集期]|[Ee]pisode\s*\d+|[Ee]p\s*\d+).*$")


def _read_text(path: Path, max_bytes: int = 300_000) -> str:
    try:
        if path.stat().st_size > max_bytes:
            return ""
        return path.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return ""


def _collect(project_dir: Path) -> dict:
    primary_lines, texts = [], []
    for name in FEATURE_FILES:
        p = project_dir / name
        if not p.exists():
            continue
        t = _read_text(p)
        if t:
            texts.append(t)
            for line in t.splitlines():
                if PRIMARY_LINE_RE.match(line.strip()):
                    primary_lines.append(line.strip())
    content_type, work, collection_override = "", "", ""
    cp = project_dir / "平台文案.json"
    if cp.exists():
        try:
            d = json.loads(_read_text(cp))
            content_type = str(d.get("content_type") or "")
            work = str(d.get("work") or "")
            # 用户现场明确指定的新分类（如「AI创意舞蹈」）优先于自动推断，程序化读取不凭记忆
            collection_override = str(d.get("collection_override") or "").strip()
        except Exception:
            pass
    return {
        "primary": "\n".join(primary_lines),
        "secondary": "\n".join(texts),
        "work": work,
        "folder": project_dir.name,
        "content_type": content_type,
        "collection_override": collection_override,
    }


def _dir_type(project_dir: Path) -> tuple[str, str]:
    """第一判据：从项目路径的顶层分类文件夹名确定类型。"""
    for part in project_dir.parts:
        if part in DIR_TYPE_MAP:
            return DIR_TYPE_MAP[part], "顶层文件夹「%s」" % part
    return "", ""


def _drama_name(project_dir: Path, feat: dict) -> str:
    """剧情短剧的剧名 = 剧名本身（去掉集数/副标题后缀）。"""
    parts = project_dir.parts
    hay = str(project_dir) + " " + feat["work"] + " " + feat["folder"] + " " + feat["primary"]
    for series in KNOWN_DRAMA_SERIES:
        if series in hay:
            return series
    for i, p in enumerate(parts):
        if p == "短剧" and i + 1 < len(parts):
            return EPISODE_RE.sub("", parts[i + 1]).strip(" ，,·-_")
    return EPISODE_RE.sub("", feat["work"] or feat["folder"]).strip(" ，,·-_")


def infer(project_dir: str | Path) -> dict:
    """从项目文件夹推断作品类型与目标合集，返回含证据的结构。"""
    project_dir = Path(project_dir)
    feat = _collect(project_dir)
    primary, secondary = feat["primary"], feat["secondary"]
    name_field = (feat["work"] + " " + feat["folder"]).strip()
    evidence = []

    dir_type, dir_why = _dir_type(project_dir)
    if dir_type:
        evidence.append("文件夹判定：%s → 类型 %s" % (dir_why, dir_type))

    mv_neg = bool(MV_NEG_RE.search(primary) or MV_NEG_RE.search(secondary))
    has_mv = bool(
        MV_STRONG_RE.search(primary) or MV_STRONG_RE.search(name_field)
        or MV_STRONG_RE.search(secondary) or MV_WORD_RE.search(name_field)
    )
    has_auto = bool(AUTO_TUTORIAL_RE.search(primary + "\n" + secondary + "\n" + name_field))
    has_wf = bool(WORKFLOW_TUTORIAL_RE.search(primary + "\n" + secondary + "\n" + name_field))
    has_tut = bool(TUTORIAL_RE.search(primary) or feat["content_type"] == "tutorial")

    # 以文件夹类型为主，实际内容作校正/细分
    if dir_type:
        kind = dir_type
        if kind == "automation_tutorial" and has_wf and not has_auto:
            kind = "workflow_tutorial"
            evidence.append("内容校正：工作流关键词为主 → ComfyUI工作流教学")
        elif kind == "workflow_tutorial" and has_auto and not has_wf:
            kind = "automation_tutorial"
            evidence.append("内容校正：全自动化创作体系关键词为主 → 全自动化创作教学")
        if mv_neg and kind != "music_mv":
            m = MV_NEG_RE.search(primary) or MV_NEG_RE.search(secondary)
            evidence.append("内容佐证：命中「%s」，排除 MV 合集" % m.group(0))
        if kind == "music_mv" and mv_neg:
            kind = "creative_short"
            evidence.append("内容校正：命中 MV 否定 → 改判 AI创意短片")

    # 无顶层分类文件夹命中时，完全按内容推断
    elif feat["content_type"] == "tutorial" or has_tut:
        if has_auto and not has_wf:
            kind = "automation_tutorial"
            evidence.append("内容判定：全自动化创作教学词 → 全自动化创作教学")
        elif has_wf or not has_auto:
            kind = "workflow_tutorial"
            evidence.append("内容判定：教程/工作流词 → ComfyUI工作流教学")
        else:
            kind = "automation_tutorial"
            evidence.append("内容判定：教程词 → 全自动化创作教学")
    elif not mv_neg and has_mv:
        kind = "music_mv"
        evidence.append("内容判定：明确音乐 MV 证据 → AI原创音乐MV")
    else:
        kind = "creative_short"
        evidence.append("内容判定：创作类成品且无明确音乐 MV 证据 → AI创意短片（默认保守）")

    collection = COLLECTION_BY_TYPE[kind]
    drama = ""
    if kind == "drama_series":
        drama = _drama_name(project_dir, feat)
        collection = drama
        evidence.append("短剧按剧名归类：目标合集 =「%s」" % drama)
    if feat["collection_override"]:
        collection = feat["collection_override"]
        evidence.append("用户现场指定合集覆盖自动推断：目标合集 =「%s」" % collection)

    return {
        "project": str(project_dir),
        "work": feat["work"] or feat["folder"],
        "content_type": feat["content_type"] or "creative",
        "work_type": kind,
        "collection_key": kind,
        "collection_name": collection,
        "drama_name": drama,
        "evidence": evidence,
        "primary_lines": [l for l in primary.splitlines() if l],
    }


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    only_collection = "--collection" in sys.argv
    if not args:
        print("usage: work_type.py <project_dir> [--collection]", file=sys.stderr)
        return 2
    res = infer(args[0])
    if only_collection:
        print(res["collection_name"] or "")
    else:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
