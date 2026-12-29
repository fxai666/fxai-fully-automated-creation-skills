---
name: fxai-ad-visual-design
description: 广告视觉设计（视频广告封面 / 视频封面 / 发布封面 / 广告主视觉）。专属广告视觉知识库与广告图片供料层，连接自家生图能力与图片处理供料层，群像合影式主视觉直出并派生渠道比例；交付前过统一出图质检门。不做：视频本体生成、出图规范定义、平台发布。
agent_created: true
---

# 广告视觉设计

把一条已成片的广告 / 剧情 MV / 短剧变成可投放的广告主视觉：广告视觉知识库定构图与卖点层级，广告图片供料层汇总项目物料，自家生图能力出群像合影主视觉，统一出图质检门验成图，按渠道比例派生发布封面。

## 本技能文件清单（先读这里，再决定读哪册）

| 文件 | 什么时候读 |
|---|---|
| `references/01-广告视觉知识库.md` | 定广告主视觉构图、群像合影调度、卖点层级、色板与品牌留白 |
| `references/02-广告图片供料层.md` | 组装生图输入：母版关键帧、角色库、场景图、卖点、品牌信息 |
| `references/03-封面规格与质检.md` | 渠道比例、派生尺寸、三道质检门与指针 |
| `references/04-声音三模式.md` | 内置台词、外置配音、内置解说（内置旁白）的字段、映射与音轨口径 |
| `scripts/ad_visual_data.py` | 构图模板、知识库参数、渠道规格的程序唯一真源 |
| `scripts/ad_visual_feed.py` | 广告图片供料层入口：汇总项目物料 → 供料包 |
| `scripts/ad_visual_design.py` | 封面设计入口：供料 → 提示词 → 生图 → 质检 → 派生 |
| `scripts/ad_visual_chain.py` | 三条视频产线共用的广告视觉节点与声音模式真源 |

确定本次要做什么之后，只读对应的那一册，其余一律不读。

## 直接开跑

```bash
python scripts/ad_visual_feed.py <项目目录> --json
python scripts/ad_visual_design.py <项目目录> --style ensemble --ratio landscape
python scripts/ad_visual_design.py <项目目录> --style ensemble --ratio all
python scripts/ad_visual_design.py <项目目录> --check
```

`--check` 校验主视觉与渠道派生封面齐备、过质检门，退出码 0 为通过。

## 铁律速查

1. 出图规范与三道质检门的唯一出处归图片设计能力；本技能只维护广告视觉专属知识库与供料层，引用处留一行指针。
2. 人物形象锁角色库共享参考图，五官来自同一骨相基底；参考资源只填服务端相对路径 `<子目录>/<文件名>`。
3. 广告主视觉走自家生图能力，群像合影构图按知识库要素落提示词，文字上屏字体走白名单。
4. 产物落 `<工作区>/<项目名>/`，主封面与渠道派生封面按固定命名覆盖写回同一路径；过程文件进 `_tmp/`。
5. 本机生成服务按地址发 HTTP，探不通走云地址或提示人启动，启停权在人。
6. 成片、原始合并母版、广告主视觉同时进交付清单；交付前跑目录整洁检查返回 0。

## 指针

- 出图规范、模式选择、三道质检门、封面多尺寸规格 → `fxai-poster`
- 群像空间形体与同框调度 → `fxai-standard` 影视公共库
- 资产登记与服务端相对路径 → `fxai-standard` 资产清单与资源路径规范
- 字体白名单 → `fxai-standard` 字体规范
- AI 角标与显式标识 → `fxai-common/aigc_mark.py`

## 项目清单

产物目录建好即建档、每段更新：`fxai_project.py init "<项目>" --title <名称> --category image --skill fxai-ad-visual-design`；结构见 fxai-standard 01 册。封面主视觉产出后在项目清单 `publish` 段登记。
