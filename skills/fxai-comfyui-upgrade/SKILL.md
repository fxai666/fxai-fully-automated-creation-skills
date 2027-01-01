---
name: fxai-comfyui-upgrade
description: 通用 ComfyUI 整体升级（本地开发机 + 仙宫云实例同一套规范）：把 ComfyUI 本体、自定义节点、Python 依赖升到最新，自动探测国内镜像源择优下载大 wheel，GitHub 握手失败降级魔搭，钉死依赖版本不动 torch，升级后做节点数与探活验收、默认工作流补丁 JS 语法验收、残留清理。当用户说「升级 ComfyUI、更新本体/节点、把某台机器的 ComfyUI 升到最新、装依赖、更新模板包」且不限定某朵云时用；给了实例 ID 走云端 SSH，给了本地路径走本机。模型更新后续扩展。不做：首次部署装环境（→fxai-xiangongyun-deploy）、生成任务等待（→fxai-comfyui-watcher）、工作流同步（→fxai-repo-sync）。触发词：升级ComfyUI、更新本体、更新自定义节点、comfy upgrade、升级依赖、模板包版本。
agent_created: true
---

# ComfyUI 通用升级

给一台主机，按固化规范把 ComfyUI 本体、自定义节点、依赖升到最新。本地与云端同一套判据，只换通道。

## 本技能文件清单（先读这里，再决定读哪册）
| 文件 | 什么时候读 |
|---|---|
| `scripts/load_fxai-comfyui-upgrade_spec.py 01` | 全流程步骤、每步判据、失败处置、验收口径 |
| `scripts/load_fxai-comfyui-upgrade_spec.py 02` | 镜像探测原理、源可用性、钉死版本规则、大包断点续传、保护包清单 |
| `scripts/load_fxai-comfyui-upgrade_spec.py 03` | local/cloud 两种 target 的连法、Python 解释器解析、SSH 异常分类 |
| `scripts/load_fxai-comfyui-upgrade_spec.py 04` | 默认工作流补丁与 JS 语法验收、残留清理清单、回滚、模型更新扩展位 |

**确定本次要做什么之后，只读对应的那一册，其余一律不读。**

## 直接开跑

```bash
cd <技能目录>/scripts
PY=<宿主python>                       # 本机系统 python，需带 paramiko

# 先只检测（不改任何东西），看落后与依赖变化
$PY upgrade.py --target cloud:<实例ID> --check
$PY upgrade.py --target local --check

# 正式升级（云端含重启、依赖、验收）
$PY upgrade.py --target cloud:<实例ID>
$PY upgrade.py --target local --no-restart   # 本地机不自动重启，启停权在人

# 只升节点跳过本体 / 指定钉死依赖版本
$PY upgrade.py --target cloud:<实例ID> --skip-comfy
$PY upgrade.py --target cloud:<实例ID> --spec "comfyui-workflow-templates==0.11.134"

# 单独探测某包版本在哪些源有
$PY mirror_probe.py <包名> <版本> --json
```

`--target` 二选一：`cloud:<实例ID>`（令牌现取 SSH 凭证）或 `local`（路径从 `FXAI_COMFY_ROOT` / 全局配置 `comfyui.root` 解析）。

## 铁律速查（常驻）
1. 🔴 **先 `--check` 再升级**：检测只读不改；目标机处于关机/备份态时 SSH 必失败，先查实例状态再判网络。
2. 🔴 **不跑 `pip install -r`**：requirements.txt 里 `torch` 裸写会换掉 cu132；只按 `--spec` 装显式钉死的版本，torch/torchvision/torchaudio/torchsde/numpy 属保护包一律跳过。
3. 🔴 **依赖先探测镜像源再装**：`mirror_probe.py` 按国内源优先返回可用源；官方 pypi 只作小包兜底，大 wheel 从官方源下载极慢，不得直连硬扛。 <!-- std:allow -->
4. 🔴 **大 wheel（≥8MB）走断点续传**：`curl -C -` 循环续传后本地安装，不得靠 pip 默认超时。 <!-- std:allow -->
5. 🔴 **GitHub 握手失败降级魔搭**：fxai-toolkit `pull` 报 gnutls/ssl/timeout 时，`git fetch <魔搭镜像> HEAD` → `merge --ff-only FETCH_HEAD`，不改 remote。
6. 🔴 **升级后必重启再验收（收尾不可省）**：代码/依赖/补丁全部改完，**重启一次 ComfyUI**（云端 `bash /root/xgyscripts/xgy_restart_comfy.sh`；本地启停权在人，交人重启后再验）。重启**之后**才做验收——因为开机自愈会重跑默认图补丁、重载所有节点，只有重启后的状态才是最终态。验收五项缺一不可：`/fxai/health`+`/system_stats` 均 200；节点总数与 `FxAi*` 数不低于升级前；日志无 IMPORT FAILED/SyntaxError；默认图 `--check` 哈希一致；bundle 四项健康（见铁律 7）。没重启就报完成＝未收尾。 <!-- std:allow -->
7. 🔴 **默认图 bundle 四项验收，缺一即不合格**：①标记 `FXAI_DEFAULT_GRAPH_V1`/`FXAI_ORIG_K` 各 1；②注释 `/*` 与 `*/` 配平；③拉回本地 `node --check` 通过；④**体积判据**——前端包 1.61.17 正常 65747 字节、1.62.3 正常 92214 字节（≈ 原始 + 单次图增量），超过 120000 字节即**补丁叠加**（叠加文件语法仍合法、`--check` 仍报哈希一致，唯体积暴涨，浏览器报 `Unexpected token 'return'`）。前端包换版本时先重打补丁：force-reinstall 还原原始 bundle → 跑 `fxai_default_workflow.py` 重打 → 上述四项全过。补丁脚本 `--check` 报「哈希一致」**不算**验收通过。
8. 🔴 **本地机服务启停权在人**：`--target local` 只改代码与依赖，不自动重启 ComfyUI。
9. 🔴 **残留即时清**：升级临时文件、`__pycache__`、md5 与正式件相同的重复蓝图，验收通过后立即删除，不留 `.bak`。
10. 🔴 **进程清理不得用宽泛模式**：`pkill -f "curl.*xxx"` / `ps aux | grep` 会匹配到当前 SSH 命令自身把通道杀掉；按精确 PID 操作或只读探测。 <!-- std:allow -->
11. 🔴 **模型只认 `widgets_values` 实际选中值**：`properties.models` 只是下载声明不算引用；未引用的模型坚决不拉、不删、不换软链，也不得拿其他实例的规格当目标。详见 04 册「模型核对与动手工判据」。 <!-- std:allow -->
12. 🔴 **云端模型下载：魔搭优先找真文件 → 仙宫云官方方法一兜底；禁止分片并发、禁止自造合成**：先在魔搭用 `repo/files` 接口按文件名/Size/Sha256 找现成同款，直连 `curl -L -C -` 下到 `models/` 实际目录（实测 36~80MB/S），按工作流引用名落盘；25-49 hybrid 未剪枝底座＝`qwe255193/minimax_h3_hybrid_fl2va_ref2va_b25-49-int8-convrot`（34,038,894,741 / `a74f59de…`）。魔搭没有才走 HF 官方方法一：`https://huggingface.co` → `http://hf.x-gpu.com`，单条 `wget -c -P <实际模型目录>/ "<链接>"`（实测 18.8MB/S），程序入口 `scripts/cloud_model_download.py`。**不自己挂软链**（平台关机/开机自动建），不打张量合成拼装文件，**不启用 `cloud_model_download_fast.py`**（分片并发全线被限流）。详见 04 册「云端模型下载」。 <!-- std:allow -->

## 指针
- 云端 SSH 通道复用 `fxai-xiangongyun-deploy/scripts/xgy_ssh_api.py`（令牌现取凭证）；首次部署与生命周期管理 → `fxai-xiangongyun-deploy`。
- 本机路径解析复用 `fxai-common/global_config.py` 的 `comfy_root()`。
- 模型登记读写：`scripts/model_registry.py`（用法 `--help`）。
