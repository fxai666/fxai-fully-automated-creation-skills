---
name: fxai-face-edit
description: 人脸替换 / 修复 / 整片角色替换：整片视频人脸精修（本机 ComfyUI 分段链，只修脸不改身份）、整片视频角色替换（MiniMax H3 分段重绘，保留原动作与运镜）、只换脸（一张头像只换脸，发型 / 服装 / 体型全保留）、全场景替换（人、场景、道具、配乐整套换掉）、主体替换（只换主体场景不动）。当用户要求「只换脸 / 保留服装只换脸 / 传一张头像换脸」「角色替换 / 换人 / 换掉主角 / 换套衣服」「全场景替换 / 换全部场景 / 场景道具都换掉」「主体替换 / 仅替换主体 / 只换主体」「整条片子精修一遍 / 人脸更清晰一点」「删掉画面里某个人 / 去掉另一个人 / 只留一位 / 删除指定人物」时使用。两条本机链路：face_restore.py（分段精修，只修脸）与 char_swap.py（H3 换人 LoRA，换什么由提示词口径决定）。只按地址发 HTTP，不启停服务。不做：生图配图（→fxai-comfyui-image-gen）、数字人口播（→fxai-digital-human-video）、建实例与开关机（→fxai-xiangongyun-deploy）。
agent_created: true
---

# 人脸替换 / 修复 / 整片角色替换

两条本机链路，先按「做什么」分派：

| 要做什么 | 走哪条 | 入口 |
|---|---|---|
| 整片视频逐段精修（只修脸，不改身份与服装） | 本机 ComfyUI 分段精修链 | `scripts/face_restore.py` |
| 整片视频换脸 / 换人 / 换装 / 换景（身份与外观按提示词口径换，保留原动作与运镜） | 本机 ComfyUI 分段角色替换链 | `scripts/char_swap.py` |

「换脸」走角色替换链：默认换整个人见 `06`，只换脸见 `11`，换人 + 换景见 `08`，只换主体见 `10`，音频替换 / 唇形同步见 `12` 第五节。

两条本机链的分段、提示词与接缝见 `05`、`06`；各具名模式见对应规则册。**角色替换已登记为创作管线 `role-swap`（任务链模式）**：立项用 `scripts/swap_init.py` 生成任务链，执行与门禁走 `fxai-standard` 的 `chain_run.py`，节点序列与门禁见 `12`。

## 工作流模式与按需规则（具名注册）

按名字路由：模式名写进 `需求.工作流模式`；新增一项登记一行 + `scripts/workflow_spec_data.py` 加一键。

| 类型 | 名字 | 触发词 | 规则册 |
|---|---|---|---|
| 模式 | 默认角色替换 | 换人、角色替换、换套衣服 | `load_swap_spec.py 06` |
| 模式 | 全场景替换 | 全场景替换、换全部场景、场景道具都换掉、按原片动作复刻并换景 | `load_swap_spec.py 08`（含配乐，必做） |
| 模式 | 主体替换 | 主体替换、仅替换主体、只换主体、只换这一个、场景不动只换主体 | `load_swap_spec.py 10`（场景/机位/画质/音轨不动） |
| 模式 | 只换脸 | 只换脸、只换面部、保留服装换脸、头像换脸 | `load_swap_spec.py 11`（一张头像只换脸，发型/服装/体型/场景全保留） |
| 模式 | 口播唇形同步 | 换声音、换配音、对口型、唇形同步、只换音频 | `load_swap_spec.py 12` 第五节（不传参考图，音频模式 `原音频`，主体绑视频里的人） |
| 按需规则 | 指定人物删除 | 删掉画面里某个人、去掉另一个人、只留一位、删除指定人物 | `load_swap_spec.py 09`（挂接到任一模式） |

模式口径见 `08`、`10`、`11`；未写模式名按需求判定。按需规则与模式叠加，不写进 `需求.工作流模式`；删谁留谁写进 `需求.人物改写`。

## 本技能文件清单（先读这里，再决定读哪册）

| 文件 | 什么时候读 |
|---|---|
| `scripts/load_swap_spec.py 05` | 走本机整片精修时：工作流、占位符、调参、接缝、排障 |
| `python scripts/load_swap_spec.py 06`（程序规范数据，原 `load_swap_spec.py 06`） | 本机换人 / 换脸：LoRA、提示词、主体绑定、镜头切段、逐镜质检闭环、排障；全文内嵌在 `specs/spec_06.py`，任务链执行时由 feeds 程序直读，AI 不翻 MD |
| `python scripts/load_swap_spec.py 07`（程序规范数据，原 `references/07`） | 建档 / 交付：目录、清单字段、对比片画幅、命名、提示词人读版 Markdown 排版；全文内嵌在 `specs/spec_07.py` |
| `scripts/load_swap_spec.py 08` | 全场景替换：拆镜头、分组模板、配乐、验收 |
| `scripts/load_swap_spec.py 09` | 删人物 / 只留一位：源片预处理、验收、清单 |
| `scripts/load_swap_spec.py 10` | 主体替换：只换主体不动场景、模板、保留段、验收 |
| `scripts/load_swap_spec.py 11` | 只换脸：一张头像、只换脸、发型/服装/体型全保留、模板、验收 |
| `python scripts/load_swap_spec.py 12`（程序规范数据，原 `load_swap_spec.py 12`） | 立项 / 执行角色替换任务链：8 节点序列（按需 9 节点含仙宫云贴片）、门禁、具名模式挂接、口播唇形同步、原片对比、主体绑定规则；全文内嵌在 `specs/spec_12.py` |
| `scripts/load_swap_spec.py` / `specs/spec_*.py` | 角色替换链规范加载器：各节点 feeds 的读取命令入口，`--list` 列全部规范键与指纹，`--stamp/--check-stamp` 落验加载凭据；规范全文唯一真相源在 `specs/`，任务链全程程序直读、零 MD 翻阅 |
| `scripts/swap_init.py` / `scripts/swap_prompt_gate.py` | 建链立项（`--sticker` 按需追加仙宫云贴片环节；生成任务链 + 文件索引 + 标准六段式提示词骨架）/ 提示词六段式标准格式门禁 |
| `scripts/swap_sticker.py` | 仙宫云信息贴片（按需）薄封装：转调独立技能 `fxai-xiangongyun-infocard/scripts/xgy_infocard.py`，按公共命名规范输出 `成片_<宽>x<高>_仙宫云.mp4`；立项带 `--sticker` 时用 |
| `assets/全场景替换提示词-*.md`、`assets/纯器乐配乐caption-*.md` | 全场景替换选提示词模板与 BGM caption 档位时 |
| `assets/主体替换提示词-*.md` | 主体替换选提示词模板时（默认＝人物、动物＝动物与静物） |
| `assets/只换脸提示词-默认.md` | 只换脸选提示词模板时 |

**确定本次要做什么之后，只读对应的那一册，其余一律不读。**

## 直接开跑

```bash
R=~/.workbuddy/skills/fxai-face-edit/scripts/face_restore.py
S=~/.workbuddy/skills/fxai-face-edit/scripts/char_swap.py
python "$R" 源视频.mp4 --out-dir .                      # 整片精修（只修脸）
python "$S" 源视频.mp4 --ref avatar/000.png --out-dir . # 整片换人（默认角色替换）
python "$S" 源视频.mp4 --start-index 0 --end-index 2    # 试片：只跑 3 段
python "$S" 源视频.mp4 --ref 头像.jpg \
    --prompt @~/.workbuddy/skills/fxai-face-edit/assets/只换脸提示词-默认.md \
    --out-dir .                                        # 只换脸
```

两条本机链「分段 → 逐段重绘 → 合并」，交付物是整片：精修链 10 秒一段只修脸，角色替换链 4 秒一段按提示词口径决定换什么。`--ref` / `--prompt`、路径、模板与接缝见 `05`、`06`、`11`。

**任务链模式（推荐，全模式通用）**：立项生成 8 节点链（含渲染后自动出原片对比片），之后只跟执行器走，不手工跑单脚本。

```bash
I=~/.workbuddy/skills/fxai-face-edit/scripts/swap_init.py
C=~/.workbuddy/skills/fxai-standard/scripts/chain_run.py
python "$I" --name 项目名 --src 源片.mp4 --mode 默认角色替换 --brief "需求" --ref 参考图.png --workspace <角色替换工作区根目录>
# 立项同时生成 文件索引.json（逻辑名↔带序号物理名）与全局六段式提示词骨架
G=~/.workbuddy/skills/fxai-face-edit/scripts/swap_prompt_gate.py
python "$G" <项目> 提示词.md   # 校验提示词六段式标准格式
python "$C" <项目> status     # 查任务名+状态
python "$C" <项目> next       # 下一待办节点
python "$C" <项目> run-all    # 从首个未完成跑到全通，门禁失败即停
```

节点序列、门禁与模式差异见 `12`。

## 铁律速查（常驻）

1. 🔴 **只按地址发 HTTP，启停权在人**：服务探不通就把开机命令打回给人，不自行启停。
2. 🔴 **参考图自动上传、提示词随项目走**：`--ref` 给本机图片路径会在提交前自动上传；`--prompt` 用 `@文件` 指向项目内提示词文件，模板复制一份到项目里再改，别动技能自带模板。
3. 🔴 **几条链按需求分派**：只修脸 → `face_restore.py`；只换脸 → `char_swap.py` + `11` 模板；换整个人 → `char_swap.py` + `06`；换场景 → `08`；只换主体 → `10`。
4. 🔴 **多人画面在提示词里点名**：用位置 + 穿着写清换谁、其余人物保持原样；不给点名时默认换最前景、动作最显著的那一位。
5. 🔴 **模式名写进清单**：`需求.工作流模式` 取注册表里的名字；只换脸模式必须写明保留发型 / 服装 / 体型。
6. 🔴 **产物下载后校验完整性**：MP4 查 ftyp 且体积过小判坏片；PNG 查 IEND、JPEG 查文件头。
7. 🔴 **等结果不长时间阻塞**：收到「仍在运行 / 你会被自动通知」即停，长等改用单次查状态。
8. 🔴 **产物只落当前工作区**：`--out-dir` 缺省取当前目录，产物名由服务端返回名定。
9. **他人肖像**：默认只处理自有素材；他人照片当头像属权利自负，交付时说明来源。
10. 🔴 **整片视频先跑门禁定链路**：开工前报耗时预估；精修走 `face_restore.py`，换脸 / 换人走 `char_swap.py`。换脸 / 换人先跑 `shot_gate.py` 测切点；交付前跑 `shot_qc.py --scan-step 4`、`shot_seam_check.py` 两道质检，判据以脚本为准。 <!-- std:allow -->
11. 🔴 **本机链的输入都是「服务端可读路径」**：传 ComfyUI 那台机器上的路径；服务装在本机时两者一致。
12. 🔴 **换脸 / 换人换什么由提示词口径定**：默认角色替换连脸带发型服装一起换；「脸对、衣服别动」走 `load_swap_spec.py 11` 只换脸模式；只修清晰度、不换身份走 `face_restore.py`。`--ref` 多张只认第一张。
13. 🔴 **配乐按 `load_swap_spec.py 08`**：要新配乐每次重新生成，caption 写完整三段式含 `Vocal Details` 并过无人声验收；沿用源片音轨为默认口径。
14. 🔴 **分辨率按显存档位给默认，不追源片长边**：`char_swap.py` 不传 `--max-side` 时由 `default_max_side()` 取档（≤16G→960 / 其余→1280）；**不得因源片分辨率高就抬档**，也不得写回 1080。 <!-- std:allow -->

## 指针（跨技能依赖）

- 本机优先的路由口径、等后台任务纪律 → `fxai-common`。
- 规范体检、项目清单 → `fxai-standard`（`scripts/load_std_spec.py 01`）。

## 项目清单（页面按它显示进度）

产物目录建好即建档、每段更新；子命令见 fxai-standard `scripts/load_std_spec.py 01`。

```bash
P=~/.workbuddy/skills/fxai-standard/scripts/fxai_project.py
python "$P" init  "<项目>" --title <名称> --category remake --skill fxai-face-edit
python "$P" stage "<项目>" --script 0 --image 1 --audio 0 --video 0
```
