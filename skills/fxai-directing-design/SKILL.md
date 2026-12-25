---
name: fxai-directing-design
description: 导演与镜头设计（用户级，所有视频产线通用）。把故事/分镜编译成一套可执行的导演方案：跨段状态连续性（视觉锚点表＋状态账本＋无因变化四禁）、按题材分派的导演语法（七题材）、画面层七条硬指标、场景叙事重心。当写分镜、拆段、设计镜头语言、产出或审查 H3 提示词，遇到多段变成"七个碎片"、道具/伤口/场景跨段对不上、文戏没有导演语法、非打斗题材套错动作铁律时使用。产出"导演设计卡"供 fxai-h3-video-prompt 消费；分镜落镜阶段供 fxai-short-drama-script / fxai-storyboard-previz 取用。与 fxai-acting-design（表演设计）、fxai-combat-design（打斗供料）、fxai-dance-design（舞蹈供料）平级的供料层。不做：写 H3 六段式提示词、提交生成、音频分段、出图。
agent_created: true
---

# 导演与镜头设计（fxai-directing-design）

把「一段故事」编译成一套**看得见后果**的导演方案：跨段对得上、镜头有语法、文戏也有章法。

**核心结论**：视频模型一次只看一段提示词，看不见别段——凡是跨段的东西（道具、伤口、特效、地形、光位）不先锁死，成片必然变成彼此无关的「七个碎片」。导演层就是用两张表＋一套语法把这个漏洞堵上。

**分工界线**：本技能管**导演推理层**（跨段状态怎么接、这个题材镜头怎么设计、画面硬指标怎么落）；`fxai-h3-video-prompt` 管**提示词层**（把导演卡写成六段式、过门禁）；`fxai-short-drama-script` / `fxai-storyboard-previz` 管**分镜落镜层**；`fxai-acting-design` / `fxai-combat-design` / `fxai-dance-design` 是并列供料层（表演 / 打斗 / 舞蹈）。本技能不写提示词、不提交生成。

## 文件清单（先读这里）

| 文件 | 什么时候读 |
|---|---|
| `SKILL.md` | 本文件：定位、铁律速查、交付结构 |
| `scripts/rules_data.py` | **规范正文唯一真相**：七组规范内置于此（01 双表 / 02 画面硬指标 / 03 题材语法 / 04 叙事重心 / 05 接入 / 06 场景调度与机位轴线 / 16 写作纪律）；改规范即改对应键 |
| `scripts/load_rules.py` | **每个环节开工必跑**：按 `stage` 把规范正文加载输出，附 `--stamp` / `--check-stamp` 门禁；运镜 / 转场手法全目见公共规范 16 册 §6（`fxai-standard/scripts/load_film_spec.py 16`，生成阶段映射 `fxai-h3-video-prompt/load_h3_spec.py 10`） |

**本技能无 md 手册，规范全部内置程序；确定本次要做什么之后，只读对应的那一册，其余一律不读**（本技能的"册"即 `RULES` 键，经加载器按环节输出）。

## 🔴 规范内置程序，由加载器按环节输出

规范正文固化在 `scripts/rules_data.py` 的 `RULES` 字典，不存在 md 手册。**每个环节开工先跑加载命令**，程序把该环节必须遵守的规范正文输出，直接消费输出：

```bash
python scripts/load_rules.py --list                          # 看有哪些环节
python scripts/load_rules.py <stage> [--genre <题材>]         # 加载规范正文（直接消费）
python scripts/load_rules.py <stage> --compact               # 上下文紧张时只取条目
python scripts/load_rules.py --stamp <stage> <项目根>         # 写入"规范已加载"凭据
python scripts/load_rules.py --check-stamp <stage> <项目根>   # 门禁：查凭据与规范指纹一致
```

环节（stage）：`decompose` 分镜拆解 / `director` 导演卡 / `prompt` 写审 H3 提示词 / `storyboard` 画面预演 / `continuity` 连续性审查 / `scene` 场景设计 / `acting` 表演镜。`--genre` 只对 03 组规范切片（七题材见 `--list`）。

🔴 **两处单一真相，别处只留命令**：规范正文在 `scripts/rules_data.py` 的 `RULES`（改内容改这里）；环节→规范映射在 `scripts/load_rules.py` 的 `STAGES`（改加载关系改这里）。新增规范键须同时进 `RULES` 与 `STAGES`。资产调度、画面硬指标的逐条描述都在 `RULES` 里，程序加载后执行者按标题取用。

## 创作流程

`0 加载规范(load_rules) → 1 定题材 → 2 建双表（跨段）→ 3 定叙事重心 → 4 逐段导演语法 → 5 过画面硬指标 → 6 出导演设计卡`

## 铁律速查（常驻）

1. 多段先建双表：无参考图却跨段复现的元素进「视觉锚点表」，其逐段状态进「状态账本」，缺一即不合格。
2. 锚点规格一次写死，出现段里逐字复述，不得同义改写；账本状态与 `状态交接` 字段逐段一致。 <!-- std:allow -->
3. 无因变化四禁：不得无因消失、无因复位、无因换位换手、无因形变；要变就演出变化。 <!-- std:allow -->
4. 第 2 段起的 `[Shot 1]` 承接上段末态：不得重开场，继承地标方位＋光位、地形痕迹、在场人物位置。 <!-- std:allow -->
5. 动作写闭环：起势 → 线路 → 接触点 → 受力形变 → 位移 → 环境反应；主动作至少带 1 处副运动。
6. 可见事实密度分级：动作段每秒 ≥2 个可拍事实，文戏段 0.5~1 个，不得一刀切。 <!-- std:allow -->
7. 肢体用角色自身坐标（他的左手），构图用画面坐标（画面左侧），不得裸写"左边/右边"。 <!-- std:allow -->
8. 画外角色隔离：单人镜不点名未入画者；双人互动镜前景遮挡 ≤40%。
9. 台词 4~5 字/秒估算，镜头装不下就拉长或拆镜，不得删台词；无台词角色写静默约束。 <!-- std:allow -->
10. 风格只改「哪些内容占更多镜头」，不改剧情；非打斗题材不得套动作类"稳准狠快"铁律。 <!-- std:allow -->
11. 文戏、悬疑、甜宠、奇观、乡土、舞台各有专属导演语法，按题材取用，不得串味。 <!-- std:allow -->
12. 本技能只出导演设计卡，不写 `<Subject N>`、不写六段式、不提交生成。

## 交付结构（用户未指定格式时）

六项固定：`题材与叙事重心 / 视觉锚点表 / 状态账本 / 逐段导演要点 / 画面硬指标核对 / 连续性自检`。

## 指针

| 环节 | 技能 |
|---|---|
| 提示词层（消费导演卡） | `fxai-h3-video-prompt` |
| 分镜 / 剧本层 | `fxai-short-drama-script` |
| 画面预演层 | `fxai-storyboard-previz` |
| 表演 / 打斗 / 舞蹈供料 | `fxai-acting-design` / `fxai-combat-design` / `fxai-dance-design` |
