# DCA 曲线（自动建模，`dca_logit` / `tool_dcalogit`）

首列结局 + 若干特征 → 自动拟合 1~k 个 logistic 模型 → 各模型的净获益曲线 + All / None。

## 与「DCA 曲线（自定义模型）」的区别

| | DCA 曲线（自定义模型，`dca_custom`） | DCA 曲线（自动建模，本卡片） |
|---|---|---|
| 输入 | 首列结局 + 各模型**已算好**的预测概率 | 首列结局 + **原始特征** |
| 模型 | 用户自己在外部拟合 | 工具内拟合 logistic 回归，按模型数递减变量 |
| 适用 | 已有多个模型的预测值，想并列比较 | 只有原始数据，想直接从特征出 DCA |

## 建模口径

- 结局列优先认 `status` / `outcome` / `y`，否则取第一列；只接受 0/1；
- 特征全部 z-score 标准化后再进设计矩阵（ANLN 到 14、GPR182 只有 0.3，不标准会让 IRLS 走得很慢）；
- IRLS 求解，收敛阈值 1e-9，对角加 1e-8 ridge；
- **模型数 k**：模型1 用全部特征，模型2 用前 k−1 个，依此类推——所以变量越多的模型排得越前；
- 净获益 `NB = TP/n − FP/n × pt/(1−pt)`，All = `prev − (1−prev)·w`，None 恒为 0。

## 实测（示例 = 232 例，阳性 43，患病率 18.5%，4 个基因）

| 模型 | 变量 | AUC |
|---|---|---|
| model1 | ANLN + CENPA + GPR182 + BCO2 | 0.780 |
| model2 | ANLN + CENPA + GPR182 | 0.780 |
| model3 | ANLN + CENPA | 0.760 |
| model4 | ANLN | 0.738 |

与 statsmodels（Logit，ML）逐位一致：

- AUC 0.7799、系数 `[-1.7715, 0.5147, 0.2626, -0.3168, -0.3678]` 完全相同；
- pt=0.20 时 TP=27、FP=41 → NB = 0.0722，与手算一致；
- pt=0.05 / 0.1 / 0.3 / 0.5 处 NB = 0.1397 / 0.1097 / 0.0333 / 0.0000，全部吻合；
- All 线在 0.05 / 0.2 / 0.5 处 = 0.1425 / −0.0183 / −0.6293，与公式一致；
- 4 个模型拟合 + 99 个阈值计算共 21 ms。

## 纵轴与截断

pt→1 时 `pt/(1−pt)` 冲到几十，All 线在 0.9 处是 **−7.15**。直接纳入 y 轴会把整张图压成一条直线，所以：

- 阈值默认只画到 **0.90**（可调 0.5–0.99）；
- y 轴下限至少给到 **−0.1**；
- 超出范围的段落**断开**而不是画到边界，避免误读成"净获益触底后持平"。

## 已知限制

1. 在建模集上直接算净获益，**没有交叉验证或 bootstrap 校正**，曲线偏乐观；正式发表应报告校正后的曲线；
2. 只支持 logistic（二分类结局），不做生存 DCA、不做竞争风险；
3. 每个模型都是全变量直接进，不做逐步筛选或正则化；特征共线时系数不稳（会自适应 ridge，但结论要谨慎）；
4. 缺测按完整病例剔除，没有插补；
5. 模型数只能从后往前删特征，不能指定任意子集。

## 踩过的坑

- **全局名冲突**：现有 `dca_custom` 的模块占用了 `root.DCA` 与 `root.DCAF`，本工具最初也叫 `root.DCA`，加载顺序在后会直接覆盖，导致旧卡片报错。改名 `root.DCAL` / `root.DCALFIG`；
- **y 轴下限太浅**：一开始下限跟着模型曲线走（−0.005），All 线在 0.25 就撞到底边断开，看着像画错了。固定给到 −0.1 之后才正常；
- **下限取 −0.105 会多出一格**：nice 刻度把 lfloor 到 −0.2，整张图又空了一半；改成 −0.098 才落回 −0.1；
- **示例数据带表头**：生成 demo 时第一行是列名，直接 `float()` 会炸，要单独放回第一行。

## 文件

- `webapp/static/tools/dcalogit/dca_logit_core.js` — 解析 / logistic IRLS / 净获益 / AUC
- `webapp/static/tools/dcalogit/dca_logit_fig.js` — 曲线与坐标轴（纯 SVG，超范围断开）
- `webapp/static/tools/dcalogit/demo_data.json` — 232 例 × 4 基因
- `webapp/static/assets/tool_dcalogit.js` — 三页签卡片
- 注册：`app/chart_catalog.py` 的 `C("dca_logit", ...)`（cat=model、tool=dcalogit、thumb=line）；`static/index.html` 三行脚本

## 出处

- Vickers AJ, Elkin EB. Decision curve analysis. *Med Decis Making* 2006, 26(6):565–574. PMID:17099194
- Vickers AJ, van Calster B, Steyerberg EW. Net benefit approaches. *BMJ* 2016, 352:i6. PMID:26785753
