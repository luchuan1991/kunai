# XGBoost 特征筛选（`xgb_importance` / `tool_xgbfs`）

首列样本 ID、第二列分组、其余列特征，训练一组梯度提升树，按重要性取 Top N。两个视图共用一次训练：

| 视图 | 文件 | 内容 |
|---|---|---|
| 图1 Top N 条形图 | `xgbfs_fig.js: barFig` | 横条 + 条末数值，横轴随重要性类型切换（Gain / Cover / Weight） |
| 表 全部特征 | `tableFig` | 排名、Gain、Cover、分裂次数、占比，Top N 加粗 |

导出 SVG / PNG / PDF / TIFF，另有「导出重要性」CSV（全部特征，含三种口径）。

## 算法

- **提升**：二分类 logistic 损失，每轮拟合负梯度 `g = p − y`、二阶导 `h = p(1−p)`；
  叶子权重 `−G/(H+λ)`，乘学习率累加；多分类走 softmax，每轮每类一棵树。
- **分裂**：精确贪心（排序 + 前缀扫描），候选切点为相邻不同取值的中点；
  增益 `0.5·[G_L²/(H_L+λ) + G_R²/(H_R+λ) − G²/(H+λ)] − γ`。
- **重要性**（与 `xget_score` 口径一致）：
  - `Gain` = 该特征所有分裂的增益之和（total_gain）；
  - `Cover` = 该特征所有分裂覆盖的样本二阶导之和（total_cover）；
  - `Weight` = 该特征被用作分裂条件的次数。
- **分类特征**：文本列 one-hot（末水平作基线），重要性再**聚合回原始特征**，
  否则 `grade=I` / `grade=II` 会各占一行，看起来像两个特征。
- **折外 AUC**：分层 K 折（默认 3），每折内部重新训练、留出折预测，池化后算 AUC。
  样本内 AUC 在 boosting 下必然接近 1，不能作为泛化性能。

## 实测（demo = 107 例 × 11 个基因，CK 84 / Exp 23）

| 项目 | 结果 |
|---|---|
| 训练 | 100 轮 × 深度 3，100 棵树，0.12 s |
| 样本内 AUC | 1.000（必然如此，不能报） |
| 3 折折外 AUC | **0.611** |
| Gain 排序 | G 15.2% > F 14.7% > D 11.7% > K 10.6% > A 10.4% > C 9.1% … |
| 单特征 AUC 上限 | K 0.669 / D 0.652 / C 0.636（其余更低） |

**结论要说清楚**：这批基因对 CK/Exp 的区分能力本来就弱——最好的单基因 AUC 也只有 0.67，
模型 0.61 的折外 AUC 与之相符。重要性排序可以用来挑候选基因，但不能据此说"这些基因能分类"。

自测脚本 `tools/_xgb_selftest.mjs`：占比合计、排名连续、gain 单调、三种口径排序不同、
topN 越界、gamma 抑制分裂、one-hot 聚合、单类别/样本过少拦截，全部通过。

## 与官方库的差异

- 切点用精确贪心，不是直方图近似（`tree_method=hist`）；
- 没有缺失值默认方向、没有列采样之外的稀疏处理，也没实现 `max_delta_step` / `scale_pos_weight`；
- 数值不能与 Python `xgboost` 逐位对照，排序通常一致。

## 使用提醒

1. 重要性无量纲，不同样本量/参数下的数值不可比，只能同图内排序；
2. 相关特征互相分摊重要性，两个高度相关的基因可能都不高；
3. 重要性 ≠ 因果 ≠ 临床价值；
4. 若"筛特征后再建模"，筛选必须在训练集内完成，再用独立测试集评估，否则乐观偏倚；
5. 折外 AUC 明显低于样本内时，排序也会随种子波动，建议换 2–3 个种子看 Top 列表是否稳定。

## 文件

- `webapp/static/tools/xgbfs/xgbfs_core.js` — 解析 / one-hot / GBDT / 三种重要性 / 折外 AUC / CSV
- `webapp/static/tools/xgbfs/xgbfs_fig.js` — 条形图与特征表
- `webapp/static/tools/xgbfs/demo_data.json` — 107 × 11 示例
- `webapp/static/assets/tool_xgbfs.js` — 四页签 + 两视图
- 注册：`app/chart_catalog.py` 的 `C("xgb_importance", ...)`（cat=ml、tool=xgbfs、thumb=dot）；`index.html` 三行脚本
