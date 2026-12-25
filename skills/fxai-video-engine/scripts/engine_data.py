# -*- coding: utf-8 -*-
"""视频执行引擎 · 规范与适配器注册表（唯一真相源）。

只管「任务链内部的具体执行体」如何按参数分发到唯一实现；
不定义任务链环节、不改任务链.json、不做创意策划或需求澄清。
"""

ENGINE_DOC = """# 01 · 定位与边界

视频执行引擎是所有视频产线共用的**执行工具层**，位于任务链环节的 `run` 内部。

- 任务链（各环节名称、顺序、门禁）仍由各产线自有 `任务链.json` 定义，本层不改。
- 各产线 `task_entry.py` 的 `TASKS[...]["run"]` 只需调用本层签名方法，不再各写一套实现。
- 同一件事只有一个真相源实现：本层负责按 (model, expression, kind, stage) 分发到对应唯一实现。
- H3 只是模型之一；换模型时只改本层注册表，任务链与上游资产准备不动。

## 五个签名方法

| 方法 | 签名 | 职责 | 唯一实现按什么选 |
|---|---|---|---|
| `prompt` | `prompt(project, model)` | 把前面准备好的分镜/表演/素材信息转成所选模型可识别的提示词格式 | model |
| `assets` | `assets(project, kind)` | 角色 / 场景 / 道具参考图生成 | kind |
| `render` | `render(project, model)` | 按模型工作流批量渲染镜头并落母版 | model |
| `audio` | `audio(project, expression)` | 声音执行层：两种表达方式分派 | expression |
| `finish` | `finish(project, stage)` | 混音 / 烧字幕 / 封面 / 成片 / 标识 | stage |

## 硬规矩

1. 未知 model / expression / kind / stage 直接报退出码 2，不静默兜底、不拿相似能力凑数。
2. 表达方式只有两种：`内置台词`（镜内人物对白）与 `外置语音`（画外旁白/配音，画面只做演绎）。
3. `外置语音` 的音频对齐统一复用 `fxai-audio-align` 内核，与 MV 同一套算法，不另写对齐。
4. 模型适配只对「提示词转换 + 渲染工作流」两处按模型分发；资产与后期不随模型变。
5. 执行前可用 `plan` 打印解析结果验签，真实执行一律走 `call` / CLI，日志打印实际命令。
"""

MODEL_DOC = """# 02 · 模型适配器注册表

模型只影响两处：`prompt`（提示词转换）与 `render`（工作流与提交器）。
新增模型时只在本表加一项适配器，并在 `fxai-video-engine/scripts/engine_data.py` 的 `MODELS` 登记，
不需要改任何任务链定义或上游分镜文件。

| 模型 | 提示词转换模块 | 渲染实现 | 工作流模板 | 格式门禁 |
|---|---|---|---|---|
| H3 | `fxai-h3-video-prompt/scripts/h3_prompt_operator.py` | `fxai-short-drama/drama_pipeline.py` | `shortdrama-minimax-filmdrama-api.json` | `h3_format_gate.py` 六段式 |

约定：
- 提示词转换模块的输入是「已定稿分镜 + 人物/表演/道具/场景清单」，输出是该模型可识别的提示词文件；
  转换时按模型自己的词表与规范转译，不把上游创作语言直接塞给模型。
- 渲染实现提供 `build_workflow` 与 `submit_workflow`，并统一经 `fxai-workflow/comfy_client.py` 提交；
  GPU 提交前门禁、显存自愈、服务端目录白名单都随 `comfy_client.py` 生效。
"""

EXPRESSION_DOC = """# 03 · 两种声音表达方式与音频对齐

所有视频只有两种声音关系，与产线无关：

| 表达方式 | 声音从哪来 | audio 方法调到 | 与视频工作流的关系 |
|---|---|---|---|
| `内置台词` | 镜内人物开口，先出逐句台词音源与台词真值 | 分角色台词音源模块（当前 `ad_drama_voice.py`），写 `配音时间码.json` | 台词音源作 H3 `<Audio>` 参考，音频模式 `系统生成` 或 `音色参考` |
| `外置语音` | 画外旁白/配音，画面只做演绎 | `--action auto`（默认）按项目产物自动分流；显式 `tts` → `fxai-voiceover/voice_gen.py`；显式 `align` → `fxai-audio-align/audio_align.py` | 不把音频塞进视频工作流，后期 `merge-audio` 合成 |

`外置语音` 三个动作不可混用：`auto` 自动判（已有音频+文本 → `align`，仅有文本 → `tts`，两者皆无明确报错）；文本尚无音频时用 `tts` 生成旁白；外置音频已提供时用 `align` 与文本对齐（与 MV 同一内核）。目前广告片（解说式）与短剧（解说/配音短剧）两条产线均已接通。

`外置语音` 的对齐口径与 MV 完全一致：
- 输入 `音频.wav + 台词/旁白文本`，产出 `字幕.srt` / `字幕.ass` / `歌词时间轴.json`；
- 对齐内核唯一真相源是 `fxai-lyric-subtitle` 的 `align_chars_monotonic`；
- 音频类型 `music`（先人声分离再对齐）或 `vocal`（纯人声跳过分离）由参数指定。

未在目标产线接通的表达方式必须显式报错，不许降级成另一种。

**边界**：本册只管 `audio` 执行（生成/对齐），不向分镜与提示词环节供规范。
外置语音下的分镜与提示词与 MV 走同一套 H3 标准规范与视频生成底座：提示词只写画面
与运镜，不写 `<d>` 台词声、不另行设计音轨，声音由后期 `merge-audio` 合成；
声音执行与对齐口径只在后期环节由本册供给。

## 原音频驱动唇形同步的归属（与两种表达方式正交）

H3 08 册《单发声者音频驱动唇形同步规范》是「原音频波形驱动人物开口」的模型级规范
（`audio_driven`：`sing` / `speak`），**只适用于**：

| 产线 | 模式 | 唇形驱动 |
|---|---|---|
| 数字人口播 `fxai-digital-human-video` | `kind="speak"`、原音频 `fully_copy` | 唯一发声者 `(S1)` 唇形逐字跟随口播音频 |
| 演唱式 MV `fxai-singing-mv` | `story_mode=false`、profile `audio_driven` | 唯一歌手 `(S1)` 唇形逐字跟随歌声波形 |

其余产线一律不套 08 册、不做原音频驱动唇形同步：
- `外置语音`（解说/配音广告、解说/配音短剧、剧情 MV）：走 H3 `narrative` profile，
  画面只做演绎，不写唇形/口型同步、不写 `<d>` 台词声、不另行设计音轨，
  声音在后期 `merge-audio` 合成；
- `内置台词`（剧情广告、短剧/情景剧）：镜内人物开口走 `<d>` 台词块 + 系统生成音频
  与台词时间码，不是 08 册的 `fully_copy` 原音频复用口径。

H3 只是模型之一；换模型时按该模型自己的唇形/配音规范转换，不把 08 册当成全产线通用规则。
"""

ASSET_FINISH_DOC = """# 04 · 素材与后期分发

## 素材图（assets）

| kind | 唯一实现 |
|---|---|
| `role` | `fxai-fourview-gen/gen_role.py` |
| `scene` | `fxai-scene-gen/gen_scene.py` |
| `prop` | `fxai-scene-gen/gen_prop.py` |

`assets <项目> --kind <kind> -- <透传参数>`：项目目录由执行 cwd 提供，`--` 之后的参数原样透传给底层脚本。

## 后期成片（finish）

统一分发到 `fxai-video-postprocess/scripts/post_process.py --stage <stage>`：

`strip-audio` / `gen-sfx` / `merge-audio` / `review-auto` / `review-confirm` /
`burn-subtitle` / `merge-audio-preview` / `burn-subtitle-preview` / `cover` / `finalize`
以及各阶段对应的 `-gate` 阶段。

编码、尺寸、AIGC 隐式标识与帧数验收统一走 `fxai-common` 与 `fxai-standard`。

## 迁移边界（不拿相似能力凑数）

- 剧情 MV `story_post.py`（花字叠层/封面段/片头段等 42+ 定制阶段）与演唱式 MV `singing_node.py` 是各自定制后期，保留其唯一实现，不迁到通用 `finish`。
- 广告 `ad_assemble.py`、剧情 MV `story_render_shortdrama.py`、广告剧情式 `ad_drama_video.py` 等含业务编排的脚本保留外层编排，仅其内部公共动作按本层签名委托。
- 短剧 `task_entry.py` 的创作环节 `run` 由模型按 spec 驱动（为空）；外置语音下 `post` 的 `run` 调本层 `audio --expression 外置语音` 完成旁白生成/对齐。
"""

MODELS = {
    "H3": {
        "prompt": ("fxai-h3-video-prompt", "scripts", "h3_prompt_operator.py"),
        "render": ("fxai-short-drama", "drama_pipeline.py"),
        "audio_mode": "系统生成",
        "workflow": "shortdrama-minimax-filmdrama-api.json",
        "gate": "h3_format_gate.py",
    },
}

EXPRESSIONS = {
    "内置台词": {
        "audio": ("fxai-ad-video", "scripts", "ad_drama_voice.py"),
        "audio_mode": "系统生成",
        "needs_voice_gen": True,
    },
    "外置语音": {
        "audio": ("fxai-audio-align", "audio_align.py"),
        "audio_mode": "",
        "needs_voice_gen": False,
    },
}

ASSETS = {
    "role": ("fxai-fourview-gen", "gen_role.py"),
    "scene": ("fxai-scene-gen", "gen_scene.py"),
    "prop": ("fxai-scene-gen", "gen_prop.py"),
}

FINISH_STAGES = (
    "strip-audio", "strip-audio-gate", "gen-sfx", "gen-sfx-gate",
    "merge-audio", "merge-audio-gate", "review-auto", "review-confirm",
    "review-gate", "burn-subtitle", "burn-subtitle-gate",
    "merge-audio-preview", "burn-subtitle-preview", "cover", "cover-gate",
    "finalize", "finalize-gate",
)

METHODS = ("prompt", "assets", "render", "audio", "finish")

DOCS = {
    "01": ENGINE_DOC,
    "02": MODEL_DOC,
    "03": EXPRESSION_DOC,
    "04": ASSET_FINISH_DOC,
}
