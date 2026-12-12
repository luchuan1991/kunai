# 03_quantitative_difference — 定量资料批量差异性分析

对定量资料进行**批量两组/多组差异比较**：给定分组变量与一批定量变量，自动
判断正态性与方差齐性，在参数检验与非参数检验之间择优，一次性输出规范报告表
与箱线图。

## 方法选择逻辑

| 分组数 | 条件 | 选用方法 |
|--------|------|---------|
| 两组 | 两组均正态 + 方差齐 | 独立样本 t 检验（Student's t） |
| 两组 | 两组均正态 + 方差不齐 | Welch t 检验 |
| 两组 | 任一组非正态 | Mann-Whitney U 检验（连续性校正） |
| ≥3 组 | 各组均正态 + 方差齐 | 单因素方差分析（ANOVA） |
| ≥3 组 | 否则 | Kruskal-Wallis H 检验 |

- 正态性：Shapiro-Wilk 检验（n ≤ 5000，否则 D'Agostino-Pearson）
- 方差齐性：Levene 检验（center="median"）

## 目录结构

```
03_quantitative_difference/
├── pyproject.toml
├── README.md
├── run_analysis.py              # 演示入口
├── data/raw/                    # Quantitative_data.csv
├── src/quantitative_difference/
│   ├── __init__.py
│   ├── config.py                # 路径与阈值
│   ├── data_loader.py           # 数据加载 + 列类型探测
│   ├── utils.py                 # P 值/描述统计格式化、图表保存
│   ├── normality.py             # 正态性 + 方差齐性判断
│   ├── two_group.py             # 两组比较
│   ├── multi_group.py           # 多组比较
│   └── batch.py                 # 批量入口 run_all()
├── output/
│   ├── tables/                  # difference_<group>.csv
│   └── figures/                 # boxplot_<group>.png
└── tests/
```

## 快速开始

```bash
# 直接运行演示（无需安装）
python run_analysis.py
```

```python
from quantitative_difference.batch import run_all
from quantitative_difference.data_loader import load_data

df = load_data()

# 两组比较：按高血压状态比较各定量指标
report = run_all(df, group_col="Cov_HBP")

# 多组比较：按吸烟状态（0/1/3）比较
report = run_all(df, group_col="Cov_Smk")
print(report)
```

## 核心函数

| 函数 | 说明 |
|------|------|
| `batch.run_all()` | 批量比较，自动选择检验方法，输出报告表 + 箱线图 |
| `two_group.compare_two_groups()` | 两组比较（t / Welch / Mann-Whitney U） |
| `multi_group.compare_multi_groups()` | 多组比较（ANOVA / Kruskal-Wallis） |
| `normality.all_groups_normal()` | 各组正态性判断 |
| `normality.equal_variance()` | Levene 方差齐性检验 |
| `data_loader.detect_group_columns()` | 自动探测候选分组列 |

## 测试

```bash
pip install -e ".[dev]"
pytest tests/
```
