---
name: fxai-image-design
description: 图片设计供料层（用户级，所有出图产线通用）。在写图片生成提示词之前，把「画面该怎么构图、主体怎么摆、场景光影质感怎么写」编译成一套专业的正面描述要点：身份锚定、构图景别、主体形象、场景环境、光影色调、材质质感、多角色同框参考图绑定、文字排版、否定转正面写法、缺陷描述判据。当需要「图片设计、构图设计、画面怎么布置、提示词怎么写正面」时用；生成封面/海报/场景图/角色图/四视图，或提示词里出现否定禁令导致出图缺陷时也用。产出"图片设计要点"供 fxai-poster / fxai-scene-gen / 文生图等消费，并用 --check-prompt 在生图前拦掉缺陷否定描述；四视图/三视图只写穿搭，不接入本层。与 fxai-acting-design / fxai-directing-design / fxai-combat-design / fxai-dance-design 平级的供料层。不做：不写最终提示词、不提交生成、不出图、不做封面文字版式拼装（归 fxai-poster）。
agent_created: true
---

# 图片设计供料层（fxai-image-design）

所有出图产线共用的一层：把「这张图画面该怎么设计」编译成可落笔的正面描述要点，并在生图前拦掉会唤醒缺陷的否定禁令。

**核心结论**：图片生成模型把提示词当成「画面里有什么」的清单，写「不要变形 / 绝不串位」等于把变形、串位放进了清单。本层把一切禁令翻译成画面里实际会看到的样子——这是出图质量的第一道闸。<!-- std:allow -->

**分工界线**：本技能管**图片设计推理层**（构图、主体、场景、光影、质感、多角色绑定怎么用正面语言写）；`fxai-poster` 管**最终提示词与排版**（六段骨架、文字版式拼装、出图门禁 qc.py）；`fxai-scene-gen` / `fxai-fourview-gen` 管**具体出图**；`fxai-acting-design` / `fxai-directing-design` / `fxai-combat-design` / `fxai-dance-design` 是并列供料层。本技能不写最终提示词、不出图。

## 文件清单（先读这里）

| 文件 | 什么时候读 |
|---|---|
| `SKILL.md` | 本文件：定位、铁律速查、交付结构 |
| `scripts/image_design_data.py` | **规范正文唯一真相**：十一组图片设计知识内置于此（01 身份锚定 / 02 构图景别 / 03 主体 / 04 场景 / 05 光影 / 06 质感 / 07 多角色绑定 / 08 文字排版 / 09 否定转正面 / 10 缺陷判据 / 11 接入产线）；改规范即改对应键 |
| `scripts/load_image_design.py` | **每个环节开工必跑**：按 stage 把规范正文加载输出，附 `--stamp` / `--check-stamp` 门禁与 `--check-prompt` 负面门禁 |

**本技能无 md 手册，规范全部内置程序；确定本次要做什么之后，只读对应的那一册，其余一律不读**（本技能的"册"即 `DESIGN` 键，经加载器按环节输出）。

## 🔴 规范内置程序，由加载器按环节输出

规范正文固化在 `scripts/image_design_data.py` 的 `DESIGN` 字典，不存在 md 手册。**每个环节开工先跑加载命令**，程序把该环节必须遵守的规范正文输出，直接消费输出：

```bash
python scripts/load_image_design.py --list                          # 看有哪些环节
python scripts/load_image_design.py <stage> [--compact]             # 加载图片设计要点正文
python scripts/load_image_design.py --stamp <STAGE> <项目根>         # 写入加载凭据
python scripts/load_image_design.py --check-stamp <STAGE> <项目根>   # 门禁：查凭据与指纹一致
python scripts/load_image_design.py --check-prompt --text "<提示词>" # 生图前负面门禁（命中即 exit 1）
python scripts/load_image_design.py --audit --text "<提示词>"        # 负面门禁 + 六段骨架完整体检
```

环节（stage）：`cover` 封面图 / `scene` 场景图 / `character` 角色图 / `layout` 排版海报 / `rewrite` 否定转正面 / `gate` 缺陷判据 / `full` 全部。

🔴 **两处单一真相，别处只留命令**：规范正文在 `image_design_data.py::DESIGN`（改内容改这里）；环节→规范映射与判据词表在 `load_image_design.py` 的 `STAGES` / `BLOCK` / `EXEMPT`（改加载关系与拦截词改这里）。新增规范键须同时进 `DESIGN` 与 `STAGES`。

## 创作流程

`0 加载规范(load_image_design) → 1 定画面身份 → 2 定构图景别主体落位 → 3 写场景光影质感 → 4 多角色逐个绑定 → 5 rewrite 把禁令翻正面 → 6 提交前 --check-prompt 过门 → 交下游拼最终提示词`

## 铁律速查（常驻）

1. 提示词是「画面里有什么」的清单，不写「不要 / 绝不 / 不变形 / 不串位 / 不反光 / 不裁切」这类否定禁令。<!-- std:allow -->
2. 第一句先锚定画面身份与媒介，再按主体、动作、环境、构图、光影、质感、文字的显著度递减展开。
3. 每个属性紧跟它所描述的对象，不把光、质感孤立堆在句尾。
4. 主体与构图写数值与画面坐标：占画面高度约七成、位于左侧三分之一、上方留充裕头部空间。
5. 抽象氛围词换成看得见的东西：烟火气换成白汽、叠三层的塑料凳；好看的光换成右后方四十五度暖光。
6. 材质写具体名词与表面状态：丝、缎、陶瓷、哑光金属、真实三维发丝，不堆形容词。
7. 多角色同框传等张参考图、image 标签逐个连续绑定；一致性写「五官与各自参考图完全一致」，不写防串位否定句。
8. 复用已含穿搭的三视图 / 四视图 / 人物图作参考时，只写穿着与参考图保持一致、不做改变，禁写任何具体服装词；穿搭继承门会拦下具体服装描述。
9. 逐字文案进双引号并写明位置、字号关系、颜色字体；主标每行 ≤7 字（横版 ≤9），文案 ≤4 条。
10. 一致性声明（保持参考图形象一致、图改图保持构图不变）属允许的结果性约束，不受负面门禁拦截。
11. 提交生图前必跑 `--check-prompt`，命中缺陷否定词即退回 rewrite 环节改写。
12. 本技能只出图片设计要点，不写最终提示词、不写六段式、不提交生成、不拼封面文字版式。

## 交付结构（用户未指定格式时）

五段画面要点：`画布与质感 / 构图落位 / 主体 / 场景环境 / 光影色调`，文字区块由下游排版程序填。

## 接入说明

封面环节消费 `cover`（01-07 + 09），文字排版 08 由 `fxai-poster/cover_prompt.py` 按样式拼装，封面不重复取。负面门禁接在图片生成入口（文生图、场景图，封面经 `fxai-poster` 委托至场景图）；四视图 / 三视图提示词只写发型妆容服装，不消费本层、不过门禁。供料注册表见 `fxai-standard/scripts/feeder_registry.py`。

## 指针

| 环节 | 技能 |
|---|---|
| 最终提示词与封面排版 | `fxai-poster` |
| 场景图 / 角色图出图 | `fxai-scene-gen` / `fxai-fourview-gen` |
| 表演 / 导演 / 打斗 / 舞蹈供料 | `fxai-acting-design` / `fxai-directing-design` / `fxai-combat-design` / `fxai-dance-design` |
