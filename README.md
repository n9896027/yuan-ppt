# Yuan-PPT

[English](README.en.md) · [安装](#安装与依赖) · [视觉与双轨架构](#双轨同源架构与双向改稿) · [8 大版式家族](#8-大结构版式家族与-16-套人格) · [命令行流水线](#确定性命令行流水线) · [质检与评测](#四阶-fail-closed-质检与评测) · [安全边界](SECURITY.md) · [完整技能入口](skills/yuan-ppt/SKILL.md)

面向 Claude Code、Codex、Cursor 等开放 Agent Skills 宿主的**统一语义 IR 双轨演示文稿技能（`v1.4.0`）**。

用 AI 做演示文稿常卡在两头难：纯 HTML 页面排版自由、交互顺手，但交付客户或团队后无法在 PowerPoint 里继续改字和改图表；直接写脚本生成 `.pptx` 虽然可编辑，版式往往单调呆板，且缺少真实渲染后的溢出与重叠检查。

`yuan-ppt` 用一份无绝对坐标的语义文件（`deck-ir.json`）作为唯一数据源，同源编译三类产物：**原生可编辑 `.pptx`**、**零外部 CDN 的离线单文件 `.html`** 与**可选中文字的矢量 `.pdf`**。审阅者在浏览器中改字或批注后，导出的补丁文件可直接回写 `deck-ir.json`，再同步重编三端文件。

![Yuan-PPT v1.4.0 单语义源双轨编译实渲对照：左为离线交互 HTML，右为 LibreOffice 实渲原生可编辑 PPTX](docs/images/hero-dual-track.png)

> 上图取自仓库公开合成评测用例 [`b1_commercial_dd.json`](skills/yuan-ppt/evals/cases/b1_commercial_dd.json)（`swiss-editorial`，9 页）：单文件 `deck.html` 体积 `124 KB`（零外链），同源 `deck.pptx` 含 `201` 个原生文本框、原生 `<c:chart>` 与表格、`9/9` 页讲者备注，整页贴图数为 `0`（`editableFidelity = 1.0`）。

## 为什么做单 IR 双轨

选择技术路线时，先看收件人能否修改数据、离线演示和复用母版。

| 路线 | 编辑方式 | 交付前要检查的内容 |
| --- | --- | --- |
| HTML 单轨 | 浏览器或源码编辑 | 断网后字体、图表和交互是否可用 |
| 网页转 PPTX | 映射为 Office 对象 | 复杂布局是否失真或退化成图片 |
| 原生 OOXML | 在 Office 中编辑 | 母版、图表源数据与字体兼容性 |
| 整页图片 | 替换整张图片 | 修改文字或数据是否需要重绘 |
| Yuan-PPT 双轨 | 语义 IR、原生对象与浏览器批注 | 两条轨道的标题、数据和修订是否一致 |

[PPT-Skill-Bench v1.2](skills/yuan-ppt/scripts/bench_score.py) 对叙事、视觉、编辑能力、图表、批注、模板、质检、合规分别赋予 14%、24%、18%、12%、8%、8%、8%、8% 的权重。四项单独检查覆盖合规、原生可编辑性、内容可信度和版面完整性。

- 总分、视觉分、目标、八维得分及榜单统一按一位小数展示，如 **8.5 / 10**。详见[评测协议](skills/yuan-ppt/references/qa-and-benchmark.md)。
- 静态 CI 用六项可测维度的 68% 权重归一化，门槛为 **8.5 / 10**。D2、D7 和独立视觉分标为 `not_run`，静态分不参加完整榜单。
- **视觉与工程分别评分**：`bench_score.py` 单独输出 `visual_taste_score`（纯视觉表现）和 `total_score`（全栈能力），避免靠原生 OOXML 或许可证加分掩盖排版问题。
- **防自评通胀封顶**：未接入外部盲评校准时，`D2`（视觉审美与反模板力，权重 `24%`）默认封顶在 `7.2 / 10`；若无头 Chromium 检测到半空死框（`dead_boxes > 0`），自动压低至 `6.2 / 10`。

## 双轨同源架构与双向改稿

整条流水线按四个步骤推进：先导入多源素材，再经语义 IR 契约校验，接着双轨同源编译，最后执行实渲视觉巡检。浏览器审阅产生的改动通过补丁文件回流到 `deck-ir.json`，避免“手改完 PPTX 之后，下次让 AI 迭代又把人工修改覆盖掉”。

![Yuan-PPT 单语义源双轨编译、双向回写同步与四阶 Fail-Closed 质检架构](docs/images/architecture-pipeline.png)

### Track A · 原生可编辑 `.pptx`

由 [`compile_pptx.py`](skills/yuan-ppt/scripts/compile_pptx.py) 与 [`template_bridge.py`](skills/yuan-ppt/scripts/template_bridge.py) 负责：

- **自定义母版主题注入**：把所选人格的色板与字体直接写入 `theme1.xml`（`a:clrScheme` / `a:fontScheme`），清除 PowerPoint 形状默认灰影（`effectRef idx="0"`）。
- **原生图表、表格与概念图**：常规数据图输出 PowerPoint 原生 `<c:chart>`，瀑布归因与五类概念结构图输出原生可编辑形状、连接线和文本框，整页不拍扁为图片。
- **防裁切与溯源**：插图按 `protectedRegion` 坐标执行无损裁切，并支持校验 `.provenance.json` SHA-256 哈希。
- **复用企业母版与存量 PPTX**：[`template_bridge.py`](skills/yuan-ppt/scripts/template_bridge.py) 解析既有 `.pptx/.potx` 版式占位符后无损填装并清理空白残影；[`ingest_pptx.py`](skills/yuan-ppt/scripts/ingest_pptx.py) 以只读方式逆向拆出存量 `.pptx` 的文案、备注与去重原图，生成初始 `deck-ir.json`。

### Track B · 离线单文件 `.html` + 可选中矢量 `.pdf`

由 [`compile_html.py`](skills/yuan-ppt/scripts/compile_html.py) 与 [`build_pdf_and_qa.mjs`](skills/yuan-ppt/scripts/build_pdf_and_qa.mjs) 负责：

- **单文件离线播放**：固定 `1920×1080` 自适应缩放舞台，零外部字体或脚本 CDN，断网打开即可全屏放映。
- **三个内置交互快捷键**：
  - 按 `P` 打开双屏演讲者视图（当前页、下一页预览、讲者备注与计时器，通过 `BroadcastChannel` 同步翻页）；
  - 按 `E` 直接在浏览器内点击修改标题或要点文字；
  - 按 `C` 在任意页面框选位置留下 `@slide-comment` 批注，一键导出 `deck-patch.json`。
- **补丁原子回写**：执行 [`apply_patch.py`](skills/yuan-ppt/scripts/apply_patch.py) 将 `deck-patch.json` 写回 `deck-ir.json` 并加锁标记，随后重编 `.html`、`.pdf` 与 `.pptx`，三端文案保持一致。
- **零 npm 矢量 PDF**：[`build_pdf_and_qa.mjs`](skills/yuan-ppt/scripts/build_pdf_and_qa.mjs) 直接通过匿名管道（`--remote-debugging-pipe`）调用本机 Chrome/Chromium 导出内嵌字体的 16:9 矢量 PDF，不占用 TCP 端口，退出时自动销毁独立临时配置目录。

## 8 大结构版式家族与 16 套人格

[`personas.json`](skills/yuan-ppt/assets/themes/personas.json) 定义了 8 套彼此独立的版式语法、字体配对、表面材质与页眉规则，共 16 套通过 WCAG AA 对比度校验的设计人格。运行 `init_deck.py list-personas` 可列出完整清单；立项时若风格未定，可运行 `init_deck.py audition` 生成 3 套真实内容首屏供挑选。

![Yuan-PPT 8 大结构版式家族与 16 套 WCAG 人格实渲画廊](docs/images/personas-8-families.png)

| 结构家族 (`layout_family`) | 包含人格 (`persona`) | 版式骨架与材质特征 | 适用场景 |
| :--- | :--- | :--- | :--- |
| **`swiss-grid`** | `swiss-editorial`、`constructivist-bold` | 克莱因蓝 / 构成主义满版色块、48/52 破界分栏、五阶几何半调底波与 `135°` 建筑底尺 | 投委会尽调、战略对决、硬科技发布 |
| **`boardroom-editorial`** | `executive-navy`、`academic-journal` | 暖白纸底、衬线主标题、三线出版表格与债券级 Guilloché 平行水波底边 | 董事会材料、财务评审、顶会与论文答辩 |
| **`editorial-print`** | `monocle-print`、`botanical-paper` | 双线刊印报头、典藏暖纸底色与多倍频有机等高流线 | 供应链复盘、行业深研、消费品策略 |
| **`dark-instrument`** | `technical-sublime`、`keynote-zen` | 防眩光曜石暗底、等宽数字遥测网格与低饱和地平线波阵 | AI 算力战报、基础设施架构评审、大屏 Keynote |
| **`atelier-luxury`** | `champagne-plum`、`silk-noir` | Didone 衬线双语抬头、纯净签名栏（`editorial-clean`，无投决标签）、多图策展与复合 Bento | 品牌营销全案、消费品画册、作品集与新品发布 |
| **`architectural-blueprint`** | `cobalt-blueprint`、`drafting-vellum` | 双尺度制图网格（`40px`/`200px`）、四角裁切定位标、游标刻度与 `30°` 等轴测线框底纹 | 硬件与机器人、芯片半导体、新能源与工业制造 |
| **`zen-washi`** | `celadon-ink`、`cinnabar-scroll` | 暖色宣纸底面、右侧书口线、朱印方章（`editorial-clean`）与宋式水墨叠嶂底纹 | 东方茶饮与康养、文旅策展、ESG 与年度述职 |
| **`startup-neo`** | `stripe-studio`、`amber-pitch` | `12px` 现代圆角面板、胶囊眉标、紧排无衬线标题与渐变微点波阵底纹 | 融资路演 Pitch Deck、SaaS/AI 发布、Demo Day |

## 底纹工艺、数据图表与概念结构图

很多代码生成的演示稿显得“扁平像网页后台”，常见原因有二：纯平色块缺乏材质层次，以及遇到战略模型时只能退化成三栏文字卡片。`yuan-ppt` 在双轨中同时加入了安全避让底纹、14 种纯矢量图表与 5 类原生概念结构图。

![安全避让底纹局部特写、14 种零碰撞数据图表与 5 类双轨原生概念图解](docs/images/diagrams-and-substrate.png)

- **安全区避让底纹**：HTML 端用 Canvas 测算每页标题、KPI 与正文页脚的包围盒，文字背后的波纹按余弦曲线衰减退避，空白底边则饱满起伏；PPTX 端用 Pillow 在内存合成 `144 DPI` 透明 RGBA 图层置于 `z-order 0`，不遮挡上方文字，且保持全部文本框 100% 可编辑。
- **14 种矢量图表（[`chart_engine.py`](skills/yuan-ppt/scripts/chart_engine.py)）**：纯 Python 3 标准库生成，覆盖趋势对比、利润归因与估值矩阵等常见商业图表：

| 图表与图解类别 | 引擎模块 | 支持类型 |
| :--- | :--- | :--- |
| 趋势与占比图表 | [`chart_engine.py`](skills/yuan-ppt/scripts/chart_engine.py) | `combo_bar_line`、`stacked_100_bar`、`marimekko`、`slopegraph`、`small_multiples`、`kpi_strip` |
| 归因、敏感性与估值 | [`chart_engine.py`](skills/yuan-ppt/scripts/chart_engine.py) | `waterfall`、`tornado`、`diverging_bar`、`football_field`、`quadrant_biplot`、`sankey`、`heatmap_matrix`、`odi_opportunity` |
| 5 类双轨原生概念图解 | [`diagram_engine.py`](skills/yuan-ppt/scripts/diagram_engine.py) | `venn_lenses`（三环诊断）、`bottleneck_staves`（木桶短板水位线）、`ascending_staircase`（Stage-Gate 阶梯）、`decision_branch`（评审分叉与配比条）、`storyboard_qa`（分镜与产品问答卡） |

- **21 种语义页面角色（[`curation_layouts.py`](skills/yuan-ppt/scripts/curation_layouts.py)）**：涵盖封面、摘要与 KPI 墙，以及图表页、对比表和路线图；同时提供 `portfolio_wall`（品牌墙）与 `case_moodboard`（4 种多图画廊变体），并支持 `team_roster`、`composite_bento`、`quote_thesis` 与 `concept_diagram`。

## 四阶 Fail-Closed 质检与评测

仓库在生成与交付链路中内置了四道自动化门禁，任何一项未运行都会在 JSON 报告中如实标记 `skipped`，不以静态代码检查冒充实渲验收：

1. **Stage 1 · IR 契约、凭据与去 AI 味门禁（[`validate_ir.py`](skills/yuan-ppt/scripts/validate_ir.py) + [`prose_gate.py`](skills/yuan-ppt/scripts/prose_gate.py)）**：检出疑似密钥、Token 或私钥立即以退出码 `2` 中止且不回显敏感字串；单次运行报全 Schema、视觉宽度预算与图表契约错误，同时核查证据总账（`fact` / `observation` / `inference` / `illustrative`）和生图提示词外泄；提供 `--draft-ir` 比对改写前后数字、量纲与引用标号 `[N]` 及代码标识符是否零漂移；加 `--check-urls` 可执行防 SSRF 的公开链接探活。
2. **Stage 2 · OOXML 可编辑深度与 WCAG 探针（[`audit_outputs.py`](skills/yuan-ppt/scripts/audit_outputs.py)）**：逐个校验 `.pptx` 内部 XML 合法性、自定义主题、原生图表/表格/讲者备注数量与 `editableFidelity`，同时检查 `.html` 的离线零外链、WCAG 对比度、快捷键模块与白标状态。
3. **Stage 3 · 双渲染视觉巡检与自愈包（[`build_pdf_and_qa.mjs`](skills/yuan-ppt/scripts/build_pdf_and_qa.mjs) + [`verify_pptx_visual.py`](skills/yuan-ppt/scripts/verify_pptx_visual.py)）**：无头 Chrome 逐页检查 DOM 溢出、元素重叠、断图与半空死框数；LibreOffice 将 `.pptx` 转为实渲页图并拼接 `pptx-contact-sheet.png` 与 `html-contact-sheet.png`，同时校验 PDF 字体是否可选中，汇总输出 `repair_packet.json`。
4. **Stage 4 · `PPT-Skill-Bench v1.2` 评分（[`bench_score.py`](skills/yuan-ppt/scripts/bench_score.py)）**：读取前三阶段的真实输出报告与仓库体积（技能目录受 [`check_repository.py`](scripts/check_repository.py) 强制限制在 `<= 80` 文件且 `<= 3 MB`），核算四道否决门与八维得分。

## 明确非目标（Non-Goals）

- **不替代逐帧视频剪辑或 3D 动效工具**：聚焦高信息密度的商业尽调与投委会汇报，也适用于品牌全案、产品发布与学术答辩。
- **不以静态审计冒充实渲结果**：本机缺少 Chrome/Chromium 或 LibreOffice 时，对应阶段如实输出 `skipped`，不会伪造视觉通过状态。
- **不内置闭源二进制包或云端遥测**：全部脚本为 MIT 协议源码分发，除用户显式传入 `--check-urls` 外不发起任何网络请求。

## 安装与依赖

### 安装技能

```bash
# Skills CLI（支持 Claude Code / Codex / Cursor / Antigravity 等）
npx skills add n9896027/yuan-ppt -g
```

```text
# Claude Code 插件市场安装
/plugin marketplace add n9896027/yuan-ppt
/plugin install yuan-ppt@yuan-ppt
```

```bash
# 手动克隆安装（Codex / 本地技能目录）
git clone https://github.com/n9896027/yuan-ppt.git
cp -R yuan-ppt/skills/yuan-ppt "${CODEX_HOME:-$HOME/.codex}/skills/"
```

### 运行依赖边界

| 能力阶段 | 跨平台支持 | 所需依赖 |
| :--- | :--- | :--- |
| IR 初始化、Markdown/CSV 与存量 `.pptx` 逆向导入、Stage 1 校验、Track A 原生 `.pptx` 编译、Track B 单文件 `.html` 编译、14 类 SVG 图表、Stage 2 审计 | macOS / Linux / Windows | **Python 3.9+**（`python-pptx`、`Pillow`、`lxml`） |
| Stage 3a 可选中矢量 `.pdf` 与 DOM 溢出/重叠/死框实测 | macOS / Linux / Windows | **Node.js 18+**（零 `npm` 依赖）+ 本机 Chrome / Chromium |
| Stage 3b `.pptx` 真实转图与逐页巡检拼图 | macOS / Linux / Windows | 本机 **LibreOffice**（`soffice`）+ `pdftoppm`（poppler） |

## 确定性命令行流水线

```bash
SKILL_DIR="skills/yuan-ppt"

# 1. 查看全部 8 大家族 16 套人格，新建工作区并生成 3 套风格真实首屏试镜
python3 "$SKILL_DIR/scripts/init_deck.py" list-personas
python3 "$SKILL_DIR/scripts/init_deck.py" init --dir ./my-deck --title "项目汇报" --persona swiss-editorial
python3 "$SKILL_DIR/scripts/init_deck.py" audition --ir ./my-deck/deck-ir.json --out-dir ./my-deck/audition

# 如需重制已有 .pptx（只读提取文本、备注与去重原图，绝不改动原文件）：
python3 "$SKILL_DIR/scripts/ingest_pptx.py" --pptx ./existing.pptx --out-dir ./my-deck --persona champagne-plum

# 2. Stage 1 · 凭据熔断 / Schema / 视觉宽度 / 证据总账 / 去 AI 味校验
python3 "$SKILL_DIR/scripts/validate_ir.py" --ir ./my-deck/deck-ir.json --out ./my-deck/qa/stage1-ir.json

# 3. 双轨同源编译：原生可编辑 .pptx + 单文件离线 .html
python3 "$SKILL_DIR/scripts/compile_pptx.py" --ir ./my-deck/deck-ir.json --out ./my-deck/dist/deck.pptx
python3 "$SKILL_DIR/scripts/compile_html.py" --ir ./my-deck/deck-ir.json --out ./my-deck/dist/deck.html

# 如需套用企业既有 .pptx/.potx 母版（替代上面的 compile_pptx.py）：
python3 "$SKILL_DIR/scripts/template_bridge.py" inspect --template ./corp.pptx --out ./my-deck/template-manifest.json
python3 "$SKILL_DIR/scripts/template_bridge.py" fill --template ./corp.pptx --ir ./my-deck/deck-ir.json --out ./my-deck/dist/deck-branded.pptx

# 4. Stage 2 & 3 · OOXML/WCAG 探针 + 矢量 PDF/DOM 遥测 + LibreOffice PPTX 实渲拼图
python3 "$SKILL_DIR/scripts/audit_outputs.py" \
  --ir ./my-deck/deck-ir.json --pptx ./my-deck/dist/deck.pptx --html ./my-deck/dist/deck.html \
  --out ./my-deck/qa/stage2-audit.json
node "$SKILL_DIR/scripts/build_pdf_and_qa.mjs" \
  --html ./my-deck/dist/deck.html --out-dir ./my-deck/qa --pdf-out ./my-deck/dist/deck.pdf
python3 "$SKILL_DIR/scripts/verify_pptx_visual.py" \
  --pptx ./my-deck/dist/deck.pptx --out-dir ./my-deck/qa/pptx-visual \
  --html-pages-dir ./my-deck/qa/html-pages --pdf ./my-deck/dist/deck.pdf \
  --stage1 ./my-deck/qa/stage1-ir.json --stage2 ./my-deck/qa/stage2-audit.json \
  --stage3-html ./my-deck/qa/stage3-html-qa.json --repair-out ./my-deck/qa/repair_packet.json

# 5. 浏览器改字/批注回写（按 E/C 导出 deck-patch.json 后同步回 IR，再重编双轨）
python3 "$SKILL_DIR/scripts/apply_patch.py" --ir ./my-deck/deck-ir.json --patch ./my-deck/deck-patch.json --out ./my-deck/deck-ir.json
```

## 本地验证与目录结构

安装测试依赖 pytest 后，在仓库根目录运行以下命令，可复现单元测试、仓库安全与链接核查，以及端到端合成评测（覆盖 9 页商业尽调双轨编译、3 风格试镜与 Markdown+CSV 导入，以及补丁回写、企业母版填装与 B6 凭据阻断测试）：

```bash
python3 -W error -m pytest -q
python3 -W error -m unittest discover -s tests -v
python3 -W error scripts/check_repository.py
# 轻量静态检查，跳过浏览器和 LibreOffice 实渲
python3 -W error skills/yuan-ppt/evals/run_self_test.py --ci
# 完整本机评测，需安装两端渲染依赖
python3 -W error skills/yuan-ppt/evals/run_self_test.py
```

```text
yuan-ppt/
├── docs/images/                  # README 实渲配图（全部源自公开 MIT 合成样例）
├── scripts/check_repository.py   # 仓库完整性、版本同步、包体上限、隐私路径与 XSS 门禁
├── tests/                        # 单元测试套件（含 v1.3 语境解耦、图解、逆向提取与回写回归）
└── skills/yuan-ppt/              # 可独立分发的技能包
    ├── SKILL.md                  # 技能主入口与七道硬门
    ├── assets/                   # deck-ir.schema.json、personas.json（16 人格）、icons.json
    ├── references/               # 按需加载规范：叙事真值、视觉人格、OOXML 与评测标准
    ├── scripts/                  # 确定性 Python/Node 编译、审计与评分脚本
    └── evals/                    # B1/B2/B6 合成用例与 run_self_test.py
```

## 开源许可与安全边界

- 基于 [MIT License](LICENSE) 开源；安全策略、凭据拦截机制与漏洞私密反馈路径见 [SECURITY.md](SECURITY.md)。
- 完整版本演进记录见 [CHANGELOG.md](CHANGELOG.md)。
