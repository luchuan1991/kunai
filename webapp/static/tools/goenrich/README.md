# 富集分析（GO）· 单细胞版

卡片：单细胞分析 → 进阶 → 富集分析（GO）（`sc-go`）→ `Pages.tool_goenrich`

## 它做什么

把单细胞 marker 表映射到 GO 术语，做超几何检验，出**气泡图 / 条带图**。
「功能选择」是真参数：BP / CC / MF / all，选哪个就只在该本体内检验（背景基因也随之收窄）。

## 输入

- **marker 表**（FindAllMarkers 那种：`gene` / `cluster` / `avg_log2FC` / `p_val` / `p_val_adj`），
  csv / tsv / xlsx 都行；也能吃只有一列基因名的清单（列名认不出时按第一列当基因）。
- **rds**：只有里面存的是 `data.frame` 时能直读（pyreadr，子进程隔离）。Seurat 的 S4 对象读不动，
  页面会给一行 `FindAllMarkers` + `write.csv` 的导出片段，导完把 csv 拖回来。

列名别名识别复用 `kegg_enrich_service.rows_from_table`，两家面板的 marker 表形状一致。

## 参数

| 控件 | 取值 | 说明 |
|---|---|---|
| 物种选择 | 9 物种 | 已构建 8 个（人/小鼠/大鼠/果蝇/斑马鱼/牛/犬/鸡）；猕猴无官方 GAF，选中报 503 |
| 功能选择 | BP / CC / MF / all | **all 是把三本体混排**，条目多的本体容易占榜 |
| 显示数目 | 10 | 图上取前 N 条（按 pvalue），超过 20 条要加高画布 |
| 颜色定义 | pvalue / p.adjust / qvalue | 颜色按 −log10(指标) 走三段渐变 |
| 大小定义 | Count / GeneRatio | 仅气泡图用 |
| X轴定义 | GeneRatio / Count | 条长/点位置 |

另有「marker 筛选」折叠块：log2FC 下限（默认 0.25）、padj 上限（默认 0.05）、每簇最多取 N、按簇筛选。

## 统计口径（与 clusterProfiler::enrichGO 对齐）

术语大小 10–500（`minGSSize` / `maxGSSize`）、超几何右尾 → pvalue、BH → p.adjust、
**Storey（λ=0.5）→ qvalue**、Count = k、GeneRatio = k/n、BgRatio = M/N、RichFactor = k/M。

背景 N = **所选本体内**保留术语的基因并集。选 BP 时不要把 MF 独有的基因算进背景，否则 N 虚高、p 偏保守。

## 图形设置

文本样式（字体、坐标字号、图例字号）/ 标题设置 / 图形设置 / 图形颜色 / 图形大小。
图形设置里这几项对应平台截图：

- **X轴标题**、**颜色图例名称**、**图形图例名称**：三处文字可改；改「X轴定义 / 颜色定义 / 大小定义」时
  会自动跟着换，手动改过之后就不再跟随（`S.auto` 三个开关）。
- **柱子宽度**（条带图的条高占比）、**标签字号**、**术语名截断**（默认 270px）。
- **排序方式**：默认 = 后端顺序（按 pvalue）；颜色 = 按颜色指标；数值 = 按 X 轴；大小 = 按 Count/GeneRatio。
  只改行顺序，不改变「前 N 条按 pvalue 取」的规则。颜色定义是 p.adjust 时，「颜色」与「默认」几乎一样，属正常。

## 三处口径提醒（都写进说明页了）

1. **all 会把三本体混排**。库里 BP 8364 / CC 1680 / MF 3269 条术语，条目多的本体容易挤满榜单。
   页面上会在芯片里标「图上 BP x / CC y / MF z」，某一类占 ≥70% 时状态栏直接说
   「基本是单一体本在占榜，按本体分开跑更看得清」。
2. **GO 是 DAG，不是通路表**。父子术语共享基因，显著项成串出现是同一条路径的不同层级，
   不是多个独立发现。写结果挑最具体的层级。
3. **不报组间差异**。这里只有「这批基因在该术语上是否过代表」，不含两组比较；
   要比处理组之间，请按簇/分组分别跑再自己比。

## 接口

- `GET  /api/goenrich/info` —— 物种、已构建库、术语数、rds 说明
- `GET  /api/goenrich/demo` —— 用真实 GO 术语造 8 簇 marker 表（1925 行）
- `POST /api/goenrich/enrich` —— `{table|markers, species, aspect, cluster, lfc, padjCut, topPerCluster}`
- `POST /api/goenrich/rds` —— 上传 rds，只认 data.frame

错误码：库未构建 → 503（带 `build_go_gene_background.py --only` 命令）；
基因一个都对不上 / 筛选后为空 → 400（文案说明符号写法、Ensembl 混淆、物种三项）。

## 文件

- `webapp/app/go_enrich_service.py` —— 复用 go_gene_service 的库与超几何，补 Storey q
- `webapp/app/api/go_enrich.py` —— 四个端点，已在 main.py 注册
- `webapp/static/tools/goenrich/goenrich_core.js` —— 气泡图 / 条带图（纯 SVG）
- `webapp/static/assets/tool_goenrich.js` —— 页面（三页签 + 两个图页签）
- 数据快照：`webapp/var/go_gene/{org}.json`，由 `scripts/build_go_gene_background.py` 生成
