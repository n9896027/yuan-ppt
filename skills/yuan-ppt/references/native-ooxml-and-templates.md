# 原生 OOXML 编译与企业 `.pptx / .potx` 模板保真规范

## 1. 为什么坚持“统一 IR 分别原生编译”而非 HTML 截图转 PPTX

HTML DOM 截图转 PPTX 在复杂图表与渐变处会被迫拍平为位图，导致 PowerPoint 中无法双击改图表原数、字体强制回退引发布局漂移、且缺少母版色板继承。`yuan-ppt` 的 Track A（`compile_pptx.py`）直接从 `deck-ir.json` 生成原生 OOXML 对象：
- **自定义主题色板注入（`ppt/theme/theme1.xml`）**：将所选 `persona` 的色系写入 `a:clrScheme`（`dk1` / `lt1` / `dk2` / `lt2` / `accent1..accent6`）与 `a:fontScheme`，在 PowerPoint 中可一键换肤。
- **原生 Office `<c:chart>` 数据图表**：对柱状图、条形图、折线图、100% 堆叠条、双序列对比图与散点图，直接通过 `CategoryChartData` / `XyChartData` 写入原生图表 XML + 內嵌工作表，收件人可直接在 PowerPoint 中编辑原始数值。
- **高级投研图表无损矢量降级**：对 PowerPoint 无原生对应类型的图表（瀑布归因、Mekko 不等宽矩阵、桑基流向、对应分析双标图、哑铃 ODI、热力敏感矩阵），由 `chart_engine.py` 生成零碰撞纯矢量图表并按高分清晰度（配合可编辑标题/底注文本框）嵌入，或用原生形状/表格直绘。
- **原生表格、可编辑文本框与讲者备注**：所有正文、KPI 指标卡、对比列、流程步骤均为独立原生形状或表格，讲稿写入 `notesSlide`，零整页截图拍平。
- **Office 安全字体映射**：PPTX 侧默认选用跨平台安全等宽/无衬线/衬线字体（Arial / Calibri / Cambria / Bookman Old Style）搭配中文系统回退（PingFang SC / Microsoft YaHei），避免 LibreOffice 视觉 QA 与用户本机 PowerPoint 产生行宽错位。

## 2. 企业 `.pptx / .potx` 模板无损承接（`template_bridge.py`）

当用户提供公司/学校指定模板时，严禁从空白画布重画：
1. **先审查模板**：`python3 scripts/template_bridge.py inspect --template corp.pptx --out template-manifest.json`，提取母版、全部版式名称、占位符 `idx/type/bbox`、主题色与示例页文本。
2. **保留原母版与样式填装**：`template_bridge.py fill` 直接基于原 `.pptx`（另存新文件，绝不覆盖源文件）按内容角色匹配最适配的 `slideLayout` 与占位符，保留公司页眉、Logo、字体与配色；若模板示例页含 4 个槽位而真实内容只有 3 项，自动移除多余占位框防止空槽残留。
3. **基线回归校验**：执行 `audit_outputs.py --pptx out.pptx --original corp.pptx`，过滤模板自身历史包体告警，确保新增页面 0 结构错误、0 占位符残留。
