---
name: fxai-video-upscale
description: 视频超分（本机 ComfyUI 分段工作流）：把整条视频**固定 2 倍**放大（RelayVSR x2 原生节点），分段跑完自动合并成片。当用户要求「视频超分」「把这条片子放大到 2K / 4K」「糊片修清楚点」「提升清晰度」时使用。链上不带人脸精修 / 换脸（要修脸换脸另走 fxai-face-edit）。不做：人脸精修与换脸（→fxai-face-edit）、视频生成与剪辑（→fxai-singing-mv / fxai-video-editing）、起停 ComfyUI 服务。
agent_created: true
---

# 视频超分

一条命令跑完：**源视频 → 分段 → RelayVSR x2 超分 → 合并成片**。
跑本机 ComfyUI（不计费），提交与下载全走公共层 `comfy_client`，工作流 `fxai-workflow/upscale-relayvsr.json`，任务名 `upscale`。

🔴 **2026-11-28 用户定**：链路换成 RelayVSR x2 原生节点（与发布版工作流一致），**只放大、不碰人脸**——人脸精修节点已摘掉，不传参考图；**倍率固定 2 倍**（由权重决定，没有倍数参数）。

## 本技能文件清单（先读这里，再决定读哪册）

| 文件 | 什么时候读 |
|---|---|
| `scripts/video_upscale.py` | 入口；改参数映射、换工作流时才读 |
| `scripts/load_fxai-video-upscale_spec.py 01` | 查节点结构、占位符、分段口径、产物从哪取、改哪个参数 |
| `scripts/load_fxai-video-upscale_spec.py 02` | 报预估时间、算显存、长片是否分段、4K 怎么切 |
| `scripts/load_fxai-video-upscale_spec.py 03` | 判断素材适不适合超分、交片前怎么验 |
| `scripts/load_fxai-video-upscale_spec.py 04` | 报错、成片时长/尺寸/帧数不对、显存炸了、要续跑 |

**确定本次要做什么之后，只读对应的那一册，其余一律不读。**

## 直接开跑（最常用）

```bash
U=~/.workbuddy/skills/fxai-video-upscale/scripts/video_upscale.py

python "$U" 源视频.mp4 --out-dir .            # 固定 2×，返回成片路径
python "$U" 源视频.mp4 --out-dir . --dry-run  # 只打印注入参数，不提交
python "$U" 源视频.mp4 --width 1080 --height 1920  # ffprobe 读不到尺寸时才用
```

脚本自己 ffprobe 源尺寸与帧率，按「单段帧数 × 输出百万像素 ≤ 240」算分段，打印输出尺寸、段数与整片预估分钟数，
跑完校验 MP4 完整性、成片时长，并抽验成片尺寸是否为源片的 2 倍，返回本机成片绝对路径。
超分产物按公共命名登记 `video_chain_naming.py::master_video` 落盘：`母版_<输出宽>x<输出高>.mp4`（超分后的尺寸），落在 `--out-dir`，同名直接覆盖；成功后清掉对应的旧低清母版并同步 `制作.json.master_video`，项目里只留这一份母版，以新的为准；`原片_<宽>x<高>.mp4` 与服务端合并原片保留不动。

## 铁律速查（常驻）

1. 🔴 **交付物只认合并后的整片**（合并节点产出）；分段保存节点写的是过程文件，多段任务下只是其中一段。
2. 🔴 **倍率固定 2 倍**：由 `relayvsr_x2_lightx2v_int8_convrot` 权重决定，没有「放大倍数」参数；用户要 1.5× / 4× 就说明做不到，只能 2×（要别的倍率先降源片尺寸再跑）。
3. 🔴 **链路只有超分**：工作流里没有精修 / 换脸节点，也别自己加回去；要修脸换脸另跑 `fxai-face-edit`（顺序永远是「先超分、再精修」）。
4. 🔴 **源视频用 AI 原片（项目根 `原片_<宽>x<高>.mp4`，或服务端合并产物绝对路径）**：本地原片文件名按公共命名登记 `video_chain_naming.py::original_video`，路径取项目 `交付清单.md` 登记的「原片」行；服务端原片取 `制作.json.result_token`（`video/merged|<文件名>` → `<服务端 ComfyUI 根目录>\fxai\video\merged\<文件名>`，根目录随实际落盘的 ComfyUI 实例走，取用前确认文件所在根）。`母版_*.mp4` 仅在与原片逐字节一致时等价；压过码率的成片或压缩版会丢高频、超分补不回来（实测 SSIM 0.9497 vs 0.9556）。宽高必须跟源视频一致（占位符默认 960×544 会把竖屏拉横；节点宽高最小 360）。
5. 🔴 **单段预算「帧数 × 输出百万像素 ≤ 240」**（16G 卡）：4K 级（7.7 Mpx）约 30 帧/段，1080p 源（8.3 Mpx）约 28 帧/段，720p 源（3.9 Mpx）约 61 帧/段。脚本自动算，别手动放大。
6. 🔴 **开工先报时间**：耗时 ≈ 帧数 ×（0.05 × 输出百万像素）秒，首个任务再加 15~20 秒装模型；随片长线性增长，把预估分钟数说清楚再提交。
7. 🔴 **只按地址发 HTTP，启停权在人**：8188 探不通就提示用「凤希本地AI控制台」启动，不由 AI 自己起服务。
8. 🔴 **产物只落当前工作区**，交付前抽帧验几何（成片尺寸 == 源 × 2）、帧数（等于源片）、接缝（放大后整帧看）。
9. 🔴 **这是生成式重绘，不是锐化**：真实纹理能补出来，金属高光 / 磨砂条纹 / 浅景深背景会被改写；交片时说明是重绘细节，不承诺「原片修复」。

## 指针（跨技能依赖）

- ComfyUI 地址、占位符注入、等终态、断点续跑、仙宫云开关机 → `fxai-workflow`（`SKILL.md` + `comfy_client.py`）。
- 人脸精修 / 换脸 / 整片角色替换（含只换脸） → `fxai-face-edit`（超分完之后另外跑）。
- 规范体检、产物落点、项目清单与记忆 → `fxai-standard`（`scripts/load_std_spec.py 01`）。
- 渲染中查进度（`shot_query.py now`）→ `fxai-standard` 01 册「渲染中查进度」。

## 项目清单（页面按它显示进度）

产物目录建好即建档、每完成一段更新；结构与全部子命令见 fxai-standard `scripts/load_fxai-video-upscale_spec.py 01`。
对已有素材做二次加工（超分、转码）属「更新者」：先用 `fxai_project.py context <输入文件>` 定位项目，定位不到再 `init`。

```bash
P=~/.workbuddy/skills/fxai-standard/scripts/fxai_project.py
python "$P" init  "<项目>" --title <名称> --category other --skill fxai-video-upscale
python "$P" stage "<项目>" --video 2
```
