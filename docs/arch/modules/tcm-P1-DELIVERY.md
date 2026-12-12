# 中医 P1 · 交付总结

> 项目：kunai 医学 AI 平台 · webapp
> 交付日期：2026-08-17
> 交付团队：软件开发团队（产品经理许清楚 → 架构师高见远 → 工程师寇豆码 → QA 严过关）

---

## TL;DR

对标「中医传承辅助平台」这套行业事实标准，落地 kunai 中医 P1：**新增 `medtcm` 包 + 中药统计（频次/四气五味归经/功效/关联规则/聚类）+ 思维导图 + 医案批量整理**。复用 medkg/medstat 现有资产，Apriori 接 mlxtend、聚类接 scipy，不重造算法。

## 交付状态

| 项 | 结果 |
|---|---|
| 方案 / 架构 | `docs/tcm-P1P2-方案.md`、`docs/tcm-P1-ARCH.md` |
| 单元/集成测试 | **114 passed, 2 skipped**（全绿） |
| 真机验收 | 5 个 tcm 任务 + 思维导图 + 医案抽取脱敏全过，**0 遗留源码 bug** |

## 交付内容

1. **中药属性库 + 中药名标准化**：`medtcm` 包内置 HERB 属性库（下载脚本 + 小样本兜底），四气/五味/归经枚举化；中药名标准化（正异名统一「首乌→何首乌」+ 炮制拆分「蜜炙甘草→甘草+蜜炙」+ 去产地「川厚朴→厚朴」）。
2. **中药统计（对标中医传承辅助平台）**：工作台新增「中医统计」track，5 个任务——频次、四气·五味·归经（雷达图/饼图/柱状图，多值正确展开）、功效分类、Apriori 关联规则（支持度/置信度 + 药对网络图）、药对聚类（树状图）。
3. **思维导图**：证-方-药关联网络（63 节点/84 边，力导向可拖拽）、功效分类树（18 大类）、中药属性卡（点单味药看四气五味归经功效）。
4. **医案批量整理**：上传医案文本/Excel/JSON → 去标识化（姓名/身份证/电话/住址脱敏）→ medkg NER 抽取 schema 字段 → 中药名标准化 → 批量导出 Excel。

## 关键决策

1. 对标「中医传承辅助平台」标准做法（统计项/参数/图表形式对齐）。
2. **HERB 完整 7263 味联网下载未成功，内置 ~85 味兜底属性表保证验收可跑通**，`download_herb()` 脚本就绪供后续联网补全。
3. 新增依赖仅 `mlxtend`（Apriori）；聚类用 scipy（已有）。
4. 纯规则、无 LLM；HERB 缓存 `~/.kunai/tcm/` 不进 git + 许可日志。
5. 医案走混合路线（框架 + 示例 20 条 + 古籍兜底 + 用户导入），授权医案到位后再灌入。

## 文件清单

**新增 `packages/medtcm/`**：`{normalize, data_loader, herb_stats, association, cluster, mindmap, deidentify, custom_lexicon, medical_case}.py` + `examples/example_cases.json`

**新增 webapp**：`app/api/mindmap.py`、`app/api/cases.py`、`static/sample/demo_formula_herb.csv`、`tests/test_medtcm.py`、`tests/conftest.py`、5 篇教程

**修改**：`app/config.py`、`app/analysis_registry.py`（+5 tcm 任务）、`app/analysis_adapters.py`（+5 适配器）、`app/main.py`、`app/api/workbench.py`、`static/index.html`、`.gitignore`、`static/sample/manifest.json` 等

## 如何用

```bash
cd E:\kunai\webapp
python run.py          # 或 start.bat 选 [1]
```

访问 **http://localhost:8000**：
- **中医统计**：分析工作台选「中医统计」track → 上传「方剂-中药」表（或载入示例 `demo_formula_herb.csv`）→ 跑频次/四气五味归经/关联/聚类。
- **思维导图**：导航「思维导图」→ 证-方-药网络 + 功效树 + 中药属性卡。
- **医案整理**：导航「医案整理」→ 上传医案 → 自动脱敏抽取 → 导出结构化 Excel。

## 后续（下一阶段）

- **中医 P2**：辨证论治辅助（复用 meddrug 十八反十九畏 + 可追溯解释路径）+ 知识图谱问答（medkg GraphRAG + medllm RAG）。
- **HERB 补全**：运行 `download_herb()` 联网拉取完整 7263 味数据，替换小样本兜底。
