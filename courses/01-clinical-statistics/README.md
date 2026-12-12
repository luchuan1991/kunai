# M1 · 临床统计与预测模型

> 模块定位：医学 AI 的地基。所有深度学习/多模态模型的"金标准对照"与"增量价值"都建立在统计与生存分析之上。
> 对应平台资产：`medstat`（18 个统计模块）、`medcausal`（基础）、solutions：sol57/sol63/sol64 等。

---

## 一、学习目标

1. 用正确图表描述临床队列（连续/分类变量的呈现方式与误区）。
2. 掌握假设检验的适用条件与常见误用（多次比较、p 值篡改）。
3. 独立绘制 Kaplan–Meier 曲线并完成 Cox 比例风险回归，输出"审稿人友好"的三线表。
4. 用 LASSO 降维 + Nomogram 构建可解释预测模型，并做基础校准/区分度评估。
5. 理解 TRIPOD-AI 报告规范与数据泄露的早期规避。

---

## 二、章节网格

| 章节 | 主题 | 对应 notebook / solution | 公开数据集 | 状态 |
|------|------|--------------------------|-----------|------|
| 1.1 | 描述性统计与假设检验 | `medstat` / sol57(公共库挖掘) | NHANES | ✅ |
| 1.2 | 生存分析：KM 与 Cox 回归 | `02_Kaplan_Meier.ipynb` / `03_Cox.ipynb` / sol14 | SEER | ✅ |
| 1.3 | LASSO 降维与 Nomogram | `05_LASSO回归.ipynb` | TCGA-BRCA 临床 | ✅ |
| 1.4 | 预测模型验证：区分度/校准/DCA | `medstat` / TRIPOD-AI | 多中心公开 | ✅ |
| 1.5 | 因果初探：PSM 与 E-value | `medcausal` / sol40 | NHANES | ✅ |

---

## 三、前置依赖

- M0 完成（能跑 notebook）。
- 高中数学基础即可；回归的矩阵形式作为"选读"，不影响实操。

---

## 四、平台映射

| 统计任务 | 平台 API（示例） | 说明 |
|---------|----------------|------|
| 描述性统计 | `medstat.descriptive` | 连续/分类变量汇总 |
| 生存分析 | `medstat.survival` | KM / Cox / 时间依赖 AUC |
| 量表信效度 | `medstat.psychometrics` | Cronbach's α / CFA（sol63） |
| 因果初探 | `medcausal.evalue` | E-value 敏感度分析 |

> 注：具体函数名以各包 `README.md` 为准；课程以"能跑通 notebook"为验收，不要求背 API。

---

## 五、评估

- 章节 1.1–1.2 练习（见 `exercises/`）：对 SEER 子集跑出 KM 曲线 + Cox 三线表，截图提交。
- 模块小测：10 题（含"为什么训练集 AUC 不能作为模型性能结论"等防坑题）。

---

## 六、内容文件

- [`讲义_描述性统计与假设检验.md`](讲义_描述性统计与假设检验.md)
- [`讲义_生存分析KM与Cox回归.md`](讲义_生存分析KM与Cox回归.md)
- [`讲义_1.3_LASSO降维与Nomogram.md`](讲义_1.3_LASSO降维与Nomogram.md)
- [`讲义_1.4_预测模型验证_区分度校准DCA.md`](讲义_1.4_预测模型验证_区分度校准DCA.md)
- [`讲义_1.5_因果初探_PSM与Evalue.md`](讲义_1.5_因果初探_PSM与Evalue.md)
- [`exercises/练习_临床统计.md`](exercises/练习_临床统计.md)
- [`solutions/参考答案_临床统计.md`](solutions/参考答案_临床统计.md)
- 幻灯片大纲：`slides/`（见 [`slides/README.md`](slides/README.md)）
