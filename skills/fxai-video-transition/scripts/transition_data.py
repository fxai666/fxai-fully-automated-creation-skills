# -*- coding: utf-8 -*-

SPEC = {
    "01": """\
# 01 · 后期转场工序与参数

> 何时读：给多段无字幕母版做后期组接、写转场清单、核对可程序化转场类型时。
> 手法全目、可拍判据与 A/B/C 分级以公共规范 `fxai-standard/scripts/load_film_spec.py 16` 的 §6.4 为唯一真源；本册只管 C 级手法在后期怎么执行。
> 输入：多段无字幕母版 + 转场清单 JSON；输出：组接母版（无字幕、无封面、未写隐式标识）。

## 一、工序顺序

1. 读清单：逐段核对输入文件存在、转场条数＝片段数 - 1、每条转场类型与时长合法。
2. 探测与归一化：ffprobe 读宽高/帧率/时长/音轨；按目标尺寸等比缩放补边、统一帧率与时间基与像素格式；无音轨段补静音。
3. 逐段组接：按清单顺序把相邻两段合成为一条连续视频与音频链；片头淡入与片尾淡出最后叠加。
4. 编码输出：libx264 + aac，faststart；回读时长、尺寸、帧率、音轨。

## 二、可程序化转场白名单（对应 16 册 §6.4 B 类）

| 清单 type | 对应手法 | ffmpeg 实现 | duration 口径 |
|---|---|---|---|
| `dissolve` | 叠化 | `xfade=transition=dissolve` | 重叠时长，典型 0.6~1.2 秒 |
| `fade` | 叠化（交叉溶解） | `xfade=transition=fade` | 重叠时长 |
| `fadeblack` / `dip_to_black` | 淡入淡出 / 闪黑 / 缓淡 | `xfade=transition=fadeblack` | 时长短即闪黑、长即缓淡 |
| `fadewhite` / `flash` | 闪白 | `xfade=transition=fadewhite` | `flash` 须 ≤0.35 秒 |
| `slowfade` | 缓淡 | `xfade=transition=fadeblack` | 取 1.5~2.5 秒 |
| `wipeleft` / `wiperight` / `wipeup` / `wipedown` | 划像 | `xfade` 同名 | 推边扫过时长 |
| `circleopen` / `circleclose` | 圈入圈出 | `xfade` 同名 | 遮罩收放时长 |
| `slideleft` / `slideright` / `slideup` / `slidedown` | 滑像（位移转场） | `xfade` 同名 | 位移时长 |
| `pixelize` | 像素化变形 | `xfade=transition=pixelize` | 变形时长 |
| `freeze` | 定格 | `tpad=stop_mode=clone` + 硬切 | 静止延长秒数 |
| `cut` | 硬切 | `concat` | 取 0 |

音频跟随画面：重叠转场走 `acrossfade`（时长同画面），`cut` 与 `freeze` 走 `concat`；全局 `fade_in` / `fade_out` 同时作用于画面与声音。

## 三、清单契约

| 字段 | 类型 | 判据 |
|---|---|---|
| `clips` | 字符串数组 | ≥2 个已存在文件；相对清单所在目录解析 |
| `transitions` | 对象数组 | 长度＝`clips` 数 - 1；每项含 `type` 与正数 `duration`（`cut` 取 0） |
| `size` | 可选 `WxH` | 缺省取首段实测尺寸 |
| `fps` | 可选数值 | 缺省取首段实测帧率 |
| `fade_in` / `fade_out` | 可选秒数 | 作用于全片起止 |
| `audio` | 可选 | 保留清单口径；脚本按转场类型自动选 `acrossfade` 或 `concat` |

## 四、参数怎么选（叙事意图 → type / duration）

| 叙事意图 | type | duration |
|---|---|---|
| 时间流逝 / 回忆过渡 | `dissolve` | 0.8~1.2 秒 |
| 段落收束 / 隔段 | `fadeblack` | 0.6~1.0 秒 |
| 冲击 / 节奏跳动 | `flash` | 0.12~0.25 秒 |
| 内容差异大的两段 | `wipeleft` / `wiperight` / `wipeup` / `wipedown` | 0.5~0.8 秒 |
| 风格化收放 | `circleopen` / `circleclose` | 0.5~0.8 秒 |
| 强调某一帧 | `freeze` | 0.6~1.0 秒 |
| 隐藏切点、保持动势 | `cut` | 0 |

## 五、清单示例与验收

```json
{
  "clips": ["分段_01.mp4", "分段_02.mp4", "分段_03.mp4"],
  "transitions": [
    {"type": "dissolve", "duration": 0.8},
    {"type": "flash", "duration": 0.2}
  ],
  "size": "1080x1920",
  "fps": 30,
  "fade_in": 0.5,
  "fade_out": 0.5
}
```

- 命令：`python scripts/transition_render.py --config 转场清单.json --out 组接母版.mp4`；加 `--dry-run` 先看滤镜链与命令，加 `--ffmpeg <路径>` 指定执行文件。
- ffmpeg 解析顺序：`--ffmpeg` → `fxai-common/global_config.json` 的 `software_install_dir` → `PATH`。
- 回读验收：尺寸与 `size` 一致、帧率与 `fps` 一致、音轨存在、时长＝各段之和减去重叠转场时长再加定格延长时长。
""",
    "02": """\
# 02 · 手工工序与技能边界

> 何时读：清单里出现脚本不能执行的转场、或要判断某项工作该归本技能还是别的技能时。

## 一、需剪辑台手工执行的转场（脚本直接报错，不拿相似转场替代）

| 清单 type | 对应手法 | 手工落点 |
|---|---|---|
| `flip` | 翻转 | 剪辑台中轴翻转过渡 |
| `split_screen` | 多画屏分割 | 剪辑台分屏合成 |
| `morph` | 变形 / 粒子转场 | 特效合成软件逐帧变形 |

## 二、与生成阶段和其它后期技能的边界

- `A` 级（单镜运镜）与 `B` 级（段内 `[Shot N]` 硬切、动作剪辑、匹配、遮挡、出画入画等）归生成阶段：公共规范 16 册 §6.3 / §6.4 A 类 + H3 10 册 §七；本技能不生成画面。
- 本技能只做**多段母版的转场组接**，输出仍是无字幕母版；烧字幕、角标、封面、交付编码与隐式 AIGC 标识归 `fxai-video-postprocess`。
- 长视频挑片段打分与单一交叉溶解精华合集归 `fxai-video-editing`；本技能按显式转场清单逐段组接。
- 超分归 `fxai-video-upscale`；尺寸适配归 `fxai-video-postprocess/scripts/video_fit.py`。

## 三、硬约束

1. 输入必须是无字幕母版；烧过字幕的片子不在适用范围。
2. 转场时长与片段长度须留足余量：重叠时长不得超过任一侧片段时长。
3. 产物只落当前工作区固定目录，同名覆盖；过程文件随轮清理。
4. 脚本不替代后期手工工序：命中手工转场即报错退出。
""",
}
