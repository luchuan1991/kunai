# 卡方检验（Chi-square test）

科研作图 → 统计与模型。这张卡输出**表格**而不是图形。

## 输入

| 位置 | 内容 |
|---|---|
| 首行 | 列名：行名表头 + 各分类变量名 |
| 首列 | 分组名 |
| 中间 | 非负整数计数 |
| 支持 | 2×2、2×c、r×c 表 |

本次未附数据文件，平台示例用卡片截图里的表：

| 分组 | 阳性 | 阴性 |
|---|---|---|
| 肺炎 | 8 | 12 |
| 非肺炎 | 3 | 32 |

## 参数与方法选择

| 检验方法 | 适用条件 | 公式 |
|---|---|---|
| Pearson 卡方 | 所有理论频数 T≥5 且 n≥40 | χ² = Σ(O−E)²/E |
| 连续性校正（Yates，默认） | 1<T<5 且 n≥40 | χ² = Σ(\|O−E\|−0.5)²/E |
| Fisher 精确检验 | T<1 或 n<40 | 见平台「Fisher's 精确检验」卡片 |

页面会算出最小理论频数 Tmin 并给出提示，但**不会自动替用户切换方法**。
Yates 校正只用于 2×2 表；r×c 表选它也会按 Pearson 计算，并在状态栏注明。

理论频数 E_ij = 行合计_i × 列合计_j / N；自由度 df = (r−1)(c−1)；
p = P(χ²_df ≥ χ²_obs) = Q(df/2, χ²/2)，用不完全 gamma 函数计算。

## 输出

- χ² 统计量、df、p 值、最小理论频数 Tmin
- Pearson χ² 与 p 作为对照
- Cramér's V = √(χ²_pearson / (N·min(r−1,c−1)))，效应量，0~1
- 显著性判定（α=0.05）与方法学提示
- 理论频数表（行合计 × 列合计 / N）

页面提供「导出表格」(CSV) 与「复制表格」(TSV)，页头 SVG/PNG/PDF/TIFF 按钮对本卡隐藏。

## 示例结果

n=55，理论频数 [[4,16],[7,28]]，Tmin=4（1<T<5，n≥40），推荐连续性校正：

| 方法 | χ² | p |
|---|---|---|
| Yates 连续性校正（默认） | **6.0156** | **0.01418**（显著） |
| Pearson 对照 | 7.8571 | 0.00506 |
| Cramér's V | — | 0.3780 |

与 `scipy.stats.chi2_contingency` 逐位一致。

## 实现

| 文件 | 作用 |
|---|---|
| `webapp/static/tools/chisq/chisq_core.js` | 解析、理论频数、Pearson/Yates χ²、不完全 gamma、CSV |
| `webapp/static/assets/tool_chisq.js` | 三页签界面与结果表 |
| `webapp/static/tools/chisq/demo1.csv` | 示例列联表 |
| `webapp/app/chart_catalog.py` | 图库条目 `chi_square`（tool = chisq） |
| `scripts/chi_square.py` | 离线出表（xlsx + CSV），支持 `--input` |

## 前提与边界

- 行与列互斥分类，每个个体只落入一个格子。
- 独立样本卡方；配对设计（同一对象前后两次）请用 McNemar 检验。
- p 显著不等于关联强：大样本下微小差异也能显著，要结合 Cramér's V 与格百分比。
- 多个分类变量要分层检验并做多重比较校正。
- 卡方检验只说明关联，不说明因果。

## 方法学出处

Pearson K. 1900；Yates F. 1934（连续性校正）；R `stats::chisq.test`；
SciPy `scipy.stats.chi2_contingency`。不完全 gamma 用 Numerical Recipes 6.2 的级数/连分式。
