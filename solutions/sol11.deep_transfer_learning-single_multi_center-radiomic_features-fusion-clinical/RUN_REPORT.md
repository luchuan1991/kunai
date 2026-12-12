# sol11 跑通报告（2026-08-15）

## 结论

sol11「2D 深度学习 + 传统组学 + 临床融合」方案已**完整跑通全部 8 步**，在 2 号机 GPU 上产出端到端结果。

## 执行链路

```
data  → train → infer → eval
(Step0)  (Step1/3/4/5)  (Step2)  (Step6/7/8)
```

| 步骤 | 内容 | 产出 |
|------|------|------|
| Step0 | 多中心数据划分（train 131 / val 57 / test 49） | `split_info/` |
| Step1 | 2D DL 训练 resnet101（3 epoch，GPU） | `dl_models/resnet101/best_model.pth` |
| Step1b | DTL 预测结果转换 | `results/DTL_resnet101_{train,test}.csv` |
| Step3 | DL 深度特征提取（avgpool→PCA 8 维） | `features/dl_features.csv` |
| Step4 | 传统影像组学建模（8 模型） | `results/Rad_*.csv` |
| Step5 | DL+Rad 融合建模（8 模型） | `results/DLR_*.csv` |
| Step2 | Grad-CAM 可视化（106 张） | `dl_models/resnet101/gradcam/` |
| Step6-8 | 临床基线 + 临床模型 + Nomogram | `results/metrics.csv`, `img/nomogram.png` |

## 关键指标（测试集 test，N=49）

| 签名 | Accuracy | AUC |
|------|----------|-----|
| Clinic（纯临床） | 0.816 | 0.639 |
| Rad（纯组学） | 0.755 | 0.690 |
| DTL（纯 DL） | 0.612 | 0.547 |
| DLR（DL+组学） | 0.714 | 0.705 |
| **Nomo（临床+DLR 融合）** | 0.755 | **0.735** |

Nomogram（临床 + DLR 融合）AUC 最高，符合方案预期。

## 本轮修复清单

1. **`main.py`**：subprocess 调度范式 + data 模式实现 + 编码兼容（GBK/UTF-8）。
2. **`dataset.py` / `train.py` / `inference.py` / `eval.py`**：清理 notebook 残留，按依赖顺序重写。
3. **`config.yaml`**：`data_pattern` 指向 `crop2d/`（DL 用 .png）。
4. **`zkey_open` 同步到 2 号机**：2 号机旧版缺 `classification` 引擎、完整 `comp2`、`utils` 别名包，以本机完整版为准同步（旧版备份为 `zkey_open.bak_20260815`）。
5. **`run_classification.py`**：补缺失的 `_adapt_in_channels` 函数。
6. **`comp2.py`**：`.classification` 相对导入改绝对导入；`print_feature_hook` 返回 None（避免污染前向）。
7. **`train.py` Step3**：sklearn PCA → numpy SVD（2 号机 scipy/MKL 死锁绕过）。
8. **`sitecustomize.py`**：新增 `MKL_THREADING_LAYER=SEQUENTIAL`（根治 scipy/MKL 死锁，PCA/LogReg-lbfgs 卡死）。
9. **`eval.py`**：临床特征三级退化（多因素无显著→单因素→全变量）；`penalty='none'`→`None`；Nomogram 汇总 `-0` 列 merge 冲突修复。

## 注意事项

- **95% CI 列异常**：`metrics.csv` 的 `95% CI` 区间显示异常（如 0.24–0.47），源于 DeLong 方差公式疑似错误（已知待办，非本轮引入）。
- **本机 vs 2 号机代码不同步**：本轮以本机 `zkey_open` 为准同步到 2 号机；2 号机旧版已备份。后续跨机操作仍需先确认同步方向。
- **MKL 单线程**：2 号机 `sitecustomize.py` 强制 MKL 单线程，radiomics 特征提取耗时约 8–10 分钟（237 例 3D CT）。
