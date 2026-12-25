# 03 · 编曲流程与 ARR-SPEC

> 何时读：出编曲方案、填 ARR-SPEC、自查不过、把规格单交出去时。

## 本册结论

产出**不是音频，是一份 ARR-SPEC**（编曲规格单）。音频由后端生成，规格单决定它长什么样、以及怎么验收它。

根本立场：AI 味不是音色问题，是没有人做过选择——整套流程是一台强迫做选择的机器。

## 1. 阶段表 S0–S7

每个阶段有明确产出与门禁；门禁不过不许进下一阶段。 <!-- std:allow -->

| 阶段 | 做什么 | 产出 | 门禁 |
|---|---|---|---|
| S0 立意 | 把 brief 变成「只干一件事」 | `intent` 四项 | ★ 四项齐全，`borrow` 不得只写歌名 | <!-- std:allow -->
| S1 骨架 | 定调、拍、速度、曲式表 | `meta` + `form` | 段落首尾相接；不得全是 8 的倍数 | <!-- std:allow -->
| S2a 材料与发展 | 定主题动机、原始陈述在哪段、每段拿它做什么 | `material` + `form[].development` | motif 与 `stated_in` 非空；每段 development 都填；填 `new` 的不过半 |
| S2b 旋律与和声 | 写主旋律、和声进行、必要对位 | `form[].harmony` + `harmony_letters` | 双记号都要有；至少一段有调外和弦 |
| S3 编制 | 谁在场、什么时候进退、占什么频段 | `arrangement` 全段 | 能量曲线必须有下降；至少一件乐器提前退场；至少一个减法事件 |
| S4 演唱与混音意图 | 怎么唱、声场怎么摆 | `vocal` + `mix_intent` | 力度逐段不同；副歌逐遍有变化；宽度至少两种取值 |
| S5 编译 | 规格单 → 各后端输入 | `render.*` | 按 §3 的 20 条自查 |
| S6 生成 | 跑后端取多版 | 音频 | 按 `honors` 决定哪些字段可指望 |
| S7 验收 | 先算再听 | 照做率 + AI 味旗标 | 见 04 册 |

★ 三条不许跳的顺序： <!-- std:allow -->

1. `intent` 不齐不许写 `form` <!-- std:allow -->
2. 20 条不过不许编译——不过说明规格没写完，不是挑刺 <!-- std:allow -->
3. 照做率不过不许用耳朵返工——先改规格重生成，耳朵是最后一小步 <!-- std:allow -->

## 2. 动笔前必填

### 2.1 intent 四项

| 字段 | 判据 |
|---|---|
| `one_thing` | 只干一件事，一句话，不许「既…又…」 | <!-- std:allow -->
| `reference_pair` | 恰好 2 项，每项写清借哪一点；「借氛围」视为未填 |
| `listener_situation` | 在哪听、听第几遍、注意力多少 |
| `emotional_arc` | ★ 必须有转折，一路向上等于没写 |

### 2.2 主题材料

`material.motif` 写音程轮廓、节奏型、长度，写到能认出来；`stated_in` 是原始陈述所在段落 id；`development_mode` 从加工处理 / 展衍 / 对比里选一个主导。

### 2.3 风格混合：不是调匀，是分维度签字

边界是分工，不是禁令——混合是写下来的选择，污染是没人选。写 J-Pop 时借一个 city pop 的裏和弦、写中国风时低音走 808，只要在 `style_layers` 里写明哪个维度归谁，就是合法混合。

做法：`meta.style_layers` 填 `{skill, role: base|overlay, owns: [维度…]}`；`fusion_note` 一句话说为什么成立。`owns` 是封闭集合，只能从这十四个里选：`harmony`、`melody`、`groove`、`low_end`、`fill_policy`、`instrumentation`、`color_instruments`、`timbre`、`arrangement_hook`、`vocal_delivery`（可拆 `_verse`/`_chorus`）、`form`、`mix`。要分配的东西不在表里，归到最接近的并在 `fusion_note` 说明，不自造名字。

三条规则：每个维度只有一个 owner；每层至少拥有一个维度；`fusion_note` 非空。

## 3. 20 条自查

写规格单前先读 `templates/arr-spec.template.yaml`，照字段名填。写完自己逐条过，结果写进 `checks.self_audit`。**这是判据不是铁律**：不过的改掉，或一句话写明为什么这首歌就该这样。写了理由的偏离是合法选择。不得为此写脚本。 <!-- std:allow -->

| # | 自查问法 | 对照字段 |
|---|---|---|
| 1 | `intent` 四项都填了？`reference_pair` 恰好 2 项且每项写了借哪一点？ | `intent` |
| 2 | 各段 `start_bar` 首尾相接？ | `form` |
| 3 | 至少一段 `bars` 不是 8 的倍数？ | `form[].bars` |
| 4 | `energy_curve` 的 key 集合 == `form` 的 id 集合？ | `energy_curve` |
| 5 | 能量曲线至少下降一次？ | `energy_curve` |
| 6 | `subtraction_events` ≥ 1？ | `subtraction_events` |
| 7 | 每件乐器有 `entry`；至少一件 `exit` 不是 `end`？ | `roster` |
| 8 | `arrangement_hook.what` 非空？ | `hooks` |
| 9 | 至少一个非 Intro/Outro 段有调外和弦或转调标记？ | `form[].harmony` |
| 10 | `fill_policy.bars` 不是公差 4 的等差数列？ | `groove` |
| 11 | `push_pull` 至少一项 `offset_ms ≠ 0`，且每项是 `{part, offset_ms, note}` 字典？ | `groove` |
| 12 | `width_map` 至少两种取值？ | `mix_intent` |
| 13 | `style_prompt` 非空且无 epic/emotional/beautiful；段落标签若手填则与 `form` 段数顺序一致？ | `render.suno` |
| 14 | `Σbars × 每小节拍数 ÷ tempo × 60` 与 `target_duration` 偏差 ≤ 10%？ | `meta` |
| 15 | 有人声时 `dynamics_by_section` 至少两种取值？ | `vocal` |
| 16 | 有人声时 `chorus_variation` 非空？ | `vocal` |
| 17 | 多风格时：恰好一个 base；每维度一个 owner；每层至少一个维度；`fusion_note` 非空？ | `meta.style_layers` |
| 18 | `material.motif` 与 `stated_in` 非空；每段 `development` 填了；`new` 不过半；至少一段 `repeat` 或 `recap`；副歌各遍不全是 `new`？ | `material` |
| 19 | 和弦拼写全 ASCII，后缀在封闭集合（`maj7`/`m7b5`/`dim`，不写 △ ø ° ♭ ♯ ×）？ | `harmony_letters` |
| 20 | `key` 是「主音 major/minor」；`mode` 在枚举内；段名在封闭集合内；`subtraction_events[].at` 是 `{section, bar_offset}` 结构不是句子？ | `meta` / `form` |

**YAML 自查**：列表字段的 `- {…}` 条目下面不得挂 `note:` 键；冒号后有空格；值里有冒号的加引号；缩进统一两格。 <!-- std:allow -->

### 3.1 不过怎么办

不过通常指向一个没读的环节，而不是需要硬填：

| 不过的条目 | 去看 |
|---|---|
| 1 | §2.1 回去想清楚 |
| 2、3、14 | 04 册段落比例与时长 |
| 4、5 | 04 册能量曲线 |
| 6 | 04 册减法 |
| 7 | 04 册编制进退场 |
| 8 | 04 册钩子布局 |
| 9 | 和声单调：加调外和弦或转调 |
| 10、11 | 律动：fill 位置与 push/pull |
| 12 | 宽度恒定：给 `width_map` 至少两种值 |
| 13 | 编译不完整：05 册 |
| 15、16 | 人声力度与副歌变化 |

豁免写进 `checks.exemptions` 且必须带理由；静默跳过视为没写完。

## 4. 生成后端默认倾向对照

后端在无指令时滑向左列，ARR-SPEC 的字段就是为了拉回来：

| 后端默认倾向 | 对抗字段 | lint |
|---|---|---|
| 段落等长、都是 8 的倍数 | `form[].bars` | #3 |
| 能量单调上升到底 | `energy_curve` | #5 |
| 开场就把乐器铺满 | `roster[].entry` | — |
| 所有乐器从头响到尾 | `roster[].exit` | #7 |
| 只加不减 | `subtraction_events` | #6 |
| 每 4 小节一个过门 | `fill_policy.bars` | #10 |
| 全声部严格对齐网格 | `groove.push_pull` | #11 |
| 人声全程一个力度 | `vocal.dynamics_by_section` | #15 |
| 副歌逐遍原样复制 | `vocal.chorus_variation` | #16 |
| 立体声宽度全曲不变 | `mix_intent.width_map` | #12 |
| 时长永远 3:30 | `meta.target_duration` | #14 |
| 没有非人声记忆点 | `hooks.arrangement_hook` | #8 |

## 5. 不归本册的东西

| 内容 | 归哪 |
|---|---|
| EQ 频点、压缩比、混响参数、总线链、母带 | 混音职能；本册只给 `mix_intent` 意图 |
| 影视音效、Foley、环境声 | 声音职能 |
| 跟画面走的配乐结构、cue sheet | 配乐职能 |
| 歌词写作、押韵、意象、叙事人称、倒字、协音 | 01 / 02 册 |

词的三种情况：用户没提词 → 可出可不出，出了记一条「词未经作词工序」豁免；明确要纯音乐 / 器乐 → `vocal` 留空；明确要词 → 必须出词，有同一首歌的歌词就照它，没有就按 `vocal` 写并记豁免。示意人声节奏时用占位音节（da-da / 拉拉）或 X 标记。

## 6. 对外接口

本册管作曲与编曲决定，产出 ARR-SPEC，对外只经规格单。

| 职能 | 交出去 |
|---|---|
| 作词 | 共享六字段；`vocal.phrasing/breath_points`、`hooks.vocal_hook`、`intent.emotional_arc`、各段 `melody_register` |
| 混音 / 母带 | `mix_intent`（只写意图）、`roster`、`depth_map`、`spectrum_budget`、`subtraction_events`、`vocal.pitch_policy/stacking` |
| 配乐 | 速度与段落时间字段、`material`、`hooks.arrangement_hook`、`energy_curve` |
| 剪辑 | 时间字段、`subtraction_events`、分轨 |

- 共享六字段：`form[].id/bars/name`、`meta.tempo/key`、`vocal.persona`。**谁先做谁定**：先词后曲时从 LYR-SPEC 原样读进来当锁死项；放不下就写 `messages` 给 `lyrics`，对方接受并改了再重新读。
- 上游 `brief/lyrics/picture` 有就读、不改写；冲突时照实写本册字段并写消息给来源。
- `messages` 每条 `{from, to, about, says, status, reply}`，`from` 写 `music`。读不到回话当没有，`open` 不挡门禁。

## 7. 写完一首歌自检

- [ ] `intent` 四项是想出来的，不是为了过自查填的
- [ ] 20 条逐条过了，不过的都写了理由
- [ ] 每个字段说得出是哪个环节决定的
- [ ] 逐字段对照过生成结果，知道哪些项因 `honors: none` 本就不指望
- [ ] 跑过 04 册的 AI 味诊断
- [ ] 耳朵最后介入，A/B 结论两遍一致
