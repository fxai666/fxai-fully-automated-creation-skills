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

判据与填法见 `references/02-自查门禁.md`，入口命令见 `references/06-可运行脚本.md`。

1. 单集 ≥60 秒、单镜 3–10 秒；台词逐字一致；镜号从 1 连续、无重复缺号。
2. 结束索引 `-1`。
3. `<Subject N>` 全称引用；`(Sx)` 按开口顺序从 S1 连续，整条目标视频内固定。
4. 主体定义只写身份词一句，不写颜色款式材质。
5. 提交前 `audit_gate()` 三轮自查全绿。
6. `suppress_subtitles` 默认开；负向内容并入摘要末句，不新开段。
7. 单镜返修走 `rework_shot`，多场不连续指定生成走 `rework_scenes` / `--scene`；收尾判据＝母版替换 + 交付清单同步。要接上一段但其成片/接点缺失时，先用 `fxai-video-relay-frame` 造续接 PT，再提交本段生成（见 06 册「返修续接」）。
8. 视线写落点。
9. 资源存在性只走接口：`GET /fxai/down/file` 或提交被 `queued`。
10. 上传走 `comfy_client` 的 opener。
11. 长任务用 `comfy_watch.py wait <pid>`，默认无限等终态；同一 `prompt_id` 只提交一次。
12. whisper 只借时间，文字用台词真值。
13. SRT 路径用相对 basename + `cwd`。
14. 字幕上屏无标点；标点只用于断句与计时。
15. 封面提示词必写、执行归后期；出图与铺片头归 `fxai-video-postprocess`。
16. 每张场景图配 `assets/场景规格/<序号>.json`，`verified_at` 非空；`preflight()` 逐镜比对，臆造/方位错/无锚点/两段矛盾全部拦下。
17. 多站点物料默认不跑；发布以 `fxai-browser-publish` 为准。
18. 生成到合并成片即止；拿到 merged 立刻调 `acceptance_raw` 落盘，禁止只回写 manifest 令牌。
19. 台词行 `说：` 前零引导语；表情、状态、语气、对谁说拆成独立动作拍。
20. 🔴 **场景清单反查**：每镜提示词里的家具/陈设/固定物件必须能在 `assets/场景规格/<序号>.json` 清单里查到，无中生有硬拦（`scene_spec.audit_shot`）；随身道具不进清单。写分镜前先读场景规格。
21. 🔴 **叙事连贯性整集门禁**：提交前跑 `narrative_gate.audit_episode(SHOTS, ROOT)`——相邻同场景断续接须写 `relay_reason`、道具跨镜状态连续、台词因果角色不串位。单镜门禁全绿不等于接起来对。
22. 🔴 **场景规格一场景一文件**：每张场景图单独一份 `assets/场景规格/<序号>.json`，字段详尽（光调/机位/每件物件 name+aliases+zone+depth+facing+extent+state+supports+bbox+anchor+空区+备注），`verified_at` 非空；不并进大清单、不塞进 project_def。

## 开工前

读 `{data_dir}/经验库_视频.md`，标「顽疾」「已确认」的优先遵守。🔴 封面 / 字幕出字前读
`fxai-standard` 06 册：字体只从白名单选（标题得意黑、正文/字幕 Noto Sans SC），商业字库禁用。

## 🚨 开工前置

🔴 先读 `fxai-workflow/SKILL.md` 的「ComfyUI 服务端模式铁律」：服务由控制台启停，本技能只按地址发
HTTP；8188 探不通走云或提示人启动。地址取 `~/.workbuddy/fxai_global.json` 的 `comfy_url` +
`comfy_cloud_url`；模板取 `fxai-workflow/shortdrama-minimax-filmdrama-api.json`；参考图一律四视图
（自有角色传 `ref="avatar/000.png"` / `001.png`）。配置口径见 05 册。

## 入口命令

`python drama_pipeline.py --check`（自检）/ `examples/episode_template.py --project "<项目目录>"`（新项目模板）/ `comfy_watch.py wait <pid>`（等合并，默认无限等终态、不传 `--timeout`）。出 merged 后**第一时间**调 `acceptance_raw(project_root, ep, pid=pid)` 落盘无字幕母版并目检（禁止只回写清单令牌）——字幕/封面/后期默认不跑；后期走「fxai-video-postprocess」（默认普通版，上线加 `--template compliance`）。单镜重渲见 06 册；逐站物料默认不跑；发布走 `fxai-browser-publish`。

**渲染中问进度**：`shot_query.py <prompt_id>`（不记 pid 用 `now`），判据见 fxai-standard 01 册。

🔴 **技能脚本定位**：`comfy_watch.py`、`shot_query.py` 在 `~/.workbuddy/skills/`；先按本 SKILL 写的路径直接调。

## 项目清单（页面按它显示进度）

产物目录建好即建档、每完成一段更新；结构与子命令见 fxai-standard 01 册。

```bash
P=~/.workbuddy/skills/fxai-standard/scripts/fxai_project.py
python "$P" init    "<项目>" --title <名称> --category drama --skill fxai-short-drama
python "$P" episode "<项目>" --no 1 --name <集名> --dir "1、<目录名>" --script 2 --image 0 --audio 0 --video 0
```
