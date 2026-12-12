# 04_hypothesis_testing — 基本假设检验封装

封装临床统计最基础的假设检验：连续变量的参数/非参数检验、分类变量的列联表检验，
并提供 `run_all()` 批量入口，按分组变量自动选择合适的方法。

## 方法选择逻辑

| 变量类型 | 分组数 | 条件 | 选用方法 |
|----------|--------|------|---------|
| 连续 | 2 组 | 两组均正态 + 方差齐 | Student's t 检验 |
| 连续 | 2 组 | 两组均正态 + 方差不齐 | Welch t 检验 |
| 连续 | 2 组 | 任一组非正态 | Mann-Whitney U 检验 |
| 连续 | ≥3 组 | 各组均正态 | 单因素方差分析 (ANOVA) |
| 连续 | ≥3 组 | 否则 | Kruskal-Wallis H 检验 |
| 分类 | 任意 | 2x2 且期望频数 < 5 | Fisher 精确检验 |
| 分类 | 任意 | 否则 | Pearson 卡方检验 |

- 正态性：Shapiro-Wilk 检验（n ≥ 3）
- 方差齐性：Levene 检验（center="median"）
- 卡方/Fisher 适用条件：2x2 表任一期望频数 < 5 时用 Fisher 精确检验

## 目录结构

```
04_hypothesis_testing/
├── pyproject.toml
├── README.md
├── run_analysis.py              # 演示入口
├── data/raw/clinical.csv
└── src/hypothesis_testing/
    ├── __init__.py
    ├── config.py                # 路径与阈值
    ├── data_loader.py           # 数据加载 + 列类型探测
    ├── utils.py                 # p 值/CI/OR 格式化、表格保存
    └── hypothesis.py            # 核心检验 + run_all()
```

## 快速开始

```bash
python run_analysis.py
```

```python
from hypothesis_testing import load_data, run_all, t_test, chi_square

df = load_data()

# 单函数
t, p = t_test(df[df["chemotherapy"] == 0]["age"],
              df[df["chemotherapy"] == 1]["age"])

# 批量：按化疗状态，自动选 t / MWU / 卡方 / Fisher
report = run_all(df, group_col="chemotherapy",
                 continuous_cols=["age", "BMI"],
                 categorical_cols=["gender", "degree", "Tstage", "smoke", "drink"])
print(report)
```

## 核心函数

| 函数 | 返回 | 说明 |
|------|------|------|
| `t_test(a, b, paired=False)` | `(statistic, p)` | Student / 配对 t 检验 |
| `mannwhitney(a, b)` | `(U, p)` | Mann-Whitney U 检验（连续性校正） |
| `chi_square(table)` | `(chi2, p, dof)` | Pearson 卡方检验 |
| `fisher_exact(table)` | `(odds_ratio, p)` | Fisher 精确检验（2x2） |
| `anova(*groups)` | `(F, p)` | 单因素方差分析 |
| `kruskal(*groups)` | `(H, p)` | Kruskal-Wallis H 检验 |
| `run_all(df, group_col, ...)` | `DataFrame` | 批量自动选择检验 |
