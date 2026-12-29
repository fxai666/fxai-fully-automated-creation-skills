---
name: fxai-score-compose
description: 通用配乐技能（用户级单点生成工具＋独立配乐任务链，全视频产线通用）。涵盖舞曲配乐、舞曲编曲、纯音乐、背景音乐、背景音、BGM、短片配乐、视频配乐、广告配乐、短剧配乐、MV 配乐、口播配乐、片头片尾配乐与纯器乐编曲；按场景定曲风与 BPM、排曲式能量曲线、配器分层、卡点 drop 与 cue 表，合成纯器乐音轨或输出配乐规格单。当用户说「配乐 / 做个背景音乐 / 配个 BGM / 生成一段纯音乐 / 舞曲编曲 / 短片配乐 / 口播垫乐 / 视频配乐 / 给这段视频配个乐 / 这段该用什么音乐」或任一产线任务链需要配乐环节时使用。纯配乐需求走本技能独立任务链；视频产线按场景参数挂载本技能的单点生成工具；带词歌曲走 fxai-songwriting / fxai-yue2，曲风词库取词走 fxai-music-style-dict。
agent_created: true
---

# 通用配乐技能（fxai-score-compose）

按场景把「要什么感觉、多快、怎么编、哪里卡点、怎么收尾」编译成 `配乐规格.json` 与纯器乐音频，供所有视频产线搭配使用。

**双定位**：`scripts/score_compose.py` 是单点公共生成工具，一份实现供两处消费——「只要纯音乐／配乐」的需求走本技能独立任务链（8 节点，`score_init.py` 建链）；各主任务链（广告片／短剧／MV／口播／幻灯）在自己的配乐环节挂载同一工具，传该场景参数出配乐，再交由下游渲染或后期合成；舞蹈成片卡点音轨默认走 ACE 音乐生成（`fxai-slide-video/sv_bgm.py --model ace`），本工具作回退。

**覆盖范围**：纯音乐、舞曲配乐、舞曲编曲、背景音乐／背景音／BGM、短片配乐、视频配乐、广告配乐、短剧配乐、MV 配乐、口播配乐、片头片尾配乐、纯器乐编曲。一份实现登记在 `feeder_registry.score`，各链按需调用。

## 本技能文件清单（先读这里，再决定读哪册）

| 文件 | 什么时候读 |
|---|---|
| `scripts/load_score_spec.py` | 开工按环节输出规范 `00`–`09`，附 `--list` / `--validate` / `--stamp` / `--check-stamp` |
| `scripts/score_data.py` | 规范正文唯一真相源，由加载器聚合输出 |
| `scripts/score_compose.py` | 单点生成工具：按场景参数出 `配乐规格.json` 与纯器乐 WAV |
| `scripts/score_init.py` | 独立配乐任务链立项建链（8 节点） |
| `scripts/score_gate.py` | 场景选型 / 配乐规格 / 音质验收门禁 |
| `scripts/task_entry.py` | 任务名黑盒封装（run/gate） |

**确定本次要做什么之后，只读对应的那一册，其余一律不读。**

## 直接开跑

```bash
S=~/.workbuddy-ai/skills/fxai-score-compose/scripts
python "$S/load_score_spec.py" --list
python "$S/load_score_spec.py" 00
python "$S/load_score_spec.py" --validate
python "$S/score_compose.py" "<项目根>" --scene "舞蹈成片" --style "House" \
       --bpm 128 --duration 22.5 --out "dance_bgm.wav"
```

## 铁律速查（常驻）

1. 先定场景任务再选曲风与 BPM；段落按 4、8、16、32 小节排，按小节与八拍计数，以 60/BPM 换算拍长。
2. 能量阶梯上升 15–25%，Break 做对比，Drop 2 强于 Drop 1；区分能量、张力与情绪。
3. 每层只干一件事，底鼓分 Sub/Body/Click，Kick 与 Bass 避让，低频保持单声道。
4. 卡点重点卡强拍与转折点，强鼓点对应动作爆发或硬切，弱拍与空拍对应延续或柔和衔接；演出音画误差 ≤0.3 秒。
5. 结尾先定落定／回想／悬着，再选齐停＋混响尾／滤波收尾／终止式；舞蹈定格 1.5–2 秒与音乐落定拍对齐，齐停收束保持造型与声音同步。
6. 口播垫乐主频避开人声，片头封面与品牌尾卡段按全局口径静音。

## 指针（公共供料与执行层）

| 环节 | 技能 |
|---|---|
| 创意供料与场景定位 | `fxai-creative-dev` |
| 曲风风格词库与三段九子项模板 | `fxai-music-style-dict` |
| 带词歌曲策划与生成 | `fxai-songwriting` / `fxai-yue2` |
| 音乐风格与情绪检索 | `fxai-music-style-dict` |
| 音频分段网格与多参考 lines | `fxai-audio-video` |
| 执行端上传与提交 | `fxai-workflow/comfy_client.py` |

## 独立配乐任务链

纯配乐／纯音乐需求按标准流程建项目、建链、逐节点执行：

```bash
S=~/.workbuddy-ai/skills/fxai-score-compose/scripts
python "$S/score_init.py" "<项目名>" --scene "舞蹈成片" --style "House" \
       --bpm 128 --duration 22.5 --out "dance_bgm.wav" --workspace "<工作区>"
python ~/.workbuddy-ai/skills/fxai-standard/scripts/chain_run.py "<项目根>" next
```

8 节点：`理解需求 → 立项 → 场景选型 → 配乐规格 → 音轨生成 → 音质验收 → 收尾清理 → 验收交付`。

## 跨任务链挂载（单点工具）

| 主任务链 | 挂载环节 | 传参 |
|---|---|---|
| `fxai-dance-video` | 卡点音轨 | 默认 ACE 音乐生成（`fxai-slide-video/sv_bgm.py --model ace`，纯器乐 `[Instrumental]`）；回退本工具 `--scene "舞蹈成片" --style "House" --bpm 128 --duration 22.5 --out "dance_bgm.wav"` |
| 广告／带货片 | 配乐 | `--scene "广告片" --style "Light House" --bpm 112 --duration <片长>` |
| 短剧 | 背景音 | `--scene "短剧" --duration <片长>` |
| 数字人口播／幻灯片 | 垫乐 | `--scene "口播垫乐" --duration <片长>` |

产物扁平落调用方项目根：`配乐规格.json` ＋ 场景约定名的 WAV；规格单与音频偏差 ≤0.2 秒、采样率 44100 Hz、无削波。

## 项目清单（页面按它显示进度）

产物目录建好即建档、每完成一段更新；结构与全部子命令见 `fxai-standard` `scripts/load_std_spec.py 01`。

```bash
P=~/.workbuddy/skills/fxai-standard/scripts/fxai_project.py
python "$P" init "<项目>" --title <名称> --category music --skill fxai-score-compose
python "$P" stage "<项目>" --script 2 --image 0 --audio 1 --video 0
python "$P" memory "<项目>" --add "<一条结论>" --tag 决策
```

记忆随建档生成，开工先读它；写法见 `fxai-standard` `scripts/load_std_spec.py 01`「项目记忆」。
