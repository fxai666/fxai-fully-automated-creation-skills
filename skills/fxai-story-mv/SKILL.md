---
name: fxai-story-mv
description: 剧情 MV（叙事 MV）创作管线。一首带人声演唱的歌讲一个完整故事，画面人物全程不张嘴、不对口型、只演剧情，画面应景于每段歌词意境，逐句歌词字幕。当用户说「剧情 MV / 叙事 MV / 故事 MV / 音乐故事片 / 音乐微电影 / 歌曲微电影 / 音乐叙事短片 / 音乐短片 / narrative music video / music short film / 片头曲 / 片尾曲 / 会唱歌但人不用对嘴 / 用歌讲个故事 / 画外音演唱配剧情画面」时使用。注意「音乐剧 / musical theatre / 情景剧 / sitcom」不是本技能：音乐剧要求剧中人自己开口唱，情景剧是固定场景喜剧对白；本技能人物全程不张嘴、歌声为后期画外音，属于叙事 MV。音乐/出图沿用 fxai-mv-pipeline，视频渲染走 fxai-short-drama，后期音画合成走 story_post.py。不做演唱对口型 MV（走 fxai-mv-pipeline）、口播（走 fxai-digital-human-video）、短剧成片（走 fxai-short-drama）、纯生图（走 fxai-comfyui-image-gen）。
agent_created: true
---

# 剧情 MV 创作管线

把「一个故事主题」变成「一首歌讲完整故事、画面演剧情不对口型的 MV 成片」。

**内核（与演唱 MV 的唯一分界）**：音乐照常生成、有人声演唱、有歌词，这首歌就是讲故事的原音频；画面是剧情表演——人物全程不张嘴、不对口型，歌声视为画外音；每段画面应景于该段歌词意境；字幕逐句跟歌词。

规则已固化进程序与 references：判据一律以脚本门禁为准，本文件只做路由与必读索引，不复述程序已实现的规则。程序判定不了、需按手册做判断的部分，由执行器经系统提示词 + spec 递交。

## 🚨 开工前置

1. 读 `fxai-standard/SKILL.md` 服务端模式铁律：ComfyUI 只按地址发 HTTP，探不通走云或提示人启动，不自行拉起。
2. 读项目数据目录经验库；字体白名单见 `fxai-standard` 06 册。
3. 男女主参考图从工作区 `role_pairs` 取（`ref_server`），缺图先向用户要。

## 直接开跑（任务链串行，上一任务过门禁才进下一任务）

```
python scripts/story_init.py --song=<歌名> --theme=<故事主题> --cast=<角色组合key> --brief=<用户原始需求>
python <fxai-standard>/scripts/chain_run.py <项目> next     # 每步查下一个可执行任务（报任务名，不用 T 编号）
# 立项 → 叙事歌词 → 出音乐对齐 → 场景设计 → 逐镜表演 → 人物图 → 场景图 →
# 渲染出片(只出母版) → 环境音效(可选) → 合并音频 → 人工审核 → 烧字幕 → 封面 → 成片 →
# 收尾清理 → 验收交付
```

## 文件清单（确定本次要做什么后，只读对应一册，其余不读）

| 文件 | 什么时候读 |
|---|---|
| `fxai-understand-needs/references/01-对话澄清与确认.md` | 🔴 链首「理解需求」必读：澄清、四要素、能力缺口、确认纪律 |
| `references/01-叙事歌词与故事线.md` | 写叙事歌词、扩故事线 |
| `references/02-故事线转分镜.md` | 故事线拆逐镜脚本、定场景复用 |
| `references/03-剧情表演提示词规范.md` | 🔴 写/改提示词前必读：narrative 六段式 |
| `references/04-生产与门禁.md` | 跑管线、过门禁、返修、渲染提交方式、验收 |
| `references/05-电影叙事镜头语言.md` | 🔴 双人/情感/目光戏：施压-屏住-回应、反应五部曲等 |
| `references/06-后期音画合成链.md` | 🔴 母版之后：环境音效对齐、合并音频、人工审核、烧字幕、封面、成片 |
| `scripts/*.py` | 要跑某节点才看其参数（入口与门禁命令在 任务链.json 的 run/gate 字段，程序即真相） |

## 最小必守（程序判不了、需执行者把关的部分）

1. 🔴 **路线分界**：`制作.json` 必带 `prompt_rules.story_mode=true`；画面人物全程不张嘴、不写唇形/开口/收音，视频工作流不传音频；歌声为画外音。narrative 门禁硬拦对口型写法。
2. 🔴 **场景后置 + 时长**：场景/分镜排在出音乐之后按真实歌词时间轴编排；分镜段数动态可调但合计须等于 `音乐.wav` 时长——归 T4 `story_scene_design.py --check` 校验，其余环节禁越界复验。
3. 🔴 **音画合成（剧情 MV 专属）**：渲染只出母版；后续环境音效→合并音频→人工审核→烧字幕→封面→成片各环节单一职责、门禁出。环境音按场景号绑定、起点由分镜时间轴程序换算（禁手填时间/错位）；配乐删母版原音轨换 `音乐.wav`；人工审核确认才放行。合并音频只在剧情 MV 链存在。细则见 `references/06`。
4. 🔴 **任务链串行**：按 `任务链.json` 逐任务递进，产物齐全且门禁退出码 0 才进下一任务；质检即出图节点门禁，不单设质检环节；状态只由 `chain_run.py` 写。任务名用链上正式名、序号前置的交付验收由程序落盘。

程序已固化的判据（命名/门禁/状态/序号/时长/续接/双人反应链等）一律不在此复述，直接以脚本为准。

## 指针（跨技能事实源）

- 音乐/出图：`fxai-mv-pipeline`（`produce_song.py --stage music|char_image|scene_image`）
- 视频渲染：`fxai-short-drama`（`drama_pipeline.py`）
- 提示词格式/门禁：`fxai-h3-video-prompt`（`h3_format_gate.py`，narrative profile 在此）
- 歌词上游：`fxai-songwriting` → `歌曲.md`；画面感：`fxai-storyboard-previz` 08 册
- 表演供料：`fxai-acting-design`；封面/出图/质检：`fxai-poster`；字体白名单：`fxai-standard` 06 册

## 项目清单

产物目录建好即建档（清单契约见 `fxai-standard` 01 册）：

```bash
P=~/.workbuddy/skills/fxai-standard/scripts/fxai_project.py
python "$P" init  "<项目>" --title <名称> --category mv --skill fxai-story-mv
python "$P" stage "<项目>" --script 2 --image 1 --audio 0 --video 0
```
