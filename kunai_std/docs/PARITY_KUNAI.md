# kunai 主仓 → kunai_std 迁移对照

扫描目录：`D:\kunai`

## 总览

| 资产 | 数量 | 处置 |
|---|---:|---|
| Python 包 | 17 | 已迁移 5、等价替代 1、部分迁移 10 |
| 论文方案 | 40 | 不逐个复制，由 15 条能力线组合复现 |
| 科研技能 | 89 | 直接可用（`agent.skills` 按 SKILL.md 加载） |
| 门户路由 | 62 | 部分承担（脚本/产物/报告），鉴权与审计属部署层 |

**包级可直接替代比例：35%**（已迁移 + 等价替代）。其余为部分迁移，缺口逐条写在表内。

## 能力线覆盖（15 条）

| 能力线 | 吸收的包 | 本机验证 | 说明 |
|---|---|---|---|
| 临床统计 | medstat | 69/69 项就绪 | 见 `kunai-std list` |
| 机器学习 | medml | 6/6 项就绪 | 见 `kunai-std list` |
| 深度学习 | meddl | 5/12 项就绪 | 见 `kunai-std list` |
| 大模型 | medllm | 3/3 项就绪 | 见 `kunai-std list` |
| 知识图谱 | medkg | 3/3 项就绪 | 见 `kunai-std list` |
| 智能体 | medllm | 2/2 项就绪 | 见 `kunai-std list` |
| 影像组学 | medradiomics, medtools | 10/10 项就绪 | 见 `kunai-std list` |
| 因果推断 | medcausal | 12/12 项就绪 | 见 `kunai-std list` |
| 不确定性 | meduncertainty | 4/4 项就绪 | 见 `kunai-std list` |
| 纵向数据 | medlongitudinal, medstat | 4/4 项就绪 | 见 `kunai-std list` |
| 组学 | medbio | 6/6 项就绪 | 见 `kunai-std list` |
| 光谱 | medspectra | 3/3 项就绪 | 见 `kunai-std list` |
| 药物 | meddrug | 4/4 项就绪 | 见 `kunai-std list` |
| 中医客观化 | medtcm | 4/4 项就绪 | 见 `kunai-std list` |
| 出版图表 | fig4sci, medreport | 8/8 项就绪 | 见 `kunai-std list` |

> 「就绪」指依赖已满足、可调用；深度学习需 torch，大模型需内网推理服务。

## 包级对照

| 包 | 文件 | 行数 | 处置 | kunai_std 入口 | 说明 |
|---|---:|---:|---|---|---|
| `medlongitudinal` | 19 | 4502 | 已迁移 | `longitudinal（LMM/GEE/轨迹/ITS）` | 缺联合模型（joint model）与多状态模型 |
| `medml` | 149 | 12001 | 已迁移 | `ml（划分/编码/筛选/训练/评价/解释）` | sklearn/xgb/lgbm 可选；默认 logit_np 零依赖 |
| `medspectra` | 6 | 422 | 已迁移 | `spectra（SG/SNV/MSC/PLSR/CIELAB）` | 缺 MIR 光谱库与自动寻峰 |
| `medstat` | 134 | 10208 | 已迁移 | `stats（11 项）+ longitudinal` | 18 个子项目中的核心统计方法；重复测量另见 longitudinal |
| `meduncertainty` | 19 | 3642 | 已迁移 | `uncertainty（ECE/温度/保形/选择性预测）` | EDL 需模型 logits，暂未提供训练接口 |
| `fig4sci-rmd` | 7 | 1110 | 未映射 | `-` | 未在对照表中登记，需人工确认 |
| `medkg` | 7 | 413 | 等价替代 | `kg（建图/查询/GraphRAG）` | 纯 dict 图 + Cypher 导出；未接 Neo4j 驱动 |
| `fig4sci` | 47 | 10914 | 部分迁移 | `viz（拼图/桑基/瀑布/网络/热图/雨云/KM 风险表）` | 出版图表已补：多面板拼图 + 600dpi TIFF 导出 + 六类缺图；仍缺 3D 渲染与交互式图表 |
| `medbio` | 7 | 501 | 部分迁移 | `omics（DEG/WGCNA/签名/ssGSEA/ORA/GSEA）` | 富集分析已补（内置 KEGG/GO/Reactome/Hallmark，离线可用）；仍缺 ceRNA 全链与单细胞流程 |
| `medcausal` | 21 | 4661 | 部分迁移 | `causal（E-value/IV/IPTW/DiD/中介）` | 缺孟德尔随机化、CCW、剂量反应等高级方法 |
| `meddl` | 302 | 53865 | 部分迁移 | `dl（分类训练/推理/特征/GradCAM）+ dl.pnp + dl.segmentation` | 分割流水线已补（2D U-Net+Dice/HD95+批量勾画，需 torch）；仍缺 backbone 全库、检测专用流水线与分布式训练 |
| `meddrug` | 7 | 493 | 部分迁移 | `drug（指纹/QSAR/网络药理/配伍）` | 指纹为 SMILES 子结构哈希，非 ECFP4；无分子生成 |
| `medllm` | 279 | 91540 | 部分迁移 | `llm + agent` | RAG/技能加载/提示模板/JSON 智能体；缺微调与语义熵的完整实现 |
| `medradiomics` | 107 | 75632 | 部分迁移 | `radiomics（step0–6 + 工具箱）` | 主链路已迁；缺 WSI 病理、数字孪生、报告 NER 训练 |
| `medreport` | 5 | 802 | 部分迁移 | `radiomics.report（MD/HTML/Word）` | 模板化报告；缺期刊级排版与图表自动编号 |
| `medtcm` | 14 | 3012 | 部分迁移 | `tcm（舌象/脉波/证候/体质）` | 可测量量已定义；缺舌体分割模型与脉象仪对接 |
| `medtools` | 48 | 2625 | 部分迁移 | `radiomics.datasets + radiomics.tools` | NIfTI/DICOM/图片读写、脱敏、可视化；缺批量转换 CLI 的格式全集 |

## 方案（论文流水线）

| 方案 | 复现方式 |
|---|---|
| `sol1.radiomics-single_center-clinical` | omics |
| `sol10.radiomics-single_multi_center-multimodal-registration-modality_comparison-clinical` | radiomics.table（特征级融合）+ dl.extract_features |
| `sol11.deep_transfer_learning-single_multi_center-radiomic_features-fusion-clinical` | radiomics.table（特征级融合）+ dl.extract_features |
| `sol12.3D_deep_transfer_learning-single_multi_center-radiomic_features-fusion-clinical` | radiomics.table（特征级融合）+ dl.extract_features |
| `sol13.radiomics-single_multi_center-delta-pre_post_comparison-clinical` | omics |
| `sol14.radiomics-single_multi_center-survival_analysis-clinical` | stats.survival_analysis + radiomics.run_pipeline |
| `sol15.deep_transfer_learning-single_multi_center-radiomic_features-fusion-clinical-tree_model_interpretability` | radiomics.table（特征级融合）+ dl.extract_features |
| `sol16.multiomics-deep_transfer_learning-single_multi_center-pathology_weakly_supervised-intratumor_peritumor` | dl + omics（部分，WSI 未迁） |
| `sol17.large_habitat-habitat_peritumor-multi_single_center-clinical` | radiomics.roi.habitat_partition |
| `sol18.radiomics-single_multi_center-intratumor_peritumor-clinical-arbitrary_comparison` | omics |
| `sol19.multiomics-deep_transfer_learning-single_multi_center-pathology_supervised_multiclass-multi_sequence_fusion` | ml.train_classifier / ml.train_multiclass |
| `sol2.radiomics-multi_center-clinical-with_tuning` | omics |
| `sol20.radiomics-single_multi_center-multiclass-clinical-split_binary_comparison-multimodal_compatible` | ml.train_classifier / ml.train_multiclass |
| `sol21.habitat_analysis-multi_single_center-region_comparison-clinical` | radiomics.roi.habitat_partition |
| `sol22.auto_segmentation_plus` | dl（分割需外部模型） |
| `sol23.unsupervised_clustering-weakly_supervised_pathology` | dl + omics（部分，WSI 未迁） |
| `sol24.environmental_exposure-trajectory-spatiotemporal-association` | stats + ml（通用组合） |
| `sol25.deep_transfer_learning-single_multi_center-multichannel-universal_fusion_vs_2D-clinical` | radiomics.table（特征级融合）+ dl.extract_features |
| `sol26.radiomics-2D_deep_learning-single_multi_center-survival_analysis-clinical` | stats.survival_analysis + radiomics.run_pipeline |
| `sol27.radiomics-2.5D_vs_2D_deep_learning-single_multi_center-survival_analysis-clinical` | stats.survival_analysis + radiomics.run_pipeline |
| `sol28.deep_transfer_learning-single_multi_center-radiomic_features-ZkeyNet_fusion-clinical` | radiomics.table（特征级融合）+ dl.extract_features |
| `sol29.2D_deep_transfer_learning-binary_classification-volume_over_innovation` | ml.train_classifier / ml.train_multiclass |
| `sol3.radiomics-multi_center-intratumor_peritumor-clinical` | omics |
| `sol30.pathology-weakly_vs_fully_supervised-deep_learning-transfer_learning-single_multi_center` | dl + omics（部分，WSI 未迁） |
| `sol31.pathology-weakly_supervised-deep_learning-Transformer_fusion-single_multi_center` | dl + omics（部分，WSI 未迁） |
| `sol32.structured_data-Transformer-temporal-single_multi_center` | ml + stats |
| `sol33.text-clinical-single_multi_center` | llm.rag |
| `sol34.ZkeyNet_plus` | stats + ml（通用组合） |
| `sol35.2D_deep_transfer_learning-radiomics-single_multi_center-multiclass-clinical-split_binary_comparison` | ml.train_classifier / ml.train_multiclass |
| `sol36.auto_segmentation-3D_deep_transfer_learning-single_multi_center-radiomic_features-fusion-clinical` | radiomics.table（特征级融合）+ dl.extract_features |
| `sol37.2.5D_multichannel_deep_transfer_learning-single_multi_center-radiomic_features-fusion-clinical` | radiomics.table（特征级融合）+ dl.extract_features |
| `sol38.3D_deep_transfer_learning-single_multi_center-radiomic_features-fusion-clinical-ZkeyWeb` | radiomics.table（特征级融合）+ dl.extract_features |
| `sol39.radiomics-3D_deep_learning-single_multi_center-survival_analysis-clinical` | stats.survival_analysis + radiomics.run_pipeline |
| `sol4.radiomics-single_center-multimodal-clinical` | radiomics.table（特征级融合）+ dl.extract_features |
| `sol40.structured_data-survival_analysis-binary_classification` | stats.survival_analysis + radiomics.run_pipeline |
| `sol5.deep_transfer_learning-single_multi_center` | stats + ml（通用组合） |
| `sol6.pathology-weakly_supervised_deep_learning-transfer_learning-single_multi_center` | dl + omics（部分，WSI 未迁） |
| `sol7.radiomics-multi_center-multimodal-modality_comparison-clinical` | radiomics.table（特征级融合）+ dl.extract_features |
| `sol8.deep_transfer_learning-single_multi_center-multichannel-universal_image_fusion-clinical` | radiomics.table（特征级融合）+ dl.extract_features |
| `sol9.habitat_analysis-multi_single_center-clinical` | radiomics.roi.habitat_partition |

## 技能与门户

- 技能：24 个目录含 `SKILL.md`（2026-11-23 由 89 个合并并裁剪），`kunai-std agent skills` 可直接列出；技能正文由 `agent.get_skill()` 读取，不执行其中任何代码。
- 门户：62 条路由中，脚本执行/任务/产物浏览/报告可由 `Result` 与 CLI 承担；临床控制平面（API Key、RBAC、SHA-256 审计）保留在部署层，不进本库。

## 结论

1. **算法能力**已按 14 条能力线归一，统计/机器学习/影像组学/纵向/因果/不确定性/组学/光谱/药物/中医均可本地运行（核心零重依赖）。
2. **深度学习与大模型**依赖 torch / 推理服务，代码就绪但需在目标机器验证。
3. **不迁移**的部分是病理 WSI、数字孪生、分子生成、商业授权与安装链——它们需要外部资源或运行环境，不属于「把代码标准化」能解决的范围。
