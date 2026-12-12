# 05_clinical_trial_difference — 临床试验差值分析

临床试验中两组结局差异的两种标准分析：

1. **Change-from-baseline (CFB)**：各组基线→随访的变化量（mean±SD），组间比较自动在
   参数（t 检验）与非参数（Mann-Whitney U）之间选择。
2. **ANCOVA**：以基线值（及可选协变量）为协变量拟合 `outcome ~ group`，得到校正后的
   组间差、95% 置信区间与 p 值。

## 目录结构

```
05_clinical_trial_difference/
├── pyproject.toml
├── README.md
├── run_analysis.py              # 演示入口
├── data/raw/Quantitative_data.csv
└── src/clinical_trial_difference/
    ├── __init__.py
    ├── config.py                # 路径与阈值
    ├── data_loader.py           # 数据加载
    ├── utils.py                 # p 值/CI 格式化、表格保存
    ├── cfb.py                   # CFB 分析 + 柱状图
    └── ancova.py                # 协方差分析
```

## 快速开始

```bash
python run_analysis.py
```

```python
from clinical_trial_difference import cfb, ancova, load_data

df = load_data()

# CFB：按 Cov_Gen 分组，Cov_Age(基线) -> Exp_VD(随访)
cfb_table = cfb(df, group_col="Cov_Gen", baseline_col="Cov_Age", followup_col="Exp_VD")

# ANCOVA：校正基线年龄与协变量后比较 Cov_Gen 对 Exp_VD 的影响
res = ancova(df, group_col="Cov_Gen", outcome_col="Exp_VD",
             baseline_col="Cov_Age", covariates=["Cov_Smk", "Cov_Alc"])
print(res["adjusted_difference"], res["ci_lower"], res["ci_upper"], res["p_value"])
```

## 核心函数

| 函数 | 说明 |
|------|------|
| `cfb(df, group_col, baseline_col, followup_col)` | 各组 CFB 的 mean±SD + 组间比较（t / MWU），返回 DataFrame |
| `plot_cfb(df, ...)` | 各组 CFB mean±SD 柱状图 |
| `ancova(df, group_col, outcome_col, baseline_col, covariates=None)` | OLS 协方差分析，返回校正组间差、95%CI、p |
