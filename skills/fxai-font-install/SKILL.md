---
name: fxai-font-install
description: 集中管理白名单字体资源的下载与安装：从官方地址下载开源/免费商用字体，校验 sha256，装进系统字体库，登记字体名+协议+来源。当用户说「装字体 / 下载字体 / 字体安装 / 这个字体从哪下 / 把字体分享给别人 / 一键装字体 / 手写体字体」时使用。本技能只管字体文件的获取与安装，不管字体在图片视频里怎么排版用字（用字规范见 fxai-standard 06 册）。
agent_created: true
---

# fxai-font-install · 字体资源与安装

一份清单管住所有白名单字体的「从哪下、什么协议、校验值、怎么装」。分享给他人后，对方跑一条命令即可把同一批字体装到同一位置，版本与校验值完全一致。

## 本技能文件清单（先读这里，再决定读哪册）

| 文件 | 什么时候读 |
|------|-----------|
| `SKILL.md` | 本文件：约束/命令/铁律 |
| `data/fonts.json` | 要增删字体、查某个字体的地址/协议/校验值时 |
| `scripts/install_fonts.py` | 执行下载/安装/校验时，按命令调 |
| `scripts/load_fxai-font-install_spec.py 01` | 新增字体入清单、分享给他人、排查下载失败时 |

**确定要做什么后，只读对应那册，其余不读。**

## 前置与铁律（必读）

1. 🔴 **只收白名单字体**：新增字体前先在 `fxai-standard/scripts/load_std_spec.py 06` 确认协议（A 类 SIL OFL / B 类厂商免费声明）。白名单外的字体不进清单、不下载、不安装。用字规范以 06 册为唯一真相源，本技能不另立标准。
2. 🔴 **只从官方地址下**：`data/fonts.json` 的 `url` 必须是作者官方仓库/官网 release，不用第三方字体站、网盘、打包站。
3. 🔴 **登记校验值**：每个文件登记 sha256，安装后校验一致才算成功；清单缺校验值时用 `install` 跑一遍并回写 sha256，不跳过。
4. 🔴 **装到技能包公共字体库**：默认目标 `fxai-common/fonts/`（技能包公共字体库，所有技能共用）。这是唯一推荐落点——字体随技能包走，换机器/分享直接可用。网页渲染按相对路径引用（系统字体族名不可靠，见 `fxai-huazi/scripts/load_fxai-huazi_spec.py 02`）。要装 Windows 系统字体库时显式传 `--font-dir C:/Windows/Fonts`，非必要不用。
5. 🔴 **产物与缓存分离**：下载缓存走系统临时目录（`%TEMP%/fxai-font-install-cache`），不混进交付目录。
6. 🔴 **本地路径走配置**：字体安装根目录如需自定义，用 `--font-dir` 参数，不写死盘符到脚本。

## 命令

```bash
$PY "<技能>/scripts/install_fonts.py" list              # 列出清单全部字体
$PY "<技能>/scripts/install_fonts.py" list --font yozai # 只看某个字体
$PY "<技能>/scripts/install_fonts.py" urls              # 输出所有官方下载地址（分享用）
$PY "<技能>/scripts/install_fonts.py" install           # 下载+校验+装到 fxai-common/fonts
$PY "<技能>/scripts/install_fonts.py" install --dry-run # 只下载校验，不装
$PY "<技能>/scripts/install_fonts.py" verify            # 校验公共库字体是否完整
```

`$PY` 读全局配置 `python_exe`（默认 `python`）。`--font` 可限定单个字体 id（清单里的 `id` 字段）。

## 装完怎么被引用

字体装进 `fxai-common/fonts/` 后，消费者按文件引用（不依赖系统注册）：

| 消费者 | 引用方式 |
|--------|---------|
| PIL 画图（标题卡/信息贴片） | 字体文件绝对路径 `fxai-common/fonts/xxx.ttf` |
| libass 字幕 | ASS `Fontname` 按注册名，或改用花字走文件 |
| 浏览器叠层（花字） | 渲染时复制到网页目录 `@font-face` 相对路径（见该技能 scripts/load_fxai-font-install_spec.py 02） |

🔴 浏览器渲染**不要**依赖系统字体族名：实测毛笔字体即使注册进 Windows，Chrome 仍回退黑体。一律走公共库文件 + 相对路径。 <!-- std:allow -->

🔴 交付时记录字体名 + 协议到交付清单（06 册要求），本技能装字体不等于授权记录完成。

## 指针

- 字体协议白名单、用字规范、交付授权记录 → `fxai-standard/scripts/load_std_spec.py 06`
- 新增字体入清单、分享给他人、下载排错 → `scripts/load_fxai-font-install_spec.py 01`
