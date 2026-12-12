# KSEA 激酶富集 · 可编辑出图

对磷酸化蛋白质组结果做激酶-底物富集（KSEA），推断哪些上游激酶的活性在两组间升高或受抑制，
出横向条形图，可改样式、导出 PNG/PDF/SVG/TIFF，另可导出激酶打分表与激酶-底物连接表。

## 打开方式

界面已并入平台页面（不再是独立 HTML），入口为「科研作图 → 蛋白·代谢·基因组 → 蛋白组 → KSEA 激酶富集」卡片：

```
http://127.0.0.1:8000/#/om/prot-ksea
```

首次打开会自动载入 `static/tools/ksea/demo.csv`（200 条真实磷酸化位点）并跑一次。

## 组成

| 文件 | 作用 |
|---|---|
| `webapp/static/assets/tool_ksea.js` | 页面：数据录入、参数下发、结果表 |
| `webapp/static/tools/ksea/ksea_core.js` | SVG 出图（纯函数，可 node 复用）+ 结果 CSV |
| `webapp/app/ksea_service.py` | 底物库索引 + KSEA 打分 |
| `webapp/app/api/ksea.py` | `/api/ksea/info` `/api/ksea/scores` `/api/ksea/demo` |
| `webapp/app/data/ksea_ks_substrate.csv.gz` | 底物库快照（240,731 条，压缩后 3.2 MB） |
| `webapp/static/tools/ksea/demo.csv` | 示例输入 |
| `scripts/ksea_local.py` | 同口径的离线版（不依赖 webapp，可直接出图） |

## 输入

6 列，顺序不能错：

```
Protein    Gene    Peptide    Residue.Both    p    FC
A1L390     PLEKHG3 IWEGMESSGGSPGK  S827        0.00166268  0.534067
```

- **Gene** 必须是 HGNC symbol（不是 UniProt 名），否则匹配不上底物库。
- **Residue.Both** 写成 `S123`，一个肽段命中多个位点时用分号连写 `S123;T127`，后端会拆行。
- **FC** 是倍数变化（对照作分母），可以 < 1；内部取 `log2(|FC|)`，所以 0.5 等价于 −1。
- 支持粘贴（Tab 或逗号分隔）、拖入 CSV/TSV/TXT/XLSX。

## 统计口径

对齐 R 包 `KSEAapp::KSEA.Scores`（Casado et al. 2013 *Sci Signal* 6:rs6）：

```
mS      = 该激酶匹配到的底物位点 log2FC 均值
m       = 底物位点数
μ, σ    = 全部输入位点的 log2FC 均值与样本标准差（ddof=1）
Enrich  = mS / |μ|
z       = (mS − μ)·√m / σ
p       = Φ(−|z|)          单尾
FDR     = Benjamini–Hochberg
```

- 位点匹配用 (Gene, 位点) **精确匹配**，基因名统一转大写。
- 同一 (激酶, 底物, 位点, 来源) 出现多次时，先取 log2FC 均值再计数，避免 PSP 与 NetworKIN 双计数。
- 底物库选项：`PSP+NK` 用全部实验证据 + NetworKIN 预测（阈值可调）；`PSP` 只用实验证据。
  2026 年快照里 PSP 9,739 条、NetworKIN 230,992 条，合 39,958 个唯一位点、395 个激酶。

## 实测（demo.csv：200 条位点 / 172 个基因）

| 指标 | 值 |
|---|---|
| 匹配到底物库的位点 | 121 / 216（56%） |
| 匹配到的激酶 | 116 个，其中 m ≥ 5 的 10 个 |
| 平均 log2FC / sd | −0.55 / 0.83 |

| 激酶 | m | mS | z | p | FDR |
|---|---|---|---|---|---|
| IKBKB | 5 | −0.05 | 1.36 | 0.087 | 0.294 |
| CSNK2A1 | 13 | −0.33 | 0.98 | 0.165 | 0.328 |
| CDK1 | 18 | −0.77 | −1.12 | 0.132 | 0.314 |
| NEK2 | 12 | −1.04 | −2.02 | 0.022 | 0.235 |
| AURKA | 14 | −1.02 | −2.10 | 0.018 | 0.235 |

**只有 4 个激酶 p < 0.05（AURKC、CDK2、NEK2、AURKA），FDR 最小 0.235，没有一个通过 FDR 0.05。**
这一批数据只够看方向（Aurora / Nek2 / CDK 家族底物整体下调），不足以宣称"某个激酶被显著抑制"。

## 与参考实现的差异

同一批数据在 R KSEAapp 里能画出 20 个激酶、z 跨 −5.3 ~ +2.9，本地只能画出 10 个、z 跨 −2.1 ~ +1.4。原因有三条，按影响排序：

1. **底物库版本**：本地用的是 KSEAapp 仓库的 2016-07 快照（PSP 仅 9,739 条，覆盖 2,204 个底物基因）。
   平台大概率用了更新的 PSP 全库（约 3.5 万条）。PSP 部分越大，每个激酶凑到的底物越多、`√m` 越大、z 越极端。
2. **匹配率**：本批 216 个位点里有 95 个（44%）在 2016 库里查不到，这些位点对任何激酶都不贡献。
3. **平台可能用基因层面而非位点层面匹配**（PRKACA 在库里有 1,986 条底物，与输入基因交集 46 个，
   但位点级只命中 1 个）。若确实如此，`m` 会被系统性放大，这与平台图中 MAPK11/13/14 三条等长的现象吻合。

结论：**本页与平台不是同一份注释库，数值不可直接互换**。要复现平台那张图，需要把
`webapp/app/data/ksea_ks_substrate.csv.gz` 换成平台所用的 PSP 版本（列名保持 14 列不变即可直接替换，
`ksea_service.py` 无需改代码）。趋势方向（Aurora/CDK/Nek2 下调、CSNK2A1 偏上调）两边一致。

## 已知限制

- 底物库是 2016 年快照，2020 年后的新位点会漏检；报告里要写明快照年份。
- KSEA 的 z 依赖 `√m`：m 小的激酶容易给出大幅值。默认 `最小底物数 = 5` 就是压这个噪声，
  不要为了多出几条把它调到 2–3。
- z 只能说明"底物被磷酸化得更多/更少"，不等于激酶蛋白量、也不等于直接酶活；
  要下"激酶被激活"的结论，需 WB 或激酶活性实验佐证。
- 单次输入上限 20,000 行；超过请先按 p 值或 FC 过滤。

## 引用

> Casado P, Rodriguez-Prados JC, Cosulich SC, et al. Kinase-substrate enrichment analysis provides
> insights into the heterogeneity of signaling pathway activation in leukaemia cells.
> *Sci Signal* 2013, 6(268): rs6. PMID: 23532336 / DOI: 10.1126/scisignal.2003573
