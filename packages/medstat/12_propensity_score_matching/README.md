# 12_propensity_score_matching — 倾向性得分匹配（PSM）

PS 估计 + 最近邻匹配 + 平衡性检验（SMD）+ Love plot + 匹配后结局分析。

## 核心功能

| 函数 | 说明 |
|------|------|
| `pscore.estimate_propensity()` | 逻辑回归估计倾向性得分 |
| `matching.nearest_neighbor()` | 1:1 最近邻匹配（含卡钳） |
| `balance.smd_table()` | 标准化均差（SMD） |
| `balance.love_plot()` | Love plot 平衡性图 |

## 快速开始

```bash
python run_analysis.py
```
