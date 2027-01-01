---
name: fxai-huazi
description: 花字——用 HTML/CSS 逐帧渲染动态文字特效，合成透明层贴回视频，替代 libass 烧录。两条线：底部/中部动态字幕（飞入飞出/关键词放大/上浮淡入/逐字弹入/卡拉OK/流光对焦），以及题眼巨字（一句歌词挑一个超大毛笔大字+其余细手写黄字同水平拼句，大字从屏幕随机方向飘入落位、左右分布、CSS 削细）。当用户说「花字 / 综艺花字 / 花字特效 / 动态花字 / 动态叠层 / 动态字幕 / 花式字幕 / 薄荷青色系 / 流光对焦 / 模糊变清晰 / 逐字清晰 / 霓虹光晕 / 流光光带 / 点睛 / 题眼大字 / 题眼巨字 / 毛笔大字字幕 / 超大毛笔字 / 大字加黄字 / 大字飘入 / 逐字飘入 / 关键字放大 / 文字飞入飞出 / 从大到小飞入 / 不用ASS做字幕 / 不用ffmpeg做字幕 / 用HTML做字幕 / 把字幕贴到配乐上 / 把字幕贴到视频上」时使用。上游吃文案+whisper 句级时间轴（复用 fxai-lyric-subtitle 的对齐），本技能只管把字"画得动"。字体走 fxai-font-install + fxai-standard 06 册白名单。
agent_created: true
---

# fxai-huazi · 花字（动态字幕叠层）

把「一句一句的文字 + 每句起止时间」渲染成带动效的透明视频层，贴回原片。逐帧确定性渲染，效果可复现；样式做成模板库，换模板即换风格，突破 ASS/libass 的字体与样式天花板。

## 本技能文件清单（先读这里，再决定读哪册）

| 文件 | 什么时候读 |
|------|-----------|
| `SKILL.md` | 本文件：约束/流水线/铁律 |
| `templates/presets.js` | 模板库：每个动效模板的逐帧状态计算 |
| `templates/themes.js` | 可配色色系注册表（粉紫流光/樱粉/冰蓝/薄荷青/香槟金/奶油暖黄/经典白） |
| `templates/glow_focus.js` | 流光对焦模板的逐字状态与 SVG 流光光带（无星芒星点） |
| `templates/eases.js` | 缓动函数（back.out / elastic / bounce 等） |
| `scripts/render_overlay.js` | 动态字幕逐帧渲染（Node + Chrome，含流光对焦与色系覆盖） |
| `scripts/render_hero.js` | 题眼巨字逐帧渲染（大字+黄字同水平拼句），内置字体自动检查下载、随机方向飘入、CSS 削细、静止帧复用 |
| `scripts/hero_timeline.py` | 歌词时间轴 → 花字 timeline，支持 `--template glow-focus --theme ...` |
| `scripts/composite.py` | 透明帧 → ProRes 4444 → overlay 贴回 |
| `scripts/load_fxai-huazi_spec.py 01` | 加新模板、调参、排错时 |
| `scripts/load_fxai-huazi_spec.py 02` | 做题眼大字布局时 |
| `scripts/load_fxai-huazi_spec.py 03` | 做流光对焦、调色系、接剧情 MV 管线时 |

**确定要做什么后，只读对应那册，其余不读。**

## 前置与铁律（必读）

1. 🔴 **时间轴复用上游**：句级 start/end 来自 `fxai-lyric-subtitle` 的 whisper 对齐结果，本技能不重做对齐。无字级时间戳时关键词放大按句内字符序号标记，不假装字级对齐。
2. 🔴 **逐帧确定性**：每帧状态由模板 `compute(t, line)` 纯函数算出，不依赖 GSAP/浏览器时钟自然演进——否则逐帧渲染对不齐。缓动函数从 `eases.js` 取。
3. 🔴 **透明通道**：渲染用 `omitBackground: true` 出 RGBA；合成用 ProRes 4444（`yuva444p10le`），不用 webm（本机 ffmpeg 无 libvpx-vp9）。
4. 🔴 **音轨零重编码**：贴回用 `-c:a copy`，只重编码画面。
5. 🔴 **字体白名单**：字体族名从 `fxai-font-install` 已装字体或 `fxai-standard` 06 册白名单取；交付记录字体名+协议。
6. 🔴 **运行时不写死盘符**：Chrome 路径优先读全局配置 `chrome_path`，node 依赖走工作区 `_tmp/runtime/node_deps`，产物走工作区 `_tmp/`。

## 流水线

1. **备时间轴**：把上游歌词时间轴转成 timeline.json（每行 `{text,start,end,keywordIndex?,preset?}`；顶层 `width/height/fps/duration/font/font_size/preset`）。
2. **逐帧渲染**：
   ```bash
   NODE_PATH=<工作区>/_tmp/runtime/node_deps/node_modules \
   node scripts/render_overlay.js --timeline timeline.json --frames-dir <dir>/frames --preset fly-scale
   ```
3. **合成贴回**：
   ```bash
   python scripts/composite.py --video in.mp4 --frames-dir <dir>/frames --out out.mp4 \
     --start <裁剪起点> --duration <片段长>
   ```
   加 `--preview` 只出透明 ProRes 层，先看动效再贴。
4. **验收**：抽帧看透明度干净、字幕时刻对齐、无豆腐块、音轨未重编码。

## 模板库

| key | 效果 | 适用场景 |
|---|---|---|
| `fly-scale` | 文字由大缩小飞入、飞出 | 强调句首、情绪推进 |
| `keyword-pop` | 句中关键词放大高亮，其余压暗 | 一句里的重点词 |
| `rise-fade` | 逐行上浮淡入 | 基础款、通用 |
| `stagger-fly` | 逐字由大缩小依次弹入（每字错峰回弹） | 逐字节奏感、强冲击入场 |
| `karaoke` | 逐字依次点亮变金色，带轻弹跳 | 卡拉OK 跟唱、逐字强调 |
| `glow-focus`（流光对焦） | 整句先失焦模糊，再逐字由模糊变清晰；霓虹光晕随清晰同步增强，弧形流光光带掠过；无星芒、无小星星小点装饰；7 套色系可调、支持自定义色值 | 梦幻/氛围向 MV、剧情 MV 歌词、金句渐显 |
| `dianjing`（点睛） | 一句挑一个字做超大毛笔大字，其余细手写黄字同水平拼句；大字从屏幕随机方向飘入落位 | 副歌高潮、金句强调、国风/情绪向 MV |

🔴 **色系（文字 + 光晕 + 流光带整套颜色）统一走公共色系集 `fxai-common/subtitle_style_set.py`**，由它导出 `templates/themes.js`：动效模板与色系解耦，换色只换 `--theme` / `timeline.theme`，`--colors` / `timeline.colors` 覆盖 `core/glow/glow2/trail/sparkle/outline`（`sparkle` 仅兼容保留、不渲染星点），具体见 `scripts/load_fxai-huazi_spec.py 03`。`mint` 薄荷青与 ASS 薄荷青主字色/描边同源；解说类传 `theme: "mint"` 即整套换为薄荷青，动效不变。
🔴 **剧情 MV 管线切换**：`制作.json.huazi` 写 `{"template":"glow-focus","theme":"pink-purple"}` 即走流光对焦；不写仍走原点睛，详见 `scripts/load_fxai-huazi_spec.py 03`。

## 题眼巨字布局（render_hero.js · 点睛模板）

一句完整歌词里挑一个字做成超大白色毛笔字（题眼），其余字用黄色纤细手写体，**同一水平行拼回完整句子**——这是与底部字幕完全不同的布局，走 `scripts/render_hero.js`，不走 render_overlay.js。

- 🔴 **拼句关系**：`before` + `hero` + `after` = 完整一句。题眼在句首则 `before` 空、大字在左黄字整串在右（对标"等+过你关上的门"）；题眼在句中才拆两侧；黄字永远尽量整串在一侧，不劈成两半。
- 🔴 **黄字超 `small_cols` 字自动分两行**（对标"浴+回头街灯已/谁还会等我"），字号用 `small_size`，题眼用 `hero_size`。
- 🔴 **黄字必须纤细手写**：font-weight 400，禁止粗体、禁止描边；用配置 `thin`（SVG feMorphology erode，默认 0.5）削细。字体用 `small_font`（龙藏/志莽/悠哉等已装手写体）。 <!-- std:allow -->
- 🔴 **字体随网页目录走相对路径（已验证结论）**：装进 Windows 的毛笔字体用系统族名引用一律回退黑体，即使注册进注册表也不行。唯一稳法：字体复制到帧目录 `_web/fonts/<别名>.ttf`，HTML 落盘 `_web/render.html`，`@font-face{src:url('fonts/<别名>.ttf')}` 相对路径，`page.goto` 加载。整目录打包即可复现，不写死盘符。render_hero.js 已内置。
- 🔴 **风飘进入**：每字错峰 0.06s，`outCubic` 从 blur9→0、轻微左偏归位，柔和收尾（回弹幅度为零）。
配置见 `scripts/load_fxai-huazi_spec.py 02`。

每行可用 `preset` 字段单独指定模板，不指定则走顶层 `--preset`。加新模板见 `scripts/load_fxai-huazi_spec.py 01`。

## 指针

- 字体获取安装 → `fxai-font-install`；字体协议白名单 → `fxai-standard/scripts/load_std_spec.py 06`
- 句级/字级对齐真相源 → `fxai-lyric-subtitle`
- 模板开发与排错 → `scripts/load_fxai-huazi_spec.py 01`
