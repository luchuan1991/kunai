# DeLong test 热图（delong_heat）

卡片：科研作图 → 机器学习 → DeLong test 热图（`delong_heat`）→ `Pages.tool_delong`

## 它做什么

输入一张表（首列分组，其余列各指标得分），算出**两两指标的配对 DeLong 检验 p 值**，
画成下三角热图；右上角列出每个指标的 AUC，右侧放色标。

回答的是"AUC 有高有低，但差异是不是抽样波动"——不是"谁高谁好"。

## 版式

- 行、列都按"最后一个指标在上/左"排，与常见 R 输出（`pheatmap` 的下三角）一致；
- 只画下三角（`j ≤ i`），对角线固定为 1；
- 格内是 p 值（默认 4 位小数），悬停显示"A vs B：p=…，AUC 差 …"。

**配色方向**：沿用原卡片——**p 大是红、p 小是蓝**，也就是越蓝越显著。
这与"越红越显著"的直觉相反，说明页里专门写了这一条，配色也可在「图形颜色」里换
（还可以点「随机变色」换一整套 hue，明度顺序不乱）。

## 算法

Sun & Xu (2014) 的快速 DeLong：

```
V10_i = (#{负类得分 < 正类 i} + 0.5·#{相等}) / n0     （正类样本的放置值）
V01_j = (#{正类得分 > 负类 j} + 0.5·#{相等}) / n1
AUC   = mean(V10) = mean(V01)
S_kl  = cov(V10_k, V10_l)/n1 + cov(V01_k, V01_l)/n0
z     = (AUC_k − AUC_l) / √(S_kk + S_ll − 2·S_kl)
p     = 2(1 − Φ(|z|))
```

协方差项不能省：两个指标在同一批病人上评估，是**配对**比较。当成独立两组会高估方差、p 值偏大。

## 输入

- 首列分组，必须**正好两组**；
- 其余列各指标得分（表达量、评分、概率都可以，AUC 只看秩）；
- 正类取分组列里**第二个出现的水平**（本例 B）。取反会让 AUC 变成 1−AUC，p 值不变；
- 缺测按列中位数补，>30% 缺测报错。

## 性能

100 例 × 4 指标：< 1 ms（只算一次 V10/V01，全部两两比较是 O(k²)）。

## 已知限制

1. **没做多重比较校正**：9 个指标就有 36 对比较，按 α=0.05 会有一两个假阳性；
   正文应说明，或自行按 BH 校正。
2. **依赖 AUC 的渐近正态性**：每组少于 10 例时 p 值不稳，建议补 bootstrap 区间。
3. **AUC 相同不等于临床价值相同**：还要看 DCA 与校准曲线。

## 验证（与用户原平台逐格对照）

本例 100 例（A 50 / B 50）、4 个基因，计算结果与原卡片完全一致：

| 指标 | AUC | | 比较 | p |
|---|---|---|---|---|
| gene1 | 0.8224 | | gene4 vs gene3 | 0.6788 |
| gene2 | 0.8644 | | gene4 vs gene2 | 0.0057 |
| gene3 | 0.7912 | | gene3 vs gene2 | 0.0130 |
| gene4 | 0.7804 | | gene4 vs gene1 | 0.0622 |
| | | | gene3 vs gene1 | 0.1703 |
| | | | gene2 vs gene1 | 0.0990 |

AUC 四位小数、六个 p 值全部对得上，说明 V10/V01 与协方差的口径没有偏差。

## 出处

- DeLong ER, DeLong DM, Clarke-Pearson DL. Comparing the areas under two or more correlated
  receiver operating characteristic curves: a nonparametric approach. *Biometrics* 1988,
  44(3):837–845. PMID:3203132
- Sun X, Xu W. Fast implementation of DeLong's algorithm. *IEEE Signal Process Lett* 2014,
  21(11):1389–1393. DOI:10.1109/LSP.2013.2338065
