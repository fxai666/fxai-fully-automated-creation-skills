---
name: fxai-video-postprocess
description: 视频后期处理（工具箱 + 两套模板）：默认「普通字幕成片」（normal，无字幕母版+SRT→烧字幕+角标+隐式标识→铺片头封面，不改分辨率/帧率，产物 成片_<宽>x<高>_普通版.mp4）；显式「上线合规处理」（--template compliance，2×超分→缩回目标分辨率→指定fps→烧字幕→铺片头封面→编码≤1800kbps→隐式标识，产物 成片_<宽>x<高>_<fps>fps_上线版.mp4）。第三块能力是**尺寸适配**（scripts/video_fit.py）：把已做好的片子改分辨率或换比例（横转竖、竖转横、按最大边长缩、缩到平台规格），fill 填满裁切 / contain 补边 / stretch 拉伸三种方式，可同时把封面按目标尺寸派生贴上；只动画布、不动内容与时长，尺寸一律 ffprobe 实测、不读配置值。封面归本技能（2026-12-01：从短剧产线整段迁来），烧完字幕最后铺到片头，同一张竖版主图兼作平台投稿封面。当用户说「视频后期处理/加字幕出成片/做成片/出上线成品/提交平台那版/把这条片子上到 1080×1920·30fps/加封面/铺封面/改分辨率/换尺寸/改成竖版/做成16:9/按最大边缩/封面尺寸不对/封面贴不对」时使用。独立于短剧产线的手动工序，默认不挂管线。不做：字幕对齐（→fxai-short-drama 的 gen_subtitle_aligned，需 shots+音轨）、日常成片生成（→fxai-short-drama）、超分倍率调整（固定 2×）、起停 ComfyUI 服务。
agent_created: true
---

# 视频后期处理

**技能 = 工具箱；模板 = 配方。** 本技能有两套模板：**默认 `普通字幕成片`**（`normal`，只烧字幕 + 角标 + 标识 + 铺片头封面，不动分辨率/帧率）；**显式 `上线合规处理`**（`--template compliance`，2×超分 + 1080×1920 + 30fps 等上线硬指标）。

```
普通（默认）：母版+SRT → 烧字幕+右下角 AI 角标 → 铺片头封面(10帧)
              → 交付编码 → 隐式 AIGC 标识
              → 成片_<宽>x<高>_普通版.mp4

上线（显式）：母版+SRT → RelayVSR 2× 超分(10秒平均分段/末段不合并) → Lanczos 缩回目标尺寸
              → 指定 fps → 烧字幕+角标 → 铺片头封面(10帧) → 编码≤1800kbps → 隐式标识
              → 成片_<宽>x<高>_<fps>fps_上线版.mp4
```

🔴 **定位（2026-12-01 用户定）**：这是**独立的后期链条**，不是短剧常规产线的一环。
短剧管线在「生成成片」后就停——不烧字幕、**不叠封面**；此时目检每个分镜、不合格就重生成。
后期工序手动单独跑：内部看片 / 留档走默认普通模板；**只有明确要提交平台才加 `--template compliance`**。
不挂进 `drama_pipeline.py`。

🔴 **封面归属（2026-12-01 用户定）**：封面从短剧产线**整段迁到本技能**，两套模板都带这一步。
顺序固定：**烧完字幕 → 最后铺封面 → 交付编码 → 写隐式标识**。封面不进短剧生成阶段、不在合并时做。
一张竖版主图两用：铺在成片第 0 帧（默认 10 帧）+ 平台投稿的作品封面（各站点尺寸仍由发布技能裁切）。
封面图来源与提示词判据见 `scripts/cover.py`。

## 本技能文件清单（先读这里，再决定读哪册）

| 文件 | 什么时候读 |
|---|---|
| `scripts/post_process.py` | 入口；改链路步骤、参数、工作流时才读 |
| `scripts/video_fit.py` | 改分辨率 / 换比例 / 按最大边缩 / 按目标尺寸贴封面时读 |
| `scripts/cover.py` | 改封面来源/提示词读取/生图时才读（拼片头在第 3 步滤镜里） |
| `scripts/relayvsr_std10.json` | 超分工作流（目标模型=标准 / 末段合并=0 / 10 秒平均分段）；改分段才读 |
| `references/01-工序与参数.md` | 工序细节、输入输出契约、参数怎么选、失败怎么办 |
| `references/02-与短剧产线的衔接.md` | 什么时候调、母版与 SRT 从哪来、目检与返修怎么配合 |
| `references/03-上线合规处理模板.md` | 核对「上线合规处理」模板的配方参数与验收清单时 |
| `references/04-普通字幕成片模板.md` | 用默认模板「只烧字幕」或核对两套产物命名时 |
| `references/05-尺寸适配.md` | 用 `video_fit.py` 改尺寸/换比例、或用 `--cover` 贴封面时 |

**确定本次要做什么之后，只读对应的那一册，其余一律不读。**

## 直接开跑（最常用）

```bash
P=~/.workbuddy/skills/fxai-video-postprocess/scripts/post_process.py

# 默认：烧字幕 + 铺片头封面（集目录无 COVER_PROMPT 时自动跳过封面）
python "$P" 母版.mp4 --srt 字幕.srt --out 成片_704x1280_普通版.mp4
# 上线：超分 + 目标尺寸/帧率 + 烧字幕 + 铺封面
python "$P" 母版.mp4 --srt 字幕.srt --out 成片_1080x1920_30fps_上线版.mp4 \
  --template compliance --name 项目名
# 指定现成封面图（跳过生图）；或复用集目录已有封面
python "$P" 母版.mp4 --srt 字幕.srt --out 成片_704x1280_普通版.mp4 --cover 封面_1080x1920.png
# 内部看片：跳过封面
python "$P" 母版.mp4 --srt 字幕.srt --out 成片_704x1280_普通版.mp4 --no-cover
python "$P" 母版.mp4 --srt 字幕.srt --out x.mp4 --dry-run   # 只打印工序计划（含封面来源）
```

尺寸适配（只动画布，不动内容）：

```bash
F=~/.workbuddy/skills/fxai-video-postprocess/scripts/video_fit.py

python "$F" 片.mp4 --print                          # 只报实测尺寸/比例/帧率/时长
python "$F" 片.mp4 --size 1080x1920 --fit fill       # 横转竖（填满裁切）
python "$F" 片.mp4 --size 1080x1920 --fit contain    # 横转竖（完整可见 + 补边）
python "$F" 片.mp4 --max-edge 1920                   # 按最长边等比缩
python "$F" 片.mp4 --size 1280x768 --cover 封面_1920x1080.png   # 同时贴封面
```

输入是**无字幕母版**（画面干净、没烧过字幕）+ 对齐后的 SRT；产物按模板命名（04 册）。
脚本自带校验：上线模板目标分辨率不得超源片 2×；成片尺寸/码率/封面帧数/封面段垫音/隐式标识逐个回读，不过即停。 <!-- std:allow -->

## 铁律速查（常驻）

1. 🔴 **独立手动工序，默认不跑**：只在目检通过、要提交平台时调用；与短剧常规产线保持独立，修分镜阶段保持在产线内。
2. 🔴 **输入必须是无字幕母版**：画面烧过字幕的成片不在适用范围——普通模板会重影，上线模板超分会重绘字形发虚。应拿合并裸片（`fxai_ep{N}_raw.mp4` 或未烧字幕的 `合并_*.mp4`）。
3. 🔴 **字幕 SRT 由短剧侧生成**：本技能不产生字幕文字；要用对齐后的 `subtitles_ep{N}_word.srt`（shots 台词 + 音轨走 `gen_subtitle_aligned.align_standard`），传 `--srt`。
4. 🔴 **超分固定 2×、10 秒平均分段（仅 compliance）**：倍率由 RelayVSR 权重决定，没有倍数参数；10 秒分段是本机实测最快且接缝连续。**分段器「目标模型」选「标准」，「末段合并秒数」填 0**（末段剩多少算多少、不并入前一段，末段不拉长、显存峰值更低）；自动档会并入不足 3 秒的末段、撑高峰值。普通模板不超分。目标分辨率须 ≤ 源×2。
5. 🔴 **字幕最后烧**：上线模板顺序「超分→缩回→帧率→烧字幕」，先烧字幕再超分字形发虚；普通模板只烧字幕。SRT 时间码原样复用，无需改动。
6. 🔴 **帧率是重复帧（仅 compliance）**：`fps=30` 等同剪辑软件导出，帧数达标但运动流畅度未真实提升；合同按「帧数不低于 30」判，达标。普通模板保持源帧率。
7. 🔴 **交付编码一次成型**：烧字幕/角标/**铺封面**与交付编码用 `fxai-common/video_encode`，总码率 ≤1800 kbps；压缩在写隐式标识前完成（重编码会冲掉标识）。
8. 🔴 **隐式标识最后写**：`aigc_mark.embed` + `verify` 回读，Label=1；画面角标与隐式元数据两者都要。**封面段在标识之前拼**，否则重编码会冲掉标识。
9. 🔴 **产物只落当前工作区**，一件事一个固定目录、同名覆盖；过程文件进 `_tmp/`，交付前清干净。
10. 🔴 **默认普通、上线显式**：默认模板 = `普通字幕成片`（`normal`，不传 `--template` 即走）；只有明确要提交平台才用 `--template compliance`。新后期需求另起模板分册 + 脚本分支，不改技能名；模板未实现直接报错，不拿相似能力凑数。
11. 🔴 **产物按模板命名**：普通版 `成片_<宽>x<高>_普通版.mp4`；上线版 `成片_<宽>x<高>_<fps>fps_上线版.mp4`（统一叫「上线版」，不混用「发布版」）。规格写真实值，落各自集目录、同名覆盖（04 册）。
12. 🔴 **封面在字幕之后、编码之前铺，两套模板都带**（2026-12-01 用户定）：顺序、帧数按帧定义、
    封面段垫音、尺寸适配、图来源优先级与跳过条件见 `references/01-工序与参数.md`「封面工序」。
13. 🔴 **改尺寸默认不动片子、封面迁就成片**（2026-12-12 用户定，`references/05-尺寸适配.md`）：
    视频分辨率只有 ffprobe 实测这一个来源，配置里的 `mv_width/mv_height` 仅用于判横竖；
    要换尺寸必须显式给 `--size`/`--max-edge`，没有隐式裁切；封面不另生图，
    一张项目母版按目标尺寸派生片头卡（比例不同则填满 + 锚点裁）。
14. 🔴 **样式只经字幕统一入口，本技能不内置实现**：`制作.json.huazi` 或 `--huazi` 给 `{"template":"glow-focus","theme":"mint"}`（解说用薄荷青色系）或 `{"template":"glow-focus","theme":"pink-purple",...}`（MV 用粉紫流光色系）时，只把模板名、色系名与排版参数传给 `subtitle_adapter.render_subtitle()`，由入口黑箱分发并按 `mode` 挂滤镜；其余封面/角标/编码/标识不变。色系取公共色系集 `fxai-common/subtitle_style_set.py`；`font` / `font_size` / `bottom` / `vertical` 等均可传参覆盖（缺省走模板默认值），色系与排版参数都与动效模板正交。配置缺省走默认 ASS 配色。


## 指针（跨技能依赖）

- 超分底座与 ComfyUI 地址/占位符/等终态 → `fxai-video-upscale`、`fxai-workflow`。
- 字幕对齐（shots 台词 + 音轨 → SRT）→ `fxai-short-drama` 的 `gen_subtitle_aligned.align_standard`。
- 交付编码、码率口径、AIGC 标识、字体目录 → `fxai-common`（`video_encode` / `aigc_mark` / `global_config`）。
- AI 角标文字口径（显式角标 + 隐式元数据同封装）→ `fxai-standard` `references/01-产出铁律.md`。
- 字幕字号固定档 → `fxai-common/subtitle_style.py`（横屏按画面宽区间 ≤1400→32 / >1400→36、竖屏按画面宽区间 ≤960→32 / >960→40）。
- 字幕生成唯一对外入口（样式名 → ASS / 花字黑箱分发）→ `fxai-lyric-subtitle/scripts/subtitle_adapter.py`；花字模板实现归 `fxai-huazi`，调用方不直连。

## 项目清单（页面按它显示进度）

产物目录建好即建档；结构与全部子命令见 fxai-standard `references/01-产出铁律.md`。
对已有成片做后期属「更新者」：先用 `fxai_project.py context <输入文件>` 定位项目，定位不到再 `init`。

```bash
P=~/.workbuddy/skills/fxai-standard/scripts/fxai_project.py
python "$P" context "<母版文件>"
python "$P" init  "<项目>" --title <名称> --category other --skill fxai-video-postprocess
python "$P" stage "<项目>" --video 2
```
