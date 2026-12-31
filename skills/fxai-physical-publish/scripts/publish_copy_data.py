# -*- coding: utf-8 -*-

SPEC = {
    "title_desc": """\
# 标题与详情生成规范（发布执行标准）

## 一、定档
逐站读实例目录站点条目 copy_profile（类型层 types.<类型>.copy_profile 可覆盖），未标注一律 mass。
档位是「站点 × 内容类型」这一格的属性，不是站点属性。

## 二、先判作品性质，再选写法
creative（创作类成品：MV / 短剧 / 音乐成品，给人看）：走娱乐向钩子，作品本身的画面、人物、情绪、故事、看点。
tutorial（教程 / 操作演示 / 工作流教学，教人做）：实事求是按真实教程名称与内容写，不套娱乐钩子，不用煽情标题，不用互动句；各平台一视同仁。
判据：这条片子是教人做还是给人看。作品本身是操作演示的按 tutorial，不因题材是 MV / 短剧就写成娱乐向。
判据取自项目 `平台文案.json` 的 content_type 字段，缺省 creative。

## 三、标题规则
### tech 技术向
技术名词前置，标题前几个字就是技术点。结构「<技术名词> + <做了什么/得到什么>」。可写模型、工具、工作流、参数、规格、实测、复盘。面向想自己也做一遍的人。
### mass 大众向
开头是钩子：反差、悬念、名场面、情绪、具体一秒、一句口语。标题里不得出现技术名词。
标题写画面里发生的事，不写制作方做了什么。
短标题用 auto:N 由本站标题自动截取 N 字，在标点处收尾，不写死一句话。
### 视频类（MV / 短剧 / 视频成品）标题三段式（creative）
结构：主标题（作品名）｜ 核心概要（10~16 字）｜ 品牌标记（可选）。
主标题放最前，用作品名，不写剧集总名、不写「第X集」、不写「AI短剧」定性词，合集负责归集。
核心概要从本片剧情抽象最有张力的一句（冲突 / 反转 / 结果），10~16 字；只写作品名算单调。
品牌标记加末尾，用空格与概要隔开。一个标题贯穿全站；short_title 可精简（去品牌、空格代替「｜」）只供限长站。
字数上限查实例目录站点条目 limits，本规范不写具体数字。

## 四、详情规则
### tech 技术向
可写技术方案与选型、模型与流程、替换/保留范围、帧数与时序、分辨率与帧率、素材与音轨处理、复现要点、规格实测值、资料与开源地址、技术话题标签。
### mass 大众向
只写看得见感受得到的东西：画面里有什么（人物、场景、道具、色调、氛围）、情绪与看点（飒、反差、燃、某一秒高光）、一句钩子或互动。
一律不写：怎么做 / 怎么实现 / 怎么完成技术流程；技术名词与实现细节（模型、节点、工作流、整合包、脚本、参数、帧数、fps、分辨率、编码、超分、音轨、字幕、配乐重做）；制作痕迹；资料下载 / 开源地址 / 网盘链接 / 资源包说明。
判断口诀：念给不懂技术的朋友听，他只听出「这片子挺好看」才对；听出「这是教人做片的」就是写错。
详情写简短：标题已说清作品是什么，详情统一一句话，B 站与 YouTube 再加公共资料块后缀，其余站不加。

## 五、AI 显式标识句放详情末尾（用户 2026-12-21 定，全局通用，取代旧「首句」口径）
🔴 硬性格式：AI 声明句一律放到**详细描述的最末尾**，作为最后一段；严禁放在开头/首句、严禁放在每一段的开头。
creative：descr_lead_creative「本作品由凤希AI全自动化创作体系生成」，一句都不许出现「录制」。
tutorial：descr_lead「视频及教程由凤希AI全自动化创作技能体系自动创作录制」，可写「录制」。
位置规则：desc 结构 = 正文/剧情（可多段）→ 资料块（tech 站 B站/YouTube）→ **末尾最后一段放 AI 声明句**。gen_copy 拼装与 self_check 都按此判据，AI 声明句不在末尾一律 FAIL。
两档声明句都含「凤希AI」，本身即 AI 显式标识；品牌标记「凤希AI」所有平台都要出现，位置在描述末尾或标签里。
creative 详情与标题的正文里不写「自动化创作生成」「全自动化录制」（末尾那句声明本身除外）。

## 六、标签
公共标签合并进标签列表并去重。公共标签须过「无技术名词」检查；标签会并进标题的站点，带工艺 / 自动化意味的公共标签不得进大众向标题，用站点自定义标签覆盖。
标签上限小的站先写标签，避免按字数截断时被切掉。

## 七、AI 显式标识是红线
《人工智能生成合成内容标识办法》要求的显式标识是合规义务，两档都必须保留，不因「不写技术」删除。
只说明「这是 AI 生成合成内容」，不展开模型、流程、参数、手法。画面 AI 角标、任务 AI 标记、平台声明入口勾选照做。

## 八、出单前自检（逐站过，全过才出单）
该站档位已确定并标注；未标注视为 mass。
mass 站标题前若干字无模型 / 工具 / 工艺 / 参数 / 实测 / 教程类词。
mass 站详情无制作过程，无帧数、fps、分辨率、编码、音轨、字幕、配乐重做，无资料下载 / 开源 / 网盘链接。
两档 AI 显式标识仍在文案与画面里。
逐站文案确实不同；短标题是 auto:N 而非写死。
tech 站技术名词排在标题最前面。
pub_copy.py 逐站执行以上判据，返回违规项，空即通过。

## 九、违规处理
出单 / 预览阶段不过自检：改文案重新出单过目。
已建任务未提交：改任务文案再执行。
已发布到平台：不擅自改平台稿件，改稿 / 删稿 / 重发须用户单独明确授权，先在发布单风险栏与项目发布信息.md 备注记下等用户决定。
""",
    "site_order": """\
# 发布站点顺序与文案模式

## 站序
视频号 → 腾讯视频 → B站 → 抖音 → 快手 → 百家号 → 头条 → 贴吧 → CSDN → YouTube → TikTok → 微博。
小红书、知乎按长期口径不发，不进清单。

## 站点键
weixin_channels 视频号 / tencent_video 腾讯视频 / bilibili B站 / douyin 抖音 / kuaishou 快手 / baijiahao 百家号 / toutiao 头条 / tieba 贴吧 / csdn CSDN / youtube YouTube / tiktok TikTok / weibo 微博。
视频号（微信视频号）与腾讯视频（腾讯视频创作平台，即腾讯短视频 / QQ 视频）是两个不同平台，都要发，不混为一谈。

## 各站文案模式
full：三段式标题。brief：去核心概要，保留作品名 + 品牌标记（限长站）。short：从本站标题自动截取。
weixin_channels full 竖版封面，短标题用空格版去品牌，原创+含AI+合集。
tencent_video full 横版封面。
bilibili full 横版封面，tech 技术向，简介=首句+资料块不写作品正文，合集先定名。
douyin full 竖版封面，自主声明AI生成+合集。
kuaishou full 竖版封面，无标题框则标题并入详情首行。
baijiahao full 横版封面，详情上限 50 字。
toutiao brief 横版封面，作品声明AI生成，不勾「视频生成图文」。
tieba full 横版封面，无 AI 入口则标题末尾补「｜AI生成」。
csdn brief 横版封面，无声明入口则标识进标题与简介。
youtube full 横版封面，tech，英文标题，详情=首句+说明+资料块。
tiktok full 横版封面，无标题框则标题并入详情首行，AI 开关必开。
weibo brief 横版封面，标题上限 30 字。

## 字数上限与平台禁用字符
微博标题 ≤30；抖音标题 ≤30；百家号详情 ≤50；贴吧标题 5~80；CSDN 标题 ≤30、详情 ≤150。
平台禁用字符查 COPY_RULES["forbid_title"]：腾讯视频标题禁全角竖线「｜」，生成时自动替换为空格；self_check 发现残留直接 FAIL。
""",
    "flow_collection": """\
# 流程迭代、合集与人工验证规范

## 流程迭代三阶段
v0-init 初始化：站点从未跑过，走通整条路一次，产出 flows 骨架 + flow_meta.missing 清单 + 异常笔记；允许 optional 步骤满页跑。
v1-observed 提炼：用同一账号第二次发，删掉第一次的绕路，动作顺序压到最短，补录缺失区域；每个必做项都要有确定坐标。
v2-stable 稳定：连续两次动作序列无需临时改坐标或绕路，只维护不改结构，去掉所有 optional。
人工验证（短信码 / 人脸 / 扫码）属正常环节，不算异常介入，不影响升 v2。
点完发布即终点，流程里不得再挂发布后的验收步骤；publish_btn 为最后一步，其后只留一次确认回车与一句验证协作 note。
提速靠删等待、改判据、串动作，正式执行 scale 恒为 1.0；写死的 wait ms 改 wait_stable，原毫秒数作 timeout_ms 兜底；删显式 pause；说明性 note 搬进 flow_meta.notes。
滚动状态是路径的一部分：每个 scroll 都带 region 把鼠标放进表单列，到底格数宁多勿少。
区域用覆盖控件整体的矩形，不用 2x2 点，除非确实很小的图标并配像素扫描。
任何会改变窗口客户区尺寸的步骤不得进自动流程。
run_done ok 只代表步骤跑完，不代表发布成功；每站留一张即时判读图，上层确认后再进下一站。
草稿恢复是独立分支，描述与 AI 开关状态会重置，不沿用上一次结论；flows.video_from_draft 与空白页上传分开。
合规声明常藏在「展开 / 显示更多」后面且不止一层，要滚到底点展开再滚；找不到入口不记 none，把滚几格点哪个展开写进流程。
向导弹窗内部滚动与页面滚动是两回事，scroll 的 region 落在弹窗内容区。

## 合集标准
🔴 目标合集按「作品类型」从项目文件夹程序化推断，不固定某一个（用户 2026-12-23 立规，当日二次修订）：
发前跑 `python -B scripts/load_pub_spec.py --infer-collection <项目根>`（底层 work_type.py）。
第一判据 = 顶层分类文件夹名，第二判据 = 实际内容（题材/路线归属/教程词），互相印证：
  音乐 MV（MV/剧情式MV/音乐目录）→ AI原创音乐MV（照旧）；
  剧情短剧（短剧目录，连载剧名）→ 剧名本身（不套品类合集，高于旧 _drama_series_rule 的白名单）；
  带货/创意短片（带货视频/创意目录）→ AI创意短片；
  工作流教学（工作流教学目录 / ComfyUI 工作流）→ ComfyUI工作流教学；
  全自动化创作教学（软件教学目录 / 全自动化创作体系教学）→ 全自动化创作教学。
默认保守：创作类只有明确音乐 MV 证据才归 MV，否则一律 AI创意短片；禁止一律套「AI原创音乐MV」。
B 站是合集标准唯一定义方且必须第一个发；名称与简介由我们定，写进 config/collections.json 的 canonical，后面所有平台照抄。
站上已有同名合集：直接选，不新建。
没有同名、但当前发布界面有创建入口且能按原名建成功：按 canonical 原名建，不加后缀不改字，建完校验控件显示该名。
当前界面没有创建入口（下拉只有「不选择合集」/ 弹窗提示暂无但无新建按钮 / 要另开模块 / 播放列表属账号侧资产）：跳过，记 collection.state = skipped_no_entry 并写核查日期，不追问、不用近似名或截断名凑、不事后自动建。
站点根本无合集概念：记 collection = n/a。
判据：入口就在当前发布界面则建；要另开模块或换页面才能建则算没有入口，跳过。
YouTube / TikTok 的播放列表属账号侧资产、与发布页分离，按无创建入口跳过。

## 文案分层（创作 / 教程）
先判作品性质：教程 / 操作演示 / 工作流教学实事求是按真实名称与内容写，各平台一视同仁，不套娱乐钩子；创作 / 发挥类成品才走情绪共鸣钩子。创作类站点分档见 title_desc 规范。
详情写简短，统一一句话；B 站与 YouTube 末尾带公共资料块后缀，其余站不加。
AI 声明句按内容性质取 descr_lead_creative / descr_lead，一律放**详情最末尾**（用户 2026-12-21 全局口径）；creative 一句都不出现「录制」。

## 人工验证协作
遇验证码 / 扫码 / 人脸：主动点发送验证码，reveal 让位，对话里叫用户配合，用户填完点验证后立即收工。所有平台所有验证类型适用。
绝不代收、代填、代看验证码，绝不绕过验证，验证码只经账号本人之手；程序只做点发送与点验证两个提交动作。
发布按钮之后不挂任何 shot / wait / 验收步骤，点发布即终点；publish_btn 标 terminal，其后只留一次确认回车与一句验证协作 note。

## 站点台账字段
flows.<类型> 步骤数组，publish_btn 最后一步；flow_meta 记 stage（v0-init / v1-observed / v2-stable）、missing、verified、notes、speed_profile；compliance 记 declare_ai / original 的 state（done / unknown / n/a）与 note；collection 记 name 与 state。
compliance 的 unknown 表示未核实，下次发布前先核实再改 done，不照抄上一次结论。

## 统一窗口基准（发布链第一步）
所有站点共用同一浏览器窗口规格，不按站点各自台账旧尺寸跑：窗口外框左上角贴屏幕可见工作区原点 (0,0)，窗口高度 = 可见工作区高度，客户区宽度 = 1366（最接近各站 1440/1500，坐标缩放比最小，比 1280 稳）。
发布链每站第一步先跑实例 tools/win_preset.py，把窗口固定到该规格并写 config/window.json；引擎 regions.resolve / canvas_restore 一律读这个基准校验与换算坐标，不再按各站台账旧 client 还原尺寸。
基准存在时窗口客户区必须与基准一致（±3px），不一致直接拒绝执行，禁止带漂移坐标盲点；没有基准时才回落到各站录制 client。
屏幕坐标 = 客户区坐标 + window.json 的 origin_x/origin_y；人工实测一律在固定基准下做，坐标才跨站点、跨场次稳定。
""",
    "compliance": """\
# 发布合规硬门（每站提交前）

AI 声明与原创声明：逐站入口、勾选选项与回读要求见 `load_pub_spec.py --ai-declaration-sites`（`scripts/config/ai_declaration_sites.json`）。
合集（强制门禁）：每站提交前先跑 `load_pub_spec.py --infer-collection <项目根>` 从项目文件夹程序化推断目标合集（work_type.py，按顶层文件夹名+实际内容：音乐MV→AI原创音乐MV、剧情短剧→剧名本身、带货/创意短片→AI创意短片、工作流教学→ComfyUI工作流教学、全自动化创作教学→全自动化创作教学；禁止一律套 AI原创音乐MV），再核对站点所属合集/播放列表/专辑入口，有入口必按站上同名目标合集选上并回读；站上已有同名直接选；当前界面有创建入口按原名建；确无创建入口记 skipped_no_entry 并写核查过程；站点无合集概念才记 n/a。未核对合集不得点发布。
封面：上传设计稿后确认文字完整，不全走裁切拖正。
默认勾选项：头条「视频生成图文」取消；多平台分发 / 内容同步开关打开；首发 / 独家 / 限时独占一律不勾并回读。
人工验证：弹验证码 / 扫码 / 人脸时主动点发送，reveal 让位，对话里叫用户配合，用户完成点验证后立即收工，不代收代填代看验证码。
浏览器窗口一律不关。
平台侧落地核实：命中成功文案 / 页面离开发布页 / 带成功标记才算提交；列表页见到本轮标题或拿到审核回执才算落地。
""",
}

COPY_RULES = {
    "brand_title": "MiniMaxH3无限时长自动化创作 凤希AI",
    "lead_creative": "本作品由凤希AI全自动化创作体系生成",
    "lead_tutorial": "视频及教程由凤希AI全自动化创作技能体系自动创作录制",
    "summary_min": 10,
    "summary_max": 16,
    "site_order": ["weixin_channels", "tencent_video", "bilibili", "douyin", "kuaishou",
                   "baijiahao", "toutiao", "tieba", "csdn", "youtube", "tiktok", "weibo"],
    "sites": {
        "weixin_channels": {"label": "视频号", "mode": "full", "cover": "vert", "tech": False, "footer": False},
        "tencent_video": {"label": "腾讯视频", "mode": "full", "cover": "horiz", "tech": False, "footer": False},
        "bilibili": {"label": "B站", "mode": "full", "cover": "horiz", "tech": True, "footer": True},
        "douyin": {"label": "抖音", "mode": "full", "cover": "vert", "tech": False, "footer": False},
        "kuaishou": {"label": "快手", "mode": "full", "cover": "vert", "tech": False, "footer": False},
        "baijiahao": {"label": "百家号", "mode": "full", "cover": "horiz", "tech": False, "footer": False},
        "toutiao": {"label": "头条", "mode": "brief", "cover": "horiz", "tech": False, "footer": False},
        "tieba": {"label": "贴吧", "mode": "full", "cover": "horiz", "tech": False, "footer": False, "title_ai_mark": "｜AI生成"},
        "csdn": {"label": "CSDN", "mode": "brief", "cover": "horiz", "tech": False, "footer": False},
        "youtube": {"label": "YouTube", "mode": "full", "cover": "horiz", "tech": True, "footer": True},
        "tiktok": {"label": "TikTok", "mode": "full", "cover": "horiz", "tech": False, "footer": False},
        "weibo": {"label": "微博", "mode": "brief", "cover": "horiz", "tech": False, "footer": False},
    },
    "limits": {"weibo": {"title": 30}, "douyin": {"title": 30}, "baijiahao": {"desc": 50},
               "tieba": {"title_min": 5, "title": 80}, "csdn": {"title": 30, "desc": 150}},
    "forbid_title": {"tencent_video": ["｜"]},
    "banned_title": ["全场景替换", "角色替换", "AI生成", "AI制作", "智能合成", "逐帧", "帧对齐",
                     "帧数", "fps", "分辨率", "编码", "超分", "重绘", "音轨", "配乐生成", "实测",
                     "教程", "复现", "技术方案", "实现"],
    "banned_desc": ["怎么做的", "怎么实现", "怎么完成", "工作流", "节点", "整合包", "脚本", "参数",
                    "帧数", "fps", "分辨率", "编码", "超分", "逐帧保留", "时序对齐", "音轨重新生成",
                    "配乐重新生成", "字幕重做", "素材替换范围", "烧录字幕", "网盘", "开源地址",
                    "github", "pan.baidu", "quark.cn"],
}
