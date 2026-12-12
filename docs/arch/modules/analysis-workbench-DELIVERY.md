# 分析工作台 · 交付总结

> 项目：kunai 医学 AI 平台 · webapp
> 交付日期：2026-08-16
> 交付团队：软件开发团队（产品经理许清楚 → 架构师高见远 → 工程师寇豆码 → QA 严过关）

---

## TL;DR

把 webapp 从「只能看、不能算」的门户，升级成「**上传 CSV/Excel → 配置分析 → 出图表 → 下载产物**」的交互式分析工作台。本期落地**临床统计 + 机器学习**两条主线（12 个分析任务），全部复用 `packages/medstat` / `medml` 真实算法，不重写任何统计方法。

## 交付状态

| 项 | 结果 |
|---|---|
| 需求文档 | `docs/analysis-workbench-PRD.md` |
| 架构设计 | `docs/analysis-workbench-ARCH.md`（+ 类图 / 时序图） |
| 单元/集成测试 | **33 passed, 1 skipped**（全绿） |
| 真机验证 | **12/12 分析任务 completed**，产物 xlsx + png 非空 |
| 端到端验收 | 上传示例数据 → 跑三线表 → 3.17s 出 `table1.xlsx` + 2 张分布图 |
| 遗留 bug | **0**（QA 最终验收 PASS） |

## 交付内容（12 个分析任务）

**临床统计（8）**：描述统计+正态性 · 三线表 Table1 · 假设检验 · 逻辑回归 OR · Cox 回归+列线图 · KM 生存曲线 · PSM 倾向匹配 · 亚组森林图

**机器学习（4）**：特征筛选（LASSO/RF）· 结构化建模（LR/RF/SVM/XGBoost）· 模型评估（AUC/ROC/校准）· 模型可解释性（特征重要性）

## 关键决策（主理人拍板）

1. **范围**：本期只做「临床统计 + 机器学习」两条主线（本机 CPU 秒级见效）；深度学习留 P1（走 2 号机 GPU 接入层，接口已预留）；知识图谱留 P2。
2. **执行环境**：分析 worker 用 `kunai-sol` venv（含全套科学库，无 shap 无 torch）；`config.yaml` 已配置。
3. **SHAP 降级**：本机所有环境缺 `shap`（重依赖），模型可解释性改用 sklearn/RF/XGB 的特征重要性，不引入 shap。
4. **Cox 跨包编排**：HR 走 medstat，Nomogram 走 medml（含对数轴缺陷回退补画）。
5. **安全**：白名单模块入口 + JSON 参数（不执行任意代码）；执行开关默认关闭，本机研究环境已开启（临床部署须改回 false）；产物不泄露本机绝对路径；目录穿越拦截。

## 文件清单

**新增（9）**：
- `app/analysis_registry.py` — 12 任务注册表（真实 entrypoint 映射）
- `app/analysis_adapters.py` — 12 个适配器（选列→调真实函数→落盘表格/图）
- `app/analysis_worker.py` — 子进程白名单执行入口
- `app/analysis_service.py` — 上传/预览/运行/参数校验（422）
- `app/analysis_artifacts.py` — 产物清单/下载/zip/14 天清理
- `app/api/workbench.py` — API 路由（upload/tasks/run/result/artifact/zip/sample）
- `static/sample/demo_clinical.csv` — 合成示例数据（200 行 × 16 列）
- `tests/test_workbench.py` / `tests/test_analysis.py` — 冒烟 + 回归测试

**修改（5）**：
- `app/config.py`（var/ 路径 + medml 入口 + 清理周期）
- `app/main.py`（挂载 workbench 路由）
- `pyproject.toml`（+pandas/openpyxl/XlsxWriter）
- `config.yaml`（执行解释器 + 开启执行开关）
- `static/index.html`（三步向导视图 + 双 Tab）

## 如何用

```bash
cd E:\kunai\webapp
python run.py          # 或 start.bat 选 [1]
```

访问 **http://localhost:8000** → 左侧导航点「分析工作台」→ 上传 CSV/Excel（或「从示例数据开始」）→ 选分析任务 → 选变量 → 运行 → 预览图表 → 下载产物（单文件 / zip 打包）。

## 下一步建议

1. **先体验**：用内置示例数据跑一遍「三线表 → 逻辑回归 → 结构化建模」，感受完整闭环。
2. **接自己的数据**：上传真实队列 CSV，注意上传页会提示脱敏（研究环境可用，临床环境禁止）。
3. **深度学习（P1）**：已有 `app/execution.py` 的 GPU 调度通道，可接 2 号机做「提交 + 收结果」。
4. **影像组学（P1）**：上传 DICOM/nii 走 PyRadiomics 提取特征表，接入 ML 主线。
5. **知识图谱（P2）**：接入 `medkg` 纳入工作台。
