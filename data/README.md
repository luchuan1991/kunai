# data/ 数据目录约定

数据文件本身**不进 git**（`.gitignore` 的 `data/*`），只有本文件和 `MANIFEST.csv` 受跟踪。
`MANIFEST.csv` 是 data/ 的事实源：每个文件的大小、SHA256、所属领域、被哪些代码按文件名读取、与谁内容重复。

## 常用命令

```powershell
python tools/data_manifest.py           # 重新生成清单（增删、改动数据后运行）
python tools/data_manifest.py --check   # 门禁：代码在用的数据文件必须存在
```

`scripts\gate.ps1` 已包含 `--check`。

## 清单字段

| 字段 | 含义 |
|---|---|
| `path` | 相对 `data/` 的路径 |
| `domain` | 一级子目录名；直接放在根目录的为 `(root)` |
| `bytes` / `sha256` | 大小与内容哈希，用于复现核对和去重 |
| `ref_count` / `referenced_by` | 受跟踪代码里按文件名出现的位置（按文件名匹配，同名文件共享引用，偏保守） |
| `dup_of` | 内容与哪个更早的文件完全相同；空表示唯一 |

## 规则

1. **路径从 `kunai_paths.data_dir()` 取**，不写盘符；可用 `KUNAI_DATA_DIR` 覆盖。
2. **新数据放进领域子目录**（见下文「目录」），不要再往根目录丢文件。
3. **不要提交含直接标识符的数据**（姓名、身份证、住院号、手机号）。示例数据须为去标识化或合成数据。
4. **改名或搬动前先查 `referenced_by`**：被引用的文件要同时改调用方，改完跑 `--check`。
5. `_derived/`、`_outputs/`、`processed/` 是运行产物，不登记、可重建。

## 目录（2026-12-13 按分析类型分目录）

根目录原有的 741 个散放文件已全部搬进下列子目录，调用方路径同步改写（287 个代码文件）。
原有子目录（`clinical/`、`stats/`、`structured/`、`herb/`、`heritage/`、`TCMSP中药网络药理学资料/` 等）保持不动。

| 目录 | 内容 |
|---|---|
| `group_compare/` | 方差分析、事后检验、两组/配对检验、显著性标识、三线表 |
| `regression/` | 线性/多项式/分段/分位数回归、RCS 样条、GEE、中介效应、剂量-反应 |
| `prediction_model/` | ROC/PR/DCA/校准曲线、列线图、森林图、机器学习模型、SHAP、LASSO |
| `survival/` | 生存曲线、KM、COX、累计发生率、C-index、泳道图 |
| `correlation_network/` | 相关性热图/网络、Mantel、关联图、PPI、共现网络、互作热图 |
| `dimred_cluster/` | PCA、PLS-DA、MDS、O2PLS、K-means/SOM/Mfuzz 等聚类 |
| `enrichment/` | GO/KEGG/DO 富集、GSEA、GSVA、KSEA |
| `differential/` | limma、edgeR/DESeq2、火山图 |
| `omics/` | 单细胞、表达谱注释、TPM 转换、曼哈顿/SNP、WGCNA、基因突变 |
| `microbiome/` | α/β 多样性、OTU、PCoA/NMDS、LEfSe、CCA/RDA、进化树、中性群落模型 |
| `venn/` | 各类韦恩图、UpSet |
| `data_prep/` | 缺失值、归一化、去重、长宽转换、z-score |
| `tcm/` | 病案库、方剂、中药成分/靶点查询器、TcmHeritage |
| `charts/<类型>/` | 纯作图示例：`bar`、`box_violin`、`scatter_line`、`heatmap`、`pie`、`flow`、`radar_polar`、`map`、`dynamic`、`3d` |
| `misc/` | 无法从文件名判断用途的（UUID 命名表、PDF、安装包等），待人工归类 |
| `_scripts/` | 原先混在 data/ 里的脚本与 HTML 模板（多数写死 `D:/kunai_npu/`，已失效，待评估） |
| `_scratch/` | `_` 开头的调试散件、`*_sample.json` |

归类按文件名关键词，先命中先得；个别文件可能落在相邻类别（如「热图泳道图」在 `survival/`）。挪动时照规则 4 办。

## 现状（2026-12-13）

- 登记 1060 个文件；其中 402 个被代码引用；根目录不再有数据文件。
- 46 个文件与其他文件内容完全相同（`dup_of` 非空）。

后续：去重、清理无引用文件、`misc/` 人工归类，每一批都以 `--check` 通过为准。
