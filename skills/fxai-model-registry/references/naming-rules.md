# 模型 / LoRA 命名规范

## 总原则

文件名 = 逻辑名。去掉上游作者名与发布版本号，保留**变体**和**规格标识**。换版覆盖同名，查版本一律看 sha256。

## 要去掉

- 上游作者 / 团队名：`Sweetsmile`、`T8star-Aix`、`RunningHub`、`rh-` 前缀等。
- 发布版本号：`v1.0`、`V2`、`_r64`（rank 属于规格时可保留为 `r64`，看上下文）。
- 底座代号：`b25-49`（若已由分册归属表达）。
- 冗余分隔与大小写混乱：统一小写 + 下划线。

## 要保留（规格标识）

- 精度：`bf16` / `fp16` / `fp8` / `f32`。
- 量化格式：`int8_convrot` / `nvfp4_awq` / `fp8_scaled`。
- 步数：`8step` / `4step` / `10step`。
- 分辨率：`768p` / `480p`（仅当该模型限定分辨率时）。
- 变体：`flash` / `pruned` / `turbo` / `conservative` / `int8`。
- 架构/规模：`3b` / `22b` / `r32`。

## 词序

`模型名_变体_规格_精度`，例如：

- `ace_music_v1_flash_int8_convrot.safetensors` → `ace_music_flash_int8_convrot.safetensors`
- `minimax_h3_hybrid_b25_49-SweetsmileV2-bf16.safetensors` → `minimax_h3_hybrid_turbo_10step_bf16.safetensors`
- YuE2 系列：`yue2_3b_int8_convrot.safetensors`（保留 `3b` 规模）

## 例外

底座文件若已在现役工作流中广泛使用且改名成本大，可保留逻辑名，但必须在分册条目的 `former_names` 里写清真实身份来源，并在 `note` 标明"名字带 X 实为 Y"。例：`minimax_h3_singularity_ref2va_int8.safetensors` 实为 Hybrid FL2VA/REF2VA b25-49。

## 落点

按用途放对文件夹，别放错册：

- 视频/图像底座 → `models/diffusion_models/`
- 音乐/音频整包、通用 SD checkpoint → `models/checkpoints/`
- LoRA → `models/loras/`
- latent 放大器 → `models/latent_upscale_models/`（名字带 minimax_h3 也不是底座）
- 文本编码器 → `models/text_encoders/`
