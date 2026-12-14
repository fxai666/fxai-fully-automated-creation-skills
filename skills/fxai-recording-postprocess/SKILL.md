---
name: fxai-recording-postprocess
description: 人为录制视频的后期处理一条链（降噪→转写字幕→烧字幕+封面+标识）。输入人录的无字幕视频（录屏/实操/教程/口播），一条命令出带字幕成片：先用 ffmpeg arnndn 压底噪，再用 whisper 带时间轴转写生成 SRT，最后复用视频后期处理技能烧字幕+角标+铺片头封面+写隐式 AIGC 标识。当用户说「把录的视频压一下杂音/给录屏加字幕出成片/录制视频后期/教程录完做后期/实操视频加字幕降噪」时使用。不做：不产生录制素材（→fxai-desktop-tutorial 管AI操作录制）、不生成封面图（有现成图就用，没有走后期技能约定）、不改分辨率帧率、不做超分上线版（→fxai-video-postprocess --template compliance）。
agent_created: true
---

# 录制视频后期处理

**一条链把人为录制的视频做成带字幕成片。** 编排现有能力，不重写任何实现：

```
录制视频(无字幕) → ① 降噪(ffmpeg arnndn)
                 → ② 转写(whisper 带时间轴 → 字幕.srt)
                 → ③ 成片(烧字幕+角标+封面+标识，复用 post_process 普通模板)
                 → 成片_<宽>x<高>_普通版.mp4
```

🔴 **降噪是直接调 ffmpeg，不走人声分离服务端**：复用 `fxai-vocal-separate` 的 `denoise_audio()`
（它内部就是 `ffmpeg -af aresample=48000,arnndn=m=model.rnnn:mix=1.0`，cwd 切到模型目录
绕盘符转义）。这里只借这个函数，不调 `separate_vocals()`、不上传、不占 GPU。

🔴 **定位边界（2026-12-13 用户定）**：本技能管「录完之后」的后期。
- 与 `fxai-desktop-tutorial` 分工：那个是 AI 驱动操作软件并录制；本技能接它产出的录像素材做后期。
- 与 `fxai-video-postprocess` 分工：那个输入「现成无字幕母版+现成 SRT」、面向短剧产线；
  本技能多两步——先把素材降噪、再从音轨转写 SRT，烧录环节仍交回那个技能。

## 本技能文件清单（先读这里，再决定读哪册）

| 文件 | 什么时候读 |
|---|---|
| `scripts/postprocess.py` | 入口：跑完整链；改编排步骤/断句规则/降噪参数时才读 |
| `references/01-工序与契约.md` | 每步输入输出契约、SRT 断句规则、跳过与复用、失败怎么办 |
| `references/02-验收与交付.md` | 验收清单、目录整洁、交付清单写法 |
| `references/03-分享声明文案模板.md` | 教学/实操/分享类作品开场声明的取用方式与口径摘要（全文在工作区 `软件教学\声明文案\`） |

**确定本次要做什么之后，只读对应的那一册，其余一律不读。**

## 直接开跑（最常用）

```bash
P=~/.workbuddy/skills/fxai-recording-postprocess/scripts/postprocess.py

# 整链：录屏 -> 降噪 -> 转写字幕 -> 成片
python -B "$P" "<项目>/录制母版.mp4" --project-dir "<项目>" --name "<项目名>"

# 有现成封面图：带上（跳过自动生图）
python -B "$P" "<项目>/录制母版.mp4" --project-dir "<项目>" --cover "<项目>/封面_横版.png"

# 已有 字幕.srt 只想补降噪+重烧：跳过转写
python -B "$P" "<项目>/录制母版.mp4" --skip-transcribe

# 已降噪素材只转写+烧录：跳过降噪
python -B "$P" "<项目>/录制母版.mp4" --skip-denoise

# 只看工序计划
python -B "$P" "<项目>/录制母版.mp4" --dry-run
```

产物落 `<项目目录>/`：`无字幕母版_降噪.mp4`（中间母版，供复用）、`字幕.srt`、
`成片_<宽>x<高>_普通版.mp4`（★交付）。尺寸/帧率取录屏实测，全程不改。

## 铁律速查（常驻）

1. 🔴 **降噪默认开、直接 ffmpeg**：复用 `denoise_audio()`（arnndn/RNNoise），
   不调人声分离模型、不上传服务端、不占 GPU。底噪重的用默认 `mix=1.0`，
   人声被削太狠降到 0.7~0.9（`--mix`）。
2. 🔴 **一步只推进一环，产物路径原样交下一环**：降噪母版 → 转写用它的音轨 → 成片用它当母版。
   转写必须在降噪音轨上做（识别更准）。
3. 🔴 **字幕 SRT 本技能产**：whisper 带时间轴 → 按标点断句、单条≤20字、最短0.9秒（01 册）。
   烧录不自写样式，交 `fxai-video-postprocess` 普通模板。
4. 🔴 **成片环节全复用**：烧字幕+角标+封面+交付编码+隐式标识一律走 `post_process.py`，
   本技能不另起一套、不改分辨率帧率、不上超分。
5. 🔴 **本机服务只走接口、启停权在人**：whisper 8185 探不通就报错提示人启动，
   不自行拉起；本机优先、线上兜底（`whisper_client` 自带逻辑）。
6. 🔴 **路径只走全局配置**（`fxai_global.json`）：ffmpeg/model/whisper/python 全从配置解析，
   文档与代码不写死盘符。产物只落当前工作区项目目录、同名覆盖。
7. 🔴 **封面不另生图**：有现成封面图就 `--cover` 传入复用；没有就走后期技能约定，
   不因为做后期现场生一张新图。
8. 🔴 **隐式标识最后写、必须回读**：交 `post_process.py` 完成（它内部 `aigc_mark.embed`+`verify`）；
   换音轨/重封装会冲掉标识，任何手工重封装后必须补回并回读。
9. 🔴 **交付前双检**：`check_project_clean.py --strict` 与 `fxai_project.py check` 退出码均 0；
   成片 ffmpeg 全片解码零报错、字幕抽样在画面、AIGC 标识 PASS。
10. 🔴 **一件事一个固定目录**：过程文件（`_audio.wav` 等）用完即删，交付目录只留
    母版/srt/成片/封面/清单，不留中间体与备份副本。

## 指针（跨技能依赖）

- 降噪函数与 RNNoise 模型位置 → `fxai-vocal-separate`（`separate_vocals.py` 的 `denoise_audio`；
  路径解析见其 `references/ffmpeg与模型位置.md`）。
- 语音转写（带时间轴/异步/本机优先）→ `fxai-whisper-transcribe`（`whisper_client.transcribe`）。
- 烧字幕+角标+封面+交付编码+隐式标识 → `fxai-video-postprocess`（普通模板 `post_process.py`，04 册）。
- 对外分享声明文案（教学视频片头/文章开头统一用）→ 全文在工作区 `软件教学\声明文案\`（唯一真身），
  本技能 `references/03-分享声明文案模板.md` 只留取用方式与口径摘要。
- 字幕配色档与公共默认 → `fxai-common/subtitle_style.py`。
- 规范体检/技能结构 → `fxai-standard`（`references/03-技能结构规范.md`）。

## 项目清单（页面按它显示进度）

```bash
P=~/.workbuddy/skills/fxai-standard/scripts/fxai_project.py
python "$P" init  "<项目>" --title <名称> --category other --skill fxai-recording-postprocess
python "$P" stage "<项目>" --video 3 --image 1
python "$P" memory "<项目>" --add "<一条结论>" --tag 决策
```
