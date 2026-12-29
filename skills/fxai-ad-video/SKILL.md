---
name: fxai-ad-video
description: 广告视频（广告片）制作管线（用户级）。当用户说「做一条广告 / 广告片 / 广告视频 / 宣传片 / 产品视频 / 招商片 / 种草片 / 产品演示 / 10 秒广告 / 品牌片 / 旅游大片」时使用。覆盖：立项（片型·时长·卖点）→ 广告策划（主张/动机/钩子/证据）→ 口播稿与分镜 → 素材（场景图 / 参考图 / 既有素材）→ 配音与节拍 → 画面混排 → 后期包装（标题卡 / 信息贴片 / 片尾品牌卡 / 字幕 / 封面）→ 成片组装交付。四条路线：产品演示片、品牌蒙太奇、静图运镜旅拍、氛围片。不做：带货先走 fxai-creative-dev、短剧走 fxai-short-drama、MV 走 fxai-singing-mv、纯生图走 fxai-comfyui-image-gen、纯数字人口播走 fxai-digital-human-video。
agent_created: true
---

# 广告片制作 · 任务链管线

把「一个产品 / 品牌 / 目的地」变成一条可投放的广告片。本技能管**广告专属规范**与任务链编排；画面、配音、字幕、贴片按任务名封装调对应技能，只规定广告怎么定、怎么卡、怎么验。

架构与剧情 MV / 短剧 / 口播同构（任务链程序化管线）。判据以门禁脚本为准，本文件只做路由与索引。

**两种叙事模式**（立项 `--narrative` 定死，写进 `制作.json.narrative_mode` 与 `任务链.json` 顶层，判据见规范 04/09）：两模式共用「场景设计 → 分镜设计 → 镜头设计」三段骨架、都演绎剧情；解说式=外置画外旁白、角色不张嘴；剧情式=短剧人物对话、镜内 `<d>` 台词自己说。生成段按模式整链分流。

## 🔴 执行真相源：任务链程序，不是本手册

**本手册只是路牌，不是执行入口。** 顺序：立项生成任务链 → `chain_run.py next`（吐 spec/run/gate）→ 执行 → `chain_run.py run` 写状态与交付验收。手工建目录/起名由 `chain_stray.py` 一票否决。 <!-- std:allow -->

每环节三类内容（用户需求 / 物料与公共锁 / 规范模板）由 `chain_run` 经 feeds 直读、全文提交模型，读不到即拒绝本环节。任务链范式见 `fxai-standard` 14 / 15 册。

## 直接开跑（任务链串行，上一任务过门禁才进下一任务）

```
python scripts/ad_init.py --project=<项目名> --brief=<用户原始需求> \
       [--orientation=landscape|portrait] [--route=A|B|C|D] \
       [--narrative=解说式|剧情式] [--duration=<秒>] [--brand=<品牌名>]
python <fxai-standard>/scripts/chain_run.py <项目> next     # 每步吐出 spec/run/gate
python <fxai-standard>/scripts/chain_run.py <项目> run      # 执行本步，程序写状态+交付验收
python <fxai-standard>/scripts/chain_run.py <项目> status   # 看各环节真实状态
python <fxai-standard>/scripts/chain_audit.py <项目>        # 整链验收打分（≥90 合格）
python <fxai-standard>/scripts/chain_stray.py <项目>        # 越权落盘检测（audit 已接入一票否决）
python scripts/task_entry.py --check                        # 任务名封装体检（mixed 节点 run 非空）
# 理解需求 → 立项 → 广告策划 → 口播脚本 → 场景设计 → 分镜设计 → 镜头设计 →
# 素材生成 → 配音节拍 → 画面混排 → 后期包装 → 成片组装 → 收尾清理 → 验收交付
```

**14 环节、单一职责 + 具名角色 + 门禁 + 任务名黑盒封装**，设计三段与短剧 / 剧情 MV 同构；映射见规范键 09（`load_ad_spec.py 09`）。

## 🚨 开工前置（立项前）

1. 项目用 `ad_init.py` 生成，不手工 `mkdir`；用户原始需求经 `--brief` 落盘 `需求.md`（链首「理解需求」的输入源）。
2. 服务端模式铁律：`fxai-standard/SKILL.md` 服务端模式条——ComfyUI / TTS 只按地址发 HTTP，探不通走云或提示人启动，不自行拉起。
3. 字体白名单见 `fxai-standard` 06 册；经验库按项目数据目录读。

## 规范与模板（程序内置，按需加载，无 md 手册）

🔴 **规范与模板程序内置，无 md 手册**：`specs/` 下 20 份（规范 10 + 模板 10），自带 `KEY/LABEL/TEXT`，由 `load_ad_spec.py` 聚合；改哪份改哪文件、指纹随之变。立项登记为 `ad_spec` feed，`chain_run run` 全文注入。

```bash
python scripts/load_ad_spec.py --list                 # 规范键+模板键+指纹
python scripts/load_ad_spec.py 01 07                  # 规范全文
python scripts/load_ad_spec.py --template 广告策划案    # 模板全文
python scripts/load_ad_spec.py --stamp 03 <项目>       # 写加载凭据
```

| 规范键 | 内容 | 何时加载 |
|---|---|---|
| 01 | 片型与脚本 | 立项定片型/时长、写口播稿 |
| 02 | 分镜与提示词 | 写分镜表、H3 六段式、参考图 |
| 03 | 素材与画面 | 出场景图/参考图、选路线 |
| 04 | 声音与节拍 | 配音、音色、时间码、BGM |
| 05 | 后期与包装 | 标题卡/贴片/片尾卡/字幕/封面 |
| 06 | 组装与交付 | ffmpeg 组装、抽帧、交付清单 |
| 07 | 创意与发想 | 广告策划：主张/动机/阻力/钩子/框架/证据链 |
| 08 | 创意机制库 | 多方向、机制选择、打分、专属性 |
| 10 | 创意总监工作法 | 怎么拍/植入/演绎、案例与拉片 |
| 09 | 任务链与角色分工 | 🔴 跑链必读：14 环节/设计三段/角色映射/叙事模式整链分流/任务名封装 |

## 供料层（每环节取自己要消费的物料）

🔴 **开工某环节先看它要消费什么**：供料拆在 `feeders/`——14 环节各一份 + `_common_locks.py`（5 类公共锁），加载器动态聚合。设计三段按广告侧重挂公共供料层（映射见规范 09），走 `fxai-standard/scripts/feeder_registry.py`。

```bash
python scripts/load_ad_feed.py --list                  # 14 环节 + 5 类公共锁
python scripts/load_ad_feed.py --feeds-for planning    # 某环节全部供料
python scripts/load_ad_feed.py --locks                 # 公共锁定义
python scripts/load_ad_feed.py --role-map              # 环节→角色映射
python scripts/load_ad_feed.py --validate              # 自检
```

每环节角色与职责见 `feeders/<id>.py` 的 `ROLE/HANDOFF_*` + `fxai-ai-legion/data/roles/<角色名>.json`；调整供料只改对应 `feeders/` 文件。

链首「理解需求」读 `fxai-understand-needs/references/01`；资源路径读 `fxai-standard/scripts/load_std_spec.py 10`；收尾清理读 `fxai-project-clean/references/01`。

| 文件 | 什么时候读 |
|---|---|
| `specs/*.py` | 规范/模板真相源：20 份，各维护各的（改则指纹自动变） |
| `scripts/load_ad_spec.py` | 规范/模板加载器：聚合 `specs/` + 指纹凭据 |
| `feeders/*.py` | 供料层真相源：14 环节各一份 + 公共锁一份 |
| `scripts/load_ad_feed.py` | 供料层加载器：聚合 `feeders/` + `--validate` |
| `scripts/ad_common.py` | 跨环节共用判据（档位边界）；单环节数据留门禁脚本 |
| `scripts/ad_init.py` | 立项：生成 任务链.json 等锚点 |
| `scripts/task_entry.py` | 任务名黑盒封装：run/gate 按任务名路由 |
| `scripts/ad_file_names.py` | 广告产物文件名唯一真相源 |
| `scripts/ad_*_gate.py` | 门禁判据（策划/口播/设计三段/素材），程序即规则 |
| `scripts/ad_compliance.py` | 广告法合规词表唯一真相源，各文本门禁共用 |
| `scripts/ad_assemble.py` | 画面混排/拼装：slots/kenburns/concat/mix/endcard/attach |
| `scripts/ad_delivery.py` | 出交付清单、查成片规格 |

只读对应的那一册，其余一律不读。

🔴 **人物出镜表演**（A 路线）：写分镜表前过 `fxai-acting-design`（01/04/06）取表演设计卡，演示镜压到 2 级、动作围绕产品交互；只供料不写 H3。B/C/D 不走。

🔴 **画面预演**：人物片要预演时走 `fxai-storyboard-previz`（01/03/04）；10–30 秒片 1–2 镜号、4–6 帧。

## 铁律速查（广告专属判据，程序已实现的不在此复述）

1. **标准只从本技能取**：时长/字数/镜长/字号/避让位经 `load_ad_spec.py` 读对应规范键；旧片只作素材与对比样本，不作参数依据。
2. **主张分三档**：资料明确 / 待核实 / 创意表达；只有第一档能进口播与贴片做承诺（规范键 07，门禁 `ad_planning_gate.py`）。
3. **一条片一个购买动机**：功能 / 情绪 / 社交三选一当主线，第二个动机另做一条（规范键 07，门禁同上）。
4. **一条片解一个阻力**：不知道 / 不相信 / 不需要 / 嫌麻烦 / 嫌贵 / 替代够用，先定是哪条（规范键 07）。
5. **钩子就是第一句**：删掉第一句片子仍成立即钩子被埋，重写第一句（规范键 07）。
6. **每条卖点挂一条证据**：参数、演示、对比、第三方四选一；挂不上降级为情绪句（规范键 07）。
7. **专属性过测试**：品牌名换占位符后脚本仍成立即创意没立住，回规范键 08 换机制。
8. **先定稿再出画面**：口播稿定字、分镜定镜长，之后才提交生成；画面出完再改稿＝重跑。
9. **时长按档位表定**：广告不套短剧 60s 下限，10s 两镜照常放行（规范键 01）。
10. **口播字数 = 目标时长 × 5**（4.5–5.5 字/秒，含停顿），超出压字不压语速；一句一行、行内≤25字（规范键 01，门禁 `ad_script_gate.py`）。
11. **画面内零文字**：字幕、标题、贴片一律后期加；提示词只写画面（规范键 02，门禁 `ad_design_gate.py`）。
12. **贴片只补参数**：信息贴片补口播未说的参数，不复读口播原句；避开人脸与字幕区。
13. **一镜一个方向的动作**：同一镜只写一个方向的位移或开合，反向动作另起一镜（规范键 02）。
14. **相邻镜同机位**：两镜衔接靠同机位参考图，景别跳变由参考图解决。
15. **全片一套规格**：分辨率 / 帧率 / 音轨在立项单定死，混剪素材先统一转码再拼。
16. **抽帧验收**：每段中点抽帧拼联络表，核对卖点、人物、贴片位置；日志成功不算通过。
17. **交付码率上限 2000 kbps**：从最高质量源一次成型，不为凑数值二次压缩（`video_bitrate.py` 实测）。
18. **广告法合规**：`scripts/ad_compliance.py` 单一真相源；`--list` 前置注入文案/台词，后置 `audit()`/`audit_lines()` 共用；红线写 `制作.json.banned_words`；AI 标识走 `fxai-common/aigc_mark.py`。

## 产物与命名

- 产物只落 `<工作区>/<项目名>/`，交付物放项目根，中间件进 `_tmp/`（fxai-standard 01 册）。
- 文件名唯一真相源 `scripts/ad_file_names.py`；文本创作文档由 `文件索引.json` 映射为 `<步骤序号>_<任务名称>_<文档序号>_<逻辑名>.md`。
- 成片名带分辨率后缀：`成片_<实测分辨率>.mp4`；每条成片对应 `delivery.json` 与 `交付清单.md`（`ad_delivery.py` 生成）。

## 指针（跨技能事实源）

| 环节 | 技能 |
|---|---|
| 场景图 / 角色四视图 | `fxai-scene-gen`、`fxai-fourview-gen`、`fxai-role-management` |
| 视频生成（H3 / multi 模式） | `fxai-short-drama`、`fxai-audio-video`、`fxai-h3-video-prompt` |
| 配音 / 文案语气 | `fxai-voiceover`、`fxai-voiceover-script` |
| 字幕 / 标题卡 / 信息贴片 / 封面 | `fxai-lyric-subtitle`、`fxai-title-card`、`fxai-infocard`、`fxai-poster` |
| 发布物料（公众号） | `fxai-weixin-gzh-publisher` |
| 字体白名单、目录纪律 | `fxai-standard` 06 册 / 01 册 |
| 任务链范式 / 验收标准 | `fxai-standard` 14 册 / 15 册 |

## 项目清单（页面按它显示进度）

产物目录建好即建档（清单契约见 `fxai-standard` 01 册）：

```bash
P=~/.workbuddy/skills/fxai-standard/scripts/fxai_project.py
python "$P" init  "<项目>" --title <名称> --category ad --skill fxai-ad-video
python "$P" stage "<项目>" --script 3 --image 1 --audio 1 --video 1
python "$P" memory "<项目>" --add "<一条结论>" --tag 决策
```

记忆随建档生成，开工先读它；写法见 `fxai-standard` `references/01-产出铁律.md`「项目记忆」。
