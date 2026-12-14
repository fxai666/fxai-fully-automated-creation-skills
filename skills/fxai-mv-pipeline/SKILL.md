---
name: fxai-mv-pipeline
description: 音乐→图片→MV 一体化生成管线，专做人物对口型演唱 MV。当用户说「做首歌出个 MV / 生成音乐并配视频 / MiniMax 数字人 MV / 单场景·多场景·多参考 MV / 音乐短视频」时使用。覆盖：音乐生成（Yue2 / MiniMax Music 3 男女对唱）→ 千问2.1 人物与场景图 → MiniMax 三种模式 MV，提示词中文。不做：剧情/叙事 MV（→fxai-story-mv）、口播（→fxai-digital-human-video）、短剧（→fxai-short-drama）、纯生图（→fxai-comfyui-image-gen）、只生歌（→fxai-yue2）。
---

# 音乐 → 图片 → MV 一体化生成管线

🔴 **从头创作先走首步「理解需求」**：调 `fxai-understand-needs` 的 `NeedsFlow`，对话澄清 + 用户确认后才创作。

把「一段音乐需求」变成「带数字人演唱的 MV 视频」。核心模块 `mv_pipeline.py`（唯一真相源），本技能与 MCP 入口都调它。

## 🚨 开工前置

🔴 **第一步读 `fxai-workflow/SKILL.md` 的「ComfyUI 服务端模式铁律」**（本技能经 `fxai-audio-video` 走它）：
服务端由控制台启停，本技能只按地址发 HTTP；8188 探不通 → 走云或提示人启动。
开工前读 `{data_dir}/经验库_视频.md`，「顽疾」「已确认」优先遵守。

🔴 **烧字幕出字前必读 `fxai-standard` 06 册**：字体只从白名单选（标题得意黑、正文/字幕 Noto Sans SC），商业字库禁用。

## 🚨 铁律（每次开工都守）

1. **全程 HTTP，状态只看接口**：进程管理归保活方（无 PID / tasklist / kill）；资源存在性只走接口（本机 `ls` 只作参考）；地址只从 `~/.workbuddy/fxai_global.json` 读（`comfy_url` / `comfy_cloud_url`），仙宫云端口段用 `8188`（`-80` 是管理端口）。
2. **等任务只等 `fxai:task_saved`**（＝合并/保存完毕）；等待期只查健康，取结果 / 拉列表 / 查 `/history` 留到报错时。
3. **提交 `POST /prompt` 前必须过格式自检**：所有提交走 `run_workflow`。规范表见 `references/01-提交与节点.md`。
4. **提示词职责**：三/四视图只写穿搭（发型/妆容/服装），全身入画/白底/8k 交给节点；场景图写完整描述（`05` 册）。
5. **三种模式**：`single` 单场景贯穿全曲、`multi` 按段落切场景（主角画进场景图）、`multiref` 四视图 + 无主角场景图分别喂入（**默认**）；multiref 场景图只排除主角 / 需绑定角色参考图的角色，群演 / NPC / 其他角色 / 路人 / 生活气息元素按剧情需要允许，主角靠 `char_rel` + 当歌穿搭注入（`02` 册）。
6. **三个 MV 工作流的 `925` 索引恒为 `开始=0 / 结束=-1`**，多场景与多参考导出默认的 `0/0` 会截断，由代码强制覆盖。
7. **创作时序**：写词 / 定曲风（上游 `fxai-songwriting` → 落成 `歌曲.md`）→ 音乐 → 真实时长 → 歌词先行对齐 → H3 公式算分段数 → 这时才逐段写提示词（`05` 册）。项目已有 `歌曲.md` 时从音乐这一步起。
8. 🔴 **分辨率只认实测，不得用配置值**（2026-12-12 用户定，程序写死）：`成片_{W}x{H}` /
   `母版_{W}x{H}` / 字幕 PlayRes / 封面尺寸 / 报告里的 W、H，**必须来自
   `fxai-common/video_meta.probe_video_size(视频)` 的 ffprobe 实测**。
   `制作.json` 的 `size.mv_width/mv_height` 只是「方向提示」——`multiref` 固定 1280×768（横）/
   768×1280（竖），`single`/`multi` 按最大边长 auto（`video_max_edge`，默认 1300，32 对齐）；
   拿标称值拼文件名会落成 `成片_768x432.mp4` 而实际 1280×768（《云上清欢》实测事故，432 还不整除 32）。
   `produce_song` 在 `results["mv"] = mv` 之后立即实测并覆盖下游一切，**探测失败抛错停线，不回退**。
   字幕仍不带后缀（跨尺寸复用）。
   🔴 **交付尺寸默认原样不动**（2026-12-12 用户定）：实测多少就交付多少，`_deliver_size()` 默认不隐式裁成
   16:9；封面迁就成片——`poster.derive_head_from_cover(母版, 成片)` 派生后由 `finish_with_cover` 贴首帧。
   平台硬卡比例时才显式 `--deliver-ratio 16:9`（保底部裁）；通用换尺寸走
   `fxai-video-postprocess/scripts/video_fit.py`（05 册）。
   🔴 **AI 标识在烧录/拼封面这一步就做掉**（2026-12-12 用户定，不靠事后手工补）：
   `lyrics_align.burn_subtitle(ass, 合并片, out, project=歌名)` 与
   `poster.finish_with_cover(..., project=歌名)` 默认都叠右下角「凤希AI生成」角标并写 AIGC 隐式元数据，
   角标实现只在 `fxai-common/aigc_mark` 一处；`mark=False` 仅限临时预览。
9. 🔴 **单段返修优先**：某一段不对只重生成那段 —— `produce_song.py --mv-segment=N`（0 起，
   隐含 `--mv-only`）。整曲几十分钟，单段几分钟。判定与定位走 `fxai-common/rework.py`。
   ⚠️ 产物是**该段裸片**（时间从 0 起），必须 `rework.splice_segment(成片, 裸片, 段号)` 拼回再烧字幕。
   多段一次提交走 `../fxai-common/rework_batch.py --shots 3,7,9`（串行，全部渲完才返回）；
   服务端每渲完一段都会合并回完整成片 → 并行互相覆盖，只认最后一段渲完那次。

10. **缺参考图先问用户要图**，拿到再上传；参考图只认用户给的那一批。
11. **成片抽帧目测验收**：每段中点一帧拼联络表，核对人物在场 + 穿搭符合当歌设定；日志 success 不算通过。
12. 🔴 **首帧门禁（2026-11-24 定）**：每段**第 0 帧必须是场景实景**，出现白底人物半身像/四视图即为不合格，
    整片重渲，别拿「1.5 秒后就正常了」糊过去。根因永远是提示词 `summary` 里写了 `<Picture N>`（H3 把它当帧锚点），
    已由 `produce_song.audit_ref2va_prompts()` 在 4/6 后硬拦（4 项：触发词首行 / 无 Picture 锚点 / 首帧钉死 / 主体定义极简）。
    规范原文见 `references/10-提示词写作规范.md` §2.2 / §5。
13. 🔴 **原音频驱动对口型（2026-11-24 定，详见 `references/10` §3）**：提供原音频 = **没有台词，不写 `<d>`**；
    `[Shot 1]` 第一事件**不带时间戳**（第一帧 0.000 就开口）；起止按该段真实 `vocal_windows`，
    **禁用首尾各 1 秒「闭唇过渡 / 提前收唇」安全区**；唇形只挂唯一歌手 `(S1)`，双人同框另一人不开口。
    景别 / 占幅 / 取景说法走公共门禁 `_audit_shot_terminology` 单一白名单，见 `references/10` §3.4.1；
    首帧钉死实景句照旧查（防白底首帧）。
    既往 MV（如 `伴读`）本来就是对的，这条是恢复原口径，不是新玩法。
14. 🔴 **Music3 对唱歌词单门禁**：提交生成前跑 `python music3_duet_gate.py <歌词单.md>`，退出码 1 即整改；判据见 `references/09` 第三节。
15. 🔴 **写 caption 前先查风格词库**：`fxai-music-style-dict` 的 `style_dict.py find --vocal duet --style <曲风>` 取官方卡片作骨架再改词，别从零硬编。
16. 🔴 **人物参考图＝四视图原图**：`char_rels` 直接指向 `song_charview/000.png`，穿搭照旧写在 prompt 里。规则已由 `produce_song.py` 代码固化，文档不再复述。
🔴 **供料层（两个横向技能，只供料不写 H3 提示词）**：
- `fxai-acting-design`（01/03/04，多段连贯加 05）：按歌词情感定强度 2–3 级，补视线/呼吸/微动作，写进六段式详细描述。
- `fxai-storyboard-previz`：**multi 取全套**（衔接对＝FL2VA 首尾帧，镜号表＝分段表，关键帧图＝人物+场景图）；**multiref 取 01/02 册**多图整合、镜号表与**同场景衔接对**（场景续接可承接），宫格图不取。
对口型与首帧铁律仍按 08/10 册。

## 文件清单（先读这里）

**不读完也能开工**：定下要干什么，只读对应那册。

| 文件 | 什么时候读 |
|---|---|
| `references/01-提交与节点.md` | 提交报错、改工作流 JSON、查节点号 |
| `references/02-三种模式.md` | 定下 single / multi / multiref 后（开工必读其一） |
| `references/03-分段与字幕.md` | 时长、人声判定、歌词对齐、时间轴、烧录 |
| `references/04-配置与归档.md` | 配环境、目录结构、补归档、加新歌 |
| `references/05-生产标准.md` | 写分镜、定场景数、逐段提示词、审美 |
| `references/10-提示词写作规范.md` | 🔴 **写/改任何 MV 提示词前必读**：六段式唯一事实源 + 原音频驱动对口型三条铁律（第一帧开口 / 按真实人声窗口 / 无台词不写 `<d>`） |
| `references/11-多语种双语显示规范.md` | 🔴 **多语种歌必读**：歌词字幕与封面一律「原语种 + 中文」双显示，程序门禁口径 |
| `references/12-间奏段写法实例.md` | 前奏/间奏/尾奏或段内先器乐后起唱时必读：四层锁 + 两份上线原文 + 模板 A/B + 六个反例 |
| `references/07-双人对唱.md` | 双人 / 多人对唱（两套模板、`- sing:`、f0 验证） |
| `references/08-音乐生成-Yue2.md` | Yue2 出歌（独唱默认） |
| `references/09-音乐生成-MiniMaxMusic3.md` | MiniMax Music 3 出歌（对唱默认） |
| `references/06-安装与分发.md` | 打包分发、装机（日常生产不读） |
| `scripts/*.py` | 要跑才看参数 |

> 分发整目录一起拷（含 `references/`）。

## 入口：一键生产 `produce_song.py`

两段式（音乐与渲染分开跑，中间人工创作分镜）：

```
python produce_song.py --song=<歌名> --phase music     # 出音乐 + 歌词对齐 + 分镜草稿
python produce_song.py --song=<歌名> --phase render    # 出图 + MV + 烧字幕
```

常用开关与语义见 `05-生产标准.md`：`--reuse-music`（render 阶段必带）、`--mv-only`、`--mv-segment=<N>`、`--regen-subtitle`；
放行开关只有两个且必须记明理由：`--allow-sub-fail`（字幕核定未过）、`--allow-mixed-audio`（识别用混音）。

🔴 **字幕是场景设计的前置，且全程过门禁**（程序固化，勿用描述代替）：
`人声.wav`（分离+去噪，纯度门禁）→ whisper **静音切片**三档（`silence_cuts`，切点只在静音中点） → **按字校准 `align_chars_monotonic` 三版投票** → **弱区局部重识别** → `subtitle_gate` 三道核定 → 才允许写分镜/生图。烧录前 `reheader_ass_to_video` 钉画布、烧完再验一次。离线复核：`python subtitle_gate.py --song-dir <项目>`。详见 `references/03-分段与字幕.md`。

渲染中问进度：`shot_query.py <pid>` 出已生成 N/M 镜、还剩几镜；判据见 fxai-standard 01 册。

> 🎵 **音乐模型**：独唱默认 Yue2、对唱默认 MiniMax Music 3，按人物数自动切换，`制作.json` 的 `music_model` 可覆盖；格式各读 08 / 09 册。
>
> 🎵 **上游写词**：词 / 曲风由 `fxai-songwriting` 产出 LYR-SPEC（词稿规格单）+ ARR-SPEC（编曲规格单），落成项目 `歌曲.md` 三段后本产线才能开工——`## 歌词` ← LYR-SPEC 的 `lyrics[].lines`、`## 曲风` ← 风格串（Yue2 的 style）、`## 音乐描述` ← caption 三段式（MiniMax Music 3 专用，缺省回退用 `## 曲风`）。逐字段映射见 `fxai-songwriting` 的 `references/05-compile.md` §4.4。已有成稿歌词与风格时按本产线格式直接写 `歌曲.md`，越过上游。

## 项目目录

每首歌一个以歌名命名的文件夹：单文件放项目根（中文名），图片进 `图片\` 子文件夹（`人物1.png`、`场景1.png`…）。完整目录树与清理白名单见 `04-配置与归档.md`。


## 项目清单（页面按它显示进度）

产物目录建好即建档、每完成一段更新；结构见 fxai-standard 01 册。

```bash
P=~/.workbuddy/skills/fxai-standard/scripts/fxai_project.py
python "$P" init  "<项目>" --title <名称> --category mv --skill fxai-mv-pipeline
python "$P" stage "<项目>" --script 2 --image 1 --audio 0 --video 0
```
