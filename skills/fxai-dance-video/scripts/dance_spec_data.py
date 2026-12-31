# -*- coding: utf-8 -*-
"""舞蹈成片产线规范正文唯一真相源。"""

SPEC = {
    "00": """# 00 · 链路总纲与供料关系

上游 `fxai-understand-needs` 理解需求 → `fxai-creative-dev` 创意供料（创意方案包.md / 产线派单卡.md）→ 本技能 `fxai-dance-video` 舞蹈成片任务链 → 下发生产管线出片。

公共供料层按用途搭配，各存一份、跨管线复用：
- 舞蹈动作编排 `fxai-dance-design`（12 种供料方式，经 feeder_registry.dance 按 when_dance 挂载）
- 创意供料 `fxai-creative-dev`（指导性供料，不覆盖管线算法）
- H3 写作规范 `fxai-h3-video-prompt`、影视拍摄 `fxai-standard`、画面可拍 `fxai-standard`、图片设计 `fxai-image-design`
- 角色四视图 `fxai-role-management`、场景图 `fxai-scene-gen`、音频分段 `fxai-audio-video`、执行端 `fxai-workflow`

创意方案包与派单卡只提供主题、人物、意象与情绪，舞种、人数、BPM、三段骨架、逐拍动作、卡点链与队形由本产线按 `fxai-dance-design` 推导；镜头数、段长、音频分段由 `fxai-audio-video` 与 H3 网格实算。""",
    "01": """# 01 · 编舞方案规范

按 `fxai-dance-design` 公共供料层取数，产出六项固定内容：采用依据 / 舞种与人数 / 三段式骨架 / 逐拍动作 / 卡点链 / 队形调度 / 连续性约束。

- 三段式骨架：起势 → 主段 → 收势齐备，收势有明确落点。
- 一段一拍链：每个拍点只写一条可拍动作，写清手/脚/身体终点与重心落点。
- 多人必须写死站位：谁在画面哪一侧、谁在前谁在后、换位路径与惯性。
- 卡点链强弱交替：重拍急停 + 轻拍流动至少两轮，急停后接流动化解。
- 舞种风格与节奏按 `07` 册与 `styles.json`；技法与动机发展按 `08` 册；八拍与多人编排按 `09` 册；队形与空间按 `10` 册；镜头设计与拍摄方式按 `11` 册与 `camera.json`。
- 镜头设计：按动作类型配拍摄方式（见 11 册「动作→镜头」映射），同一音乐分段内可编 3–4 个镜头，景别、角度、运镜随动作变化；强拍爆点、重音切换与动作分句用硬切，旋转、流动过渡、抒情段与收势用柔和衔接（动作匹配／叠化／运镜过渡）；切点落强拍时切早半拍让动作落地，一条镜头只用一个主运镜，队形一变先回全景；独舞、双人舞、群舞按人数方案搭配。
- 结尾定格：收势姿态 0.5 秒内到位，定格 1.5–2 秒，以绝对秒数写进方案与提示词，按拍数写会随 BPM 漂移；定格时保留服饰惯性回摆，全体完整入画，音乐同点收束或留 0.3 秒余韵。
- 本节点只产编舞动作方案与镜头设计，提示词包装归「H3提示词转换」，音轨归「卡点音轨」。""",
    "02": """# 02 · 卡点音轨与 H3 分段网格

- 先定场景与分镜，按分镜定稿实算最终画面时长写进 `制作.json.duration`，再按该时长生成配乐。
- 分镜时长计算统一调 `fxai-story-mv/scripts/engine_duration.py`（`design` / `validate`，唯一算法真相源：H3 24fps、17k+5 帧网格、单镜 ≤10 秒），每段秒数落在网格上，合计等于画面时长。
- 配乐生成请求时长 = 画面时长 + 5 秒（`dance_bgm.py::BGM_GENERATE_PAD = 5.0` 唯一真源）；下载后裁掉多余部分，落盘 `dance_bgm.wav` 精确对齐画面时长；生成源短于请求按更长请求重试一次，仍不足按整小节循环补足并告警。
- 配乐默认 ACE 音乐生成：调公共配乐入口 `fxai-slide-video/sv_bgm.py`（`model=ace`，纯器乐 `[Instrumental]`），Caption 用英文白名单（只写「要什么乐器」，不写否定词；按曲风取模板或 `制作.json.bgm_caption`）；令牌记 `制作.json.bgm_token`，`制作.json.bgm_engine = "ace"`。回退本地合成：`--engine score_compose` 或 `制作.json.bgm_engine = "score_compose"` 走 `fxai-score-compose/scripts/score_compose.py`，同样按 `BGM_GENERATE_PAD` 多请求后裁掉余量。
- 音轨纯器乐、无人声，鼓点/军鼓/踩镲/拨弦与低音按八拍网格对齐；每拍 `60/BPM` 秒。
- 落盘 `dance_bgm.wav` 与 `配乐规格.json`，并在 `制作.json` 记录 `bpm`、`duration`、`bgm_duration`、`bgm_generate_pad`、`segments` 与 `beat_grid`。
- 本节点只出音轨与分段网格，不改写编舞方案、不生成提示词。""",
    "03": """# 03 · 人物图与场景图

- 人物图：优先指定复用角色库四视图（按 `fxai-role-management` 查得路径），来源登记 `制作.json.char_sources`；需新建角色时走 `fxai-fourview-gen`。人物图节点门禁验最终图，来源无关。
- 场景图：全片统一一个场景（`image/plaza_scene.png` 等），纯场景无人物，过 `scene_audit.py --generated --strict`；来源登记 `制作.json.scene_sources`。
- 资产统一经 `fxai-standard/scripts/asset_registry.py` 登记，三类资产各有独立清单；渲染参考图门禁读登记。""",
    "04": """# 04 · H3提示词转换

- 按 `fxai-h3-video-prompt` 六段式转译：主体定义 / 摘要 / 延续分析 / 详细描述 / 整体音效 / 非叙事音乐。
- 每段只定义实际出场主体，绑定 `<Picture N>`；音频标识 `<Audio 1>: fully_copy`；描述内无 `<d>` 台词、无触发词行。
- 详细描述首行风格句、第二行 `[Shot 1]`；同一音乐分段内按动作编 3–4 个 `[Shot N]`，编号连续递增，每镜写清景别角度＋一个主运镜＋对应拍位动作＋光影与服装锚点，跨镜光影/服装/场景一致；切法按音乐强弱与动作连贯性选硬切或柔和衔接，多镜时「摘要」第③句写镜头衔接句。
- 每个 H3 生成段是独立生成单元：段内 `[Shot N]` 按 `At MM:SS.mmm` 落本段相对时间，首个锚点从 `00:00.000` 起、单调递增、不超过本段时长，禁止把全片连续绝对时间写进各段；一个完整动作必须留足 H3 表演时间，收尾动作完整落定不被段尾截断。结尾定格写绝对秒数 1.5–2 秒；详细度与八要素过 `h3_format_gate.enforce_h3_conversion(profile="audio_driven", segment_seconds=本段时长)`。
- 提交前调公共导出器 `fxai-short-drama/export_shot_prompts.py::export_md` 把实际提示词真值写成项目根 `六段式提示词.md`：标准场景节 `## 场景一（9.41667s）`、节下写参考图与场景续接一段备注、六段各独立 `### 段名` + ```` ```text ```` 代码块；不自造镜名标题、不写「从几秒到几秒」区间。过 `check_project_clean.py` 的 `prompt_doc`。
- 渲染节点只读提示词产物，禁自行重组。""",
    "05": """# 05 · 渲染出片与生产管线分派

生产管线选型记录在 `制作.json.render_pipeline`，建链时由 `--render-pipeline` 指定，渲染节点按配置读取，不写死在环节里：

| 选型 | 工作流 | 适用 |
|---|---|---|
| `mv-minimax-multiref.json` | 多参考 Ref2VA + 音频（默认） | 多角色、多人齐舞、统一场景与卡点音轨 |
| `mv-minimax-multi.json` | 多参考无音频 | 多角色视觉编排，音频后期铺 |
| `mv-minimax-single.json` | 单参考 | 单人独舞、首尾帧续接 |
| `img-h3-process.json` | 图生视频基础链 | 纯画面律动片段 |

- 上传参考图/音频用 `fxai-workflow/comfy_client.py`，资源引用只填服务端相对路径 `<子目录>/<文件名>`。
- 提交用 `comfy_client.submit_workflow`，记录提交令牌与合并产物令牌进 `六段式提示词.md` 本片参数与项目记忆。
- 本机优先、GPU 提交前过显存门禁、输出目录白名单校验。""",
    "06": """# 06 · 成片封装、封面与合规

- 码率走 `fxai-common/video_encode.py` 的码率获取表（按成片短边定档取推荐目标与上限，`dance_package.py` 已调 `delivery_venc`），24fps，帧数取解码实测值；验收用 `fxai-common/bitrate_guard.py`。
- 生成封面在成片封装之前完成，三类封面齐全：片头随片封面 `横版/竖版_<实测宽>x<实测高>.png`（按成片方向，NAMING.cover_image 按方向分发）（尺寸来自 `fxai-common/video_meta.py::probe_video_size`，禁止用配置标称值，可复用竖屏发布）、横版发布封面 `横版_1920x1080.png`（`fxai-poster/cover_sizes.json::horiz_16x9`）、竖版发布封面 `竖版_1080x1440.png`（`vert_3x4`）；三类一律只把目标尺寸传给 `fxai-comfyui-image-gen/image_gen.py::generate_image(model="h3")`，MiniMax H3 生图技能内部按原生 16MP 档送模、出图后 LANCZOS 缩回目标尺寸，本节点不计算生图画布；版式风格由本产线自定（默认底部黑金渐变横幅 + 金色主标 + 副标 + 四角细线），场景读项目场景真值，项目 `封面.json` 配置标题/副标/角色/主色调锚点/手势与 `trim_edge`。
- 成片封装强制把同尺寸片头随片封面铺在成片开头，固定 `COVER_FRAMES=10` 帧（24fps 下 0.417 秒），封面段音轨 `anullsrc` 静音，正片可垫低音量纯器乐 BGM；封装门禁核对成片首帧与封面一致且封面段静音。""",
    "07": """# 07 · 收尾清理与验收交付

- 收尾清理为独立节点，`fxai-project-clean/scripts/clean_project.py --apply` 按程序汇总白名单删除过程文件，门禁 `--verify` 验白名单外无残留。
- 验收交付门禁 `fxai-standard/scripts/check_project_clean.py --strict`，验 `_fxai_project.json`、`_fxai_memory.md`、`.workbuddy/memory/MEMORY.md`、`六段式提示词.md`、`runtime.生成服务地址`、`交付清单.md` 与成片合规。
- 原片下载与交付清单「原片」行按公共标准册 01（`fxai-standard/scripts/load_std_spec.py 01`「原片必须下载一份到项目根」）执行：本地命名 `原版_<宽>x<高>.mp4`，由公共命名登记 `video_chain_naming.py::original_video` 拼名，本产线不另立写法。
- 交付物扁平落项目根，仅多张参考图单独 `image/`。""",
    "08": """# 08 · 门禁判据表

| 节点 | 门禁判据 |
|---|---|
| 理解需求 | `needs.py gate`：用户确认后放行 |
| 立项 | `chain_gate.py files 制作.json project_def.json 任务链.json 文件索引.json` |
| 创意供料交接 | `dance_gate.py feed`：创意方案包/派单卡/舞蹈供料包路径齐全且字段合法 |
| 编舞方案 | `dance_gate.py choreography`：六项齐全、三段式齐备、逐拍落点、站位写死、强弱交替、镜头设计与 1.5–2 秒定格 |
| 卡点音轨 | `dance_gate.py beat`：BPM/时长/分段网格与音轨实测一致，生成余量 `bgm_generate_pad ≥ 5` 秒 |
| 人物图 | `story_char_qc.py`（生成）或 `chain_gate.py files`（复用验最终图） |
| 场景图 | `scene_audit.py --generated --strict`（生成/复用同口径） |
| H3提示词转换 | `dance_prompt_doc.py` 校验 六段式提示词.md 标准六段版式、每镜头节 3–4 个 `[Shot N]`、每段独立 `00:00.000` 起算相对时间轴与结尾定格 1.5–2 秒 |
| 渲染出片 | `dance_gate.py render`：生产管线在白名单内、提交令牌与成片一致 |
| 生成封面 | `dance_cover.py --verify`：片头随片 `横版/竖版_<成片宽>x<成片高>.png`、横版发布 `横版_1920x1080.png`、竖版发布 `竖版_1080x1440.png` 齐全且尺寸正确 |
| 成片封装 | `dance_gate.py package`：码率按成片短边档位上限（`video_encode.BITRATE_TABLE`）、片头 10 帧封面与封面段静音 |
| 收尾清理 | `clean_project.py --verify` |
| 验收交付 | `check_project_clean.py --strict`""",
    "09": """# 09 · 环节角色映射

| 节点 | 角色 | 上报目标 |
|---|---|---|
| 理解需求 | 舞蹈需求分析师 | — |
| 立项 | 制片 | 理解需求 |
| 创意供料交接 | 创意供料官 | 立项 |
| 编舞方案 | 编舞师 | 创意供料交接 |
| 卡点音轨 | 音乐节拍师 | 编舞方案 |
| 人物图 | 角色设计师 | 创意供料交接 |
| 场景图 | 场景设计师 | 创意供料交接 |
| H3提示词转换 | H3提示词工程师 | 编舞方案 |
| 渲染出片 | 渲染执行 | H3提示词转换 |
| 生成封面 | 美术指导 | 渲染出片 |
| 成片封装 | 后期合规 | 生成封面 |
| 收尾清理 | 项目清理 | 成片封装 |
| 验收交付 | 交付验收 | 收尾清理""",
}
STAGES = tuple(SPEC)
PIPELINES = {
    "mv-minimax-multiref.json": "多参考 Ref2VA + 音频（默认）",
    "mv-minimax-multi.json": "多参考无音频",
    "mv-minimax-single.json": "单参考",
    "img-h3-process.json": "图生视频基础链",
}
DEFAULT_PIPELINE = "mv-minimax-multiref.json"
