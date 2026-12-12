# HE Pathology Workflow

这一层保存“临床 + HE 病理组学”路线的真实病理切片工作流。当前支持两种入口：

```text
1. HE 预计算特征表：.csv / .xlsx / .xls，必须包含 ID
2. HE 切片文件夹：.svs / .tif / .ndpi / .mrxs / .png / .jpg
```

预计算特征表会直接进入患者级临床 + HE 融合建模。原始切片入口执行
OpenSlide/PIL 读取、组织检测、可复现 tile 采样、染色处理和真实模型前向推理，
并保留两条互补但不互相冒充的表征分支：

- **手工 pathomics**：缩略图级组织、颜色、H&E、纹理与边缘统计，以及采样 tile
  上的核形态/腺腔像素尺度代理。`*_proxy` 和 `*_px` 特征不是经验证的细胞分类、
  TIL 密度、TSR、核分级或诊断结论。
- **foundation embedding**：逐 tile embedding、坐标和患者级 statistical pooling；
  研究方案可选公开 ResNet50 基线，以及需要许可和 `HF_TOKEN` 的 UNI2、CONCH、
  Virchow2。缺少受限模型许可时阻止运行，绝不以随机权重替代。

分类路线在患者级 bag 和类别容量满足条件时，还会训练**患者级 OOF
gated-attention MIL**：每名患者的分数与注意力来自未使用该患者训练的折模型，并保存
折级 checkpoint、预测、注意力和坐标证据。该能力当前只支持二分类；**生存 MIL 仍为
`not_ready`**，不会把 statistical pooling 或分类注意力伪装成生存 attention。

主要输出包括（foundation、MIL 与复核文件按入口和证据条件生成）：

```text
he_feature_request.json
he_queue/matched_he.csv
he_queue/unmatched_he.csv
he_features.csv
he_feature_summary.json
queue_manifest.json
pathology_foundation/wsi_qc.csv
pathology_foundation/wsi_qc/{ID}_sampling.jpg
pathology_foundation/tile_embeddings/{ID}.npz
pathology_foundation/he_foundation_features.csv
pathology_foundation/handcrafted_pathomics_features.csv
pathology_foundation/cellular_pathomics_features.csv
pathology_foundation/pathomics_branch_summary.json
pathology_foundation/mil_oof_predictions.csv
pathology_foundation/mil_attention_scores.csv
pathology_foundation/pathologist_review_template.csv
pathology_foundation/pathology_model_asset.json
analysis/pathology_result_manifest.json
```

分类结果清单使用 `huangsir.radiomics.pathology_result_manifest.v1`。它按真实证据条件
登记 MIL 注意力图、高注意力 patch、UMAP/t-SNE、pathomics LASSO/聚类热图、
Path-score 和 Clinical/Pathology/Fusion 的同一 OOF 模型比较。模型比较包括 ROC、
DeLong、校准与 DCA；这些是内部 OOF 证据，不等于外部或临床验证。

TME 图只在细胞/区室空间表同时提供可信的细胞类型、`x_um`/`y_um` 和
`tissue_area_mm2`/`tumor_area_mm2`/`stroma_area_mm2` 时生成；否则 TIL 密度、TSR
和空间共定位均保持不可用。高注意力 patch 的病理学家复核默认是 `pending`，在签名复核
证据完成前不得写成已经病理确认。图采用 Nature 系列风格，但风格不提升证据等级。

任何缺失、路径不匹配或哈希不一致的结果都在 manifest 中写为
`unavailable_with_reason`，不生成占位图，也不复用旧运行的同名 PNG。
