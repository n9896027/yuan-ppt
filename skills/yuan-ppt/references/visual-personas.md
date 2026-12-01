# 4 大结构版式家族、8 套设计人格、节奏曲线与反模板规范（v1.1.0）

## 1. 四大结构版式家族 × 八套设计体系人格（换骨而非仅换色）

一册演示文稿严格锁死一套 `meta.persona`（不混搭），全部 Token 定义在 [assets/themes/personas.json](../assets/themes/personas.json) 并通过 WCAG 对比度实测。每套人格归属四大结构版式家族（`layout_family`），切换人格同步改变画布底纹、页眉尺规、结论条结构与双表面节奏：

| `persona` ID | `layout_family` | 设计锚点 | 基底与结构特征 |
|---|---|---|---|
| `executive-navy` | `boardroom-editorial` | Economist / McKinsey | 暖象牙纸 `#F8F7F3` + 智库深蓝 `#0E1B2E` + 古铜金 `#E0B36A` · 顶部章节进度条 + 三线微条表 |
| `academic-journal` | `boardroom-editorial` | Nature / 顶会答辩 | 象牙白 `#FAF9F6` + 期刊勃艮第 `#881337` · 衬线标题 + 严谨引用台账 |
| `swiss-editorial` | `swiss-grid` | Müller-Brockmann / Vignelli | 画廊冷白 `#F6F5F1` + 克莱因蓝 `#002FA7` · `24px` 点阵底纹 + 反色强调结论块 |
| `constructivist-bold` | `swiss-grid` | Rodchenko 构成主义 | 宣纸白 `#F3EEE4` + 宣言红 `#B91C1C` · 锐利直角 + 高反差模块 |
| `botanical-paper` | `editorial-print` | Kinfolk / 典藏特刊 | 典藏暖纸 `#F5F2EA` + 墨绿 `#14532D` · 双线报头 + 竖向发丝分栏 |
| `monocle-print` | `editorial-print` | Monocle / FT Weekend | 档案暖纸 `#F4EFE4` + 陶土红 `#9A3412` · 衬线标题 + 杂志分栏 |
| `technical-sublime` | `dark-instrument` | Linear / Geist 暗场仪器 | 深墨 `#0B0F14` + 信号青 `#38DFC8` · `64px` 坐标网格 + 巨号等宽遥测数 |
| `keynote-zen` | `dark-instrument` | Presentation Zen | 剧场炭黑 `#101216` + 琥珀金 `#F59E0B` · 极简聚光大屏 |

## 2. 能量节奏曲线（`energy` 机检纪律）

- **`hero`（🔴 炸页）**：封面、分幕页、单一大数字海报、封底。单主视觉占屏 ≥ 50%，强留白。
- **`shift`（🟡 半炸页）**：正反方案对决（`versus`）、关键转折、核心图解（`figure_explainer`）。
- **`steady`（⚪ 克制页）**：图表分析（`chart_insight`）、表格矩阵（`table_matrix`）、证据墙（`evidence_wall`）、流程路径（`process_flow`）。
- **硬规律**：避免连续 ≥ 4 页纯 `steady` 造成听众疲倦；避免相邻两页都是 `hero`（首尾除外）；同一 `role` 不得连续超过 2 页。

## 3. 反 AI 模板禁令（Anti-Slop Banned List）

- 严禁使用默认紫蓝渐变卡片、毛玻璃发光边框、标题下方装饰性细彩线、卡片单侧装饰竖条。
- 严禁在正式汇报的标题、表格或卡片中使用彩色 Emoji（🚀💡🔥📊），一律改用 `assets/icons/icons.json` 内置 `1.5px` 线性矢量图标。
- 严禁将方图强塞进扁长横幅造成主体被裁：所有实拍图与插图遵循 `media.composition.protectedRegion` 归一化保护区契约，当 `cover` 无法完整容纳保护区时自动回退 `contain`，并保证图内无叠字。
- 严禁将 `yuan-ppt` 或内部人格代号泄漏进读者可见页脚（`white_label: true` 时强制白标）。
