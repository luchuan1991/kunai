# 分层聚类树状图（平台卡片）

样本按丰度相似度自下而上合并。横向树状图：叶在右、根在左，横向长度就是合并距离。

## 目录

| 文件 | 作用 |
|---|---|
| `hca_core.js` | 解析、12 种距离、8 种连接法、树布局、切树、导出 |
| `hca_fig.js` | 树状图绘制（横向/纵向、按簇着色、距离刻度） |
| `demo_data.json` | 56 个样本 × 60 个 OTU |
| `../../assets/tool_hca.js` | 四页签卡片 |

## 距离算法（12 种）

bray（默认）、euclidean、manhattan、canberra、jaccard（定量）、kulczynski、chord、
hellinger、clark、morisita、gower、aitchison（CLR）。

**没收录** chao、cao、mountford、raup、horn、binomial、mahalanobis、robust.aitchison：
前几个需要专门的生态学估计量或丰度模型，mahalanobis 需要样本数 > 特征数（否则协方差奇异）。
参考卡片里有这些选项，但给一个近似公式比不给更容易误导。

aitchison 需要正值，零值按加 0.5 的伪计数处理；零越多伪计数影响越大，换一个伪计数分组可能就变。

## 连接法（8 种）

average（UPGMA，默认）、ward.D、ward.D2、single、complete、mcquitty（WPGMA）、
median（WPGMC）、centroid（UPGMC）。全部按 Lance-Williams 递推实现：

```
single      d(ij,k) = min(d(i,k), d(j,k))
complete    d(ij,k) = max(d(i,k), d(j,k))
average     d(ij,k) = (ni·d(i,k) + nj·d(j,k)) / (ni+nj)
mcquitty    d(ij,k) = d(i,k)/2 + d(j,k)/2
median      d(ij,k) = d(i,k)/2 + d(j,k)/2 − d(i,j)/4
centroid    d(ij,k) = (ni·d(i,k)+nj·d(j,k))/(ni+nj) − ni·nj·d(i,j)/(ni+nj)²
ward        d(ij,k) = ((ni+nk)d(i,k) + (nj+nk)d(j,k) − nk·d(i,j)) / (ni+nj+nk)
```

ward.D2 把上面的 ward 公式作用在**平方距离**上，最后对高度开方。

**口径差异**：centroid / median 在 R 的 hclust 里作用在原始距离上，在 SciPy 里作用在平方距离上，
同一份数据两者给出不同的树。本工具跟 R 一致（参考卡片用的就是 R 的 bray / average / ward.D 这套命名）。

## 验证

**Bray 距离矩阵**：与 numpy 独立实现逐元素比对，`max|ΔD| = 0`（完全一致）。

**连接法与 SciPy**（在同一个距离矩阵上跑）：

| 连接法 | max\|Δh\| | 说明 |
|---|---|---|
| single | 0 | 完全一致 |
| complete | 0 | 完全一致 |
| average | 1.1e-16 | 完全一致 |
| mcquitty | 0 | 完全一致（SciPy 的 weighted） |
| ward.D2 | 8.9e-16 | 完全一致 |
| centroid | 2.4e-01 | 口径不同（R 用原距离、SciPy 用平方距离），不是算错 |
| median | 2.1e-01 | 同上 |

把 centroid/median 改成在平方距离上算，与 SciPy 的差立刻降到 1.1e-16，反过来证明实现本身没问题。

**示例数据**：56 个样本 × 60 个 OTU，bray + average → 最高合并距离 0.812，
切 7 簇正好是 8+8+8+8+8+8+8，与数据里 A–G 七个组一一对应。

**数据里的事实**：56 个样本两两成对完全相同（A_1≡A_5、A_2≡A_6 … G_4≡G_8，共 28 对）。
所以树上有 28 个合并高度为 0 的分支，画出来是叶末端的一小段竖线。不是渲染错误。

## 几个踩过的坑

1. **叶子的位置没写回 `pos[]`**。布局时只有内部节点写了 pos，叶子只 push 进 `order`，
   结果 56 个标签全叠在第 0 行、缩成一个色块。分支是对的（内部节点用的是递归返回值），
   所以只有标签坏——这种"一半对一半错"最难一眼看出来。
2. **距离矩阵步长**。聚类过程中簇槽位扩到 2n−1 个，距离矩阵必须按这个步长开；
   直接复用 n×n 的 D 会读错行，得到一张随机的树。
3. **切树条件写反**。簇根应是「自己低于切点、父节点高于切点」的极大子树；
   写成「自己高于切点、父节点低于切点」时只可能是根，永远只有 1 个簇。
4. **56 个样本的标签**。竖排在 10 px 行高下会互相压字（3 字符 ≈ 12 px），
   改用横排（默认）；纵向树则一律垂直于轴（−90°），横向排必然糊成一片。
5. **默认高度**。680 会超出卡片可视高度、底部的距离刻度被挡在折线下方，降到 640 刚好。

## 参数与版式

- 距离 / 连接法改动 → 重算距离矩阵与聚类；配色、字号、方向、切簇数只重画。
- 切簇只影响线条配色，不改变树的形状；簇号按叶序重排，同一份数据颜色顺序稳定。
- 叶间距 = 可用高度 / 样本数，样本多时加高画布。

## 边界

- 树状图只呈现一种排序，叶子的左右顺序没有含义。
- 聚类不做显著性检验，不能据此宣称两组「显著不同」；要检验分组差异接 PCoA + PERMANOVA。
- centroid / median 可能出现「倒挂」（父节点高度低于子节点），是这类方法的固有性质。
- 距离按列（样本）计算，原始丰度直接用，不做额外标准化。
