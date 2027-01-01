---
name: fxai-creative-dev
description: 创意开发层（用户级，位于理解需求之后、选产线之前）。给一段文字加几张图片或零散素材，或从零提出创作意图，按素材盘点与命题 → 策略定位 → 方向发散与机制选择 → 比稿与形态决策 → 方案包与派单卡五步，产出创意方案包与产线派单卡，用户确认后自动接续对应生产任务链（广告片/短剧含情景剧/剧情 MV/演唱式 MV/舞蹈成片，带货视频按出镜形态分派到广告片/数字人口播/短剧/幻灯片口播，未涵盖形态默认进短剧任务链）。当用户说「带货视频 / 卖货视频 / 电商带货 / 帮我做一首 MV / 帮我做一个短剧 / 帮我生成一个广告 / 做一支舞蹈视频 / 我不知道怎么做 / 你来创意 / 帮我们进行创意 / 有素材但不知道做成什么 / 这几张图和这段话能做成什么 / 帮我想个创意 / 出几个创意方向 / 素材转创意 / 创意策划 / 创意提案 / 比稿 / 把这段文字和图片做成创意广告或创意短片或情景剧」时使用。不做画面生成、不做渲染、不做字幕封面与发布，成片走对应制作管线。
agent_created: true
---

# 创意开发层（fxai-creative-dev）

把零散文字、图片与素材编译成「做什么 + 怎么做」的可执行创意方案，再分流到各制作管线。策划前先过 `fxai-understand-needs` 拿到用途、受众与硬约束的用户确认。

🔴 **创意层＝供料层（所有管线统一口径）**：`创意方案包.md` 与 `产线派单卡.md` 只提供故事、人物关系、意象链、道具、情绪与轴线等**指导性供料**，不是下游的镜头骨架或硬约束。各产线（剧情 MV／短剧／广告／数字人／演唱 MV 等）消化这份供料时，必须按**本产线自己的规则**推导场景数、镜数、镜长、资产注册与门禁——例如剧情 MV 的场景与镜长须由 `歌词时间轴.json` 的真实发声窗经 `engine_duration.plan_scene` 求得，创意层给的场景分组与镜数仅作参考、不替代管线算法；创意供料与管线规则冲突时，以管线规则为准，下游自行消化供料。

## 本技能文件清单（先读这里，再决定读哪册）

| 文件 | 什么时候读 |
|---|---|
| `scripts/load_creative_spec.py` | 开工先 `--stamp`，再按当前步骤加载 `01` 素材盘点与命题 / `02` 策略定位 / `03` 方向发散与机制选择 / `04` 比稿与形态决策 / `05` 方案包与派单卡交付；`06` 既有方法论集成索引（各步加载哪些已有真源）；`07` 门禁判据表。附 `--check-stamp` |
| `scripts/creative_entry.py` | 执行入口：`init` / `step` / `gate` / `render` / `launch` / `status`；改字段判据与门禁逻辑时读 |
| `scripts/creative_launch.py` | 产线接续器：形态→产线映射、自动建链、注入交接物、吐出第一环节；改接续规则时读 |
| `scripts/creative_data.py` | 规范正文唯一真相源，由加载器聚合输出，直接消费输出 |

**确定本次要做什么之后，只读对应的那一册，其余一律不读。**

## 直接开跑（五步串行，前一步门禁 0 才进下一步）

```bash
S=~/.workbuddy/skills/fxai-creative-dev/scripts
python "$S/creative_entry.py" init "<项目>" --brief "<用户原始需求>" \
       --pipeline "广告短片|剧情广告|解说广告|配音广告|情景剧|短剧|剧情MV|演唱式MV|数字人口播|幻灯视频|舞蹈成片" \
       --expression "内置台词|外置语音"
python "$S/load_creative_spec.py" --stamp "<项目>"
python "$S/load_creative_spec.py" 01
python "$S/creative_entry.py" step "<项目>" 01 --data "<步骤01.json>"
python "$S/load_creative_spec.py" 02
python "$S/creative_entry.py" step "<项目>" 02 --data "<步骤02.json>"
python "$S/load_creative_spec.py" 03
python "$S/creative_entry.py" step "<项目>" 03 --data "<步骤03.json>"
python "$S/load_creative_spec.py" 04
python "$S/creative_entry.py" step "<项目>" 04 --data "<步骤04.json>"
python "$S/load_creative_spec.py" 05
python "$S/creative_entry.py" step "<项目>" 05 --data "<步骤05.json>"
python "$S/creative_entry.py" render "<项目>"
python "$S/creative_entry.py" launch "<项目>"        # 用户确认后自动接续下游任务链
# MV 接续可补：--song "<歌名>" --cast "<套系key>" 或 --avatars
python "$S/creative_entry.py" status "<项目>"
python "$S/load_creative_spec.py" --check-stamp "<项目>"
```

`--pipeline` 可省：用户已说要做广告短片/剧情广告/解说广告·配音广告/情景剧/短剧/剧情 MV/演唱式 MV 时先锁产线，03 步只在该产线内发散；表达方式二选一并从形态词自动派生：内置台词（镜内对白）→ 广告 `剧情式` / 短剧 `内置台词`；外置语音（画外旁白/配音、画面只做演绎）→ 广告 `解说式` / 短剧 `外置语音`（解说短剧、配音短剧）。未指定时 04 步定产线，无更明确适配默认进短剧任务链。`launch` 自动调下游建链入口、注入方案包与派单卡、跑 `chain_run.py next` 吐出第一环节；MV 需歌名与 `--cast`/`--avatars` 选角路线。接续只到建链 + 吐出第一环节，不自动执行生成或拉起本地服务。

每步 `06` 指明该步骤要额外加载的既有唯一真源命令；`07` 给出各步必填字段与门禁判据。

## 铁律速查（常驻）

1. 🔴 **五步串行递进**：素材盘点与命题 → 策略定位 → 方向发散与机制选择 → 比稿与形态决策 → 方案包与派单卡，前一步门禁退出码 0 才进下一步。
2. 🔴 **集成走指针，规范只存一份**：广告策划与创意机制库读广告规范 07/08/10，多图整合与故事弧读画面预演 01/02/08，短剧爆款读短剧公式，画面感与可拍走公共库；本层只维护五步操作法与交接契约，字段索引见 `06`。
3. 🔴 **一步一交付**：`01` 交世界观基准与唯一反应点；`02` 交唯一动机、阻力与卖点证据链；`03` 交 2–3 个六轴至少三轴不同的方向；`04` 交用户确认的三问提案与唯一产线；`05` 交创意方案包与产线派单卡。
4. 🔴 **反应点十二字内、主张三档、证据四型**：只有资料明确档进承诺与口播，每条卖点挂参数/演示/对比/第三方之一，专属性经占位符替换测试。
5. 🔴 **单镜号 ≤15 秒、衔接对三选一**：故事弧五段因果倒念检验，可拍性逐句落到具体动词、具象实物与光影具体值。
6. 🔴 **交接写实际落盘路径，确认后自动接续**：派单卡写清目标产线、链首入口、交接物路径、硬约束与验收点；`launch` 按卡自动建链、注入交接物并吐出第一环节，不重复做需求澄清与创意策划。未涵盖形态默认进短剧任务链；剧情 MV 与演唱式 MV 分属两条产线；表达方式统一抽象为「内置台词 / 外置语音」，外置语音已整链支持广告片（解说式）与短剧（解说/配音短剧），其余产线不拿相似能力凑数。
7. 🔴 **产物落当前工作区固定目录**，一件事一个固定目录、同名覆盖，过程数据进 `_tmp/`，交付清单核对后收尾。

## 指针（跨技能依赖）

- 理解需求与用户确认 → `fxai-understand-needs`
- 广告策划、创意机制库、创意总监工作法 → `fxai-ad-video/scripts/load_ad_spec.py 07 08 10` 及 `--template 广告策划案`
- 带货商品供料层（商品档案、卖点证据、主播与场景素材、带货分镜骨架） → `fxai-ecommerce-video`
- 舞蹈动作编排与镜头设计公共供料层（11 册资料 + 5 份数据、13 种供料方式，全管线通用） → `fxai-dance-design`
- 多图整合、故事弧、画面感判据 → `fxai-storyboard-previz/scripts/load_fxai-storyboard-previz_spec.py 01`、`02`、`08`
- 短剧爆款结构 → `fxai-short-drama-script/specs/spec_15.py`
- 镜头语言与可拍规范 → `fxai-standard/scripts/load_film_spec.py 16`、`load_shootable.py public`
- 导演与表演推理 → `fxai-directing-design/scripts/load_rules.py director`、`fxai-acting-design/scripts/load_acting.py full`
- 下游产线 → `fxai-ad-video` / `fxai-short-drama`（含情景剧、兜底）/ `fxai-story-mv` / `fxai-singing-mv` / `fxai-digital-human-video` / `fxai-slide-video` / `fxai-dance-video`

## 项目清单（页面按它显示进度）

产物目录建好即建档、每完成一段更新。

```bash
P=~/.workbuddy/skills/fxai-standard/scripts/fxai_project.py
python "$P" init  "<项目>" --title <名称> --category other --skill fxai-creative-dev
python "$P" stage "<项目>" --script 2
python "$P" memory "<项目>" --add "<一条结论>" --tag 决策
```
