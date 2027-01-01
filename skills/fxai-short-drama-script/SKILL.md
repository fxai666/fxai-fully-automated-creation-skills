---
name: fxai-short-drama-script
description: 短剧剧情档案与分镜脚本的拆解/写作（用户级）。当用户要「写一部新短剧、拆已有剧本、写分镜、集数规划、逐集拆解、爆款钩子、3秒钩子、角色库场景库、换主角改名、续写下一季剧本」时使用。产出 project_def.json + 剧集档案.md + 角色库.md + 场景库.md + 每集完整分镜脚本.md，直接对接 fxai-short-drama 生成管线。；不做：不出片，只交付剧本与分镜脚本。
agent_created: true
---

# 短剧剧本拆解与分镜写作

## 本技能文件清单（先读这里，再决定读哪几册）

| 文件 | 什么时候读 |
|------|-----------|
| `SKILL.md` | 本文件：产出物结构/六步流程/爆款铁律/分镜格式要点/验收/设定变更 |
| `scripts/load_fxai-short-drama-script_spec.py 15` | 爆款五项硬规则/钩子6型/每集结构/反转三层/结尾卡点/钩子与集间连贯性铁律/续季/台词——**写钩子与反转前读** |
| `scripts/load_fxai-short-drama-script_spec.py 14` | project_def/角色库/场景库/分镜模板/镜头六要素/打斗取词/写作禁令/目录命名——**立项与写分镜前读** |
| `scripts/load_fxai-short-drama-script_spec.py 13` | 分镜→shots 规则/与 fxai-short-drama 接口——**移交渲染前读** |
| `scripts/check_storyboard.py` | 验收脚本；写完跑 `python scripts/check_storyboard.py --root`，不读源码 |
| `scripts/check_adaptation.py` | 原文转剧本验收；写完跑 `python scripts/check_adaptation.py --root <项目根> --source <原文全文.txt>` |
| `scripts/check_compliance.py` | 小说转剧本合规验收；写完跑 `python scripts/check_compliance.py --root <项目根>` |
| `scripts/load_fxai-short-drama-script_spec.py 12` | 合规规范：标记行格式/词表/判据/豁免/更新方式——**写剧本前读，法规更新时改** |
| `scripts/load_fxai-short-drama-script_spec.py 11` | 老写法/验收判据/常驻误报/解析规则/提交前自检/后台长跑/六段式交付——**验收报错或改判据时读** |
| `PACKAGE.md` | 打包清单/对外交付说明 |

**确定本次要做什么之后，只读对应的那一两册，其余一律不读。**

把「一句话创意 / 一份现成剧本」变成「能直接提交渲染的 20 集分镜档案」。产出物是**纯文本真相源**，生成走 `fxai-short-drama`。

**分工界线**：本技能管**剧本层**（世界观、人物、逐集拆解、镜头分镜、验收）；`fxai-short-drama` 管**生成层**（shots → H3 提交 → 合并烧录）。写分镜时不用碰 .py 提交脚本，出单集 run 脚本时才写。

🔴 **有人要演的镜头，写分镜前先过 `fxai-acting-design`**（读 01–06 册，对手戏加 02、连续集加 05）取表演设计卡——欲求、目标阻碍、潜台词、反应链、强度分级，写进「表演动作」栏再定稿；它只供料，不写 H3 提示词。纯空镜、打斗镜（→`fxai-combat-design`）、舞蹈镜（→`fxai-dance-design`）不走它。

🔴 **要画面预演时走 `fxai-storyboard-previz`（漫剧必走）**：用户给多张角色/场景图要混搭，或开拍前想先看一版线稿故事板时，读它 01 册（多图整合成统一世界观）、02 册（镜号表与衔接对）、03 册（镜头配额 + 宫格线稿）；产物进项目 `预演/`，确认后再回本技能定稿分镜。**镜号表要按续接三道门排**（同场景 + 人物绑定有序序列不变 + 连续次数 < 4），见它 07 册 1.1 续接能力总表。它不改写本技能的分镜格式与门禁。

---

## 一、产出物与目录结构

目录树与命名见 `scripts/load_fxai-short-drama-script_spec.py 14` 第九节：`project_def.json` / `剧集档案.md` / `角色库.md` / `场景库.md` / `assets/角色三视图|场景图/` / `N、集名/完整分镜脚本.md` / `assets_map.json` + `scenes_manifest.json`。

目录名 = `序号、四字集名`（4 字方便封面居中盖字）。集名取原剧本小标题，不改写。

**第一步先落 `project_def.json`**：`server_subdir` 写错，后面所有镜头引用的 rel 路径全错。

---

## 二、六步流程

1. **立项** → `project_def.json`（模板见 `scripts/load_fxai-short-drama-script_spec.py 14`）
2. **世界观 + 人物** → 五幕结构、三条核心情报、人物关系图、角色库、场景库
3. **逐集拆解** → `剧集档案.md`，每集一个块
4. **写分镜** → 每集 `完整分镜脚本.md`，10 镜
5. **验收** → 跑 `scripts/check_storyboard.py`（全绿才往下走）
6. **移交** → 按 `scripts/load_fxai-short-drama-script_spec.py 13` 转成 shots 交给 `fxai-short-drama`

---

## 二之一、原文转剧本因果链（脚本判据）

每集头部写三行机器标记：
`> **因果链**：因=… → 承=… → 转=… → 收=…`
`> **承接句**：原文逐字句 || 剧本落地句 | …`
`> **旁白锚**：台词句 @转折镜序号`

验收：`python scripts/check_adaptation.py --root <项目根> --source <原文全文.txt>`
判据在脚本内：承接句未逐字见于原文或剧本、旁白晚于锚点、真值源有而剧本无、跨集引用落空，任一 = ERROR；规划时码短于台词量只报 WARN，由分镜层拆镜。

---

## 二之二、小说转剧本合规（脚本判据，改编时执行）

每集头部因果链行之后写一行：
`> **合规**：题材=一般|特殊；AI=是|否；标识=有|无；集名=<本集集名>`

验收：`python scripts/check_compliance.py --root <项目根>`
判据在脚本内：禁载内容 7 组、负面清单 8 类命中镜头画面/台词、单集与全剧击打超 1 处、AI 剧无提示标识、集名重复 = ERROR；特殊题材关键词 = WARN。词表与豁免口径见 `scripts/load_fxai-short-drama-script_spec.py 12`，法规更新直接改词表，文件名不带版本。

---

## 三、爆款结构（硬规则，逐项达标才往下写）

五项硬规则表（3 秒钩子 / ≥2 反转 / 结尾卡点 / 信息密度 / 连续钩子）见 `scripts/load_fxai-short-drama-script_spec.py 15` 第〇节。

### 钩子与集间连贯性铁律（用户拍板 · 逐条达标才写开场）

四条铁律见 `scripts/load_fxai-short-drama-script_spec.py 15` 第六节：① 钩子靠对话/人物关系立住，藏脸/只给手/只给局部判错；② 开场三要素（接住上集悬念、新威胁来由的因果桥、新角色身份锚点）；③ 集间钩子链与回指前集核对；④ 开场写作四条硬约束。

---

## 四、写分镜的固定格式（每集 10 镜 × 6-8s ≈ 65-70s）

头部信息块 + 10 个镜头块 + 资产清单 + 本集技术注意，完整骨架见 `scripts/load_fxai-short-drama-script_spec.py 14` 第五节。要点：

- **时长按内容定，不给全集统一规格**：长台词 8–9 秒、两句对白或群戏 7–8 秒、一个眼神或过场空镜 5–6 秒；**单镜上限 10 秒**。写进头部的是自算总和，落在 60–180 秒（1–3 分钟）。
- **每集讲完一件事**：按事件边界切集，一集一条因果链；超 180 秒或多条因果链按拆集处置，判据见 `scripts/load_fxai-short-drama-script_spec.py 11`。
- 600 秒以内的短剧按 10 镜 × 6–8 秒（≈65–80 秒）起手，不够就按"还差几秒 ÷ 每镜上限"补镜。
- 每镜 2 句对白；女主/主角先动手（泼/拔刀/扑），情感在动作之后才露
- 「画面」写到能照着生成的程度，**六要素齐全**（见下）

### 四之一、每镜必写的镜头设计六要素（站位 / 动作 / 视线 / 表情 / 运镜 / 背景）

六要素逐项写什么、漏写后果、四条硬约束，见 `scripts/load_fxai-short-drama-script_spec.py 14` 第六节。

### 四之二、打斗镜先取词再写（自动化钩子）

含打斗镜（对招、劈砍、格挡、闪避、腾挪、摔擒、终结一击）的集，写「表演动作」前先跑 `fxai-combat-design/scripts/combat_route.py` 取词，命令见 template 第七节。

---

## 五、写作禁令（写分镜时逐条自检）

六条（群演不露脸且必须动 / 光只有两色 / 内心独白不进 `<d>` / 古装道具 / 全中文全角 / 场景描述只放 SCENES）见 template 第八节。

---

## 六、验收（写完必须跑）

```bash
python scripts/check_storyboard.py --root "<项目根>"
python scripts/check_storyboard.py --root <项目根> --min-seconds 60 --max-seconds 180 --pattern "*完整分镜脚本.md"
```

六项硬查判据（镜数 / 序号 / 总时长 / 钩子在位 / 小节 / 写作禁令）、历史写法降级、常驻误报见 `scripts/load_fxai-short-drama-script_spec.py 11`。**全绿才进渲染**。

---

## 七、设定变更（换主角 / 改名 / 改设定）

先改设定层（project_def / 角色库 / 剧集档案），再批量换台词（`苏清鸢`→`清鸢`），最后人工改需要"本名/新名"的句子（结尾定调句、关系图、后续季表格）。优先走**双名设定**（本名 X + 化名 Y，如"凤希 / 清鸢"）。改完重跑验收脚本。

---

## 八、导演规范由程序加载（开工先跑）

拆解/分镜开工先跑 `python <fxai-directing-design>/scripts/load_rules.py decompose [--genre <题材>]`，程序把跨段双表、场景叙事重心、画面密度闭环加载输出——直接消费输出，不翻手册。按输出的双表把道具/伤口/特效/地形落进分镜，再交 `fxai-h3-video-prompt`。

---
