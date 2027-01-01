---
name: fxai-novel-writing
description: 小说创作（短篇 / 长篇）与封面图。当用户要「写小说 / 短篇小说 / 长篇小说 / 连载 / 小说大纲 / 创作思路 / 章节梗概 / 目录 / 人物画像 / 人物设定 / 小说封面 / 封面图 / 封面提示词 / 发番茄小说 / 投稿各大小说平台」时使用。产出：短篇正文（单文件，≥8000 汉字）、长篇档案（目录 + 创作思路 + 人物画像 + 逐章梗概 + 分章正文）、封面图与封面提示词。不做：短剧剧本与分镜 → fxai-short-drama-script；封面出图 → 调 fxai-comfyui-image-gen。
---

# fxai-novel-writing（小说创作）

🔴 **从头创作先走首步「理解需求」**：调 `fxai-understand-needs`（`NeedsFlow`）落盘 `需求.md`、对话澄清题材/主角/风格/平台、用户确认后才创作，见其 SKILL.md。

## 硬规则（不看分册也要守）

1. 每本小说一个独立文件夹 `<工作区>/<书名>/`，全部产物落该文件夹内；立项先定**作品分类**（主 / 子分类、频道、平台分类），见 `scripts/load_fxai-novel-writing_spec.py 05`。
2. 短篇小说正文写进**一个文件**，正文 ≥ 8000 汉字，章节标题独立成行分隔。
3. 长篇小说先立**档案**（人物画像 / 创作思路 / 章节梗概 / 目录），再写正文；正文**每章一个文件**，**每章 ≥1000 汉字**、单章 ≤5 万字（番茄发布门槛）。
4. 短篇与长篇**都写人物画像**，落 `<书名>/02-人物画像.md`。
5. 封面图先出**封面提示词**（写明目标平台与尺寸），出图调 `fxai-comfyui-image-gen` 的 `generate_image`，成品按平台尺寸裁切为 JPG。
6. 出封面图前先读 `fxai-comfyui-image-gen/SKILL.md` 的「开工前置」与「长期约定」。
7. 封面提示词按 `fxai-poster/scripts/load_fxai-poster_spec.py 10` 的六段骨架写（文案进引号 + 位置 + 字号层级），平台尺寸与必备要素按 `08` 册，出图后跑 `qc.py post` 过门。
8. 写完跑 `python scripts/check_novel.py <书名目录>`，全绿才往下走。
9. 交付前由**大模型通读终检**（错别字 / 语病 / 逻辑 / 设定一致性 / 签约质量维度），见 `scripts/load_fxai-novel-writing_spec.py 06`。
10. 写正文前先读 `scripts/load_fxai-novel-writing_spec.py 07`：开篇钩子型、章末钩子级、爽点节奏逐项达标才往下写。
11. 投稿番茄前跑 `python scripts/check_signing.py <书名目录>`，再按 `scripts/load_fxai-novel-writing_spec.py 08` 做内容验收，结论落 `<书名>/签约验收报告.md`。
12. **第一人称题材禁区**：主角以「我」自称时，不写主角父母的生病与死亡（全书内保持健在）；要「失去感」就写衰老与力不从心、分离与远行、代际隔膜。详见 `07-创作方法论.md` 第九节。
13. **正文体例**：章标题独立成行不带标记；不插场景分隔符；不出现中英混排间距；引号只用中文弯引号。投稿前跑 `normalize_punct.py --apply` 统一（`08-签约验收.md` 第六节）。
14. **签约质量评估标准是每一本小说的核心质量检测，不是投稿前才看的一次性门禁。** 平台质量评估的四条优质标准与五项低质红线（见 `08` 第四节、3.2 节）在立项、写梗概、写正文、模型终检四个阶段都要过一遍，短篇长篇一律适用，投不投番茄都一样。脚本查不出的「内容空洞」「立意不深」「结构失常」，全靠这四道人工关。

## 文件清单（先读这里再选册）

| 文件 | 什么时候读 |
|------|-----------|
| `SKILL.md` | 本文件：产出物结构 / 八步流程 / 硬规则 / 目录命名 |
| `scripts/load_fxai-novel-writing_spec.py 01` | 写短篇前读：单文件 / 章节标题 / 字数 / 结构 / MD 与 HTML |
| `scripts/load_fxai-novel-writing_spec.py 02` | 写长篇前读：目录 / 创作思路 / 逐章梗概 / 分章正文 |
| `scripts/load_fxai-novel-writing_spec.py 03` | 写人物画像前读：字段模板 / 主角配角 / 人物弧光 |
| `scripts/load_fxai-novel-writing_spec.py 07` | 写正文前读：开篇钩子 / 章末钩子 / 爽点节奏 / 反转埋线 / 断章 |
| `scripts/load_fxai-novel-writing_spec.py 04` | 做封面图前读：平台尺寸表 / 提示词规则 / 调用生图 |
| `scripts/load_fxai-novel-writing_spec.py 05` | 定作品分类前读：主分类体系 / 平台映射 / 档案字段 |
| `scripts/load_fxai-novel-writing_spec.py 06` | 交付前读：终检检测项 / 做法 |
| `scripts/load_fxai-novel-writing_spec.py 08` | **每本小说必读（不只投稿前）**：四条优质标准 + 五项低质红线是核心质量检测，另含否决项 / 打分 / 流程门槛 / 验收报告 |
| `scripts/check_novel.py` | 验收脚本；写完跑，不读源码 |
| `scripts/check_signing.py` | 签约验收脚本；投稿番茄前跑，不读源码 |
| `scripts/reflow_paragraphs.py` | 格式整改；单句成段 / 一句一个 `---` 时跑，不读源码 |
| `scripts/normalize_punct.py` | 格式整改；投稿前统一分隔符、标题标记、引号体例、正文空格 |
| `scripts/crop_cover.py` | 封面裁切；出图后按平台尺寸裁切时跑 |
| `PACKAGE.md` | 打包清单 / 依赖技能 / 分发说明 |

**确定本次要做什么之后，只读对应的那一两册，其余一律不读。**

## 产出物结构

- 短篇：`<书名>/01-作品档案.md` + `<书名>/正文.md` + `<书名>/02-人物画像.md` + `<书名>/封面/`。
- 长篇：`<书名>/00-目录.md`、`01-创作思路.md`、`02-人物画像.md`、`03-章节梗概.md`、`正文/第001章 章名.md`、`封面/`。

- 番茄投稿：`<书名>/签约验收报告.md`（见 `scripts/load_fxai-novel-writing_spec.py 08`）。

## 八步流程

1. **立项**：定书名、体裁（短篇 / 长篇）、目标平台、作品分类。
2. **人物画像** → `02-人物画像.md`（短篇、长篇都写）。
3. **长篇立档**：写 `01-创作思路.md`、`03-章节梗概.md`、`00-目录.md`。
4. **写正文**：短篇单文件；长篇按章分文件。下笔前按 `07-创作方法论.md` 定开篇钩子型与章末钩子级；每写 10 章对照 `08` 第四节四条优质标准自查一次（尤其「开篇能否快速激发好奇」「主线是否清晰」）。
5. **封面**：出提示词 → 调 `fxai-comfyui-image-gen` 出图 → 按平台尺寸裁切。
6. **脚本验收**：`python scripts/check_novel.py <书名目录>`。
7. **模型终检**：大模型通读全文与档案，见 `06-模型终检.md`；**必查 `08` 的五项低质红线（粗制滥造 / 逻辑混乱 / 结构失常 / 内容空洞 / 刻意注水），见 06 第三节**。
8. **签约验收**（番茄平台做）：`python scripts/check_signing.py <书名目录>` → 过 A 类否决项、给 B 类五项打分 → 写 `签约验收报告.md`；格式缺陷按 `scripts/load_fxai-novel-writing_spec.py 08` 第六节跑 `reflow_paragraphs.py` / `normalize_punct.py` 整改后复验。

## 归位与打包

封面出图依赖 `fxai-comfyui-image-gen`（底层 `fxai-workflow` / `fxai-common`）。分发见 `PACKAGE.md`。


## 项目清单（页面按它显示进度）

产物目录建好即建档、每完成一段更新；结构见 fxai-standard 01 册。

```bash
P=~/.workbuddy/skills/fxai-standard/scripts/fxai_project.py
python "$P" init  "<项目>" --title <名称> --category novel --skill fxai-novel-writing
python "$P" stage "<项目>" --script 2 --image 1 --audio 0 --video 0
```
