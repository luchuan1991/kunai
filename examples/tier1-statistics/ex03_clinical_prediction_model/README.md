# ex03 · 临床预测模型：ROC / 校准 / DCA

## 目的
构建二分类逻辑回归预测模型，在独立测试集上评估三大维度：区分度（ROC-AUC）、校准度（校准曲线）、临床效用（决策曲线 DCA）。演示「训练/测试拆分避免数据泄露」。

## 运行
```bash
python run.py
```
输出：`output/prediction_eval.png`（三张图合一）。

## 学到的
- 区分度 ≠ 校准度 ≠ 临床效用，三者缺一不可
- DCA 的 net benefit 计算逻辑
- TRIPOD-AI 对模型报告的硬性要求

## 映射平台资产
- 包 `medstat` 模块 `08_logistic_regression` / `13_clinical_prediction_model`
- 课程 M1 章节 1.3–1.4；TRIPOD-AI 报告规范

## 合规
合成数据；强调「训练集指标不能当外部验证结论」。
