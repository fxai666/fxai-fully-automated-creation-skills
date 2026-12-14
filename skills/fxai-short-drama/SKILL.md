---
name: fxai-short-drama
description: 短剧自动化生成管线。当用户说「做一集短剧/自动生成短剧/出新一集/批量生成多镜头短剧」时使用。流程：需求理解→剧本→分镜→角色四视图+场景图→H3 六段式对白提示词→Ref2VA 批量生成→自动合并→母版目检。表演/打斗/舞蹈/预演向 fxai-acting-design / fxai-combat-design / fxai-dance-design / fxai-storyboard-previz 取料；后期走 fxai-video-postprocess，发布走 fxai-browser-publish。
---

# 短剧自动化管线（fxai-short-drama）

核心 `drama_pipeline.py`（唯一真相源）；视频工作流 `fxai-workflow/shortdrama-minimax-filmdrama-api.json`；角色/场景图复用 `fxai-fourview-gen` / `fxai-scene-gen`。

## 本技能文件清单（先读这里，再决定读哪册）
| 文件 | 什么时候读 |
|---|---|
| `references/01-提示词规范.md` | 写镜头提示词前（数据规范、六段式、排版、六要素） |
| `references/02-自查门禁.md` | 写完提示词、提交前（三轮 `_audit.py` 判据） |
| `references/03-字幕与对齐.md` | 显式做字幕/对齐时（默认不跑；抑制、`<d>` 写法、烧录、镜头锚定） |
| `references/04-分段与时长.md` | 算时长、判段位、定重渲镜时（H3 公式、段映射表） |
| `references/05-项目档案与资源.md` | 建项目 / 新一集、配目录、搬资源、换服务器 |
| `references/06-生成与交付.md` | 提交渲染、单镜重生成、封面提示词、验收；多平台物料为可选增强（默认不跑） |
| `references/07-任务链与门禁.md` | 跑管线、逐环节过门禁、查任务序列与来源登记时 |
| `drama_init.py` / `drama_gate.py` | 立项建任务链 / 各环节出口门禁（要跑才看） |

**确定要做什么后只读对应一两册。**

## 铁律速查（常驻）

判据与填法见 `references/02-自查门禁.md`，入口命令见 `references/06-生成与交付.md`。

1. 单集 ≥60 秒、单镜 3–10 秒；台词逐字一致；镜号从 1 连续、无重复缺号。
2. 结束索引 `-1`。
3. `<Subject N>` 全称引用；`(Sx)` 按开口先后从 S1 连续排，开口的人占连续主体号（第一个开口的既是 `(S1)` 也是 `<Subject 1>`），不开口的人排在其后。
4. 主体定义只写身份词一句，不写颜色款式材质。
5. 提交前 `audit_gate()` 三轮自查全绿。
6. `suppress_subtitles` 默认开；负向内容并入摘要末句，不新开段。
7. 单镜返修走 `rework_shot`，多场不连续指定走 `rework_scenes` / `--scene`；收尾判据＝母版替换 + 清单同步。接上一段而成片/接点缺失时，先用 `fxai-video-relay-frame` 造续接 PT（见 06 册）。
8. 视线写落点。
9. 资源存在性只走接口：`GET /fxai/down/file` 或提交被 `queued`。
10. 上传走 `comfy_client` 的 opener。
11. 长任务用 `comfy_watch.py wait <pid>`，默认无限等终态；同一 `prompt_id` 只提交一次。
12. whisper 只借时间，文字用台词真值。
13. SRT 路径用相对 basename + `cwd`。
14. 字幕上屏无标点；标点只用于断句与计时。
15. 封面提示词必写、执行归后期（`fxai-video-postprocess`）。
16. 每张场景图配 `assets/场景规格/<序号>.json`，`verified_at` 非空，`preflight()` 逐镜比对。
17. 多站点物料默认不跑；发布以 `fxai-browser-publish` 为准。
18. 生成到合并成片即止；拿到 merged 立刻调 `acceptance_raw` 落盘，只回写令牌不算完成。
19. 台词行 `说：` 前零引导语；表情、状态、语气、对谁说拆成独立动作拍。
20. 🔴🔴 **先读清单后设计**：写镜前读该场景 `assets/场景规格/<序号>.json`，按登记物件/方位/状态编排。`scene_spec.gate_design_from_specs` 逐镜强检清单、`verified_at`、物件、方位、锚点；随身道具不进清单。见 02 册 29。
21. 🔴 **叙事连贯性整集门禁**：`narrative_gate.audit_episode(SHOTS, ROOT)` 检同场景续接 `relay_reason`、道具状态连续、台词因果角色不串位。
22. 🔴 **一场景一规格文件**：`assets/场景规格/<序号>.json` 含光调/机位/物件方位状态/空区，`verified_at` 非空；并入大清单或 project_def 均不通过。
23. 🔴🔴 **台词点名必须在场**：`<d>` 点名且剧情参与时，该人须在本镜 subjects；纯背后提及写 `named_exempt={"角色名": "理由"}`。`narrative_gate.audit_named_present` 硬拦。见 02 册 23。
24. 🔴🔴 **相邻同场景续接**：同场景、人物只进不出/只出不进须续；断因只认换机位/景别跨档/时间跳，整批换人才断。一条链小于 4 镜（`RELAY_RUN_LIMIT=3`），`relay` 标在前一段；`relay=False` 镜返修保持无接点。
25. 🔴🔴 **多人站位错开**：多人分列左/中/右成三角、写「彼此不遮挡」；一台前一台后是合法对话构图。`audit_staging_overlap` 硬拦。
26. 🔴🔴 **对谁说话看向谁**：台词以称呼开头时，视线落点对准被点名的人；台词后的转头属下一句准备。`audit_gaze_addressee` 硬拦。
27. 🔴🔴 **返修镜接缝连续**：`--rework-shots` 提交时跑 `narrative_gate.audit_rework_continuity`，打印 `rework_context_report`；`shots` 传全集。见 06 册、02 册 27。
28. 🔴🔴 **场景层白名单模板**：写镜前播报白名单卡（可用物件→合法方位+状态+空区）；`scene_spec.audit_zone_whitelist` 只放行单主体站位、台前台后对话两种模板。见 02 册 30。
29. 🔴🔴 **动态拆集**：每集一条因果链；超单集上限（默认 180s，`MAX_EPISODE_SECONDS`）按事件边界拆两集、后续集数顺延（N→N+1）。`check_episode_duration()` 上下限都卡；见 04 册。
30. 🔴🔴 **公共场景群演在场**：有宾客的公共场景，场景图带人，每镜建场句写一句群众状态。见 02 册 31。
31. 🔴🔴 **同框比例**：3–4 人同框写方位分散 + 半步/一步距离 + 姿势有差；身高、头身比、「同一水平线」由门禁拦下。见 H3 5.1.1。
32. 🔴🔴 **人物与道具进出场**：换场景/换组合按剧情写进出动作：新来的走进来、离开的走出画面，道具同理。见 H3 5.1.2。
33. 🔴🔴 **群众各自动作**：群像写三种以上不同动作，每镜换一组。见 H3 5.1.3。
34. 🔴🔴 **开口者占连续主体号**：按开口先后从 S1 连续排，开口的人占连续主体号，不开口的人排其后；跳号由 `h3_format_gate` 拦下。见 02 册 41。
35. 🔴🔴 **场景规格登记入口与站位**：`<序号>.json` 须有 `ingress`（通道名/从哪缘进/沿什么走/通到哪块地面）与 `stations`（`where` 抄进提示词）；`audit_shot` 拦无入口与未登记侧进场。见 02 册 42。
36. 🔴🔴 **动作以时间戳锚定（硬门禁 `h3_format_gate._audit_speech_content_time`）**：动作时点写时间戳或「说句中段 / 说话中间」；「说到××时 / 念到××时 / 讲到××时」由门禁拦下。见 02 册 44。
37. 🔴🔴 **音色参考摘要标签（硬门禁 `h3_format_gate._audit_cross_section`）**：有 `<Audio N>` 时，摘要按延续分析音频用途写标签：`reference` → `[reference generation + audio reference]`；`fully_copy` → `+ audio reuse`。见 02 册 45。
38. 🔴🔴 **开场即说话从第一帧起（硬门禁 `h3_format_gate._audit_detail`）**：首句台词 `At 00:00.000`。动作链 `[Shot 1]` 建场行不带 `At`，两条规则分开。见 02 册 46。
39. 🔴🔴 **续接链先整链设计再分配**：`relay:true` 连通镜视为同一连续场景；先画整链「起→保持→收」（手势收回、上镜末姿态=下镜首姿态），再分配到各镜。见 `fxai-acting-design` 08 册 §4.5。
40. 🔴 **服务端数据增删查走接口**：续接帧、角色库、配置、资源、任务全部走对应接口（全局规范铁律 20 / `fxai-standard` 07 册）；续接帧用 `drama_pipeline.delete_relay()` / `ensure_relay_for_rework()`，段号见 06 册。
41. 🔴 **任务链串行 + 全环节门禁**：按 `任务链.json` 逐任务递进，前序产物齐全且门禁退出码 0 才进下一步（`chain_run.py next`）。每环节「来源入→职责→门禁出」，全挂门禁、零裸奔，`init` 自检无空 gate；门禁只验本环节产物、来源无关。环节枚举见「直接开跑」，判据见 07 册 / `fxai-standard` 14 册。

## 供料层接入（写分镜 / 提示词之前）

按镜号类型先取供料再写 H3 提示词——供料层只出中间产物，不写提示词、不提交：

| 镜号类型 | 取哪个能力 | 接到哪 |
|---|---|---|
| 文戏（默认几乎所有镜） | `fxai-acting-design` | 逐镜表演设计卡第 4/6/7 栏→「详细描述 + 时间轴动作拍」 |
| 双人镜 | 同上 **08 册互动与调度** | 互动节拍+主朝向，**写进 `[Shot 1]` 建场句**，不写台词后动作拍 |
| 续接镜组（先于逐镜） | 同上 **08 册 §4.5** | `relay:true` 连通镜当**一条续接链**，「起→保持→收」整链动作分配各镜 |
| 面部表情（每镜） | 同上 **09 册** | 底色→过渡→落点，说话人与听者两条线都写；**不进台词行** |
| 打斗 / 舞蹈 | `fxai-combat-design` / `fxai-dance-design` | 招式术语 / 三段式舞步当动词写进描述 |
| 先看画面定站位 | `fxai-storyboard-previz` | 宫格线稿给用户过目，**只预演、不改提示词** |

- 🔴 供料只在写提示词**前**取，本技能不自造表演/招式/舞步/预演规范；表演设计非可选（缺卡会出「演情绪」假人动作），情绪词先编译成具象动词+身体部位+时间量。供料卡进项目目录。
- 🔴 **先判片型再写**：对话式 `pattern="dialogue"`（默认）、直播式 `"anchor"`、讲解式 `"narration"`；判错会变「说给搭档听」或「自说自话」。

## 开工前置

🔴 先读 `fxai-workflow/SKILL.md` 的 ComfyUI 服务端模式铁律：服务由控制台启停、只按地址发 HTTP；8188 探不通走云或提示人启动，地址取全局配置 `comfy_url`+`comfy_cloud_url`，模板与参考图口径见 05 册。读经验库「顽疾」「已确认」优先遵守。封面/字幕出字前读 `fxai-standard` 06 册：字体只从白名单选（标题得意黑、正文/字幕 Noto Sans SC）。

## 直接开跑（任务链串行，上一任务门禁过才进下一任务）

```
python drama_init.py <新集目录> --ep <集号> [--name <集名>] --brief=<用户原始需求>  # 立项：落盘 需求.md + 建骨架 + 任务链.json
python <fxai-standard>/scripts/chain_run.py <集目录> next       # 每步查下一可执行任务（递系统提示词 + 需求.md）
# 理解需求→立项→剧本分镜→角色图(生成/复用)→角色图质检→场景图(生成/复用)→场景图质检
#   →对白提示词→逐镜渲染与合并→字幕封面→收尾清理→验收交付
```

首步「理解需求」走通用技能 `fxai-understand-needs`（`NeedsFlow`）：对话澄清 + 用户确认后门禁才放行，手册见其 references/01。

各环节全挂门禁、零裸奔：`python drama_gate.py <集> <环节>`，`init` 自检无空 gate。🔴 门禁过即自动生成该环节交付清单（`drama_manifest.py`）；提示词只登记不改格式。环节枚举/判据/清单格式/来源见 07 册。

## 入口命令

`python drama_pipeline.py --check`（自检）；出 merged 后**第一时间**调 `acceptance_raw(project_root, ep, pid=pid)` 落盘无字幕母版并目检（不得只回写令牌）——字幕/封面/后期默认不跑，后期走 `fxai-video-postprocess`（上线加 `--template compliance`）。单镜重渲、问进度见 06 册；发布走 `fxai-browser-publish`。

## 项目清单（页面按它显示进度）

产物目录建好即建档、每完成一段更新；结构见 fxai-standard 01 册。

```bash
P=~/.workbuddy/skills/fxai-standard/scripts/fxai_project.py
python "$P" init    "<项目>" --title <名称> --category drama --skill fxai-short-drama
python "$P" episode "<项目>" --no 1 --name <集名> --dir "1、<目录名>" --script 2 --image 0 --audio 0 --video 0
```
