# 四阶质检闭环、独立盲审与 `PPT-Skill-Bench v1.2` 评测协议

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

## 2. `PPT-Skill-Bench v1.2` 评分规则

- **四道否决/封顶门**：`G0` 合规安全、`G1` 真实可编辑、`G2` 反伪造、`G3` 零致命破版。触发即加注封顶，禁止用总分掩盖主链失效。
- **八维加权**采用 10 分制，D1 叙事可信度占 14%，D2 视觉设计占 24%，D3 原生编辑与格式兼容占 18%，D4 图表占 12%，D5 编辑和批注、D6 模板与导入、D7 视觉检查、D8 工程与合规各占 8%。
- **独立视觉分**由 D2（80%）、D4（12%）和 D1（8%）加权。无外部校准时 D2 最高为 7.2 / 10，检测到半空框时最高为 6.2 / 10。渲染溢出或重叠时最高为 5.0 / 10。
- **报告格式**中总分、视觉分、目标、各维分和榜单分均为一位小数。数值字段供程序读取，`display` 用于展示，例如 `8.5 / 10`。分数范围为 0.0 至 10.0。胜率为 0 至 1 的比例，字号、覆盖率、碰撞数保留测量单位。
- **验收**使用展示舍入前的加权总分，且必须通过全部否决门。静态 CI 的目标为 8.5 / 10，双端本机实渲为 8.2 / 10，外部校准为 8.5 / 10。评分命令与自测在未达标或触发否决门时返回退出码 1。
- **静态 CI** 运行 `python3 skills/yuan-ppt/evals/run_self_test.py --ci`。仅将 D1、D3、D4、D5、D6、D8 的原始加权和除以 0.68。D3 不计矢量 PDF 加分。D2、D7、独立视觉分的数值为 `null`，展示为 `not_run`，静态分不参与完整榜单。报告的 `not_run` 列出未执行的两端渲染。
- **静态否决门**覆盖模板套话、内容漂移、原生编辑、合规及可验证的布局问题。PPTX 检查顶层未旋转的非空文本框，越界或两轴各重叠至少 1 磅即失败。HTML 检查输出文件的 `:root` 配色及 16 套人格，正文、辅助文字与封面文字对比度至少 4.5:1，正文强调色至少 3.0:1。缺少必需证据或触发否决门时静态总分最高为 6.0 / 10。字形裁切、最终 CSS 层叠与真实渲染仍需 Stage 3 验证。

### 证据输入

将前三阶段 JSON 报告分别放在 `evidence-bundle.json` 的 `stage1`、`stage2`、`stage3_html` 与 `stage3_pptx` 字段。静态 CI 使用 `"evaluation_mode": "static-ci"`，两个渲染字段均写入 `{"skipped": true, "status": "not_run"}`。`suite` 记录配色、模板与补丁回写等检查结果。自测命令 `python3 skills/yuan-ppt/evals/run_self_test.py --out-dir ./output/self-test` 会生成使用合成用例的完整示例。

外部评审可填写 `competitive_eval.human_calibrated_d2`，或同时提供 `blind_d2_aesthetics` 与 `pairwise_win_rate`。对比行 `live_competitor_board` 必须包含 `name`、`total` 与 `visual_score`。以下为输入格式示例，使用时需替换为实测值。

```json
{
  "competitive_eval": {"blind_d2_aesthetics": 8.5, "pairwise_win_rate": 0.75},
  "live_competitor_board": [{"name": "示例", "total": 8.2, "visual_score": 8.4}]
}
```
