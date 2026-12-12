# 蛋白互作网络 PPI · 可编辑出图

输入一批蛋白 ID，从 STRING 取"这批蛋白之间"的互作边，画成网络图：节点大小=连接度、颜色=log2FC，
可调布局与样式，导出 PNG/PDF/SVG/TIFF，并导出节点表与边表。

## 打开方式

界面已并入平台页面（不再是独立 HTML），入口为「科研作图 → 蛋白·代谢·基因组 → 蛋白组 → 蛋白互作网络」卡片：

```
http://127.0.0.1:8000/#/om/prot-ppi
```

首次打开自动载入 `static/tools/ppi/demo.csv`（27 个 UniProt ID）并取一次网络。

## 组成

| 文件 | 作用 |
|---|---|
| `webapp/static/assets/tool_ppi.js` | 页面：ID 录入、参数、结果表 |
| `webapp/static/tools/ppi/ppi_core.js` | 布局（圆形/力导向）+ SVG 出图 + 节点/边 CSV |
| `webapp/app/ppi_service.py` | 调 STRING REST、算连接度、缓存 |
| `webapp/app/api/ppi.py` | `/api/ppi/info` `/api/ppi/network` `/api/ppi/demo` |
| `webapp/app/data/ppi_cache/` | 按"ID 集合 + 参数 + log2FC"哈希缓存的结果 |
| `webapp/static/tools/ppi/demo.csv` | 示例输入 |

## 输入

第一列蛋白 ID，第二列可选 log2FC：

```
Q86X27
Q9C0D6
P36543    0.85
```

- **ID 类型**：`uniprot`（推荐，STRING 直接认）或 `SYMBOL`（基因名，需配合物种）。
- **是否包含 log2FC 列**：不包含时所有节点单色；包含时按红上蓝下着色，色标范围取数据的 ±max。
- 支持粘贴、拖入 CSV/TSV/TXT/XLSX；单次上限 400 个 ID（STRING 接口上限 500，留了余量）。

## 参数

| 参数 | 默认 | 说明 |
|---|---|---|
| 是否包含 log2FC | 否 | 决定第二列是否读成数值、节点是否红蓝着色 |
| 物种 | 人 (9606) | 另有小鼠/大鼠/果蝇/斑马鱼/牛/猕猴/犬/鸡 |
| ID 类型 | uniprot | 或 SYMBOL |
| 互作置信度阈值 | 400 | STRING 千分制：400 中、700 高、900 最高；调高会掉边 |
| 布局 | 圆形 | 圆形（默认，最不容易重叠）/ 力导向（模块聚团） |
| 隐藏孤立蛋白 | 否 | 开着只画有边的节点 |

## 出图口径

- **边**：STRING v12 `network` 接口返回输入集内部的互作，`score` 是 0–1000 的置信度，
  图上按 `0.6 + 0.8·score` 调粗细、透明度固定可调。
- **节点大小**：`r = min + (max−min)·√(degree/maxDegree)`，用平方根是为了不让单个枢纽
  把其余节点压成小点。
- **节点颜色**：`log2FC / max(|log2FC|)` 三色发散插值（蓝—白—红），未提供 log2FC 时用单色。
- **圆形布局的圆周顺序**：有连接的蛋白被均匀插进孤立蛋白之间。若直接按连接度排序，
  13 个孤立蛋白会连成一片弧段，图上看起来像"缺了一块"。

## 实测（demo.csv：27 个 UniProt ID，阈值 400，人源）

| 指标 | 值 |
|---|---|
| ID 映射成功 | 27 / 27 |
| 节点 | 27 个（含 13 个孤立） |
| 边 | 12 条 |
| 连接度最高 | CLTC 6、UBA52 4、MET 2、RAB1B 2 |

这批 ID 之间的互作很稀疏（12 条边、13 个孤立蛋白），所以本地出图是"一个稀疏圆环"，
与平台截图那种 40+ 节点、密集连线的效果不是一个量级——那张图的输入集更大（或阈值更低），
不是同一份数据。

## 已知限制

- **必须联网**：边来自 string-db.org 在线接口。断网时若同一批 ID + 参数跑过，会命中
  `app/data/ppi_cache` 的缓存；换参数就要重新联网。
- **阈值决定一切**：400 与 700 得到的边数可能差一倍以上，"某个蛋白是枢纽"的结论会随阈值变化。
  写论文时把阈值、STRING 版本（v12）和物种一起报出来。
- **连接度有研究偏倚**：热门蛋白（如 CLTC、UBA52）在库里被研究得多，degree 天然高；
  degree 高 ≠ 在你的疾病里更重要。枢纽蛋白要结合差异显著性与文献再解读。
- **PPI 不是统计检验**：没有 p 值，不能声称"网络显著"；想做统计富集请走 KEGG/GO 或
  网络拓扑随机化（本页不做）。
- 孤立蛋白默认仍然显示（小点、无连线）——它本身就是结论的一部分："这个差异蛋白没有已知互作"。

## 引用

> Szklarczyk D, Kirsch R, Koutrouli M, et al. The STRING database in 2023: protein-protein
> association networks and functional enrichment analyses for any sequenced genome of interest.
> *Nucleic Acids Res* 2023, 51(D1): D638–D646. PMID: 36370105 / DOI: 10.1093/nar/gkac1000
