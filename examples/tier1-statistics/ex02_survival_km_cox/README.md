# ex02 · 生存分析：KM 曲线 + Log-rank + Cox 回归

## 目的
手写 Kaplan–Meier 估计量与 Log-rank 检验（纯 numpy，不依赖 lifelines），并用 statsmodels 跑 Cox 比例风险回归得到校正风险比 aHR。

## 运行
```bash
python run.py
```
输出：`output/km_curve.png`（KM 曲线）、`output/cox_summary.txt`（Cox 摘要）。

## 学到的
- KM 估计量的逐步乘积公式与删失处理
- Log-rank 检验的「观察 vs 期望」事件数
- Cox 回归 aHR 与 95% 置信区间的解读

## 映射平台资产
- 包 `medstat` 模块 `10_survival_analysis` / `11_cox_confounding`
- 课程 M1 章节 1.2；方案 sol14 / sol39

## 注意
手写 KM 用于教学演示；生产论文请用 lifelines / statsmodels 并报告删失比例。
