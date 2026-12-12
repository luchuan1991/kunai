# meduncertainty — 医学不确定性量化工具箱

> 给临床预测模型加上"置信度"，支撑**"不确定就转人工"**的可靠决策闭环。
> 对应资产库第十六（校准）、六十八 / 七十九（保形）、七十八（EDL）章。

医学 AI 模型不仅需要"准"，更需要"知道自己不准"。本包四大支柱覆盖
从**概率再校准**、**统计保证的预测集/区间**、**单次前向的不确定性估计**
到**经典贝叶斯集成**的完整工具链，全部以 numpy/scipy 为内核，torch 仅作
可选依赖。

---

## 安装

```bash
cd packages/meduncertainty
pip install -e .                 # 核心（numpy/scipy/sklearn）
pip install -e ".[torch,plot]"  # + 训练 EDL 损失层 + 绘图
pip install -e ".[dev]"         # + pytest / ruff
```

---

## 四大支柱与 API

| 模块 | 函数 | 功能 | 关键产出 |
|------|------|------|---------|
| **EDL** (`edl.py`) | `edl_predict` | Dirichlet 证据深度学习，单次前向得概率+不确定性 | `(prob, u)` |
| | `edl_uncertainty_decompose` | 总 / 随机(aleatoric) / 认知(epistemic) 分解 | `(total, alea, epi)` |
| | `edl_loss` | Bayes 风险 + 证据正则训练损失（numpy） | 标量 loss |
| **保形** (`conformal.py`) | `conformal_prediction` | 分类 split CP（有限样本覆盖保证） | 预测集 |
| | `conformal_prediction_class_conditional` | 类别条件 CP（处理不平衡） | 预测集 |
| | `conformal_regression` | 回归 CP（预测区间） | `(n,2)` 区间 |
| | `conformal_regression_adaptive` / `residual_scale_knn` | 自适应（局部）保形回归 / kNN 局部尺度 | `(n,2)` / `(n,)` |
| **校准** (`calibration.py`) | `temperature_scaling` / `apply_temperature` | 温度缩放校准 | `T`、校准概率 |
| | `platt_scaling` / `apply_platt` | 二分类 Platt 缩放 | `(a,b)` |
| | `expected_calibration_error` / `maximum_calibration_error` | ECE / MCE | 标量 |
| | `brier_score` | 多类 Brier 误差 | 标量 |
| | `reliability_diagram` | 可靠性图数据 | `(conf, acc, counts)` |
| **贝叶斯** (`bayesian.py`) | `ensemble_uncertainty` | Deep Ensembles 方差/熵分解 | dict |
| | `mc_dropout_uncertainty` | MC Dropout 认知/随机分解 | dict |
| **指标** (`metrics.py`) | `evaluate_classification_cp` / `evaluate_regression_cp` / `evaluate_ood` | 一键评估报告（覆盖/OOD） | dict |
| **OOD 检测** (`ood.py`) | `ood_score_edl` / `ood_score_edl_epistemic` / `ood_score_entropy` / `ood_score_mutual_information` | OOD 分数（越高越 OOD） | `(n,)` |
| | `suggest_ood_threshold` / `ood_classify` / `ood_roc` / `ood_evaluate` | 阈值建议 / ROC / AUROC / PR-AUC | float / dict |
| | `combine_ood_scores` | 多方法 OOD 分数融合（zscore/rank/max） | `(n,)` |
| **可视化** (`plot.py`) | `plot_reliability_diagram` / `plot_uncertainty_distribution` / `plot_ood_roc` | 可靠性图 / OOD 分布 / ROC（返回 Figure） | matplotlib Figure |
| **验收报告** (`report.py`) | `acceptance_report` / `save_report_pdf` | 指标汇总 / 多页 PDF（指标+图） | dict / PDF |
| **临床决策** (`clinical.py`) | `selective_risk_coverage` / `selective_error_at_coverage` | 风险-覆盖（selective prediction）曲线 | dict(数组) / float |
| | `recommend_referral` | 给定风险容忍推荐最大自动判读比例+阈值 | dict |
| | `evaluate_referral` / `apply_referral` | 转诊方案指标 / 逐样本动作(auto/refer) | dict / (actions,preds) |
| | `selective_risk_coverage_regression` / `recommend_referral_regression` | 回归风险-覆盖 / 给定最大误差推荐比例+阈值 | dict(数组) / dict |
| | `evaluate_referral_regression` / `apply_referral_regression` | 回归转诊指标 / 逐样本动作 | dict / (actions,preds) |
| | `uncertainty_from_interval_width` | 保形区间宽度 → 不确定性信号 | `(n,)` |
| | `recommend_referral_from_scores` | 融合多路不确定性后直接驱动转诊 | dict |

---

## 数学原理（要点）

### 1. EDL 证据深度学习（Sensoy et al., 2018, AAAI）
用 Dirichlet 分布替代 softmax：
```
e   = softplus(logits)        # 证据量（非负）
α_k = e_k + 1                 # Dirichlet 参数
p_k = α_k / Σα                # 预测概率
u   = K / Σα                  # 总不确定性（证据越少越大）
```
不确定性分解：
```
U_aleatoric = Σ_k p_k·(ψ(S) − ψ(α_k))      # 期望熵（数据噪声）
U_epistemic = H(E[p]) − U_aleatoric         # 认知（模型知识缺口）
```
训练损失：`L = Σ_k ((α_k − o_k)/S)² + λ·KL(Dir(α)‖Dir(1))`，正则项迫使模型
在不确定时降低证据（→ 高 u）。

### 2. 保形预测（Vovk et al. 2005; Lei et al. 2018, JRSSB）
交换性假设下，split conformal 给出**边际覆盖保证** `P(Y∈C(X)) ≥ 1−α`。
校正分位数 `q = Quantile_{(1−α)(1+1/n)}`，预测集 `{k : 1−p_k ≤ q}`。
类别条件版本逐类计算 q，把覆盖保证下放到每一类——医学阳性样本稀有
时避免"整体达标、少数类漏诊"。

### 3. 概率校准（Guo et al. 2017, ICML）
现代网络常过度自信。温度缩放 `p = softmax(z/T)` 在验证集最小化 NLL
求得 T（T>1 缓解过度自信），**不损失准确率**地修正校准。ECE 衡量
"平均 |准确率 − 置信度|"。

### 4. 分布外 (OOD) 检测（Hendrycks & Gimpel 2017; Sensoy 2018）
部署时模型必遇训练分布外的输入（罕见病、低质量影像、非目标人群）。
EDL 的总不确定性 `u = K/S` 天然可作 OOD 判据——OOD 样本证据稀薄、
`u` 趋近 1；认知不确定性 `U_epistemic` 对分布偏移更敏感。给定 ID 验证
集分数，取 `(1 − target_fpr)` 分位作阈值即可控误警率；用
ROC / AUROC / PR-AUC 量化区分能力。同理预测熵、最大概率负值、MC Dropout
互信息均可作分数。

### 5. 临床转诊闭环——风险-覆盖（selective prediction）
部署阈值必须可审计。把任意不确定性分数 `u`（EDL u、MC Dropout 互信息、
OOD 分数等）按升序排列，前 `k` 个"最确定"样本自动判读、其余转人工。随
自动判读比例（coverage = k/n）上升，自动判读子集的错误率（selective
risk）也随之上升——这条**风险-覆盖曲线**量化了"越省人工、越高风险"的
权衡（Geifman & El-Yaniv 2017）。给定临床可容忍的"自信但错"比例
`max_risk`，`recommend_referral` 反解出最大可自动判读比例与对应阈值；
`evaluate_referral` 给出转人工率、自动判读子集准确率，以及最危险的
`unsafe_auto_rate`（自信却判错的样本占全体比例，直接对应漏诊风险）。

回归（连续结局）同理：把"错误率"替换为"误差幅度"（MAE/MSE/RMSE），
`recommend_referral_regression` 给定最大可容忍误差反解最大自动判读比例，
`evaluate_referral_regression` 给出自动判读子集误差与"误差超阈仍自动判读"
的漏诊风险；不确定性信号可用 `uncertainty_from_interval_width` 由保形
区间宽度直接得到。标准 split 保形区间宽度恒定，需用**自适应（局部）保形**
`conformal_regression_adaptive`（归一化非一致性分数 `|y−ŷ|/σ`，Lei et al.
2018 locally weighted split conformal）让宽度随局部尺度 σ(x) 变化——σ(x)
由 `residual_scale_knn` 用 kNN 残差标准差估计，或由集成方差 / 异方差模型给出。

---

## 快速开始

```python
import numpy as np
from meduncertainty import (
    edl_predict, edl_uncertainty_decompose,
    conformal_prediction, temperature_scaling, apply_temperature,
    expected_calibration_error, mc_dropout_uncertainty,
)

# --- EDL：单次前向得概率 + 不确定性 ---
logits = np.array([[5.0, 1.0, 1.0], [1.0, 0.9, 0.8]])
prob, u = edl_predict(logits)
total, alea, epi = edl_uncertainty_decompose(logits)   # u 可作"转人工"阈值

# --- 保形预测：90% 覆盖的预测集 ---
pred_sets = conformal_prediction(cal_probs, cal_labels, test_probs, alpha=0.1,
                                 as_matrix=True)        # bool 矩阵，O(1)

# --- 校准：温度缩放降低 ECE ---
T = temperature_scaling(logits_val, labels_val)
cal_probs = apply_temperature(logits_test, T)
print("ECE =", expected_calibration_error(cal_probs, labels_test))

# --- MC Dropout：认知不确定性 ---
out = mc_dropout_uncertainty(samples)                  # samples: (T, n, K)
refer_to_human = out["mutual_information"] > 0.3       # 认知高 → 转专家

# --- OOD 检测：EDL 总不确定性作拒绝判据 ---
from meduncertainty import ood_score_edl, suggest_ood_threshold, ood_evaluate
id_u = ood_score_edl(id_logits)                        # ID 验证集分数
thr = suggest_ood_threshold(id_u, target_fpr=0.05)     # 控 5% 误警
report = ood_evaluate(ood_score_edl(test_logits), ood_labels,
                      id_scores=id_u)                  # AUROC / AUPRC / tpr@fpr

# --- 多方法 OOD 分数融合（提升鲁棒性）---
from meduncertainty import combine_ood_scores
fused = combine_ood_scores(
    [ood_score_edl(test_logits), ood_score_entropy(probs),
     ood_score_edl_epistemic(test_logits)],
    method="zscore",
)                                                     # 标准化后加权，缓解单方法盲区

# --- 一站式验收报告（指标汇总 + 多页 PDF）---
from meduncertainty import acceptance_report, save_report_pdf
rep = acceptance_report(test_probs, test_labels, probs_cal=cal_probs,
                        pred_sets=pred_sets, test_labels=test_labels,
                        id_scores=id_u, ood_scores=ood_score_edl(test_logits),
                        ood_labels=ood_labels)        # ECE/Brier/CP 覆盖/OOD AUROC
save_report_pdf("acceptance.pdf", test_probs, test_labels, probs_cal=cal_probs,
                pred_sets=pred_sets, test_labels=test_labels,
                id_scores=id_u, ood_scores=ood_score_edl(test_logits),
                ood_labels=ood_labels)                # 多页 PDF：指标表 + 图

# --- 临床转诊闭环：风险-覆盖（selective prediction）---
from meduncertainty import (
    recommend_referral, evaluate_referral, apply_referral,
    selective_risk_coverage, save_report_pdf,
)
# 任意不确定性信号均可驱动转诊（EDL u / 互信息 / OOD 分数）
rec = recommend_referral(probs, labels, uncertainty=u_edl, max_risk=0.05)
# → {'coverage': 0.82, 'refer_rate': 0.18, 'threshold': 0.41,
#    'selective_accuracy': 0.97, 'max_risk': 0.05}
ev = evaluate_referral(probs, labels, u_edl, rec["threshold"])
# → 转人工率 / 自判读准确率 / 自信但错误率(unsafe_auto_rate)
actions, preds = apply_referral(probs, u_edl, rec["threshold"])  # "auto"/"refer"
save_report_pdf("acceptance.pdf", probs, labels, uncertainty=u_edl,
                referral_max_risk=0.05)        # 第 5 页：风险-覆盖曲线 + 工作点

# --- 回归转诊闭环：误差过大即转人工（连续结局）---
from meduncertainty import (
    recommend_referral_regression, evaluate_referral_regression,
    uncertainty_from_interval_width,
)
u_reg = uncertainty_from_interval_width(intervals)   # 保形区间宽度 → 不确定性
rec = recommend_referral_regression(pred, y_true, u_reg, max_error=2.0, metric="mae")
ev = evaluate_referral_regression(pred, y_true, u_reg, rec["threshold"], metric="mae")
# → coverage / refer_rate / selective_error / unsafe_auto_rate

# --- 自适应（局部）保形：区间宽度随异方差变化 ---
from meduncertainty import conformal_regression_adaptive, residual_scale_knn
cal_scale, test_scale = residual_scale_knn(cal_X, cal_resid, test_X, n_neighbors=30)
adapt = conformal_regression_adaptive(cal_pred, cal_y, test_pred,
                                      cal_scale, test_scale, alpha=0.1)  # 宽度有区分度

# --- 融合多路不确定性信号，直接驱动转诊 ---
from meduncertainty import recommend_referral_from_scores
rec = recommend_referral_from_scores(probs, labels, [u_edl, entropy, maxprob],
                                     method="zscore", max_risk=0.05)
```

端到端演示（含医学"不确定→转人工"决策场景）：

```bash
python -m meduncertainty.demo
```

真实医学场景完整验收链路示例（透析患者 CVD 风险预测：EDL→校准→保形→
OOD+融合→转诊→PDF 报告，另含自适应保形回归），产物可直接作标书/论文附图：

```bash
python examples/medical_workflow.py    # → examples/output/*.pdf / *.png
```

---

## 单元测试

```bash
pytest packages/meduncertainty/tests -q
```

覆盖：EDL 概率归一化与不确定性单调性、训练损失方向；保形预测大样本
经验覆盖率 ≥ 1−α；温度缩放降低 ECE；Brier/MCE 边界；MC Dropout 分解
非负性与 `MI ≤ predictive_entropy`；OOD 分数分离度、AUROC≈1（强分离）/
≈0.5（随机）、建议阈值下 FPR 控制；多方法融合后区分度不弱于单方法；
风险-覆盖曲线边界、强信号下选择性准确率显著优于整体、recommend_referral
满足 `max_risk` 约束；回归风险-覆盖边界、MAE/MSE/RMSE 一致性、强信号下
选择性误差显著低于整体、`recommend_referral_regression` 满足 `max_error`、
区间宽度桥接；自适应保形覆盖保证、异方差下宽度有区分度且窄于固定区间、
同方差退化；`recommend_referral_from_scores` 融合后区分度与 max_risk；
验收报告指标汇总与 PDF 生成（matplotlib 可用时）。

---

## 设计取舍

- **核心零重依赖之外**：仅 numpy/scipy/sklearn；torch 训练 EDL 时才需
  （`meduncertainty.torch_edl.EDLLoss`）。
- **有限样本保证**：保形分位数取上邻（method='higher'），避免插值破坏
  覆盖保证；类别条件版本缓解不平衡。
- **临床可用阈值**：EDL 总不确定性 `u=K/S ∈ (0,1]` 单调、非负，可直接
  作为"转人工"阈值，无需复杂归一化。

> 涉及真实患者数据时必须先去标识化并取得 IRB 审批；本包所有示例均用
> 合成数据，不硬编码任何 PHI。
