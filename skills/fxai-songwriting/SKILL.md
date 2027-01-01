---
name: fxai-songwriting
description: 歌曲创作上游策划层（写词 + 编曲规格）。把「一个想法」变成可执行的词稿规格单 LYR-SPEC 与编曲规格单 ARR-SPEC，交给下游各模型按自己的格式独立生成；覆盖立意、十三辙、平仄、字数与顿、倒字、主副歌差异、能量曲线、减法、AI 味诊断。当用户要「写歌词 / 作词 / 填词 / 检查中文歌词顺不顺口 / 选辙 / 主歌副歌没变化 / 出编曲方案 / 生成提示词 / 诊断成品 AI 味 / 先词后曲 / 先曲后词」时使用；不做音频生成、不录音混音、不做 MV 画面，下游独唱走 fxai-yue2、对唱走 fxai-singing-mv 的 MiniMax Music 3。
agent_created: true
---

# 歌曲创作策划（Songwriting）

🔴 **从头创作先走首步「理解需求」**：调 `fxai-understand-needs`（`NeedsFlow`）落盘 `需求.md`、对话澄清、用户确认后才写词，见其 SKILL.md。

写作与声音之间的**上游策划层**。只产出两份规格单，音频由下游各模型生成——每一层独立，靠规格单链式传递。AI 味不是音色问题，是没有人做过选择——这套流程强迫做选择。

## 本技能文件清单（先读这里，再决定读哪几册）

| 文件 | 什么时候读 |
|---|---|
| `SKILL.md` | 本文件：六阶段总览、路由、铁律、交接 |
| `scripts/load_fxai-songwriting_spec.py 01` | 写词、填词、定立意、LYR-LINT 十条、词曲共享字段 |
| `scripts/load_fxai-songwriting_spec.py 02` | 中文歌选辙、平仄、字数与顿、开口音、倒字判定与改法 |
| `scripts/load_fxai-songwriting_spec.py 03` | 出编曲方案、填 ARR-SPEC、20 条自查 |
| `scripts/load_fxai-songwriting_spec.py 04` | 歌平、主副歌没变化、编制不变、结尾、AI 味十四条、照做率 |
| `scripts/load_fxai-songwriting_spec.py 05` | 规格单交接给下游各模型（YuE2 / Music3 / ACE-Step / Suno）、caption、段落标签、honors、降级 |
| `templates/lyr-spec.template.yaml` | 动笔写词前复制的空模板 |
| `templates/arr-spec.template.yaml` | 动笔编曲前复制的空模板 |
| `attribution.md` | 方法论来源与许可 |

确定本次要做什么之后，只读对应的那一册，其余一律不读。

## 直接开跑

六阶段一条龙（默认走全程；单点任务直达对应册）：

```
【上游 · 本技能】
  ① 立意写词 → LYR-SPEC
  ② 中文可唱性检查（十三辙 / 平仄 / 顿 / 倒字）
  ③ 编曲方案 → ARR-SPEC
  ④ 结构起伏（能量曲线 / 减法 / 进退场）
  ⑤ 规格单交接 → 05 册按目标模型整理输入
        ↓ 规格单链式传递，各层独立
【下游 · 各自生成】
  独唱 → fxai-yue2（YuE2）      对唱 → fxai-singing-mv（MiniMax Music 3）
  ACE-Step / Suno / 翻唱 → 各自格式
        ↓
  ⑥ 成品 AI 味诊断（04 册）→ 回到对应层整改
```

起步判据：先答岔路口——已有旋律 / demo 走先曲后词，没有旋律走先词后曲。本包语言层只覆盖普通话；粤语、英文、日文、韩文各有独立约束，不得互相顶替。 <!-- std:allow -->

## 铁律速查

1. 🔴 `intent` 不填齐不得写第一句词（词五项、曲四项）；这是唯一硬门禁。 <!-- std:allow -->
2. 🔴 中文词必过倒字检查：只查最高音、句首字、大跳落点三类位置，手判结果写进 `checks.computed`。
3. 🔴 先词后曲的，旋律回来后重跑倒字检查——这一步最常漏。
4. 🔴 规格单一物四用：交接、AB 测试、编译源、验收基准；改一个字段重生成才能可控。
5. 🔴 照做率与 AI 味旗标是两个数，不得合并；先改规格重生成，耳朵最后介入。 <!-- std:allow -->
6. 🔴 `honors: none` 的字段不进提示词、不计分。
7. 🔴 词里不得写注释与创作说明；分行是乐句边界指令。 <!-- std:allow -->
8. 🔴 每处不对称、每处豁免都要写得出理由；为破坏而破坏和整齐一样机械。
9. 🔴 本层只交规格单、不生成音频；下游各层按自己格式独立消费，一层出问题只改那一层。

## 交接指针（下游各自独立，按模型选）

- **独唱** → `fxai-yue2`：拿 LYR-SPEC 的歌词 + ARR-SPEC 的 Style 生成；翻唱填词的字数对齐走 `fxai-yue2-cover` 的写词规范册。
- **对唱 / 出 MV** → `fxai-singing-mv`：先把规格单落成项目 `歌曲.md`（`## 歌词` / `## 曲风` / `## 音乐描述`，见 05 册 §4.4），产线从它读词与曲风生成音乐，再往下走图片与 MV；提交前跑 `music3_duet_gate.py`。
- **其它后端**（ACE-Step / Suno / Stable Audio / 符号路径）：按 05 册 honors 与各自 accepts 整理输入。
- → `fxai-music-style-dict`：Style / caption 的风格词取词库卡片（对唱用 `--vocal duet` 筛）。
- → `fxai-lyric-subtitle`：成片后做字幕。
- 各字段落到哪个模型见 05 册 §2；路径按归属解析：技能目录 `~/.workbuddy/skills/`；产物落 `<工作区>/<项目名>/`。

## 项目清单（页面按它显示进度）

产物目录建好即建档、每完成一段更新；结构与全部子命令见 fxai-standard `scripts/load_fxai-songwriting_spec.py 01`。

```bash
P=~/.workbuddy/skills/fxai-standard/scripts/fxai_project.py
python "$P" init  "<项目>" --title <名称> --category music --skill fxai-songwriting
python "$P" stage "<项目>" --script 1 --audio 0 --image 0 --video 0
```
