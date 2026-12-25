# 09 · 音乐生成 · MiniMax Music 3（独唱与可控对唱）

> 何时读：用 MiniMax Music 3（`minimax3`）出歌时。**支持独唱，也支持可控对唱**；按 `制作.json.music_model` 决定，非按人数默认。
> 本册只讲 M3 自己的格式与规则。

## 一、定位

| | |
|---|---|
| 模型 | `minimax_music3_*`（8B 全局 LLM + 0.6B 局部 LLM + 2.4B Flow Matching，本地 ComfyUI） |
| 工作流 | `fxai-workflow/music-minimax3-api.json` |
| 默认场景 | **对唱**（多人歌）——M3 是唯一能出**可控对唱**的模型 |
| 输出 | 32kHz 16-bit 立体声 wav |
| 时长 | 上限 300s（5 分钟），模型可在歌词唱完后提前结束 |

## 二、两个输入：`caption` + `lyrics`

**caption 管「怎么唱」，lyrics 管「唱什么」，两者不混写。**

> 写 caption 前先查风格词库：`fxai-music-style-dict` 的 `style_dict.py find --vocal duet --style mandopop`，取一张官方卡片（`show <ID>`）作骨架，再按本曲改词。对唱一律先 `--vocal duet` 筛。

### 2.1 Caption = 三段式结构化描述（固定三个标题、按顺序，约 300–500 字）

| 段 | 写什么 |
|---|---|
| **Global Metadata** | 流派/子流派、BPM、调性音阶（只在确实想要时写）、情绪弧线、场景意象、混音气质 |
| **Vocal Details** | **人声性别与音色（必写！不写会漂成纯音乐）**、演唱方式（逐段）、和声/伴唱、人声 FX |
| **Arrangement** | 当成**时间线**写：什么乐器从头到尾锚定、什么中途进/退，逐段的律动与强度变化 |

对唱的 Vocal Details 按**官方四子项模板**写（来源：官方 `music-caption-rewriter` 的 duet 模板如 `mandopop-ballad_0003.txt`）：`Vocal Gender & Timbre` / `Vocal Style` / `Harmony/Backing Vocals` / `Vocal FX` 四个子项各占一行。开头用 `Singer A (Male) and Singer B (Female)` 绑定两位歌手性别与音色；**分工写在 `Vocal Style` 那段自然语言里**（如 "alternate lead lines in the verses, merge in the choruses"），不逐段列归属表、不写另一声部静默。判据见第三节门禁。

### 2.2 Lyrics = 英文段落标签 + 歌词（**标签独占一行**）

可用标签（14 种）：

```
[Intro] [Verse] [Pre-Chorus] [Chorus] [Post-Chorus] [Hook]
[Bridge] [Build Up] [Instrumental] [Solo] [Break] [Interlude] [Drop] [Outro]
```

三条硬规则：

1. **标签必须单独占一行**——写成 `[Verse] 你画远山` 会**静默丢弃同一行的歌词**。
2. **标签是唯一的结构指令**；歌词正文只负责内容与情绪，别在歌词里写「（男）」「（女）」——会被**当歌词唱出来**。
3. **想让副歌重复就再写一遍歌词**，只重复标签不重复歌词无效。

## 三、对唱分工门禁（**提交生成前必跑**）

```bash
python music3_duet_gate.py <歌词单.md>     # 退出码 0 通过 / 1 拦截
```

门禁直接读歌词单里送模的 lyrics 与 Vocal Details 两块来判，不查中间表。判据表：

| 检查对象 | 判据 | 命中处置 |
|---|---|---|
| lyrics 段落 | 只准官方结构标签（白名单 14 类），标签独占一行、可带数字编号 | 改写为白名单标签 |
| lyrics 正文 | 不得出现人声标签（`[male vocal]` / `[duet]` 等）、演唱者标记（`男：` / `（女）`）、标签带 `Male/Female` 后缀 | 删标签，分工移入 Vocal Details | <!-- std:allow -->
| Vocal Details | 官方四子项齐备：`Vocal Gender & Timbre` / `Vocal Style` / `Harmony/Backing Vocals` / `Vocal FX`（中英标题皆认） | 补齐缺项 |
| Vocal Details | 开头用 `Singer A (Male)` / `Singer B (Female)` 绑定两歌手性别（须同时有 male 与 female 绑定）；分工写进 `Vocal Style` 自然语言 | 补性别绑定、把分工写进 Vocal Style |
| Vocal Details | 只写正面配置，不得写另一声部静默（静默 / 沉默 / silent / muted 等）；**不逐段列归属表** | 删静默句与逐段表 | <!-- std:allow -->

> 判据来源是官方 duet 模板实证，不是社区实测。旧口径「逐段归属表 + 禁 Singer A/B + 禁静默」里只有「禁静默」是对的，前两条已废弃。

**声部归属是引导式，不是硬保证**：结构合规只保证送模格式正确，不保证模型逐段照唱。生成后用 f0 验证实际人声，以实际音频为准回填 `- sing:`（见 `07-双人对唱.md` 第四、五节）。比例不理想换 `seed` 重抽（M3 非确定性）。

### 与分镜模板的关系

- 对唱歌 → 分镜用【对唱模板】（`n_chars>1`），带 `- sing:` 字段。
- 演唱者分工写在两处：`歌曲.md` 的 `## 对唱分工`（给人看）+ `分镜剧本.md` 的 `- sing:`（给机器用）。
- `act` 只写非演唱的肢体与互动；演唱由 `sing` 统一驱动。

## 四、时长

`制作.json` 的 `music_duration`（秒，上限 300）→ 占位符 `fxai_music_duration` → 节点 54 的 `max_duration`。

- 它是**上限不是目标**：歌词唱完模型会自己收尾，写大了不会硬撑。
- 写小会截断歌曲，**宁大勿小**（默认 300）。 <!-- std:allow -->

## 五、工作流与占位符（维护用）

节点构成（API 格式）：

| 节点 | class_type | 关键参数 |
|---|---|---|
| 44 | `UNETLoader` | `minimax_music3_dit_fp32.safetensors`（备选 fp16 更省显存） |
| 45 | `CLIPLoader` | `minimax_music3_text_encoder_pruned_int8_convrot.safetensors`，**`type` 必须为 `minimax`** |
| 46 | `VAELoader` | `minimax_music3_dav.safetensors` |
| 54 | `MiniMaxMusic3TextEncode` | `caption` / `lyrics` / `seed` / `max_duration` / `cfg_scale` 1.7 / `top_k` 50 |
| 48 | `EmptyMiniMaxMusic3LatentAudio` | `seconds` **必须链到 54 的输出 1**（写死会断链） |
| 47 | `ConditioningZeroOut` | 接 54 作 negative |
| 49 | `KSampler` | steps 30 / cfg 1.7 / `euler` / `simple` / denoise 1 |
| 52 | `VAEDecodeAudioTiled` | `tile_size` 1536 / `overlap` 64（长曲低显存用） |
| 56 | `FxAiAudioManager` | `目录` 固定 `音乐生成` |
| 51 / 58 | `SeedNode` / `FxAiCleanGpu` | 种子 / 收尾清显存 |

模型文件放位（Comfy-Org 重打包版）：

```
ComfyUI/models/diffusion_models/minimax_music3_dit_fp32.safetensors   （或 _fp16）
ComfyUI/models/text_encoders/minimax_music3_text_encoder_pruned_int8_convrot.safetensors
ComfyUI/models/vae/minimax_music3_dav.safetensors
```

占位符：

| 占位符 | 落在哪 | 类型 |
|---|---|---|
| `fxai_prompt` | 54 `caption` | string |
| `fxai_lyrics` | 54 `lyrics` | string |
| `fxai_seed` | 51 `seed` | 数字（<1 自动随机） |
| `fxai_music_duration` | 54 `max_duration` | **非字符串**（裸数字） |

`fxai_music_duration` 已在 `nodeconfig.json` 的 `placeholders`（integer，默认 300）与 `non_string_placeholders` 里登记——**新增占位符两处都要登记**，否则要么报「缺必填」要么被插成带引号的字符串（`max_duration` 是 FLOAT，**必须裸插**）。

注册：`WORKFLOWS["music"]["minimax3"] = "music-minimax3-api.json"`；校验走 `WF_SPECS["music"]["any_of"]` 的第 2 个分支。

## 六、调用

```python
from mv_pipeline import gen_music
dst, rel = gen_music(caption, lyrics, duration=300, model="minimax3",
                     tag="mm3_xxx", timeout=5400)
```

`model=None` 时读 `制作.json.music_model`；缺省 yue2。

## 七、常见故障

| 现象 | 原因 / 处置 |
|---|---|
| 提交被拒 `bad_linked_input` | `max_duration` 被插成带引号字符串 → 把 `fxai_music_duration` 加进 `non_string_placeholders` |
| 生成出来是纯音乐（没人声） | Caption 的 **Vocal Details 没写人声性别**——官方明确这是头号原因 |
| 人声漂移 / 对唱没出来 | 换 `seed` 重抽；把段落级分工在 Vocal Details 里写得更死；以 f0 为准回填 `- sing:` |
| 显存不足 / OOM | 44 节点换 `minimax_music3_dit_fp16.safetensors`；52 节点保持 `tiled` 分块解码 |
| 时长比 `music_duration` 短 | 正常——它是**上限**，歌词唱完模型会自行收尾 |
