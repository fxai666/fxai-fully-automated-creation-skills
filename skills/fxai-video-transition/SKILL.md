---
name: fxai-video-transition
description: 视频转场后期（用户级，C 级后期组接手法）。把多段无字幕母版按转场清单做淡入淡出、闪白、叠化、划像、圈入圈出、定格等后期转场，输出组接母版。当用户要「加转场 / 做叠化 / 划像 / 闪白 / 淡入淡出 / 定格 / 多段视频组接 / 后期转场」时使用；输入无字幕母版，输出仍是无字幕母版，烧字幕、角标、封面、交付编码与标识归 fxai-video-postprocess，A/B 级镜头内运镜与段内切镜归 fxai-standard 16 册与 fxai-h3-video-prompt 10 册。
agent_created: true
---

# 视频转场后期（fxai-video-transition）

**资料库真源**：`fxai-standard/scripts/load_film_spec.py 16` §6.4（转场 25 种：无技巧 16 / 技巧 9，含可拍判据与 A/B/C 落地分级）。本技能承接其中 **C 级（后期实现）**，用 ffmpeg 按显式清单逐段组接。

## 本技能文件清单（先读这里，再决定读哪册）

| 文件 | 什么时候读 |
|---|---|
| `scripts/load_transition_spec.py` | 开工先加载规范：`01` 工序与参数（含清单契约、参数选取、验收口径）、`02` 手工工序与边界；附 `--stamp` / `--check-stamp` |
| `scripts/transition_render.py` | 入口；改转场映射、滤镜链、编码参数时读 |

**确定本次要做什么之后，只读对应的那一册，其余一律不读。**

## 直接开跑

```bash
P=~/.workbuddy/skills/fxai-video-transition/scripts/transition_render.py
python "$P" --config 转场清单.json --out 组接母版.mp4
python "$P" --config 转场清单.json --dry-run            # 先看滤镜链与命令
python "$P" --config 转场清单.json --out 组接母版.mp4 --ffmpeg <ffmpeg路径>
```

清单字段、参数选取与验收口径见 `load_transition_spec.py 01`。ffmpeg 解析顺序：`--ffmpeg` → `fxai-common/global_config.json` 的 `software_install_dir` → `PATH`。

## 铁律速查（常驻）

1. 🔴 **输入必须是无字幕母版**：烧过字幕的片子不在适用范围，画面会重影。
2. 🔴 **手法真源只在公共规范 16 册 §6.4**：本技能只承接 C 级后期转场；A 级单镜运镜与 B 级段内 `[Shot N]` 切镜归生成阶段（`load_h3_spec.py 10` §七）。
3. 🔴 **可程序化白名单**：`dissolve` / `fade` / `fadeblack` / `fadewhite` / `dip_to_black` / `flash` / `slowfade` / `wipeleft` / `wiperight` / `wipeup` / `wipedown` / `circleopen` / `circleclose` / `slideleft` / `slideright` / `slideup` / `slidedown` / `pixelize` / `freeze` / `cut`；`flash` 时长 ≤0.35 秒。
4. 🔴 **手工工序不替代**：`flip`、`split_screen`、`morph` 命中即报错退出，交剪辑台 / 特效合成执行，不用相似转场凑数。
5. 🔴 **清单条数硬校验**：`transitions` 长度＝`clips` 数 - 1；非 `cut` 转场须给正数 `duration`，且重叠时长须小于等于两侧片段时长。
6. 🔴 **输出是无字幕组接母版**：不烧字幕、不铺封面、不写隐式 AIGC 标识；成片交付交 `fxai-video-postprocess`。
7. 🔴 **产物只落当前工作区固定目录**，一件事一个固定目录、同名覆盖，过程文件随轮清理。

## 指针（跨技能依赖）

- 手法全目与可拍判据 → `fxai-standard/scripts/load_film_spec.py 16`（§6.4 转场、§6.5 落地口径）。
- 生成阶段 A/B 级映射 → `fxai-h3-video-prompt/load_h3_spec.py 10`（§七）。
- 字幕 / 角标 / 封面 / 交付编码 / 隐式标识 → `fxai-video-postprocess`；尺寸适配 → 该技能 `scripts/video_fit.py`。
- 超分 → `fxai-video-upscale`；长视频挑片段精华合集 → `fxai-video-editing`。

## 项目清单（页面按它显示进度）

产物目录建好即建档、每完成一段更新。对已有母版做后期属「更新者」：先用 `fxai_project.py context <输入文件>` 定位项目，定位不到再 `init`。

```bash
P=~/.workbuddy/skills/fxai-standard/scripts/fxai_project.py
python "$P" context "<输入母版>"
python "$P" init  "<项目>" --title <名称> --category other --skill fxai-video-transition
python "$P" stage "<项目>" --video 2
```
