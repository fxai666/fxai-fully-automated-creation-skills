---
name: fxai-skillpack
description: 凤希AI全自动化创作技能包的整包说明书与市场入口：包内 55 个 fxai-* 目录（含公共层）的索引、安装规程与路由，覆盖写作与脚本/声音/图像/视频/基础设施/规范与复盘/基础设施与部署。当用户打开本技能包 zip、要求「安装整个技能包 / 这个包里有什么 / 把全部技能装上」，或要在包内按需求定位该用哪个技能时使用；具体能力的执行细节由对应技能目录里的 SKILL.md 提供。
display_name: 凤希AI全自动化创作技能包
display_name_en: FXAI All-in-One Automated Creative Skill Pack
description_zh: 凤希AI全自动化创作技能包：55 个技能与公共层，覆盖写作脚本、声音、图像、视频与部署；装上即用。
description_en: "FXAI all-in-one creative skill pack: 55 skills plus shared layers, covering scripting, voice, image, video and deployment. Install once, use on demand."
version: 3.0.0
category: 内容创作
agent_created: true
---

# 凤希AI-全自动化创作短剧MV数字人生成技能包V3.0

本 zip 是凤希AI全自动化创作技能包，内含 55 个 `fxai-*` 目录，覆盖写作与脚本/声音/图像/视频/基础设施/规范与复盘/基础设施与部署。
本文件是整包的说明书与市场入口：写清怎么装、包里有什么、按需求该读哪个技能。
单个能力怎么跑，由包内对应技能目录里的 `SKILL.md` 与 `references/` 给出，本文件不重复。

## 本技能文件清单

| 文件 | 什么时候读 |
|---|---|
| 本册 `SKILL.md` | 装包、看包内技能、按需求定位 |
| `references/01-模板总索引.md` | 记不清有哪些现成模板、想套已验过的版式 |
| `<技能目录>/SKILL.md` | 定位到技能之后，拿它的命令与参数 |

**确定本次要做什么之后，只读对应的那一册，其余一律不读。**

## 一、安装规程

1. 解压本包到任意目录。
2. 把包内每个 `fxai-*` 目录平铺复制到技能根 `~/.workbuddy/skills/`（Windows 为 `%USERPROFILE%\.workbuddy\skills\`），各目录同级并列。
3. 整个包不得塞进技能根下的单一子目录——嵌套之后子技能加载不到。
4. 公共层目录必须一并复制（`fxai-common`、`fxai-mixed-layout`、`fxai-workflow`、`专家包`），缺一个各技能都跑不起来。
5. 包根的 `README.md` / `安装说明.md` / `环境配置.md` / `凤希AI技能操作手册.html` 与合规三件套是文档，不复制进技能根。
6. 复制完成后按 `安装说明.md` 选「本地部署 / 仙宫云」配环境，并先读 `凤希AI技能操作手册.html` 与 `合规使用边界.md` 再动手。

## 二、包内清单（55 个 fxai-* 目录 + 专家包）

### 写作与脚本（9）

- `fxai-acting-design` — 表演设计：把情绪形容词编译成具象行动（所有视频产线通用）
- `fxai-combat-design` — 战斗设计与动作分镜
- `fxai-dance-design` — 舞蹈动作编排：三段式骨架 + 逐拍卡点 + 队形方案（所有视频产线通用）
- `fxai-h3-video-prompt` — MiniMax Hailuo H3 视频提示词写作规范
- `fxai-novel-writing` — 小说创作（短篇 / 长篇）与封面图
- `fxai-short-drama-script` — 短剧剧情档案与分镜脚本的拆解/写作
- `fxai-storyboard-previz` — 分镜故事板预演：多图整合→宫格线稿→关键帧（所有影视产线通用）
- `fxai-voiceover-script` — 口播文案生成（给现成文案加情感语气标签，或按原文提炼成篇）…
- `fxai-weixin-gzh-publisher` — 微信公众号（服务号）内容创作、发布与维护…

### 声音（8）

- `fxai-songwriting` — 歌曲创作策划：写词 + 编曲规格，产出 LYR-SPEC / ARR-SPEC 并编译成 YuE2 / Suno 输入（上游策划，音频交 `fxai-yue2`）
- `fxai-rvc-convert` — 音色转换 / 换声（SVC·RVC）：保留原曲伴奏、旋律…
- `fxai-vocal-separate` — 人声分离
- `fxai-voiceover` — 数字人口播音频生成
- `fxai-whisper-transcribe` — 本地离线语音转文本
- `fxai-yue2` — 用 YuE2 生成歌曲的中文技能
- `fxai-yue2-cover` — Yue2 音乐翻唱：参考音频抽 ABC 旋律，换风格/歌词重唱（写词按参考曲字数对齐，含 `cfg_scale=1` 铁律）
- `fxai-music-style-dict` — 音乐风格词库：1000 张风格卡片 + 三段九子项模板，按曲风族 / 人声 / BPM / 情绪检索（只取词不生音）

### 图像（8）

- `fxai-character-styling` — 角色造型：选人物+服装+姿势 → 提示词 → 场景工作流出造型图 / 穿搭展示图
- `fxai-comfyui-image-gen` — 本地 ComfyUI 文生图能力
- `fxai-face-edit` — 人脸替换 / 修复 / 增强 / 整片角色替换：换脸…
- `fxai-fourview-gen` — 生成角色四视图/三视图
- `fxai-image-to-jpeg` — 把 PNG/源图转成最高质量 JPEG…
- `fxai-poster` — 图片设计
- `fxai-role-management` — 角色库管理
- `fxai-scene-gen` — 生成场景图

### 视频（14）

- `fxai-ad-video` — 广告视频（广告片）制作管线
- `fxai-audio-video` — 音频驱动视频生成（公共件）
- `fxai-digital-human-video` — 数字人口播视频生成
- `fxai-infocard` — 给任意视频叠加「信息贴片」——半透明形状…
- `fxai-lyric-subtitle` — (视频字幕) 给 MV / 视频加标准歌词字幕
- `fxai-mv-pipeline` — 音乐→图片→MV 一体化生成管线
- `fxai-outro-card` — 片尾卡：结尾品牌收束卡（Logo + 品牌名 + 标语），出 PNG 或已接好片尾的成片
- `fxai-short-drama` — 短剧自动化生成管线
- `fxai-video-postprocess` — 视频后期处理（普通字幕成片 / 上线合规处理）：母版+SRT → 普通版或上线版，独立于短剧产线、默认不挂管线
- `fxai-video-relay-frame` — 视频续帧（返修续接）：从指定视频取尾部帧+尾音轨生成 `scene_relay/N.pt` 接点，供下一段按续接段序号接着生成
- `fxai-slide-video` — 幻灯片口播视频
- `fxai-title-card` — 给任意视频叠加「标题卡」
- `fxai-video-editing` — (视频剪辑) 把长视频自动剪成精华合集并烧录字幕
- `fxai-video-upscale` — 视频超分（本机 ComfyUI 分段 · RelayVSR x2 固定 2 倍）…

### 基础设施（4）

- `fxai-asset-library` — 应用级素材库管家：母版存一份、索引检索、按形态归档
- `fxai-asset-registry` — 项目素材登记台账：人读机读同源，只登记不动文件
- `fxai-local-server` — 本地预览服务器：指定物理路径即看带图预览，开工 ensure、收尾 finish、闲置自动退
- `fxai-material-collect` — 素材采集

### 规范与复盘（5）

- `fxai-browser-publish` — 浏览器自动发布（选择器/无头通道）
- `fxai-content-review` — 内容复盘与经验库
- `fxai-physical-publish` — 物理仿真发布：SendInput 真实鼠标键盘操作浏览器，零注入、零凭据、停顿随动作语义
- `fxai-standard` — 凤希AI 技能包通用标准规范：文档铁律、产物落点、目录整洁…
- `fxai-work-handoff` — 工作交接清单：项目做到一半换人接手时，在实际项目根写一份十三节清单

### 基础设施与部署（4）

- `fxai-auto-update` — 凤希AI 技能包自动更新：请求官网…
- `fxai-comfyui-upgrade` — 通用 ComfyUI 整体升级：本体/节点/依赖升最新，镜像源择优、GitHub 降级魔搭、节点验收
- `fxai-comfyui-watcher` — ComfyUI 任务进度广播监听与「等任务完成」通知
- `fxai-xiangongyun-deploy` — 仙宫云 GPU 实例一键部署凤希技能包（ComfyUI +…

### 公共层（4）

- `fxai-common` — 被各技能依赖，勿单独删
- `fxai-mixed-layout` — 被各技能依赖，勿单独删
- `fxai-workflow` — 被各技能依赖，勿单独删
- `专家包` — 被各技能依赖，勿单独删

## 三、路由

| 要做什么 | 读包内哪个文件 |
|---|---|
| 安装与配环境 | `安装说明.md`、`环境配置.md` |
| 合规边界、缺口与授权台账 | `合规使用边界.md`、`已知合规缺口清单.md`、`字体与素材授权台账.md` |
| 每个技能怎么触发、产出什么 | `凤希AI技能操作手册.html` |
| 某个技能的执行细节 | `<技能目录>/SKILL.md`，分册在 `<技能目录>/references/` |
| 记不清有哪些模板、想套现成版式 | `references/01-模板总索引.md` |
| 升级与回滚 | `fxai-auto-update` |
| 改技能前的规范体检 | `fxai-standard` |

## 四、模板总索引

全包模板按用途分七处（视频封面 / 幻灯片口播 / 数字人口播 / 标题卡 / 信息贴片 / 公众号文章），模板名、权威文件与选择路径见 `references/01-模板总索引.md`。

🔴 **新增模板的落点**：模板跟着「谁产出它」走，不另建公共模板目录；加完回该册登记。模板必须能被对应技能脚本直接跑起来（带可复制参数），只写文字描述不算模板。

## 五、联系与获取帮助 · 凤希AI

- 官网：www.fxai.site
- QQ 交流群：775649071
- 安装配置视频：https://www.bilibili.com/video/BV1EfHL6eEPQ/
- 如自行部署有困难，可联系凤希AI提供有偿部署/代生成服务。

> 本技能包由凤希AI整理分享，欢迎转发，转载请保留品牌与联系方式。
