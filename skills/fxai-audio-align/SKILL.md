---
name: fxai-audio-align
description: (音频字幕对齐) 把音频对齐成带时间轴的字幕。当用户说“音频字幕对齐 / 人声对齐 / 音频转字幕 / 给音频配时间轴字幕 / 逐字对齐”时使用。输入音频+歌词，人声分离→whisper 时间轴→按字对齐→产出 字幕.srt/ass + 歌词时间轴.json + 歌词.md。供 MV/剧情MV/口播/短剧复用，不重写对齐算法。；不做：不生成音乐、不生成视频、不改画面、不烧录到视频（烧录归 fxai-lyric-subtitle / 视频后期）。
agent_created: true
---

# 音频字幕对齐（fxai-audio-align）

## 本技能文件清单（先读这里，再决定读哪册）

| 文件 | 什么时候读 |
|------|-----------|
| `SKILL.md` | 本文件：职责边界 / 两种用法 / 铁律速查 |
| `audio_align.py` | 唯一入口：`align()` 通用核心 + `run_song()` 任务链模式；改行为才读 |
| `scripts/load_fxai-audio-align_spec.py 01` | 查对齐算法出处、内核依赖、与口播/短剧/字幕技能的分工时 |

**确定要做什么后，只读对应那一册，其余不读。**

## 定位：一个动作、三处复用

把「音频 + 歌词 → 带时间轴字幕」这件事做成公共能力。MV/剧情MV、口播、短剧各有自己的**外壳**，但底层对齐算法全包共用这一份——本技能是 MV 这套对齐编排的真相源。

| 场景 | 外壳（不动） | 对齐强度 | 与本技能关系 |
|---|---|---|---|
| MV / 剧情MV | `fxai-story-mv` 任务链 | 最重（人声分离+多段+按字校准+VAD+门禁） | **直接调本技能**（`--song` 模式） |
| 口播 / 录制 | `fxai-recording-postprocess` | 最轻（真人语音清晰，whisper 直出） | 保留自有逻辑；共享底层转写 |
| 短剧 | `fxai-short-drama/gen_subtitle_aligned.py` | 中（whisper 取时间、台词替换） | 保留自有逻辑；共享唯一对齐算法 |
| 视频加字幕/烧录 | `fxai-lyric-subtitle` | 成片加工 | 唯一逐字算法 `align_chars_monotonic` 归它，本技能调用不复制 |

## 直接开跑

```bash
# ① MV / 剧情MV 任务链模式（读项目上下文，保留 H3 分段时间轴）
python audio_align.py --song=<歌名>

# ② 通用模式（任意场景：音频 + 歌词文本 + 输出目录）
python audio_align.py --audio <音频.wav> --lyrics <歌词.txt> --out-dir <目录> \
    --width 1280 --height 720
```

**产物**（落 `out-dir`）：`字幕.srt`、`字幕.ass`、`歌词时间轴.json`、`歌词.md`
**中间产物**：`_transcript*.md`、`_vocal_spans.json`、`_字幕核定.json`、`人声.wav`

## 铁律速查（常驻）

1. 🔴 **职责唯一**：只做音频→带时间轴字幕。不生成音乐、不生成视频、不烧字幕、不改画面。
2. 🔴 **算法不重写**：逐字对齐调 `fxai-lyric-subtitle.align_chars_monotonic`（经 `lyric_charalign.py`）；人声分离调 `fxai-vocal-separate`；转写调 `fxai-whisper-transcribe`。三者都是服务接口，不起本地进程。
3. 🔴 **字幕只识别一次**：时间轴一次产出，成片阶段直接复用 `字幕.ass`；仅错字/偏移才 `--regen-subtitle` 重跑。
4. 🔴 **人声纯度门禁**：识别必须跑在「分离+去噪」的纯人声上；未分离就 FAIL（`--allow-mixed-audio` 显式豁免；通用模式 `--no-vocal-sep` 表明音频本就是纯人声）。
5. 🔴 **字幕核定门禁**：`subtitle_gate.evaluate` 三道核定 + 人声纯度 + 画布一致，FAIL 即抛错（`--allow-sub-fail` 才放行，且留报告）。
6. 🔴 **资源走服务端接口**：音频相对路径 `<子目录>/<文件名>`，人声分离/转写产物经接口下载；本机服务只发 HTTP、不代管启停。
7. 🔴 **单一真相源**：对齐内核只在本技能根目录（`lyrics_align.py` / `subtitle_gate.py` / `lyric_charalign.py`）；`fxai-singing-mv` 同名文件是兼容转发 shim，不得在其上改逻辑。 <!-- std:allow -->
