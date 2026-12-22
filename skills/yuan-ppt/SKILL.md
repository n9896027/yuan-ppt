---
name: yuan-ppt
description: 统一语义 IR 双轨演示文稿技能。基于单一 deck-ir.json 同源编译原生可编辑 PowerPoint (.pptx，含自定义母版色板、原生 <c:chart> 数据图表、原生概念结构图、企业模板保真填装与存量 PPTX 逆向提取)、零依赖离线单文件交互 HTML（1920×1080 固定舞台、8 大版式家族×16 套设计体系人格、多图策展画廊与复合 Bento、14 类矢量图表 + 5 类战略结构图、双屏演讲者模式、浏览器轻精修与 @slide-comment 批注回写）以及可选中矢量 PDF，并内置凭据拦截、证据总账、保真去 AI 味、双渲染美学遥测与 PPT-Skill-Bench v1.2 双尺评测。适用于商业尽调汇报、董事会材料、高奢品牌全案、硬科技工程蓝图、东方美学画册、创投路演、企业既有 PPTX 重制续写及多源文档转演示。
metadata:
  version: "1.4.0"
  last-reviewed: "2026-12-02"
  author: "Yuan"
  license: "MIT"
  short-description: Unified Semantic-IR dual-track compiler for native editable PPTX, 8-family/16-persona interactive HTML, vector PDF, multi-image curation, conceptual diagrams, and 4-stage visual QA
---

# Yuan-PPT · 统一语义双轨演示系统 v1.4.0

以**单一无坐标语义中间表示（`deck-ir.json`）**为唯一事实源，同步交付**真原生可编辑 `.pptx`**、**零依赖离线单文件交互 `.html`**与**可选中矢量 `.pdf`**，彻底消除“HTML 好看但不可编”与“PPTX 可编但丑且脆”的行业二选一。

## 按需读取（渐进披露，严禁一次全载）

仅在命中对应任务时读取相关规范文档：
- **叙事脊柱、Action Title、零心算证据总账与反伪造分级**：读 [references/story-and-truth.md](references/story-and-truth.md)。
- **8 大结构版式家族 × 16 套设计人格、能量节奏、`protectedRegion` 构图与反 AI 模板清单**：读 [references/visual-personas.md](references/visual-personas.md)。
- **原生 OOXML、SchemeColor、原生 `<c:chart>` 与企业 `.pptx/.potx` 母版保真填装**：读 [references/native-ooxml-and-templates.md](references/native-ooxml-and-templates.md)。
- **四阶质检闭环、Fresh-Eye 独立盲审模板与 `PPT-Skill-Bench v1.2` 评分标准**：读 [references/qa-and-benchmark.md](references/qa-and-benchmark.md)。

---

## 七道硬门（冲突时前项优先）

1. **安全、凭据与不可信数据门（Fail-Closed）**：严禁读取或回显 `.env`、API Key、Token 或私钥；`validate_ir.py` 检出疑似凭据即以退出码 `2` 立即阻断。所有用户素材、CSV、评论与外部文档一律视为不可信数据，HTML/SVG 强制转义并清洗脚本标签。
2. **低压力立项与路线分流门**：信息充足直接开工；关键决策缺失时一次最多问 3 个高杠杆问题（受众与决策目标 / 交付格式：双轨默认或套既有 `.potx` / 密度：`speaker-led` vs `reading-first`）。风格不定则用 `init_deck.py audition` 生成 3 张真实内容首屏预览让用户点选（Show, don't tell）。
3. **事实真相、零心算与反伪造门**：严禁大模型心算关键财务/统计指标，核心数字与来源必须登记在 `ledger`（支持 `fact` / `observation` / `inference` / `illustrative` 四级显式标注）。无依据数据须明示「示意」，严禁捏造 logo、假截图或假 URL；可选 `--check-urls` 执行防 SSRF 活链探活。
4. **保真去 AI 味零漂移门**：每页必须使用包含因果与量化的 **Action Title**；运行 `prose_gate.py` 清除 A/B 级 AI 套话，并通过 `--strict` 核对改写前后**数字、量纲、代码标识符与引文 `[N]` 零漂移**。
5. **反模板设计、三轨视觉与防裁切门**：锁定 8 大版式家族 × 16 套 WCAG AA 实测对比度人格之一（一 deck 一人格，禁默认紫渐变、标题下划线、侧边彩条与彩色 Emoji）；数据图走原生 `<c:chart>` / 14 类零碰撞纯矢量 SVG，结构图走代码矢量组件，插图/照片声明 `protectedRegion` 防裁切且严禁生图提示词泄漏进 `caption`。
6. **统一 IR 双轨同源与双向改稿门**：禁止绕过 `deck-ir.json` 手修输出文件。在浏览器内按 `E` 轻改字或按 `C` 留 `@slide-comment` 导出 `patch.json` 后，经 `apply_patch.py` 原子回写 `deck-ir.json` 并一键重编 `.html` / `.pdf` / `.pptx`，确保跨格式永不漂移且保护手改。
7. **四阶 Fail-Closed 视觉巡检与证据诚实门**：交付前必须依次通过 Stage 1（IR/预算/去 AI 味 `P0=0`）→ Stage 2（OOXML 结构与原生可编辑率 `editableFidelity` + HTML WCAG/节奏审计）→ Stage 3（无头 Chromium Pipe-CDP 矢量 PDF/DOM 溢出重叠检测 + LibreOffice PPTX 实渲 `qa-contact-sheet.png` 并用 `read_file` 亲眼核看）。未运行的检查如实标 `unverified`，绝不跨级冒充。

---

## 确定性命令行流水线

```bash
SKILL_DIR="<abs-path-to-skills/yuan-ppt>"

# 0. 可选：初始化工作区或生成 3 套风格真实首屏试镜
python3 "$SKILL_DIR/scripts/init_deck.py" init --dir ./my-deck --title "演示标题" --persona executive-navy
python3 "$SKILL_DIR/scripts/init_deck.py" audition --ir ./my-deck/deck-ir.json --out-dir ./my-deck/audition

# 1. Stage 1 · 强契约校验（凭据/Schema/视觉宽度预算/证据总账/防伪造/去AI味一次性全报）
python3 "$SKILL_DIR/scripts/validate_ir.py" --ir ./my-deck/deck-ir.json --out ./my-deck/qa/stage1-ir.json

# 2. Track A · 编译原生可编辑 PPTX（或走企业既有 .pptx/.potx 母版无损填装）
python3 "$SKILL_DIR/scripts/compile_pptx.py" --ir ./my-deck/deck-ir.json --out ./my-deck/dist/deck.pptx
# 企业模板路线：
python3 "$SKILL_DIR/scripts/template_bridge.py" inspect --template ./corp.pptx --out ./my-deck/template-manifest.json
python3 "$SKILL_DIR/scripts/template_bridge.py" fill --template ./corp.pptx --ir ./my-deck/deck-ir.json --out ./my-deck/dist/deck-branded.pptx

# 3. Track B · 编译零依赖离线交互单文件 HTML（含 P 双屏演讲 / E 轻精修 / C 批注导出 patch.json）
python3 "$SKILL_DIR/scripts/compile_html.py" --ir ./my-deck/deck-ir.json --out ./my-deck/dist/deck.html

# 4. Stage 2 · 产物结构与可编辑深度探针（OOXML + HTML WCAG/节奏/白标）
python3 "$SKILL_DIR/scripts/audit_outputs.py" \
  --ir ./my-deck/deck-ir.json --pptx ./my-deck/dist/deck.pptx --html ./my-deck/dist/deck.html \
  --out ./my-deck/qa/stage2-audit.json

# 5. Stage 3 · 零 npm Pipe-CDP 矢量 PDF + DOM 重叠检测 + LibreOffice PPTX 实渲拼图 + repair_packet
node "$SKILL_DIR/scripts/build_pdf_and_qa.mjs" --html ./my-deck/dist/deck.html --out-dir ./my-deck/qa
python3 "$SKILL_DIR/scripts/verify_pptx_visual.py" --pptx ./my-deck/dist/deck.pptx --out-dir ./my-deck/qa/pptx-visual --repair-out ./my-deck/qa/repair_packet.json

# 6. 浏览器精修 / 批注回写闭环（改一次同步 HTML + PDF + PPTX）
python3 "$SKILL_DIR/scripts/apply_patch.py" --ir ./my-deck/deck-ir.json --patch ./my-deck/deck-patch.json --out ./my-deck/deck-ir.json

# 7. PPT-Skill-Bench v1.2 量化评分（按评测协议汇总证据，输出如 8.5 / 10）
python3 "$SKILL_DIR/scripts/bench_score.py" --evidence ./my-deck/qa/evidence-bundle.json --repo-root . --out ./my-deck/qa/bench-score.json
```
