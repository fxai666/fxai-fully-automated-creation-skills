# 05 · 编译与下游交接

> 何时读：把规格单交给下游生成、选模型、写各模型的输入（caption / style_prompt / 段落标签 / ABC）、段落标签对不上、后端不理规格时。

## 本册结论：分层交接，各层独立

本技能是**上游策划层**，只产出两份规格单。下游每个模型是**独立的一层**，各自按自己的格式消费规格单、各自生成，层级之间靠规格单链式传递。

```
上游（本技能）
  LYR-SPEC 词稿规格单 ─┐
  ARR-SPEC 编曲规格单 ─┼─→ 下游各层自选，各自独立消费：
                       │    · fxai-yue2           独唱默认（YuE2）
                       │    · fxai-singing-mv    M3（独唱/对唱均可，看 music_model）
                       │    · ACE-Step / Suno / Stable Audio  其它后端
                       └─→ 生成音频后 → 04 册做 AI 味诊断
```

三条分层铁律：

1. 上游**只交规格单**，不调用下游生成、不预设下游用什么工具。
2. 每个下游层**按自己的格式**读规格单——同一个字段在不同模型里落点不同（见 §2）。
3. 一层出了问题**只改那一层的输入或那一份规格单**，不牵动其它层；生成结果回 04 册诊断后再决定改哪一层。

## 1. 模型能力对照

| | **YuE2** | **MiniMax Music 3** | ACE-Step | Suno | Stable Audio | 符号 |
|---|---|---|---|---|---|---|
| 适用 | 独唱/对唱均可 | 独唱/对唱均可，可控男女声 | 通用 | 通用 | 纯器乐 / 氛围 | 乐谱 |
| 输入 | 风格 + 词 + 可选 ABC | `caption` + `lyrics` 两块 | 标签 + 散文 | 散文 + 段落标签 | 散文 | 乐谱 |
| 调性 / 和声 | ★ 精确（ABC） | 提示 | 提示 | 只能提示 | — | 精确 |
| 曲式 / 小节数 | ★ 精确 | 提示 | 提示 | 说不动 | — | 精确 |
| 人声 | 有 | 有（**唯一可控对唱**） | 有 | 有 | **无** | **无** |
| 可复现 | seed + best-of-8 | seed | seed | 弱 | seed | 完全 |
| 音色成品度 | 高 | 高 | 中 | 最高 | 高 | 看音源 |
| 商用 | ★ 权重 CC-BY-NC，不可商用 | 待核 | 看许可 | 看订阅档 | 看许可 | 可 | <!-- std:allow -->

本体系的实际落点：

| 场景 | 下游层 | 输入格式 |
|---|---|---|
| 独唱写歌 | `fxai-yue2` | Style + Lyrics（+ ABC），见 §3 |
| 参考曲翻唱填词 | `fxai-yue2-cover` | 参考音频 + Style + 字数对齐的新词 |
| 男女对唱 | `fxai-singing-mv` 的 MiniMax Music 3 册 | 先落成 `歌曲.md`（§4.4），再转 `caption` 三段式 + `lyrics` 段落标签，见 §4 |
| 其它后端 | 按各自 accepts | 见 §5 honors |

选择判据：验证规格是否被执行选 YuE2；对唱选 MiniMax Music 3；要成品质感选 Suno；完全可复现选符号路径；出街商用先解决许可（YuE2 权重 CC-BY-NC-4.0）。

## 2. 规格单字段在各层的落点

同一份上游规格单，不同下游层读取的字段不同——这是「各层独立」的具体含义。

| 规格单字段 | YuE2 落点 | MiniMax Music 3 落点 | Suno / ACE-Step 落点 |
|---|---|---|---|
| `intent.one_thing`、`mix_intent.mood` | Style 前部 | caption 的 Global Metadata 情绪弧线 | style_prompt 前部 |
| `meta.tempo` / `meta.key` | Style + ABC | caption 的 Global Metadata（只在确实想要时写调性） | style_prompt |
| `arrangement.roster` + `timbre` | Style 的乐器描述 | caption 的 Arrangement 时间线 | style_prompt |
| `vocal.persona` / `vocal.delivery` | Style | caption 的 **Vocal Details**（必写性别音色） | style_prompt |
| `form[].name` + `form[].bars` | ABC 小节（精确） | lyrics 段落标签（提示） | 段落标签序列 |
| `lyrics[].lines`（来自 LYR-SPEC） | Lyrics 分块 | lyrics 正文 | 带标签歌词 |
| `form[].harmony` | ABC（精确） | 提示 | 降为调式色彩词 |
| `groove.push_pull` | 提示 | caption 的 Arrangement | "playing ahead of the beat" |

上游不必为某个下游层改写规格单；下游层读不到的字段按 honors 降级（§5）。

## 3. YuE2 交接（独唱默认）

### 3.1 编译顺序

按顺序做，跳步会产生提示词内部互相矛盾：

0. 过 03 册 20 条自查；不过的改掉或写明理由
1. 查该层 honors，标出 `none` 字段——它们不进提示词、不计分
2. `mix_intent.mood` 放最前，它对其余决定有否决权
3. 编译 style_prompt（§3.2）
4. 编译段落标签序列，★ 数量必须等于 `form` 段落数
5. 编译歌词分块（§3.4）
6. 符号路径（ABC）
7. 编译 exclude / 负面提示
8. 定种子与批量（§6）
9. 写回 `render.<backend>`——★ 别漏，否则下一轮不知道上次送了什么进去

### 3.2 style_prompt

信息来源优先顺序（越靠前越容易被采纳）：`mix_intent.mood` → 风格词（`fxai-music-style-dict`）→ `meta.tempo/key` → `roster[].instrument` + `timbre` → `groove.feel` + push/pull 的方向 → `vocal.persona` + `vocal.delivery` → 年代 / 制作质感词。

三条硬规则：

1. 禁用无信息形容词：`epic` / `emotional` / `beautiful` / `amazing` / `masterpiece` / `perfect` <!-- std:allow -->
2. 数值转成可听的描述：`bass −12ms` → `bass playing slightly ahead of the beat`
3. 每个词都要能指向一个 roster 项或一个规格字段。自检：逐词圈一遍，圈不出来源的删掉

exclude 从「这首歌不是什么」来写，★ 排除 `fade out ending`——淡出是生成模型的默认结尾。

### 3.3 段落标签映射

| 规格单段名 | 标签 |
|---|---|
| Intro / Verse / Pre-Chorus / Chorus / Bridge / Instrumental / Outro | `[Intro]` / `[Verse]` / `[Pre-Chorus]` / `[Chorus]` / `[Bridge]` / `[Instrumental]` / `[Outro]` |

两个陷阱：大サビ 映射成 `[Bridge]` 不是 `[Chorus]`；落ちサビ 仍映射成 `[Chorus]`，稀薄要求写进 style_prompt，不得靠改标签表达。段落标签数量 == `form` 段落数。 <!-- std:allow -->

### 3.4 歌词分块

按段落切开与标签一一对应；段落内换行是乐句边界指令。歌词从 LYR-SPEC 的 `lyrics[].lines` 按段落 id 取，照原样用，不改字、不重新分行。段落 id 对不上时不猜，写进 `checks.exemptions` 并发 `messages` 给 `lyrics`。歌词栏只放要唱出来的字——注释、歌名、括号说明、重复次数都会被当歌词唱出来。

### 3.5 YuE2 的关键接法

YuE2 分两步：符号规划（模型自己写 ABC）→ 从 ABC 合成音频。★ 把第一步旁路掉，把编译出的 ABC 直接送进第二步——规格在这里从提示变为被执行。官方仓库自带音乐不变量检查，不得重写，只写规格单 → ABC 的适配器。 <!-- std:allow -->

## 4. MiniMax Music 3 交接

对唱走 `fxai-singing-mv` 的 MiniMax Music 3 产线，本层只负责把上游规格单整理成它要的两块输入。细节与门禁以那条产线的册为准，本节只给对齐判据。

### 4.1 两个输入不混写

`caption` 管「怎么唱」，`lyrics` 管「唱什么」。

**caption = 三段式结构化描述**（约 300–500 字，固定三个标题按顺序）：

| 段 | 从上游规格单取什么 |
|---|---|
| Global Metadata | 流派、BPM（`meta.tempo`）、情绪弧线（`intent.emotional_arc`、`mix_intent.mood`）、场景意象（`imagery`）、混音气质 |
| Vocal Details | ★ 人声性别与音色必写（不写会漂成纯音乐）——从 `vocal.persona` 取；演唱方式逐段从 `vocal.delivery` 取 |
| Arrangement | 当成时间线写：什么乐器锚定、什么中途进 / 退——从 `arrangement.roster[].entry/exit` 与 `energy_curve` 取 |

对唱的 Vocal Details 按官方四子项写：`Vocal Gender & Timbre` / `Vocal Style` / `Harmony/Backing Vocals` / `Vocal FX`；开头用 `Singer A (Male) and Singer B (Female)` 绑定两位歌手性别；分工写在 `Vocal Style` 的自然语言里。

**lyrics = 英文段落标签 + 歌词**（标签独占一行，14 种标签见下游产线册）：从 LYR-SPEC 的 `lyrics[].lines` 取，按段落 id 映射到标签。

### 4.2 对唱三条硬规则

1. 标签必须单独占一行——`[Verse] 你画远山` 会静默丢弃同一行的歌词
2. 歌词正文只负责内容与情绪，不得写「（男）」「（女）」——会被当歌词唱出来；分工只进 Vocal Details <!-- std:allow -->
3. 想让副歌重复就再写一遍歌词，只重复标签不重复歌词无效

### 4.3 提交前门禁

对唱歌词单提交生成前跑下游产线的 `music3_duet_gate.py`，退出码 1 即整改：判据含段落标签白名单、标签独占一行、歌词正文无人声标记、Vocal Details 四子项齐备、两位歌手性别绑定。

### 4.4 落成歌曲.md（进 MV 产线的必经接口）

对唱走 `fxai-singing-mv` 时，规格单先落成项目目录的 `歌曲.md`，下游 `produce_song.py` 从它读 `## 歌词` + `## 曲风`（+ 可选 `## 音乐描述`），**不直接读 LYR-SPEC / ARR-SPEC**。这是链式传输在两层之间的实际接口。

| 歌曲.md 段 | 读它的下游 | 从哪份规格单取 |
|---|---|---|
| `## 歌词` | Yue2 与 MiniMax Music 3 共用 | LYR-SPEC `lyrics[].lines`，按段落 id 接结构标签，照原样用 |
| `## 曲风` | Yue2 的 style；M3 缺省回退 | ARR-SPEC 风格 / 编制 / 音色按 §3.2 编成风格串 |
| `## 音乐描述` | 仅 MiniMax Music 3 的 caption | 按 §4.1 三段式编；缺省时 M3 回退读 `## 曲风` |
| `## 创作思路` | 给人看，不进模型 | LYR-SPEC `intent.one_thing` + 意象体系 |
| `## 穿搭` | 人物四视图 / MV 提示词 | 不属于词 / 曲规格，由项目另定 |

落盘规则：一段一段对表填，`## 歌词` 只放唱词（注释、歌名、括号说明都会进模型）；`## 音乐描述` 缺省时删段即可，下游自动回退。填完交给下游 `produce_song.py --phase music`，音乐之后的对齐 / 生图 / MV 步骤归下游产线，本技能不介入。

音乐生成前的交接规范（BPM / 结构段 / 时长三项硬字段）程序内置于演唱式 MV 与剧情 MV 各自的规范加载器与交接门禁，由任务链节点加载、门禁校验，不在此复述。

## 5. honors 契约（各层通用）

每个下游层对规格单字段的执行能力分三档：

| 取值 | 含义 | 验收怎么算 |
|---|---|---|
| **exact** | 能精确执行 | 计分，不达标就是它没做到 |
| **hint** | 只能作为提示影响生成 | 计分，权重打折 |
| **none** | 根本不接受这个字段 | ★ 排除计分，标注「本层不支持」 |

none 必须排除而不是给 0：一个诚实声明「我做不到声像」的层，会比假装做得到的层得分更低——评分体系会奖励谎报能力，这是正确性问题。

编译时：none 字段不进提示词；hint 字段要写但别指望；exact 字段必须写准。

### 5.1 降级策略

一份规格单交多个层时，按各层 honors 分别降级，各自记录：

| 字段 | YuE2 (exact) | Suno (none) | 降级办法 |
|---|---|---|---|
| `form.harmony` | 编译成 ABC | — | 降为风格描述里的调式 / 色彩词 |
| `form.bars` | 编译成 ABC 小节 | — | 降为段落标签序列的长度暗示 |
| `groove.push_pull` | — | hint | 降为 "playing ahead of the beat" |
| `mix_intent` | none | none | 两边都做不到 → 走后期或符号路径 |

★ 降级写进 `render.<backend>`，否则下一轮看到照做率低，分不清是规格写错还是该层本来就做不到。

## 6. 种子与批量

| 目的 | 做法 |
|---|---|
| AB 对照 | **固定种子**，只改一个字段。改两个什么都证明不了 |
| 出成品 | **best-of-N**（YuE2 建议 8），按字段对照排序，再用耳朵在前 3 里挑 |
| 探索 | 放开种子，记录哪个种子出了什么 |

## 7. 生成后回环

生成结果拿回 04 册做 AI 味诊断：先逐字段对照规格拿照做率，再逐条过十四条数旗标数，两个数分开看。诊断结论指向哪一层的问题就改哪一层——规格本身的问题回上游改规格单，某层特有的格式问题只改那一层的输入。

## 8. 加一个新下游层

1. 在该层的格式规范里写明：吃规格单的哪些字段、各自落到什么输入、honors 三档怎么标
2. ★ honors 要诚实——宁可标 `none` 也不标 `hint` 充数
3. 在本册 §1 模型表与 §2 落点表加一行
4. 跑一遍完整规格看编译产物是否合理
5. 不改上游方法论

## 9. 交接前必过

- [ ] 03 册 20 条过了一遍，不过的写了理由
- [ ] 选定下游层，按其 honors 检查：`none` 字段没有进提示词
- [ ] `mood` 在提示词靠前；style_prompt / caption 里每个词都指向一个规格字段
- [ ] 没有 epic / emotional / beautiful 这类空词；毫秒不得写进提示词 <!-- std:allow -->
- [ ] 段落标签数量 == `form` 段落数；歌词栏无注释
- [ ] 对唱场景：caption 三段式齐备、四子项齐备、性别绑定、跑过 `music3_duet_gate.py`
- [ ] `exclude` 排除了淡出结尾（除非确实要淡出）
- [ ] 种子策略明确；AB 只改一个变量
- [ ] 降级记录写回 `render.<backend>`
- [ ] 生成后回 04 册，先照做率再用耳朵
