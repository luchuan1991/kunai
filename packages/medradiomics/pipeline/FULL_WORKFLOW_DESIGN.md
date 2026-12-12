# 影像组学系统全流程底座设计

这份文档用于统一产品页面、命令行、教学规范和底层代码接口。

## 1. 输入文件类型

| 模块 | 文件类型 | 强制规则 |
| --- | --- | --- |
| Clinic | `.xlsx` / `.xls` / `.csv` | 必须包含 `ID` 列 |
| 生存结局 | Clinic 表内列 | 支持 `OS_time` + `OS_event`、`PFS_time` + `PFS_event`、`DFS_time` + `DFS_event`；每次分析只选择一组完整终点 |
| 分类标签 | Clinic 表内列 | 默认识别 `label`，兼容 `group` / `class` / `target` / `y` |
| Image | `.nii.gz` 文件夹 | 支持 `<序列>/<ID>`、`<ID>/<序列>`、`<ID>_<序列>`；4D/向量必须通过 sidecar 显式声明轴/分量语义 |
| Mask | `.nii.gz` 文件夹 | 支持逐通道、default/shared、4D selector 与正整数多标签 ROI |
| 预计算 Deep 特征 | `.csv` / `.xlsx` / `.xls` | 必须包含 `ID` 列 |
| 预计算生境特征 | `.csv` / `.xlsx` / `.xls` | 必须包含 `ID` 列 |
| 图像输出 | `.png` / `.jpg` / `.jpeg` / `.svg` / `.pdf` | 图像风格模块会写入 `figure_style.json` 供导出器读取 |

## 2. 全流程顺序

1. 队列匹配  
   读取 Clinic、Image、Mask，按 ID 生成匹配队列。

2. 影像预处理与归一化  
   读取 `queue_manifest.json`，输出标准化后的 Image/Mask 和 `preprocessed_queue.csv`。

3. Radiomics 特征提取  
   优先读取 `preprocessed_queue.csv`，再调用 PyRadiomics。

4. Deep Learning 特征接口  
   读取 Backbone 配置和预处理队列，输出 `deep_features.csv`。

5. 生境分区与区域特征接口  
   读取预处理队列，输出生境分区请求、Map 索引和 `habitat_features.csv`。

6. 特征融合  
   将临床、Radiomics、Deep、生境特征按 `ID` 合并为 `fusion_table.csv`。

7. 建模与验证  
   生存任务执行 L1 惩罚 Cox，分类任务执行 L1 Logistic；大样本使用分层留出集，小样本使用交叉验证或明确标记的开发集评估。输出真实 LASSO、相关性、森林图、KM、ROC、DCA 和校准曲线。

8. 报告与图像风格  
   读取 `figure_style.json`，统一输出 KM、ROC、LASSO、Cox、森林图等结果图风格。

## 3. 预处理默认规则

默认配置文件：

```text
pipeline/step0_image_preprocess/image_preprocess_default.json
```

默认策略由预检画像逐通道路由：

- CT：`ct_hu_preserve_v1`，保留 HU，Radiomics 固定 bin width 25。
- MR：`mr_roi_zscore_v1`，ROI z-score + 1%-99% 截断，固定 bin width 0.25。
- 超声：`us_roi_zscore_v1`，ROI z-score + 1%-99% 截断，固定 bin width 0.25。
- 低置信未知模态：`generic_roi_zscore_v1`，保守通用处理，不把候选类型当确认值。
- `resampleSpacing`: `null`；默认保留原始 spacing。
- `forceMaskBinary`: `false`；保留并逐标签校验所有正整数 ROI。

设计理由：

- CT 强度具有 HU 语义，不能与 MR/超声共用 z-score + 同一 bin width。
- 默认不强制统一 spacing；如课题指定 spacing，Mask 使用最近邻，Image 使用 B-spline。
- Image/Mask 网格差异只做共同物理坐标下的重采样，不等于配准；DL/生境还需 ROI 重合门禁。
- sidecar 显式 `ChannelModalities` / `ChannelTimepoints` / `AxisSemantic` / `ComponentSemantic` 优先于保守推断；向量只有 `ComponentSemantic=channel` 且完整 `ChannelNames` 时才拆分，RGB/位移/张量 fail closed。
- 单层 3D 的 SimpleITK singleton 轴与反序 NumPy `force_2d_dimension` 必须同时声明并相互校验；DL/生境按该轴处理为真实二维平面，3D 模型拒绝二维输入。
- PyRadiomics 对伪 2D 先做保留物理方向的真 2D 折叠，再执行 Original/LoG/Wavelet；声明变换未产出时 fail closed。
- Habitat 的局部均值、物理梯度、平滑核与 DL ROI margin 按 spacing 使用毫米单位，并记录实际核/FOV。
- 自动去标识映射只接受三类输入共同数据根的唯一候选和 Clinic 100% 覆盖；父级猜测、部分映射、多对一、链/环映射全部 fail closed；所有链接身份列都从模型和导出表剔除。
- 版本化 `channel_plan` 一旦存在就严格解析；损坏 JSON、重复通道、非法 selector 或 ROI label 不允许回退 legacy 字段。

## 4. 标准输出文件

队列匹配：

```text
queue_manifest.json
queue_match/matched_cohort.csv
queue_match/unmatched_cohort.csv
queue_match/clinical_features.csv
```

影像预处理：

```text
image_preprocess_config.json
image_preprocess_request.json
image_preprocess/preprocessed_queue.csv
image_preprocess/image_preprocess_summary.json
image_preprocess/standardized/images/{CASE_STORAGE}/{CHANNEL_STORAGE}.nii.gz
image_preprocess/standardized/masks/{CASE_STORAGE}/{CHANNEL_STORAGE}_mask.nii.gz
```

Radiomics：

```text
features.csv
feature_extraction_summary.json
feature_extraction_parameters.json
```

Deep Learning：

```text
deep_learning_model_config.json
deep_learning_model_request.json
deep_features.csv
deep_feature_summary.json
```

生境：

```text
habitat_request.json
habitat/habitat_backend_config.json
habitat/habitat_map_index.csv
habitat_features.csv
habitat_feature_summary.json
```

融合：

```text
fusion_table.csv
fusion_summary.json
```

文件契约：

```text
pipeline_file_contracts.json
```

## 5. 当前已落地与待替换边界

已真实落地：

- 文件格式校验
- Clinic 表读取与字段识别
- Image/Mask `.nii.gz` 强制校验
- 队列匹配
- SimpleITK 影像预处理、物理网格重采样、跨通道 ROI 重合门禁与模态感知归一化
- PyRadiomics 特征提取接口
- Deep Learning Backbone 配置落盘、真实 torch 前向推理与本地权重训练/加载
- 单时间点多 K 生境聚类、双时间点 delta 特征与真实 NIfTI 分区图
- 临床/Radiomics/Deep/Habitat 融合表
- 图像风格配置接口
- L1 Logistic 分类、分层留出/交叉验证、ROC、校准和 DCA
- L1 惩罚 Cox、C-index、KM、log-rank、森林图和时间点 ROC
- 可复用 `classifier.pkl` / `cox_model.pkl` 与 Excel 分析报告

当前仍属于基础接口、需要后续接入专项模型的边界：

- HE 原始 WSI 当前完成队列与文件级特征；正式病理基础模型 embedding 仍需接入。
- 报告路线当前完成基础文本结构化；医学 NER、否定识别和 Clinical-BERT/LLM embedding 仍需接入。
- 数字孪生当前完成多模态缺失图谱与特征融合；患者相似网络、因果反事实和响应模拟仍需专项验证。
- 2D DL 支持 torchvision ImageNet 权重与本地训练权重；3D 医学预训练权重需要后续按具体课题接入。

任何接口模式都会在 summary 的 `mode` / `note` 中明确标记，不能作为正式研究结果冒充真实模型输出。

Output 在患者派生产物写入前必须持有绑定规范绝对路径的 ownership marker。历史 v1 Output
只允许经过 task/route、全量 artifact v1 签名、queue manifest 根路径和无 reparse 点验证后原地归档；
迁移 checkpoint 不复用旧科学结果。复制目录、越界 artifact 或证据缺失时必须改用新空目录。
v2 目录 artifact 保存逐文件清单，失效清理只移除明确记录的普通文件；未知内容一律保留并阻断覆盖。
所有输入、Output、预计算表、正式报告与渲染复制均逐组件拒绝 symlink/junction。

## 6. 命令行接口

```text
python -m pipeline.run_pipeline --task survival --experiment clinical_radiomics --clinic clinic.xlsx --images images --masks masks --output results
python -m pipeline.run_pipeline --task survival --experiment clinical_radiomics_dl --clinic clinic.xlsx --images images --masks masks --output results --dl-config results/deep_learning_model_config.json
python -m pipeline.run_pipeline --task survival --experiment clinical_habitat --clinic clinic.xlsx --images images --masks masks --output results --habitats 3
python -m pipeline.step0_image_preprocess.image_preprocess --manifest results/queue_manifest.json --config pipeline/step0_image_preprocess/image_preprocess_default.json
python -m pipeline.step1_feature_extract.extract_features --manifest results/queue_manifest.json
python -m pipeline.step_deep_learning.extract_deep_features --manifest results/queue_manifest.json --config results/deep_learning_model_config.json
python -m pipeline.step_habitat.habitat_features --manifest results/queue_manifest.json --habitats 3
python -m pipeline.core.feature_fusion --manifest results/queue_manifest.json --sources clinic,rad,deep,habitat
python -m pipeline.core.file_contracts --output results/pipeline_file_contracts.json --experiment clinical_radiomics_dl
```

## 7. 产品建议

页面上仍然只需要学员填写 Clinic / Image / Mask / Output。  
Deep Learning 模型选择、生境分区策略、图像风格都应该作为“高级配置模块”存在，不要要求学员额外理解底层路径。

下一阶段推荐按这个优先级继续补：

1. 外部验证队列、重复嵌套交叉验证、bootstrap 置信区间和模型比较。
2. 多中心重采样与 ComBat/Longitudinal ComBat 批次校正。
3. HE 原始 WSI 的 OpenSlide 切块、染色归一化和病理基础模型 embedding。
4. 报告 NLP 的医学实体、否定、时间线与 Clinical-BERT/LLM embedding。
5. 3D 医学影像预训练权重、正式超参数验证与模型校准。
6. 数字孪生的患者相似网络、纵向轨迹、因果反事实和响应模拟。
7. 面向投稿的 Word/PDF 自动报告与结果溯源清单。
