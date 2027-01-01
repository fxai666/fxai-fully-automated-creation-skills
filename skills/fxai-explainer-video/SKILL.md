---
name: fxai-explainer-video
description: 解说演示视频编排产线（别名：一边解说一边演示 / 科普解说 / 讲解视频 / 解说短片）。以解说文本为唯一时轴，逐节对齐画面操作与原生旁白；先全量内置生成，后期按节替换展示形式并保留原声。承接解说文案与逐节画面操作表，产出成片与逐节对齐验收表。剧情演绎归 fxai-story-mv，卖点广告归 fxai-ad-video，数字人出镜归 fxai-digital-human-video，幻灯片讲解归 fxai-slide-video，单纯配音归 fxai-voiceover。
agent_created: true
---

# 解说演示视频 · fxai-explainer-video

把一段解说文案变成「一边说、一边演示」的成片。解说文本是唯一时轴：每一节的旁白文字、该节画面正在做的操作、画面起始帧三者一对一；整片先由内置解说模式全量生成（画面与原生画外旁白一体），后期可指定节号替换展示形式并完整保留该节音频。

## 文件清单

| 文件 | 什么时候读 |
|---|---|
| `scripts/load_fxai-explainer-video_spec.py 01` | 拆解说动作单元、逐节对齐判据、展示形式选择与后期替换口径 |
| `scripts/load_fxai-explainer-video_spec.py 02` | 运行命令、门禁判据、交付验收项与清单登记 |

确定本次要做什么之后，只读对应的那一册，其余一律不读。

## 直接开跑

```bash
PY=<公共解释器>
SK=<本技能目录>/scripts
STD=<fxai-standard>/scripts

# 1 逐节对齐表校验 + 生成六段式提示词与起始帧清单
"$PY" "$SK/explainer_align.py" <项目根>/对齐表.json <项目根>

# 2 按清单生成起始帧并走内置解说全量渲染（复用 fxai-ad-video 的画面混排入口）
"$PY" "<fxai-ad-video>/scripts/ad_render_from_six.py" <项目根> --dry
"$PY" "<fxai-ad-video>/scripts/ad_render_from_six.py" <项目根>

# 3 后期按需替换某节画面、保留该节原声
"$PY" "$SK/replace_section.py" <项目根> --section <节号> --media <静态图或视频> --out <成片路径>

# 4 字幕合成与交付验收
"$PY" "<fxai-ad-video>/scripts/ad_final_assemble.py" <项目根>
"$PY" "$STD/check_project_clean.py" <项目根> --strict
```

产物目录建好即建档，每完成一段用 `episode` / `stage` / `deliver` 登记，收尾写项目记忆：

```bash
"$PY" "$STD/fxai_project.py" init "<项目根>" --title "<项目名>" --category other --skill fxai-explainer-video
```

## 铁律速查

1. **文本即轴**：逐节文本片段按序拼接须与原解说全文逐字一致，含标点；字数与时长通过语速窗校验（每节时长 ≥ 字数 / 5.6 + 0.25 秒）。
2. **逐节对齐**：每节 `[Shot 1]` 正在做的操作与该节 `<d>` 台词所说的操作一致；按节号逐条核对画面起始帧、动作、台词三项，错格即返工该节。
3. **全量生成打底**：整片所有节统一走内置解说模式一次提交，画面与原生画外旁白一体生成，音频时轴连续完整。
4. **后期替换画面留原声**：指定节号替换展示形式（静态图 / 幻灯片 / 信息图 / 其它视频）时，只替换该节视频轨，音频轨整段原样保留，时间码与总时长不变。
5. **形态按需**：工序、变化、运动等需要演示的节用模型生成动态画面；静态图、对照表、原理图、产品信息用幻灯或静态图承载；术语与关键要点可叠信息贴片。
6. **字幕与标识**：字幕按节内短句切分（单行 ≤17 字），成片按 `<工作区>/<项目名>/` 固定路径覆盖，过程件进系统临时区。

## 指针

- 逐节提示词格式与内置解说口径：`fxai-h3-video-prompt`
- 全量多参考批量渲染：`fxai-ad-video/scripts/ad_render_from_six.py`
- 起始帧批量生图：`fxai-scene-gen`
- 信息贴片 / 标题卡 / 字幕 / 标识：`fxai-infocard`、`fxai-title-card`、`fxai-lyric-subtitle`
- 项目清单、记忆、目录整洁、任务链：`fxai-standard`
