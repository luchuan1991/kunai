# KEGG 富集 · 可编辑出图

对差异代谢物的 KEGG 化合物 ID 做通路富集（超几何 + BH），出柱状图 / 气泡图 / 网络图 / 圈图四张图，
可编辑、可导出 PNG/PDF/SVG/TIFF，并提供富集结果 CSV。入口在「科研作图 → 组学分析 → 代谢组 → KEGG 富集」卡片右上角。

## 打开方式

界面已并入平台页面（不再是独立 HTML），入口为「科研作图 → 组学分析 → 代谢组/蛋白组」的对应卡片。


```
http://127.0.0.1:8000/#/om/meta-kegg
```

首次使用前确认背景库已生成：

```
python scripts/build_kegg_background.py      # 生成 webapp/app/data/kegg_compounds.json
```

## 组成

| 文件 | 作用 |
|---|---|
| `webapp/static/tools/kegg/kegg.html` | 界面：参数、输入、图形设置、说明 |
| `webapp/static/tools/kegg/kegg_core.js` | 四种图的 SVG 渲染（纯函数） |
| `webapp/app/kegg_service.py` | 读快照 + 超几何检验 + BH |
| `webapp/app/api/kegg.py` | `/api/kegg/info` `/api/kegg/enrich` `/api/kegg/demo` |
| `scripts/build_kegg_background.py` | 从 KEGG REST 生成背景快照（可增量重跑） |
| `webapp/app/data/kegg_compounds.json` | 快照：179 张参考通路 / 6260 个化合物 / 9 个物种的通路清单 |

## 统计口径

- **背景集**：全部 KEGG 参考通路（map）里出现过的化合物并集，共 6260 个。
  已剔除三大总览图 `map01100` / `map01110` / `map01120`——它们覆盖全代谢，
  包含进来会把每条通路的显著性稀释成同一水平。
- **检验**：超几何分布右尾，p = P(X ≥ k)，N=6260，M=该通路化合物数，n=输入映射上的化合物数。
  用 `lgamma` 直接累加，已与 `scipy.stats.hypergeom.sf` 逐点对表（最大误差 1e-13）。
- **多重检验**：Benjamini–Hochberg，已与 `scipy.stats.false_discovery_control` 对表（相对误差 1e-16）。
- **RichFactor** = 命中数 / 该通路化合物数。
- **物种**：富集本身用参考图（map），与物种无关；物种只用来筛"这条通路在该物种里是否存在"
  （物种清单来自 `rest.kegg.jp/list/pathway/<org>`）。

## 实测（示例数据：35 个化合物，糖酵解 / TCA / 胆汁酸）

| 通路 | 命中/大小 | RichFactor | p | padj |
|---|---|---|---|---|
| Citrate cycle (TCA cycle) | 14/20 | 0.70 | 5e-27 | 5e-27 |
| Glycolysis / Gluconeogenesis | 15/31 | 0.48 | 1e-26 | 1e-26 |
| Pyruvate metabolism | 12/32 | 0.38 | 3e-19 | 3e-19 |
| Carbon metabolism | 17/115 | 0.15 | 6e-20 | 6e-20 |

（不同示例批次数字略有出入，趋势一致：命中的通路就是示例化合物所属的通路。）

## 四种图

| 图 | 默认条数 | 说明 |
|---|---|---|
| 柱状图 | 20 | x=RichFactor（或 −log10 padj），按 p 上色 |
| 气泡图 | 20 | 大小=命中数，颜色=−log10(padj)，右侧双图例 |
| 网络图 | 5 | 通路为枢纽节点，代谢物绕其分布，连线表示归属 |
| 圈图 | 20 | 扇区角度∝命中数，径向外扩∝−log10(padj)，标签防重叠 |

## 没有做 KEGG map 图

通路示意图需要 R 的 pathview 包 + KEGG 的 KGML 与 PNG 底图，浏览器里离线重绘不现实。
硬画一张"看着像"的图会误导读者，所以不做；需要时把通路 ID 粘到 pathview 或 KEGG 官网查看。

## 数据来源与版权

通路与化合物的映射来自 KEGG REST（https://rest.kegg.jp）。KEGG 数据版权归 Kanehisa Laboratories，
**仅限学术使用**，商业用途需另取得授权。快照里的 `built` 字段记录了抓取日期，过期可重跑构建脚本。

## 已知限制

- 快照只覆盖有化合物注释的通路（190 张候选里 179 张有化合物），基因类通路（信号转导等）不参与。
- 输入 &lt; 10 个化合物时富集结果基本由背景集大小决定，只能当线索。
- 物种过滤依赖 KEGG 的物种通路清单，若某通路在该物种中确无对应号，会从结果里消失。
