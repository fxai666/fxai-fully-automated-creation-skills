# 分册条目字段

每个分册是 `{schema, folder, local_dir, updated, note, items: [...]}`。分册特有字段按需加（如 `loras.json` 的 `families` / `active_lora_set`，`diffusion_models.json` 的 `active_base`）。

## items[] 通用字段

| 字段 | 说明 |
|---|---|
| `local` | 磁盘上的最终文件名（规范名） |
| `role` | 用途一句话，标清现役/备用 |
| `identity` | 真实身份，含来源项目/作者/量化方式 |
| `former_names` | 所有历史名数组，改名保留记录 |
| `workflow_names` | 工作流里引用的名字 |
| `sha256` | 全文件 sha256（必填） |
| `size` | 精确字节数（必填） |
| `status` | `active` / `reference` / `archived` / `secondary` |
| `note` | 身份核实依据、改名日期、兼容坑 |
| `arch` | 架构细节字典（tensors / 层数 / hidden_size / hybrid_preset / quantization 等） |
| `metadata` | safetensors `__metadata__` 原样留档 |

## LoRA 条目额外字段

`families.<family>.items[]` 里还记：`repo`（HF 仓库）、`repo_file`（上游文件名）、`version`、`train`（step/epoch/rank/toolkit）、`weight_hint`、`weight_hint_standalone`、`trigger`、`trigger_words`、`sampler`、`header`（头部结构摘要）。

## 校验公式

```python
import hashlib
h = hashlib.sha256()
with open(path, "rb") as f:
    for chunk in iter(lambda: f.read(1 << 22), b""):
        h.update(chunk)
assert h.hexdigest() == item["sha256"]
```

张量数 = safetensors header 的 key 数减去 `__metadata__`。
