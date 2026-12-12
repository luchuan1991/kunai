# Fisher's 精确检验（Fisher's exact test）

科研作图 → 统计与模型。这张卡输出**表格**而不是图形。

## 输入

| 位置 | 内容 |
|---|---|
| 首行 | 列名：行名表头 + 各分类变量名 |
| 首列 | 分组名 |
| 中间 | 非负整数计数（必须是整数） |
| 支持 | 2×2、2×c、r×c 表 |

本次用户未附数据文件，平台示例直接用卡片截图里的表：

| 分组 | 阴性 | 阳性 |
|---|---|---|
| 肺炎 | 8 | 16 |
| 非肺炎 | 3 | 10 |

## 算法

口径同 R `fisher.test()` 与 Python `scipy.stats.fisher_exact`：
固定行合计与列合计，枚举所有可能的列联表。

```
P(T) = (∏ row_i! · ∏ col_j!) / (N! · ∏ cell_ij!)
双侧 p = Σ P(T) ，其中 P(T) ≤ P(T_obs)·(1+1e-7)
```

- 2×2 另给样本优势比 OR = (a·d)/(b·c) 与单侧 p（less / greater）。
- 概率用 log-factorial（Lanczos lgamma）计算，避免大阶乘溢出。
- 枚举上限 **200 万张表**：超限明确报错并提示改用更小的表，防止浏览器卡死。

## 为什么用精确检验

卡方检验依赖大样本近似；当 **n < 40 或理论频数 T < 1** 时近似不可靠。
Fisher 精确检验按超几何分布直接算概率，不依赖渐近假设，适合小样本或稀疏列联表。

## 输出

| 列 | 含义 |
|---|---|
| 检验方法 | Fisher's exact test（双侧） |
| 列联表维度 / 行水平 / 列水平 / N | 数据结构摘要 |
| P 值（双侧） | 主要结果 |
| P 值（单侧 less / greater）、OR | 仅 2×2 提供 |
| 显著性 | p < 0.05 判显著 |
| 枚举表数 | 实际穷举了多少张表 |

另附带行合计、列合计的列联表。页面提供「导出表格」(CSV) 与「复制表格」(TSV)，
页头 SVG/PNG/PDF/TIFF 按钮对本卡隐藏。

## 示例结果

双侧 P = **0.710565**，OR = **1.6667**，N = 37，枚举 12 张表 → **差异不显著**。
单侧 p：less = 0.847978，greater = 0.398042。与 SciPy 逐位一致。

## 实现

| 文件 | 作用 |
|---|---|
| `webapp/static/tools/fisherexact/fisherexact_core.js` | 解析、超几何枚举、双侧/单侧 p、OR、CSV |
| `webapp/static/assets/tool_fisherexact.js` | 两页签界面与结果表 |
| `webapp/static/tools/fisherexact/demo1.csv` | 示例列联表 |
| `webapp/app/chart_catalog.py` | 图库条目 `fisher_exact`（tool = fisherexact） |
| `scripts/fisher_exact.py` | 离线出表（xlsx + CSV），支持 `--input` 传自己的表 |

## 边界

- 只检验关联，不说明因果。
- 行与列必须互斥分类，同一个体只能落入一个格子。
- 多个分类变量或多层分组要分层检验并做多重比较校正。
- OR 是样本优势比，不是条件 MLE，也未给置信区间；正式报告请补 R `fisher.test()` 的区间估计。

## 方法学出处

Fisher RA (1934) 精确检验；超几何分布；R `stats::fisher.test`；
SciPy `scipy.stats.fisher_exact`。
