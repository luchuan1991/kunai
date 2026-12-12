# 校准曲线（Calibration curve）

科研作图 → 统计与模型。**一张表**：样本 / 时间 / 结局 / 若干自变量。

两种模型，同一套画法：

| 模型 | 横轴 | 纵轴（观测值） |
|---|---|---|
| Cox | 该时点的预测生存概率 S(t\|x) | 该箱内 KM 估计的生存率（log-log 95%CI） |
| Logistic | 预测事件概率 | 该箱内实际事件比例（Wilson 95%CI） |

## 算法

1. 用全部自变量拟合模型（Cox：Breslow 偏似然；Logistic：IRLS；都先 z-score 标准化 + 步长折半）
2. 逐样本算预测概率（Cox 需要 Breslow 基线风险 H0(t)）
3. 按预测值排序切成 4–10 箱（箱数 = 组内样本 / 每箱样本数，夹在 4–10）
4. 每箱取「平均预测」与「观测值」，画出点 + 误差棒 + 连线
5. 可选 bootstrap：有放回抽样 → 重拟合 → **用新模型给原样本打分并重新分箱** → 按原样本算观测，B 次平均

## 本数据（veteran 肺癌队列 137 例，128 事件）

随访 1–999 天（≤2.74 年），KM：0.5 年 22.2%、1 年 9.0%、2 年 1.8%、3 年 0。

Cox 系数（与 statsmodels PHReg 逐位一致）：riskScore −0.085(HR 0.92)、karno −0.033(0.97)、
diagtime −0.003(1.00)、age −0.006(0.99)、prior=10 +0.079(1.08)、trt=2 +0.266(1.30)、
celltype smallcell 0.984(2.67) / adeno 1.281(3.60) / large 0.362(1.44)。

- **1 年**：平均预测 0.098 vs KM 0.090 —— 整体校准良好
- **0.5 年**：预测 0–0.78，分箱后沿对角线走（trt 两组分开看，2 组在高分端低估风险）
- **3 年**：超出随访上限，预测全部塌到 0，状态栏报警

**为什么 1 年的点挤在左下角**：KM(1y)=9%，绝大多数病人的预测生存率都 <0.05，
坐标范围由数据决定，所以曲线贴着 x 轴。这是病例构成（晚期肺癌），不是画错。
想看展开的形状就把时点改成 0.5 年。

## 两个容易搞错的点

1. **校准 ≠ 区分度**。AUC 高只说明排得开，不代表概率说得准。两者都要报。
2. **这条是 apparent 曲线**，同批数据拟合又评估，天然乐观。bootstrap 曲线才是「换一批样本还准不准」的近似，
   但与 rms 的 optimism 校正不完全等价（rms 用 bootstrap 估乐观度再扣减，这里是对重采样曲线取平均）。
   要严格复现请回 R：`calibrate(fit, method="boot", B=1000, m=<每箱样本数>)`。

## 边界

- 内部校准（表观）+ 内部验证（bootstrap）都**不能替代外部验证**——真正的校准证据来自独立队列。
- 事件数太少时每箱的观测值极不稳定，误差棒会很宽；EPV<10 的模型曲线更是随机噪声。
- 文字型自变量自动做哑变量，参照水平取首次出现的值；方法段要写明参照。
- 时点必须落在随访范围内，否则等于外推。
- Logistic 模式下若事件率极高（如本例 93%），预测概率会挤在 0.8–1.0，曲线看不出形状——
  这本身说明该数据不适合做二分类概率预测。

## 实现

| 文件 | 作用 |
|---|---|
| `webapp/static/tools/calcurve/calcurve_core.js` | 解析 / Cox / Logistic / 分箱 / 观测 CI / bootstrap / SVG / CSV |
| `webapp/static/assets/tool_calcurve.js` | 四页签：参数选择、上传数据、图形设置（6 分区）、说明 |
| `webapp/app/chart_catalog.py` | 图库条目 `calibration`（cat = model，tool = calcurve）——替换了原来调后端 std 模块的同名条目 |

## 方法学出处

- Harrell FE. *Regression Modeling Strategies*, 2nd ed. Springer, 2015（rms::calibrate）。
- Van Calster B, McLernon DJ, van Smeden M, et al. Calibration: the Achilles heel of predictive analytics. *BMC Med* 2019;17:230.
- Collins GS, Moons KGM, Dhiman P, et al. TRIPOD+AI statement. *BMJ* 2024;385:e078378.
- Wilson EB. Probable inference… *J Am Stat Assoc* 1927;22:209–12（Wilson 区间）。
