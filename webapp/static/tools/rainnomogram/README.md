# 云雨箱线列线图（Raincloud nomogram）

科研作图 → 统计与模型。**一张表**：Time / Status / 若干预测因子。

就是 Cox 列线图，但**连续因子的轴上多画了两层**：上面的半小提琴（云，概率密度）+ 中间的箱线（雨，四分位与须）。

## 为什么值得单独做一张

普通列线图只给刻度，读者不知道这个变量在样本里长什么样。
「年龄 14–89 岁、轴拉满 100 分」，但样本其实集中在 50–65 岁——一个 85 岁的患者在这张图上其实是**外推**，
把密度画出来读者一眼就能看到这件事。箱线则补上离散程度（IQR 多宽、有没有长尾）。

## 统计口径

| 环节 | 做法 |
|---|---|
| 模型 | Cox 偏似然，Newton–Raphson（Breslow ties），变量 z-score 标准化 + line search 步长折半 |
| 分类变量 | 做哑变量，**参照水平取样本最多的那个**；各水平在轴上的位置由各自 β 决定，所以不等距 |
| 连续变量 | 直接入模；缺失用该列中位数填补并记录填补行数 |
| 得分 | Δ_j = 该因子 LP 贡献的极差，最大者记 100 分，其余按比例缩放 |
| 概率轴 | S(t\|x) = exp(−H0(t)·exp(LP))，H0 按 Breslow 估计；轴标题自动写成 `366-day survival` |

**类型判定**：一列若含任何非数字内容，或去重后 ≤6 个且全是整数 → 分类；否则连续。
所以 0/1 编码的性别会被当分类（正确），分期 1/2/3/4 也会当分类（多数正确，但若你认为分期等距需自行调整）。

## 云雨图的画法

- 云：高斯核密度（Silverman 带宽），网格 64 点，高度归一到 `cloudH`（默认 22px）
- 雨：箱体 Q1–Q3、中位线、1.5×IQR 须（截断到数据范围）
- 位置：云的 x 用变量的**得分位置**映射，所以云的横向范围就是该变量轴的长度
- 纵向排布（连续行 60px）：云 22 → 间隙 → 箱线 9 → 轴 → 刻度标签，三者互不遮挡

## 参数

- **生存概率的时间**：预测时点，与 Time 列同单位（常见 365/366 天、1/3/5 年）
- **Time 列单位**：只影响轴标题写法（-day/-month/-year），不换算数值
- 时间列名 / 状态列名 / 排除的列（默认排除 Sample）
- 图形：画布宽、轴长、云高、箱高、行距、边距、字体字号、云与箱的颜色

## 本数据跑出来的结果

`demo1.csv`：TCGA 胶质瘤 671 例、255 事件，5 个因子。

Cox（Breslow，6 次迭代收敛）：年龄 β=0.030、Gender(Male)−0.090、IDH(Mutant)+0.986、
MGMT(Methylated)+0.260、Stage(WHO II)−0.838、Stage(WHO IV)+0.750，参照水平分别是 Female / Wildtype / Un-methylated / WHO III。

得分：**年龄 100**、Stage 69.9、IDH 43.4、MGMT 11.4、Gender 4.0；总分上限 **228.7**。
366 天生存概率轴：0.9 @112 分、0.5 @195 分、0.3 @219 分（0.1 及以下在该模型下达不到）。

## 边界

- 分类变量按哑变量处理，**参照水平会影响系数的解释**，方法段要写明。
- 云雨图展示的是**训练样本的分布**，不是人群分布；样本有选择偏倚时云的形状也会偏。
- 连续变量的缺失用中位数填补——填补比例高时（>10%）系数会被低估，要看填补了多少行。
- 列线图是模型的可视化，可信度取决于模型：必须配 C-index 与校准曲线，最好 bootstrap 内部验证后再画。
- 分类水平多于 6 个、或标签很长时（`MGMT_promoter_status` 这类），左侧留白会自动加宽，但图会变宽。

## 实现

| 文件 | 作用 |
|---|---|
| `webapp/static/tools/rainnomogram/rainnomogram_core.js` | 解析（类型判定 + 哑变量）/ Cox / 得分换算 / KDE / SVG |
| `webapp/static/assets/tool_rainnomogram.js` | 四页签：参数设置、上传数据、图形设置、说明 |
| `webapp/app/chart_catalog.py` | 图库条目 `rain_nomogram`（cat = model，tool = rainnomogram） |

## 方法学出处

- Iasonos A, et al. How to build and interpret a nomogram for cancer prognosis. *J Clin Oncol* 2008;26:1364–70.
- Allen M, et al. Raincloud plots: a multi-platform tool for robust data visualization. *Wellcome Open Res* 2019;4:63.
- Breslow NE. Covariance analysis of censored survival data. *Biometrics* 1974;30:89–99.
