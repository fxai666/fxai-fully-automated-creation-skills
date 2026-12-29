---
name: fxai-ecommerce-video
description: 电商带货视频商品供料层（用户级，集成在 fxai-creative-dev 创意层内）。把「一个商品 + 卖点证据 + 主播或场景素材」编译成商品档案、卖点证据链、带货场景分镜骨架与商品供料包，供创意层 01/02/04/05 步消费后由 launch 分派到广告片/数字人口播/短剧/幻灯片口播现有产线生成成片。当用户说「带货视频 / 卖货视频 / 电商卖货 / 电商带货 / 种草转化视频 / 商品演示视频 / 黄金豆带货」或已有商品图与卖点要出带货片时使用。与表演/导演/图片设计等供料层平级，管「画面里卖什么、凭什么信、镜头按什么功能位排」；不做创意五步决策、不建新任务链、不直接渲染出片、不定义广告法禁词字面量。
agent_created: true
---

# 电商带货视频 · 商品供料层（fxai-ecommerce-video）

集成在创意层内的带货供料层：以商品本体为唯一主角，把商品档案、卖点证据、主播/场景素材与带货分镜骨架编译成可注入下游产线的商品供料包。创意层定稿后照常 `launch` 分派到现有生成工作流，本技能不新增入口、不重建渲染管线。

**链路位置**：`fxai-understand-needs` 理解需求 → `fxai-creative-dev` 创意层（挂载本层商品供料 + 带货分镜骨架）→ `launch` 分派 → `fxai-ad-video` / `fxai-digital-human-video` / `fxai-short-drama` / `fxai-slide-video` 生成成片。

## 本技能文件清单（先读这里，再决定读哪册）

| 文件 | 什么时候读 |
|---|---|
| `scripts/product_feed_data.py` | **规范正文唯一真相源**：01 商品身份锚定 / 02 卖点证据链 / 03 主播与出镜形态 / 04 场景与素材供料 / 05 带货场景分镜骨架 / 06 承诺与合规口径 / 07 创意层集成与分派 / 08 供料层区分 / 09 商品供料包契约 |
| `scripts/load_product_feed.py` | **每个环节开工必跑**：按 stage 或创意层步骤输出规范正文，附 `--stamp` / `--check-stamp` 与 `--check-product` 商品档案门禁 |
| `scripts/ecommerce_feed.py` | 组装与校验 `商品供料包.json`，从供料注册表派生 feeds 供创意层与下游产线消费 |

**本技能无 md 手册，规范全部内置程序；确定本次要做什么之后，只读对应的那一册，其余一律不读**（本技能的"册"即 `FEED` 键，经加载器按环节输出）。

## 🔴 规范内置程序，由加载器按环节输出

规范正文固化在 `scripts/product_feed_data.py` 的 `FEED` 字典，不存在 md 手册。**每个环节开工先跑加载命令**，程序把该环节必须遵守的规范正文输出，直接消费输出：

```bash
python scripts/load_product_feed.py --list
python scripts/load_product_feed.py --contract
python scripts/load_product_feed.py --validate
python scripts/load_product_feed.py product|selling_points|cast|scene|storyboard|compliance|routing|full
python scripts/load_product_feed.py --creative-step 01|02|04|05
python scripts/load_product_feed.py --stamp <STAGE> <项目根>
python scripts/load_product_feed.py --check-stamp <STAGE> <项目根>
python scripts/load_product_feed.py --check-product --json <商品档案.json> [--project <项目根>]
python scripts/load_product_feed.py --check-text --text <文案> [--project <项目根>]
python scripts/load_product_feed.py --check-lines --text <台词> [--project <项目根>]
python scripts/load_product_feed.py --list-banned [--project <项目根>]
python scripts/ecommerce_feed.py build <项目根> --profile <商品档案.json>
python scripts/ecommerce_feed.py check <项目根>
```

🔴 **两处单一真相，别处只留指针**：规范正文在 `product_feed_data.py::FEED`（改内容改这里）；环节→规范映射与门禁判据在 `load_product_feed.py` 的 `STAGES` / `CREATIVE_STEPS` / `check_product`（改加载关系与判据改这里）。新增规范键须同时进 `FEED` 与 `STAGES`。

## 铁律速查（常驻）

1. 商品本体是带货片唯一主角；剧本、歌曲、口播稿都退居为商品的表达工具，全片以商品档案为物料真相源。
2. 一条片 1–3 条卖点、单一购买动机与单一核心阻力；每条卖点绑定一个能被镜头证明、可当场验算的画面。
3. 卖点分资料明确 / 待核实 / 创意表达三档；只有资料明确档进口播承诺与信息贴片，每条挂参数 / 演示 / 对比 / 第三方一条证据。
4. 商品参考图主体完整、边缘清晰、背景干净、长边 ≥1500 像素、一图一物；首尾帧与全片各镜的颜色、款式、包装、Logo 与外观锚点逐项一致，单镜不合格只重生成该镜。
5. 主商品占画面中心 ≥60%；镜头按钩子 / 商品身份 / 使用场景 / 核心卖点演示 / 证据镜 / 主播讲解 / 权益收口的功能位排序，单镜 2–4 秒，一镜一个方向动作。
6. 分镜表最小字段集：镜号 / 时长 / 画面内容 / 景别 / 运镜 / 逐字口播 / 字幕花字 / 音效BGM / 备注；画面描述只写可见实物与动作。
7. 字幕静音可看懂、单条 ≤12 汉字，商品名、规格、价格逐字校对；口播先念后拍，领夹麦优先，采样 ≥48 kHz、信噪比 ≥20 dB。
8. 画面内文字后期添加；实测读数不剪不修、与包装标示同框，订单与快递面单隐私打码。
9. 卖点文案、口播稿、镜内台词、信息贴片、字幕、标题、封面字与花字提交前逐条过 `ad_compliance.audit()` / `audit_lines()`；商品档案与商品供料包组装自动过同一门禁，项目红线从 `制作.json.banned_words` 或 `禁语清单.json` 读。广告法禁词字面量、投放声明字面量与 AI 标识字面量由对应程序与当次投放要求运行时注入，本层只保留指针（见 `COMPLIANCE_POINTERS`）。
10. 参数与功效表述与包装标示、详情页、检测报告逐项核对并保留可查出处；出处未落实降级为创意表达。被比较价格取本渠道真实成交记录，赠品品名数量与活动口径核对；称重与对比镜头一镜拍完、读数不剪不修、与包装标示同框。
11. 供料包作为创意层派单卡交接物注入下游；场景数、镜数、镜长、资产登记与门禁由所选产线按自身规则推导，本层供料不覆盖管线算法。
12. 资源引用只填服务端相对路径 `<子目录>/<文件名>`；素材名按 `商品ID_镜头类型_版本号` 或 `商品ID_投放位_比例_版本号`。
13. 公共供料层（画面可拍规范、拍摄与组接手法、H3 写作规范、图片设计、导演、表演）按所选产线规则照常挂载；本层管「卖什么、凭什么信」，公共层管「怎么写画面」。

## 供料注册表与创意层接入

供料层登记在 `fxai-standard/scripts/feeder_registry.py` 的 `ecommerce` 键，环节 `scene` / `storyboard` / `h3_prompt` / `cover` 可按层取数；创意层在 `fxai-creative-dev/scripts/creative_data.py 06` 集成索引挂载，出镜形态到目标产线的映射见 `07`。

## 指针

| 环节 | 技能 |
|---|---|
| 创意五步、方案包、派单卡与 launch 分派 | `fxai-creative-dev` |
| 广告法合规词表与红线判据 | `fxai-ad-video/scripts/ad_compliance.py` |
| AI 显式与隐式标识 | `fxai-common/aigc_mark.py` |
| 商品图与封面出图 | `fxai-image-design` / `fxai-poster` / `fxai-scene-gen` |
| 画面可拍、拍摄组接、H3 写作 | `fxai-standard/scripts/load_shootable.py` / `load_film_spec.py` / `fxai-h3-video-prompt` |
| 生成产线 | `fxai-ad-video` / `fxai-digital-human-video` / `fxai-short-drama` / `fxai-slide-video` |

## 项目清单（页面按它显示进度）

产物目录建好即建档、每完成一段更新；结构与全部子命令见 `fxai-standard` `scripts/load_std_spec.py 01`。

```bash
P=~/.workbuddy/skills/fxai-standard/scripts/fxai_project.py
python "$P" init "<项目>" --title <名称> --category other --skill fxai-ecommerce-video
python "$P" stage "<项目>" --script 2 --image 0 --audio 0 --video 0
python "$P" memory "<项目>" --add "<一条结论>" --tag 决策
```

记忆随建档生成，开工先读它；写法见 `fxai-standard` `scripts/load_std_spec.py 01`「项目记忆」。
