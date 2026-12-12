# 随机森林（Random forest）

科研作图 → 机器学习。**一张表**：第一列分组（y），其余列指标（x）。

浏览器里**真训**一片随机森林，出三张视图：图一（OOB 曲线 + 重要性点棒）、图二（重要性单独）、图三（重要性表）。

## 算法实现（口径贴 R `randomForest`）

| 环节 | 做法 |
|---|---|
| 采样 | 每棵树 bootstrap 有放回抽 n 个样本，约 37% 未抽中成为 OOB |
| 分裂 | 每次分裂随机取 `mtry = floor(√p)` 个变量（0 = 自动），按 Gini 不纯度下降选切点，只在相邻不同值之间试 |
| 生长 | 完全生长（nodesize = 1），纯节点或无增益即停 |
| OOB 误差 | 用前 1..t 棵树的 OOB 多数投票算**累计**误分率，每类一条曲线 |
| MeanDecreaseGini | Σ 节点样本数 × Gini 下降，按树平均（不归一化，所以是 0–100 量级） |
| MeanDecreaseAccuracy | 每棵树在 OOB 上打乱某变量的取值，误分率的上升量按树平均 |

固定 `seed`（默认 42），同一份数据每次跑出同一片森林——否则每次点「开始做图」重要性排序都会抖，没法写进论文。

## 参数

- **树数量 ntree**：默认 500。看图一左图曲线是否走平再定；树多不会过拟合，只增耗时。
- **显示 top 数量**：默认 30，控制图二与表格展示多少行。
- **候选变量数 mtry**：0 = floor(√p)。调小更随机，相关性高的变量才都有机会入选；调到 p 就退化成 bagging。
- **随机种子**：换种子看排序是否稳，是判断「这个排序可信吗」最便宜的办法。

## 三张视图

- **图一**：左 OOB 误差曲线（每类一条 + OOB 总误差），右重要性点棒图。与平台原图版式一致。
- **图二**：重要性单独成图，画布更宽，适合单独放正文。
- **图三**：重要性表（rank / variable / Gini / Accuracy），导出即补充材料。

## 性能

iris 规模（150×4）500 棵树约 300 ms。训练分块执行（每 20 棵让出一帧），
状态栏显示进度；样本上万、变量上百时会明显变慢，这是纯 JS 单线程的固有上限。

## 边界（必须写进图注/正文）

- **重要性是预测性证据，不是差异检验**。「重要」≠「组间显著差异」，要 p 值请用差异分析或 PERMANOVA。
- **Gini 会低估相关变量**：两个强相关变量，谁先被抽中就谁分高。要看「预测贡献」用 Accuracy 那列，或做 permutation importance 复核。
- 样本量小（每组 <10）时排序不稳，换几个种子看是否一致再下结论。
- 本卡不做缺失填补：含缺失的行整行剔除，报告样本量时要扣掉。
- 三分类以上会输出多条错误率曲线；曲线锯齿是「累计投票」的正常现象，看趋势不看毛刺。

## 示例数据

`demo1.csv`：iris，150 样本 × 4 指标 × 3 类。本例结果（seed=42，ntree=500）：
OOB 误分率 **4.00%（6/150）**，Gini 排序 Petal Width 43.30 > Petal Length 42.57 > Sepal Length 10.79 > Sepal Width 2.60。
混淆矩阵里 setosa 全对，versicolor / virginica 各错 3 个——与 R `randomForest` 在 iris 上的典型结果一致。

## 实现

| 文件 | 作用 |
|---|---|
| `webapp/static/tools/rf/rf_core.js` | CART 树 / bootstrap / OOB / 两种重要性 / 三张 SVG |
| `webapp/static/assets/tool_rf.js` | 四页签 + 图一/图二/图三视图切换，训练进度与参数面板 |
| `webapp/app/chart_catalog.py` | 图库条目 `rf_forest`（cat = ml，tool = rf） |

## 方法学出处

- Breiman L. Random Forests. *Mach Learn* 2001;45:5–32.
- R package randomForest：`importance` 的 Gini 与置换两种口径；`plot.randomForest` 的 err.rate 累计定义。
