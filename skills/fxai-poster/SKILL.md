---
name: fxai-poster
description: 图片设计（视频封面/海报/文章配图/社交图/电商图/信息图/视频内嵌图）。AI 生图打底再叠文案：hybrid（默认）/ image / web；类型与要素见 08 册，三道质检门见 09 册。封面 9 种样式见 cover_styles.py（--list-styles），PNG 可铺视频首帧。视频本体生成与纯配音转交其他技能。
agent_created: true
---

# fxai-poster · 海报与图片设计

**视频封面 / 海报 / 文章配图 / 社交图 / 电商图 / 信息图 / 视频内嵌图**都走这里。
本技能是 **AI 生图设计规范的唯一出处**：任何技能出图都按这里的规范与质检门禁走。

## 本技能文件清单（先读这里，再决定读哪册）

| 文件 | 什么时候读 |
|---|---|
| `scripts/load_fxai-poster_spec.py 01` | **开工必读**：这次走 web / image / hybrid |
| `scripts/load_fxai-poster_spec.py 02` | web / hybrid 排版、主题、文案结构、吸睛 |
| `scripts/load_fxai-poster_spec.py 03` | 写生图提示词、调底图蒙板 |
| `scripts/load_fxai-poster_spec.py 04` | 把海报铺到 MP4 前（接入、两个致命点、校验） |
| `scripts/load_fxai-poster_spec.py 05` | **做封面必读**：9 种样式、封面段长度与音轨 |
| `scripts/load_fxai-poster_spec.py 06` | 信息块 ≥3：结构选型、编号卡、图标配色 |
| `scripts/load_fxai-poster_spec.py 07` | 定主张、情绪强度、画幅与可读性门禁 |
| `scripts/load_fxai-poster_spec.py 08` | **定类型必读**：15 类用途的尺寸、要素、质检重点 |
| `scripts/load_fxai-poster_spec.py 09` | **交付前必读**：三道门的判据与返修路径 |
| `scripts/load_fxai-poster_spec.py 10` | **写提示词必读**：六段骨架、引号规则、人物绑定、尺寸、跨技能调用 |
| `scripts/load_fxai-poster_spec.py 11` | 跨平台封面：尺寸 key / 留白侧 / 生图优先 / 验收 |
| `../fxai-singing-mv/scripts/load_singing_spec.py 11` | 🔴 多语种歌必读：封面须中文标题 + 原语种标题双显示，由 `bilingual_guard` 强制 |
| `scripts/load_fxai-poster_spec.py 12`、`infographic-template.html` | 图标与信息图版式实例 |
| `poster.py`、`cover_batch.py` | 出图入口；`--gen-cover` 带字 / `--gen-base` 底图 |
| `cover_styles.py`、`cover_side.py` | 9 种样式（`render` / `render_matrix`）；按留白判文字侧 |
| `cover_prompt.py` | 版式 → 生图提示词，六段骨架第三段写足排版 |
| `cover_sizes.json` | 平台封面尺寸与站点规格唯一真源（片头卡尺寸不写死，运行时取视频） |
| `live_cover.py` | 🔴 **直播封面模板（程序固化）**：只出视频号 3:4 + B站 4:3 两张 JPG；换文案改 CONTENT 字典或 `--content` JSON，不出 16:9 |
| `video_size.py` / `check_head_size.py` | 视频宽高探测、32 倍数换算、片头卡尺寸门禁 |
| `qc.py` | 三检 `pre`/`prompt`/`post`/`types` |

**只读对应的那一册，其余一律不读。**

## 模式与样式

`hybrid`（生图打底 + 叠字）/ `image`（生图，文案写进提示词落在画面）/ `web`（纯文字排版）；**封面首选 image 带字**。
判据与顺序见 `01` 册，15 类用途默认模式见 `08` 册，样式 key 见 `05` 册，多尺寸见 `11` 册；**一条视频至少出 2 版**（有人 / 无人）。

## 封面模板速查

9 种样式的类别默认表与触发词见 `05` 册（`--list-styles` 打印全表）。不写 `style` 自动选：有底图 `photo_big`、无底图 `cream_capsule`；显式指定优先。

## 质检门禁（交付前必过，三道门）

任何一道 FAIL 不许往下走，按报告修法改完重跑。 <!-- std:allow -->

```bash
python qc.py pre --kind record_cover --w 1680 --h 1054 --mode hybrid --title "…" --hooks "数字前置,反差反转"
python qc.py post --img 封面.png --kind record_cover      # 另外两门：prompt / types
```

1. **预检**：画幅 / 模式 / 必备要素 / 文案超宽 / 吸睛
2. **提示词门**：六段骨架 + 文字区四要素（引号·位置·字号·字色）+ 着装
3. **成图门**：画幅 / 分辨率 / 亮度 / 层次 / PSNR 为硬门；锐度分三档（`SHARP_TIER`），纯画面加 `--no-text`

判据与返修见 `09-质检门禁.md`。

## 硬规则

1. 🔴 **尺寸随用途，以 `cover_sizes.json` 的 key 为准**：竖版 `vert_9x16`、横版 `horiz_16x9`；其余按需指定 key，本文件不写像素。
   🔴 **片头卡例外**：尺寸 = **成片实际分辨率**，`cover_batch.py --gen-size video_head --video <成片.mp4>`
   自动取（或 `--video-size WxH`），32 倍数生图后只裁不缩，禁手填、禁缩放。见 `04` 册。
2. 🔴 截图与 ffmpeg 临时文件落系统临时目录的 `fxai_burn/poster/`（脚本自建、ASCII 路径），产物拷回项目——中文路径会让 `file://` 与 ffmpeg 滤镜解析失败。
3. 🔴 配色只改 `themes/*.css` 变量，HTML 内不硬写颜色。
4. 🔴 字体走 `fxai-standard` 06 册白名单；本机缺失时回退系统已装中文字体并在交付清单登记。
5. 🔴 **媒体平台物料默认裸出**：不带网址、联系方式、二维码、导流语、署名与 logo 位（判据：不带任何导流信息）。品牌官网海报 / 对外物料才显式 `--brand` / `--site`。
6. 🔴 **吸睛是封面第一要求**：判据是划过去能否让人停一下；每张至少命中 2 项（热点词 / 数字前置 / 反差反转 / 身份标签 / 结果承诺）。
7. 🔴 **封面主标须「正面 → 反转」两层**：首行写做到的面，次行（强调色）写代价/真相；胶囊点名热点词；每行 ≤ 7 字。
8. 🔴 纯文字海报冲击力最强：不堆装饰、不塞人物特写、标题不超两行。
9. 🔴 封面段帧数与音轨垫法只在 `05-封面模板库.md`「封面段时长」定，本文件不写数值。
   🔴 **铺封面须排在混 BGM 之前**：封面段自带的是垫音不是配乐，BGM 作为最后一道作用于已铺封面的整片。见 `04` 册 1d 节。
10. 🔴 本技能不生成视频：视频走 `fxai-audio-video` / `fxai-singing-mv` / `fxai-short-drama`，本技能只交图或铺首帧。
11. 🔴 **信息块 ≥3 走信息图版式**（`06` 册）；单张封面只承载一个主张。
12. 🔴 **可读性门禁**：`qc.py` / `07` 册判据，图标用内联 SVG，色值写死十六进制。
13. 🔴 **交付前必过三道质检门**（`09` 册）：任一 FAIL 不交付；底图不合格重出。
14. 🔴 **封面尺寸只认 key，默认出两张**：像素与各站规格只写 `cover_sizes.json`；`封面.json` 的 `sizes` 只列 `vert_9x16` / `horiz_16x9`，其余 key 用户指定才生成。平台上传框（抖音竖 3:4 / 横 4:3）是平台裁切框、不构成第三张，竖排文字落 3:4 安全区。见 `11` 册。
15. 🔴 **封面文字默认由生图渲染**：排版说明经 `cover_prompt.py` 写进提示词第三段
    （`--gen-cover`）；「画面无文字」只用于叠加层路线（`--gen-base`）。见 `11` 册。

16. 🔴 **单一职责**：生图委托 `fxai-scene-gen`，寻址归 `fxai-workflow`；浏览器用 `fxai-slide-video` 的 `gpu.chrome_exe()`，ffmpeg 用 `fxai-audio-video` 的 `av.ffmpeg_libass()`。本技能不配服务地址、不写死可执行路径
17. 🔴 **文字贴边用固定像素、遮罩浓度统一走 `cover_layout.py`**：`TEXT_EDGE_PX`（默认 64px）
    与 `TEXT_MASK_ALPHA`（默认 0.30=70% 透）是唯一真源，生图提示词与 HTML 叠加两路线都从这里取，
    不得在模板/项目里另写数值。🔴 **生图带字路线（`--gen-cover`）的底图严禁写「深色 / 压暗 / 压黑落字区」**—— <!-- std:allow -->
    AI 照提示词画色带，底图一旦压黑就透不出背景、CSS 精确 alpha 也不生效；可读性靠极淡色带 + 文字描边。
    「压暗 + 暗渐变」只适用于 `still` 剧照压底（`03` 册）。见 `11` 册。

以上 5–8 条写法见 `02-网页模式版式.md`。

## 🔴 视频封面：先测视频、再定封面
传视频 → `video_meta` 实测宽高 → 定版式/片头卡尺寸，顺序不得反。实测口径 `video_size.probe_size()` / `VS.resolve()`。 <!-- std:allow -->

- 平台母版：`cover_batch.py --project <项目> --video <成片.mp4>`，按方向锁 `horiz_16x9`/`vert_9x16`。
- 片头卡：`cover_batch.py --project <项目> --gen-cover --gen-size video_head --video <成片.mp4>`，由母版 `derive_head_from_cover` 派生，不另生图。
- 一图两用：同一母版既作片头卡也作平台封面；已有认可母版只改字，不重生、不换构图。见 `11` 册。

## 🔴 照样板改封面：只翻方向/改字，样式不动
给出认可样板、只改方向或文案时，走路线 A `--gen-cover`（文字与色带生图一次画出）：
`python cover_batch.py --project <项目> --gen-cover --gen-size horiz_16x9 --gen-role <四视图rel> --side <left|right>`
只动 `text_side`/`--side` 与 `title`/`kicker`/`subtitle`；`style`/`gen_brief`/字号/色带浓度沿用样板。人物在右→文字贴左。
路线 B（`--gen-base`）是例外，需显式 `--force`、不得配 `--gen-prompt`，门禁已在 `cover_batch.py` 写死。详见 `fxai-singing-mv/scripts/load_singing_spec.py 05`。 <!-- std:allow -->

## 🔴 输入一张原始图片：先判别两种意图（2026-12-13 用户定）
拿到一张原始图片时，先判别它属于哪种意图，再走对应流程；判别决策树见 `01` 册。

| 意图 | 判据 | 命令 |
|---|---|---|
| **① 图片即封面** | 图就是成品/母版，只要按视频尺寸缩放贴上去 | `cover_batch.py --project <项目> --input-image <图> --video <成片.mp4>` |
| **② 图片作参考** | 图只是风格/构图/配色参考，要照它重生一张封面 | `cover_batch.py --project <项目> --ref-image <图> --borrow composition,color --gen-prompt "<反推提示词>"` |

- **模式①**：先 `video_meta` 实测视频宽高，再把原图按实测尺寸派生片头卡（`derive_head_from_cover`，只缩放不重生图），
  原图原样登记为封面母版，一图两用。不重新生图、不改版式、不挪人物。
- **模式②**：参考图经 `upload_image` 上传服务端注入生图；`--borrow` 限定借鉴维度
  （`composition`/`color`/`style`/`text`/`subject`，留空=整图借鉴）。
- 🔴 **反推由执行任务的 AI 用内置视觉能力完成**：看图反推出提示词，经 `--gen-prompt` 传入程序。
  反推这一步不建工作流、不接外部接口、不调用任何模型节点（Gemini/视觉 API 一律不用，需登录授权，已否决）。
  程序侧只负责「上传参考图 + 接反推提示词 + 生封面」，不做反推。
- 多张图反推综合同理：AI 逐张看图、综合共同风格与差异，产出一份提示词再传给模式②。

## 直接开跑

```bash
# hybrid（默认：生图打底+叠字）
python poster.py --mode hybrid --out-dir <项目> --name cover --size 1680x1054 \
  --prompt "…" --title "她回来了|这一次绝不退让" --tag "古风短剧 · 第 3 集" --overlay 0.5 <!-- std:allow -->

# image（文案写进提示词，生图直接落字）
python poster.py --mode image --out-dir <项目> --name mv_cover \
  --prompt "…（六段骨架，第三段写足排版）…" --size 1080x1920

# 铺到视频首帧
python poster.py --mode web --out-dir <项目> --name cover --title "…" \
  --attach-video <项目>/成片.mp4 --cover-frames 10
```

web 模式排版参数（`--theme` / `--kicker` / `--sub` / `--keys`）见 `02` 册。

## 片头信息贴片

铺首帧叠「出品 / 剧名 / 集名 / 卖点 / 署名」用 `intro_card.py`；命令、蒙版与裁切见 `04-接入视频首帧.md`。

## 项目清单

产物目录建好即建档、每段更新：`fxai_project.py init "<项目>" --title <名称> --category image --skill fxai-poster`；结构见 fxai-standard 01 册。
