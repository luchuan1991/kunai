# medcausal 0.2.0 交付总结

> 项目：kunai 医学 AI 平台 · `packages/medcausal/`
> 任务：把因果推断模块从「骨架级」补到「可发论文程度」
> 方法来源：Stallworthy et al. *Child Development* 2026, 97(2):331–351（MSM + 纵向 IPTW）
> 交付日期：2026-08-18
> 团队：软件研发团队（主理人齐活林 · PM 许清楚 · 架构师高见远 · 工程师寇豆码 · QA 严过关）

---

## TL;DR

参考《边际结构模型 MSM + 纵向 IPTW》方法学论文，把 `medcausal` 从仅有 5 个骨架函数的包，升级为覆盖 **MSM 纵向因果、倾向得分四法、AIPW、交错 DiD、CATE、因果中介、E-value、MR 七件套** 的可发论文级因果推断工具箱。**110 项测试全绿，7 个核心估计量经 statsmodels + 手写公式独立交叉验证误差 ≈0。**

---

## 交付概览

| 项 | 值 |
|----|----|
| 交付状态 | ✅ 全部完成 |
| 测试 | **110 passed / 0 skipped / 0 failed / 0 warning** |
| 统计正确性 | 7 个核心估计量独立交叉验证相对误差 ≈0；仿真偏差 <10%、CI 覆盖率 90–98% |
| 已知问题 | 0（QA 发现 1 个 binomial SE Bug 已修复并回归通过） |
| 依赖边界 | 零新重依赖（未引入 econml/grf/rpy2）；`import medcausal` 不触发 pandas/statsmodels/sklearn |
| 向后兼容 | 旧 8 个导出签名/语义 100% 保持（8 条约束逐条测试覆盖） |
| 可复现 | `python -m medcausal.demo` 两次运行逐位一致 |

---

## 文件清单

### 新建源文件（6）
| 文件 | 职责 |
|------|------|
| `medcausal/_utils.py` | 共享私有工具：稳健方差（sandwich/Hájek）、ESS、ps 截断、缩尾、加权 SMD、bootstrap、交叉拟合、多重比较、`_UnpackableDict` |
| `medcausal/msm.py` | 边际结构模型 + 纵向序贯 IPTW（时变混杂），8 个函数含高层编排 `msm_iptw()` |
| `medcausal/aipw.py` | AIPW 双重稳健估计 |
| `medcausal/did.py` | 交错 DiD：TWFE + Goodman-Bacon 分解 + Callaway–Sant'Anna + Sun–Abraham + 诊断三件套 |
| `medcausal/cate.py` | CATE 处理效应异质性：S/T/X-learner + 简化诚实森林 |

### 升级源文件（6）
`propensity.py`（修复错误方差 + PSM/ATT/重叠诊断）、`mediation.py`（bootstrap SE/CI + 协变量 + 二值结局）、`evalue.py`（SMD/HR 版）、`mr.py`（七件套：加权中位数/Cochran Q/MR-PRESSO/留一法/Steiger/F）、`dml.py`、`__init__.py`（36 个导出）

### 元文件与测试
`pyproject.toml`（0.2.0）、`README.md`（新模块章节）、`demo.py`（补 MSM/DiD/CATE/AIPW 段）；`tests/` 9 个测试文件（105 原始 + 5 回归 = 110 用例）

### 过程文档
- `deliverables/software-company/medcausal-PRD.md`（28 项需求）
- `deliverables/software-company/medcausal-ARCH.md`（架构 + 任务分解）
- 本交付总结

---

## 核心方法能力（升级后 medcausal 覆盖）

| 方法 | 对应资产库章节 | 用途 |
|------|---------------|------|
| **MSM + 纵向 IPTW**（本文核心） | §45 G 方法 | 纵向观测数据时变混杂的剂量/时序因果效应 |
| 倾向得分四法（PSM/IPTW/分层/调整） | §45 | 横断面混杂校正 + 平衡性诊断 |
| AIPW 双重稳健 | §45 | 结局模型或 PS 模型任一正确即一致 |
| 因果中介（NDE/NIE + bootstrap） | §45 | 机制解释 |
| E-value（RR/SMD/HR） | §45 | 未测量混杂敏感度 |
| MR 七件套 | §23/§65 | 工具变量因果 + 全套敏感度 |
| 交错 DiD（CS/Sun-Abraham） | §61 | 政策/干预动态效应 |
| CATE | §23/§537 | 个体化处理效应 |
| DML | §45 | 高维混杂去偏 |

---

## 用户下一步建议

1. **立即体验**：`PYTHONPATH=E:/kunai/packages/medcausal "C:/Users/24030/.workbuddy/binaries/python/envs/kunai-sol/Scripts/python.exe" -m medcausal.demo`，看全部模块输出。
2. **纵向队列上手**：用 `from medcausal import msm_iptw`，把多次随访的暴露史 + 时变混杂 + 结局传入，一次调用拿效应 + 权重 + ESS + 平衡表 + 报告。
3. **写论文引用**：方法学部分可直接引用 Stallworthy et al. 2026（DOI 10.1093/chidev/aacaf024）作为 MSM/IPTW 方法依据，方法实现声明"基于 medcausal 0.2.0"。
4. **留待 P2 增强**：TMLE、G-computation、非线性 MR、精确因果森林（可选 econml/grf extra）在 PRD §3.3 已预留，需要时再迭代。
5. **后续维护**：MR-PRESSO 为「近似实现」（docstring 已标注），若需与 R 包 MR-PRESSO 逐位对齐，可单独立项。

---

## 质量把关记录

| 阶段 | 角色 | 产出 | 结果 |
|------|------|------|------|
| 需求 | PM 许清楚 | PRD（28 需求，P0×19/P1×6/P2×3） | ✅ 验收 |
| 设计 | 架构师高见远 | 架构 + 任务分解（`_utils.py` 18 共享函数 + 5 任务） | ✅ 验收 |
| 实现 | 工程师寇豆码 | 12 源文件 + 9 测试文件，105 测试全绿 | ✅ 验收 |
| 验证 | QA 严过关 | 7 估计量交叉验证 + 31 边界，**发现 binomial SE Bug** | 打回修复 |
| 回归 | 工程师 → QA | 修复后 SE 误差 0%，110 测试全绿 | ✅ 全部通过 |
