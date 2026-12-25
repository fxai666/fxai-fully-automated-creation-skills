---
name: fxai-weixin-gzh-publisher
agent_created: true
description: 微信公众号（服务号）内容创作、发布与维护：定位→选题→写稿→排版→发布→菜单→复盘。写文章 / 写推文 / 写稿 / 起草 / 做定位 / 涨粉 / 要菜单都命中本技能。发表形态分图文 news 与贴图 newspic；含素材上传、草稿与已发表管理、群发、发布查询、删文、菜单。不做其他平台发布与投放。
---

# 微信公众号发布与维护（图文 · 贴图 · 全周期运营）

本技能做公众号图文（news）与贴图（newspic）的全周期：定位、选题、写稿、配图、排版、预览、发布、菜单、复盘。

🔴 **写文章一律走任务链，规范全部程序化**：没有 MD 手册。规范、写作纪律、骨架模板、判据都固化进 `gzh_rules.py` / `gzh_spec_data.py`；每个环节读什么、做什么，由链上 `spec` 指针交给程序直读并落凭据、门禁验凭据。执行者不翻手册、不自己判断写几个版本、不自己决定带不带营销元素——链和程序说了算。

## 入口：建链 → 逐节点执行

```bash
# 建 7 节点链（命中判定、双版判定都固化在链里）
python scripts/gzh_chain_init.py "<项目目录>" --title "标题"

# 逐节点执行：next 吐出本环节规范+职责+门禁，run 由程序写状态与验收
python <fxai-standard>/scripts/chain_run.py "<项目目录>" next
python <fxai-standard>/scripts/chain_run.py "<项目目录>" run      # 默认跑下一个待办节点
python <fxai-standard>/scripts/chain_run.py "<项目目录>" status

# 手动查某条规范全文（一般不必，链会自动带 spec）
python scripts/load_gzh_spec.py --list            # 列出全部规范键与指纹
python scripts/load_gzh_spec.py 11                # 输出某键全文
```

7 节点全过（status 全 done）才算成稿；发布在链外、人工审核。

## 文件清单

| 文件 | 什么时候读 |
|---|---|
| `SKILL.md` | 本文件：定位、入口与路由 |
| `scripts/gzh_chain_init.py` / `scripts/load_gzh_spec.py` | 建链与按环节取规范全文时 |
| `scripts/wx_api.py` / `scripts/deliver.py` | 链外发布、草稿、群发、菜单、预览时 |
| `scripts/gzh_rules.py` / `scripts/gzh_spec_data.py` | 需核对规范正文或门禁判据时 |

规范全文由链上 `spec` 当场程序直读，只读对应的那一册，其余一律不读。

## 链外操作（发布 / 预览 / 配置）

命令清单和参数**以程序 `-h` 为准**，不在此罗列：

```bash
python scripts/wx_api.py -h          # 发布/草稿/素材/群发/菜单全部子命令与参数
python scripts/deliver.py -h         # 成稿预览（落 .preview_url）、收尾清端口
python scripts/wx_api.py precheck    # 首次自检：配置、清单、授权
```

- 默认只建草稿；`publish` / `mass` 需人工确认发法后才动。
- 草稿作者固定「凤希AI」、建完回读核对——判据固化在 `wx_api.py`，不用手记。

## 有哪些（跨技能依赖，这些是别的技能的程序/资源，不动）

- 配图规范与质检：`fxai-poster` 的 `qc.py`（`post` / `fit`）。
- 字体授权门禁：`fxai-standard` 字体白名单（首选 Noto Sans SC / OFL，微软雅黑亦可）。
- 经验库（复盘"下次动作"）：`fxai-content-review` 导出的 `经验库_文章.md`，开工前若在就带进本轮。

## 项目清单（页面按它显示进度）

产物目录建好即建档、每完成一段更新；结构与全部子命令见 fxai-standard `scripts/load_std_spec.py 01`。记忆随建档生成，开工先读它。

```bash
P=~/.workbuddy/skills/fxai-standard/scripts/fxai_project.py
python "$P" init "<项目>" --title <名称> --category wechat
python "$P" stage "<项目>" --script 2
```
