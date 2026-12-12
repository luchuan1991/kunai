# WGCNA 共表达网络 · 可编辑出图

四步全流程：软阈值选择 → 共表达模块识别 → 模块-性状关联 → 核心基因网络。
九张图可切换、可导 PNG/PDF/SVG/TIFF，模块基因可导出 CSV。

## 打开方式

```
http://127.0.0.1:8000/#/om/ml-wgcna
```

入口：「科研作图 → 蛋白·代谢·基因组 → 机器学习 → WGCNA 共表达网络」。
首次打开自动载入 `demo_expr.csv`（787 基因 × 14 样本）+ `demo_trait.csv`（14 样本 × 2 性状）。

## 组成

| 文件 | 作用 |
|---|---|
| `webapp/static/assets/tool_wgcna.js` | 页面：两表录入、参数、九图切换 |
| `webapp/static/tools/wgcna/wgcna_core.js` | 计算：相关 → 软阈值 → 邻接 → TOM → 层次聚类 → 切割 → ME → 性状关联 |
| `webapp/static/tools/wgcna/wgcna_figs.js` | 九张 SVG 图 |
| `webapp/static/tools/wgcna/demo_expr.csv` / `demo_trait.csv` | 示例数据 |

## 输入

**数据一**：基因 × 样本表达矩阵，**必须已标准化**，不能有空值或 NA（有缺失先填 0 或先做缺失填补）。

```
id       A1      A2      A3 ...
gene1    6.61    6.73    6.06
```

**数据二（可选）**：样本 × 表型，首列样本名必须与数据一一致。

```
Sample   A    B
A1       1    0
```

## 算法口径

| 步骤 | 实现 |
|---|---|
| 相关 | Pearson，逐基因对 |
| 邻接 | signed：`((1+r)/2)^power`；unsigned：`\|r\|^power` |
| 连接度 k | 邻接矩阵行和 − 1 |
| 软阈值 | power 1–30 逐个算，`signed R² = −sign(slope)×R²`（log10(k) 对 log10 p(k) 回归）；自适应取首个 R² ≥ 0.8，取不到就退回 R² 最高者 |
| TOM | `(Σ_u a_iu·a_uj + a_ij) / (min(k_i,k_j)+1−a_ij)`，O(n³) |
| 聚类 | 1−TOM 距离，UPGMA（average linkage），Lance–Williams 更新 + 每行最小值缓存，O(n²) |
| 切割 | 尺寸约束递归切割（见下） |
| ME | 模块内表达谱的均值再标准化 |
| 模块-性状 | cor(ME, trait)，t 检验给 p |

**切割为什么不用高度阈值**：593 个基因的合并高度挤在 0.27–0.50（UPGMA 的簇间平均距离会向全局均值收缩，
形成梯状树），任何单一 cutHeight 要么切出 1 块、要么全变灰。所以改成「节点够小（≤ maxSize）就收成模块，
太大就沿树继续下切」，切点落在该子树内部最高分叉处。`sensitivity` 控制 maxSize，越大模块越多。

**模块合并**：ME 相关 ≥ 1−mergeCut 的模块合并。合并是跨分支的，所以色条上同一模块可能出现多段——图例会标出段数。

## 实测（demo：787 基因 × 14 样本）

| 指标 | 值 |
|---|---|
| SD > 0.5 过滤后 | 593 个基因（剔除 194） |
| 自适应 power | 18（R² 0.81，slope −0.49） |
| 模块 | 3 个：M1 149、M2 36、M3 30；灰 378 |
| 性状 | A / B（0-1 指示变量） |
| 模块-性状 | M3 与 B：r = 0.91（p < 0.001）；与 A：r = −0.91 |

M3 与分组 B 的强相关是可解释的：B 组样本在该模块基因上整体高表达。

## 与 R 包 WGCNA 的差异

| | R WGCNA | 本页 |
|---|---|---|
| 切割 | dynamicTreeCut（自底向上 + 形状自适应 + deepSplit） | 尺寸约束递归切割 |
| ME | PC1 | 均值谱（小样本下 PC1 符号会翻转，均值谱不会；单模块内二者相关 > 0.99） |
| 模块合并 | mergeCloseModules（全局） | 同（但只比较 ME 相关） |
| TOM 热图 | 有 | **不做**（593×593 的 SVG 有 35 万个矩形，浏览器画不动） |
| 基因上限 | 数千 | 800（TOM 是 O(n³)） |

模块边界与 R 不会逐基因一致，但模块数、模块-性状相关的方向和量级应当接近。
写方法学时如实说明"切割算法为简化实现"。

## 已知限制

- **样本量是硬约束**。n = 14 时相关系数的 95% 置信区间宽到 ±0.5，模块-性状相关 |r| = 0.9 也可能换一批样本就消失。
  务必做留一法 / bootstrap 检验模块稳定性，否则"特征模块"只是这一批样本的产物。
- **不要用差异基因**。差异基因天然高度共表达，会聚成一个巨型模块，power 选不出来、无尺度前提失效。
  请用全部基因（或至少表达量过滤后的全部基因）。
- **必须标准化**。没做 log / 分位数标准化的原始 count 会让所有基因高度相关，TOM 全接近 1，切不出模块。
- 基因数上限 800。超过请先调高标准差阈值或按表达量过滤——不是性能偷懒，是 TOM 的 n³ 决定的。
- 灰模块（未分配基因）不参与任何下游分析，别把它当成一个"模块"来解读。

## 引用

> Langfelder P, Horvath S. WGCNA: an R package for weighted correlation network analysis.
> *BMC Bioinformatics* 2008, 9: 559. PMID: 19114008 / DOI: 10.1186/1471-2105-9-559

> Zhang B, Horvath S. A general framework for weighted gene co-expression network analysis.
> *Stat Appl Genet Mol Biol* 2005, 4: Article17. PMID: 16646834
