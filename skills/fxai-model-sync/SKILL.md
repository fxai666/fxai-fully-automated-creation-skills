---
name: fxai-model-sync
description: 从本机模型库按需检索并拷贝 ComfyUI 模型（权重 / LoRA / VAE / 控制模型 / 配置）。当用户说「缺什么模型 / 从模型库拷过来 / 模型库里有没有 X / 把 XX 模型装到 ComfyUI / 查库里缺哪些模型」时使用；模型身份核验与规范命名归 fxai-model-registry，联网下载归 fxai-xiangongyun-deploy。 <!-- std:allow -->
agent_created: true
---

# 模型库按需取用

把本机集中模型库当作 ComfyUI 模型来源：按文件名或关键词定位，拷进当前 ComfyUI 的 `models/` 对应目录并校验字节数。模型库位置与 ComfyUI 位置存全局配置，技能包内留可移植写法。

## 本技能文件清单

| 文件 | 什么时候读 |
|---|---|
| `scripts/load_fxai-model-sync_spec.py 01` | 定路径解析、目录映射、匹配与冲突判据、退出码时读 |

确定本次要做什么之后，只读对应的那一册，其余一律不读。

## 直接开跑

```bash
python scripts/model_sync.py list                          # 库目录统计与本地就绪数
python scripts/model_sync.py find <关键词> [--folder <类别>] # 检索库内模型与本地状态
python scripts/model_sync.py missing [--folder <类别>]      # 列出库有本地缺的模型
python scripts/model_sync.py get <关键词或相对路径> [...]    # 按命中结果拷贝到本地
python scripts/model_sync.py check <关键词或相对路径>        # 核对本地文件状态
```

`--dest <类别>` 覆盖目标目录；`--force` 覆盖大小不同的本地同名文件；`--sha256` 加验哈希；`--limit N` 限制输出条数。

## 铁律速查

1. 🔴 **按需单取**：一次只拷命中的模型与其 `.metadata` 配套文件；全库同步走 `missing` 逐项确认。
2. 🔴 **同名目录映射**：源相对目录即目标 `models/<相对目录>`；ComfyUI 的 `unet`/`clip` 与 `diffusion_models`/`text_encoders` 已互为搜索路径，保留原名即可加载。
3. 🔴 **唯一命中才拷**：精确相对路径优先；多候选并列时列清单退出 3，收窄关键词再取。
4. 🔴 **不覆盖就绪文件**：本地同名且字节数一致判 READY 跳过；大小不同报 CONFLICT，由 `--force` 显式覆盖。
5. 🔴 **先写临时文件再替换**：拷贝后用字节数与可选 sha256 校验，通过才 `os.replace` 落位。

## 指针

- 本机路径存全局配置 `comfyui.model_library` / `comfyui.root`，或环境变量 `FXAI_MODEL_LIBRARY` / `FXAI_COMFY_ROOT`；解析顺序见 `scripts/load_fxai-model-sync_spec.py 01`。
- 拷贝后的身份核验、规范命名与分册登记走 `fxai-model-registry`。
