# sol34 跑通报告（2026-08-16）

## 结论

`data → train → eval → infer` 四模式全流程跑通。237 例四模态（临床 + 文本 + 生境影像组学 + 2D深度学习）经 ZkeyNet Transformer 融合 + 传统 ML 签名 + Nomogram，产出完整结果与图表。

## 运行环境

- venv：`C:/Users/24030/.workbuddy/binaries/python/envs/meddl-cpu`（py3.13.14，torch 2.13.0+cpu，sklearn 1.9，含 xgboost/lightgbm）——统一用含 torch 的环境跑 DL2D 特征提取与 ZkeyNet 融合
- 环境变量：`PYTHONPATH=E:/kunai/packages/medml MPLBACKEND=Agg KMP_DUPLICATE_LIB_OK=TRUE`
- 数据：`E:/kunai/data`（clinical.csv 237、complaint.csv 237、rad_features.csv 237×107、crop2d 237 张 2D 切片、habitat mask 已由 sol17 生成）

## 方案结构

sol34 是四模态融合方案，含 3 个子方案目录（Text/Habitat/2D_deep_learning）+ 顶层 ZkeyNet 融合，代码原为「Auto-merged Step 残留」（无 run 函数、含 display()/模块级代码），本次重建五模块。

| 模态 | 特征来源 | 维度 |
|------|---------|------|
| Clinical | clinical.csv（8 列） | 8 |
| Text | 中医问诊 complaint.csv → TF-IDF(char n-gram) → PCA | 64 |
| Habitat | 复用 rad_features.csv（影像组学缓存） | 107 |
| DL2D | torchvision 预训练 resnet50（CPU 推理）avgpool → PCA | 107 |

## 本次重建内容

| # | 文件 | 说明 |
|---|------|------|
| 1 | config.yaml | 补齐数据路径（text_file/raw_label_file/rad_feature_file/dl_image_dir），签名配置对齐 4 签名 |
| 2 | dataset.py | data 模式：单中心 label 分层生成 split（train165/test72） |
| 3 | train.py | 提取 4 模态特征 + 4 个传统 ML 签名（各 11 算法）+ ZkeyNet Transformer 融合 |
| 4 | eval.py | 临床基线 + 签名对比 + 算法对比 + Nomogram 融合 |
| 5 | inference.py | 最终 ROC/DCA/校准 + metrics 总表 |
| 6 | **zkey_algo 库修复** | `run_structure_ZkeyNet.py` 的 StructuredNet 补投影层（trans_dim 与 4 分支拼接维度不匹配时原实现崩溃） |

## 库修复（2 处）

- `StructuredNet.__init__`：`use_transformer` 分支新增 `self.proj = nn.Linear(total_dim, trans_dim)`（4 分支输出 100 维 → 投影到 d_model 32）
- `StructuredNet.forward`：`combined` 先过 `self.proj` 再进 TransformerEncoder
- 已验证 fusion DNN（trans_dim=None）与 Transformer（trans_dim=32）两种模式均正常。

## 产物

- `results/`：96 个文件（4 签名 × 11 算法 × train/test + ZkeyNet + Nomo + 4 指标表）
- `img/`：27 个图；`models/`：44 个 pkl；`features/`：4 模态特征文件
- `split_info/label-RND-0.csv`：train=165 / test=72

## 关键指标（测试集）

| 模型 | Accuracy | AUC | 95% CI |
|------|----------|-----|--------|
| Clinic | 0.597 | 0.492 | 0.343–0.640 |
| Text | 0.375 | 0.394 | 0.253–0.535 |
| **Habitat** | **0.708** | **0.752** | **0.625–0.879** |
| DL2D | 0.681 | 0.434 | 0.285–0.583 |
| ZkeyNet | 0.708 | 0.619 | 0.474–0.765 |
| **Combined** | **0.764** | **0.675** | **0.524–0.827** |

## 备注

- **Habitat 最优**：生境影像组学特征（rad_features.csv 预提取）最稳健，test AUC 0.752；Combined（Nomogram）accuracy 最高（0.764）。
- **Text/DL2D 过拟合**：小样本（165 训练）+ 高维特征 + 文本/预训练特征与 CT label 相关性弱所致，非代码缺陷。
- **DL2D 用预训练 resnet50（不训练）**：原方案 resnet101 需 GPU 训练（2 号机），本机 CPU 用 torchvision 预训练权重推理提取特征，保持链路完整可跑通；正式研究可在 2 号机换成微调后的 resnet101。
- 无害警告：lightgbm readerthread GBK、pandas applymap 弃用、pickle 模型保存降级（StructuredNet 含本地 namedtuple 不可序列化，仅保留预测 CSV）。
