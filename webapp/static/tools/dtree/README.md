# 决策树（`decision_tree` / `tool_dtree`）

首列分组、其余列指标，建一棵 CART 分类树并给出五张输出，共用一次计算：

| 视图 | 文件 | 内容 |
|---|---|---|
| 决策树结构图 | `dtree_fig.js: treeFig` | 方框内三行（类别 / 概率 / 占比），分支上写切分条件 |
| 重要性质序图 | `importanceFig` | 加权 Gini 下降累计，归一到 100 |
| cp 值 | `cpFig` | 交叉验证误差 ±SE 随 cp 变化 + 剪枝路径表（cp/分裂/叶/相对风险/xerror） |
| 模型评估结果 | `metricsFig` | 准确率、Kappa、宏平均 F1、逐类敏感度/特异度/精确率/F1 |
| 混淆矩阵 | `confusionFig` | 行=实际、列=预测，对角线判对 |

导出 SVG / PNG / PDF / TIFF；另有「导出重要性 / cp 表 / 指标」三份 CSV。

## 算法

- **分裂**：Gini 不纯度，连续变量按阈值切（候选为相邻不同取值的中点，唯一值多时按分位降到 ≤96 个候选），
  分类变量按水平排序后取前缀切分（按多数类比例排序，避免 2^L 穷举）。
- **停止**：`minSplit`（节点样本数下限）、`minLeaf`（孩子样本数下限）、`maxDepth`。
- **剪枝**：代价复杂度。`α = (R(t) − R(T_t)) / (|leaves| − 1)`，反复剪掉 α 最小的子树直到 α ≥ cp。
  `R` 用 Gini 风险（`n_t/N · gini(t)`），相对风险的分母是**根节点**的风险（不分裂），
  所以 stump 的相对风险恰为 1。
- **选 cp**：分层 K 折。每折内部重新生长一棵树、剪到各候选 cp、在留出折上算错判率，
  得到 `xerror ± SE`；最小处即建议值。**剪枝仍按用户填的 cp 执行**，建议值只做提示 + 一键采用。
- **评估**：按类别分层切训练/测试集；多分类的敏感度/特异度按「该类 vs 其余」逐类算，再取宏平均；
  Kappa 扣掉随机一致率。

## 实测（demo = iris，150 × 4，3 类）

| 参数 | 结果 |
|---|---|
| cp=0.001，10 折，训练/测试 5:5 | 4 叶、3 次分裂、深度 3；测试准确率 **94.7%**、Kappa 0.920、宏平均 F1 0.947；训练 100% |
| 交叉验证建议 cp | **0.0256**（xerror 0.060） |
| 重要性 | Petal Length 100 → Petal Width 85.7 → Sepal Length/Width 0 |
| cp 单调性 | 0.0001→3 分裂、0.05→2、0.9→1（stump，准确率 66.7%） |
| 耗时 | 0.02–0.06 s（含 10 折交叉验证） |

自测脚本 `tools/_dt_selftest.mjs`：Gini 手算、生长限制（深度/叶/分裂下限）、cp 单调性、
混淆矩阵与 15 项指标手算对照、分类变量、单类别与样本过少的拦截，全部通过。

## 与 R 的差异（写在说明页）

- 判据用 Gini 风险而不是 rpart 的相对误差，最优 cp 往往落在同一档，但数值不能逐位对齐；
- 不做替代分裂（surrogate split），因此变量重要性与 rpart 不同——rpart 会把强相关变量算进替代分裂，
  Sepal.Length 在 rpart 里通常还有 4–5 的分数，这里为 0；
- 分类变量的切分用排序前缀近似，水平很多时与穷举最优可能不同。

## 已知限制

1. 训练集准确率 100% 是树模型的常态，正文必须报测试集。
2. 测试集 < 30 例时准确率波动可达 ±10 个百分点，建议多次换种子或做重复交叉验证。
3. 数值编码的分类变量（1/2/3 表示组别）会被当连续变量按阈值切，切点没有意义——请用文字编码。
4. 变量重要性来自分裂贡献累计，相关指标互相分摊，不能当因果证据。

## 文件

- `webapp/static/tools/dtree/dtree_core.js` — 解析 / Gini / 生长 / cp 剪枝 / 交叉验证 / 指标 / CSV
- `webapp/static/tools/dtree/dtree_fig.js` — 五张 SVG
- `webapp/static/tools/dtree/demo_data.json` — iris（R `datasets`，无隐私）
- `webapp/static/assets/tool_dtree.js` — 四页签 + 五视图
- 注册：`app/chart_catalog.py` 的 `C("decision_tree", ...)`（cat=ml、tool=dtree、thumb=tree）；`index.html` 三行脚本
