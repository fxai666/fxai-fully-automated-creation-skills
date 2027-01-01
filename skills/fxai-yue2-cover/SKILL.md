---
name: fxai-yue2-cover
description: Yue2 音乐翻唱（中文）。给一段参考音频 + 新风格 + 新歌词，先把参考音频的旋律抽成 ABC，再用 YuE2 按新词新风格重唱。当用户说「翻唱 / 套这个旋律重写一首 / 拿这首歌的调子换歌词 / 用某个音频的旋律重做」时使用；也用于排查「翻唱唱的不是我给的词 / 咬字不准 / 吞字串字」这类问题。 <!-- std:allow -->
---

# Yue2 音乐翻唱（中文版）

## 文件清单

| 文件 | 什么时候读 |
|---|---|
| `SKILL.md` | 入口、开工前置与执行步骤 |
| `scripts/load_fxai-yue2-cover_spec.py 01` | 写词与歌词对齐时 |
| `gen_cover.py` / `check_lyrics.py` | 生成与校验时调用 |

只读对应的那一册，其余一律不读。

把一段参考音频的**旋律走向**抽出来，换一套 Style（风格/人声/速度/乐器）和 Lyrics（歌词），由 Yue2 重新唱成一首歌。所有说明、用法与产出描述一律中文。

## 🚨 开工前置

🔴 先读 `fxai-workflow/SKILL.md` 的「🚨 ComfyUI 服务端模式铁律」——ComfyUI 由「凤希本地AI控制台」启停，本技能只按地址发 HTTP；本机 8188 探不通就报错让人启动，不自己去起服务；资源有无只认服务端。

## 本技能文件清单

| 文件 | 什么时候读 |
|------|-----------|
| `SKILL.md` | 本文件：何时用 / 输入四件套 / 链路 / 执行 / 产物描述 |
| `scripts/load_fxai-yue2-cover_spec.py 01` | **写词前必读**：字数对齐六步法、**字数校验与 ±1 容差**、咬字基线、演唱问题对照表、`cfg_scale` 铁律、默认配置 |
| `gen_cover.py` | 调用实现；改行为才读 |
| `check_lyrics.py` | 原词 vs 新词逐句字数校验；可单独跑，也被 `gen_cover.py --ref-lyrics` 调用 |
| `fxai-workflow/music-yue2-cover-api.json` | API 工作流（共用目录，不在本技能内） |

> 上游写词质量层走 `fxai-songwriting`（LYR-SPEC 的立意、意象、辙口、反对称）：本册只管字数与断句对齐，那层管词写得像不像人写的。两层的产出都按本册的字数校验过再提交。

## 与 fxai-yue2 的分工

| 技能 | 输入 | 链路 |
|------|------|------|
| `fxai-yue2` | Style + Lyrics | 从零写歌（YuE2GenerateABC → YuE2GenerateMusic） |
| `fxai-yue2-cover` | **参考音频** + Style + Lyrics | 参考音频 → `FxAiAudioSelector` → `SheetSage2AudioToABC`（`mode=melody`）→ YuE2GenerateMusic → 采样 → 音频管理器 |

链路上 **ABC 来自参考音频**，不是文本规划；所以 Style/Lyrics 怎么写都不会改变旋律骨架。想连旋律也改，走 `fxai-yue2`。

## 输入四件套

1. **参考音频 `--audio`**：服务端相对路径（如 `音乐生成/一个人的队伍.wav`），不是本机绝对路径——ComfyUI 可能在另一台机器，本机路径服务端读不到。极简画布里点「选择」从服务器素材挑即可；文件放 `<ComfyUI>/input/<目录>/` 优先、`<ComfyUI>/fxai/audio/<目录>/` 兜底（弹窗只列后者，两处都放最稳）。
2. **原歌词 `--ref-lyrics`（字数骨架依据）**：原曲自带的那份词，逐句字数就是你要填的格子数。**它不进工作流**，只用于提交前的字数校验——所以最省事的做法是原曲和原词一起给，别只听音写词。
   没有原词时才用 ASR 反推（`fxai-whisper-transcribe`，人声轨不清先分离），ASR 会漏字，结果要与听感核对。
3. **Style（风格）**：语言 + 流派 + 人声特征 + 速度 + 乐器 + 音乐特征，全部音乐性描述放这里。
   > 中文，内敛女声（温柔略带沧桑），当代流行融合民谣，约 80 BPM，木吉他与钢琴铺底、低调贝斯，咬字清晰
4. **Lyrics（新歌词）**：只放要被唱出来的词，用 `[Verse]` / `[Chorus]` / `[Bridge]` / `[Outro]` 分段。长歌词走 `--lyrics-file`。
   🔴 **写词先读 `scripts/load_fxai-yue2-cover_spec.py 01`**，这里只留三条硬结论：
   - **字数/断句必须对着原唱写**：ABC 的音符数与换气点是锁死的，塞不下就吞字、连读、重复。改词比换 seed 管用。
   - **改完必须过字数校验**：`--ref-lyrics 原词.md` 提交前逐句比对，容差 **±1 字/句**（0 最稳、±1 能挤进去、±2 以上必返工）；`--strict` 超差直接拒绝提交。看每句不看总数，一句多 2 字另一句少 2 字照样出问题。
   - **对齐后咬字基本可靠**：实测 5 句 50 字准 48（96%），4 句全对，1 处同音（晾→亮）+ 1 处吞字。一字不得错的场景出片后按 ASR 人工校一遍。 <!-- std:allow -->
   - **`cfg_scale` 必须 = 1**：写 0 会只剩无条件分支，**歌词和风格被完全丢弃**，模型按旋律自由编词（2026-12-03 查出的真因）。改动要同时覆盖 `widgets_values` 数组与 `widgets_values_named`。

可选项：`--seed`（0=随机，同 seed + 同参考音频 + 同 Style/Lyrics 可复现）、`--server-dir`（服务端输出子目录，默认 `音乐翻唱`，必须在白名单内）、`--out-dir`（本地下载落点，由调用方给）。

最大时长 360 秒写死在工作流里；`mode=melody` 写死（翻唱只取旋律，勿和弦重编）。要改这两项得先改 API 工作流，不在命令行开放。 <!-- std:allow -->

## 默认配置（2026-12-03 定，画布与 UI 工作流同此）

参考音频 `音乐生成/一个人的队伍.wav`（57 秒 / 5 句）｜风格「中文，温暖男声，轻摇滚，96 BPM，电吉他、鼓、贝斯，咬字清晰，逐字分明」｜歌词 5 句 50 字（清晨的雾漫过旧的窗台 … 在日落余光里 慢慢释怀）。

定位是「点一下就知道链路通不通」的样片：**成品只有 57 秒不是短了，是参考曲就这么长**。换参考曲必须按新歌字数重写歌词，照抄这套词一定唱不对。

## 执行

```bash
S=~/.workbuddy/skills/fxai-yue2-cover/gen_cover.py
python "$S" --audio "音乐生成/一个人的队伍.wav" \
  --style-file style.md --lyrics-file lyrics.md \
  --ref-lyrics 原歌词.md --strict \
  --tag 中秋翻唱 --out-dir <本机输出目录>/中秋翻唱

# 只校验字数、不出片
python ~/.workbuddy/skills/fxai-yue2-cover/check_lyrics.py --ref 原歌词.md --new 新歌词.md
```

- `--ref-lyrics` 给了就打印逐句对照表；不加 `--strict` 时超差只告警仍提交，加 `--strict` 拒绝。`--tolerance N` 调容差（默认 1）。

- stdout 最后一行 `RESULT {json}`：含 `wav` / `remote` / `seed` / `duration` / `sections` 等；前面是中文提交与完成日志。
- 产物一律走 HTTP 接口下载（`/fxai/down/file`），不读 ComfyUI 本机目录；wav 做 RIFF/WAVE 头 + 体积校验。
- API 工作流由 `cc.resolve_wf("songcover", "yue2")` 解析，不用手填路径。
- 服务端目录白名单由 `fxai-workflow/comfy_client.py` 统一校验；新增用途先登记，别用测试/版本/日期目录。

## 极简画布对应入口

「生成声音 → 音乐翻唱」，slug `songcover`，模板 `<云端工作流目录>/tool/xgy/wf/songcover.json`（与技能共用同一份 API 工作流）。表单只有三项：参考音频 / 新风格 / 新歌词（「存储目录」固定 `音乐翻唱`，界面隐藏不给改）。写作参考用 `wf/prompt-guide.json` 的 **`songcover` 册**（不复用 `song` 册：写歌那册的「一行 8~14 字」「换种子就是另一条」对翻唱不成立）。

## 生成后描述规范

一律中文，说明：参考音频的旋律走向如何被沿用（只取旋律不照抄音色）、风格/人声/速度/乐器、歌曲结构、歌词大意、实际时长与是否截断。

> 沿用参考曲的旋律走向，换成 80 BPM 的内敛女声民谣翻唱，木吉他与钢琴铺底。结构为主歌—副歌—桥段—尾奏，歌词改写为异乡独白，时长约 3 分 05 秒，未截断。

## 项目清单（页面按它显示进度）

产物目录建好即建档、每完成一段更新；结构与全部子命令见 fxai-standard `scripts/load_fxai-yue2-cover_spec.py 01`。

```bash
P=~/.workbuddy/skills/fxai-standard/scripts/fxai_project.py
python "$P" init  "<项目>" --title <名称> --category music --skill fxai-yue2-cover
python "$P" stage "<项目>" --script 2 --image 1 --audio 0 --video 0
```
