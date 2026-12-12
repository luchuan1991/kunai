# 基因突变棒棒糖图（Lollipop plot）· 可编辑出图

一个基因一张图：底部是蛋白结构条（全长 + 结构域），上面每根棒棒糖是一个突变位点，
棒高 = 该位点突变例数，点色 = 突变类型。导 PNG/PDF/SVG/TIFF，另可导出位点汇总表。

## 打开方式

```
http://127.0.0.1:8000/#/tumor/tb-lollipop
```

入口：「科研作图 → 肿瘤生信 → 基因突变棒棒糖图」。首次打开自动载入 `demo.maf`（828 条记录 / 6 个基因）。

## 组成

| 文件 | 作用 |
|---|---|
| `webapp/static/assets/tool_lollipop.js` | 页面：MAF 解析、基因切换、样式 |
| `webapp/static/tools/lollipop/lollipop_core.js` | MAF 解析 + 位点聚合 + SVG 出图 |
| `webapp/app/lollipop_service.py` | 按基因查 UniProt 取结构域（带缓存） |
| `webapp/app/api/lollipop.py` | `/api/lollipop/info` `/api/lollipop/domains` |
| `webapp/app/data/domain_cache/` | 已查过的基因缓存（一个基因一个 json） |
| `webapp/static/tools/lollipop/demo.maf` | 示例 MAF |

## 输入

MAF（Tab 分隔），必须包含：`Hugo_Symbol`、`Start_Position`、`Variant_Classification`、`HGVSp_Short`。
其余列（Chromosome、Reference_Allele、Tumor_Seq_Allele1/2、HGVSp…）可有可无。

```
Hugo_Symbol  Chromosome  Start_Position  Variant_Classification  HGVSp_Short
TP53         chr17       7676564         Missense_Mutation       p.E11K
```

- 位置取自 **HGVSp_Short**（`p.E11K` → 11），不是 `Start_Position`（那是基因组坐标，无法直接换算到氨基酸）。
- `HGVSp_Short` 为空、或 `Variant_Classification` 是 Silent / Intron / UTR 的记录会被跳过，面板会报跳过条数。

## 分类口径

| Mutation_Class | 包含的 Variant_Classification |
|---|---|
| Missense | Missense_Mutation |
| Truncating | Nonsense_Mutation、Frame_Shift_Del/Ins、Splice_Site、Nonstop、Translation_Start_Site |
| Inframe | In_Frame_Del、In_Frame_Ins |
| Other（默认不进图） | Silent、Intron、3'UTR、5'UTR、RNA 等 |

同一位点有多个类别时按 **Truncating → Missense → Inframe** 从下往上堆叠，
棒高是累加值（截图里的例子：Missense 2 + Truncating 7 = 9）。鼠标悬停任一点可看累计到第几个。

## 结构域从哪来

按基因名查 UniProt（`gene_exact` + `organism_id:9606` + `reviewed:true`）：

1. 有 **DOMAIN** 就用 DOMAIN（位置与名字都来自 UniProt）；
2. DOMAIN 为空时退到 **REGION**，并滤掉 "Interaction with…" / "Disordered" / "Required for…"；
3. 都没有则画一条全长灰条，状态栏提示"无注释，降级为全长条"。

与 g3viz 的差别：g3viz 用 Pfam 家族短名（PSI-PBI、Pkinase、Pkinase_Tyr），UniProt 用
PROSITE/InterPro 命名（PI3K-ABD、PI3K/PI4K catalytic）。**位置基本一致，名字体系不同**，
写图注时要说明来源。

## 实测（demo.maf：828 条记录）

跳过 32 条（Silent 或无 HGVSp 位置），剩 6 个基因：

| 基因 | 突变数 | 位点数 | UniProt | 蛋白长 |
|---|---|---|---|---|
| PIK3CA | 355 | 48 | P42336 | 1068 aa |
| TP53 | 346 | 130 | P04637 | 393 aa |
| SPEN | 37 | 34 | Q96T58 | 3664 aa |
| BRCA2 | 25 | 25 | P51587 | 3418 aa |
| ATM | 21 | 19 | Q13315 | 3056 aa |
| TRRAP | 12 | 12 | Q9Y4A5 | 3859 aa |

PIK3CA 出图：Missense 338 / Inframe 15 / Truncating 2，热点集中在 p.1047（133 例）、
p.545（69 例）、p.542（44 例）——与 PIK3CA 的经典热点 H1047R / E545K / E542K 完全对上，
说明位置解析正确。结构域 5 段：PI3K-ABD(16–105)、PI3K-RBD(187–289)、C2 PI3K-type(330–487)、
PIK helical(517–694)、PI3K/PI4K catalytic(765–1051)。

## 已知限制

- **必须有 HGVSp_Short**。只有基因组坐标的 MAF 画不了（要 CDS 与蛋白序列逐位对照才能换算，本页不做）。
- **Silent 默认丢弃**。打开"保留 Other 类"会把它们画成灰点，但同一位点会与功能突变混在一起，一般不建议。
- **一个基因一张图**。要横向比较多基因热点，用瀑布图；这张图的价值在单基因的位点精细度。
- 结构域注释依赖联网查 UniProt。断网时只能命中 `domain_cache` 里已查过的基因。
- 长蛋白（BRCA2 3418 aa、SPEN 3664 aa）的位点会挤在很窄的区间里，必要时把图宽调到 1400+。
- 热点只代表"本队列里反复出现"，跨队列热点请对照 COSMIC / cBioPortal。

## 引用

结构域位置来自 UniProt，若发表涉及具体结构域边界，建议引：

> UniProt Consortium. UniProt: the Universal Protein Knowledgebase in 2023. *Nucleic Acids Res*
> 2023, 51(D1): D523–D531. PMID: 36408920 / DOI: 10.1093/nar/gkac1052
