# 多组比较差异箱线图（diff_box）

## 输入

- 首行：大分组名（Gene1、Gene2、Gene3 …），沿 X 轴分面显示
- 首列：组别名（High、Med、Low、Ex-Low …），每个大分组内按此画多个箱线图并按颜色分类
- 单元格：数值；缺失留空（该值不参与该格统计）
- 支持 xlsx / xls / csv / txt 拖拽或选择上传，也可直接粘贴表格文本

## 统计口径

- 箱线图：Q1 / 中位数 / Q3 用线性插值分位数（同 numpy.percentile 默认），须线为 1.5×IQR 内的极值，不画离群点（原始值以抖动散点叠加显示）
- 显著性：每个大分组内对所有组别做两两比较，k 个组别共 C(k,2) 条括号；本例 4 组 × 3 个 Gene = 18 次检验
- **t_test**：合并方差双样本 t 检验，df = n₁+n₂−2，p = I(df/2, 1/2, df/(df+t²))（不完全 beta），要求近似正态、方差齐性
- **wilcox_test**：Mann-Whitney U 秩和检验，平均秩处理 ties，p 用正态近似 + 连续性校正；小样本下与 R 精确 p 会有差异
- 星号：`****` p<0.001；`***` p<0.005；`**` p<0.01；`*` p<0.05；否则 `ns`

p 值函数复用 `corrheat_core.js` 的 `CH.ibeta` / `CH.normSF`，脚本加载顺序需在 corrheat_core 之后。

## 示例数据

4 组（High/Med/Low/Ex-Low）× 30 重复 × 3 个 Gene，共 360 观测。默认 t-test 下每个 Gene 内 High/Med/Low 两两均极显著（`****`），Low 与 Ex-Low 两列数值完全相同，p=1 标 `ns`。平台端结果与 `scipy.stats.ttest_ind` 逐位一致。

## 边界

- 每个 Gene 6 次、全表 18 次检验，默认未做多重比较校正；组别多时应考虑 Bonferroni 或 BH-FDR
- 独立样本检验，不适用于配对/重复测量设计
- 散点为确定性抖动（sin 伪随机），只为显示原始观测位置，不改变统计

## 导出

SVG / PNG / PDF / TIFF 四格式图形，以及 r / p / n / 显著性长表 CSV。参数（颜色、背景带、括号、散点、字号、画布）可保存到 localStorage，下次打开自动套用。
