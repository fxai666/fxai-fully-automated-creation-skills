---
name: fxai-local-server
agent_created: true
description: 本地预览服务器。写完稿、出完图或生成任何 HTML 后，指定物理路径即可在浏览器看带图预览；服务常驻、改路径免重启，开工 ensure 即起、发布成功后 finish 清场，预览期间不闲置退出。凡是本地 HTML / md 需要预览（尤其中文路径、本地图片引用）都走本技能。触发词：本地预览、起个本地服务、看预览、预览 HTML、图片预览不了、localhost 预览。纯标准库，不对外网。
---

# 本地服务器（通用预览）

把任意本地目录挂成本地 web root，浏览器里看带图的完整预览。脚本 `scripts/local_server.py`，纯标准库、任何 Python 3 都能跑（不依赖 Pillow）。**只绑 127.0.0.1**，本机可见，不对外网。

## 本技能文件清单（先读这里，再决定读哪册）

| 文件 | 什么时候读 |
|---|---|
| 本册 `SKILL.md` | 每次都用：命令、固定工作流、铁律速查 |
| `scripts/load_fxai-local-server_spec.py 01` | 图片不显示、端口被占、双版本混图、想弄清改路径为何免重启、要改服务行为 |
| `scripts/local_server.py` | 直接执行，不必读；要改服务行为时才看代码 |

**确定本次要做什么之后，只读对应的那一册，其余一律不读。**

## 直接开跑

```bash
# 🔴 呈现前唯一入口（程序写死）：起服务 + 资源校验 + 真探活 + 出地址，一步到位、自愈
python scripts/preview.py "<项目目录>" 8765
# → stdout 输出 PREVIEW_URL=...，并落盘 <项目>/.preview_url；present_files 只认这个地址
#   服务死了会自动重启；探活不过就非零退出，不许交付 <!-- std:allow -->

python scripts/local_server.py finish                        # 🔴 收尾：停服务 + 删预览页 + 释放端口
python scripts/local_server.py ensure "<项目目录>" 8765       # 仅手动起服务/切 root（呈现前请用 preview.py）
python scripts/local_server.py check  "<项目目录>"            # 🔴 交付前资源体检：缺一个就退出 2
python scripts/local_server.py start  "<项目目录>" 8765       # 前台启动（需放后台运行）
python scripts/local_server.py use    "<另一个项目>" 8765     # 只切 root，服务不停
python scripts/local_server.py stop   8765                   # 只停指定端口
python scripts/local_server.py status                        # 看哪些服务在跑、当前 root
python scripts/local_server.py make   "<项目目录>"            # 只生成预览 HTML 不起服务
```

## 固定工作流（开工 ensure → 看 → 收尾 finish，全写进程序）

1. **开工即 `ensure`**：一篇文章刚定项目目录、还没动笔时就跑。服务没起就后台拉起（命令立刻返回，不阻塞），已在跑就直接把 root 切到这个项目。幂等，重复跑无副作用，返回的 URL 就是预览地址。
2. **看**：浏览器开返回的 URL，稿子改一次刷新一次。
3. **交付前 `check`**：正文里引用的图 / 音频 / 视频必须**全部**找到；缺一个就退出码 2，并在预览页顶部挂红条列出缺的文件。**资源没全部加载，这一版不算交付，不许提交。** <!-- std:allow -->
4. **收尾即 `finish`**：只在发布命令成功之后才 `finish`（不带参数 = 收尾本机所有预览服务）。预览期间服务常驻，绝不提前停。 <!-- std:allow -->

## 铁律速查（常驻）

0. **🔴 呈现前只走 `preview.py`（程序写死的关卡）**：任何「把稿子 / 页面交给用户看」之前，必须跑 `python scripts/preview.py "<项目目录>"`，从它输出的 `PREVIEW_URL=` 取地址去 present。**不得手工拼 `http://127.0.0.1:.../预览.html`、不得直接 present 源文件 `doc/正文.md`**——手工拼的地址不会探活，服务一旦在会话间被回收就会点开落空，这正是「预览掉了」的根因。`preview.py` 内部强制：ensure 起服务 → check 资源 → HTTP 真探活（失败自动重启）→ 输出并落盘地址，任一环不过就非零退出，不许交付。 <!-- std:allow -->
1. **只绑 `127.0.0.1`**：本机可见，不对外网，不做端口映射与公网访问。
2. **开工即 `ensure`，收尾即 `finish`**：不等用户喊「看预览」；`ensure` 幂等，`finish` 不带端口即收尾全部。
3. **收尾一律清场**：`finish` / `stop` 动作一致——杀进程 → 删状态文件 → 删本服务生成的所有 `预览.html` 与 `预览_平台版.html`（含热切换过的其他项目目录）。只在发布成功后收尾，预览期间常驻不停。
4. **常驻**：默认 `--idle 0` 不闲置退出，预览服务一直常驻到发布成功后的 `finish`。
5. **只负责看**：出图走 `fxai-poster` / `figure_lib.py`，发布走 `fxai-weixin-gzh-publisher`；本地预览与发布链路分开，别混。
6. **🔴 资源必须全部加载，缺一个不算交付**：预览页里图 / 音频 / 视频裂一个，就是没做完。`check` 退出码非 0 时不许说「预览好了 / 可以发了」；先把缺的文件补齐或把正文里的引用改对，再重跑 `check` 到 0。预览页顶部红条列出缺的文件名，与 `check` 输出一致。 <!-- std:allow -->
7. **资源类型不限图片**：md 里 `![说明](x.mp4)` 渲染成可播放视频，`![说明](x.mp3)` 渲染成音频条，`![说明](x.png)` 才是图片。扩展名决定控件，别把视频写成图片语法以外的形式。
8. **资源目录按文件名找**：正文写 `image/fig1.png`、只写 `fig1.png` 都行；依次在 `image` / `audio` / `video` / `assets` 及其 `doc/` 子目录里找同名文件，找不到才判缺失。

## 指针

- 原理、图片不显示的根因、端口排障、四种入参细节 → `scripts/load_fxai-local-server_spec.py 01`
- 文章产线用法（开工 ensure、收尾 finish 已写进其铁律）→ `fxai-weixin-gzh-publisher`
