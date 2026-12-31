# MiniMax H3 纯配音规范

## 方法定位

文本转语音的第三种方法，与 CosyVoice3 / Qwen3-TTS 并列；走 ComfyUI `MiniMax H3` 工作流，只出音频，不生成画面。

API 工作流：`fxai-workflow/tts-minimax-h3-api.json`（`resolve_wf("tts", "minimax-h3")`，28 节点）。由 UI 版导出后展平 SetNode/GetNode，并去掉音频管理器、信息公示中心、角色管理器、预览等界面独立节点，只保留生成链；自动关机节点保持关闭态作为终端触发，保证「音频合并保存」执行并上报结果。
调用入口：`fxai-voiceover/scripts/tts_h3.py`。

## 音频去噪

去噪复用 `fxai-vocal-separate` 的 `denoise_audio()`（ffmpeg `arnndn` / RNNoise；模型取全局配置 `rnnn_model` 或 ffmpeg 同目录 `model.rnnn`），提供两种用法：

- **独立节点** `FxAiAudioDenoise`（「音频去噪」）：输入 `音频`、`混合比例`（默认 1.0，人声削太狠降到 0.7~0.9）、`启用`（默认 True），供任意音频链单独调用；本工作流未连线使用。
- **合并节点内置开关** `FxAiAudioMerge`（「音频合并」）：`音频去噪`（BOOLEAN，默认 **关闭**）、`去噪混合比例`（FLOAT，默认 1.0）。开启后在合并完成后统一做一次去噪，并保持 `目标采样率`。在本工作流（`MiniMax无限时长配音.json` 与 `tts-minimax-h3-api.json`）里该开关默认 **打开**。

## 提示词六段式

六个主标题固定英文、带冒号，段内极简，只罗列台词与必要锁定项：

```
subject_definitions:
<Subject 1> 是 <Picture 1> 中的女子。
<Subject 2> 是 <Picture 2> 中的男子。
<Subject 3> 是 <Picture 3> 中的场景。
<Audio 1> 是 <Subject 1> (S2) 的参考音色。
<Audio 2> 是 <Subject 2> (S1) 的参考音色。

summary:
[reference generation + audio reference] <Subject 1> 和 <Subject 2> 在场景里对话。

retention_analysis:
<Subject 1> (appears in [Shot 1]): fully_preserved
<Subject 2> (appears in [Shot 1]): fully_preserved
<Subject 3> (appears in [Shot 1]): fully_preserved
<Audio 1>: reference - <Subject 1> 的说话音色参照 <Audio 1>，不复制原始信号。
<Audio 2>: reference - <Subject 2> 的说话音色参照 <Audio 2>，不复制原始信号。

detailed_description:
[Shot 1] 近景镜头，<Subject 1> 和 <Subject 2> 两人同框。
00:00.000-00:05.577, <Subject 1> (S1) 说：<d>[Chinese]…</d>。

overall_soundscape:
无

non_diegetic_music:
无
```

- `subject_definitions` 里 `<Subject N>` 按素材顺序对应 `<Picture N>`，`<Audio N>` 与之一一对应；`(Sx)` 是说话人编号，默认女主 `S2`、男主 `S1`，可在音色配置里用 `sid` 固定。
- `summary` 前缀固定 `[reference generation + audio reference]`，内容固定 `<Subject 1> 和 <Subject 2> 在场景里对话。`
- `retention_analysis` 主体行只写 `fully_preserved`，不附外观描述；音色参考行用 `reference`。
- `detailed_description` 只写 `[Shot 1] 近景镜头，<Subject 1> 和 <Subject 2> 两人同框。` 一句 + 台词行，不编排动作、机位、画面变化；三段必须统一。
- 台词的 `<d>[Chinese]…</d>。` 保留中文原话；`</d>` 后紧跟句号。
- 六段之间空一行，`overall_soundscape` 与 `non_diegetic_music` 都写 `无`。

## 字数与语速

- 正常语速 **5.2 字/秒**，可在 `--speed` 覆写。
- 字数只计 `[\u4e00-\u9fff0-9A-Za-z]`，不含标点；每句累计字数 ÷ 语速得时间码 `MM:SS.mmm`。
- 每段时长 = 该段总字数 ÷ 语速，写入 `lines_data` 的时长字段。
- 默认时间段格式 `起-止, <Subject N> (Sx) 说：<d>[Chinese]…</d>。`；`--time-format at` 可切 `At 起点, …` 对照测试。

## 语气词

台词前面可以自然带语气词（如「哎，」「嗯，」「呀，」「诶，」「行，」），直接写进 `<d>` 内，按正常语速计入字数并参与时间码计算；`说：` 前只留角色标签，`<d>` 内只写台词。

实际效果在界面实测后持续回填到本节：记录哪些语气词自然、哪些会被吞音或抢拍，以及对应的字数/时长修正。

## 调用

```
python scripts/tts_h3.py --script 台词.txt --dry-run
python scripts/tts_h3.py --script 台词.txt --speakers 音色配置.json --speed 5.2
python scripts/tts_h3.py --script 台词.txt --time-format at
```

台词文本格式：空行分镜，镜内每行 `角色：台词`。音色配置默认为女主 / 男主，可指定 `sid` 固定说话人编号。
