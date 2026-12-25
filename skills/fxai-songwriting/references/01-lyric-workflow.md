# 01 · 作词流程与 LYR-SPEC

> 何时读：写词、填词、定立意、押韵、反对称、交稿验收时。

## 本册结论

本册产出**不是歌词文本，是一份 LYR-SPEC**（词稿规格单）——词是它的一部分，规格单还带着「为什么这么写」和「怎么验它」。

## 1. 第一个岔路口

任何写词请求先答这一问，两条路阶段表不同：

| 问 | 答 |
|---|---|
| 已有旋律 / demo 吗 | 有 → **先曲后词**（§2） |
| 是命题作文、有既定曲子吗 | 是 → 先曲后词 |
| 词的内容比曲更重要吗 | 是 → **先词后曲**（§3） |

★ 数据方向相反：**谁先做谁定，后做的一方只读**。共享六字段见 §5。

## 2. 阶段表：先曲后词

| 阶段 | 做什么 | 产出 | 门禁 |
|---|---|---|---|
| S0 立意 | 把 brief 变成「只说一件事」 | `intent` 五项 | ★ 五项齐全；`plot_type` 先答且不默认叙事型；`anchor_object` 必须是能拍照的实物 |
| S1 接规格 | 读 `upstream.form` 与旋律；没有就自己分段数小节并注明自拟 | `prosody.sections` 的框 | 段落 id 与 `form[].id` 一一对应 |
| S2 量句 | 逐句数字数、标重音、标最高音落在哪个字 | `prosody` 填满 | ★ `peak_syllable` 必填 |
| S3 找物件 | object writing，凑出具体名词清单 | `imagery` | 抽象词黑名单清零 |
| S4 写词 | 按 prosody 的格子填 | 词稿 | — |
| S5 语言层 | 倒字 / 辙口 / 重音（见 02 册） | `checks.computed` | ★ 手判结果必须写进 `checks.computed` |
| S6 反对称 | 刻意破坏整齐 | `asymmetry` 三项 | 至少填两项 |
| S7 验收 | LYR-LINT + AI 味清单 | — | 十条全过 |

## 3. 阶段表：先词后曲

| 阶段 | 与先曲后词的差别 |
|---|---|
| S0 立意 | 一样 |
| S1 定形 | ★ 没有外来约束，自己定——更容易写得整齐划一，§6 反对称要更用力 |
| S2 写词 | 按自己的句式写 |
| S3 量句 | ★ 反过来：数出每句字数，**按字数句式定 `form[].bars`** |
| S4 语言层 | ★ 此时没有旋律，倒字查不了 |
| S5 交接 | 交出规格单：字数句式、六个共享字段、字调轮廓 |
| S6 回检 | ★ 旋律回来后必须重跑倒字 / 协音检查——最常被漏的一步 |

★★ 最大陷阱：词定稿了，旋律配上去才发现倒字，那时改词代价很大。对策：S2 写词时就把每句「字调轮廓」标进 `prosody.sections[].melody_contour`，交出去当旋律约束的一部分。

## 4. LYR-SPEC 字段

写规格单前先读 `templates/lyr-spec.template.yaml`，照字段名填。字段名自己发明会让读规格单的人接不上。

★ YAML 自查两处：值里用了引号就整句都在引号里，引号外不续写；列表项 `- {…}` 下面不得再挂 `note:` 键，要注释用同级 `xxx_note:` 或 `#` 行注释。 <!-- std:allow -->

| 块 | 关键字段 | 判据 |
|---|---|---|
| `meta` | `language` / `flow` / `upstream` | language 决定语言层怎么查；flow 是岔路口；upstream 有就读、没有按本册分析走 |
| `intent` | `plot_type` / `one_thing` / `to_whom` / `at_what_moment` / `anchor_object` / `anchor_phrase` | 五项缺一不许动笔；`one_thing` 念出来要像人话、不许「既…又…」；`to_whom` 要能想象出脸；`at_what_moment` 是时间点；`anchor_object` 说得出颜色大小新旧；态度型 / 说理型可用 `anchor_phrase` 代替物件 | <!-- std:allow -->
| `prosody` | `sections[].syllables` / `stress_positions` / `peak_syllable` / `melody_contour` / `notes` | ★ `syllables` 是词写完后对着每一行逐字数出来的，只数汉字、衬字算数、标点不算；一行 = 一个乐句，对应 `lyrics[].lines` 一行 |
| `rhyme` | `scheme` / `che` / `deliberate_breaks` / `surprise_notes` | `che` 填具体辙名；`deliberate_breaks` 空数组视为未填——全押到底是 AI 味 |
| `imagery` | `concrete_nouns` / `system` / `forbidden` | 物件清单不是随机堆，要构成一个系统；`forbidden` 零出现 |
| `narrative` | `pov` / `tense_anchor` / `withholding` | `withholding` 是该说的地方不说的那一处，不得空 | <!-- std:allow -->
| `asymmetry` | `short_line` / `unrhymed` / `chorus_variation` / `repetition_budget` | 三项至少填两项，每项说得出理由；副歌占全曲三到六成 |
| `lyrics` | `section` / `lines` | `section` 用段落 id（`C1`/`A2`），不是段落名；★ 词里不得有任何注释，唱的人会把注释唱出来 | <!-- std:allow -->
| `checks` | `computed` / `self_audit` / `exemptions` | 手判结果写 `computed`；豁免必须写理由，不得静默跳过 | <!-- std:allow -->

## 5. 与歌曲另一侧共享的六字段

`form[].id` / `form[].bars` / `form[].name` / `meta.tempo` / `meta.key` / `vocal.persona`

- **谁先做谁定**：先曲后词时这六项在 `upstream` 里当锁死项；先词后曲时由本册定、交出去，词的字数句式就是 `form[].bars` 的依据。
- **后做的一方不得改**：放不进这几小节就写一条 `messages` 给 `music`，说清改哪一项、为什么；对方接受改了再重新读。 <!-- std:allow -->
- 段落 id 与段落名不是一回事：`C1` 是 id，`Chorus` 是名字；三者（`lyrics[].section`、`prosody.sections[].id`、`form[].id`）用同一个 id。

`messages` 顶层公共区，每条 `{from, to, about, says, status, reply}`；`from` 写 `lyrics`，`to` 取 `music`/`sound`/`writing`/`production`。读不到回话当没有，本册不等待，`open` 消息不挡门禁。

## 6. LYR-LINT 十条

人工逐条过。**不过 = 改掉或写理由**；交付以每条都有结论为准。

| # | 检查 | 对抗的 AI 味 | 状态 |
|---|---|---|---|
| 1 | `intent` 五项非空，`anchor_object` 是能拍照的实物，或态度型用 `anchor_phrase` | 没做过选择 | 判过 / 不过 |
| 2 | 每段至少若干具体名词；`forbidden` 抽象词零出现 | 名词全是抽象的 | 零出现可判；名词数只报数 |
| 3 | 各段字数不得完全相同 | 结构对称到死 | 判过 / 不过 | <!-- std:allow -->
| 4 | `asymmetry` 三项至少填两项 | 同上 | 判过 / 不过 |
| 5 | `narrative.withholding` 非空 | 什么都解决了 | 判过 / 不过 |
| 6 | `pov` + `tense_anchor` 非空 | 没写视角和时间 | 判过 / 不过 |
| 7 | 倒字率 ≤ 阈值（普通话） | 倒字不管 | 只给数值 |
| 8 | 辙口不得全曲只用一两个宽辙 | 只挑最顺的辙 | 只给数值 | <!-- std:allow -->
| 9 | 韵脚意外度：韵脚不得全是最高频韵字 | 押韵选第一个想到的字 | 只给数值 | <!-- std:allow -->
| 10 | 副歌各遍文本全同则提醒：末遍有加尾或别处有点亮 | 原样重复三遍 | 只警告 |

## 7. 九条 AI 味表现与对抗字段

| AI 味表现 | 对抗字段 |
|---|---|
| 名词全是抽象的 | `imagery.concrete_nouns` + `forbidden` |
| 结构对称到死 | `asymmetry` 三项 |
| 什么都解决了 | `narrative.withholding` |
| 没有视角和时间 | `narrative.pov` + `tense_anchor` |
| 倒字不管 | `prosody` + 02 册倒字判定 |
| 辙口只挑最顺的 | `rhyme.che` |
| 押韵选第一个想到的字 | `rhyme.surprise_notes` |
| 副歌三遍全同且末遍没有改动 | `asymmetry.chorus_variation` |

## 8. 导出接口

| 去向 | 从 LYR-SPEC 取什么 | 怎么落 |
|---|---|---|
| MusicXML 领奏谱 | `lyrics[].lines` + 词作者 | 每音符一个 lyric，syllabic=single |
| ChordPro | `lyrics[].lines` | 歌词行，和弦由曲这一侧给 |
| ABC | `lyrics[].lines` | `w:` 行，字数与该行音符数相等 |
| LRC 时间戳歌词 | 不从这里出 | 有录音或 MIDI 后按时间推 |
| 倒字校验 | `lyrics[].lines` + `prosody` | 输入实际音高（ABC / MusicXML）加歌词文本 |

## 9. 写完必过

- [ ] 答了 §1 岔路口；`intent` 五项是想出来的，不是为了过 lint 填的
- [ ] `syllables` 是词写完后逐行数出来的；`anchor_object` 说得出颜色大小新旧
- [ ] 段落 id 三处对齐；读写给本册的消息（`to: lyrics`）
- [ ] 语言选定并读了对应语言层（普通话走 02 册）
- [ ] 先词后曲的记得旋律回来后重跑倒字检查
- [ ] 跑了 LYR-LINT 十条与 AI 味八条
