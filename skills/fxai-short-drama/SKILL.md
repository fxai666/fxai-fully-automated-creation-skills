---
name: fxai-short-drama
description: 短剧自动化生成管线。当用户说「做一集短剧/自动生成短剧/用双采版工作流出短剧/出新一集/批量生成多镜头短剧」时使用。流程：剧本→分镜（打斗镜先向 fxai-combat-design 取招式术语）→角色四视图+场景图→H3 六段式对白提示词→组装 lines_data→Ref2VA 批量生成→自动合并→（停止，人工目检无字幕母版）。字幕/烧录/封面/上线后期默认不跑，确认上线后走 fxai-video-postprocess（默认普通版，上线加 --template compliance）；本技能只写 COVER_PROMPT 提示词。不做：MV（→fxai-mv-pipeline）、口播（→fxai-digital-human-video）、纯生图（→fxai-comfyui-image-gen）、剧本（→fxai-short-drama-script）、封面出图与叠片（→fxai-video-postprocess）、多平台发布（→fxai-browser-publish）。
---

# 短剧自动化管线（fxai-short-drama）

核心模块 `drama_pipeline.py`（唯一真相源）；视频工作流复用 `fxai-workflow/shortdrama-minimax-filmdrama-api.json`（Ref2VA 多参考 + For 循环批量 + 视频合并）；角色四视图/场景图复用 `fxai-fourview-gen` / `fxai-scene-gen`。

## 本技能文件清单（先读这里，再决定读哪册）
| 文件 | 什么时候读 |
|---|---|
| `references/01-提示词规范.md` | 写镜头提示词前（数据规范、六段式、排版、六要素） |
| `references/02-自查门禁.md` | 写完提示词、提交前（三轮 `_audit.py` 判据） |
| `references/03-字幕与对齐.md` | 显式做字幕/对齐时（默认不跑；抑制、`<d>` 写法、烧录、镜头锚定） |
| `references/04-分段与时长.md` | 算时长、判段位、定重渲镜时（H3 公式、段映射表） |
| `references/05-项目档案与资源.md` | 建项目 / 新一集、配目录、搬资源、换服务器 |
| `references/06-生成与交付.md` | 提交渲染、单镜重生成、封面提示词（只写提示词，出图归后期）、验收；多平台物料套件为可选增强（默认不跑，见该册末节） |

**确定本次要做什么之后，只读对应的那一两册，其余一律不读。**

## 铁律速查（常驻）

1. **单集 ≥60 秒、单镜 3–10 秒**（10 是 H3 上限）；镜数不预设、台词一字不删，一句装不下就拆镜（02 册）。镜号 `no` 必须从 1 起连续、无重复无缺号，合并/删镜后重排（02 册「镜号连续性校验」）。
   🔴 **提交前必跑 `check_lines_against_storyboard.py`**：`<d>` 台词与「完整分镜脚本.md」**逐字一致**，
   不符即报错，处理只有**拆分镜**。
2. **结束索引必须 `-1`**（`build_workflow` 已强制写入）。
3. **主体引用唯一写法 `<Subject N>` 全称**（每次引用都写，不缩写）；**只有会开口说话的主体**才带说话人编号 `<Subject N> (Sx)`（可在出场句里提前声明），`(Sx)` 按开口先后**从 S1 连续**编号、不是主体简写，场景不带 `(Sx)`（01 册）。**号一旦定下整条目标视频内固定不变**：同一主体每次开口都用同一对标签+编号，音频绑定行照抄同一对；音频只借号不发号，没绑音频的第二个开口者照样是 S2（官方 §2.4 / §5.1 / §5.4）。
4. 🔴 **主体定义只写身份词一句**：`<Subject N> 是 <Picture M> 中的<身份词>。` **到句号为止**；保留类目写进延续分析（`保留人物身份、发型发色、服装样式与颜色、裤装、鞋履。`）。**不写任何具体颜色、款式、材质**，不照抄生图 prompt（2026-11-12 定稿，01 册 / h3 04 册铁律 17）。
5. **提交前必跑 `_audit.py` 三轮自查**，全绿才提交（`audit_gate()`）；改自检器做负向验证（02 册）。
6. `suppress_subtitles` **默认开**（不传即开），关要显式 `False`；范围＝对白字幕条 + 乱码文字（03 册）。
7. 🔴 **单镜返修优先**：某一镜不对只重生成那镜 —— `--single-shot N`（1 起，
   内部设为 开始=结束=N-1）。整集几十分钟，单镜几分钟。判定与定位走 `fxai-common/rework.py`。
   🔴🔴 **返修必须走 `rework_shot(project_root, ep, shot_no, shots)`（2026-12-03 用户定，已落代码）**，
   它一条龙做完：提交单镜 → 等**整集**合并 → 覆盖母版 → 写 manifest → **同步本集交付清单规格**。
   - 服务端 merger 按**保存目录**把全部段重新合并，单镜渲完后产出的 merged 就是**整集（含新镜）**，
     **不需要**本地 `rework.splice_segment` 拼回（旧说法已废止）。
   - 若拿到的是几秒裸片，`acceptance_raw(min_seconds=…)` 会拦下并**拒绝覆盖母版**（防误伤）。
   - ⚠️ **只把单镜裸片下到 `_tmp/` 就算完事＝漏交付**（2026-12-03 实际踩过：EP02 镜8 返修后母版没换、
     清单没同步）。返修收尾判据永远是两件事：**母版被替换 + 交付清单规格同步**。
   - 多镜返修走 `../fxai-common/rework_batch.py --shots 3,7,9`（串行，全部渲完才返回）；
     服务端每渲完一段都会合并回整集 → 并行互相覆盖，必须全部渲完再落盘。

8. **视线写落点**（01 册）。
9. **资源存在性只走接口**：`GET /fxai/down/file` 或提交被 `queued`（06 册）。
10. **上传走 `comfy_client` 的 opener（关系统代理）**，手写 multipart 会被代理改包报 500（05 册）。
11. **长任务用 `comfy_watch.py wait <pid>`**；同一 `prompt_id` 只提交一次（06 册）。
12. **whisper 只借时间，文字用台词真值**（短剧 `<d>` / MV 歌词）；中文 ASR 只做镜头级锚定。
13. **SRT 路径用相对 basename + `cwd`**，ffmpeg `subtitles=` 只收文件名（03 册）。
14. 🔴 **字幕上屏不许有标点**（2026-11-26 用户定）：句号、逗号、顿号、问号、感叹号、冒号、省略号、破折号、引号、括号——**一个都不许上屏**。标点只干两件事：断句、计时。台词真值 `<d>[Chinese]…</d>` 里照常写标点（TTS 靠它停顿），上屏时由 `strip_subtitle_punct()` 剥掉；烧录前 `audit_subtitle_file()` 逐条扫，带标点直接拒绝烧（03 册）。
14. **封面提示词必写、封面执行归后期（2026-12-01 用户定）**：全剧一张 + 每集一张，`COVER_PROMPT` / `COVER_ROLE`（+可选 `COVER_HOOK`）写进该集 `run_*.py` 顶部；本技能只写提示词，不生图、不叠片，缺提示词仅告警、不作开跑门禁。出 1080×1920 主图与铺片头 10 帧归 fxai-video-postprocess 在烧完字幕后执行（06 册）。
   设计规范与质检门禁见 `fxai-poster`：类型与必备要素按 `08` 册、三道门按 `09` 册、提示词按 `10` 册，封面出图后跑 `qc.py post` 过门。
15. **尺寸 / 音频模式 / 服务端目录 / 路径占位 / 打斗取词 / 封面模板路由 / 按集落盘**：判据见 06 册「交付铁律」节。
16. 🔴 **多站点物料可选、发布移交发布技能（用户 2026-11-22 定）**：按红果/番茄/快手/火龙等**各站点派生封面尺寸 / 头像 / 榜单 / 展示页 / 剧情介绍**这套（`platform_publish.py`）**默认不跑**，仅当用户显式要求时才执行，规格真相源仍是 `platform_publish_specs.json`。**最终发布一律以 `fxai-browser-publish` 为准**：平台封面策略、标题、简介、标签、AI/原创声明、发布单与回执都走该技能；本技能只负责交出成片 + 封面主图（铁律 14），不再默认产出逐站物料。
17. 🔴 **生成到合并成片即止（2026-12-01 定）**：出 merged 后只调 `acceptance_raw` 落盘无字幕母版，提示目检、不合格走单镜返修；字幕/封面/后期统一交 fxai-video-postprocess，默认普通版，上线加 `--template compliance`（铁律 14）。

## 开工前

读 `{data_dir}/经验库_视频.md`，标「顽疾」「已确认」的优先遵守。🔴 封面 / 字幕出字前读
`fxai-standard` 06 册：字体只从白名单选（标题得意黑、正文/字幕 Noto Sans SC），商业字库禁用。

## 🚨 开工前置

🔴 先读 `fxai-workflow/SKILL.md` 的「ComfyUI 服务端模式铁律」：服务由控制台启停，本技能只按地址发
HTTP；8188 探不通走云或提示人启动。地址取 `~/.workbuddy/fxai_global.json` 的 `comfy_url` +
`comfy_cloud_url`；模板取 `fxai-workflow/shortdrama-minimax-filmdrama-api.json`；参考图一律四视图
（自有角色传 `ref="avatar/000.png"` / `001.png`）。配置口径见 05 册。

## 入口命令

`python drama_pipeline.py --check`（自检）/ `examples/episode_template.py --project "<项目目录>"`（新项目模板）/ `comfy_watch.py wait <pid> --timeout 5400`（等合并）。出 merged 后调 `acceptance_raw(project_root, ep)` 落盘无字幕母版并目检——字幕/封面/后期默认不跑；后期走「fxai-video-postprocess」（默认普通版，上线加 `--template compliance`）。单镜重渲见 06 册；逐站物料默认不跑；发布走 `fxai-browser-publish`。

**渲染中问进度**：`shot_query.py <prompt_id>`（不记 pid 用 `now`），判据见 fxai-standard 01 册。

🔴 **技能脚本定位**：`comfy_watch.py`、`shot_query.py` 在 `~/.workbuddy/skills/`；先按本 SKILL 写的路径直接调。

## 项目清单（页面按它显示进度）

产物目录建好即建档、每完成一段更新；结构与子命令见 fxai-standard 01 册。

```bash
P=~/.workbuddy/skills/fxai-standard/scripts/fxai_project.py
python "$P" init    "<项目>" --title <名称> --category drama --skill fxai-short-drama
python "$P" episode "<项目>" --no 1 --name <集名> --dir "1、<目录名>" --script 2 --image 0 --audio 0 --video 0
```
