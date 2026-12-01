# Yuan-PPT

[English](README.en.md) · [完整技能入口](skills/yuan-ppt/SKILL.md) · [确定性流水线](#确定性流水线) · [验证与评测](#验证与-ppt-skill-bench-v11-自检) · [安全边界](SECURITY.md)

面向 Claude Code、Codex、Cursor 与开放 Agent Skills 生态的**统一语义 IR 双轨演示文稿技能（v1.3.0）**。

以单一无坐标语义源（`deck-ir.json`）同源编译三类专业交付物，彻底终结“HTML 好看但 PowerPoint 改不了”与“PPTX 可编但版式粗糙”的二选一：

- **Track A · 真原生可编辑 `.pptx`**：注入自定义 `theme1.xml`（`a:clrScheme` / `a:fontScheme`）、原生 Office `<c:chart>` 数据图表、原生可编辑概念结构图、三线出版级表格/形状/讲者备注、`protectedRegion` 无损裁切，支持企业既有 `.pptx/.potx` 母版无损填装及存量 `.pptx` 自动只读逆向提取（`ingest_pptx.py`）。
- **Track B · 零依赖离线单文件交互 `.html` + 可选中矢量 `.pdf`**：固定 `1920×1080` 缩放舞台、**5 大结构版式家族 × 10 套 WCAG 实测设计人格**（`boardroom-editorial`、`swiss-grid`、`editorial-print`、`dark-instrument`、`atelier-luxury` 高奢品牌画册）、多图等高策展画廊与四区复合 Bento、14 类矢量图表 + 6 类战略结构图、生成式安全避让底纹引擎、双屏演讲者模式（`P`）、浏览器行内微调（`E`）与 `@slide-comment` 框选批注（`C`），一键导出 `deck-patch.json` 回写 `deck-ir.json` 实现 HTML/PDF/PPTX 双向同步。
- **四阶 Fail-Closed 质检、美学遥测与 `PPT-Skill-Bench v1.2`**：凭据拦截（退出码 `2`）、一次性报全视觉宽度预算与证据总账冲突、保真去 AI 味零漂移、OOXML 可编辑深度探针（`editableFidelity`）、零 npm Pipe-CDP Chromium DOM 溢出/重叠/空洞死框（`dead_boxes`）检测 + LibreOffice PPTX 实渲拼图与双尺盲评校准评分。

## 明确非目标（Non-Goals）

- **不替代逐帧影视剪辑软件**：专注高信息密度商业汇报、投委会材料、产品发布与学术答辩演示。
- **不以静态审计冒充实渲验收**：无 Chromium / LibreOffice 时如实标记 `skipped`，绝不把纯代码检查写成视觉实测通过。
- **不内置任何黑盒闭源包或云端遥测**：全量 **MIT** 纯源码分发，核心技能包体积 `< 600 KB`（`< 30` 个文件）、零静默联网。

## 安装

```bash
# Skills CLI（Claude Code / Codex / Cursor / Antigravity）
npx skills add n9896027/yuan-ppt -g

# 手动克隆安装
git clone https://github.com/n9896027/yuan-ppt.git
cp -R yuan-ppt/skills/yuan-ppt "${CODEX_HOME:-$HOME/.codex}/skills/"
```

依赖：`Python 3.9+`（`python-pptx`、`Pillow`、`lxml`）；可选矢量 PDF 与真渲染视觉巡检需本机 `Node.js 18+`（零 npm 依赖）、Chrome/Chromium 及 LibreOffice（`soffice` + `pdftoppm`）。

## 确定性流水线

```bash
SKILL_DIR="skills/yuan-ppt"

# 1. 初始化或从 Markdown + CSV 生成语义 IR，并输出 3 套风格真实首屏试镜
python3 "$SKILL_DIR/scripts/init_deck.py" init --dir ./my-deck --title "项目汇报" --persona executive-navy
python3 "$SKILL_DIR/scripts/init_deck.py" audition --ir ./my-deck/deck-ir.json --out-dir ./my-deck/audition

# 2. Stage 1 · 强契约校验（凭据 / Schema / 视觉宽度 / 证据总账 / 去 AI 味）
python3 "$SKILL_DIR/scripts/validate_ir.py" --ir ./my-deck/deck-ir.json --out ./my-deck/qa/stage1-ir.json

# 3. 双轨同源编译原生 PPTX + 单文件离线交互 HTML
python3 "$SKILL_DIR/scripts/compile_pptx.py" --ir ./my-deck/deck-ir.json --out ./my-deck/dist/deck.pptx
python3 "$SKILL_DIR/scripts/compile_html.py" --ir ./my-deck/deck-ir.json --out ./my-deck/dist/deck.html

# 4. Stage 2 & 3 · OOXML/WCAG 探针 + 矢量 PDF/DOM 溢出检查 + LibreOffice PPTX 拼图巡检
python3 "$SKILL_DIR/scripts/audit_outputs.py" --ir ./my-deck/deck-ir.json --pptx ./my-deck/dist/deck.pptx --html ./my-deck/dist/deck.html --out ./my-deck/qa/stage2-audit.json
node "$SKILL_DIR/scripts/build_pdf_and_qa.mjs" --html ./my-deck/dist/deck.html --out-dir ./my-deck/qa --pdf-out ./my-deck/dist/deck.pdf
python3 "$SKILL_DIR/scripts/verify_pptx_visual.py" --pptx ./my-deck/dist/deck.pptx --out-dir ./my-deck/qa/pptx-visual --html-pages-dir ./my-deck/qa/html-pages --pdf ./my-deck/dist/deck.pdf --repair-out ./my-deck/qa/repair_packet.json
```

## 验证与 `PPT-Skill-Bench v1.1` 自检

```bash
python3 -W error -m unittest discover -s tests -v
python3 -W error scripts/check_repository.py
python3 -W error skills/yuan-ppt/evals/run_self_test.py
```

遵循 [MIT License](LICENSE) 开源，安全边界见 [SECURITY.md](SECURITY.md)，版本记录见 [CHANGELOG.md](CHANGELOG.md)。
