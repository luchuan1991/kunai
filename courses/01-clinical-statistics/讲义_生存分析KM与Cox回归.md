# M1-1.2 生存分析：Kaplan–Meier 与 Cox 回归

> 适用层级：L0–L1。目标：独立绘制 KM 曲线、跑 Cox 多因素回归、产出"审稿人友好"的三线表。
> 对应平台 notebook：`02_Kaplan_Meier.ipynb` / `03_Cox比例风险模型.ipynb`；solution：sol14（生存分析）。

---

## 一、为什么医学研究离不开生存分析

临床结局常是**"是否发生 + 多久发生"**，且有人中途失访（删失）。普通 Logistic 回归只用"是否"，浪费时间信息且无法处理删失。生存分析同时利用**事件**与**时间**，是肿瘤/肾病预后的金标准方法。

核心概念：
- **生存函数** $S(t)=P(T>t)$：到时间 t 仍"未事件"的概率。
- **风险函数** $h(t)$：在 t 时刻"条件瞬时事件率"。
- **删失（censoring）**：随访结束时未发生事件 / 失访，记右删失。

---

## 二、Kaplan–Meier：非参数生存曲线

KM 用阶梯形估计 $S(t)$，不假设分布：

$$
\hat S(t)=\prod_{t_i\le t}\left(1-\frac{d_i}{n_i}\right)
$$

其中 $n_i$ 为 t_i 时刻处于风险的人数，$d_i$ 为该时刻事件数。

```python
from medstat.survival import kaplan_meier
km = kaplan_meier(
    time=df["follow_up_months"],
    event=df["progression"],     # 1=事件, 0=删失
    group=df["risk_strata"],     # 可分层画多条曲线
)
km.plot()                        # 阶梯曲线 + 置信带
logrank_p = km.logrank_test()    # 组间差异检验
```

**读图要点**：曲线分离越早、置信带不重叠，差异越可靠；务必标注中位生存时间与删失数。

---

## 三、Cox 比例风险模型：多因素量化

KM 只能看单因素分组；Cox 回归在控制混杂后量化每个变量的**风险比（HR）**：

$$
h(t|X)=h_0(t)\exp(\beta_1X_1+\cdots+\beta_pX_p)
$$

- $h_0(t)$：基线风险（不估计具体形状，半参数）。
- $\exp(\beta_j)$：HR。HR>1 表示该因素升高风险；HR<1 为保护因素。
- 不假设生存分布，但**要求比例风险假设**（HR 不随时间变）。

```python
from medstat.survival import cox_ph
model = cox_ph(
    formula="follow_up_months ~ age + egfr + proteinuria + stage",
    event="progression", data=df,
)
model.check_ph()                 # 检验比例风险假设（Schoenfeld 残差）
hr_table = model.summary()       # 含 HR, 95%CI, p
hr_table.to_latex("cox_table.tex")
```

**产出三线表**（审稿人标准格式）：

| 变量 | HR | 95% CI | p |
|------|----|--------|---|
| age (每 10 岁) | 1.32 | 1.11–1.57 | 0.002 |
| eGFR (每 10) | 0.84 | 0.73–0.96 | 0.011 |
| stage III vs I | 2.10 | 1.40–3.15 | <0.001 |

---

## 四、三个必踩的坑（Cox 篇）

1. **比例风险假设不成立**：若 `check_ph()` p<0.05，需改用分层 Cox / 时变协变量 / 加速失效时间模型（AFT）。
2. **共线性**：age 与 stage 高度相关时 HR 不稳 → 先算 VIF，剔除冗余。
3. **事件数不足（EPV 法则）**：每个协变量至少需要 10 个事件（EPV≥10）。100 个事件最多进 10 个变量，否则过拟合。样本量不足时改用 LASSO-Cox（见 1.3 章 / sol41）。

---

## 五、公开数据集实操（SEER）

SEER*Stat 提供公开癌症生存数据。取乳腺癌子集：随访时间、生存状态、年龄、分期、分级。

流程：SEER 提取 CSV → 定义 `time`/`event` → KM 看分期差异 → Cox 多因素 → 出三线表。

> 红线：SEER 为公开数据，可直接教学；真实患者随访数据须 IRB 审批 + 去标识化。

---

## 六、衔接

- 本章 Cox 三线表 + 后续 LASSO/Nomogram（1.3）即构成完整预测模型。
- KM 的"分层差异"是 M4 多模态融合里验证"加一个模态是否增量价值"的对照基线。
- 时间依赖 AUC / Uno's estimator（见 1.4）才是评价动态预后的正确指标，别用普通 AUC 套生存数据。

---

## 七、小结

KM 回答"两组生存是否不同"，Cox 回答"校正混杂后每个因素的风险多大"。两者配合 + 严格的比例风险假设检验 + EPV 样本量控制，是临床预后研究的"方法学金三角"。
