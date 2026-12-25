---
name: fxai-standard
description: 凤希AI 技能包通用标准规范：文档铁律、产物落点、目录整洁、本地服务边界、字体白名单、客户端检测、浏览器运行时、规范体检、项目记忆清理。当用户要求「技能规范 / 规范体检 / 整改技能 / 字体授权 / 客户端没装 / 没登录 / 配置缺失 / 浏览器没装 / 清除记忆 / 记忆清除 / 清理记忆」，或新建、修改任何 fxai-* 技能前后使用。
agent_created: true
---

# fxai-standard · 技能包通用标准规范

凤希AI 全部 `fxai-*` 技能共用的操作规范。新建或修改技能（SKILL.md / references /
scripts）前先读本册；改完跑 `scripts/check_standard.py` 体检，ERROR 清零再收工（单一级别）。

## 本技能文件清单（先读这里，再决定读哪册）

| 文件 | 什么时候读 |
|---|---|
| `scripts/load_std_spec.py 01` | 产物落点、交付清单、画幅、配置、项目记忆、进度；**提交/中断视频前必读**（含 GPU 门禁） |
| `scripts/load_std_spec.py 02` | 写改 SKILL.md / references / 脚本注释（过程叙述、句式、豁免） |
| `scripts/load_std_spec.py 03` | 新建技能、拆 references、压 SKILL.md |
| `scripts/load_std_spec.py 04` | 跑 check_standard.py、查判据与豁免标记 |
| `scripts/load_std_spec.py 05` | 工作区、全局配置层级、数据目录 |
| `scripts/load_std_spec.py 06` | 上屏/上图字体的选择与交付记录 |
| `scripts/load_std_spec.py 07` | 开工确认能力、查模型/节点/配置/安装目录 |
| `scripts/load_std_spec.py 08` | 读客户端目录 / 登录身份 / 账号库（开工第一步） |
| `scripts/load_std_spec.py 09` | 开工读、收工写记忆、整理 / 清除 `.workbuddy/memory/`、对齐记忆空间 |
| `scripts/load_std_spec.py 10` | 填参考图 / 音频 / 视频、上传素材、产物接下一环节（路径与 rel） |
| `scripts/load_std_spec.py 11` | 本机浏览器检测、Chrome 就绪、缺失自动安装 |
| `scripts/load_std_spec.py 12` | 交付 MP4 编码与码率验收 |
| `scripts/load_std_spec.py 13` | 提创作需求先查；新增技能必须登记 |
| `scripts/load_std_spec.py 14` | 跑/建任一创作管线的任务序列、阶段门禁、串行递进时 |
| `scripts/load_std_spec.py 15` | 新建/改造/验收打分一条任务链时（构建标准+评分表） |
| `scripts/asset_registry.py` | 跨管线统一资产 CRUD（人物/场景/道具各一独立清单文件，见 14 册） |

**确定本次要做什么之后，只读对应的那一册，其余一律不读。**

## 第零法则（先于六条硬规则）

1. **代码优先**：能脚本化的一律程序化，程序即规则；文档只留「跑什么命令 + 什么算过」，逐条描述删掉。见 02 册。
2. **跨技能改动先问**：改动落到别的技能（SKILL.md / references / scripts）先问用户。
3. **规范只写归属技能，别处只留指针**：一条规则在归属技能写全；他处只留一行指针（如「见硬规则 6」）。
4. **先路由再动手**：提创作需求先按 13 册命中技能再读其 SKILL.md；新增或改名技能必须同步进 13 册（`--check` 过才提交）。

## 铁律速查（常驻）

1. 🔴 **文档、注释、提示只写最终执行规则与判据**：过程叙述（已修 / 踩坑 / 实测）与版本沿革（老规则 / 以前 / 旧版 / vN）不写，兼容性写条件句（缺 X 退回 Y）；规则条目要说明写判据。<!-- std:allow -->豁免见 02 册。
2. 🔴 **只写「怎么做」，不写禁令清单**：禁令清单不落盘；表禁用用「不得 / 禁用」，不用弱化措辞（见 02 册）。<!-- std:allow -->
3. 🔴 **SKILL.md ≤12KB**（按字节数），路由三要素齐全：文件清单表 + 什么时候读 + 只读对应册其余不读；细节进 references，只留指针与铁律速查。
4. 🔴 **产物只落当前工作区** `<工作区>/<项目名>/`：无 projects_root 层；用户个人目录只作素材来源；运行时临时覆盖改内存、只在上屏生效，用户明说「改配置」才写 config.json。
5. 🔴 **一件事一个固定目录，交付只留最终一版**：同一交付件的素材 / 生成 / 产物目录路径全程固定，测试 / 返修写回同名覆盖，按版本 / 轮次写回同一路径覆盖；版本对比记项目记忆。过程文件进 `_tmp/`；垃圾与孤儿脚本（现役入口零引用且文档未提及）零残留，只留现役入口；历史版 / 变体不并存，改文件同名覆盖、不生成 `.bak` / 副本 / 归档目录，源在仓库与线上。交付前跑 `check_project_clean.py --strict`，「疑似历史版本」项须为 0。判据见 01 册「产物落点」。
6. 🔴 **本地服务只走接口，启停权在人**：技能只按地址发 HTTP，不拉起、不管理服务；探不通报错让人启动。
7. 🔴 **能力只从技能包取，不探本地环境**：模型、节点、配置、安装目录、权重一律不读、不列举、不扫描；存在性判定走服务端接口（被 `queued` 即存在）。用户明说「去看一下 XX」才动，且只动他点名的那一样。见 07 册。
8. 🔴 **技能包内不写本机盘符，项目记录只写本地盘符路径**：字体 / 浏览器 / node / 私钥按 `FXAI_FONT_DIR`、`PATH`、`FXAI_CRYPT_KEY` 解析；项目定位写本地规范路径（`<盘符>:\<路径>\<项目名>`，路径按实际填写，不固定 `workbuddy`），网络路径只作通道不入记录。判据见 03 / 05 册。
9. 🔴 **客户端为前置的技能开工先自检**：要读安装 / 数据 / 账号目录与登录身份的技能，按 08 册四步判定；缺配置、未登录就停在该步，提示装软件 → 登录 → 复制安装口令，补完重跑。
10. 🔴 **项目清单与记忆只由脚本写**：产物目录建好即 `fxai_project.py init` 建档，每完成一段用 `episode`/`stage`/`deliver` 登记；加工作业开工先用 `context` 定位项目；产出技能登记在 `check_standard.py` 的 `PRODUCERS`，缺指针体检报 ERROR、`--fix` 补齐。判据见 01 册。
11. 🔴 **记忆先判层再写**：项目口径与日志归项目目录（`_fxai_memory.md` + `.workbuddy/memory/`）；技能判据归该技能 `references/`；跨技能规范归本技能；跨项目判据才进工作区。五层见 01 册。
12. 🔴 **视频渲染中问进度一律查，不等终态**：问「第几镜 / 还剩几镜 / 还要多久」直接用 `shot_query`，判据＝保存目录里非 `merged/` 的分镜文件数，共用目录按任务窗口过滤。见 01 册。
13. 🔴 **会话记忆只留现行口径**：口径进 `MEMORY.md`，日期日志只做变更台账；旧结论被推翻就地改写为现行口径，同一关键词全文只命中一处；标题写口径不写时间；日志不记过程叙述与操作流水。判据见 09 册。
14. 🔴 **资源引用只填服务端相对路径**：`<子目录>/<文件名>`（三类基准不进串、子目录单层、正斜杠、多图逗号串）；rel 只从上传 / 生图 / 产物令牌、常量、接口列表取。判据见 10 册。
15. 🔴 **出图规范只在 `fxai-poster`**：封面 / 海报 / 配图的设计规范与质检门禁归它（08 册要素、09 册三道门、10 册提示词、`qc.py` 判据）；其他技能只留指针，出图后跑 `qc.py pre|prompt|post`，退出码 2 即重做。
16. 🔴 **对比片按源片画幅拼**：横屏上下、竖屏左右（判据见 01 册）。
17. 🔴 **浏览器运行时走公共件**：Chrome 检测与缺失补装统一调 `scripts/ensure_chrome.py`，其他技能只留指针；判据见 11 册。
18. 🔴 **交付成片总比特率目标 1600 kbps、最高 1800 kbps**：1800 是上限，以内合规不重制；码率数值只写在 `fxai-common/video_encode.py`，产线调统一出口，交付前跑 `scripts/video_bitrate.py` 只判上界；判据见 12 册。
19. 🔴 **记忆真身分层**：项目层 `<项目根>/_fxai_memory.md` + `.workbuddy/memory/`（`MEMORY.md` 指向真身，日志落该目录）；工作区层 `<工作区>/.workbuddy/memory/`。判据见 09 册。
20. 🔴🔴 **服务端数据的增删改查一律走对应 HTTP 接口**：续接帧、角色库、配置、资源、任务等一切归服务端的数据，其创建 / 删除 / 修改 / 查询一律通过对应接口完成；本地文件只作素材来源，不作服务端数据的操作入口。判据与接口示例见 07 册；各技能只留指针，不重写全文。
21. 🔴 **单一职责＋任务链串行递进**：技能与任务链每个环节按单一职责设计，一个环节只承担一项职责。任一创作管线按登记序列执行，上一任务产物齐全且门禁退出码 0 才进下一任务；能程序化的串行规则走 `scripts/task_chain.py`，项目 `任务链.json` 登记各任务。🔴 **每个环节统一范式：来源入（生成 / 指定复用二选一）→ 本环节职责 → 门禁出（即验收，含质检）→ 交付验收落盘**；门禁只验收最终产物，生成与复用同一口径，不合格不进下一步；质检是门禁的实现、不单设节点，出图节点的门禁直接跑质检脚本验最终图。任务名用链上正式名、文件名规范见 14/15 册。每个环节只做规范要求的事；服务端（本地与线上同口径）的输入/产物/暂存/队列只经 HTTP 接口读写，不在本机文件系统直接读写/搬移/清空/备份服务端目录，经验记忆不越过规范。场景设计排在出音乐之后按真实歌词编排。判据与管线登记表见 14 册。

## 规范体检

```bash
python scripts/check_standard.py <技能目录> [--junk] [--fix]   # 自身
python scripts/check_standard.py --skills-root <技能根> [--fix] # 全包批量
python scripts/check_project_clean.py <项目目录>            # 交付目录（判据全硬拦）
python scripts/fxai_project.py check <项目目录>            # 清单结构
python scripts/project_memory.py init|check|repair|audit|prune  # 项目记忆空间（参数见 09 册）
python scripts/sync_categories.py --site <站点根> [--write] # 类别表 → 客户端页面
python -B scripts/ensure_chrome.py --check-only --json  # 浏览器就绪自检
python -B scripts/ensure_memory_link.py <工作区> [--apply]  # 工作区记忆别名对齐
python scripts/task_chain.py <项目目录> status|next|gate <任务id>  # 创作任务链只读校验
python scripts/chain_run.py <项目> status|next|adopt|run|run-all|reset <id>  # 执行器+状态写回
python scripts/chain_audit.py <项目>  # 任务链验收打分（>=90 合格）
```

清单与记忆的读写一律走 `scripts/fxai_project.py`（init / episode / deliver / stage / memory），
调用见 `scripts/load_std_spec.py 01`；契约受检范围 = `check_standard.py` 顶部 `PRODUCERS`
字典（技能名 → category），新技能接入时在字典加一行。判据与豁免见 `scripts/load_std_spec.py 04`。

**执行层规范一律程序化（规范即程序，无 md 手册）**：规则 / 清单 / 模板内置 `scripts/*_data.py` 数据字典，经唯一 `load_*.py` 输出，SKILL.md 与任务链只留命令路牌；环节开工先加载并过 `--stamp` 指纹门禁，程序内不写注释。边界：项目产物 md 不动。完整规程见 02 册；数据公用归公共层、私有归技能、共用只存一份按需加载，见 02 册「数据归属与复用准则」。标准规范出口 `scripts/load_std_spec.py`（键 01~15，13 册由 `scripts/gen_route_index.py` 生成 `scripts/route_index_data.py`）；影视公共库出口 `scripts/load_film_spec.py`（键以 `--list` 为准，含镜头语言/表演/空间形体/动作描写/镜头描述/因果链/空场景/动作戏设计原理等，写提示词按环节挂载）；画面描述可拍规范出口 `scripts/load_shootable.py`（`public` 键，任何画面描述场景通用，门禁同此一份）。

项目类别只在 `categories.json` 定义一处：`init` 的合法取值、体检的类别校验、客户端项目页的
类型栏与默认阶段由它推导。加类别改这份 JSON + 跑 `sync_categories.py --write`，三步见 `scripts/load_std_spec.py 01`。
