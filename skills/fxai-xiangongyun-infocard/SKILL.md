---
name: fxai-xiangongyun-infocard
description: 仙宫云信息贴片（用户级单点工具，全视频产线通用）。给任意一条原始视频叠加仙宫云三拍循环推广信息贴片（仙宫云／镜像广场／全自动镜像），输出标准命名的 成片_<宽>x<高>_仙宫云.mp4（必须 MP4、带 AIGC 隐式标识）。当用户说「贴仙宫云信息标 / 加仙宫云信息贴片 / 仙宫云引导卡 / 叠仙宫云推广标 / 给成片贴仙宫云」或角色替换、舞蹈、MV、短剧、广告、带货等任一任务链需要挂仙宫云信息贴片环节时使用。本技能只做「输入原片 → 贴独立信息贴片 → 出 MP4」，不参与原生出片、不负责封面；封面由各成片产线负责，成片本身不含仙宫云信息贴片。
agent_created: true
---

# 仙宫云信息贴片（fxai-xiangongyun-infocard）

单点公共工具：输入一条**已经有封面的原始成片**，叠上仙宫云三拍循环信息贴片，输出同目录独立 MP4。

- **输入**：任意视频文件路径，或项目目录（按公共命名规范自动找 `成片_<W>x<H>.mp4`，可用 `--source` 指定）
- **输出**：`成片_<宽>x<高>_仙宫云.mp4`（MP4，H.264/AAC，≤1800 kbps，AIGC 隐式标识 `Label=1`；右下角 AI 角标继承原片，**不重复叠第二次**）
- **命名规则**：唯一登记入口 `fxai-standard/scripts/video_chain_naming.py::final_video_xgy`
- **与成片的关系**：成片本身只带封面、不带仙宫云信息贴片；贴片是**独立一层、独立一个产物**，按需在任意任务链末尾挂载本工具

## 本技能文件清单（先读这里，再决定读哪一份）

| 文件 | 什么时候读 |
|---|---|
| `SKILL.md` | 本文件：输入 / 输出 / 口径 / 任务链挂载（唯一入口与硬约束） |
| `scripts/xgy_infocard.py` | 唯一入口实现：出时间轴 → 默认样式出卡 → 叠片 → MP4 合规封装 → 验收；改行为或排障时读 |

只读对应的那一文件，其余一律不读。

```bash
python xgy_infocard.py <视频路径或项目目录> [--kind general|replace] [--start 0]
python xgy_infocard.py <视频路径或项目目录> --verify
```

## 口径（硬约束）

1. 输出固定为 **MP4**（H.264/AAC），与成片封装口径一致。
2. 三拍文案与循环节拍取 `fxai-title-card/templates/xiangongyun-loop.json`（T-02）；`--kind general` → 「凤希AI全自动化创作」，`--kind replace` → 「凤希AI角色替换」。
3. 默认从第一帧 `0.000s` 起贴（`--start 0`）；≤30s 三拍等分一次排完，>30s 走 `make_loop_timeline.py` 多拍循环（7s ON／1.5s OFF、左右交替、3 组起步）。
4. 字体与字号走**仙宫云默认样式**：得意黑 `SmileySans-Oblique.otf` 主标 + `NotoSansSC-VF` 字重实例化副标，`cardkit.TIERS` 标准字号档；样式与字号档固定，锚点按画幅等比适配。
5. **分辨率字号适配**：按视频**高度**判断——高度 < 800（含 768）的横屏小分辨率，整档字号与边距（主标／副标／描边／左右与顶部边距）缩到标准档的 **2/3（减少 1/3）**；高度 ≥ 800 保持标准档不变。阈值统一引用全局常量 `fxai-common/screen_size.py::SHORT_EDGE_SMALL`（800，短边小尺寸线，横屏/竖屏共用），实现见 `xgy_infocard.py::_tier`。
6. **AI 角标继承原片**：原片成片已叠过右下角 AI 角标，贴片封装走 `mark=False`（只保留 AIGC 隐式标识）。
7. 音频与时长与母版一致（误差 ≤0.5s），AIGC 标识回读通过。

## 任务链挂载

- 角色替换链 `fxai-face-edit`：`swap_init.py --sticker` 插入的「仙宫云贴片」节点，其 `scripts/swap_sticker.py` 是薄封装，实际执行本工具。
- 其它产线（舞蹈 / MV / 短剧 / 广告 / 带货）按需在「验收交付」前挂载：`python <本技能>/scripts/xgy_infocard.py <项目目录>`，无需各自实现贴片逻辑。
