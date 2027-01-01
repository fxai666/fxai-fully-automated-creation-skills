---
name: fxai-model-registry
description: 管理 ComfyUI 模型的规范命名、身份核验与分册登记。当用户要求给模型/LoRA 改名、登记新模型、核对模型身份或兼容性、查询某个模型属于哪个底座/来源、或整理 models/ 目录时使用。基于 safetensors __metadata__ + sha256 + 字节数判定身份，绝不依据文件名。 <!-- std:allow -->
agent_created: true
---

# 模型登记与规范命名

## 本技能文件清单

| 文件 | 什么时候读 |
|---|---|
| `scripts/load_fxai-model-registry_spec.py 01` | 定规范名时读：去作者名/版本号、保留变体与规格标识 |
| `scripts/load_fxai-model-registry_spec.py 02` | 组装登记 item 时读：字段结构 |
| `scripts/inspect_model.py` | 验身份：输出 sha256/字节数/张量数/元数据 |
| `scripts/registry.py` | 分册登记与校验：`list / get / add / verify` |

只读对应的那一册，其余一律不读。

## 核心铁律

1. **身份判定看指纹，不看文件名**：safetensors 头部 `__metadata__` + sha256 + 精确字节数 + 张量数，四者结合。文件名只是逻辑名，底座普遍改名过。
2. **一文件夹一册**：`models/` 下每个子文件夹对应一个字典，不混装。总索引只放规则和分册清单。
3. **改名必须同步三处**：模型文件、`model_maps/` 对应分册条目（`local` + `former_names` + `workflow_names`）、所有工作流/脚本里的引用。
4. **不写注释、不做备份**：改了就改了，按最终规则执行。旧版留档只进 `former_names` 字段，不另存文件。
5. **判断 LoRA 兼容底座看 `__metadata__.ss_base_model_version` 和目标底座的 `hybrid_preset`**，再做张量键名 + 形状比对；只看名字会误判。

## 分册结构

根目录 = 全局配置 `comfyui.root`（`fxai-common/global_config.py`，环境变量 `FXAI_COMFY_ROOT` 优先）下的 `.workbuddy-ai/memory/model_maps/`：

| 文件 | 对应 models/ 子目录 | 装什么 |
|---|---|---|
| `_index.json` | — | 总索引：身份规则 + 分册清单（保持极薄） |
| `diffusion_models.json` | diffusion_models | 视频/图像底座 |
| `checkpoints.json` | checkpoints | 音乐/音频、通用 SD 整包 |
| `latent_upscale_models.json` | latent_upscale_models | latent 放大器（非底座） |
| `loras.json` | loras | LoRA：来源/版本/哈希/权重/触发词 |

新增类别（vae / text_encoders / controlnet 等）：在 `_index.json` 的 `volumes` 加一行，建同名分册，别往已有册里塞。

## 流程：新增或改名一个模型

**第 1 步 · 验身份。** 运行 `scripts/inspect_model.py <文件绝对路径>`，拿到 sha256、字节数、张量数、`__metadata__`、键名前缀。元数据里的 `modelspec.title` / `ss_base_model_version` / `hybrid_preset` 是第一事实源。

**第 2 步 · 定规范名。** 按 `scripts/load_fxai-model-registry_spec.py 01`：去上游作者名和版本号，保留变体与规格标识，落点用 `models/<文件夹>/`。不确定时先只给建议，让用户拍板。

**第 3 步 · 查重名与旧名。** 用 `scripts/registry.py get <文件名>` 看是否已登记（含 `former_names`）。新名若已存在必须先停下询问，不覆盖。

**第 4 步 · 改名并改引用。** `mv` 文件；全盘扫描 `user/default/workflows/*.json`、`fxai/loras/*.json`、测试脚本里的旧文件名并替换；确认改完后工作流能加载。

**第 5 步 · 登记。** 组装 item（字段见 `scripts/load_fxai-model-registry_spec.py 02`），用 `scripts/registry.py add <volume> <item.json>` 写入。旧文件名写进 `former_names`，别删记录。

**第 6 步 · 校验。** `scripts/registry.py verify <文件名>` 确认磁盘文件的 sha256/字节数与登记一致。

## 流程：判断某 LoRA 兼不兼容某底座

不要用名字推断。严格顺序： <!-- std:allow -->

1. 读 LoRA `__metadata__.ss_base_model_version`，读底座 `__metadata__.hybrid_preset` / `config`。
2. 用 HTTP Range 取 LoRA 的 safetensors header（前 2MB 够），提取每个 `lora_A/lora_B` 的模块路径。
3. 逐模块比对底座权重键名 **和形状**：LoRA delta `[out, in]` 必须等于底座 weight `[out, in]`。adaln 层尤其容易只有名字匹配、形状不符（训练框架用低秩分解，输入维度可能是 8 而底座是 2688）。
4. 形状不符的 patch 会被 ComfyUI 静默跳过（`comfy/weight_adapter/lora.py` 捕获异常只打 ERROR），主体功能通常由其余匹配层承担——据此给用户"部分生效"而非"兼容/不兼容"的准确结论。

## 脚本

- `scripts/inspect_model.py <path>` — 输出身份指纹 JSON。
- `scripts/registry.py list | get <file> | add <volume> <item.json> | verify <file>` — 分册登记与校验。
