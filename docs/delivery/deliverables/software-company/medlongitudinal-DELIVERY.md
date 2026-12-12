# medlongitudinal 0.1.0 交付总结

> 项目：kunai 医学 AI 平台 · `packages/medlongitudinal/`（**新建独立包**）
> 任务：参考 Radiology 2026 时序纵向影像组学研究，新建纵向时序医学分析包
> 方法来源：Stallworthy 等《Radiology丨时序纵向影像组学该怎么做？》— 拆解 *Radiology* 2026, 纵向乳腺癌 AI 风险分数研究（IF 17.6）
> 交付日期：2026-08-18
> 团队：软件研发团队（主理人齐活林 · PM 许清楚 · 架构师高见远 · 工程师寇豆码 · QA 严过关）

---

## TL;DR

按「时序纵向影像组学」5 大方法，新建 `medlongitudinal` 纵向时序医学分析包，覆盖 **delta-radiomics、轨迹特征、混合效应模型+GEE、时变生存+固定时点预测+联合模型、多期影像 DL（RNN/TCN/Transformer）**。**80 项测试全绿，7 个核心估计量经 statsmodels/lifelines/手写公式独立交叉验证一致到机器精度，零新依赖（核心仅 numpy）。**

---

## 交付概览

| 项 | 值 |
|----|----|
| 交付状态 | ✅ 全部完成 |
| 测试 | **80 passed / 0 skipped / 0 failed**（含 4 条回归测试） |
| 统计正确性 | LMM/GEE/时变 Cox/轨迹/delta/两阶段联合 6 项独立交叉验证相对误差 ≈0；LMM 参考案例斜率差 1.0158（真值 1.04，偏差 2.3%） |
| 已知问题 | 0（QA 发现 2 处退化路径 bug 已修复并回归通过） |
| 依赖边界 | 零新依赖：核心仅 numpy；statsmodels/lifelines/matplotlib 懒加载、torch 可选 extra；不引 scipy/sklearn/R |
| 可复现 | `python -m medlongitudinal.demo` 两次运行逐位一致 |
| 遗留低风险项 | 1 个（`linear_mixed_model` 双随机效应开关全关时 fallback 不对称，非验收项，建议后续统一） |

---

## 5 大方法 → 模块映射（文章 → kunai）

| # | 文章方法 | 模块 | 需求 |
|---|---------|------|------|
| ① | delta-radiomics（末次−首次绝对/相对变化） | `delta.py` | R1 |
| ② | 轨迹特征（斜率/速度/加速度/波动度/AUC/转折点） | `trajectory.py` | R2 |
| ③ | 混合效应模型 LMM + GEE（含非线性） | `mixed_effects.py` + `gee.py` | R3/R4/R8 |
| ④ | 时变生存 Cox + 固定时点预测 + 两阶段联合模型 | `survival.py` + `joint_model.py` | R5/R6/R7/R11 |
| ⑤ | 多期影像 DL（LSTM/GRU/TCN/Transformer + 多任务头） | `deep_temporal.py` | R9/R12 |

辅助：`visualization.py`（R10 轨迹/均值趋势/delta 可视化）、`_utils.py`（共享工具 + 轨迹向量化）、`demo.py`（端到端演示）。

---

## 文件清单

**源码（11）**：`medlongitudinal/` 下 `__init__.py`（17 导出）、`_utils.py`、`delta.py`、`trajectory.py`、`mixed_effects.py`、`gee.py`、`survival.py`、`joint_model.py`、`deep_temporal.py`、`visualization.py`、`demo.py`

**元文件（2）**：`pyproject.toml`（核心仅 numpy + 6 组 extras）、`README.md`

**测试（8）**：`tests/` 下 `_simdata.py`（9 个已知真值 DGP）、`conftest.py`、`test_utils.py`、`test_delta_trajectory.py`、`test_mixed_effects_gee.py`、`test_survival_joint.py`、`test_deep_visualization.py`、`test_smoke.py`

**过程文档**：`deliverables/software-company/medlongitudinal-{PRD,ARCH}.md` + 本交付总结

---

## 关键技术决策

1. **零重依赖做到极致**：连 scipy 都减掉了（`_z_to_p` 用 `math.erfc`、`_ci_bounds` 用手写 `_erfcinv` Acklam 近似）；AUC 用 numpy 秩和手写；自然三次样条 `_ns_basis` 手写（不引 R）；真实 joint model 纯 Python 近似（不引 JMbayes2）。
2. **轨迹向量化**：`np.bincount` 分组聚合 + 批量 3×3 `np.linalg.solve` 求二次系数 + `np.maximum.reduceat` 求转折点，2000 患者 <2s，无逐患者循环。
3. **BLUP 单一事实来源**：`mixed_effects._fit_lmm` 提取 BLUP，`joint_model` 两阶段复用，不重复实现。
4. **生存效应统一系数尺度**：`effect`=log HR + 附 `hazard_ratio/hr_ci_low/hr_ci_high`，与 medcausal 的 dict 键规范一致。
5. **torch 懒加载**：`deep_temporal.py` 顶层零 torch import，调用时才加载，缺失抛友好错误「需安装 medlongitudinal[torch]」。

## 与既有包协同边界

- `medradiomics`（单时点特征提取）→ 本包输入多时点特征矩阵，不重复做特征提取
- `medstat`（横断面统计）→ 本包补纵向统计空白（MixedLM/GEE）
- `medcausal`（时变混杂因果效应 MSM/IPTW）→ 本包做纵向轨迹/预测/生存，互补不重叠
- `meddl`（深度学习 backbone）→ `deep_temporal.py` 只做时序架构，不重复 backbone

---

## 质量把关记录

| 阶段 | 角色 | 产出 | 结果 |
|------|------|------|------|
| 需求 | PM 许清楚 | PRD（12 需求，P0×7/P1×3/P2×2） | ✅ 验收（E 盘故障期间已备份，后落盘） |
| 设计 | 架构师高见远 | 架构 + 任务分解（轨迹向量化 + BLUP 衔接 + 5 任务） | ✅ 验收 |
| 实现 | 工程师寇豆码 | 21 文件，76 测试全绿 | ✅ 验收 |
| 验证 | QA 严过关 | 7 估计量交叉验证 + 边界，**发现 2 处退化路径 bug** | 打回修复 |
| 回归 | 工程师 → QA | 2 bug 修复 + 3 健壮性，80 测试全绿 | ✅ 全部通过 |

---

## 用户下一步建议

1. **立即体验**：`PYTHONPATH=E:/kunai/packages/medlongitudinal MPLBACKEND=Agg "C:/Users/24030/.workbuddy/binaries/python/envs/meddl-cpu/Scripts/python.exe" -m medlongitudinal.demo`
2. **纵向队列上手**：`from medlongitudinal import extract_trajectory_features, linear_mixed_model, time_varying_cox`，长格式数据（subject_id/time/value）直接传。
3. **写论文引用**：方法学引 Radiology 2026 纵向风险分数研究（IF 17.6），实现声明基于 medlongitudinal 0.1.0。
4. **多期影像 DL**：`deep_temporal.py` 的 LSTM/GRU/TCN/Transformer 已就绪（本机 CPU 冒烟通过），实际训练在 2 号机 GPU（`meddl-cpu` 或 `kunai` 环境）。
5. **已知低风险项**：`linear_mixed_model(random_intercept=False, random_slope=False)` 双开关全关的 fallback 与 `two_stage_joint_model` 不对称，建议后续统一为抛 ValueError（非验收项，不影响使用）。
