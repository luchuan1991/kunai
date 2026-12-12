# β 多样性聚类热图

卡片：微生物生信 → 多样性分析 → β多样性聚类热图（`mb-beta-heat`，tool `betaheat`）

## 它做什么

OTU × 样本的相对丰度热图，**两侧都做层次聚类**：

- **列（样本）**：用所选 β 多样性距离（默认 Bray-Curtis）+ 连接方式聚类 → 这一层就是「β 多样性」；
- **行（OTU）**：把每个 OTU 看成「跨样本的丰度向量」，用同一指标算 OTU 之间的距离再聚类；
- **格子颜色**：相对丰度（每个样本内部先除以自己的总读数，所以每列加起来 = 1），色标 0 → 矩阵最大值。

解析 / 距离 / 聚类全部复用 `tools/betatree/betatree_core.js`（`BT`），所以这张卡和「β多样性进化树」
的 12 种距离、8 种连接方式、倒挂处理完全同源，不会出现两张卡算出来不一样的情况。

## 三张表

| 表 | 必填 | 用途 |
|---|---|---|
| 数据一 | 是 | OTU × 样本丰度表；首列 OTU、首行样本，行列名都不能重复 |
| 数据二 | 否 | `id` / `group`，样本分组 → 热图上方的色条 |
| 数据三 | 否 | `id` / `group`，OTU 分组（门、属、功能等）→ 热图左侧的色条 |

上传时按列数自动分派：>2 列 → 数据一；两列 → 比较 id 落在样本名还是 OTU 名里，
自动认成数据二或数据三（也可先切页签再传）。

## 参数

- **距离计算方法**：12 种，与 β多样性进化树同一套（bray / jaccard / euclidean / manhattan /
  canberra / clark / kulczynski / chord / hellinger / horn / chisq / aitchison）。
  gower / altGower / mahalanobis / raup / chao / cao / binomial / mountford / robust.aitchison 未提供，
  原因见那张卡的 README（本机无 R，无法与 vegan 逐位对齐）。
- **层次聚类方法**：8 种（average / ward.D / ward.D2 / single / complete / mcquitty / median / centroid）。
  median / centroid / ward.D 会倒挂，画图前把高度拉平，状态栏会报几处。

## 图形设置

图形颜色（低 / 中 / 高三段色 + 随机变色）、标题设置、坐标轴设置（X 轴样式：字体 + 字号；
Y 轴样式：字体 + 字号 + 显示开关）、图例设置、图形大小，底部参数复原 / 参数保存（存 localStorage）。

**标签字号会按格子尺寸自动封顶**（`min(字号, 格子宽/高 × 0.86)`）：60 个 OTU、56 个样本时，
9 号字会糊成一片，现在会自动降到 5–6 号。

## 口径提醒（都写进说明页）

- 颜色是**相对丰度**，不是距离；不同数据集的最大值不同，**跨图比颜色没有意义**，报告要写色标范围。
- 聚类是展示手段，**没有 bootstrap 支持度**；换距离或连接方式分支就会变。
  要证明组间结构不同，用 PCoA + PERMANOVA / ANOSIM 那张卡。
- 分组表没覆盖到的样本 / OTU 不画色条，不报错。

## 示例数据

复用 `tools/betatree/demo_data.json`（60 OTU × 56 样本 + 样本分组 A–G）。
**示例里没有 OTU 分组表**——原始的 `β多样性聚类热图 (2).xlsx` 只在临时目录里出现过一次，
之后被清理掉了，只剩前三行（都是 `aaaaa`）。所以示例图的左侧行色条是空的，
上传数据三之后才会出现（渲染逻辑已用临时构造的分组表验证过）。

## 文件

- `webapp/static/tools/betaheat/betaheat_core.js` —— 归一化 / 两个方向的聚类 / 热图 / CSV
- `webapp/static/assets/tool_betaheat.js` —— 四页签页面（三张表 + 网格预览）
- `webapp/static/assets/pages_microbio.js` —— 删除了被遮蔽的旧 `mb-beta-heat` runner
- 无后端
