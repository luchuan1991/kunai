# 体验层 P0 四项融入 · 交付总结

> 项目：kunai 医学 AI 平台 · webapp
> 交付日期：2026-08-17
> 交付团队：软件开发团队（产品经理许清楚 → 架构师高见远 → 工程师寇豆码 → QA 严过关）

---

## TL;DR

对标黄sir影像组学平台及 10 个医学/中医 AI 科研平台后，把竞品最强的「工程交付体验」短板补进 kunai——本期落地 P0 四项：**一键环境自检+自动更新、数据画像可视化、分析可追溯复现+数据流图、报告导出（HTML→Word 期刊风格）**。全部复用现有资产，不重造算法。

## 交付状态

| 项 | 结果 |
|---|---|
| 竞品调研 | `docs/benchmark-融入方案.md`（9 竞品三组对比 + 11 项可融入清单） |
| 架构设计 | `docs/p0-融入-ARCH.md`（+ 类图/时序图） |
| 单元/集成测试 | **66 passed, 2 skipped**（全绿） |
| 真机验收 | 四功能 + 边界安全全过，**0 源码 bug** |

## 交付内容（P0 四项）

1. **一键环境自检 + 自动更新**：`/api/env/check` + `scripts/env_check.bat`，检测 Python/核心依赖/可选依赖组/GPU/端口/数据目录/运行时兼容/执行开关共 8 项，输出红黄绿体检报告（只检测提示、不自动装依赖）；`scripts/update.bat` = git pull + 依赖比对提示。
2. **数据画像可视化**：上传数据后，在推荐报告页看到缺失值热图、每个数值列的分布直方图（含正态性 P 值/偏度/峰度）、分类列类别平衡图（ECharts 渲染）。
3. **分析可追溯复现 + 数据流图**：每次运行固化 provenance 快照（数据指纹 sha256 + 参数 + 库版本 + 产物 hash，**不存原始患者数据**），前端力导向图展示「输入 → 任务 → 参数 → 产物」，可复现、可追溯。
4. **报告导出（HTML→Word 期刊风格）**：跑完任一分析任务，一键导出 `report.html` + `report.docx`，六段结构（报告信息/方法/结果图/结果表/结论/复现信息），复用 journal_style 期刊主题，可切换 Radiology 等风格。

## 关键决策

1. **融入方向**：kunai 算法纵深已领先竞品，只补工程体验增量，不重造算法。
2. **唯一新增依赖 = python-docx**（Word 报告）；HTML 用纯字符串模板，不引 jinja2。
3. **HTML→Word = 同一 ReportModel 分别渲染**（不做 HTML 解析），更稳、可精确套期刊样式。
4. **合规红线**：provenance/报告只存列名/shape/单向 hash，不落原始患者数据（对齐去标识化约束）。

## 文件清单

**新增（16）**：
- `packages/medreport/`（新核心库：model/assemble/render_html/render_docx）
- `app/env_check.py`、`app/api/env.py`、`scripts/env_check.bat`、`scripts/update.bat`
- `app/profiling.py`、`app/provenance.py`、`app/report_service.py`
- `tests/test_env_check.py`、`test_profiling.py`、`test_provenance.py`、`test_report.py`

**修改（8）**：`pyproject.toml`、`app/config.py`、`app/main.py`、`app/analysis_service.py`、`app/analysis_artifacts.py`、`app/api/advisor.py`、`app/api/workbench.py`、`static/index.html`

## 如何用

```bash
cd E:\kunai\webapp
python run.py          # 或 start.bat 选 [1]
```

访问 **http://localhost:8000**：
- **环境体检**：导航「环境体检」→ 一键检测环境是否就绪。
- **数据画像**：分析工作台上传数据后，推荐报告页自动展示画像图表。
- **可追溯/流图**：跑完任务 → 查看数据流图、下载 provenance。
- **报告导出**：跑完任务 → 点「导出报告」→ 下载 HTML/Word。

## 后续（P1/P2 已规划）

- **P1**：课题项目管理+任务拆解、示例数据+教程、中医医案整理、中药四性五味统计+思维导图。
- **P2**：积木式拖拉拽编排、模型封装导出、中医辨证论治+知识图谱问答。
