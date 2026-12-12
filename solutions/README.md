# Solutions（18 条，多中心）

本目录由原 40 条方案合并而来：**同一研究设计只留一份，保留多中心版本**。
多中心流程本身兼容单中心——单中心只是 `center_col` 留空（见 `kunai_std/solutions/library.py`）。

| 编号 | 目录 | 原方案 | 文件 | 中心数 |
|---|---|---|---|---|
| sol1 | `sol1.radiomics-clinical-binary` | sol2.radiomics-multi_center-clinical-with_tuning | 19 | 多中心（单中心=center_col 留空） |
| sol2 | `sol2.radiomics-intratumor-peritumor` | sol18.radiomics-single_multi_center-intratumor_peritumor-clinical-arbitrary_comparison | 19 | 多中心（瘤内/瘤周任意对比） |
| sol3 | `sol3.radiomics-multimodal-fusion` | sol10.radiomics-single_multi_center-multimodal-registration-modality_comparison-clinical | 18 | 多中心（含配准 + 模态对比） |
| sol4 | `sol4.deep2d-binary` | sol5.deep_transfer_learning-single_multi_center | 10 | 多中心（2D 迁移学习） |
| sol5 | `sol5.pathology-weakly-supervised` | sol16.multiomics-deep_transfer_learning-single_multi_center-pathology_weakly_supervised-intratumor_peritumor | 14 | 多中心（弱监督 + 多组学） |
| sol6 | `sol6.deep-radiomics-fusion` | sol37.2.5D_multichannel_deep_transfer_learning-single_multi_center-radiomic_features-fusion-clinical | 44 | 多中心（2.5D 多通道 + 组学融合） |
| sol7 | `sol7.habitat-analysis` | sol17.large_habitat-habitat_peritumor-multi_single_center-clinical | 19 | 多中心（大生境 + 瘤周） |
| sol8 | `sol8.radiomics-delta` | sol13.radiomics-single_multi_center-delta-pre_post_comparison-clinical | 17 | 多中心（前后对比） |
| sol9 | `sol9.radiomics-survival` | sol14.radiomics-single_multi_center-survival_analysis-clinical | 16 | 多中心（单中心=center_col 留空） |
| sol10 | `sol10.pathology-supervised-multiclass` | sol19.multiomics-deep_transfer_learning-single_multi_center-pathology_supervised_multiclass-multi_sequence_fusion | 16 | 多中心（有监督 + 多序列） |
| sol11 | `sol11.radiomics-multiclass` | sol20.radiomics-single_multi_center-multiclass-clinical-split_binary_comparison-multimodal_compatible | 17 | 多中心（拆分二分类对比） |
| sol12 | `sol12.auto-segmentation` | sol22.auto_segmentation_plus | 10 | 不涉及中心数（勾画前端） |
| sol13 | `sol13.environmental-exposure-trajectory` | sol24.environmental_exposure-trajectory-spatiotemporal-association | 11 | 不涉及中心数（纵向轨迹） |
| sol14 | `sol14.deep-radiomics-survival` | sol39.radiomics-3D_deep_learning-single_multi_center-survival_analysis-clinical | 26 | 多中心（3D 深度 + 组学生存） |
| sol15 | `sol15.zkeynet` | sol34.ZkeyNet_plus | 55 | 多中心（专有网络，结构未开源） |
| sol16 | `sol16.tabular-clinical` | sol32.structured_data-Transformer-temporal-single_multi_center | 9 | 多中心（结构化数据 Transformer） |
| sol17 | `sol17.text-clinical` | sol33.text-clinical-single_multi_center | 13 | 多中心（文本 + 临床） |
| sol18 | `sol18.deep-radiomics-multiclass` | sol35.2D_deep_transfer_learning-radiomics-single_multi_center-multiclass-clinical-split_binary_comparison | 27 | 多中心（2D 深度 + 组学多分类） |

## 已移走的同类目录

为保持 solutions/ 只有一套编号，以下目录移到 `_archive/solutions_superseded/`（未删除，可回查）：

- `sol1.radiomics-single_center-clinical` ← rad_clinical_binary（18 文件）
- `sol11.deep_transfer_learning-single_multi_center-radiomic_features-fusion-clinical` ← deep_radiomics_fusion（17 文件）
- `sol12.3D_deep_transfer_learning-single_multi_center-radiomic_features-fusion-clinical` ← deep_radiomics_fusion（14 文件）
- `sol15.deep_transfer_learning-single_multi_center-radiomic_features-fusion-clinical-tree_model_interpretability` ← deep_radiomics_fusion（15 文件）
- `sol21.habitat_analysis-multi_single_center-region_comparison-clinical` ← rad_habitat（19 文件）
- `sol23.unsupervised_clustering-weakly_supervised_pathology` ← pathology_weakly_supervised（10 文件）
- `sol25.deep_transfer_learning-single_multi_center-multichannel-universal_fusion_vs_2D-clinical` ← deep_radiomics_fusion（10 文件）
- `sol26.radiomics-2D_deep_learning-single_multi_center-survival_analysis-clinical` ← deep_radiomics_survival（18 文件）
- `sol27.radiomics-2.5D_vs_2D_deep_learning-single_multi_center-survival_analysis-clinical` ← deep_radiomics_survival（21 文件）
- `sol28.deep_transfer_learning-single_multi_center-radiomic_features-ZkeyNet_fusion-clinical` ← zkeynet（13 文件）
- `sol29.2D_deep_transfer_learning-binary_classification-volume_over_innovation` ← deep2d_binary（9 文件）
- `sol3.radiomics-multi_center-intratumor_peritumor-clinical` ← rad_intratumor_peritumor（16 文件）
- `sol30.pathology-weakly_vs_fully_supervised-deep_learning-transfer_learning-single_multi_center` ← pathology_weakly_supervised（9 文件）
- `sol31.pathology-weakly_supervised-deep_learning-Transformer_fusion-single_multi_center` ← pathology_weakly_supervised（9 文件）
- `sol36.auto_segmentation-3D_deep_transfer_learning-single_multi_center-radiomic_features-fusion-clinical` ← deep_radiomics_fusion（28 文件）
- `sol38.3D_deep_transfer_learning-single_multi_center-radiomic_features-fusion-clinical-ZkeyWeb` ← deep_radiomics_fusion（28 文件）
- `sol4.radiomics-single_center-multimodal-clinical` ← rad_multimodal_fusion（17 文件）
- `sol40.structured_data-survival_analysis-binary_classification` ← tabular_clinical（9 文件）
- `sol6.pathology-weakly_supervised_deep_learning-transfer_learning-single_multi_center` ← pathology_weakly_supervised（9 文件）
- `sol7.radiomics-multi_center-multimodal-modality_comparison-clinical` ← rad_multimodal_fusion（17 文件）
- `sol8.deep_transfer_learning-single_multi_center-multichannel-universal_image_fusion-clinical` ← deep_radiomics_fusion（16 文件）
- `sol9.habitat_analysis-multi_single_center-clinical` ← rad_habitat（18 文件）

## 用法

```bash
kunai-std solutions library            # 19 条设计（含机制分析，源码在原平台）
kunai-std solutions recipe --solution sol9
```
