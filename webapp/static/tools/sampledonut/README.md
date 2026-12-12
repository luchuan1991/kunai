# 样本分布甜甜圈（表型特征分布矩阵）

科研作图 → 基础图表。**一张表**：第一列分组（Cluster），其余列表型特征；每行一个样本，单元格填类别标签。

行 = 分组、列 = 特征的甜甜圈矩阵：

- **外环** = 该组内的类别构成
- **内环** = 全体样本的总体构成（50% 透明度），两环越像说明该组越接近总体
- **最下一行** = 「该特征 × 分组」列联表的卡方检验 P 值

## 实现要点

| 环节 | 做法 |
|---|---|
| 类别顺序 | 每列内按 `localeCompare('zh', {numeric:true})` 自然排序（G1<G2<G4<unknow） |
| 全局类别 | 按列顺序 + 列内顺序合并去重 → **同名类别在所有列同色**，横向扫一眼就能看出「这组 unknow 特别多」 |
| 卡方 | 逐列建 R×C 列联表，全零列先剔除（否则 df 被虚增），再用 χ² 上尾概率（不完全 gamma） |
| 稀疏提示 | 期望频数 <5 的格子超过 20% 时标 †（Cochran 准则），说明该 P 值不可靠 |
| 环的绘制 | SVG 扇环路径（annulus sector）；整圈时改用 `<circle>` + 粗描边，避免起止点重合导致 path 退化 |
| 列名 | 放不下时截断加省略号，不压到隔壁列 |

图形参数：内环开关、环宽、卡方行开关、单元格宽（0=跟随容器）、单元格高、标题、图例字号、
逐类别配色（每个类别一个色块，可单独改）+ 随机配色 / 恢复默认。

## 示例数据（demo1.csv，365 例）

3 组（A1 130 / A2 85 / A3 150）× 8 个特征，23 个类别。

卡方结果：Gender <0.001、Grade <0.001、T.Stage <0.001、N.Stage 0.164、M.Stage 0.699、
Stage <0.001、Age1 0.025、Event 0.030。其中 Grade / T.Stage / N.Stage / M.Stage 标 †
（稀疏，P 值仅供参考）。

## 三个必须提醒的统计问题

1. **卡方要求期望频数 ≥5**。N.Stage / M.Stage 里大半是 `unknow`，稀疏到不能做卡方，
   这时 P=0.699 不代表「组间没差异」，只代表「这列没有足够信息」。
2. **多列同时检验没做多重比较校正**。8 个特征里冒出一个 P=0.03 并不稀奇。
3. **卡方只说「分布不同」，不说「哪一类更多」**。要看具体色块的比例，别把 P 值当成结论。

另外：连续变量要先离散化再用本图；类别超过 8 个时颜色分不清，建议先把稀有类别并成 Other。

## 实现

| 文件 | 作用 |
|---|---|
| `webapp/static/tools/sampledonut/sampledonut_core.js` | 解析 / 卡方 / SVG 甜甜圈矩阵 / 统计表 CSV |
| `webapp/static/assets/tool_sampledonut.js` | 三页签：上传数据、图形设置（5 分区）、说明 |
| `webapp/app/chart_catalog.py` | 图库条目 `sample_donut`（cat = basic，tool = sampledonut） |

## 方法学出处

- Pearson K. On the criterion that a given system of deviations… *Philosophical Magazine* 1900;50:157–75.
- Cochran WG. The χ² test of goodness of fit. *Ann Math Stat* 1952;23:315–45（期望频数 ≥5 的准则）。
