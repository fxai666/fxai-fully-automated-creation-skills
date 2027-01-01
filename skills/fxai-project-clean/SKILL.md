---
name: fxai-project-clean
description: 项目收尾清理：按程序汇总的交付白名单，把项目目录里白名单之外的过程文件、归档、中间产物永久删除，只留清单内的最终文件与源素材。用户说「清理项目 / 收尾清理 / 清掉过程文件 / 只留交付清单里的 / 清残留 / 交付前清理」时使用。只读验收走 check_project_clean.py，真正删除走本技能。不做内容创作、不做渲染、不做服务端目录清理。
---

# 项目收尾清理（fxai-project-clean）

交付那一刻把项目目录清到只剩该留的：白名单由程序汇总，白名单外一律永久删除。

## 何时用

- 任务链「收尾清理」节点的 run / gate 由程序调用；
- 用户要求清掉项目里的过程文件、旧版、归档、抽帧、日志等。

## 文件清单

只读对应的那一册，其余一律不读。

| 文件 | 什么时候读 |
|---|---|
| `SKILL.md` | 触发本技能时，先读入口与铁律 |
| `scripts/clean_project.py` | 需要改白名单来源、删除判据或加开关时 |
| `scripts/load_fxai-project-clean_spec.py 01` | 预览里出现疑似要保留的文件、需人工判断时 |

## 单一职责

只做本地项目目录的清理：算白名单 → 列清单 → 永久删除 → 只读验收。
不碰服务端目录（那走 HTTP 接口，见 fxai-standard 01 册），不改清单内文件内容，不做备份或归档。

## 入口

```
python scripts/clean_project.py <项目>             # 预览：列保留 / 删除清单与体积，不删
python scripts/clean_project.py <项目> --apply     # 永久删除（os.remove / shutil.rmtree）
python scripts/clean_project.py <项目> --verify    # 只读验收：白名单外有残留返回 1
```

退出码：预览恒 0；`--apply` 完成 0；`--verify` 干净 0 / 有残留 1；参数错误 2。

## 白名单来源（程序即规则）

白名单完全由程序汇总，不手写清单：任务链 outputs ∪ 文件索引.json（逻辑名+物理名）∪ 固定锚点 ∪ 成品命名 pattern ∪ 保留目录。
判据细节、目录规则见脚本 `clean_project.py`，本技能不复述。需新增保留项，改任务链 outputs 或文件索引，不改本技能。
程序覆盖不了的人工判断（源素材是否仍要保留、命名例外）见 scripts/load_fxai-project-clean_spec.py 01。

## 删除铁律

- 只走永久删除（os.remove / shutil.rmtree），不进回收站；
- 删前打印清单与合计体积；默认预览，`--apply` 才真删；
- `.workbuddy/` 记忆空间绝不删除。 <!-- std:allow -->

## 验收

清理后 `--verify` 返回 0 方可进「验收交付」节点；`check_project_clean.py --strict` 管全套规范验收，两者职责分开。
