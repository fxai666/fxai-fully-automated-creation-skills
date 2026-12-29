---
name: fxai-common
description: fxai 全系列技能共用的底层公共件（**公共目录，不是技能，没有可触发的能力**）。提供地址规范化、本机代理绕过、统一 HTTP 请求出口、口播文案校验、分段视频的影调/接缝对齐（`video_tone.py`）、最终交付编码（`video_encode.py`）与 AIGC 隐式标识写入/验收（`aigc_mark.py`）。当需要知道「fxai-common 是什么、哪些技能依赖它、它提供哪些函数」时使用。普通用户无需安装说明它的用法——它由 fxai-workflow / fxai-voiceover / fxai-comfyui-watcher / fxai-audio-video / fxai-digital-human-video / fxai-voiceover-script 自动 import。
---

# fxai-common（公共目录）

## 本技能文件清单（先读这里，再决定读哪几册）

| 文件 | 什么时候读 |
|------|-----------|
| `SKILL.md` | 本文件：本公共件是什么/谁依赖它/提供哪些函数/等任务纪律/ref 路径语义（代码层事实 + 指针） |
| `fxai_common.py` | 函数实现，被别的技能 import；**不用通读**，只在改公共函数或排障时查对应函数 |
| `video_tone.py` | **分段视频的影调/接缝对齐**（纯后处理，不依赖 8188）。拼段前段间跳色、画面发灰时用；算法与 `FxAiToneMatch` / `FxAiSeamColorMatch` 同口径 |
| `video_encode.py` | **最终交付成片编码**：按「目标 1600 kbps、上限 1800 kbps」取参数、两遍编码、只判上界的码率验收。规格见 `fxai-standard/scripts/load_std_spec.py 12` |
| `subtitle_style.py` | **ASS 字幕样式与字号档位的唯一真相源**：横屏按画面宽区间 ≤1400→32 / >1400→36、竖屏按画面宽区间 ≤960→32 / >960→40（离散档，2026-12-01 改），`ass_header()` 生成表头，`assert_fixed_header()` 门禁。MV / SRT 转换 / 字幕技能 / 短剧 / slide-video 全依赖它 |
| `subtitle_style_set.py` | **公共字幕色系集（唯一真相源）**：色系 = 文字字芯 + 光晕 + 流光带 + 星点 + 描边的整套颜色（薄荷青/粉紫流光/樱粉/冰蓝/香槟金/奶油暖黄/经典白），与动效模板正交，所有字幕/花字模板按 `theme` 名共用。`get_theme()` / `list_themes()` / `resolve_theme()` / `ass_colors()` / `add_theme()` / `export_themes_js()`；薄荷青 core/outline 由 `subtitle_style.py` 派生，ASS 与花字同色。新增色系命名规范：key 小写英文+连字符、label「中文名（适用场景）」、颜色 `#rrggbb`，校验写入后 `--export-js` 同步 |
| `font_size.py` | **字号查询工具**：给尺寸（或给视频路径用 ffprobe 实测）返回档位、字号、字面高、下边距、单行容量。`python font_size.py 1280x768` / `--table` / `--scan 1280x768,1920x1080` / `--range 1000-1400` / `--video x.mp4` / `--json`；库调用 `pick(w,h)` / `pick_by_video(path)`。档位数值只读 `subtitle_style`，本文件不存字号 |
| `screen_size.py` | **画面尺寸阈值唯一口径（全局常量）**：短边分档线 `SHORT_EDGE_SMALL=800` / `SHORT_EDGE_MEDIUM=1200` / `SHORT_EDGE_LARGE=1800`，横屏竖屏共用同一条线；`short_edge(w,h)` / `is_landscape(w,h)` / `is_small_short_edge(w,h)`（短边 ≤800，含 768）/ `is_small_height(h)`（高 <800，含 768）。`fxai-title-card/cardkit.py::TIERS` 的 upto 与仙宫云贴片缩字号阈值均引用它，其它技能做短边/横屏小尺寸判断统一 import 本模块，阈值只在本模块维护 |
| `aigc_mark.py` | **所有最终交付视频的 AIGC 隐式标识**：`embed()` 写入 + `verify()` 回读验收 + 命令行验收门。字段规范见 `fxai-standard/scripts/load_std_spec.py 01`「成片品牌标识」 |
| `rework.py` | **返修/指定生成的公共判定**：`parse_shots()` 取 1 起场景号，`plan_mode()` 区分「指定场景(不连续) / 连续区间 / 续跑 / 整片」，`is_rework()` 判是否只重渲一段 |
| `rework_batch.py` | **返修编排器**：`--shots` 逐镜串行（无指定场景入口的技能用）；`--scenes` / `--start-index` / `--resume-from` 一次提交 |
| `deliver_check.py` | **交付前自检**：素材 ASCII 名 / 分段目录布局 / 页面图片绝对路径 / ffmpeg 收尾与滤镜顺序 / 成片命名与时长 / AIGC 标识 / 码率，一条命令跑完。函数清单见 01 册 |
| `env_guard.py` | 换机器/给客户装时的环境守卫：缺「凤希AI伴侣」打下载指引、缺 pip 小包自动补。**只在这两种场景读**：① 技能要在新机器上跑起来 ② 改安装引导文案/下载链接 |
| references/01-公共函数速查.md | 查它提供哪些函数：地址与代理 / HTTP / 环境守卫 / 口播文案 / 影调接缝 |
| references/02-依赖与改动影响.md | 查谁在依赖它、改公共函数会波及哪些技能 |
| references/03-ref路径速查.md | 传参考图前查 role / 关键字到服务端 rel 的映射 |
| references/04-等任务速查.md | 等后台任务、开机等 GPU 前查等法对照表与故障处置 |
| references/05-影调与接缝对齐.md | **拼段前段间跳色 / 画面发灰**：两道工序的原理、参数口径、参考数值、排障 |

`fxai_common.py` 是 fxai 全系列技能共用的底层模块。**它不是一个技能**——没有触发条件，智能体不会主动"调用"它；
它是被别的技能 `import` 的库。装包时它必须和各技能目录**同级**（所有依赖方都用 `../fxai-common` 相对路径找它）。

## 谁在依赖它

依赖清单见 references/02-依赖与改动影响.md。

## 它提供什么

函数清单见 references/01-公共函数速查.md，分七类：

### 地址与代理 / HTTP

见 01 册。

### 影调与接缝对齐（`video_tone.py`）

分段生成后拼成一条之前过两道工序：① 影调对齐（乘法增益，拉回参考色阶）
② 接缝对齐（加法平移，贴上一段末帧）。**顺序不得颠倒**，原理与口径见 05 册。 <!-- std:allow -->

```python
import video_tone
fixed = video_tone.align(段列表, outdir="tmp/tone")   # 返回等长同序的路径，直接拼
```

不依赖 ComfyUI、不占显存，可以单独重跑；校正量可忽略的段原样返回、不重编码。

### 环境守卫 / 口播文案

见 01 册。

### 交付视频编码（`video_encode.py`）

最终成片的总比特率与编码参数只从 `delivery_venc()` / `encode_delivery_2pass()` 取，
产线不各自写 `-b:v` / `-crf`；交付前跑 `assert_delivery_bitrate()` 验收。
函数清单见 01 册，规格与判据见 `fxai-standard/scripts/load_std_spec.py 12`。

### AIGC 标识：隐式元数据 + 显式角标（`aigc_mark.py`）

所有最终交付视频（成片 / 对比片 / 宣传样片）**显式角标与隐式元数据两样都要有**，本模块一处提供。

- **隐式**：封装时走 `embed(path, project, author=None)`（幂等，`-c copy` 不动画面），交付前逐个走
  `verify(path)`（`Label=1` 且字段齐全，缺键抛错）；命令行入口逐个验收并返回 0/1。
- **显式**：`make_mark_png(out_png=None, text=None, font_size=None)` 现生成右下角品牌角标 PNG
  （返回 `(png, 宽, 高)`，默认落系统临时目录），`mark_args(png)` 给 ffmpeg 输入参数，
  `overlay_filter(base_label, idx)` 给 `overlay=W-w-24:H-h-24:shortest=1` 滤镜片段。
  文案唯一来源 `brand.ai_mark_text`，位置/样式按规范固定，产线不另画一套、不硬编码品牌名。

规则正文与字段规范只写 `fxai-standard/scripts/load_std_spec.py 01`「成片品牌标识」，产线只调用。

### 返修/指定生成（`rework.py` + `rework_batch.py`）

三种跑法由 `rework.plan_mode()` 分开，别混：
- **指定场景(不连续)**：场景号 1 起且有缺口 → 写进生成控制器「指定场景序号」，**一次提交**按填写顺序逐场生成；短剧 CLI 走 `--scene`。
- **连续区间**：`start_index/end_index`（0 起）→ 一次提交；场景号连成一段也强制走这条通道。
- **续跑**：`resume_from`（0 起，与 `shot_progress` 的 `next_index` 同口径）→ 从断的那一镜继续向后。
- **整片**：三者都不给 → `start=0, end=-1`。
- 短剧统一走 `drama_pipeline.submit_rework()`：程序判跑法并硬拒互斥参数；模板映射链路缺线由 `build_workflow()` 拒绝提交。


## 公共约定：服务端接口唯一出口（跨技能唯一真相源）

所有发往服务端的请求一律走本包封装的自定义接口出口：`fxai-workflow/comfy_client.py`
与 `fxai-common/fxai_common.py`；接口名、路径、参数只从这两处取，业务脚本与执行代码
不自行拼接服务端路径、不自行发 HTTP 请求。封装出口清单与静态判据见 `api_guard.py`，
已接入 `check_standard.py` 与 `check_project_clean.py` 的硬门禁。规范正文见
`fxai-standard/scripts/load_std_spec.py 07`「本地环境边界」。

## 公共约定：等任务纪律（跨技能唯一真相源）

全技能长任务等法的唯一真相源；各技能 SKILL.md 内联条目只指向这里。

### 三类等待

三类等待的等法、界面无动静判定、云端冷却期与开机顺序见 `references/04-等任务速查.md`。

### 🔴 后台 Bash 任务：不得阻塞等待 <!-- std:allow -->

派后台任务后收到「仍在运行 / 你会被自动通知 / do NOT poll」类提示，
**立刻停止查询**，任务完成通知是唯一正确的结果获取路径。

- **`block=true` 只在预计剩余 ≤60 秒时用**（否则长时间零产出并吞掉完成通知）。
- **同一后台任务最多连查 1 次**。要看实时进度走 `progress.html` 面板（浏览器直连 WS，零token），
  别让 Agent 反复轮询。
- **长任务用「派子代理 + 后台跑 + 等通知」**，主线程同时处理其他工作；`block` 等同一个任务会把主线程和后台都堵死。

## 改这个文件的影响面

见 `references/02-依赖与改动影响.md`。

## 公共约定：参考图 ref 路径语义（代码层事实 + 指针）

所有用到人物 / 场景参考图的 fxai 技能（`fxai-short-drama` / `fxai-fourview-gen` / `fxai-scene-gen` /
`fxai-singing-mv` / `fxai-audio-video` 等）共用这一条 `ref` 规则。**路径格式、取值出口、
提交被拒的定位判据归 `fxai-standard/scripts/load_std_spec.py 10`**，本条只写代码层事实。

### 最小约束（打包不带 fxai-standard 时同样成立）

- `ref`（以及由角色 / 场景 `server_index` 推导出的参考图路径）一律填【服务端相对路径】
  `<子目录>/<文件名>`（如 `avatar/000.png`、`shortdrama_xjz/000.png`），直接喂给图像选择器节点
  （四视图节点147「图片列表」、Ref2VA 参考图列表），由服务端按 rel 读取。
  音频、视频同一形态，基准分别为 `fxai/audio/`、`fxai/video/`。
- 本机路径只作上传源与 ffmpeg 入参，不进节点输入；本机磁盘 ≠ 服务端磁盘，`ref` 不依赖本机有这张图。

### 解析（实现见 `fxai-workflow/comfy_client._role_ref`）

取值解析表见 references/03-ref路径速查.md。

### 自有形象

- 女主 / 男主等自有角色一律用全局头像库路径 `avatar/000.png` / `avatar/001.png`
  （即 `comfy_client.REF_WOMAN` / `REF_MAN`）。只传路径：服务端本来就有这份头像，
  上传 / 另存 / 重传到项目目录会变成「项目内的另一张脸」，锚脸即错位。
- 需要确认它存在时才查（`comfy_client._list_files('avatar')`），本机目录不作依据。

**确定本次要做什么之后，只读对应的那一两册，其余一律不读。**
