# Kaplan-Meier 生存曲线

科研作图 → 生存与预后。**一张表**：样本名 / 生存状态（0/1）/ 生存时间 / 分组变量。

## 做了什么

| 环节 | 做法 |
|---|---|
| KM 估计 | S(t) = Π(1 − d_i/n_i)，事件时点逐段下降；删失只在曲线上打「+」，不改变 S |
| 置信区间 | Greenwood 方差 + **log-log 变换**（同 R `survfit(conf.type="log-log")`），保证不越出 [0,1] |
| 检验 | log-rank（Mantel–Cox）；两组时另给 High vs Low 的 HR 与 95%CI（单变量 Cox） |
| 分组 | maxstat / 中位数 / 手动切点；分组列本身是文字（High/Low）时直接用它的水平 |
| 时间单位 | day → ÷30 换成月（平台口径），轴标题写 Months；month / year 不换算 |

## 本例（TCGA 结肠癌 632 例，剔除 1 例时间缺失 → 631 例）

事件 128 例（20.3%），随访最长 150 月。

| 分组方法 | 切点 | 分组 | 中位生存 | HR (95%CI) | log-rank p |
|---|---|---|---|---|---|
| maxstat | 1.74 | 257 / 374 | 63.7 月 / NR | 1.53 (1.08–2.17) | 0.019 |
| 中位数 | 1.43 | 315 / 316 | 68.2 月 / NR | 1.23 (0.87–1.74) | 0.25 |
| 手动 2.0 | 2.00 | 219 / 412 | 66.8 月 / 101.4 月 | 1.35 (0.94–1.93) | 0.12 |

**同一份数据，换一种切点就从 p=0.02 变成 p=0.25。** 这不是 bug，是「数据驱动切点」的固有代价——
maxstat 挑了让 χ² 最大的那个点，p 当然最小。原平台示例图用的是 maxstat，所以显示 p=0.02。

## 与 R / 平台的口径差异（写文章前必读）

1. **maxstat 的 p 未校正**。R `maxstat.test()` 会用 Lausen–Schumacher 近似给出「已校正切点搜索」的 p，
   通常比未校正值大不少（本例未校正 0.019；按 maxstat 的经验，校正后常在 0.05–0.15 之间，取决于
   候选切点数量）。本页给的是未校正值，与原平台图一致，但正文里必须注明「切点为数据驱动」，
   或者改用预先设定的切点（中位数 / 临床阈值）。
2. **切点位置与 R 可能差 1–2 例**。R 的 maxstat 用分数过程的条件方差标准化，与逐个切点算
   log-rank χ² 在边界上略有差别；本例给出 257/374，平台图为 259/373，差异来自这里，不是算法错。
3. **时间 ÷30 是平台约定**，不是「一个月 = 30.44 天」的精确换算。写方法段时说「以 30 天折合 1 个月」。
4. 状态列兼容 `0/1` 与 `Alive/Dead`；时间缺失或为负的行整行剔除（本例剔了 1 例）。

## 怎么读这张图

- 阶梯下落 = 该时点有事件；下落越陡说明当时在随访的人里事件占比越高
- 水平段 = 这段时间无事件
- 「+」= 删失（随访结束仍存活）
- 中位生存时间 = 曲线第一次跌破 0.5 的时点；若始终在 0.5 以上记 **NR**（not reached），
  要同时给出随访时间，否则读者无法判断「是真的好」还是「随访不够长」
- 尾部（本例 100 月以后）样本极少，置信区间很宽，不要对尾部位置过度解读

## 边界

- KM 是**单因素**分析：两组差异只说「与预后相关」，说「独立预后因素」必须做多因素 Cox
- 不校正混杂、不检验时依效应、不给 C-index
- 比例风险假设：两组曲线明显交叉时 HR 的解释失效，此时更适合用 RMST 或里程碑生存率
- 事件数太少（<20）时中位生存与尾部估计都不稳

## 实现

| 文件 | 作用 |
|---|---|
| `webapp/static/tools/km/km_core.js` | 解析 / KM 估计 / Greenwood CI / log-rank / maxstat / 单变量 Cox / SVG / CSV |
| `webapp/static/assets/tool_km.js` | 四页签：参数选择、上传数据、图形设置（7 分区）、说明 |
| `webapp/app/chart_catalog.py` | 图库条目 `km`（cat = surv，tool = km）——替换了原来调后端 std 模块的同名条目 |

## 方法学出处

- Kaplan EL, Meier P. Nonparametric estimation from incomplete observations. *J Am Stat Assoc* 1958;53:457–81.
- Mantel N. Evaluation of survival data and two new rank order statistics. *Cancer Chemother Rep* 1966;50:163–70.
- Lausen B, Schumacher M. Maximally selected rank statistics. *Biometrics* 1992;48:73–85.
- Greenwood M. The natural duration of cancer. *Rep Public Health Med Subj* 1926;33:1–26.
