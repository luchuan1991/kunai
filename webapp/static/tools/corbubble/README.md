# 相关性气泡图（Correlation bubble plot）

科研作图 → 关系与矩阵。**一张表**：每行一个样本、每列一个变量（原始观测，不是相关矩阵）。

## 这张图在做什么

选一列作固定变量，其余每一列分别与它做相关，每个变量出一个气泡：

- y 轴 = 相关系数 r（默认 −1.2 ~ 1.2）
- 气泡面积 ∝ |r|，越大相关越强
- 红色 = 正相关，蓝色 = 负相关
- p < α 画圆形（Significant），否则画方形（NoSignificant）

与「相关性气泡矩阵」的区别：矩阵画所有变量两两之间的相关；本图只固定一列，
适合「多个候选指标 vs 一个临床终点」这种一拖多的问题，变量多时也不会被无关格子淹没。

## 输入

| 位置 | 内容 |
|---|---|
| 首行 | 变量名（列名） |
| 其后每行 | 一个样本的各变量取值 |
| 缺失 | 留空 / `NA` / `-`，按「成对完整」处理（算该对时只用两列都非缺失的样本） |

默认固定列为**第 3 列**（与平台卡片一致）；列数不足 3 列时退到最后一列。
也可在「参数选择 → 选择一组固定列」里改。

## 统计口径

统计核心复用 `corrheat_core.js` 的 `CH.compute`，所以与「简单相关性热图」完全同源：

| 方法 | 系数 | p 值 |
|---|---|---|
| pearson | 线性相关 | t = r·√((n−2)/(1−r²))，双尾 t 分布（df = n−2） |
| spearman | 对秩次求 Pearson（平均秩处理 ties） | 同上 t 近似 |
| kendall | tau-b（含 ties 校正） | 正态近似 z = tau/√(2(2n+5)/(9n(n−1))) |

- Pearson 与 R `cor.test` 完全一致；Spearman 的 t 近似在 n>10 时一致到小数点后 3 位。
- Kendall 的 p 是正态近似，R 在 n<50 且无 ties 时用精确分布，强相关下本页 p 会偏小；正文报 p 请用 R 复核。
- 固定列是常数时 r 无定义（气泡不画，不报错）。

## 显著性

默认 α = 0.05，**不做多重比较校正**。k 个变量就是 k 次检验，k 大时请用 BH-FDR 或
Bonferroni，否则「显著」里会混进假阳性。α 可在「参数选择 → 显著性水平」里改。

r 与 p 是两件事：n 小时 r 可以很高但 p 不显著；n 极大时 r = 0.1 也能 p < 0.001。
本图用大小编码 r、用形状编码 p，就是为了避免只报 r 不报 p 的误读。

## 布局与交互

- 右侧三组图例：`P-value`（圆/方）、`cor`（红 + / 蓝 −）、`|cor|`（0.2/0.4/0.6/0.8 面积梯度）。
- 气泡上悬停可看 r、p、有效 n 及显著性判定。
- 「图形设置」可改字体、字号、标题、X/Y 轴标题、网格线、X 轴标签角度、Y 轴上下界与刻度间隔、
  正负色、绘图区尺寸、气泡倍数；参数可保存/复原。
- 「上传数据」支持 xlsx / xls / csv / txt，拖拽或点击；导出 SVG / PNG / PDF / TIFF，
  另可导出 r / p / n 长表（CSV）直接贴补充材料。
- 绘图区宽度首次按舞台宽度自适应（300~620px），高度按 0.79 比例取。

## 示例数据

`demo1.csv`：mtcars 的 32 辆车 × 6 个变量（mpg, cyl, disp, hp, drat, wt），
固定列 disp、spearman、α=0.05。结果与平台卡片逐值一致：

| 变量 | r | p |
|---|---|---|
| mpg | −0.9089 | 6.37e−13 |
| cyl | 0.9277 | 2.28e−14 |
| hp | 0.8510 | 6.79e−10 |
| drat | −0.6836 | 1.61e−05 |
| wt | 0.8977 | 3.35e−12 |

5 个全部显著，所以示例图中全是圆形，没有方形；把 α 改到极小值即可看到方形。

## 实现

| 文件 | 作用 |
|---|---|
| `webapp/static/tools/corbubble/corbubble_core.js` | 取相关矩阵的固定列 + SVG 出图 + CSV 导出（依赖 corrheat_core.js 先加载） |
| `webapp/static/assets/tool_corbubble.js` | 四页签界面：参数选择、上传数据、图形设置、说明 |
| `webapp/static/tools/corbubble/demo1.csv` | 示例数据（mtcars） |
| `webapp/app/chart_catalog.py` | 图库条目 `corr_bubble_fixed`（tool = corbubble） |
| `scripts/plot_corr_bubble.py` | 同版式的离线出图脚本（PNG/PDF/SVG/TIFF，300dpi） |

## 方法学出处

Pearson K. 1895; Spearman C. 1904; Kendall MG. 1938（tau-b）；p 值口径同 R `stats::cor.test`。
