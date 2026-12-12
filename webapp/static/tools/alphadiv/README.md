# α 多样性指数计算

卡片：微生物生信 → 多样性分析 → α 多样性指数计算（`mb-alpha-table`，tool `alphadiv`）

## 它做什么

输入一张 OTU × 样本计数矩阵，逐样本算 9 个指数，输出一张**矢量表**（不是图）。
画布里的表本身是 SVG，所以 PNG / PDF / SVG 导出都是清晰矢量，可以直接贴进附录。

## 表格列

| 列 | 定义 |
|---|---|
| 样本 | 列名 |
| 深度 | 该样本总读数 N |
| S.obs | 检出 OTU 数（count > 0） |
| S.chao1 | f2>0：S + f1²/(2f2)；f2=0：S + f1(f1−1)/2（偏差校正） |
| se.chao1 | f2>0：√[f2(0.5a² + a³ + 0.25a⁴)]，a = f1/f2；f2=0 用 Chao(1984) 的校正式 |
| S.ACE | S_abund + S_rare/C + f1·γ²/C，稀有 = count ≤ 10，C = 1 − f1/N_rare |
| se.ACE | √[S_rare(1−C)/C + f1·γ²/C] |
| Shannon | H = −Σp·ln p，再按所选底数换算（e / 2 / 10） |
| Gini-Simpson | 1 − Σp² |
| Pielou | H / ln S |
| Good's coverage | 1 − f1/N |

f1 = 恰好 1 条序列的 OTU 数，f2 = 恰好 2 条的 OTU 数。

## 两个显示细节

- **小数位**只作用于除 S.obs / 深度以外的列；**Good's coverage 固定 4 位**——
  它贴近 1，两位小数会把 0.9903 与 0.9949 都写成 0.99，看不出差别。
- **对数底数**只改 Shannon 的数值（单位 nats / bits / dits），三者的排序与显著性完全一致。
  **Pielou = H/ln S 与底数无关**，换底数它不动——说明页里写明了，避免被当成 bug。

## 口径提醒（都写进说明页）

- Chao1 / ACE 是**外推估计**，不是实测；深度低、单例多时远高于 S.obs，要连标准误一起报。
- 不同深度的样本，Chao1 不能直接比；要比先抽平到同一深度。
- Good's coverage < 0.95 通常说明深度不足（有的期刊要求 0.99）。
- 组间比较请用秩和检验（Mann-Whitney / Kruskal-Wallis），别把指数当正态变量做 t 检验。
- 用的是 **Gini-Simpson**（1−Σp²）而不是经典 Simpson（Σp²），所以「越大＝多样性越高」对所有列都成立。

## 数据质量检查

丰度逐列完全相同的样本会被数出来，写在状态栏（本项目的示例数据里就有 28 对：
`A_5` 与 `A_1` …，多半是复制粘贴贴了两遍）。这类重复不改变算法，但会让样本数虚高，
做组间检验时会把同一份数据当成两个独立样本。

## 与「α 多样性展示图」的关系

展示图（`mb-alpha-box`）用 `MBEngine.alpha` 算 5 个指数画箱线；本卡是 9 个指数 + 标准误的完整表，
两者公式一致（Shannon 都以自然对数为默认），只是本卡多给了 ACE、两个标准误和可切换的底数。

## 文件

- `webapp/static/tools/alphadiv/alphadiv_core.js` —— 指数计算 + 矢量表 + CSV
- `webapp/static/assets/tool_alphadiv.js` —— 三页签页面（参数选择 / 上传数据 / 说明）
- 示例数据复用 `tools/betatree/demo_data.json`（同一份 60 OTU × 56 样本）
- 无后端
