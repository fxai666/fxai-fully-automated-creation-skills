LABEL = "意图路由索引"

TEXT = r"""# 意图路由索引（78 技能）

> 🔴 创意先行（最高优先级路由）：用户从零提出创作意图（「做条带货视频 / 做个卖货视频 / 电商带货 / 帮我做一首 MV / 帮我做个短剧 / 帮我生成一个广告 / 做条宣传片 / 做个口播视频 / 做个 PPT 视频 / 用这几张图这段话出个作品」）或给了素材只说需求（「不知道怎么做 / 你来创意 / 帮我们进行创意 / 根据这些来生成一个 XX」）时，首次一律命中 `fxai-creative-dev` 五步出方案，确认后 `launch` 接续对应下游产线；若已给全规格、分镜与创意方向并明确点名直接执行，或只要单点产物（一句文案 / 一首歌 / 一张图 / 一次换脸），则直奔对应能力。禁止直接跳到制作管线或按工作区旧 config 猜角色，角色真相源为 `~/.workbuddy/fxai_global.json`。创意层统一归为供料层：方案包与派单卡只提供故事/意象/人物/道具/轴线等指导性供料，各产线按自身规则消化，场景数/镜长/资产登记/门禁以本产线真相源为准，禁止把创意建议写死覆盖管线算法。带货/卖货视频先命中创意层并挂载商品供料层，确认后按出镜形态分派到现有生成产线。
> 用户说要做某件事时，先在本表按「意图 / 触发」找到技能，再读该技能的 `SKILL.md` 拿命令与参数。
> 本表只回答「用哪个技能、产出什么、边界去哪」，命令细节不在此重复。
> 本数据由 `scripts/gen_route_index.py` 从各技能 `SKILL.md` 的 description 生成；改过 description 后重跑，`--check` 校验一致性。

## 写作与脚本（14）

| 意图 / 触发 | 技能 | 产出 | 边界 / 下一步 |
|---|---|---|---|
| — | `fxai-fight-storyboard-doctor` | >- | — |
| 带货视频、卖货视频、电商带货 | `fxai-creative-dev` | 创意开发层（用户级，位于理解需求之后、选产线之前）。给一段文字加几张图片或零散素材… | — |
| 带货视频、卖货视频、电商卖货 | `fxai-ecommerce-video` | 电商带货视频商品供料层（用户级，集成在 fxai-creative-dev 创意层内… | → fxai-creative-dev |
| 从头开始生成 | `fxai-understand-needs` | 从头创作的第一步「理解需求」，一切从零生成的创作共用 | — |
| 演、表演设计卡 | `fxai-acting-design` | 表演设计（用户级，所有视频产线通用）。只要画面里有人要「演」——短剧文戏、双人主播/… | → fxai-h3-video-prompt / fxai-combat-design / fxai-dance-design |
| — | `fxai-directing-design` | 导演与镜头设计（用户级，所有视频产线通用）。把故事/分镜编译成一套可执行的导演方案：… | → fxai-h3-video-prompt / fxai-short-drama-script / fxai-storyboard-previz |
| 设计打斗剧情、动作设计、招式设计 | `fxai-combat-design` | 战斗设计与动作分镜（用户级） | — |
| 设计舞蹈、舞蹈动作编排、编舞 | `fxai-dance-design` | 舞蹈动作编排（用户级） | → fxai-h3-video-prompt / fxai-workflow / fxai-combat-design |
| 对白镜头（短剧分镜）写法硬规范 | `fxai-h3-video-prompt` | MiniMax Hailuo H3 视频提示词写作规范（用户级，通用）。覆盖我们用到… | → fxai-audio-video / fxai-singing-mv / fxai-digital-human-video |
| 写小说、短篇小说、长篇小说 | `fxai-novel-writing` | 小说创作（短篇 / 长篇）与封面图 | → fxai-short-drama-script / fxai-comfyui-image-gen |
| 写一部新短剧、拆已有剧本、写分镜 | `fxai-short-drama-script` | 短剧剧情档案与分镜脚本的拆解/写作（用户级） | → fxai-short-drama |
| 做故事板／分镜故事板／宫格图／关键帧／pre-viz／画面预演／多图参考出分镜／先出线稿看看／镜头联络表 | `fxai-storyboard-previz` | 分镜故事板预演（画面 pre-viz）。把用户给的多张参考图（角色图／环境图／道具图… | → fxai-h3-video-prompt / fxai-short-drama-script / fxai-singing-mv |
| 写口播文案、给文案加语气标签、按内容生成一篇口播稿 | `fxai-voiceover-script` | 口播文案生成（给现成文案加情感语气标签，或按原文提炼成篇），产出「用…的语气说<|e… | → fxai-voiceover |
| — | `fxai-weixin-gzh-publisher` | 微信公众号（服务号）内容创作、发布与维护：定位→选题→写稿→排版→发布→菜单→复盘。… | — |

## 声音（10）

| 意图 / 触发 | 技能 | 产出 | 边界 / 下一步 |
|---|---|---|---|
| — | `fxai-audio-align` | (音频字幕对齐) 把音频对齐成带时间轴的字幕 | → fxai-lyric-subtitle |
| 配乐、做个背景音乐、配个 BGM | `fxai-score-compose` | 通用配乐技能（用户级单点生成工具＋独立配乐任务链，全视频产线通用）。涵盖舞曲配乐、舞… | → fxai-songwriting / fxai-yue2 / fxai-music-style-dict |
| 写歌词、作词、填词 | `fxai-songwriting` | 歌曲创作上游策划层（写词 + 编曲规格）。把「一个想法」变成可执行的词稿规格单 LY… | → fxai-yue2 / fxai-singing-mv |
| 把这首歌换成 X 的声音、换个声音唱、音色转换 | `fxai-rvc-convert` | 音色转换 / 换声（SVC·RVC）：保留原曲伴奏、旋律、节奏，只把演唱者音色换成目… | → fxai-vocal-separate / fxai-voiceover / fxai-singing-mv |
| 人声.wav | `fxai-vocal-separate` | 人声分离（服务端 ComfyUI 模型工作流 · Mel-Band RoFormer… | — |
| 配音、口播稿配音、生成旁白 | `fxai-voiceover` | 数字人口播音频生成（文本转语音 TTS）。三引擎，默认 MiniMax H3（Com… | — |
| — | `fxai-whisper-transcribe` | 本地离线语音转文本（STT）。把录音/视频音轨转成中文文案 | — |
| 写歌、生成音乐、做一首中文歌 | `fxai-yue2` | 用 YuE2 生成歌曲的中文技能 | — |
| 翻唱、套这个旋律重写一首、拿这首歌的调子换歌词 | `fxai-yue2-cover` | Yue2 音乐翻唱（中文）。给一段参考音频 + 新风格 + 新歌词，先把参考音频的旋… | — |
| 写歌、生成音乐、配乐 | `fxai-music-style-dict` | 音乐风格词库（用户级公共能力）。内置 1000 张官方风格卡片与完整 Structu… | → fxai-singing-mv / fxai-yue2 |

## 图像（11）

| 意图 / 触发 | 技能 | 产出 | 边界 / 下一步 |
|---|---|---|---|
| — | `fxai-ad-visual-design` | 广告视觉设计（视频广告封面 / 视频封面 / 发布封面 / 广告主视觉）。专属广告视… | — |
| 装字体、下载字体、字体安装 | `fxai-font-install` | 集中管理白名单字体资源的下载与安装：从官方地址下载开源/免费商用字体，校验 sha2… | → fxai-standard |
| 选人物+服装+姿势生成角色造型图、生成穿搭展示图、角色造型照 | `fxai-character-styling` | 角色造型能力（用户级） | → fxai-role-management |
| — | `fxai-comfyui-image-gen` | 本地 ComfyUI 文生图能力（千问2.1 模板，原生中文提示词） | — |
| 只换脸、保留服装只换脸、传一张头像换脸 | `fxai-face-edit` | 人脸替换 / 修复 / 整片角色替换：整片视频人脸精修（本机 ComfyUI 分段链… | → fxai-comfyui-image-gen / fxai-digital-human-video / fxai-xiangongyun-deploy |
| — | `fxai-fourview-gen` | 生成角色四视图/三视图。四视图必须提供角色参考图；三视图参考图可选（有参考→按参考人… | → fxai-workflow |
| 图片设计、构图设计、画面怎么布置 | `fxai-image-design` | 图片设计供料层（用户级，所有出图产线通用）。在写图片生成提示词之前，把「画面该怎么构… | → fxai-poster / fxai-scene-gen / fxai-acting-design |
| — | `fxai-image-to-jpeg` | 把 PNG/源图转成最高质量 JPEG（quality=95 + subsample… | — |
| — | `fxai-poster` | 图片设计（视频封面/海报/文章配图/社交图/电商图/信息图/视频内嵌图）。AI 生图… | — |
| 新建角色、加一个角色、列出所有角色 | `fxai-role-management` | 角色库管理（用户级） | → fxai-ai-legion |
| 场景图 | `fxai-scene-gen` | 生成场景图（可选把角色主体直接放进场景）。跨项目通用的「场景图」技能——抽象出两种模… | → fxai-singing-mv / fxai-workflow |

## 视频（22）

| 意图 / 触发 | 技能 | 产出 | 边界 / 下一步 |
|---|---|---|---|
| — | `fxai-explainer-video` | 解说演示视频编排产线（别名：一边解说一边演示 / 科普解说 / 讲解视频 / 解说短… | → fxai-story-mv / fxai-ad-video / fxai-digital-human-video |
| 贴仙宫云信息标、加仙宫云信息贴片、仙宫云引导卡 | `fxai-xiangongyun-infocard` | 仙宫云信息贴片（用户级单点工具，全视频产线通用）。给任意一条原始视频叠加仙宫云三拍循… | — |
| 做一支舞蹈视频、舞蹈成片、广场舞成片 | `fxai-dance-video` | 舞蹈成片产线（用户级） | → fxai-creative-dev / fxai-dance-design |
| 做一条广告、广告片、广告视频 | `fxai-ad-video` | 广告视频（广告片）制作管线（用户级） | → fxai-creative-dev / fxai-short-drama / fxai-singing-mv |
| — | `fxai-rework-chain` | 返修链 | → fxai-common / fxai-video-relay-frame / fxai-video-postprocess |
| 把录的视频压一下杂音、给录屏加字幕出成片、录制视频后期 | `fxai-recording-postprocess` | 人为录制视频的后期处理一条链（降噪→转写字幕→烧字幕+封面）。输入人录的无字幕视频（… | → fxai-video-postprocess |
| 用音频生成视频、音频驱动的视频、复用 MV 那套视频生成 | `fxai-audio-video` | 音频驱动视频生成（公共件，MV 与数字人口播共用）。拿一段音频 + 参考图 + 提示… | → fxai-workflow |
| 口播视频、数字人视频、数字人出镜 | `fxai-digital-human-video` | 数字人口播视频生成（口播音频 → 数字人出镜讲话的视频） | → fxai-voiceover / fxai-audio-video / fxai-singing-mv |
| 加信息贴片、贴个说明、加补充提示 | `fxai-infocard` | 给任意视频叠加「信息贴片」——半透明形状（卡片/气泡/胶囊/便签/绶带/尖标签/书签… | → fxai-lyric-subtitle / fxai-title-card |
| — | `fxai-lyric-subtitle` | (视频字幕) 给 MV / 视频加标准歌词字幕 | — |
| 花字、综艺花字、花字特效 | `fxai-huazi` | 花字——用 HTML/CSS 逐帧渲染动态文字特效，合成透明层贴回视频，替代 lib… | → fxai-lyric-subtitle / fxai-font-install / fxai-standard |
| 做首歌出个 MV、生成音乐并配视频、MiniMax 数字人 MV | `fxai-singing-mv` | 演唱式 MV（对口型演唱 MV）创作管线 | → fxai-story-mv / fxai-digital-human-video / fxai-short-drama |
| 加片尾、加片尾卡、做个片尾 | `fxai-outro-card` | 生成并拼接「片尾卡」——视频结尾那一张品牌收束卡（Logo + 品牌名 + 标语，可… | → fxai-title-card / fxai-infocard |
| 做一集短剧、自动生成短剧、出新一集 | `fxai-short-drama` | 短剧自动化生成管线 | → fxai-acting-design / fxai-combat-design / fxai-dance-design |
| 剧情 MV、叙事 MV、故事 MV | `fxai-story-mv` | 剧情 MV（叙事 MV）创作管线。一首带人声演唱的歌讲一个完整故事，画面用人物动作… | → fxai-singing-mv / fxai-short-drama / fxai-digital-human-video |
| 视频后期处理、加字幕出成片、做成片 | `fxai-video-postprocess` | 视频后期处理（工具箱 + 两套模板）：默认「普通字幕成片」（normal，无字幕母版… | → fxai-short-drama |
| 加转场、做叠化、划像 | `fxai-video-transition` | 视频转场后期（用户级，C 级后期组接手法）。把多段无字幕母版按转场清单做淡入淡出、闪… | → fxai-video-postprocess / fxai-standard / fxai-h3-video-prompt |
| 生成视频续帧、返修续接、上一段没生成先造接点 | `fxai-video-relay-frame` | 视频续帧（返修续接）。从指定视频取尾部帧+尾音轨，生成 scene_relay/N.… | → fxai-short-drama / fxai-audio-video / fxai-video-postprocess |
| 幻灯片视频、PPT 视频、配图视频 | `fxai-slide-video` | 幻灯片口播视频（别名：配图视频 / PPT 视频）。把口播文案做成「幻灯片式讲解」视… | → fxai-voiceover-script / fxai-digital-human-video / fxai-singing-mv |
| 给视频叠字、加标题卡、顶部加字 | `fxai-title-card` | 给任意视频叠加「标题卡」（按时间段压上去的文字层）。竖版压顶部横排，横版贴左/右边缘… | → fxai-lyric-subtitle / fxai-infocard |
| — | `fxai-video-editing` | (视频剪辑) 把长视频自动剪成精华合集并烧录字幕 | — |
| 视频超分、把这条片子放大到 2K、4K | `fxai-video-upscale` | 视频超分（本机 ComfyUI 分段工作流）：把整条视频**固定 2 倍**放大（R… | → fxai-face-edit / fxai-singing-mv / fxai-video-editing |

## 基础设施（4）

| 意图 / 触发 | 技能 | 产出 | 边界 / 下一步 |
|---|---|---|---|
| 素材库在哪、库里有什么、找一段开实例的录屏 | `fxai-asset-library` | 应用级素材库管家。管「能直接剪进片子的通用片段」——录屏、演示、对比、口播、实拍、配… | — |
| 这个素材存哪了、做个素材登记、素材台账 | `fxai-asset-registry` | 可复用素材登记台账。给任何项目目录建一份「素材登记」（人读 md + 机读 json… | — |
| — | `fxai-local-server` | 本地预览服务器。写完稿、出完图或生成任何 HTML 后，指定物理路径即可在浏览器看带… | — |
| 扒下来、抓取视频、下载这个链接 | `fxai-material-collect` | 素材采集。给一条网页链接，把页面上的视频与图集取回本地，供分镜拆解、角色替换、剪辑使… | — |

## 规范与复盘（7）

| 意图 / 触发 | 技能 | 产出 | 边界 / 下一步 |
|---|---|---|---|
| 角色审片、用专业能力审查、摄影指导审镜头 | `fxai-ai-legion` | 凤希AI「AI军团」——一个技能，下面挂一支专业角色队伍（摄影指导/导演/剧情MV需… | — |
| 清理项目、收尾清理、清掉过程文件 | `fxai-project-clean` | 项目收尾清理：按程序汇总的交付白名单，把项目目录里白名单之外的过程文件、归档、中间产… | — |
| 发布作品、自动发布、发到平台 | `fxai-browser-publish` | 自动发布。把项目目录里的最终成片配上封面、标题、简介、标签与 AI 标识，经发布单人… | — |
| 复盘这条视频、这篇文章、看下这条为什么没爆 | `fxai-content-review` | 内容复盘与经验库。对一条已发布（或已写好）的内容做诊断，把结论按岗位领域结构化写进… | — |
| 完全像真人手动操作 | `fxai-physical-publish` | 物理仿真发布通道。用系统级 SendInput 鼠标键盘操作真实浏览器窗口完成发布… | — |
| 技能规范、规范体检、整改技能 | `fxai-standard` | 凤希AI 技能包通用标准规范：文档铁律、产物落点、目录整洁、本地服务边界、字体白名单… | — |
| 交接、交接给下一个人、换人接手 | `fxai-work-handoff` | 工作交接清单。把一个做到一半的项目交给下一个接手的 AI 同事或人：在**当前实际工… | — |

## 基础设施与部署（6）

| 意图 / 触发 | 技能 | 产出 | 边界 / 下一步 |
|---|---|---|---|
| 缺什么模型、从模型库拷过来、模型库里有没有 X | `fxai-model-sync` | 从本机模型库按需检索并拷贝 ComfyUI 模型（权重 / LoRA / VAE /… | → fxai-model-registry / fxai-xiangongyun-deploy |
| — | `fxai-model-registry` | 管理 ComfyUI 模型的规范命名、身份核验与分册登记 | — |
| 更新技能包、升级技能、技能包更新一下 | `fxai-auto-update` | 凤希AI 技能包自动更新：请求官网 upgrade/skill.json 拿到版本号… | — |
| 升级 ComfyUI、更新本体、节点 | `fxai-comfyui-upgrade` | 通用 ComfyUI 整体升级（本地开发机 + 仙宫云实例同一套规范）：把 Comf… | → fxai-xiangongyun-deploy / fxai-comfyui-watcher |
| 续跑、断点续跑、从第几镜接着跑 | `fxai-comfyui-watcher` | ComfyUI 任务进度广播监听与「等任务完成」通知（全局共享，零依赖） | — |
| 装环境、下模型、部署到仙宫云 | `fxai-xiangongyun-deploy` | 仙宫云 GPU 实例一键部署凤希技能包（ComfyUI + fxai-toolkit… | → fxai-workflow / fxai-comfyui-watcher |

## 公共层（5）

| 意图 / 触发 | 技能 | 产出 | 边界 / 下一步 |
|---|---|---|---|
| — | `fxai-common` | fxai 全系列技能共用的底层公共件（公共目录，没有可触发的能力）。提供 HTTP… | → fxai-workflow / fxai-voiceover / fxai-comfyui-watcher |
| 加一种新的展示形式、改素材槽行为、查版式登记表 | `fxai-mixed-layout` | fxai 混排视频的公共件（**公共目录，不是技能，没有可触发的能力**）。装的是「… | → fxai-slide-video / fxai-ad-video / fxai-poster |
| ComfyUI 服务端模式 | `fxai-workflow` | ComfyUI 客户端公共层（工作流 JSON + comfy_client.py）… | → fxai-singing-mv / fxai-short-drama / fxai-scene-gen |
| 任务链内部怎样统一调执行工具、换模型改哪、外置语音怎么接 | `fxai-video-engine` | 视频执行引擎（**公共目录，不是可单独触发的创作技能，没有独立产出**）。把各视频任… | → fxai-audio-align / fxai-video-postprocess / fxai-ad-video |

## 使用口径

- 命中技能后只读该技能的 `SKILL.md`，按其命令与参数执行；本表不提供命令。
- 表内没有的意图：回包根 `SKILL.md` 清单核对技能目录，或问用户要哪一类产出。
- 技能 `description` 改动后重跑本脚本，`--check` 退出码 0 才算索引与数据源一致。
"""
