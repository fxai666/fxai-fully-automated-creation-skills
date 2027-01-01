---
name: fxai-browser-publish
description: 自动发布。把项目目录里的最终成片配上封面、标题、简介、标签与 AI 标识，经发布单人工确认后发到各内容平台，并把发布回执写回项目目录。当用户说「发布作品 / 自动发布 / 发到平台 / 召唤发布 / 查发布情况 / 多账号发布 / 发布单 / 接入新平台」时使用；只做发布与回执，不做剪辑、不做生成、不做素材采集。
agent_created: true
---

# fxai-browser-publish · 自动发布

本技能负责把项目目录里的最终成片发布到各内容平台并写回回执。实际执行走**物理仿真发布任务链**：`<发布目录>/tools/pub_run.py` 调用 `fxai-physical-publish` 驱动真实浏览器，按实例目录站点台账逐站发布。成片与回执留在项目目录；站点、账号、坐标、流程登记在实例目录。

## 文件清单（确定本次要做什么后，只读对应那一册）

| 文件 | 什么时候读 |
|---|---|
| `scripts/load_fxai-browser-publish_spec.py 01` | 从零实现发布能力、判断通道选型、定状态机与闸门时 |
| `scripts/load_fxai-browser-publish_spec.py 02` | 指定发布目录、生成骨架、配全局指针、判断数据归属时 |
| `scripts/load_fxai-browser-publish_spec.py 03` | 接入新站点、校准选择器、页面改版时 |
| `scripts/load_fxai-browser-publish_spec.py 04` | 加账号、切默认账号、扫码登录、排查串号时 |
| `scripts/load_fxai-browser-publish_spec.py 05` | 拟标题/简介/标签、定封面、出发布单时（文案口径先跑加载器） |
| `scripts/load_fxai-browser-publish_spec.py 06` | 发布后把平台、账号、地址、状态写回项目目录时 |
| `scripts/load_fxai-browser-publish_spec.py 07` | 发布前过合规、风控、回执闭环时 |
| `scripts/load_fxai-browser-publish_spec.py 08` | 发布单确认后逐阶段执行、授权边界、中断回滚、落地核实时 |
| `scripts/load_fxai-browser-publish_spec.py 09` | 首次打通站点、记录发布页地址、判断地址是否失效时 |
| `scripts/load_fxai-browser-publish_spec.py 10` | 按视频/图文/文章选渠道，或站点只有短信验证码登录时 |
| `scripts/load_fxai-browser-publish_spec.py 11` | 打通一格后回写动作序列、手法与坑；照台账执行时 |
| `scripts/load_fxai-browser-publish_spec.py 12` | 发文章（article）：正文注入、封面弹窗、直发口径时 |
| `scripts/init_hub.py` / `scripts/resolve_hub.py` | 浏览器通道首次初始化实例目录、自检指针时（物理链不用） |
| `templates/实例骨架.json`、`发布单.md`、`发布材料清单.md`、`发布信息.md` | 出单、建项目台账、写回执时复制的模板 |
| `config.example.json` | 共享规则模板：默认值与字段名，零站点零路径 |

**确定本次要做什么之后，只读对应的那一册，其余一律不读。** 浏览器通道的规范与脚本保留备查；当前实际执行走下方物理发布任务链。

## 直接开跑（当前任务链：物理仿真发布）

```bash
export FXAI_PROJECT="<项目目录>"          # 含 成片 / 封面 / 平台文案.json
export FXAI_PUBLISH_HUB="<发布目录>"      # 含 sites/ 发布单/ tools/
export FXAI_WIN_W=1440                     # 全站统一窗口基准
python -B <发布目录>/tools/pub_run.py <站点>
```

发布前文案自检跑 `fxai-physical-publish/scripts/load_pub_spec.py title_desc`，合规硬门跑 `... load_pub_spec.py compliance`。发布单授权模式为 `publish` 才真实发布。

## 铁律速查（常驻）

1. 🔴 **多平台分发禁勾首发/独家**：首发、独家、限时独占类开关一律保持未勾并回读确认。
2. 🔴 **只从项目目录拿成片**：只读输入，不重剪、不转码、不改名；物料与回执写回同一项目目录。
3. 🔴 **发布单是授权来源**：授权模式 `publish` 才真实发布，票据缺失即拒绝；扫码/验证码由用户本人完成，不代填代收。
4. 🔴 **落地核实才算已提交**：命中成功文案、页面离开发布页、列表出现本轮标题或拿到审核回执才算提交；结果页 URL 不等于公开链接。
5. 🔴 **已发布稿不擅改**：改稿、删稿、重发须用户单独授权，先在项目 `发布信息.md` 备注等决定。
6. 🔴 **窗口基准统一**：发布链第一步固定窗口，坐标按基准校验通过后才能点发。
7. 🔴 **文案按档位分写**：`tech` 技术名词前置可写实现；`mass` 钩子式、不写技术名词与制作过程。
8. 🔴 **凭据零外泄**：cookie、二维码、账号注册表只在实例目录，不进技能包与版本库。
9. 🔴 **运行一律带 `-B`**：技能目录内不写缓存、字节码、素材或产物。

## 指针

- 物理发布通道与脚本：`fxai-physical-publish`。
- 通用规范与字体素材授权：`fxai-standard`。
- 出图设计规范与质检门禁：`fxai-poster`。
