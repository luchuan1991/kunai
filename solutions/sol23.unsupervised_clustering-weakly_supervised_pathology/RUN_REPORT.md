# sol23 跑通报告

> 方案：无监督聚类 + 弱监督病理
> 路径：`solutions/sol23.unsupervised_clustering-weakly_supervised_pathology`
> 日期：2026-08-16

## 结论

**data → train → eval → infer 四阶段全部跑通**（病理 patch 深度特征提取 + PCA 压缩 + KMeans 无监督聚类 + t-SNE 可视化）。

## 运行方式

```bash
cd solutions/sol23.unsupervised_clustering-weakly_supervised_pathology
PYTHONPATH=E:/kunai/zkey_open MPLBACKEND=Agg python main.py --mode data
python main.py --mode train   # resnet50 特征提取 + PCA(32) + KMeans(8)
python main.py --mode eval    # Silhouette / Davies-Bouldin
python main.py --mode infer   # t-SNE 聚类可视化
```

venv：`meddl-cpu`（py3.13.14, torch 2.13.0+cpu, monai 1.6.0）。

## 流程

1. **特征提取**：resnet50（torchvision 预训练）`avgpool` 层提取 2048 维 patch 特征。
2. **压缩**：手写 PCA（SVD）降到 32 维。
3. **聚类**：KMeans 8 类。
4. **可视化/评估**：t-SNE 降维散点图 + Silhouette/DB 指标。

## 结果

| 项 | 值 |
|----|-----|
| patch 数 | 237 |
| 原始特征 | 237 × 2048 |
| 压缩特征 | 237 × 32 |
| 聚类数 | 8（29/25/20/33/32/26/27/45） |
| Silhouette | 0.071 |
| Davies-Bouldin | 2.683 |

> ⚠️ **数据说明**：本机 pathology 目录只有 `.svs` 全切片（未切 patch），故用 `crop2d`（237 个 CT 2D 切片 .png）**替代病理 patch 验证链路**。Silhouette 接近 0、聚类结构弱，属"非真实病理 patch + 无监督"的预期，非代码问题。真实研究需先 WSI→patch 切块，再跑本流程。

## 关键产物

- `features/feature.csv`（237×2049）、`features/compress_features.csv`（237×33）。
- `features/cluster/cluster_8/clusters_compress_features.csv`（聚类标签）。
- `results/metrics.csv`（Silhouette/DB）。
- `img/tsne.svg`（t-SNE 聚类散点图）。

## 为跑通做的修复

### 库内（zkey_open）
- **补 `comp2.init_from_model`**：原为占位 `def init_from_model(model, **kwargs): return model`（签名不匹配 `init_from_model(model_name=...)`）→ 改为加载 torchvision 预训练模型并返回 `(model, transformer, device)`（复用 `classification.build_model` + `_build_transformer`）。

### 方案内（sol23，原方案几乎为空壳）
原 sol23 仅 `inference.py` 是 auto-merged 模块级代码，`config.yaml` 缺失、`train.py`/`eval.py`/`dataset.py` 均为空壳、`main.py` 只有 infer 单模式。本轮重写：
1. `config.yaml`：补 `data_root`（用 crop2d）、`model_name`、`feature_layer`、`dim`、`n_clusters`、`img_exts`。
2. `train.py`：`run_feature_extraction`（resnet50 avgpool hook 提取 + `compress_df_feature` PCA）+ `run_clustering`（KMeans）。
3. `eval.py`：`run`（Silhouette + Davies-Bouldin）。
4. `inference.py`：`run_tsne_viz`（sklearn TSNE + 按 ClusterID 着色）。
5. `dataset.py`：`check_data`；`main.py`：四模式入口。
6. 原版 `analysis_features(..., save_dir=..., legend=...)` 调用不匹配（函数无这些参数）→ 改为独立 TSNE 实现。

## 备注
- 本机 CPU 冒烟（跑通验证）。resnet50 特征提取 237 张约 46s。
- 若需真实病理分析，先把 `.svs` 切 patch（openslide 切块）后改 `data_root` 指向 patch 目录即可复用本流程。
