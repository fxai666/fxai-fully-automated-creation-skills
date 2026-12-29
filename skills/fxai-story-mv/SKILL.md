---
name: fxai-story-mv
description: 剧情 MV（叙事 MV）创作管线。一首带人声演唱的歌讲一个完整故事，画面用人物动作、运镜、场景演绎剧情，画面应景于每段歌词意境，逐句歌词字幕。当用户说「剧情 MV / 叙事 MV / 故事 MV / 音乐故事片 / 音乐微电影 / 歌曲微电影 / 音乐叙事短片 / 音乐短片 / narrative music video / music short film / 片头曲 / 片尾曲 / 用歌讲个故事 / 歌声配剧情画面」时使用。注意「音乐剧 / musical theatre / 情景剧 / sitcom」不是本技能：音乐剧要求剧中人自己开口唱，情景剧是固定场景喜剧对白；本技能画面演剧情、音乐为后期混入，属于叙事 MV。音乐/出图沿用 fxai-singing-mv，视频渲染走 fxai-short-drama，后期音画合成走 story_post.py。不做演唱对口型 MV（走 fxai-singing-mv）、口播（走 fxai-digital-human-video）、短剧成片（走 fxai-short-drama）、纯生图（走 fxai-comfyui-image-gen）。
agent_created: true
---

# 剧情 MV 创作管线

把「一个故事主题」变成「一首歌讲完整故事、画面演剧情的 MV 成片」。有人声演唱，歌词叙事、逐句歌词字幕；画面用人物动作、运镜、场景演绎剧情。提示词与场景设计只描述要拍的人物动作、运镜、场景画面。

不是音乐剧、情景剧、演唱对口型 MV、口播、短剧成片或纯生图。

## 铁律

- 成片时长由最终生成的音乐音频决定，是程序工序，不向用户提问、不与用户核对。出音乐环节按选定模型与歌词生成音频 → 逐字对齐产出真实歌词时间轴 → 场景设计按歌词意境场景组的真实音频窗口切镜并对齐引擎帧网格 → 全片帧数配平到音频、偏差由门禁兜底。此规则对全部音乐与 MV 通用（含演唱式与剧情式）。
- 完整流程由任务链程序固化，逐步推进、门禁验收；创作全程不因规格细节中断询问用户。
- 一个环节只做该环节职责，产物原样交下一环；规范从程序内置读取，不在文档里另写一套。

## 入口

```bash
python scripts/story_init.py --song=<歌名> --theme=<故事主题> --cast=<角色组合key> --brief=<用户原始需求>
python <fxai-standard>/scripts/chain_run.py <项目> next
python <fxai-standard>/scripts/chain_run.py <项目> run
```

每步的规范、职责、门禁由任务链程序给出；规则只在程序内置规范里读取，本文件不写规则。

## 本技能文件清单

| 文件 | 什么时候读 |
|---|---|
| `scripts/story_init.py` | 立项：生成任务链、制作.json（含 timeline 契约默认态）、全局配置快照 |
| `scripts/load_story_spec.py` | 按环节加载程序内置规范（带指纹/stamp） |
| `scripts/story_spec_data.py` | 自有规范正文真相源（00–09 册，含总纲人物时间线、生产时间线出图规则） |
| `scripts/task_entry.py` | 任务名封装入口与门禁路由 |
| `scripts/story_blueprint_gate.py` | 总纲规划门禁：按 timeline 契约校验人物时间线表 |
| `scripts/story_char_qc.py` | 人物图门禁：按 timeline 契约校验阶段数＝角色数＝图数 |

只读对应的那一册，其余一律不读。

## 清单建档

产物目录建好即建档、每完成一段更新（清单契约见 `fxai-standard` 01 册）：

```bash
P=~/.workbuddy/skills/fxai-standard/scripts/fxai_project.py
python "$P" init  "<项目>" --title <名称> --category storymv --skill fxai-story-mv
```

## 指针

- 音乐与出图：`fxai-singing-mv`
- 视频渲染：`fxai-short-drama`
- 提示词格式与门禁：`fxai-h3-video-prompt`
- 歌词上游：`fxai-songwriting`
- 表演供料：`fxai-acting-design`
- 封面与出图质检：`fxai-poster`
- 字幕统一入口与公共色系集：`fxai-lyric-subtitle/scripts/subtitle_adapter.py`、`fxai-common/subtitle_style_set.py`（`story_post._render_hero_overlay()` 只按 `制作.json.huazi` 传模板/色系/字号，缺省仍走点睛）
- 任务链与规范加载：`fxai-standard`
