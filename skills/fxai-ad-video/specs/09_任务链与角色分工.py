# -*- coding: utf-8 -*-
"""广告规范·任务链与角色分工 —— 本文件只维护这一份数据（单一职责，逐字固化，禁手改）。

由 load_ad_spec.py 动态发现并聚合；改这份数据只改本文件。
"""
KEY = '09'
LABEL = '任务链与角色分工'
TEXT = """# 09 · 广告任务链与角色分工

> **何时读**：理解广告链为什么这样拆、每环节谁负责、工具封装在哪、怎么跑。这是对 14/15 册通用规范在广告产线的落地登记，不复述通用范式。

## 一、广告任务链（程序是唯一执行入口）

广告片是一条程序化任务链，与剧情 MV / 短剧 / 口播同构。执行真相源是任务链程序，不是本技能手册：

```
python scripts/ad_init.py --project=<项目> --brief=<需求> ...   # 立项：生成任务链.json 等锚点
python <fxai-standard>/scripts/chain_run.py <项目> next          # 每步吐出 spec/run/gate
python <fxai-standard>/scripts/chain_run.py <项目> run           # 执行本步，程序写状态+交付验收
python <fxai-standard>/scripts/chain_run.py <项目> status        # 看各环节真实状态
python <fxai-standard>/scripts/chain_audit.py <项目>             # 整链验收打分（≥90 合格）
```

15 个环节（前序过门禁才进下一序）。设计三段「场景设计 → 分镜设计 → H3提示词转换」与短剧 / 剧情 MV 同构，两种叙事模式共用：

| # | 任务名称 | id | 单一职责 | 来源 |
|---|---|---|---|---|
| 1 | 理解需求 | intent | 澄清意图、落 需求理解.md、用户确认 | generate |
| 2 | 立项 | init | 定片型/时长/卖点/渠道/叙事模式，填广告立项单 | generate |
| 3 | 广告策划 | planning | 三档主张/唯一动机/阻力/钩子/框架/证据链/专属性 | generate |
| 4 | 口播脚本 | script | 一句一行写口播稿，按档位控字数 | generate |
| 5 | 场景设计 | scene_design | 场景清单/场景内故事线/视觉基调/场景图提示词 | generate |
| 6 | 分镜设计 | storyboard | 逐镜切分：卖点/台词或旁白归属/动作/参考图，画面零文字 | generate |
| 7 | H3提示词转换 | h3_prompt | 逐镜 H3 六段式镜头提示词（喂模型真值），单方向动作 | generate |
| 8 | 素材生成 | material | 场景图/参考图/既有素材到位 | mixed |
| 9 | 配音节拍 | voice | 多段配音+时间码对齐（按叙事模式分流） | generate |
| 10 | 画面混排 | visual | 时间线填槽/拼接成无声画面片（按叙事模式分流） | generate |
| 11 | 后期包装 | package | 标题卡/贴片/片尾卡/字幕/封面 | generate |
| 12 | 成片组装 | assemble | 混音+片尾卡+拼装成片，交付编码（按叙事模式分流） | generate |
| 13 | 广告视觉设计 | ad_visual | 群像合影主视觉与渠道封面，过三道出图质检门 | generate |
| 14 | 收尾清理 | cleanup | 删白名单外过程文件 | generate |
| 15 | 验收交付 | deliver | 出交付清单，验全套交付规范 | generate |

## 二、环节 → 角色映射（角色能力独立实现）

每个环节配一个 AI 军团具名角色，单一职责、互不兼任。角色能力数据在 `fxai-ai-legion/data/roles/<角色名>.json`，用 `python role_audit.py --describe --role <角色名>` 取完整规范。

| 环节 | 具名角色 | 角色数据 | 门禁脚本（程序判据） |
|---|---|---|---|
| 理解需求 | 广告需求分析师 | `data/roles/广告需求分析师.json` | `fxai-understand-needs/scripts/needs.py gate` |
| 立项 | 制片人 | `data/roles/制片人.json` | `chain_gate.py files` |
| 广告策划 | 广告策略总监 | `data/roles/广告策略总监.json` | `scripts/ad_planning_gate.py` |
| 口播脚本 | 广告文案 | `data/roles/广告文案.json` | `scripts/ad_script_gate.py` |
| 场景设计 | 摄影指导 | `data/roles/摄影指导.json` | `scripts/ad_design_gate.py`（公用签名·场景参数） |
| 分镜设计 | 分镜师 | `data/roles/分镜师.json` | `scripts/ad_design_gate.py`（公用签名·分镜参数） |
| H3提示词转换 | 提示词审核官 | `data/roles/提示词审核官.json` | `fxai-h3-video-prompt/scripts/h3_pipeline_node.py --gate`（规范加载 + 确定性门禁 + 模型复核） |
| 素材生成 | 美术指导 | `data/roles/美术指导.json` | `scripts/ad_material_gate.py` |
| 配音节拍 | 录音师 | `data/roles/录音师.json` | `chain_gate.py files` |
| 画面混排 | 剪辑师 | `data/roles/剪辑师.json` | `chain_gate.py files` |
| 后期包装 | 视觉设计师 | `data/roles/视觉设计师.json` | `chain_gate.py files` |
| 成片组装 | 剪辑师 | `data/roles/剪辑师.json` | `chain_gate.py video` + `aigc_mark.py` + `video_bitrate.py` |
| 收尾清理 | 制片人 | `data/roles/制片人.json` | `clean_project.py --verify` |
| 验收交付 | 交付质检官 | `data/roles/交付质检官.json` | `check_project_clean.py --strict` |

角色数据里的「专业能力 / 职责边界 / 审片清单」是人读的能力规范；「规则」留空的角色，实际判据在对应门禁脚本里（程序判据不写进 MD、也不塞进角色 JSON 的规则表，遵守单一职责——角色数据管能力画像，门禁脚本管验收）。

## 三、任务名黑盒封装（链条只见签名，工具关在内部）

任务链的 `run` / `gate` 一律写 `task_entry.py <任务名> run|gate`，不写工具脚本路径。任务名到工具的映射封装在 `scripts/task_entry.py` 的 `TASKS` 表内：

- **一任务一签名**：每个任务名一条 run + 一条 gate；调整某环节用哪个工具，只改 TASKS 对应条目，链条配置不动。
- **内涵多步骤的环节**：如「配音节拍」内含配音生成 + 时间码对齐、「成片组装」内含混音 + 片尾卡 + 拼装 —— 这些工具关在该任务名的 run 内部，链条只见任务名这个独立签名，不见内部工具。
- **二选一输入节点**：`source=mixed` 的「素材生成」run 必须保留生成入口，指定复用 vs 生成的判定在生成脚本内部读 `制作.json.scene_sources` 完成。`task_entry.py --check` 体检这一项。

## 三之二、叙事模式整链分流（解说式 / 剧情式）

立项单定死 `narrative_mode`（同时写进 `制作.json` 与 `任务链.json` 顶层），设计三段两模式共用骨架、内容侧重由模式字段驱动，生成段按模式整链分流，与 MV 的「提供声音型 / 剧情式」同构，判据见 04 册：

- **设计三段共用**：场景设计 → 分镜设计 → H3提示词转换两模式都做，都演绎剧情；差别在H3提示词转换里剧情式写 `<d>` 镜内台词、解说式不写台词（声音外置）。
- **生成段分流**：

| 模式 | 设计三段内容侧重 | 配音节拍 | 画面混排 | 成片组装 |
|---|---|---|---|---|
| 解说式 | 场景内故事线 + 镜头动作，不写 `<d>` 台词 | TTS 逐句出 wav + 时间码 | 静图运镜 / 时间线填槽成无声片 | 无声片叠画外旁白 + BGM |
| 剧情式 | 角色对话演绎，镜内 `<d>` 台词挂说话角色 | 逐镜台词音源（TTS，按说话角色分音色）+ 时间码 | 短剧多参考批量（一次提交全部镜头）出带口播视频 | 带口播视频逐镜拼接 + BGM，不叠画外旁白 |

`task_entry.py` 的 `NARRATIVE_TASKS` 按 `narrative_mode` 选整段 run/gate；模式未定默认按解说式。剧情式下 TTS 是 H3 的台词音源（`<Audio 1>` fully_copy），不是画外旁白。

## 四、产物文件名唯一真相源

广告链全部产物文件名固化在 `scripts/ad_file_names.py`（与剧情 MV 的 `fxai-common/file_names.py` 分离，职责独立）。业务脚本一律 import 取常量，不写死文件名。视频名带实测分辨率后缀，后缀从 `制作.json.video_size` 读取。

## 五、供料层（每环节取自己要消费的物料）

开工某环节前，用加载器取出该环节要消费的内容/物料/数据/规范与公共锁，程序直读、不翻手册：

```
python scripts/load_ad_feed.py --list                  # 14 环节物料总览 + 5 类公共锁
python scripts/load_ad_feed.py --feeds-for planning    # 取某环节全部供料（含上游交接）
python scripts/load_ad_feed.py --locks                 # 公共锁定义
python scripts/load_ad_feed.py --validate              # 自检：环节齐/锁引用有效/role 一致
```

供料数据按单一职责拆在 `feeders/`：`_common_locks.py`（跨环节共用的 5 类锁：品牌/身份/商品数据/规格/合规）+ 14 个环节各自一份（如 `planning.py` 只声明策划要消费的物料）。设计三段按广告侧重挂公共供料层：`scene_design` 取 `directing/scene` + `image_design/scene`、`storyboard` 取 `directing/storyboard` + `acting/expression`、`h3_prompt` 取 `h3_spec/writing|camera` + `directing/prompt` + `acting/interaction`（均走 `fxai-standard/scripts/feeder_registry.py`）。角色各自消费的物料见其角色数据「专业依据」中的 `--feeds-for` 指针。

## 六、单一职责与零越界

- 一个环节只做本环节职责，只执行本节点 run/gate 定义的动作；发现别环节的事，溯源到该环节定义，禁止就地代做（14 册零越界）。
- 质检是门禁的一种实现，并入出图节点门禁（素材生成 gate 直接跑 `ad_material_gate.py` 验最终图），不单设「图质检」节点。
- **广告法合规**（绝对化用语 / 功效承诺 / 品类禁语）：判据唯一真相源在 `scripts/ad_compliance.py`，词表不手抄进规范册、不复制到各门禁；项目级禁语从 `制作.json.banned_words` 读。**前置**：`--list` 清单作为同一条 feeds 在「口播脚本」（文案）与「H3提示词转换」（台词）生成前直读注入，凭据 `--stamp` / `--check-stamp` 闭环；**后置**：两处复用同一份签名——文案走 `audit()`（口播脚本门禁），镜内台词走 `audit_lines()`（H3提示词转换门禁 `--lines`，策划门禁 `audit()`）。AI 标识走公共件 `fxai-common/aigc_mark.py`。
- 交付视频总比特率上限 2000 kbps（`video_bitrate.py` 实测），从最高质量源一次成型，不为凑数值二次压缩。
"""
