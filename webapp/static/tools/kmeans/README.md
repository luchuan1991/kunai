# Kmeans 聚类（`kmeans` / `tool_kmeans`）

首列样本 ID、其余列数值指标，做 k-means 聚类，三张输出共用一次计算：

| 视图 | 文件 | 说明 |
|---|---|---|
| 图1 肘部图 | `kmeans_fig.js: elbowFig` | k=1..maxK 的簇内平方和 WSS，kneedle 标出建议 k |
| 图2 散点图 | `kmeans_fig.js: scatterFig` | p>2 用 PCA 前两轴，p=2 用原始两列；置信椭圆 + 簇中心 |
| 表 | `kmeans_fig.js: tableFig` | 样本 / PC1 / PC2 / 簇（最后一列即分组） |

导出：SVG / PNG / PDF / TIFF（顶部按钮），另有「导出分组」（样本 → 簇）与「导出肘部数据」（k、WSS、R²、相对下降比）两份 CSV。

## 算法与口径

- **标准化**：按列减均值除样本标准差（`n−1`，与 R `scale()` 一致）。不开标准化时量纲大的列独占欧氏距离。
- **初始化**：k-means++，配合 `nstart` 次重启（默认 10，取 WSS 最小的解）。R 的 `kmeans()` 默认 `nstart=1`，教程里普遍写 25，原因就在这里。
- **迭代**：Lloyd，最大 100 轮，按分配是否变化提前停；空簇从「离自己中心最远的点」重新播种（否则 k 会实际变小，肘部图对不上）。
- **编号**：按簇大小降序重排（1 = 最大簇）。k-means 原始编号是随机的，两次运行互换编号会让读者以为结果变了。
- **建议 k**：kneedle —— 把 k 与 WSS 归一化到 [0,1]，取离首尾连线最远的点。不用「相邻相对下降最大」，因为 k=1→2 那一段永远最大（WSS 从总平方和砍半），会稳定指到 k=2。
- **降维**：p>2 时对**聚类所用的同一个矩阵**做 PCA（Jacobi 特征分解），前两轴出图；主成分符号按最大载荷取正，避免同一次数据反复算出来左右镜像。
- **椭圆**：中心 = 簇均值，形状 = 簇内样本协方差，半轴 = `√(λ·χ²_{2,level})`。`level` 默认 0.95，即 car::ellipse / `fviz_cluster(ellipse.type="norm")` 的口径。

## 实测（demo = USArrests，50 州 × 4 指标）

| 项目 | 结果 |
|---|---|
| WSS（k=4，标准化） | 56.403，解释 71.2% 总变异 |
| 簇大小 | 16 / 13 / 13 / 8（合计 50） |
| 平均轮廓系数 | 0.340 |
| PCA 解释率 | **62.01% / 24.74%**（与 R `prcomp(scale(USArrests))` 一致，原卡片轴标签也是 62% / 24.7%） |
| 肘部建议 k | 4（与截图一致） |
| 耗时 | 22 ms（含 10 个 k 的肘部 + 轮廓 + PCA） |
| 1000 × 12 | 311 ms |

自测脚本：`tools/_kmeans_selftest.mjs`（22 项断言全过，含同种子可复现、k 超限、非数值列、缺行、两列数据走原始轴）。

## 已知限制（说明页也写了）

1. **椭圆在小样本时偏大**：协方差由该簇自己的点估出，n 小时名义 95% 往往能圈住全部点。它是「簇范围示意」，不是严格的概率陈述。
2. **肘部不唯一**：WSS 单调下降，所谓最佳依赖判据；轮廓系数常给出更小的 k。两者不一致时按可解释性选，正文要写清判据。
3. **k-means 假设凸形、大小相近的簇**：月牙形、密度差异大的数据会切错，应改用层次聚类或 DBSCAN。
4. **PC1/PC2 不是原始指标**：只看这两维会漏掉其它方向的结构，核对簇的指标画像要回到原始列（或做 PCA 载荷表）。

## 文件

- `webapp/static/tools/kmeans/kmeans_core.js` — 解析 / 标准化 / k-means++ / 肘部 / 轮廓 / PCA / 椭圆 / CSV
- `webapp/static/tools/kmeans/kmeans_fig.js` — 三张 SVG
- `webapp/static/tools/kmeans/demo_data.json` — USArrests（R `datasets` 自带，53 年前美国各州犯罪率，无隐私）
- `webapp/static/assets/tool_kmeans.js` — 四页签 + 三视图切换
- 注册：`webapp/app/chart_catalog.py` 的 `C("kmeans", ...)`（cat=ml、tool=kmeans、thumb=cluster）；`index.html` 三行脚本
