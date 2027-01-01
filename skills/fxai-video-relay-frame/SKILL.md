---
name: fxai-video-relay-frame
description: 视频续帧（返修续接）。从指定视频取尾部帧+尾音轨，生成 scene_relay/N.pt 续接接点（节点「凤希AI - 视频反推续接帧」），供下一段按「续接段序号=N」硬锚定接着生成。当用户说「生成视频续帧 / 返修续接 / 上一段没生成先造接点 / 接上一个分镜 / 从视频生成 PT 接点 / 重建续接帧」时使用。；不做：不做视频生成本身（→ fxai-short-drama / fxai-audio-video）、不做剪辑合并（→ fxai-video-postprocess）。
agent_created: true
---

# 视频续帧（返修续接）（fxai-video-relay-frame）

把**已存在的一段视频**的尾部帧和尾音轨，写成续接接点 `scene_relay/N.pt`；下一段生成时在「续接段序号」填同一个 N 就能从这帧硬锚定接着往下出。

典型场景：要接上一个分镜，但上一段没生成、或它的续接 PT 被保存节点清掉/覆盖了——先用本技能从那段成片造出接点，再回头跑生成。

## 本技能文件清单（先读这里，再决定读哪几册）

| 文件 | 什么时候读 |
|---|---|
| `SKILL.md` | 本文件：命令速查、铁律、边界 |
| `scripts/relay_frame.py` | 调接口的命令行入口；按命令调用，不读源码 |
| `scripts/load_fxai-video-relay-frame_spec.py 01` | 段号配对口径、完整流程、排错时 |

**确定本次要做什么之后，只读对应的那一册，其余一律不读。**

## 直接开跑

```bash
# 生成/跳过：从 002.mp4（第 2 段成片）造第 3 段的接点 → scene_relay/2.pt
python scripts/relay_frame.py ensure --seg 2 --video fxai/video/sucai/002.mp4

# 强制重建（接点存在但段号对不上、或源视频刚替换过）
python scripts/relay_frame.py ensure --seg 2 --video fxai/video/sucai/002.mp4 --force

# 目录 + 索引：取排序后第 3 个视频（索引从 0）
python scripts/relay_frame.py ensure --seg 2 --video fxai/video/sucai --index 2

# 删接点（下一段恢复硬切，幂等）
python scripts/relay_frame.py delete --seg 2

# 查状态：单段详情 / 全部段列表
python scripts/relay_frame.py status --seg 2
python scripts/relay_frame.py status
```

`--url` 显式指定服务端；缺省按「显式 > 探活本机 > 全局配置 comfy_url > 本机默认」解析。加 `--json` 出原始 JSON。

## 铁律速查（常驻）

1. 🔴 **段号是读端段号，从 0 开始**：返修第 N 段就填 N（写 `scene_relay/N.pt`），图生视频 V2 的「续接段序号」填同一个 N 才读得到。第 3 段填 2。
2. 🔴 **默认幂等**：接点已存在且段号配对正确 → 跳过，不重解码；要覆盖必须显式 `--force`。
3. 🔴 **只走 HTTP 接口**：不扫本机磁盘找视频；ComfyUI 可能在另一台机器，路径是服务端相对路径。
4. 🔴 **本地服务只走接口，启停权在人**：接口探不通报错让人启动，本技能不拉起服务。
5. 尾部帧默认 1 帧（锚第 0 帧），多帧只供人工核对；帧率默认 24，与保存节点成片帧率一致。
6. 无音轨时只存画面，下一段不注入尾音。
7. 手写视频路径按「视频加载」口径：填文件只读这一个；填目录配 `--index` 取排序后第几个。

## 指针

- 段号配对与完整流程、排错：`scripts/load_fxai-video-relay-frame_spec.py 01`
- ComfyUI 地址与接口入口：`fxai-workflow/SKILL.md`（服务端模式铁律）；公共 HTTP 出口：`fxai-common`（`opener` / `norm_url` / `allow_local`）
- 续接点由谁消费：短剧 `fxai-short-drama`（图生视频 V2 的「续接段序号」）、通用视频 `fxai-audio-video`
- 短剧返修链路上已自动调用：指定场景(不连续)返修提交前，`submit_rework` / `rework_scenes` 会查 `status`、缺则 `ensure`（传 `relay_force=True` 强制重建）；连续区间 / 续跑 / 单镜不触发。手工造接点才直接用本技能命令。
- 做完接点后的生成与合并：回到原产线，本技能不负责渲染与合成
