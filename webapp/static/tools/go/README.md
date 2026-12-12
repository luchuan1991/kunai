# GO 富集 · 页面内工具

输入 UniProt accession 列表，映射到 GO 术语后做超几何检验 + BH，出柱状 / 气泡 / 网络 / 圈四张图。
界面在平台页面内（`#/om/prot-go`），不是独立 HTML。

## 打开方式

「科研作图 → 组学分析 → 蛋白组 → GO 富集」卡片，或直接访问 `http://127.0.0.1:8000/#/om/prot-go`。

首次需要生成背景快照：

```
python scripts/build_go_background.py                  # 默认人
python scripts/build_go_background.py --species mmu    # 其他物种（会自动下载对应 GAF）
```

## 组成

| 文件 | 作用 |
|---|---|
| `webapp/static/assets/tool_go.js` | 页面模块（页签、参数、结果表、四图切换） |
| `webapp/static/tools/kegg/kegg_core.js` | 四种图的 SVG 渲染（与 KEGG 共用，`unitLabel` 控制圈图中心文字） |
| `webapp/app/go_service.py` | 读快照 + 富集计算（复用 kegg_service 的超几何与 BH） |
| `webapp/app/api/go.py` | `/api/go/info` `/api/go/enrich` `/api/go/demo` |
| `scripts/build_go_background.py` | 从 GO Consortium 的 GAF + go-basic.obo 生成快照 |
| `webapp/var/go/hsa.json` | 人：17844 个术语 / 19795 个基因 / 3.4 MB |

## 口径

- **背景 N** = 该物种所有被 GO 注释过的基因数（人 19795）。
- **每个术语 M** = 该术语注释到的基因数；**k** = 输入 ∩ M；**p** = 超几何右尾。
- **BH** 在全部参与检验的术语上做（按 BP/CC/MF 过滤后再校正，与"分开做"的常见做法一致）。
- 构建快照时**剔除带 NOT 的注释**（"不参与"不能当"参与"）；同一条目去掉 isoform 后缀。
- GO 的层级继承已包含在 goa 文件里，不再沿 DAG 二次传播。

## 实测（示例：35 个糖酵解相关基因）

| GO | 术语 | 类 | 命中/大小 | RichFactor | padj |
|---|---|---|---|---|---|
| GO:0006096 | glycolytic process | BP | 35/35 | 1.00 | 1.0e-108 |
| GO:0061621 | canonical glycolysis | BP | 23/25 | 0.92 | 1.1e-63 |
| GO:0006094 | gluconeogenesis | BP | 19/41 | 0.46 | 2.1e-42 |
| GO:0006000 | fructose metabolic process | BP | 7/10 | 0.70 | 2.0e-16 |

人：背景 19795 基因、17844 术语；示例输入 35/35 映射成功，命中 305 个术语（全部类）、127 个（仅 BP）。

## 限制

- 目前只落地了人（hsa）。其他 8 个物种在下拉里显示「（未构建）」，需运行构建脚本后刷新。
- 输入的 UniProt 版本若太旧（条目已 deleted），会映射不上——面板会报未映射条数。
- GO 术语存在父子关系，显著项常成串出现，不是独立发现；写文章时按层级挑代表术语。
