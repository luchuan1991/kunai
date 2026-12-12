# 事后检验（post_hoc）

## 输入

- **宽数据**：首行为物质/组名（建议 3~5 组），其后每行一个观测；每列一个组
- **长数据**：两列 `Group` 与 `Experssions`（兼容标准拼写 `Expression`），每行一个观测
- 支持 xlsx / xls / csv / txt 拖拽或选择上传；每组至少 2 个非空值，缺失自动剔除

## 统计口径

1. **全局检验**
   - `ANOVA`：单因素方差分析，F = MS_between / MS_within，p 用不完全 beta 函数
   - `Kruskal_Wallis`：H 检验（秩和、卡方近似），含 ties 校正，p 用上不完全 gamma 函数
2. **两两比较（事后检验）**：所有组别两两配对，共 C(k,2) 对
   - ANOVA → 合并方差双样本 t 检验（df=n₁+n₂−2）
   - Kruskal-Wallis → Mann-Whitney U 秩和检验，平均秩处理 ties，p 用正态近似 + 连续性校正
3. **星号**：`****` p<0.001；`***` p<0.005；`**` p<0.01；`*` p<0.05；否则 `ns`。只画 p<0.05 的括号，按跨度分层避免重叠

p 值函数复用 `corrheat_core.js` 的 `CH.ibeta` / `CH.normSF`；卡方 p 用内置 gammq（Lanczos lgamma + 级数/连分式）。脚本加载顺序需在 corrheat_core 之后。

## 三种图形

- **柱状图**：柱高为均值，误差棒为标准差（SD）
- **箱式图**：箱体 Q1~Q3、中线中位数、须线 1.5×IQR；散点只画超出须线的异常值
- **小提琴图**：高斯核密度（Silverman 带宽）估计分布形状，横线为中位数

默认「三联图」同时展示三种；图形设置里可切换为单图放大。

## 示例数据

6 个物质（A~F）× 22 个重复 = 132 观测，宽表与长表两份示例结果完全一致：

- Kruskal-Wallis H=27.1402，p=5.357e−5；ANOVA F=5.9422，p=5.737e−5
- 15 对两两比较中 6 对显著：A-B `*`、A-D `****`、B-D `****`、C-D `****`、D-E `***`、D-F `****`

与 `scipy.stats.kruskal` / `f_oneway` / `mannwhitneyu` / `ttest_ind` 逐位一致。

## 边界

- 事后检验属探索性分析，未预设对照组；组数多时两两比较次数激增，正式结论建议做 Bonferroni 或 BH-FDR 校正
- Mann-Whitney p 用正态近似，小样本精确 p 请用 R `wilcox.test(exact=TRUE)` 复核
- 箱式图的散点只有异常值，不代表原始全量数据；看完整分布请用小提琴图

## 导出

SVG / PNG / PDF / TIFF 四格式图形，以及组间两两比较结果 CSV（含统计量、p、星号）。参数（颜色、图形类型、括号、字号、画布）可保存到 localStorage。
