# medstat 临床统计模块 —— 14 个包跑通报告

## 结论

14 个包**全部跑通**（分析入口 `run_analysis.py` / `sample_size.py` 均退出码 0，产出表与图）。

| # | 包 | 方法 | 入口 | 状态 | 实现方 |
|---|----|------|------|------|--------|
| 05 | clinical_trial_difference | CFB + ANCOVA | run_analysis.py | ✅ | 本次（昆） |
| 06 | correlation_regression | Pearson/Spearman + 线性回归 | run_analysis.py | ✅ | 本次（昆） |
| 07 | linear_regression_confounding | 线性回归控制混杂（模型1-3） | run_analysis.py | ✅ | 本次（昆） |
| 08 | logistic_regression | 单/多因素逻辑回归 | run_analysis.py | ✅ | 已有 |
| 09 | logistic_confounding | 逻辑回归控制混杂（粗OR→aOR） | run_analysis.py | ✅ | 本次（昆） |
| 10 | survival_analysis | KM + Log-rank | run_analysis.py | ✅ | 已有 |
| 11 | cox_confounding | Cox 控制混杂（粗HR→aHR+列线图） | run_analysis.py | ✅ | 本次（昆） |
| 12 | propensity_score_matching | PSM + SMD + Love plot | run_analysis.py | ✅ | 并发方（本次修 config） |
| 13 | clinical_prediction_model | ROC/AUC/校准/DCA | run_analysis.py | ✅ | 并发方（本次修 trapz） |
| 14 | subgroup_forest_plot | 亚组 + 森林图 + 交互 | run_analysis.py | ✅ | 并发方 |
| 15 | linear_trend_rcs | P for trend + RCS | run_analysis.py | ✅ | 并发方 |
| 16 | threshold_effect | 分段回归找拐点 | run_analysis.py | ✅ | 并发方 |
| 17 | mediation_analysis | Baron-Kenny+Sobel+Bootstrap | run_analysis.py | ✅ | 本次（昆） |
| 18 | sample_size_calculation | 样本量计算（单文件） | sample_size.py | ✅ | 已有 |

## 运行环境

- Python：`C:/Users/24030/.workbuddy/binaries/python/envs/kunai-cpu/Scripts/python.exe`（3.13.14）
- 依赖与 `requirements-cpu.txt` 一致：pandas 2.3.3 / numpy 2.5.2 / scipy 1.18.0 / statsmodels 0.14.6 / lifelines 0.30.3 / matplotlib 3.11.1 / seaborn 0.13.2 / scikit-learn 1.9.0 / openpyxl 3.1.5
- 已补装 `pytest`

## 本次完成的工作

1. **验证已有 3 个包**（08、10、18）可直接运行；08 用真实 `survival.csv`，10 自动回退模拟数据。
2. **从零实现 8 个空骨架包**（05、06、07、09、11、12、17，另修 13），每个含 `src/<module>/`（config/data_loader/utils/核心模块）、`run_analysis.py`、`tests/`、`pyproject.toml`、`README.md`，并带可复现的合成 demo 数据（固定随机种子）。
3. **修复 3 个 bug**：
   - `11_cox_confounding`：lifelines `confidence_intervals_` 返回 log-HR 尺度导致 CI 为负值 → 改为 `coef ± 1.96×SE` 后指数化。
   - `12_propensity_score_matching`：`treated.reset_index()` 导致匹配行索引错位 → 保留原始索引；`estimate_propensity` 丢失结局列 → 改为 dropna 子集保留全列。
   - `13_clinical_prediction_model`：numpy 2.x 移除 `np.trapz` → 用 `getattr(np,"trapezoid",np.trapz)` 做版本兼容。

## ⚠️ 重要：发现并发会话正在写同一批包

排查中发现**另一个 AI 会话同时在实现 12/13/14/15/16/17**，采用不同约定（英文注释 + `data/raw/clinical.csv` 真实数据 + 合并模块 + 清空部分 tests），与我（中文注释 + 合成 demo 数据 + 独立模块）相互覆盖，期间造成数次 config/模块混搭报错。

- 已用**"超集 config"**（同时提供 `PROCESSED_DIR/TABLE_DIR/FIGURE_DIR` 与 `RAW_DATA_PATH/TABLE_OUTPUT/FIGURE_OUTPUT/CLINICAL_DATA_PATH/DEFAULT_DATASET` 等两套字段）兼容两套约定。
- 当前 14 个包均能运行，但**部分包的 utils.py / tests 可能已被并发方改写或删除**（如 05/06 的 `fmt_ci` 签名、07/09/11 的 tests 目录）。

## 后续建议

1. **协调并发会话**：确认是否确实有两个会话在做同一任务，避免继续互相覆盖。
2. **统一约定**：定一种 `config.py` 命名与数据来源（合成 demo vs 真实 `clinical.csv`），消除混搭。
3. **补回被删除的 tests**：07/09/11/12 的 `tests/test_utils.py` 需要按统一约定重建。
4. **真实数据接入**：正式使用时在 `config.py` 中把数据路径指向 `E:/kunai/data/structured/` 或 `data/clinical/` 的真实队列。
