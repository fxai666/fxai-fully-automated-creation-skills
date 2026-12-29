---
name: fxai-singing-mv
description: 演唱式 MV（对口型演唱 MV）创作管线。当用户说「做首歌出个 MV / 生成音乐并配视频 / MiniMax 数字人 MV / 演唱 MV / 对口型 MV / 单场景·多场景·多参考 MV / 音乐短视频」时使用。覆盖：音乐生成（Yue2 独唱 / MiniMax Music 3 对唱 / ACE 独唱与男女对唱）→ 逐字对齐 → 千问2.1 人物与场景图 → H3 演唱提示词 → MiniMax 三种模式对口型 MV → 烧字幕 / 封面 / 成片。任务链 13 节点串行、每节点独立入口与门禁。不做：剧情/叙事 MV（→fxai-story-mv）、口播（→fxai-digital-human-video）、短剧（→fxai-short-drama）、纯生图（→fxai-comfyui-image-gen）、只生歌（→fxai-yue2）。
agent_created: true
---

# 演唱式 MV 创作管线（任务链）

把「一段音乐需求」变成「带数字人对口型演唱的 MV 成片」。**内核**：画面人物张嘴对口型唱歌、音乐原声驱动唇形——这是与剧情式 MV（人物全程不张嘴、歌声作画外音）的唯一分界。

规则已固化进程序：自有规范正文内置程序、经加载器输出（无 md 手册），判据一律以门禁为准，本文件只做路由与必读索引，不复述程序已实现的规则。

## 本技能文件清单

| 文件 | 什么时候读 |
|---|---|
| `scripts/singing_init.py` | 立项：生成 13 节点任务链与全局配置快照 |
| `scripts/load_singing_spec.py` | 按环节加载程序内置规范（带指纹/stamp） |
| `scripts/singing_core.py` | 各节点函数真相源（音乐/出图/渲染 import 复用） |
| `scripts/task_entry.py` | 任务名封装入口与门禁路由 |
| `references/` | 仅存档，不作执行依据 |

只读对应的那一册，其余一律不读。

## 🔴 执行真相源：任务链程序，不是本手册

**本手册不是执行入口，只是路牌。** 从头创作的正确顺序：立项程序生成任务链 → 每步先跑 `chain_run.py <项目> next`，程序吐出本步规范(spec)、职责(run)、门禁(gate) → 按 spec 指向读规范（需要才读）→ 执行 → `chain_run.py run` 由程序写状态与交付验收。**禁止手工建目录、手工起名落盘**（`chain_stray.py` 一票否决裸落盘）。 <!-- std:allow -->

## 直接开跑（13 节点串行，上一节点过门禁才进下一节点）

```
python scripts/singing_init.py --song=<歌名> --theme=<主题> --brief=<用户原始需求> \
       [--cast=<角色组合key> | --avatars] [--orientation=landscape|portrait]
python <fxai-standard>/scripts/chain_run.py <项目> next     # 每步吐出 spec/run/gate
python <fxai-standard>/scripts/chain_run.py <项目> run      # 执行本步，程序写状态+交付验收
python <fxai-standard>/scripts/chain_run.py <项目> status   # 看各节点真实状态
python <fxai-standard>/scripts/chain_audit.py <项目>        # 整链验收打分（≥90 合格）
python <fxai-standard>/scripts/chain_stray.py <项目>        # 越权落盘检测
python scripts/task_entry.py --check                        # 任务名封装体检
# 理解需求 → 立项 → 写词定曲风 → 出音乐与逐字对齐 → 人物图 → 场景图 →
# 演唱提示词转换 → 渲染出片 → 烧字幕 → 生成封面 → 成片 → 收尾清理 → 验收交付
```

**13 节点、每节点单一职责 + 具名角色 + 门禁 + 任务名黑盒封装**。任务链 `run`/`gate` 只写任务名，工具路径关在 `scripts/task_entry.py` 内（出图节点门禁直接指向质检脚本，属规范特例）。

## 🚨 开工前置（立项前）

1. 项目用 `singing_init.py` 生成，不手工 `mkdir`；角色组合 key 从全局配置 `role_pairs` 取（`--cast`），头像重生走 `--avatars`。选角与画幅真相源是立项落盘的 `全局配置快照.json`，已登记角色不问用户。
2. 服务端模式铁律：`fxai-standard/SKILL.md` 服务端模式条——ComfyUI 只按地址发 HTTP，探不通走云或提示人启动，不自行拉起。
3. 字体白名单见 `fxai-standard` 06 册；经验库按项目数据目录读。

## 规范（程序内置，按需加载，无 md 手册）

🔴 **14 册规范全文内置于 `scripts/singing_spec_data.py` + `fxai-workflow/comfy_client.py`（程序唯一真相源），全部判据由程序执行，不靠文档约束。** 由 `scripts/load_singing_spec.py` 聚合输出，带指纹与加载凭据（stamp）；14 册（ACE）规范全文只由程序输出，口径唯一。

```bash
python scripts/load_singing_spec.py --list          # 列全部规范键(01-12)+指纹
python scripts/load_singing_spec.py 01 10           # 输出规范全文（01 提交节点 / 10 提示词规范）
python scripts/load_singing_spec.py --stamp 10 <项目>       # 写加载凭据
python scripts/load_singing_spec.py --check-stamp 10 <项目> # 验加载凭据
```

| 键 | 内容 | 何时加载 |
|---|---|---|
| 01 | 提交与节点 | 渲染提交、排查节点 |
| 02 | 三种模式 | 定 single/multi/multiref（默认 multiref） |
| 03 | 分段与字幕 | 时长、人声判定、歌词对齐、烧录 |
| 04 | 配置与归档 | 配环境、目录结构、加新歌 |
| 05 | 生产标准 | 场景数、创作时序、逐段提示词、分辨率实测 |
| 06 | 安装与分发 | 打包分发（日常不读） |
| 07 | 双人对唱 | 对唱模板、`- sing:`、谁在唱 |
| 08 | 音乐生成-Yue2 | 独唱默认 |
| 09 | 音乐生成-MiniMaxMusic3 | 独唱与可控对唱 |
| 10 | 提示词写作规范 | 🔴 写/改提示词前必读：六段式 + 原音频对口型铁律 |
| 11 | 多语种双语显示规范 | 多语种歌必读 |
| 12 | 间奏段写法实例 | 前奏/间奏/尾奏、段内先后起唱 |
| 13 | 音乐生成前交接规范 | 立项定稿、写词定稿、出音乐之前 |
| 14 | 音乐生成-ACE | `music_model=ace` 出歌时必读：两段式 plan+abc、4096 预算、时长上限、独唱/男女对唱写法 |

## 复用边界（不重复造轮子）

| 节点 | 复用谁 | 本技能职责 |
|---|---|---|
| 理解需求 | `fxai-understand-needs` NeedsFlow | 链首节点，通用 |
| 出音乐与逐字对齐 | `gen_music.py` + `fxai-audio-align/audio_align.py` | 独立入口 |
| 人物图 | `fxai-fourview-gen/gen_role.py` | 生成/复用二选一，门禁 `story_char_qc.py` |
| 场景图 | `fxai-scene-gen/gen_scene.py` | 生成/复用二选一，门禁 `scene_audit.py` |
| 演唱提示词转换 | `scripts/singing_node.py` → import `singing_core.py` | 复用 `build_segment_prompt`/`audit_ref2va_prompts` 等原子函数 |
| 渲染出片 | 同上 → `singing_core.run_pipeline` / `fxai-audio-video/gen_video` | H3 对口型渲染 |
| 烧字幕/封面/成片 | `scripts/singing_node.py` → `lyrics_align.burn_subtitle`（经 `subtitle_adapter.render_subtitle`）/ `fxai-poster` | 复用现成能力；`制作.json.huazi` 传模板/色系，色系取 `fxai-common/subtitle_style_set.py`，缺省仍走 ASS |
| 收尾清理/验收 | `fxai-project-clean` / `fxai-standard/check_project_clean.py` | 全管线通用 |

🔴 **`produce_song.py` 已归档**（`_archive_produce_song.py.bak`，老 M 管线一站式执行文件）。其原子函数已迁至 `singing_core.py` 作函数库，任务链各节点 import 复用、不以它为主入口。历史项目（`一生相约`/`机器人的小日子`/`江湖谣`/`让我欢喜让我忧`）的任务链仍指向旧路径，如需重跑手动改指向 `singing_core.py`。

## 🔴 最小必守（程序判不了、需执行者把关的部分）

1. **路线分界**：`制作.json.prompt_rules.story_mode=false`（对口型演唱，非剧情）；画面人物张嘴对口型。提示词写原音频驱动对口型（第一帧开口、按真实 `vocal_windows`、无台词不写 `<d>`、唇形只挂唯一歌手），见规范键 10。
2. **分辨率只认实测**：`成片_{W}x{H}` / `母版_{W}x{H}` / 封面尺寸 / 字幕画布的 W、H 必须来自 `fxai-common/video_meta.probe_video_size` 的 ffprobe 实测，配置值仅作方向提示（`singing_core` 已程序写死）。交付尺寸默认原样不动，封面迁就成片。
3. **Music3 对唱门禁**：提交生成前跑 `music3_duet_gate.py <歌词单.md>`，退出码 1 即整改。写 caption 前查 `fxai-music-style-dict` 官方卡片。
4. **字幕是场景设计前置**：`人声.wav`→静音切片→逐字校准→弱区重识别→`subtitle_gate` 三道核定→才允许写分镜/生图。详见规范键 03。
5. **任务链串行**：按 `任务链.json` 逐节点递进，产物齐全且门禁退出码 0 才进下一节点；状态只由 `chain_run.py` 写；质检并入出图节点门禁，不单设节点。
6. **ACE 独立调用规范**：`music_model=ace` 出歌前必跑 `music_duration.py --apply` 定 `music_duration`（与 M3 同一套 BPM+歌词字数算法，上限 600s）；Caption+Lyric 不超 4096 字符、8.seconds 必接 7[1] 由 `MUSIC_MODEL_SPEC["ace"]` / `validate_music_calling` / `_check_ace_wiring` 硬拦。支持独唱与男女对唱：对唱判据唯一真相源 `ACE_DUET_RULES` / `audit_ace_duet()`，提交前跑 `ace_duet_gate.py`（与 M3 相反，ACE 允许且推荐在歌词段落标签修饰里写 Male/Female/Duet 声部），详见规范键 14。

## 指针（跨技能事实源）

- 音乐/出图/渲染函数库：`singing_core.py`（本技能）
- 逐字对齐：`fxai-audio-align`；提示词格式门禁：`fxai-h3-video-prompt`（`h3_format_gate`，sing profile）
- 视频渲染：`fxai-audio-video`（`gen_video`，kind=sing）
- 封面/出图质检：`fxai-poster`、`fxai-scene-gen`、`fxai-fourview-gen`
- 字体白名单、目录纪律、任务链范式：`fxai-standard` 06 / 01 / 14 / 15 册

## 项目清单（页面按它显示进度）

产物目录建好即建档、每完成一段更新（清单契约见 `fxai-standard` 01 册）：

```bash
P=~/.workbuddy/skills/fxai-standard/scripts/fxai_project.py
python "$P" init  "<项目>" --title <名称> --category mv --skill fxai-singing-mv
python "$P" stage "<项目>" --script 2 --image 1 --audio 1 --video 1
```
