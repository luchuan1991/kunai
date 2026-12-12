# 富集分析（KEGG）· 单细胞版

卡片：单细胞分析 → 进阶 → 富集分析（KEGG）（`sc-kegg`）→ `Pages.tool_keggenrich`

## 它做什么

把单细胞降维聚类后得到的 marker 表映射到 KEGG 通路，检验每条通路里的基因是否比随机抽样更多，
出气泡图 / 条带图 / 双拼（A/B）。统计在后端 `app/kegg_enrich_service.py`，
复用 `app/kegg_gene_service.py` 的超几何与背景集，因此与「KEGG 通路富集（基因列表）」那张卡片
的 p 值口径完全一致。

## 输入

| 入口 | 说明 |
|---|---|
| marker 表 csv / tsv / xlsx | 首行是列名，至少要有基因列；有 `cluster`、`avg_log2FC`、`p_val_adj` 时才会启用对应的筛选 |
| .rds | 只有里面存的是 `data.frame` 时能直读（`pyreadr`，子进程隔离）；Seurat 的 S4 对象读不动，页面给一行 R 导出命令 |
| 一列基因清单 | 认不出任何列名时按「第一列就是基因」处理 |

列名别名在 `kegg_enrich_service.py` 的 `GENE_COLS / CLUSTER_COLS / LFC_COLS / PADJ_COLS / P_COLS`，
大小写、下划线、点都归一后再匹配。

## 参数与面板的对应

| 面板 | 状态键 | 作用 |
|---|---|---|
| 物种选择 | `params.species` | hsa / mmu 已构建（320 / 302 条通路）；其余 7 个物种未构建，选到明确报错 |
| 功能选择 | `params.aspect` | KEGG 没有 BP/CC/MF，保留该项只为与平台面板一致，选后三个等同 `all` |
| 显示数目 | `params.topN` | 按 p 值取前 N 条 |
| 颜色定义 | `params.colorBy` | pvalue / p.adjust / qvalue，颜色按 −log10 走三段渐变 |
| 大小定义 | `params.sizeBy` | Count / GeneRatio（只影响气泡半径） |
| X轴定义 | `params.xMetric` | GeneRatio / Count |
| marker 筛选 | `params.lfc / padjCut / topPerCluster / cluster` | 默认 log2FC > 0.25、padj < 0.05，与 Seurat 默认值一致 |

`图形设置` 页签里的文本样式 / 标题设置 / 图形设置 / 图形颜色（含「随机变色」）都是纯样式，
不触发重算，只重画。

## 口径

- 背景 N = 该物种所有通路基因的并集（人 8078）；
- 超几何右尾 → pvalue；BH → p.adjust；Storey（λ=0.5）→ qvalue；
- Count = k、GeneRatio = k/n、BgRatio = M/N、RichFactor = k/M；
- 通路大小限制 10–500（clusterProfiler 的 minGSSize / maxGSSize 默认值）。

## 已知边界

1. **物种**：KEGG 官方 REST（rest.kegg.jp）在本机网络下不通，通路注释只能取 Enrichr 维护的
   KEGG 快照，而它只提供人（KEGG_2021_Human）和小鼠（KEGG_2019_Mouse）。
2. **rds**：`pyreadr` 只能读环境里能表达成 data.frame 的对象。Seurat 对象是 S4，读不出来；
   这是能力边界，不是权限问题，页面会把 `FindAllMarkers` + `write.csv` 的片段直接给出来。
3. **qvalue**：单点 λ 估计 π0，条目很少（<20）时估不稳，π0 触顶 1 时 q 与 padj 相同。
4. **通路重叠**：免疫类通路（Tuberculosis / Salmonella / Legionellosis …）基因高度共享，
   显著项成串出现不是多个独立发现。

## 文件

- `webapp/static/tools/keggenrich/keggenrich_core.js` —— 三个图的纯 SVG 实现 + 结果表 CSV
- `webapp/static/assets/tool_keggenrich.js` —— 页面（三页签 + 图形设置折叠面板）
- `webapp/app/kegg_enrich_service.py` —— 列名识别 / marker 筛选 / 示例数据 / rds 读取
- `webapp/app/api/kegg_enrich.py` —— `/api/keggenrich/{info,enrich,demo,rds}`
