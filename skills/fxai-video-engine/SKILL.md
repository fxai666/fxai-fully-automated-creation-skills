---
name: fxai-video-engine
description: 视频执行引擎（**公共目录，不是可单独触发的创作技能，没有独立产出**）。把各视频任务链内部的执行体封装成 prompt / assets / render / audio / finish 五个黑盒签名方法，按模型与表达方式分发到唯一真相源实现：H3 提示词转换与渲染、内置台词与外置语音两条声音路线、外置音频对齐复用 MV 的 fxai-audio-align 内核、后期成片复用 fxai-video-postprocess。当需要知道「任务链内部怎样统一调执行工具、换模型改哪、外置语音怎么接」时使用；由 fxai-ad-video / fxai-short-drama / fxai-story-mv / fxai-singing-mv 的 task_entry.py 调用，不定义任务链、不做创意策划。
---

# 视频执行引擎

任务链（环节名、顺序、门禁）仍归各产线自有 `任务链.json`；本层只收口**任务链内部 `run` 调什么**。
各产线 `task_entry.py` 的 `TASKS[...]["run"]` 调本层签名方法，实现收口到唯一真相源。

## 五个签名方法

| 方法 | 参数 | 分发依据 | 唯一实现 |
|---|---|---|---|
| `prompt` | `model` | 模型 | H3 → `fxai-h3-video-prompt/scripts/h3_prompt_operator.py` |
| `assets` | `kind` | 素材类型 | role/scene/prop → `fxai-fourview-gen` / `fxai-scene-gen` |
| `render` | `model` | 模型 | H3 → `fxai-short-drama/drama_pipeline.py` |
| `audio` | `expression` + `action` | 两种声音表达方式 | 内置台词 → 台词音源模块；外置语音 `auto` 自动分流 `tts`（`voice_gen.py`）或 `align`（`fxai-audio-align`，与 MV 同内核） |
| `finish` | `stage` | 后期阶段 | `fxai-video-postprocess/scripts/post_process.py` |

表达方式只有两种：`内置台词`（镜内人物对白）与 `外置语音`（画外旁白/配音，画面只做演绎）。
H3 只是模型之一；换模型只改注册表，任务链与上游资产准备不动。

## 文件清单（只读对应的那一册，其余一律不读）

| 文件 | 什么时候读 |
|---|---|
| `scripts/engine_data.py` | 查模型注册表、表达方式分发表、素材与后期阶段表，或新增模型适配器时读 |
| `scripts/video_engine.py` | 改签名方法、分发逻辑、参数校验或调用方式时读 |
| `SKILL.md` | 判断本层边界与五个方法用途时读 |

规范正文内置在 `engine_data.py` 的 `DOCS`，用 `python video_engine.py spec 01|02|03|04` 按需取用，其余一律不读。

## 调用

```bash
E=~/.workbuddy/skills/fxai-video-engine/scripts/video_engine.py

python "$E" list
python "$E" plan prompt "<项目>" --model H3          # 验签：只打印解析结果
python "$E" prompt "<项目>" --model H3               # 等价 --apply
python "$E" assets "<项目>" --kind role -- --song=<歌名>
python "$E" render "<项目>" --model H3 -- --lines-data <shots.json>
python "$E" audio "<项目>" --expression 外置语音                 # auto：已有音频+文本走 align，仅有文本走 tts
python "$E" audio "<项目>" --expression 外置语音 --action align --audio-type vocal
python "$E" audio "<项目>" --expression 外置语音 --action tts
python "$E" audio "<项目>" --expression 内置台词
python "$E" finish "<项目>" --stage merge-audio
```

Python 侧：`import video_engine; video_engine.call("render", project, model="H3", extra=[...])`。

## 铁律

1. 🔴 **任务链不动**：不改任何 `任务链.json` 的环节名与顺序，只改 `task_entry.py` 内部 `run` 的指向。
2. 🔴 **未知即报错**：未知 model / expression / kind / stage 退出码 2，不静默兜底、不拿相似能力凑数。
3. 🔴 **两种表达方式分流**：外置语音的音频对齐统一走 `fxai-audio-align`（与 MV 同一内核），不另写对齐；未接通的表达方式显式报错。
4. 🔴 **模型只影响两处**：提示词转换与渲染工作流按模型分发，资产与后期不随模型变。
5. 🔴 **新增模型只改注册表**：在 `engine_data.py::MODELS` 加一项提示词转换与渲染实现，不动任务链与上游分镜。
