---
name: fxai-music-style-dict
description: 音乐风格词库（用户级公共能力）。内置 1000 张官方风格卡片与完整 Structured Caption 模板，按曲风族 / 人声类型（独唱·对唱·合唱）/ BPM / 情绪检索，取到可直接复用的三段九子项描述。当用户要「写歌 / 生成音乐 / 配乐 / 找曲风参考 / 要音乐风格模板 / 对唱怎么写 / 这歌该用什么乐器」或任何音乐生成前的风格选型时使用。只做词库检索与模板取用，不生成音频（生成走 fxai-mv-pipeline / fxai-yue2）。
---

# 音乐风格词库

把「想要什么感觉的歌」翻成可复用的音乐描述词。内置官方 `music-caption-rewriter` 的 1000 张风格卡片与完整模板，按条件检索后取全文，直接拼进音乐生成。

## 本技能文件清单（先读这里）

| 文件 | 什么时候读 |
|------|-----------|
| `SKILL.md` | 本文件：命令速查、铁律、文件清单 |
| `scripts/style_dict.py` | 查询入口；只跑命令，不通读源码 |
| `scripts/build_dict.py` | 官方仓库更新后重建字典时才读 |
| `data/styles.jsonl` | 机器可读卡片库，脚本读取，不手改 |
| `data/genre_router.json` | 18 族路由 + 中文别名，脚本读取 |
| `templates/*.txt` | 1000 个完整模板，按 ID 取用 |

确定本次要做的事之后，**只读对应的那一册，其余一律不读**。

## 开工

```bash
python scripts/style_dict.py families          # 18 个曲风族 + 中文别名
python scripts/style_dict.py find --vocal duet --style mandopop    # 按条件筛卡片
python scripts/style_dict.py show <ID>         # 取某张卡的完整模板
python scripts/style_dict.py alias 华语流行      # 中文词归到哪个曲风
```

`find` 支持：`--family` / `--style`（子串）/ `--vocal`（`duet` `solo_male` `solo_female` `choir` `instrumental`）/ `--bpm-min` / `--bpm-max` / `--limit`。

## 数据形态

| 文件 | 内容 |
|---|---|
| `data/styles.jsonl` | 1000 张卡片，每行 JSON：`id` `family` `style` `secondary` `bpm` `key` `mood` `vocal` `vocal_type` `palette` `template` |
| `data/genre_router.json` | 18 族路由（正向线索/辨析/索引）+ 10 条中文别名 |
| `templates/*.txt` | 1000 个完整模板，三段九子项（Global Metadata 4 项 / Vocal Details 4 项 / Arrangement 3 项）|

## 模板结构（官方标准）

三段固定标题、九个子项：

- **Global Metadata**：Basic Attributes（BPM/调/曲风）· Global Emotional Progression · Application Scenarios & Imagery · Sonics & Production Profile
- **Vocal Details**：Vocal Gender & Timbre · Vocal Style · Harmony/Backing Vocals · Vocal FX
- **Arrangement**：Instrument Lifecycle（Primary/Secondary）· Groove & Foundation Progression · Embellishments, Textures & Spatial FX

## 铁律

1. **模板是参考不是成品**：取到模板后按本曲改词——BPM/调/乐器/情绪可换，四子项结构照留。
2. **对唱查 `--vocal duet`**（81 条）：模板里已用 `Singer A (Male)` / `Singer B (Female)` 绑定性别，分工写在 Vocal Style 自然语言里，照此改写即可。
3. **中文词先 `alias` 归一**：`华语流行`→Mandopop、`国风`→East Asian pop 等，再 `find`。
4. **只做检索与取用**：不生成音频、不写歌词、不做混音。生成走 `fxai-mv-pipeline`（MV/对唱）或 `fxai-yue2`（独唱）。
5. **模板来源是官方仓库**，改动模板要同步 `build_dict.py` 重新生成 `styles.jsonl`。

## 与其他能力的分工

| 想做的 | 归谁 |
|---|---|
| 找曲风参考、取音乐描述模板 | 本技能 |
| 出歌（对唱/MV） | `fxai-mv-pipeline` |
| 出歌（独唱翻唱） | `fxai-yue2` |
| 对唱歌词单门禁 | `fxai-mv-pipeline/music3_duet_gate.py` |

## 重建字典

官方仓库更新后：

```bash
python scripts/build_dict.py <官方 skills/music-caption-rewriter 目录>
```
