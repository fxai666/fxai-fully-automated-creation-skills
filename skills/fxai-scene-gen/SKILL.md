---
name: fxai-scene-gen
description: 生成场景图（可选把角色主体直接放进场景）。跨项目通用的「场景图」技能——抽象出两种模式：无主角场景图（role=None，不注入角色参考图，主角由多参考阶段注入；群演 / NPC / 其他非主角角色/路人/生活气息人物允许）与含主角场景（role="woman"/"man" 或自定义参考图，把主角画进场景，供 single/multi MV、短剧用）。不依赖 fxai-mv-pipeline，依赖共享客户端 fxai-workflow/comfy_client.py 与 fxai-workflow/img-qwen21-process.json。
---

# fxai-scene-gen —— 场景图生成

## 本技能文件清单（先读这里，再决定读哪几册）

| 文件 | 什么时候读 |
|------|-----------|
| `SKILL.md` | 本文件：服务端模式铁律/开工前读经验库/何时调用/调用方式/参数/无主角场景铁律/等任务 |
| `scene_gen.py` | generate_scene() 实现；按 SKILL.md 调，改行为才读 |

**确定要做什么后只读对应那一两册，其余按需取用。**


独立的「场景图」技能，不依赖 fxai-mv-pipeline，任何项目都能直接调。底层复用公共目录 `fxai-workflow/` 的共享 ComfyUI 客户端 `comfy_client.py` 与工作流 `img-qwen21-process.json`。

## 🚨 开工前置（先读，再动手）

🔴 **第一步：读 `fxai-workflow/SKILL.md` 的「🚨 ComfyUI 服务端模式铁律」**——铁律在被依赖件的 SKILL.md 里，不在 `comfy_client.py`（只取函数必漏）。要点：ComfyUI 由「凤希本地AI控制台」／启动器启停，本技能只按地址发 HTTP；本机 8188 探不通 → 走云或提示人启动。

- 🔴 资源有无只认服务端接口：本机磁盘扫到的「有/无」不代表服务端。确认方式：① 直接提交工作流，被服务端 `queued` 即证明已读到参考图；② 或 `GET /fxai/down/file?url=<category/subdir|file>` 探测。

## 开工前：先读「素材」领域的经验库

出图之前先读一遍 `{data_dir}/经验库_素材.md`（由 `fxai-content-review` 导出）；文件不存在说明还没复过盘，直接开工。

- 每条都带「第几次出现」和「下次该怎么改」，把「下次」带进本轮的提示词与构图。
- 标「顽疾」「已确认」的优先遵守；标「待观察」的按判断取舍。
- 目录解析：环境变量 `FXAI_DATA_DIR` > `fxai_global.json.data_dir` > `工作目录/_fxai_data`。

## 何时调用本技能
- **MV 多参考模式（无主角场景图）**：场景图只排除本项目主角 / 需绑定角色参考图的角色；群演 / NPC / 其他非主角角色、路人 / 其他角色 / 生活气息元素允许，主角靠 char_rel 在 MV 生成阶段注入 → `role=None`。
- **single/multi MV、短剧（含主角场景）**：主角直接画进场景 → `role="woman"/"man"` 或自定义参考图。
- 任何项目需要「按提示词出一张场景 / 空镜 / 无主角场景 / 含主角场景图」时。

## 调用方式（其它技能导入）
```python
import sys, os
sys.path.insert(0, os.path.join(SKILL_DIR, "..", "fxai-scene-gen"))
from scene_gen import gen_scene_image

# 无主角场景图（MV 多参考用：可含路人/顾客等生活气息）
p, rel = gen_scene_image("雪夜长街，路灯与湿石板路，行人与摊贩往来，生活气息浓", role=None,
 w=1920, h=1080, tag="scene1", subdir="mv_scene", num=0)

# 含主角场景（single/multi MV、短剧用）
p, rel = gen_scene_image("现代开放式办公室，明亮忙碌，女子立于窗前", role="woman",
 w=1280, h=768, tag="office", subdir="场景图")
```

## 参数说明
- `prompt`：场景 / 环境描述（场景、氛围、光线、构图；无主角场景可写不抢戏的群演 / NPC / 其他非主角角色与生活气息；含主角时再写主角在做什么与穿搭）。**不追加任何后缀**。
- `role`：
 - `None` → 无主角场景图（不注入角色参考图；主角由多参考阶段注入，群演 / NPC / 其他非主角角色允许）—— **MV 多参考铁律**；
 - `"woman"`/`"man"` → 用自有角色参考图 000/001 把主角画进场景；
 - 自定义相对路径字符串 → **原样作为参考图传入**：可以是角色三视图、四视图的相对路径，或单张五官参考图（如 `avatar/000_facial.png`、`charview/角色A.png`）。场景生成阶段据此把主角画进场景。
- `w`, `h`：**独立标准画幅**——竖屏 1080×1920、横屏 1920×1080（9:16 / 16:9）。
  🔴 场景图与成片尺寸彻底解耦（2026-12-12 定）：成片是 1280×768 还是 768×432 都不参与场景图，
  一律按项目横竖屏取标准画幅；**不得用成片比例出图**（如 1302×678 → 实测 1296×672），
  否则人物与地面关系错位、站立悬空。MV 链由 `mv_config.normalize_scene_size()` 强制归一。
- `subdir`：ComfyUI 端保存子目录（MV 用 `mv_scene`，短剧可自定义）。
- `num`：固定文件序号（配合节点「启用文件名覆盖=True」实现同名覆盖）。
- `timeout`：等待秒数，默认 **3600**（同一台 ComfyUI 还有别人的任务在跑时排队可能十几分钟，600s 会误判超时）。
- `force`：默认复用本地已有同名图（不重画）；`force=True` 才重新生成。
- 返回 `(本地png路径, ComfyUI相对路径)`。

## ⚠️ 无主角场景铁律（通用；MV 多参考默认）
场景图 `img` 写环境与按剧情需要的群演 / NPC / 其他角色 / 路人 / 生活气息元素（顾客、宾客、游客等），不写本项目主角 / 需绑定角色参考图的角色；「一位女子立于…/穿…」之类主角描述写在分镜的 `act`（视频提示词消费）。否则主角提前画进场景图，与角色参考图重复 / 冲突，出现双人或错位。非主角人物按剧情需要入画，不承载主角身份。

## 🔴 出图后必须产出「场景规格说明」

每生成一张场景图，配一份 JSON 规格：`<系列根>/assets/场景规格/<server_index>.json`。登记图上实际存在的物件、画面绝对方位、景深、朝向、图上状态；`provenance.verified_at` 非空才算数（看过成图）。字段口径、核对方法、命令与门禁校验见 `references/01-场景规格说明.md`。

- 脚本实现在 `fxai-short-drama/scene_spec.py`（通用能力，本技能与其它产线共用同一份）。
- 🔴 **MV 链已自动验收**：`fxai-mv-pipeline/scene_audit.py` 在生图前后各跑一次——设计期查比例/视角冲突/落脚面/时段跳变，生成后查逐图比例/规格齐全/衔接耦合；语义项（透视、落脚、中央留白、是否混入主角 / 需绑定角色参考图的角色、承接）看图后写入规格 `image_audit`，渲染前 `require_verified=True` 硬门禁。

### 🔴 每件物件必须带归一化坐标 `bbox`

`bbox: [x0,y0,x1,y1]` 归一化 0~1；有承托面的再给 `anchor`。硬校验：`bbox` 顺序与范围合法、`anchor` 落在自身 `bbox` 内、`zone` 与 `bbox` 横向三等分自洽。横跨多区的物件按 `zone_covered` 判。坐标不进提示词。

## 等任务

生图走共享客户端的 `submit_workflow`，内部等 `fxai:task_saved`（＝**已保存**）才返回，返回即已过终态门。

| 阶段 | 规则 |
|---|---|
| 等待期·**正常** | ✅ 只查健康（服务器/进程还活着吗）<br>❌ 不做数据交互：不查 `/history`、不拉文件列表、不取结果、不下载、不反复 curl `/queue` |
| 等待期·**报错** | ✅ **这时才做数据交互**：取错误详情与日志，分析原因并解决。异常里带 `prompt_id`，用 `comfy_watch.py status <pid>` 查详情 |
| **终态门** | 日志出现 `✅ 合并成功，已保存：<url>` 之后，才做后续：取产物 → 归档 → 交付 |

- 要在对话里只在完成时播报一句 → `comfy_watch.py next <pid>`（只出终态，不刷过程）。
- 要全程看进度 → 双击 `fxai-comfyui-watcher/progress.html`（直连 WS，绕过对话，不耗 token）。

## 依赖
- `fxai-workflow/comfy_client.py`（共享客户端）
- `fxai-workflow/img-qwen21-process.json`（工作流，去前缀 + 模型 token 命名，内部 `fxai_` 占位符不变）
- ComfyUI 常驻在线（`comfy_url`，默认 `http://127.0.0.1:8188`）
