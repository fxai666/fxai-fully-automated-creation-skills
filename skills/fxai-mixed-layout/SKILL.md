---
name: fxai-mixed-layout
description: fxai 混排视频的公共件（**公共目录，不是技能，没有可触发的能力**）。装的是「版式槽 + 素材槽」：槽里可以填图片（单图 / 多图轮播）、视频片段、或一整页网页（文字卡 / 长图滚动 / 真网页 / 自定义 HTML），最后都归一成一条同尺寸的无声视频流，交给外层去叠壳、叠字幕、拼接。被 fxai-slide-video（上中下分栏等版式）、fxai-ad-video（广告片的混排段）、fxai-poster（网页模式）自动 import。当需要「加一种新的展示形式」「改素材槽行为」「查版式登记表」时读这里；普通用户不需要直接调用它。
agent_created: true
---

# fxai-mixed-layout（公共目录 · 混排视频）

一条视频的展示形式可以变（整页幻灯 / 上中下分栏 / 广告片），但**底层只有两层**，
两层都在这里，谁用谁 import：

| 层 | 管什么 | 文件 |
|---|---|---|
| **版式层**（layout） | 一块画布上怎么分区：整页、上下壳+中区、左右壳+中区、二分栏、全屏压字 | `ml_frame.py`（带壳：上中下固定带）<br>`ml_trio.py`（带壳：左中右，中槽满高贴边、宽度可调）<br>`ml_split.py`（二分栏：横屏左文右图 / 竖屏上文下图 + 背景底三档）<br>登记表见 `scripts/load_fxai-mixed-layout_spec.py 02` |
| **素材槽层**（slot） | 槽里填什么：单图 / 多图轮播 / 视频 / 网页，最后都是一条同尺寸无声 mp4 | `ml_slots.py`（轮播·填槽·时长对齐·填充器）<br>`ml_page.py`（槽内网页的 HTML） |

🔴 **它不是一个技能**：没有触发条件，智能体不会主动"调用"它。它是被别的技能 `import` 的库，
装包时必须和各技能目录**同级**（依赖方都用 `../fxai-mixed-layout` 找它）。

## 本目录文件清单（先读这里）

**只读对应的那一册，其余一律不读**：按当前动作挑一行，读完就动手，不通读整包。

| 文件 | 什么时候读 |
|---|---|
| `SKILL.md` | 本文件：是什么 / 谁依赖 / 边界 / 怎么加一种新展示形式 |
| `ml_slots.py` | 素材槽实现：`normalize_items`（清单归一）、`build_reel`（轮播）、`part`（音频+槽→一段成片）、`pad_to`（时长对齐）、`concat`（拼接）、`materialize`（网页槽填充）、`cell_chain`（单格归一化）。**不用通读**，改槽行为或排障时查对应函数 |
| `ml_frame.py` | 上中下分栏那类「固定上下带 + 中区槽」的壳（`frame_slide` / `frame_mask` / `FRAME_BRAND`）。改壳的配色、比例、品牌位时看 |
| `ml_trio.py` | 左中右分栏那类「中间一槽 + 左右两栏」的壳（`trio_slide` / `trio_mask` / `trio_box` / `portrait_media_of`）。**槽形看槽里素材的方向**（不是画布方向）：竖素材 = 满高贴边竖条（上下零边距）、横素材 = 16:9 横带居中；宽度由 `media_w` 调（0.30~0.92）。默认槽宽四档：竖画布 0.62 / 横画布+横素材 0.70 / **横画布+竖素材 = 画布高×9/16÷画布宽**（1366×768 → 432×768）。改两翼竖排文字、槽宽时看 |
| `ml_split.py` | 二分栏（`split_slide` / `split_mask` / `split_box` / `split_page`）：横屏左文右图、竖屏上文下图，背景底 `bg` 三档。改分栏比例、配色、字号基准时看 |
| `ml_page.py` | 槽内网页的 HTML 生成（`page_html`）：文字卡 / 长图滚动 / 自定义 HTML。改文案版式、字号、动效时看 |
| `scripts/load_fxai-mixed-layout_spec.py 01` | 写 `segments.json` 的 `media` 字段前查：三种填法、转场名、`fit` 三档、四条踩过的坑 |
| `scripts/load_fxai-mixed-layout_spec.py 02` | 加展示形式、判断某个版式归谁管时查：版式 → 展示形式 → 实现位置 → 状态 |
| `scripts/load_fxai-mixed-layout_spec.py 03` | 写二分栏文案、调背景底（静态 / 虚化图 / 虚化视频）、判断竖屏素材怎么放时读 |
| `scripts/load_fxai-mixed-layout_spec.py 04` | 照这套风格做片子、判断「像不像」、定字号配色与换图节奏时读（含 9:16 竖屏铁律、上带 35.4% / 中区全宽 16:9 / 下带 31.7% 的实测比例） |

## 谁在依赖它

| 技能 | 用它的哪部分 |
|---|---|
| `fxai-slide-video` | 全部（`sv_media` 绑 `ml_slots`，`slides.media_page` 转发 `ml_page`、`frame_*` 转发 `ml_frame`、`trio_*` 转发 `ml_trio`、`split_*` 转发 `ml_split`）；`frame` 是上中下带壳版式，`trio` 是左中右带壳版式，`thirds` 是二分栏版式 |
| `fxai-ad-video` | 素材槽 + 填槽（`ad_assemble.py slots`：时间线逐段填槽出无声画面，再交 `mix` 叠旁白与 BGM）；版式可选无壳全屏或二分栏 |
| `fxai-poster` | 网页模式的渲染层（`import slides` → 间接用到本公共件） |

## 边界（改之前先看这三条）

1. **不 import 任何 fxai 技能**。方向只能是「技能 → 公共件」。ffmpeg 路径、编码器、帧率
   由 `ml_slots.configure()` 注入；画布样式（字体 @font-face、主题 CSS）与字段净化由
   `ml_frame.configure(...)` / `ml_trio.configure(...)` / `ml_split.configure(...)` 注入 ——
   公共件不猜环境、不读全局配置。
2. **不碰落盘与项目结构**。产物路径由调用方给，公共件只往 `out` 参数指定的位置写文件。
3. **录制端不在这里**。槽内网页的「Chrome + rec_anim.js 录制」属于技能层，
   通过 `materialize(render_page=...)` 注入 —— 换录制方案不用改公共件。

## 怎么加一种新的展示形式（三步）

1. **定槽位**：新形式是「画布分几块、哪块是可变槽」。整页幻灯 = 一块全屏槽；
   上中下分栏 = 上带 + 中区槽 + 下带；广告片 = 全屏槽 + 角标。
2. **写版式**：HTML/CSS 画固定部分（壳、装饰、品牌），槽的位置留空或留透明；
   字段规范照现有版式的写法（字段名一律可直接写进 `segments.json`）。
   带壳的照 `ml_frame.py` 的路子：壳只画固定部分，槽留透明，素材由 `part()` 垫在下面。
   **方向与背景是参数，不进版式名**：横屏左中右、竖屏上中下由画布比例自动切；
   背景是 `bg`（static / blur / blurvideo），换背景只改字段，不新增版式。
3. **登记**：把「版式名 → 展示形式 → 实现文件 → 槽尺寸 → 状态」写进
   `scripts/load_fxai-mixed-layout_spec.py 02`，再在对应技能的 SKILL.md 里加一行指针。
   **勿在第二个地方再抄一份 CSS 或转场表** —— 那就是要回归的重复。 <!-- std:allow -->

## 素材槽的一句话心智模型

> 一段音频 + 一块槽 + 一张素材清单 = 一段视频。

槽的尺寸是参数（整屏 `768×1280`、中区 `768×440`、广告横屏 `1280×720`），
里面的东西是什么不影响外层：所以「幻灯能用、广告也能用」是天然成立的，
变的只是槽的尺寸和外面套不套壳。
