---
name: fxai-dance-design
description: 舞蹈动作编排（用户级）。当用户要「设计舞蹈 / 舞蹈动作编排 / 编舞 / 卡点设计 / 群舞队形 / 舞蹈分镜 / H3 舞蹈动作取词」时使用。流程：定舞种与人数 → 三段式骨架（起势/主段/收势）→ 舞步与身段取词 → 卡点链设计 → 队形与空间调度 → 编译成舞蹈动作方案。产出可直接交给 fxai-h3-video-prompt 写提示词的动作方案。不做：任何提示词生成、H3 参数、生成任务提交（归 fxai-h3-video-prompt / fxai-workflow）；不做武术打斗（归 fxai-combat-design）；不做音频分段（归 fxai-audio-video）。
agent_created: true
---

# 舞蹈动作编排（fxai-dance-design）

把一句「跳一段什么舞」编译成**可直接写进 H3 提示词的舞蹈动作方案**：三段式骨架 + 逐拍动作 + 卡点链 + 队形调度。

**分工界线**：只管舞蹈动作的**设计与取词**（跳什么、怎么跳、几拍、谁在哪）；提示词包装、H3 参数、时长与音频分段由上层 `fxai-h3-video-prompt` 负责。与 `fxai-combat-design` 平级——一个管打斗，一个管舞蹈，都是给上层供料的动作设计层。

## 文件清单（先读这里）

| 文件 | 什么时候读 |
|---|---|
| `SKILL.md` | 本文件：铁律、流程、交付结构 |
| `scripts/load_dance_feed.py skeleton` | **开工必读**：起势 / 主段 / 收势的动作骨架，逐拍展开 |
| `scripts/load_dance_feed.py style_base` | 定舞种、取身段与律动词时 |
| `scripts/load_dance_feed.py beat_base` | 设计卡点链、配 Beat-Sync Slider |
| `scripts/load_dance_feed.py formation_base` | 多人齐舞的站位、换位、分层 |
| `scripts/load_dance_feed.py lexicon` | 从 `data/glossary.json` 取词的档位与组合公式 |
| `scripts/load_dance_feed.py contract` | 上层 `fxai-h3-video-prompt` 自动取词时加载 |
| `scripts/load_dance_feed.py styles` | 选舞种、定 BPM/小节速度、取风格语汇时加载 |
| `scripts/load_dance_feed.py technique` | 编舞结构、六大技法、动机发展、拉班力效时加载 |
| `scripts/load_dance_feed.py musicality` | 设计八拍网格、重音与音色分层、多人编排技法时加载 |
| `scripts/load_dance_feed.py space` | 多人站位、九区八方位、线条情绪与队形变化时加载 |
| `scripts/load_dance_feed.py camera` | 同一分镜多镜头、机位景别角度、卡点切镜、运镜与结尾定格时加载 |
| `scripts/load_dance_feed.py duet` | 双人舞握持、引领跟随、入场出场与固定机位时加载 |
| `data/glossary.json` | 舞蹈动作术语库（明文，可编辑维护） |
| `data/beats.json` | 卡点链模板 |
| `data/styles.json` | 舞种风格×节奏×语汇结构化数据 |
| `data/choreography.json` | 编舞技法×卡点×队形结构化数据 |
| `data/camera.json` | 镜头设计×机位×切镜×定格结构化数据 |
| `scripts/dance_route.py` | 术语检索入口；只跑命令，不通读源码 |

**确定本次要做什么之后，只加载对应的供料方式，其余一律不读。**

## 🚨 铁律（每次开工都守）

1. **用户锁定的事实最高优先**：舞种、人数、道具、服装、音乐、时长、队形、起收势给定后原样保留。
2. **三段式不可省**：起势 → 主段 → 收势，缺一不可；H3 最容易在"没有收势"时把动作无限循环。 <!-- std:allow -->
3. **一段一拍链**：每个拍点只写一条可拍的动作，不堆互斥动作。
4. **动作要有落点**：手/脚/身体的终点写清楚（落在腰侧、踩在拍点、重心落在左腿），不写悬空动作。
5. **多人必须给站位**：每个主体在画面哪一侧、谁在前谁在后，写死；不写"他们一起跳"。
6. **卡点链要有强弱**：重拍急停 + 轻拍流动交替，不得全程同一种力度。 <!-- std:allow -->
7. **零命中如实回报**：术语库无强命中就说"无命中"，按通用舞步写，不自造冷僻术语。
8. **本技能不带提示词**：不写 H3 六段式、不写 `<Subject N>`、不写触发词——这些归 `fxai-h3-video-prompt`（铁律：供料不包装）。
9. **不碰打斗**：武术 / 兵器 / 格斗动作转 `fxai-combat-design`。
10. **一个分镜可编多个镜头**：同一音乐分段按拍位编 2–3 个 `[Shot N]`，切法按音乐强弱与动作连贯性选硬切或柔和衔接，景别逐级推进、单镜一个主运镜，见 `camera` 供料。 <!-- std:allow -->
11. **结尾定格 1.5–2 秒**：收势姿态 0.5 秒内到位，定格时长以绝对秒数写进提示词，按拍数写会随 BPM 漂移。

## 资料库与公共供料层

`glossary.json` 舞蹈动作术语（40 条 / 15 类，含双人配合 `duet` 类）、`beats.json` 卡点链模板（7 条 / 5 类）、`styles.json` 舞种风格与节奏（74 种，含 `form` 单人/双人/群舞标记，纯双人 31 种、可双人演绎 64 种）、`choreography.json` 编舞技法与队形数据、`camera.json` 镜头设计与定格数据。各域字段与维护方式见 lexicon 供料。

本技能是全管线通用的**舞蹈动作编排与镜头设计公共供料层**，与 `fxai-ecommerce-video`、`fxai-combat-design` 平级。广告片、短剧、MV、舞蹈成片等任一产线涉及舞蹈镜时，经 `fxai-standard/scripts/feeder_registry.py` 的 `dance` 层按 `plan / style / choreography / technique / beat / formation / camera / storyboard / h3_prompt / terms / query / public / full` 十三种供料方式直读同一份真源；`when_dance` 由 `dance_scope.py` 判定，无舞蹈镜的产线自动跳过。

```bash
python scripts/load_dance_feed.py --list
python scripts/load_dance_feed.py --validate
python scripts/load_dance_feed.py choreography
python scripts/load_dance_feed.py query --query "旋转"
python scripts/load_dance_feed.py --stamp h3_prompt "<项目根>"
python scripts/load_dance_feed.py --check-stamp h3_prompt "<项目根>"
```

## 被上层技能调用（接口契约）

调用方 `fxai-h3-video-prompt`：镜头含舞蹈动作时调用，纯对白/打斗镜不调。返回三段式动作方案 + 逐拍术语 + 卡点链，术语当动词写进动作描述。命令与返回格式见 contract 供料。

## 创作流程

`0 定舞种人数 → 1 三段式骨架 → 2 逐拍展开 → 3 术语取词 → 4 卡点链 → 5 队形调度 → 6 编译成稿`

## 入口命令

入口 = `dance_route.py`：检索 `<域> --query`、读正文 `--read <域>/<id>`、取词 `--terms [类别]`、维护 `--list / --validate`。用法见 lexicon 供料。

## 交付结构（用户未指定格式时）

六项固定：`采用依据 / 舞种与人数 / 三段式骨架 / 逐拍动作 / 卡点链 / 队形调度 / 连续性约束`。
