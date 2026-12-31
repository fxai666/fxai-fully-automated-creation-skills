---
name: fxai-dance-video
description: 舞蹈成片产线（用户级）。当用户要「做一支舞蹈视频 / 舞蹈成片 / 广场舞成片 / 齐舞视频 / 多人跳舞视频 / 给这几个角色编排并渲染舞蹈 / 卡点舞视频 / 女团舞成片」或创意层锁定舞蹈产线时使用。前置接 fxai-creative-dev 创意供料，编舞动作走 fxai-dance-design 公共供料层，按 13 节点任务链串行推进，渲染节点按 制作.json.render_pipeline 下发 mv-minimax-multiref.json 等生产管线，先生成三类封面再合规封装（成片开头固定铺 10 帧静音片头封面）并验收交付。与 fxai-dance-design 分工：前者是独立成片产线并拥有任务链，后者是跨管线通用的舞蹈动作编排供料层。
agent_created: true
---

# 舞蹈成片产线（fxai-dance-video）

把创意供料与角色形象编译成一支合规舞蹈成片：编舞方案 → 卡点音轨 → 人物图/场景图 → H3 提示词转换 → 渲染出片 → 生成封面 → 成片封装 → 验收交付。

**链路位置**：`fxai-understand-needs` 理解需求 → `fxai-creative-dev` 创意供料（供料层）→ 本技能舞蹈成片任务链 → 生产管线分派。

## 本技能文件清单（先读这里，再决定读哪册）

| 文件 | 什么时候读 |
|---|---|
| `scripts/load_dance_spec.py` | 开工按环节输出规范正文 `00`–`09`，附 `--list` / `--validate` / `--stamp` / `--check-stamp` |
| `scripts/dance_spec_data.py` | 规范正文与生产管线白名单唯一真相源，由加载器聚合输出 |
| `scripts/dance_init.py` | 立项建链入口：需求、制作.json、project_def.json、任务链.json、文件索引.json、runtime |
| `scripts/task_entry.py` | 任务名黑盒封装：`task_entry.py <任务名> run|gate`，`--check` 体检门禁齐全 |
| `scripts/dance_gate.py` | 供料包/编舞方案/卡点音轨/渲染/封装出口门禁 |
| `scripts/dance_feed.py` | 组装并校验 `舞蹈供料包.json`，从公共供料层派生舞种节奏与语汇 |
| `scripts/dance_bgm.py` | 卡点音轨：按分镜定稿时长 `duration + BGM_GENERATE_PAD(5.0s)` 请求生成配乐、下载后裁掉多余对齐画面时长，默认走 ACE 音乐生成（`fxai-slide-video/sv_bgm.py --model ace`，纯器乐 `[Instrumental]` + 英文白名单 Caption），可 `--engine score_compose` 回退本地合成；并写 H3 分段网格 |
| `scripts/dance_prompt_doc.py` | H3 提示词转换出口门禁：标准六段版式与触发词行校验 |
| `scripts/dance_render.py` | 按 `制作.json.render_pipeline` 下发生产管线 |
| `scripts/dance_package.py` | 成片开头铺片头随片封面与码率合规封装 |
| `scripts/dance_cover.py` | 生成封面节点：片头随片 `横版/竖版_<成片宽>x<成片高>.png` + 横版发布 `横版_1920x1080.png`（`horiz_16x9`）+ 竖版发布 `竖版_1080x1440.png`（`vert_3x4`）；项目 `封面.json` 配置标题/副标/角色/主色调锚点/场景/手势，多参考高分辨率生图 + 底部黑金淡渐变版式（渐变最高 `GRAD_OPACITY=0.30`，`GRAD_MAX_ALPHA=int(255*0.30)=76`，横竖版同铺；底边距竖版 `(H*0.04 + PORTRAIT_TEXT_LIFT=20) × PORTRAIT_BOTTOM_MULT=2`、横版 `H*0.04 × LANDSCAPE_BOTTOM_MULT=2 + LANDSCAPE_TEXT_LIFT=50`；竖版主副标间距 `TITLE_SUB_GAP=0.32×主标字号`；副标纯白 `SUB_WEIGHT=Medium`（约 500 字重）无描边）；`--verify` 门禁 |

**确定本次要做什么之后，只读对应的那一册，其余一律不读。**

## 直接开跑

```bash
S=~/.workbuddy-ai/skills/fxai-dance-video/scripts
P=~/.workbuddy-ai/skills/fxai-standard/scripts
python "$S/dance_init.py" "<项目名>" --brief "<需求>" \
       --style "K-Pop" --count 5 --bpm 128 --duration 22.5 \
       --render-pipeline "mv-minimax-multiref.json"
python "$S/dance_feed.py" build "<工作区>/<项目名>" --style "K-Pop" --count 5 \
       --bpm 128 --duration 22.5 --render-pipeline "mv-minimax-multiref.json"
python "$P/chain_run.py" "<工作区>/<项目名>" next
python "$S/task_entry.py" --check
```

`--render-pipeline` 决定任务链向后下发哪条生产管线，选型写在 `制作.json.render_pipeline`，渲染节点按配置读取：

| 选型 | 工作流 | 适用 |
|---|---|---|
| `mv-minimax-multiref.json` | 多参考 Ref2VA + 音频（默认） | 多角色、齐舞、统一场景与卡点音轨 |
| `mv-minimax-multi.json` | 多参考无音频 | 多角色视觉编排，音频后期铺 |
| `mv-minimax-single.json` | 单参考 | 单人独舞、首尾帧续接 |
| `img-h3-process.json` | 图生视频基础链 | 纯画面律动片段 |

## 任务链（13 节点，14 册第六节登记）

理解需求 → 立项 → 创意供料交接 → 编舞方案 → 卡点音轨 → 人物图 → 场景图 → H3提示词转换 → 渲染出片 → 生成封面 → 成片封装 → 收尾清理 → 验收交付。

每环节同构：`来源入 → 职责 → 门禁出 → 交付验收落盘`。run/gate 经 `task_entry.py` 黑盒封装，任务链只见任务名；生产管线与门禁工具映射集中在 `task_entry.py::TASKS`。

## 铁律速查（常驻）

1. 创意方案包与派单卡是指导性供料；舞种、人数、BPM、三段骨架、逐拍动作、卡点链与队形由本产线按 `fxai-dance-design` 推导，分镜时长计算统一调 `fxai-story-mv/scripts/engine_duration.py`（H3 24fps、17k+5 帧网格）。
2. 编舞动作六项齐全：采用依据 / 舞种与人数 / 三段式骨架 / 逐拍动作 / 卡点链 / 队形调度 / 连续性约束；起势、主段、收势齐备，动作有落点，多人站位写死。同一音乐分段按拍位编 3–4 个 `[Shot N]`，按动作类型选硬切或柔和衔接、单镜一个主运镜；结尾收势姿态 0.5 秒内到位、定格 1.5–2 秒（绝对秒数）。
3. H3提示词转换是渲染前独立节点，六段式过门禁，提示词真值落项目根 `六段式提示词.md`；渲染节点只读定稿。
4. 成片封装铺片头随片封面并按公共交付编码上限封装，24fps，帧数取解码实测值；门禁 `dance_gate.py package` 校验首帧与封面一致且封面段静音。
5. 生成封面为成片封装之前的独立节点，三类封面齐全：片头随片 `横版/竖版_<成片宽>x<成片高>.png`（实测视频 `fxai-common/video_meta.py::probe_video_size`，可复用竖屏发布）、横版发布 `横版_1920x1080.png`（`horiz_16x9`）、竖版发布 `竖版_1080x1440.png`（`vert_3x4`）；三类均只传目标尺寸给 `fxai-comfyui-image-gen/image_gen.py::generate_image(model="h3")`，MiniMax H3 技能内部提到原生 16MP 档送模、出图后缩回目标尺寸；配置写 `封面.json`，门禁 `dance_cover.py --verify`。
6. 先定场景与分镜并实算最终画面时长，再按该时长生成配乐；生成请求多 5 秒（`dance_bgm.py::BGM_GENERATE_PAD = 5.0`），下载后裁掉多余对齐画面时长，令牌与 `bgm_duration` / `bgm_generate_pad` / `bgm_engine` 记 `制作.json`；默认 ACE 音乐生成（`music-ace-api.json`，纯器乐 `[Instrumental]`，英文白名单 Caption 不写否定词），`--engine score_compose` 为本地合成回退。
7. 收尾清理与验收交付分设独立节点；交付物扁平落项目根，仅多张参考图单独 `image/`。

## 指针（公共供料与执行层）

| 环节 | 技能 |
|---|---|
| 创意供料与 launch 接续 | `fxai-creative-dev` |
| 舞蹈动作编排与镜头设计公共供料层 | `fxai-dance-design`（13 种供料方式，全管线通用） |
| 供料挂载与条件触发 | `fxai-standard/scripts/feeder_registry.py`、`dance_scope.py` |
| H3 写作规范与格式门禁 | `fxai-h3-video-prompt` |
| 音频分段与多参考 lines | `fxai-audio-video` |
| 执行端提交与上传 | `fxai-workflow/comfy_client.py` |

## 项目清单（页面按它显示进度）

产物目录建好即建档、每完成一段更新；结构与全部子命令见 `fxai-standard` `scripts/load_std_spec.py 01`。

```bash
P=~/.workbuddy/skills/fxai-standard/scripts/fxai_project.py
python "$P" init "<项目>" --title <名称> --category dance --skill fxai-dance-video
python "$P" stage "<项目>" --script 2 --image 0 --audio 0 --video 0
python "$P" memory "<项目>" --add "<一条结论>" --tag 决策
```

记忆随建档生成，开工先读它；写法见 `fxai-standard` `scripts/load_std_spec.py 01`「项目记忆」。
