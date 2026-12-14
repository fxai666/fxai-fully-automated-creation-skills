---
name: fxai-understand-needs
description: 从头创作的第一步「理解需求」，一切从零生成的创作共用。当用户要写歌/做MV/剧情MV/短剧/小说/公众号文章/口播/广告，任何「从头开始生成」的场景时，创作前先走本技能：接收原始需求、对话澄清、理解意图/目标/注意事项、盘点能力缺口，用户确认后才放行创作。提供通用类 NeedsFlow 供各管线任务链首步复用。不做具体创作、不做渲染、不发布。
---

# 理解需求（fxai-understand-needs）

所有从头生成的创作，开场第一步都是理解需求：接收 → 对话澄清 → 完整理解 → 用户确认 → 才放行创作。

## 何时用

- 任何「从头开始生成」的创作场景：MV / 剧情 MV / 短剧 / 小说 / 公众号文章 / 口播 / 广告 / 写歌；
- 各创作技能的任务链首步「理解需求/理解意图」的 run / gate / 系统提示词由程序经本技能调用；
- 用户给出的想法含糊、目标不清、需要先讨论再做时。

## 文件清单

只读对应的那一册，其余一律不读。

| 文件 | 什么时候读 |
|---|---|
| `SKILL.md` | 触发本技能时，先读入口与铁律 |
| `scripts/needs.py` | 接入任务链首步、改落盘/门禁/确认判据时 |
| `references/01-对话澄清与确认.md` | 需求含糊、需对话澄清或判断能否确认时 |

## 单一职责

只做创作前的理解需求：落盘原始需求 → 对话澄清 → 落盘理解结论 → 用户确认 → 门禁放行。
不写歌词正文、不做场景/分镜、不出图、不渲染、不发布。这些归各自创作技能。

## 入口

```
python scripts/needs.py <项目> write   --brief <原始需求> [--theme <主题>] [--chars <角色,...>]
python scripts/needs.py <项目> dialog  --text <一轮澄清对话>
python scripts/needs.py <项目> understand --text <理解四要素结论>
python scripts/needs.py <项目> confirm [--note <确认说明>]
python scripts/needs.py <项目> gate        # 需求/理解/确认齐全且已确认，退出 0
python scripts/needs.py <项目> prompt      # 系统提示词 + 用户原始需求
```

作为类复用（各管线立项脚本）：`from needs import NeedsFlow`，用 `write / dialog / understand / confirm / gate / sys_prompt / first_node`。
标准链首节点由 `NeedsFlow.first_node()` 生成，产物 `需求.md`/`需求理解.md`/`需求确认.json`，gate 走 `needs.py <项目> gate`。

## 铁律

- 程序即规则：落盘、对话轮次、确认标记、门禁、系统提示词、链首节点的判据都在 `scripts/needs.py`，本技能不复述；
- 对话澄清与"能否确认"的程序判定不了部分见 references/01，由执行者按手册判断；
- 用户未确认时 `gate` 返回 1，创作环节的门禁拦住，链路停在首步；
- 原始需求原样落盘，主题/角色仅作结构化补充，冲突时以原始需求为准；
- `.workbuddy/` 记忆空间与各管线产物不在本技能写入范围。

## 验收

`gate` 返回 0（需求、理解结论齐全且用户已确认）后，任务链首步才写 done 并进入立项及后续创作。
