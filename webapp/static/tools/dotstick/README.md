# 分组点棒图（pathway dot-stick）

## 输入

四列长表，必须有表头：

| name | Pathway Category | DA Score | log2(Annotated metabolites) |
|---|---|---|---|
| Terpenoid backbone biosynthesis | Metabolism of terpenoids and polyketides | 0.01 | 1.1 |
| Ubiquinone and other terpenoid-quinone biosynthesis | Metabolism of cofactors and vitamins | 0.15 | 1.2 |

- **name**：通路名（一行一条，显示在绘图区右侧）。
- **Pathway Category**：通路大类，决定点的颜色。
- **DA Score**：横坐标，细棒从 0 连到该点。
- **log2(Annotated metabolites)**：决定点的大小。
- 通路名缺失或 DA Score 非数字的行整行跳过。

## 参数（六组）

| 分组 | 参数 | 说明 |
|---|---|---|
| 图表设置 | 棒线粗细、最小/最大点半径、点透明度、网格 | 半径 1~6 / 4~16 px |
| 标题设置 | 标题、字号、颜色、加粗 | 留空则不画 |
| X轴设置 | X 轴标题、标题字号、刻度数量、刻度字号 | 默认标题 `DA Score` |
| Y轴设置 | 通路名字号 | 条目多时调小（6 左右） |
| 图例设置 | 显示图例、配色方案、图例字号 | 分类 + 点大小两段图例 |
| 图形大小 | 宽、高 | 默认 980×640 |

## 输出

- SVG 图：横向点棒（细棒从 0 到 DA Score）+ 彩色点 + 右侧通路名 + 底部双图例。
- 「导出」可出 SVG / PNG / PDF / TIFF（支持 png / pdf / svg / tiff 四格式）。
- 「导出数据表」得到原始四列。

## 算法口径

- **y 方向按数据行序自上而下排列**，不重排。源表若按分类分组录入，同分类就会连成一段、颜色成带。
- 细棒从 `x = 0` 画到 DA Score：正值向右、负值向左，方向与强弱一眼可见。`x=0` 处有虚线参考。
- 点半径按 log2 值线性映射到 [最小半径, 最大半径]，**只在同一张图内可比较**。
- 通路名标在绘图区右侧、文字颜色 = 分类色，避免左侧拥挤与重叠。

## 示例数据

`demo_data.json`：57 条 KEGG 通路，9 个分类。

| 分类 | 条数 |
|---|---|
| Carbohydrate metabolism | 14 |
| Amino acid metabolism | 13 |
| Lipid metabolism | 12 |
| Metabolism of cofactors and vitamins | 7 |
| Metabolism of other amino acids | 4 |
| Glycan biosynthesis and metabolism | 2 |
| Nucleotide metabolism | 2 |
| Energy metabolism | 2 |
| Metabolism of terpenoids and polyketides | 1 |

DA Score 范围 -0.25 ~ 1.25，log2 范围 0.6 ~ 4。

## 注意

- **DA Score 不是 p 值**：它衡量通路内代谢物整体偏移的方向与幅度，
  不能当显著性结论；显著性要看富集分析的 p/FDR（另做）。
- 点大小只在同图内可比；换一张数据，半径映射会重算。
- 同分类连成一段只反映**排序**，不代表统计聚类。
- 条目很多（>60）时，通路名字号调小到 5~6，或调高画布高度，否则会重叠。
