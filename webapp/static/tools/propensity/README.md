# 倾向性评分匹配（Propensity score matching）

科研作图 → 统计与模型。用 PS 均衡处理组与对照组的协变量分布，输出 love plot + 平衡表。

## 输入

首列样本名，第二列处理（1=处理、0=对照，必须二分类），其余列为协变量。

- 数值列：标准化后进入 PS 模型。
- 分类列：自动做哑变量，**以最后一个水平为参照**（如 race 的 white → 输出 race_black / race_hispan）。
- 缺失 / 非数值的处理行跳过；样本数至少 10 行且两组都要有样本。

示例数据为经典 LaLonde NSW 数据：614 行（处理 185 / 对照 429），
协变量 age、educ、race、married、nodegree、re74、re75、re78。

## 参数

| 参数 | 选项 | 默认 |
|---|---|---|
| 匹配方法 | 最邻近 / 精确 / 全局最优 | 最邻近 |
| 距离计算方法 | logistic回归 / 广义线性模型 / lasso / ridge / randomforest | 广义线性模型 |

- 广义线性模型 / logistic：IRLS 拟合 logit 模型；lasso / ridge：惩罚 Logistic 梯度下降；
  randomforest：轻量 bootstrap 树集成（PS 为预测概率）。
- 最邻近：按 PS 差值最小无放回贪心配对；精确：先在整数/分类协变量层内再按 PS 取最近；
  全局最优：Hungarian 算法最小化全体配对的 PS 距离总和。

## 输出

左侧 love plot：每个协变量两个点，**实心 = 匹配前 ASMD，空心 = 匹配后 ASMD**，
横轴为绝对标准化差异，ASMD<0.1 通常认为平衡较好。

右侧三线表：Variable / Before (n=处理/对照) / After (n=处理/对照) / P value，
每个变量给 Mean (SD) 与 Median [Min, Max]。p 为 Welch t 检验近似。

页面提供 SVG / PNG / PDF / TIFF 导出与平衡表 CSV 导出。

## 示例结果（GLM + 最邻近，185 对）

| 变量 | 匹配前 ASMD | 匹配后 ASMD | 匹配后 p |
|---|---|---|---|
| race_black（black） | 1.668 | 0.852 | 5.38e−15 |
| age | 0.242 | 0.100 | 0.338 |
| educ | 0.045 | 0.046 | 0.656 |
| married | 0.719 | 0.027 | 0.794 |
| re74 | 0.596 | 0.075 | 0.474 |
| re75 | 0.287 | 0.045 | 0.668 |

与 Python（statsmodels GLM + 贪心最近邻）逐值一致。
注意 black / hispan 匹配后仍不平衡，实际分析应加 caliper、换匹配方法或重设 PS 模型。

## 实现

| 文件 | 作用 |
|---|---|
| `webapp/static/tools/propensity/propensity_core.js` | 解析、PS 模型、三种匹配、ASMD、Welch p、CSV |
| `webapp/static/tools/propensity/propensity_fig.js` | love plot + 三线表 SVG |
| `webapp/static/assets/tool_propensity.js` | 四页签界面与图形设置 |
| `webapp/static/tools/propensity/demo1.csv` | 示例数据 |
| `webapp/app/chart_catalog.py` | 图库条目 `propensity_match`（tool = propensity） |
| `scripts/propensity_match.py` | 离线四件套 + 平衡表 xlsx/csv |

依赖 `corrheat_core.js` 的 `CH.ibeta`（Welch t 检验 p），须先加载。
离线交付：`output/倾向性匹配/倾向性匹配.{png,pdf,svg,tif}`、
`倾向性匹配_平衡表.{xlsx,csv}`。

## 边界

- PS 匹配只能均衡**可观测**协变量，不能处理未测混杂。
- 匹配后效应估计要考虑配对结构与聚类稳健标准误；本页只做平衡诊断，不做因果推断。
- p 值在大样本下对微小差异过于敏感，判断平衡请以 ASMD 为主。
- 浏览器的 randomforest / lasso 是轻量实现，与 R `MatchIt` / Python `sklearn` 的数值不会完全一致。
