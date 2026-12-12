# Pipeline

这里保存影像组学全流程的数据流、特征工程、分析验证和结果落盘代码。客户 UI 位于 `frontend/`，实际模型实现位于 `models/`，前后端由 `application/services.py` 连接。

```text
core/
step0_image_preprocess/
step1_feature_extract/
step_deep_learning/
step_habitat/
step_pathology/
step2_feature_table/
step3_feature_selection/
step4_modeling_validation/
step5_advanced_validation/
step6_reporting/
```

`step_deep_learning/`、`step_pathology/` 和 `step_report/` 只负责队列适配、调用模型和写出结果；MedicalNet、WSI、规则 NLP 与 Transformer 的实现分别位于 `models/deep_learning/`、`models/pathology/` 和 `models/nlp/`。

当前已经接入的底层能力：

1. Clinic / Image / Mask 队列匹配
2. `.nii.gz` 完整预检、2D/3D/4D/向量逻辑通道拆分与 Image/Mask 绑定
3. Clinic 表 ID、生存列、分类标签和临床特征自动识别
4. 模态感知预处理：CT 保留 HU；MR/超声/未知模态在 ROI 内稳健归一化
5. 逐通道 PyRadiomics 自动 profile：Original / LoG / Wavelet + 一阶、2D/3D 形状与纹理特征
6. Deep Learning Backbone 选择与 torch 模型推理
7. Deep Learning 特征输出：`deep_features.csv` / `deep_feature_summary.json`
8. 生境分区与区域特征输出：单时间点 K=2-7（一键默认 K=4）、多时间点 T0/T1 delta
9. HE 病理切片工作流：`he_features.csv` / `he_feature_summary.json`
10. 融合特征表接口：`fusion_table.csv` / `fusion_summary.json`
11. 全流程文件契约：`pipeline_file_contracts.json`
12. 真实建模验证：L1 Logistic / L1 Cox、留出或交叉验证、KM / ROC / 校准 / DCA、模型文件和 Excel 报告

命令行调试入口：

```text
python -m pipeline.run_pipeline --task survival --experiment clinical_radiomics --clinic clinic.xlsx --images images --masks masks --output results
python -m pipeline.run_pipeline --task survival --experiment clinical_radiomics_dl --clinic clinic.xlsx --images images --masks masks --output results --dl-config results/deep_learning_model_config.json
python -m pipeline.run_pipeline --task survival --experiment clinical_radiomics_dl --clinic clinic.xlsx --images images --masks masks --output results --train-dl --dl-training-preset survival_free_foundation
python -m pipeline.run_pipeline --task survival --experiment clinical_habitat --clinic clinic.xlsx --images images --masks masks --output results --habitat-mode single_timepoint_traditional --habitats 4 --habitat-range 2,3,4,5,6,7
python -m pipeline.run_pipeline --task survival --experiment clinical_habitat --clinic clinic.xlsx --images images --masks masks --output results --habitat-mode dual_timepoint_delta --habitats 3
python -m pipeline.run_pipeline --task survival --experiment clinical_he --clinic clinic.xlsx --he he_slides_or_features --output results
python -m pipeline.step0_image_preprocess.image_preprocess --manifest results/queue_manifest.json --config pipeline/step0_image_preprocess/image_preprocess_default.json
python -m pipeline.step1_feature_extract.extract_features --manifest results/queue_manifest.json
python -m pipeline.step_deep_learning.extract_deep_features --manifest results/queue_manifest.json --config results/deep_learning_model_config.json
python -m pipeline.step_deep_learning.train_deep_model --manifest results/queue_manifest.json --config results/deep_learning_model_config.json --preset survival_free_foundation
python -m pipeline.step_habitat.habitat_features --manifest results/queue_manifest.json --mode single_timepoint_traditional --habitats 4 --habitat-range 2,3,4,5,6,7
python -m pipeline.step_pathology.he_features --task survival --clinic clinic.xlsx --he he_slides_or_features --output results
python -m pipeline.core.feature_fusion --manifest results/queue_manifest.json --sources clinic,rad,deep,habitat,he
python -m pipeline.core.file_contracts --output results/pipeline_file_contracts.json --experiment clinical_radiomics_dl
```

数据入口规则：

```text
Clinic: .xlsx / .xls / .csv，必须包含 ID
Image:  文件夹内必须是 .nii.gz；支持 <序列>/<ID>、<ID>/<序列>、<ID>_<序列> 及显式声明语义的 4D/向量 NIfTI
Mask:   文件夹内必须是 .nii.gz；支持逐通道 Mask、default/shared Mask 及正整数多标签 ROI
HE:     文件夹或文件，支持 .svs / .tif / .ndpi / .mrxs / .png / .jpg，或预计算 .csv / .xlsx 特征表
```

与 NIfTI 同名的 `.json` sidecar 可显式声明 `Modality`、`ChannelNames`、
`ChannelModalities`、`ChannelTimepoints`、`AxisSemantic`、`ComponentSemantic` 与 `SharedMask`。显式元数据优先；
多帧 4D 必须用 `AxisSemantic` + 完整 `ChannelNames` 区分 channel/time/echo/phase；向量 NIfTI
只有在 `ComponentSemantic="channel"` 且每个分量都有 `ChannelNames` 时才拆成逻辑通道，RGB、位移场、
张量或语义不明的 component 会拒绝，不能静默当成多模态。
缺失时系统只显示保守候选，低置信判断会走通用 profile，不会把文件名猜测当成已确认模态。

若数据集需要 `deid_mapping*.csv` / `id_mapping.csv`，自动发现只检查 Clinic、Image、Mask
共同数据根中的唯一候选，并且必须 100% 覆盖 Clinic 的源 ID。父/祖父目录中的通用
`mapping.csv`、多个候选、部分覆盖、多对一或链/环映射都会阻断，不能静默改写部分病例。
映射表按字符串读取，保留前导零、长 ID 和字面量 `NA`；`Imaging ID`、MRN 等链接身份列只在内存
中用于匹配，永不进入 `clinical_features.csv`、`matched_clinical.csv` 或下游模型特征，诊断只留
不可逆哈希短预览，不持久化原始标识。

`channel_plan_version=1` 是各步骤之间的强契约。只有真正没有该列的旧队列才允许回退 legacy
`image_channels/mask_channels`；非空 JSON 损坏、非对象条目、重复通道、非法 selector/ROI label
都会立即阻断，不能借回退路径静默丢掉模态 profile 或标签选择。

生存任务默认固定列：

```text
ID, OS_time, OS_event, PFS_time, PFS_event, DFS_time, DFS_event
```

其他临床特征列可以自由增加，系统会自动识别并保留。

影像预处理会生成：

```text
image_preprocess_config.json
image_preprocess_request.json
image_preprocess/preprocessed_queue.csv
image_preprocess/image_preprocess_summary.json
image_preprocess/standardized/images/{CASE_STORAGE}/{CHANNEL_STORAGE}.nii.gz
image_preprocess/standardized/masks/{CASE_STORAGE}/{CHANNEL_STORAGE}_mask.nii.gz
```

默认预处理由预检画像静默分流：CT 使用 `ct_hu_preserve_v1` 保留 HU 并配套 25 HU 固定 bin width；
MR、超声和低置信未知模态使用 ROI z-score、1%-99% 截断，并配套 0.25 的归一化固定 bin width。
所有正整数 ROI label 都会逐标签提取，不再默认压成 label 1。Image/Mask 网格不同时只在共同物理坐标中
最近邻重采样 Mask；这不是医学配准，DL/生境的跨通道体素融合还必须通过 ROI 重合门禁。

单层 3D NIfTI 会作为伪 2D 处理，`channel_plan` 同时记录 SimpleITK singleton 轴和反序后的
NumPy/PyRadiomics `force_2d_dimension`。两个轴声明、实际 size/shape 以及所有通道必须一致；
PyRadiomics 会按物理方向把伪 2D 临时折叠成真正 2D 后再计算 Original/LoG/Wavelet；配置声明的
LoG/Wavelet 若没有真实产出会失败，不会静默缺列。2D Deep Learning 按声明轴 squeeze 后保留完整平面，Habitat 以二维梯度、二维聚类和 `mm2`
面积计量，并在写 NIfTI 标签图时沿原轴恢复 singleton 几何。真实 3D 才能进入 3D 模型；
二维/伪二维输入不会通过插值伪造成 3D 体数据。Habitat 的 Gaussian、梯度和平滑核以及 DL 的
ROI bbox margin 均按 NIfTI spacing 换算为毫米并把实际像素/体素核与物理 FOV 写入审计元数据。

不传 `--settings` 才会使用逐通道自动 profile。`--settings` 是有意的全局专家覆盖；CT/MR 等异构通道
不能共享一份全局 YAML，预检会阻止这种配置。实际 profile、参数哈希和 label 策略写入
`feature_extraction_parameters.json`。

临床 + Radiomics + Deep Learning 路线会额外生成：

```text
deep_learning_model_config.json
deep_learning_model_request.json
deep_features.csv
deep_feature_summary.json
fusion_table.csv
fusion_summary.json
analysis/model_comparison_predictions.csv
analysis/model_comparison_bootstrap.csv
analysis/deep_result_manifest.json
analysis/deep_performance_dashboard.png
analysis/deep_feature_diagnostics.png
analysis/deep_prediction_consistency.png
analysis/deep_attention_atlas.png (when current-run image/model evidence is traceable)
analysis/deep_patch_attribution.png (when current-run patch attribution is estimable)
analysis/deep_patient_explanations.png (when current-run patient explanation is estimable)
```

当前支持的结构包括 ResNet18、ResNet50、DenseNet121、EfficientNet-B0、ViT、Swin Transformer、Medical Transformer、3D ResNet18、3D ResNet50。

说明：默认 `engine=torch` 会执行真实模型前向推理。2D 模型默认使用 torchvision ImageNet 权重，首次使用可能需要联网下载；配置 `weightPath` 后优先加载本地训练权重。只有显式指定 `--dl-engine interface` 时才会生成 `interface_stub` 排查特征，接口特征不能用于正式研究。

建模阶段按同一折叠保存各模态分支的 OOF/留出预测和 bootstrap 分布，再组合成性能总览、深度特征诊断与预测一致性图。医学图像解释只在本轮权重、输入、深度特征和评估预测能够互相校验时生成；证据不足会在 `deep_result_manifest.json` 中写入 `unavailable_with_reason`，不会复用旧图或生成示意结果。分类随机划分按结局分层并记录随机种子；无法从文件名证明患者身份的数据必须标注为“图像文件级探索性划分”，不得描述为患者级或外部验证。

Deep Learning 训练会额外生成：

```text
deep_training/deep_model_weights.pt
deep_training/training_history.csv
deep_training/deep_training_summary.json
```

说明：`--train-dl` 会先基于当前队列和预处理后的 NIfTI 训练权重，再把 `weightPath` 回写到 `deep_learning_model_config.json`，随后用该权重提取 `deep_features.csv`。训练不面向学员开放 epoch、lr、target 等自由输入，而是通过模板 ID 固定组合；生存任务可选 `survival_free_foundation`、`survival_vip_finetune`、`survival_vip_3d_mri`，分类任务可选 `classification_free_foundation`、`classification_vip_finetune`、`classification_vip_3d_mri`。分类模板会自动识别临床表中的分类标签；生存模板默认使用 OS time/event 做 Cox partial likelihood 训练风险头。所有训练都读取 `image_preprocess/preprocessed_queue.csv`，因此物理网格重采样、逐通道 ROI 策略和模态感知归一化与推理保持一致；多通道体素融合使用通过重合门禁后的 ROI 交集。

临床 + 生境路线会额外生成：

```text
habitat_request.json
habitat/habitat_backend_config.json
habitat/habitat_map_index.csv
habitat_features.csv
habitat_feature_summary.json
fusion_table.csv
fusion_summary.json
```

说明：生境模块会按照 `habitat_map_index.csv` 为每个病例输出 `*_habitat.nii.gz`，并生成区域体积、强度、纹理和边界特征。`single_timepoint_traditional` 在每轮本地版本中为每名患者只计算一次局部影像组学描述符图，以 development 患者等权样本学习并冻结 scaler/centroids，再从同一描述符版本重组 K=2-7 亚区；一键流程默认 K=4。`dual_timepoint_delta` 会读取 T0/T1 序列，分别生成生境亚区并输出亚区变化特征。

临床 + HE 路线会额外生成：

```text
he_feature_request.json
he_queue/matched_he.csv
he_queue/unmatched_he.csv
he_features.csv
he_feature_summary.json
fusion_table.csv
fusion_summary.json
```

说明：HE 模块支持直接读取外部预计算 HE 特征表；如果输入是切片文件夹，会先按文件名和 Clinic ID 建立 HE 队列，并生成 `he_feature_request.json`，用于后续接入 OpenSlide 切块、组织检测、染色归一化和病理基础模型 embedding。

建模完成后统一生成：

```text
analysis/analysis_summary.json
analysis/analysis_report.xlsx
analysis/selected_features.csv
analysis/classifier.pkl 或 analysis/cox_model.pkl
analysis/lasso_feature_selection.png
analysis/feature_correlation_heatmap.png
analysis/calibration_curve.png
analysis/decision_curve.png
analysis/roc_curve.png 或 analysis/km_risk_stratification.png
```

当样本量足够时，指标来自固定随机种子的分层留出集；小样本分类使用 out-of-fold 预测。生存事件过少时会明确标记 `apparent_small_sample`，不能把表观指标解释为外部验证性能。

Pipeline 在首次写入前用 `.pipeline_runtime/output_ownership.json` 绑定 Output 的规范绝对路径。
旧版 v1 checkpoint 只有在任务/路线一致、所有已记录产物仍位于当前 Output 且 v1 签名有效、
`queue_manifest.outputs.outputDir` 精确指向当前目录、整棵目录无 symlink/junction 时，才会一次性
归档并迁移为不可复用的 v2 隔离 checkpoint；下一次运行仍会按新实现完整失效重算。复制过的、
产物越界或证据不完整的旧 Output 会明确要求新空目录，系统不会自动认领或清理。当前 checkpoint
对目录产物记录逐文件相对路径、大小、时间和 SHA-256；失效时只删除明确记录的普通文件，发现
用户后来放入的未知文件就保留并停止覆盖。输入、Output、预计算表、报告和渲染树的每一级祖先及
子项都用 `lstat` 拒绝 symlink/junction，不能通过链接把患者数据读出或把清理写到 Output 外。
