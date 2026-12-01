# 8 大结构版式家族、16 套设计人格、节奏曲线与反模板规范（v1.4.0）

## 1. 八大结构版式家族 × 十六套设计体系人格（换骨而非仅换色）

一册演示文稿严格锁死一套 `meta.persona`（不混搭），全部 Token 定义在 [assets/themes/personas.json](../assets/themes/personas.json) 并通过 WCAG AA 对比度实测。每套人格归属八大结构版式家族（`layout_family`），切换人格同步改变画布网格、页眉尺规、底部安全避让底纹、结论条结构与双表面节奏。可用 `python3 scripts/init_deck.py list-personas` 查看完整目录：

| `layout_family` | `persona` ID | 明暗 | 设计锚点与结构/底纹特征 | 典型适用场景 |
| :--- | :--- | :---: | :--- | :--- |
| **`swiss-grid`** | `swiss-editorial` | 浅 | Müller-Brockmann / IKB 克莱因蓝 `#002FA7` · 48/52 破界分栏 · 五阶几何半调底波 + `135°` 底尺 | 投委会尽调、战略对决、硬科技发布 |
| **`swiss-grid`** | `constructivist-bold` | 浅 | Rodchenko 构成主义 · 暖纸 `#F3EEE4` + 宣言红 `#B91C1C` · 锐利直角 + 高反差模块 | 战略宣言、组织变革、强反常识演讲 |
| **`boardroom-editorial`** | `executive-navy` | 浅 | Economist / McKinsey · 暖象牙 `#F8F7F3` + 智库深蓝 `#183B7A` · 顶部进度条 + Guilloché 水波 | 董事会材料、商业尽调、财务评审 |
| **`boardroom-editorial`** | `academic-journal` | 浅 | Nature / 顶会答辩 · 象牙白 `#FAF9F6` + 勃艮第 `#881337` · 衬线标题 + 严谨引用台账 | 顶会演讲、论文答辩、科研与政策简报 |
| **`editorial-print`** | `botanical-paper` | 浅 | Kinfolk / 典藏特刊 · 典藏暖纸 `#F5F2EA` + 墨绿 `#14532D` · 双线报头 + 有机等高流线 | 消费品策略、行业深研、可持续发展 |
| **`editorial-print`** | `monocle-print` | 浅 | Monocle / FT Weekend · 档案暖纸 `#F4EFE4` + 陶土红 `#9A3412` · 衬线标题 + 杂志分栏 | 供应链与出海、硬件故事、全球化洞察 |
| **`dark-instrument`** | `technical-sublime` | 暗 | Linear / Geist · 防眩光曜石 `#0B0F14` + 信号青 `#38DFC8` · `64px` 坐标网格 + 等宽遥测数 | AI 算力战报、系统架构评审、开发者大会 |
| **`dark-instrument`** | `keynote-zen` | 暗 | Presentation Zen · 剧场炭黑 `#101216` + 琥珀金 `#F59E0B` · 极简聚光大屏 | 线下大屏 Keynote、创始人演讲、发布会 |
| **`atelier-luxury`** | `champagne-plum` | 浅 | 高奢画册 · 暖白 `#FAF8F6` + 烟紫 `#6B4256` · Didone 双语抬头 + `editorial-clean` 零投决标签 + 珠光丝纹 | 品牌营销全案、美妆消费品、设计作品集 |
| **`atelier-luxury`** | `silk-noir` | 暗 | 高定夜场 · 暗墨 `#121013` + 曜金 `#E2BA87` · Didone 衬线 + 低眩光高定剧场 | 高端新品发布、珠宝腕表、创始人年度愿景 |
| **`architectural-blueprint`** | `cobalt-blueprint` | 暗 | 航天与工业蓝图 · 钴蓝 `#0B2242` + 冰青 `#7DD3FC` · 双尺度制图网格 + 四角裁切十字标 + 游标刻度与等轴测底纹 | 硬件与机器人、芯片半导体、新能源工程 |
| **`architectural-blueprint`** | `drafting-vellum` | 浅 | Dieter Rams / Braun · 硫酸纸 `#F2F5F8` + 制图蓝 `#1D4ED8` · 四角定位标 + 工程规格块 + 游标等轴测底纹 | 工业设计评审、BOM 拆解、建筑与城建规划 |
| **`zen-washi`** | `celadon-ink` | 浅 | 宋瓷天青与宣纸 · 宣纸白 `#F6F4EE` + 天青 `#1E5649` + 朱印 `#A63429` · 右侧书口线 + 印章角标 + 水墨叠嶂底纹 | 茶饮与东方康养、文化策展、ESG、年终述职 |
| **`zen-washi`** | `cinnabar-scroll` | 浅 | 博物古籍雅集 · 暖卷 `#F5EFE6` + 朱砂 `#9E2A2B` + 青铜 `#8A6326` · 书口线 + 宋体留白 + 水墨叠嶂底纹 | 国风非遗品牌、博物与建筑人文、高端礼赠 |
| **`startup-neo`** | `stripe-studio` | 浅 | 现代产品路演 · 晴空白 `#F9FAFC` + 靛蓝 `#3730A3` · `12px` 圆角 + 胶囊眉标 + 渐变微点波阵底纹 | 融资 Pitch Deck、SaaS/AI 产品发布、增长复盘 |
| **`startup-neo`** | `amber-pitch` | 暗 | 创投暖炭舞台 · 暖炭 `#141210` + 琥珀 `#F59E0B` · `12px` 圆角 + 胶囊标签 + 渐变微点波阵底纹 | Demo Day、AI 大屏路演、年度发布会 |

## 2. 能量节奏曲线（`energy` 机检纪律）

- **`hero`**：封面、分幕页、单一大数字海报、封底。单主视觉占屏 ≥ 50%，强留白。
- **`shift`**：正反方案对决（`versus`）、关键转折、核心图解（`figure_explainer` / `concept_diagram`）。
- **`steady`**：图表分析（`chart_insight`）、表格矩阵（`table_matrix`）、证据墙（`evidence_wall`）、流程路径（`process_flow`）。
- **硬规律**：避免连续 ≥ 4 页纯 `steady` 造成听众疲倦；避免相邻两页都是 `hero`（首尾除外）；同一 `role` 不得连续超过 2 页。

## 3. 反 AI 模板禁令（Anti-Slop Banned List）

- 严禁使用默认紫蓝渐变卡片、毛玻璃发光边框、标题下方装饰性细彩线、卡片单侧装饰竖条。
- 严禁在正式汇报的标题、表格或卡片中使用彩色 Emoji，一律改用 `assets/icons/icons.json` 内置 `1.5px` 线性矢量图标。
- 严禁将方图强塞进扁长横幅造成主体被裁：所有实拍图与插图遵循 `media.composition.protectedRegion` 归一化保护区契约，当 `cover` 无法完整容纳保护区时自动回退 `contain`，并保证图内无叠字。
- 严禁将 `yuan-ppt` 或内部人格代号泄漏进读者可见页脚（`white_label: true` 时强制白标）。
