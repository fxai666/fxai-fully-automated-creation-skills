---
name: fxai-short-drama
description: 短剧自动化生成管线。当用户说「做一集短剧/自动生成短剧/出新一集/批量生成多镜头短剧」时使用。流程：需求理解→剧本→分镜→角色四视图+场景图→H3 六段式对白提示词→Ref2VA 批量生成→合并→母版目检。表演/打斗/舞蹈/预演向 fxai-acting-design / fxai-combat-design / fxai-dance-design / fxai-storyboard-previz 取料；后期 fxai-video-postprocess，发布 fxai-browser-publish。
---

# 短剧自动化管线（fxai-short-drama）

一集短剧一条任务链：**从任务链程序开始，逐环节递进**。环节的规范全文、门禁、交付验收都由链上 `spec` / `gate` 字段当场下发与把关；规则在环节里读，本文件只指路。

## 本技能文件清单（先读这里，再决定读哪册）

| 文件 | 什么时候读 |
|---|---|
| `drama_init.py` / `chain_run.py` | 建链、取下一环节、逐节点跑与查状态时 |
| `specs/spec_NN.py` | 某环节需改其规范或门禁判据时 |
| `load_film_spec.py` / `load_drama_spec.py` | 需核对跨剧通用规范（16/17/19 册）或本剧规范加载器时 |
| `scene_figure_gate.py` / `causal_chain_gate.py` / `narrative_gate.py` | 验场景图无人物、因果链、叙事连贯性时 |
| `load_shot_logic_spec.py` / `shot_logic_gate.py` | 验镜头合理性/连戏（轴线、方向、建立镜头、30°跳切、光位）时；改判据只改 `shot_logic_spec_data.py` |
| `gen_subtitle_aligned.py` / `export_shot_prompts.py` | 词级字幕对齐、导出六段式提示词时 |

**确定本次要做什么之后，只读对应的那一册，其余一律不读**；规范由链上 `spec` 当场全文下发，不自己翻全套。

## 从这里开始（任务链程序）

```bash
python drama_init.py <新集目录> --ep <集号> [--name <集名>] --brief=<用户原始需求>  # 建链：落盘 需求.md + 建骨架 + 任务链.json
python <fxai-standard>/scripts/chain_run.py <集目录> next                          # 取下一环节：递该环节规范全文 + 需求.md
python <fxai-standard>/scripts/chain_run.py <集目录> status                        # 看各环节状态
python <fxai-standard>/scripts/chain_run.py <集目录> run [task_id]                 # 执行一个环节（默认 next）
```

链文件 `任务链.json` 是唯一状态源，`chain_run.py` 是唯一状态写入者；重跑、回退、手工改产物后重验分别走 `run` / `reset` / `invalidate`。环节执行走 `task_entry.py <任务名> run|gate`，过门禁自动落交付清单（`drama_manifest.py`）。

## 环节清单（按链序，前一环节门禁过才进下一环节）

理解需求→立项→剧本分镜→角色图(生成/复用，含质检)→场景图(生成/复用，含质检)→对白提示词→逐镜渲染与合并→字幕封面→收尾清理→验收交付

规范由任务链环节自己加载，不靠本手册指路：建链时每个环节的 `spec` 挂好规范路牌，`chain_run` 在开工时程序直读全文、落加载凭据、门禁验真。执行者拿到 `next` 吐出的规范全文照做即可，不自己翻手册、不自己判断读哪册。

- 本技能规范：`specs/spec_NN.py`（01 提示词／02 门禁／03 字幕／04 时长／05 档案／06 交付／07 任务链）。
- 公共库跨剧通用规范：`load_film_spec.py`——16 镜头设计语言、17 电影表演语言、19 空间与形体逻辑（朝向/距离/接触点/支撑状态/伤痕跨镜/续接）。其中 19 已挂到剧本分镜、场景图、对白提示词三环节的 spec，程序直读回传。

后期字幕封面走 `fxai-video-postprocess`，发布走 `fxai-browser-publish`。

## 项目清单（页面按它显示进度）

目录建好即建档、每段更新；结构见 fxai-standard 01 册。

```bash
P=~/.workbuddy/skills/fxai-standard/scripts/fxai_project.py
python "$P" init    "<项目>" --title <名称> --category drama --skill fxai-short-drama
python "$P" episode "<项目>" --no 1 --name <集名> --dir "1、<目录名>" --script 2 --image 0 --audio 0 --video 0
```
