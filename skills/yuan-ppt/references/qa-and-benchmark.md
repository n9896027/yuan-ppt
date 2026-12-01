# 四阶质检闭环、独立盲审与 `PPT-Skill-Bench v1.1` 评测协议

## 1. 四阶 Fail-Closed 质检流水线

1. **Stage 1（`validate_ir.py`）**：凭据 Fail-Closed（退出码 `2`）+ Schema 结构 + 视觉宽度预算（一次报全全部冲突）+ 证据总账绑定 + 防生图提示词泄漏 + `prose_gate.py` 去 AI 味与零漂移校验。**`P0 == 0` 才允许进入编译**。
2. **Stage 2（`audit_outputs.py`）**：
   - PPTX 探针：校验 ZIP/XML 完整性、关系与内容类型，统计原生可编辑对象数、计算 `editableFidelity`，扫描占位词残留（`Lorem` / `TODO` / `Text 1` / `AI Capital` / `SoundWave`）；
   - HTML 探针：校验 WCAG 实测对比度（正文 ≥ 4.5:1，大字/强调 ≥ 3.0:1）、零裸 hex、唯一 `data-slide-id`、白标合规、能量曲线与 `protectedRegion` 属性完整性。
3. **Stage 3（`build_pdf_and_qa.mjs` + `verify_pptx_visual.py`）**：
   - 零 npm 无头 Chromium Pipe-CDP 渲染 `deck.html`：实测每页元素边界框溢出与重叠、破图数、导出**可选中矢量 PDF**，并输出 `html-contact-sheet.png`；
   - 本机 LibreOffice (`soffice`) + `pdftoppm` 真实渲染 `deck.pptx`：检测疑似空白页，拼出 `pptx-contact-sheet.png`，汇总未通过项写入 `repair_packet.json`。
   - **人工级视觉终审**：必须使用 `read_file` 查看拼图，确认零重叠、零断行裁切后再交付。
4. **Stage 4（可选 Fresh-Eye 独立盲审）**：对高风险董事会/投委会材料，启动不了解生成过程的独立评审代理，仅提供原始简报 + 渲染拼图 + `deck-ir.json` 文本，按下方提示核查逻辑断层与事实漏洞。

### Fresh-Eye 独立盲审提示模板
```text
你是未参与制作过程的独立汇报评审人。仅根据原始需求、最终页面截图与文字内容，逐页检查：
1. 只读每页标题串联起来，逻辑链条是否自洽完整？
2. 是否有无来源支撑的绝对结论、未标“示意”的推演数或前后矛盾的指标？
3. 是否有视觉拥挤、对齐错位、主次不清或模板套话？
列出必须修复的 P0 缺陷与建议优化的 P1 项，不改写原始事实。
```

## 2. `PPT-Skill-Bench v1.0` 评分规则

- **四道否决/封顶门**：`G0` 合规安全、`G1` 真实可编辑、`G2` 反伪造、`G3` 零致命破版。触发即加注封顶，禁止用总分掩盖主链失效。
- **八维加权（总分 100）**：`D1 叙事可信 16%` + `D2 视觉反模板 16%` + `D3 原生可编辑双轨 18%` + `D4 数据图表 12%` + `D5 协同精修 10%` + `D6 模板多源 10%` + `D7 视觉质检自愈 10%` + `D8 工程合规 8%`。
- **证据分级诚实声明**：静态源码审计标 `static-code`，本机实跑产物验算标 `local-runtime`，双盲多人实测标 `blind-paired-eval`，绝不跨级混报。
