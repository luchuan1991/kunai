# HuangSir 功能迁移对照表

来源：`HuangSir-Radiomics-Linux-x86_64-v0.6.21-r41 docs/LINUX_FUNCTION_LEDGER.md`（212 条）

处置说明：**已迁移**=本库有等价实现；**等价替代**=用其他能力线实现；**部分迁移**=核心可用但有缺口；**不迁移**=无关或依赖外部商业组件。

## 总体

- 条目总数：212
- 可直接使用（已迁移+等价替代）：49（占全部 23%）
- **HuangSir Linux 版已实现的 39 条中，本库可直接使用 85%**（其余为部分迁移：写明缺口）
- 另有 10 条属身份授权/安装发布（商业基础设施，不属算法迁移）
- 未迁移且 HuangSir 本身亦未实现：66 条（不是迁移缺口）
- 处置分布：{'不迁移': 79, '已迁移': 31, '部分迁移': 84, '等价替代': 18}
- HuangSir 原状态：{'已合并': 31, '已实现待验': 13, '已验证': 5, '未实现': 163}

## 普通工具箱（28 条）

处置分布：{'不迁移': 3, '已迁移': 16, '部分迁移': 2, '等价替代': 7}

| 条目 | 名称 | 原状态 | 处置 | kunai_std 入口 | 说明 |
|---|---|---|---|---|---|
| `route.toolbox` | 科研工具箱 | 已合并 | 不迁移 | `-` | 未分类条目 |
| `toolbox.image_convert` | 医学图像Nii格式转化 | 已合并 | 已迁移 | `radiomics.datasets.load_any/write_nifti` | NIfTI/DICOM/图片读写自实现，无需 SimpleITK |
| `toolbox.ctp_workbench` | CTP 四维影像工作台 | 已实现待验 | 不迁移 | `-` | CTP 4D 灌注专用解析与动态 NIfTI，需其专用采集链 |
| `toolbox.itksnap_compatibility` | ITK-SNAP 版本兼容 | 已合并 | 不迁移 | `-` | 外部软件（ITK-SNAP）兼容说明，非算法能力 |
| `toolbox.multimodal_image_registration` | 多模态影像配准 | 已合并 | 部分迁移 | `radiomics.preprocess.resample_like` | 网格对齐已实现；刚性/形变配准需 SimpleITK，未迁移 |
| `toolbox.jpg_crop_anonymizer` | 超声 JPG/PNG 批量裁剪脱敏 | 已合并 | 已迁移 | `radiomics.tools.anonymize_file` | 四角遮盖 + NIfTI/JPG 双通道 |
| `toolbox.image_super_resolution` | 医学影像超分重建（研究增强） | 已合并 | 部分迁移 | `radiomics.preprocess.super_resample` | bicubic 插值基线；AI 超分需其模型资源，未迁移 |
| `toolbox.image_batch_preprocess` | 图像批量预处理 | 已合并 | 已迁移 | `radiomics.preprocess.preprocess_case` | 裁剪→重采样→归一化→去噪，顺序与 HuangSir 一致 |
| `toolbox.roi_regions` | 瘤内留周ROI生成 | 已合并 | 已迁移 | `radiomics.roi.multi_region` | 按毫米定义瘤内/瘤周环，距离变换实现 |
| `toolbox.radiomics_texture_maps` | 影像组学纹理图 | 已合并 | 已迁移 | `radiomics.tools.texture_map` | 局部熵/对比度/均值三种纹理图 |
| `toolbox.stats_workbench` | 统计分析与论文三线表 | 已合并 | 等价替代 | `kunai_std.stats` | 11 个统计方法 + 三线表 + Word/HTML |
| `toolbox.research_plotting` | 科研绘图 | 已合并 | 等价替代 | `kunai_std.core.io.style + radiomics.tools` | 期刊图风格（300dpi/无上右框）+ 特征热图/纹理图 |
| `toolbox.tabular_ml` | 结构化数据机器学习分析 | 已合并 | 等价替代 | `kunai_std.ml` | 划分/编码/筛选/建模/评价/解释全链 |
| `toolbox.public_database_hub` | 公共数据库集合 | 已合并 | 等价替代 | `kunai_std.llm.rag` | 公共数据库资料检索走本地 RAG |
| `toolbox.open_literature_assistant` | 医学影像 AI、影像组学与生物机制文献助手 | 已合并 | 等价替代 | `kunai_std.llm + agent` | 文献问答走 RAG + 工具智能体 |
| `toolbox.literature_compilation` | 文献汇编 | 已验证 | 等价替代 | `kunai_std.llm.rag` | 文献汇编=检索+摘要+引用 |
| `toolbox.protocol_planner` | 技术路线蓝图浏览器 | 已合并 | 等价替代 | `kunai_std.agent.plan` | 研究路线建议由提示模板+工具规划给出 |
| `format.image_convert.png` | 医学图像Nii格式转化 · .png | 已合并 | 已迁移 | `radiomics.datasets` | 图像格式转换：NIfTI/NRRD/DICOM/JPG 读写 |
| `format.image_convert.jpg` | 医学图像Nii格式转化 · .jpg | 已合并 | 已迁移 | `radiomics.datasets` | 图像格式转换：NIfTI/NRRD/DICOM/JPG 读写 |
| `format.image_convert.jpeg` | 医学图像Nii格式转化 · .jpeg | 已合并 | 已迁移 | `radiomics.datasets` | 图像格式转换：NIfTI/NRRD/DICOM/JPG 读写 |
| `format.image_convert.bmp` | 医学图像Nii格式转化 · .bmp | 未实现 | 已迁移 | `radiomics.datasets` | 图像格式转换：NIfTI/NRRD/DICOM/JPG 读写 |
| `format.image_convert.tif` | 医学图像Nii格式转化 · .tif | 未实现 | 已迁移 | `radiomics.datasets` | 图像格式转换：NIfTI/NRRD/DICOM/JPG 读写 |
| `format.image_convert.tiff` | 医学图像Nii格式转化 · .tiff | 未实现 | 已迁移 | `radiomics.datasets` | 图像格式转换：NIfTI/NRRD/DICOM/JPG 读写 |
| `format.image_convert.nrrd` | 医学图像Nii格式转化 · .nrrd | 已合并 | 已迁移 | `radiomics.datasets` | 图像格式转换：NIfTI/NRRD/DICOM/JPG 读写 |
| `format.image_convert.nhdr` | 医学图像Nii格式转化 · .nhdr | 未实现 | 已迁移 | `radiomics.datasets` | 图像格式转换：NIfTI/NRRD/DICOM/JPG 读写 |
| `format.image_convert.dcm` | 医学图像Nii格式转化 · .dcm | 未实现 | 已迁移 | `radiomics.datasets` | 图像格式转换：NIfTI/NRRD/DICOM/JPG 读写 |
| `format.image_convert.ima` | 医学图像Nii格式转化 · .ima | 未实现 | 已迁移 | `radiomics.datasets` | 图像格式转换：NIfTI/NRRD/DICOM/JPG 读写 |
| `format.image_convert.dic` | 医学图像Nii格式转化 · .dic | 未实现 | 已迁移 | `radiomics.datasets` | 图像格式转换：NIfTI/NRRD/DICOM/JPG 读写 |

## 传统影像主流程（9 条）

处置分布：{'已迁移': 9}

| 条目 | 名称 | 原状态 | 处置 | kunai_std 入口 | 说明 |
|---|---|---|---|---|---|
| `route.solution_beginner` | 一键模式 | 已合并 | 已迁移 | `radiomics.pipeline` | 一键/引导/专家三种模式由 CLI 参数与配置替代 |
| `route.solution_guided` | 引导模式 | 已合并 | 已迁移 | `radiomics.pipeline` | 一键/引导/专家三种模式由 CLI 参数与配置替代 |
| `route.solution_expert` | 专家模式 | 已合并 | 已迁移 | `radiomics.pipeline` | 一键/引导/专家三种模式由 CLI 参数与配置替代 |
| `workflow.survival.clinical_radiomics.beginner` | 生存任务 · 临床 + Radiomics · 一键模式 | 已合并 | 已迁移 | `radiomics.pipeline.run_pipeline` | 生存流水线（Cox+KM 分层+C-index） |
| `workflow.survival.clinical_radiomics.guided` | 生存任务 · 临床 + Radiomics · 引导模式 | 已合并 | 已迁移 | `radiomics.pipeline` | 一键/引导/专家三种模式由 CLI 参数与配置替代 |
| `workflow.survival.clinical_radiomics.expert` | 生存任务 · 临床 + Radiomics · 专家模式 | 已合并 | 已迁移 | `radiomics.pipeline` | 一键/引导/专家三种模式由 CLI 参数与配置替代 |
| `workflow.classification.clinical_radiomics.beginner` | 分类任务 · 临床 + Radiomics · 一键模式 | 已合并 | 已迁移 | `radiomics.pipeline.run_pipeline` | 分类流水线（筛选→建模→校准/DCA） |
| `workflow.classification.clinical_radiomics.guided` | 分类任务 · 临床 + Radiomics · 引导模式 | 已合并 | 已迁移 | `radiomics.pipeline` | 一键/引导/专家三种模式由 CLI 参数与配置替代 |
| `workflow.classification.clinical_radiomics.expert` | 分类任务 · 临床 + Radiomics · 专家模式 | 已合并 | 已迁移 | `radiomics.pipeline` | 一键/引导/专家三种模式由 CLI 参数与配置替代 |

## 高级影像（96 条）

处置分布：{'部分迁移': 78, '已迁移': 6, '不迁移': 12}

| 条目 | 名称 | 原状态 | 处置 | kunai_std 入口 | 说明 |
|---|---|---|---|---|---|
| `workflow.survival.clinical_radiomics_dl.beginner` | 生存任务 · 临床 + Radiomics + Deep Learning · 一键模式 | 未实现 | 部分迁移 | `kunai_std.dl` | DL 训练/特征/推理已具备；与组学的特征级融合需按方案接线 |
| `workflow.survival.clinical_radiomics_dl.guided` | 生存任务 · 临床 + Radiomics + Deep Learning · 引导模式 | 未实现 | 部分迁移 | `kunai_std.dl` | DL 训练/特征/推理已具备；与组学的特征级融合需按方案接线 |
| `workflow.survival.clinical_radiomics_dl.expert` | 生存任务 · 临床 + Radiomics + Deep Learning · 专家模式 | 未实现 | 部分迁移 | `kunai_std.dl` | DL 训练/特征/推理已具备；与组学的特征级融合需按方案接线 |
| `workflow.survival.multimodal_fusion.guided` | 生存任务 · 多模态影像融合 · 引导模式 | 未实现 | 部分迁移 | `kunai_std.dl.extract_features + radiomics.table` | 特征级融合可用；影像级融合依赖配准（未迁移） |
| `workflow.survival.multimodal_fusion.expert` | 生存任务 · 多模态影像融合 · 专家模式 | 未实现 | 部分迁移 | `kunai_std.dl.extract_features + radiomics.table` | 特征级融合可用；影像级融合依赖配准（未迁移） |
| `workflow.survival.clinical_habitat.beginner` | 生存任务 · 临床 + 生境 · 一键模式 | 未实现 | 已迁移 | `radiomics.roi.habitat_partition` | ROI 内强度 k-means 生境分区 + 体积/占比统计 |
| `workflow.survival.clinical_habitat.guided` | 生存任务 · 临床 + 生境 · 引导模式 | 未实现 | 已迁移 | `radiomics.roi.habitat_partition` | ROI 内强度 k-means 生境分区 + 体积/占比统计 |
| `workflow.survival.clinical_habitat.expert` | 生存任务 · 临床 + 生境 · 专家模式 | 未实现 | 已迁移 | `radiomics.roi.habitat_partition` | ROI 内强度 k-means 生境分区 + 体积/占比统计 |
| `workflow.survival.clinical_he.beginner` | 生存任务 · 临床 + HE 病理组学 · 一键模式 | 未实现 | 不迁移 | `-` | HE/WSI 需切片读取器与病理基础模型，属主仓 meddl/病理线 |
| `workflow.survival.clinical_he.guided` | 生存任务 · 临床 + HE 病理组学 · 引导模式 | 未实现 | 不迁移 | `-` | HE/WSI 需切片读取器与病理基础模型，属主仓 meddl/病理线 |
| `workflow.survival.clinical_he.expert` | 生存任务 · 临床 + HE 病理组学 · 专家模式 | 未实现 | 不迁移 | `-` | HE/WSI 需切片读取器与病理基础模型，属主仓 meddl/病理线 |
| `workflow.survival.clinical_report.beginner` | 生存任务 · 临床 + 报告 · 一键模式 | 未实现 | 部分迁移 | `kunai_std.llm.rag` | 报告文本结构化走 RAG；transformer 报告抽取未迁移 |
| `workflow.survival.clinical_report.guided` | 生存任务 · 临床 + 报告 · 引导模式 | 未实现 | 部分迁移 | `kunai_std.llm.rag` | 报告文本结构化走 RAG；transformer 报告抽取未迁移 |
| `workflow.survival.clinical_report.expert` | 生存任务 · 临床 + 报告 · 专家模式 | 未实现 | 部分迁移 | `kunai_std.llm.rag` | 报告文本结构化走 RAG；transformer 报告抽取未迁移 |
| `workflow.survival.digital_twin.beginner` | 生存任务 · 数字孪生 · 一键模式 | 未实现 | 不迁移 | `-` | 数字孪生需时序随访建模与专用数据，未迁移 |
| `workflow.survival.digital_twin.guided` | 生存任务 · 数字孪生 · 引导模式 | 未实现 | 不迁移 | `-` | 数字孪生需时序随访建模与专用数据，未迁移 |
| `workflow.survival.digital_twin.expert` | 生存任务 · 数字孪生 · 专家模式 | 未实现 | 不迁移 | `-` | 数字孪生需时序随访建模与专用数据，未迁移 |
| `workflow.classification.clinical_radiomics_dl.beginner` | 分类任务 · 临床 + Radiomics + Deep Learning · 一键模式 | 未实现 | 部分迁移 | `kunai_std.dl` | DL 训练/特征/推理已具备；与组学的特征级融合需按方案接线 |
| `workflow.classification.clinical_radiomics_dl.guided` | 分类任务 · 临床 + Radiomics + Deep Learning · 引导模式 | 未实现 | 部分迁移 | `kunai_std.dl` | DL 训练/特征/推理已具备；与组学的特征级融合需按方案接线 |
| `workflow.classification.clinical_radiomics_dl.expert` | 分类任务 · 临床 + Radiomics + Deep Learning · 专家模式 | 未实现 | 部分迁移 | `kunai_std.dl` | DL 训练/特征/推理已具备；与组学的特征级融合需按方案接线 |
| `workflow.classification.multimodal_fusion.guided` | 分类任务 · 多模态影像融合 · 引导模式 | 未实现 | 部分迁移 | `kunai_std.dl.extract_features + radiomics.table` | 特征级融合可用；影像级融合依赖配准（未迁移） |
| `workflow.classification.multimodal_fusion.expert` | 分类任务 · 多模态影像融合 · 专家模式 | 未实现 | 部分迁移 | `kunai_std.dl.extract_features + radiomics.table` | 特征级融合可用；影像级融合依赖配准（未迁移） |
| `workflow.classification.clinical_habitat.beginner` | 分类任务 · 临床 + 生境 · 一键模式 | 未实现 | 已迁移 | `radiomics.roi.habitat_partition` | ROI 内强度 k-means 生境分区 + 体积/占比统计 |
| `workflow.classification.clinical_habitat.guided` | 分类任务 · 临床 + 生境 · 引导模式 | 未实现 | 已迁移 | `radiomics.roi.habitat_partition` | ROI 内强度 k-means 生境分区 + 体积/占比统计 |
| `workflow.classification.clinical_habitat.expert` | 分类任务 · 临床 + 生境 · 专家模式 | 未实现 | 已迁移 | `radiomics.roi.habitat_partition` | ROI 内强度 k-means 生境分区 + 体积/占比统计 |
| `workflow.classification.clinical_he.beginner` | 分类任务 · 临床 + HE 病理组学 · 一键模式 | 未实现 | 不迁移 | `-` | HE/WSI 需切片读取器与病理基础模型，属主仓 meddl/病理线 |
| `workflow.classification.clinical_he.guided` | 分类任务 · 临床 + HE 病理组学 · 引导模式 | 未实现 | 不迁移 | `-` | HE/WSI 需切片读取器与病理基础模型，属主仓 meddl/病理线 |
| `workflow.classification.clinical_he.expert` | 分类任务 · 临床 + HE 病理组学 · 专家模式 | 未实现 | 不迁移 | `-` | HE/WSI 需切片读取器与病理基础模型，属主仓 meddl/病理线 |
| `workflow.classification.clinical_report.beginner` | 分类任务 · 临床 + 报告 · 一键模式 | 未实现 | 部分迁移 | `kunai_std.llm.rag` | 报告文本结构化走 RAG；transformer 报告抽取未迁移 |
| `workflow.classification.clinical_report.guided` | 分类任务 · 临床 + 报告 · 引导模式 | 未实现 | 部分迁移 | `kunai_std.llm.rag` | 报告文本结构化走 RAG；transformer 报告抽取未迁移 |
| `workflow.classification.clinical_report.expert` | 分类任务 · 临床 + 报告 · 专家模式 | 未实现 | 部分迁移 | `kunai_std.llm.rag` | 报告文本结构化走 RAG；transformer 报告抽取未迁移 |
| `workflow.classification.digital_twin.beginner` | 分类任务 · 数字孪生 · 一键模式 | 未实现 | 不迁移 | `-` | 数字孪生需时序随访建模与专用数据，未迁移 |
| `workflow.classification.digital_twin.guided` | 分类任务 · 数字孪生 · 引导模式 | 未实现 | 不迁移 | `-` | 数字孪生需时序随访建模与专用数据，未迁移 |
| `workflow.classification.digital_twin.expert` | 分类任务 · 数字孪生 · 专家模式 | 未实现 | 不迁移 | `-` | 数字孪生需时序随访建模与专用数据，未迁移 |
| `model.resnet18` | ResNet18（CNN 经典） | 未实现 | 部分迁移 | `kunai_std.dl.build_model` | resnet/densenet 等骨干已支持；官方权重与许可需自备 |
| `model.resnet34` | ResNet34（CNN 经典） | 未实现 | 部分迁移 | `kunai_std.dl.build_model` | resnet/densenet 等骨干已支持；官方权重与许可需自备 |
| `model.resnet50` | ResNet50（CNN 经典） | 未实现 | 部分迁移 | `kunai_std.dl.build_model` | resnet/densenet 等骨干已支持；官方权重与许可需自备 |
| `model.resnet101` | ResNet101（CNN 经典） | 未实现 | 部分迁移 | `kunai_std.dl.build_model` | resnet/densenet 等骨干已支持；官方权重与许可需自备 |
| `model.resnet152` | ResNet152（CNN 经典） | 未实现 | 部分迁移 | `kunai_std.dl.build_model` | resnet/densenet 等骨干已支持；官方权重与许可需自备 |
| `model.resnext50_32x4d` | ResNeXt50-32x4d（CNN 经典） | 未实现 | 部分迁移 | `kunai_std.dl.build_model` | resnet/densenet 等骨干已支持；官方权重与许可需自备 |
| `model.resnext101_32x8d` | ResNeXt101-32x8d（CNN 经典） | 未实现 | 部分迁移 | `kunai_std.dl.build_model` | resnet/densenet 等骨干已支持；官方权重与许可需自备 |
| `model.resnext101_64x4d` | ResNeXt101-64x4d（CNN 经典） | 未实现 | 部分迁移 | `kunai_std.dl.build_model` | resnet/densenet 等骨干已支持；官方权重与许可需自备 |
| `model.wide_resnet50_2` | Wide ResNet50-2（CNN 经典） | 未实现 | 部分迁移 | `kunai_std.dl.build_model` | resnet/densenet 等骨干已支持；官方权重与许可需自备 |
| `model.wide_resnet101_2` | Wide ResNet101-2（CNN 经典） | 未实现 | 部分迁移 | `kunai_std.dl.build_model` | resnet/densenet 等骨干已支持；官方权重与许可需自备 |
| `model.densenet121` | DenseNet121（CNN 经典） | 未实现 | 部分迁移 | `kunai_std.dl.build_model` | resnet/densenet 等骨干已支持；官方权重与许可需自备 |
| `model.densenet161` | DenseNet161（CNN 经典） | 未实现 | 部分迁移 | `kunai_std.dl.build_model` | resnet/densenet 等骨干已支持；官方权重与许可需自备 |
| `model.densenet169` | DenseNet169（CNN 经典） | 未实现 | 部分迁移 | `kunai_std.dl.build_model` | resnet/densenet 等骨干已支持；官方权重与许可需自备 |
| `model.densenet201` | DenseNet201（CNN 经典） | 未实现 | 部分迁移 | `kunai_std.dl.build_model` | resnet/densenet 等骨干已支持；官方权重与许可需自备 |
| `model.efficientnet_b0` | EfficientNet-B0（CNN 经典） | 未实现 | 部分迁移 | `kunai_std.dl.build_model` | resnet/densenet 等骨干已支持；官方权重与许可需自备 |
| `model.efficientnet_b1` | EfficientNet-B1（CNN 经典） | 未实现 | 部分迁移 | `kunai_std.dl.build_model` | resnet/densenet 等骨干已支持；官方权重与许可需自备 |
| `model.efficientnet_b2` | EfficientNet-B2（CNN 经典） | 未实现 | 部分迁移 | `kunai_std.dl.build_model` | resnet/densenet 等骨干已支持；官方权重与许可需自备 |
| `model.efficientnet_b3` | EfficientNet-B3（CNN 经典） | 未实现 | 部分迁移 | `kunai_std.dl.build_model` | resnet/densenet 等骨干已支持；官方权重与许可需自备 |
| `model.efficientnet_b4` | EfficientNet-B4（CNN 经典） | 未实现 | 部分迁移 | `kunai_std.dl.build_model` | resnet/densenet 等骨干已支持；官方权重与许可需自备 |
| `model.efficientnet_b5` | EfficientNet-B5（CNN 经典） | 未实现 | 部分迁移 | `kunai_std.dl.build_model` | resnet/densenet 等骨干已支持；官方权重与许可需自备 |
| `model.efficientnet_b6` | EfficientNet-B6（CNN 经典） | 未实现 | 部分迁移 | `kunai_std.dl.build_model` | resnet/densenet 等骨干已支持；官方权重与许可需自备 |
| `model.efficientnet_b7` | EfficientNet-B7（CNN 经典） | 未实现 | 部分迁移 | `kunai_std.dl.build_model` | resnet/densenet 等骨干已支持；官方权重与许可需自备 |
| `model.efficientnet_v2_s` | EfficientNet-V2-S（CNN 经典） | 未实现 | 部分迁移 | `kunai_std.dl.build_model` | resnet/densenet 等骨干已支持；官方权重与许可需自备 |
| `model.efficientnet_v2_m` | EfficientNet-V2-M（CNN 经典） | 未实现 | 部分迁移 | `kunai_std.dl.build_model` | resnet/densenet 等骨干已支持；官方权重与许可需自备 |
| `model.efficientnet_v2_l` | EfficientNet-V2-L（CNN 经典） | 未实现 | 部分迁移 | `kunai_std.dl.build_model` | resnet/densenet 等骨干已支持；官方权重与许可需自备 |
| `model.convnext_tiny` | ConvNeXt-Tiny（CNN 经典） | 未实现 | 部分迁移 | `kunai_std.dl.build_model` | resnet/densenet 等骨干已支持；官方权重与许可需自备 |
| `model.convnext_small` | ConvNeXt-Small（CNN 经典） | 未实现 | 部分迁移 | `kunai_std.dl.build_model` | resnet/densenet 等骨干已支持；官方权重与许可需自备 |
| `model.convnext_base` | ConvNeXt-Base（CNN 经典） | 未实现 | 部分迁移 | `kunai_std.dl.build_model` | resnet/densenet 等骨干已支持；官方权重与许可需自备 |
| `model.convnext_large` | ConvNeXt-Large（CNN 经典） | 未实现 | 部分迁移 | `kunai_std.dl.build_model` | resnet/densenet 等骨干已支持；官方权重与许可需自备 |
| `model.mobilenet_v2` | MobileNet-V2（CNN 经典） | 未实现 | 部分迁移 | `kunai_std.dl.build_model` | resnet/densenet 等骨干已支持；官方权重与许可需自备 |
| `model.mobilenet_v3_small` | MobileNet-V3-Small（CNN 经典） | 未实现 | 部分迁移 | `kunai_std.dl.build_model` | resnet/densenet 等骨干已支持；官方权重与许可需自备 |
| `model.mobilenet_v3_large` | MobileNet-V3-Large（CNN 经典） | 未实现 | 部分迁移 | `kunai_std.dl.build_model` | resnet/densenet 等骨干已支持；官方权重与许可需自备 |
| `model.regnet_x_400mf` | RegNet-X-400MF（CNN 经典） | 未实现 | 部分迁移 | `kunai_std.dl.build_model` | resnet/densenet 等骨干已支持；官方权重与许可需自备 |
| `model.regnet_x_800mf` | RegNet-X-800MF（CNN 经典） | 未实现 | 部分迁移 | `kunai_std.dl.build_model` | resnet/densenet 等骨干已支持；官方权重与许可需自备 |
| `model.regnet_x_1_6gf` | RegNet-X-1.6GF（CNN 经典） | 未实现 | 部分迁移 | `kunai_std.dl.build_model` | resnet/densenet 等骨干已支持；官方权重与许可需自备 |
| `model.regnet_x_3_2gf` | RegNet-X-3.2GF（CNN 经典） | 未实现 | 部分迁移 | `kunai_std.dl.build_model` | resnet/densenet 等骨干已支持；官方权重与许可需自备 |
| `model.regnet_x_8gf` | RegNet-X-8GF（CNN 经典） | 未实现 | 部分迁移 | `kunai_std.dl.build_model` | resnet/densenet 等骨干已支持；官方权重与许可需自备 |
| `model.regnet_x_16gf` | RegNet-X-16GF（CNN 经典） | 未实现 | 部分迁移 | `kunai_std.dl.build_model` | resnet/densenet 等骨干已支持；官方权重与许可需自备 |
| `model.regnet_x_32gf` | RegNet-X-32GF（CNN 经典） | 未实现 | 部分迁移 | `kunai_std.dl.build_model` | resnet/densenet 等骨干已支持；官方权重与许可需自备 |
| `model.regnet_y_400mf` | RegNet-Y-400MF（CNN 经典） | 未实现 | 部分迁移 | `kunai_std.dl.build_model` | resnet/densenet 等骨干已支持；官方权重与许可需自备 |
| `model.regnet_y_800mf` | RegNet-Y-800MF（CNN 经典） | 未实现 | 部分迁移 | `kunai_std.dl.build_model` | resnet/densenet 等骨干已支持；官方权重与许可需自备 |
| `model.regnet_y_1_6gf` | RegNet-Y-1.6GF（CNN 经典） | 未实现 | 部分迁移 | `kunai_std.dl.build_model` | resnet/densenet 等骨干已支持；官方权重与许可需自备 |
| `model.regnet_y_3_2gf` | RegNet-Y-3.2GF（CNN 经典） | 未实现 | 部分迁移 | `kunai_std.dl.build_model` | resnet/densenet 等骨干已支持；官方权重与许可需自备 |
| `model.regnet_y_8gf` | RegNet-Y-8GF（CNN 经典） | 未实现 | 部分迁移 | `kunai_std.dl.build_model` | resnet/densenet 等骨干已支持；官方权重与许可需自备 |
| `model.regnet_y_16gf` | RegNet-Y-16GF（CNN 经典） | 未实现 | 部分迁移 | `kunai_std.dl.build_model` | resnet/densenet 等骨干已支持；官方权重与许可需自备 |
| `model.regnet_y_32gf` | RegNet-Y-32GF（CNN 经典） | 未实现 | 部分迁移 | `kunai_std.dl.build_model` | resnet/densenet 等骨干已支持；官方权重与许可需自备 |
| `model.vit_base` | ViT-Base（Transformer） | 未实现 | 部分迁移 | `kunai_std.dl.build_model` | resnet/densenet 等骨干已支持；官方权重与许可需自备 |
| `model.vit_b32` | ViT-B/32（Transformer） | 未实现 | 部分迁移 | `kunai_std.dl.build_model` | resnet/densenet 等骨干已支持；官方权重与许可需自备 |
| `model.swin_tiny` | Swin-Tiny（Transformer） | 未实现 | 部分迁移 | `kunai_std.dl.build_model` | resnet/densenet 等骨干已支持；官方权重与许可需自备 |
| `model.swin_v2_tiny` | Swin-V2-Tiny（Transformer） | 未实现 | 部分迁移 | `kunai_std.dl.build_model` | resnet/densenet 等骨干已支持；官方权重与许可需自备 |
| `model.maxvit_tiny` | MaxViT-Tiny（Transformer） | 未实现 | 部分迁移 | `kunai_std.dl.build_model` | resnet/densenet 等骨干已支持；官方权重与许可需自备 |
| `model.medical_transformer` | Medical ViT-B/16（Transformer） | 未实现 | 部分迁移 | `kunai_std.dl.build_model` | resnet/densenet 等骨干已支持；官方权重与许可需自备 |
| `model.deit3_small` | DeiT III-S/16（Transformer） | 未实现 | 部分迁移 | `kunai_std.dl.build_model` | resnet/densenet 等骨干已支持；官方权重与许可需自备 |
| `model.dinov2_small` | DINOv2-S/14（Transformer） | 未实现 | 部分迁移 | `kunai_std.dl.build_model` | resnet/densenet 等骨干已支持；官方权重与许可需自备 |
| `model.beit_base` | BEiT-B/16（Transformer） | 未实现 | 部分迁移 | `kunai_std.dl.build_model` | resnet/densenet 等骨干已支持；官方权重与许可需自备 |
| `model.pvt_v2_b2` | PVTv2-B2（Transformer） | 未实现 | 部分迁移 | `kunai_std.dl.build_model` | resnet/densenet 等骨干已支持；官方权重与许可需自备 |
| `model.coatnet_0` | CoAtNet-0（Transformer） | 未实现 | 部分迁移 | `kunai_std.dl.build_model` | resnet/densenet 等骨干已支持；官方权重与许可需自备 |
| `model.efficientformer_v2_s1` | EfficientFormerV2-S1（Transformer） | 未实现 | 部分迁移 | `kunai_std.dl.build_model` | resnet/densenet 等骨干已支持；官方权重与许可需自备 |
| `model.resnet3d10` | 3D ResNet10（3D Medical） | 未实现 | 部分迁移 | `kunai_std.dl.build_model` | resnet/densenet 等骨干已支持；官方权重与许可需自备 |
| `model.resnet3d18` | 3D ResNet18（3D Medical） | 未实现 | 部分迁移 | `kunai_std.dl.build_model` | resnet/densenet 等骨干已支持；官方权重与许可需自备 |
| `model.resnet3d34` | 3D ResNet34（3D Medical） | 未实现 | 部分迁移 | `kunai_std.dl.build_model` | resnet/densenet 等骨干已支持；官方权重与许可需自备 |
| `model.resnet3d50` | 3D ResNet50（3D Medical） | 未实现 | 部分迁移 | `kunai_std.dl.build_model` | resnet/densenet 等骨干已支持；官方权重与许可需自备 |

## 临床研究（8 条）

处置分布：{'等价替代': 8}

| 条目 | 名称 | 原状态 | 处置 | kunai_std 入口 | 说明 |
|---|---|---|---|---|---|
| `clinical_research.discrete_choice_experiment.guided` | 临床研究 · 离散选择实验 · 引导模式 | 已实现待验 | 等价替代 | `kunai_std.stats` | 基线表/PSM/生存/预测模型均有实现 |
| `clinical_research.discrete_choice_experiment.expert` | 临床研究 · 离散选择实验 · 专家模式 | 已实现待验 | 等价替代 | `kunai_std.stats` | 基线表/PSM/生存/预测模型均有实现 |
| `clinical_research.mendelian_randomization.guided` | 临床研究 · 孟德尔随机化 · 引导模式 | 已实现待验 | 等价替代 | `kunai_std.stats` | 基线表/PSM/生存/预测模型均有实现 |
| `clinical_research.mendelian_randomization.expert` | 临床研究 · 孟德尔随机化 · 专家模式 | 已实现待验 | 等价替代 | `kunai_std.stats` | 基线表/PSM/生存/预测模型均有实现 |
| `clinical_research.human_ai_reader_study.guided` | 临床研究 · 人机协同效能研究 · 引导模式 | 已合并 | 等价替代 | `kunai_std.stats` | 基线表/PSM/生存/预测模型均有实现 |
| `clinical_research.human_ai_reader_study.expert` | 临床研究 · 人机协同效能研究 · 专家模式 | 已实现待验 | 等价替代 | `kunai_std.stats` | 基线表/PSM/生存/预测模型均有实现 |
| `clinical_research.automatic_contouring.guided` | 临床研究 · 自动勾画模型研究 · 引导模式 | 未实现 | 等价替代 | `kunai_std.stats` | 基线表/PSM/生存/预测模型均有实现 |
| `clinical_research.automatic_contouring.expert` | 临床研究 · 自动勾画模型研究 · 专家模式 | 未实现 | 等价替代 | `kunai_std.stats` | 基线表/PSM/生存/预测模型均有实现 |

## 机制与组学（50 条）

处置分布：{'不迁移': 50}

| 条目 | 名称 | 原状态 | 处置 | kunai_std 入口 | 说明 |
|---|---|---|---|---|---|
| `route.singlecell` | 单细胞与多组学 | 未实现 | 不迁移 | `kunai 主仓 medbio/meddrug` | 单细胞/表观/代谢/网络药理超出影像组学范围，且需 WSI 与组学运行时；由主仓承接 |
| `singlecell.layer.scrna` | 单细胞转录组 | 未实现 | 不迁移 | `kunai 主仓 medbio/meddrug` | 单细胞/表观/代谢/网络药理超出影像组学范围，且需 WSI 与组学运行时；由主仓承接 |
| `singlecell.layer.spatial` | 空间转录组 | 未实现 | 不迁移 | `kunai 主仓 medbio/meddrug` | 单细胞/表观/代谢/网络药理超出影像组学范围，且需 WSI 与组学运行时；由主仓承接 |
| `singlecell.layer.bulk` | Bulk 转录组 | 未实现 | 不迁移 | `kunai 主仓 medbio/meddrug` | 单细胞/表观/代谢/网络药理超出影像组学范围，且需 WSI 与组学运行时；由主仓承接 |
| `singlecell.module.m01` | 单细胞转录组 · 预处理与质控 | 未实现 | 不迁移 | `kunai 主仓 medbio/meddrug` | 单细胞/表观/代谢/网络药理超出影像组学范围，且需 WSI 与组学运行时；由主仓承接 |
| `singlecell.module.m02` | 单细胞转录组 · 细胞注释与恶性识别 | 未实现 | 不迁移 | `kunai 主仓 medbio/meddrug` | 单细胞/表观/代谢/网络药理超出影像组学范围，且需 WSI 与组学运行时；由主仓承接 |
| `singlecell.module.m03` | 单细胞转录组 · 差异表达与功能富集 | 未实现 | 不迁移 | `kunai 主仓 medbio/meddrug` | 单细胞/表观/代谢/网络药理超出影像组学范围，且需 WSI 与组学运行时；由主仓承接 |
| `singlecell.module.m04` | 单细胞转录组 · 细胞通讯分析 | 未实现 | 不迁移 | `kunai 主仓 medbio/meddrug` | 单细胞/表观/代谢/网络药理超出影像组学范围，且需 WSI 与组学运行时；由主仓承接 |
| `singlecell.module.m05` | 单细胞转录组 · 发育与轨迹分析 | 未实现 | 不迁移 | `kunai 主仓 medbio/meddrug` | 单细胞/表观/代谢/网络药理超出影像组学范围，且需 WSI 与组学运行时；由主仓承接 |
| `singlecell.module.m06` | 单细胞转录组 · 肿瘤特异性分析 | 未实现 | 不迁移 | `kunai 主仓 medbio/meddrug` | 单细胞/表观/代谢/网络药理超出影像组学范围，且需 WSI 与组学运行时；由主仓承接 |
| `singlecell.module.m07` | 单细胞转录组 · 基因调控网络分析 | 未实现 | 不迁移 | `kunai 主仓 medbio/meddrug` | 单细胞/表观/代谢/网络药理超出影像组学范围，且需 WSI 与组学运行时；由主仓承接 |
| `singlecell.module.m08` | 单细胞转录组 · 患者级特征提取 | 未实现 | 不迁移 | `kunai 主仓 medbio/meddrug` | 单细胞/表观/代谢/网络药理超出影像组学范围，且需 WSI 与组学运行时；由主仓承接 |
| `singlecell.module.m09` | 单细胞转录组 · 多模态验证与整合 | 未实现 | 不迁移 | `kunai 主仓 medbio/meddrug` | 单细胞/表观/代谢/网络药理超出影像组学范围，且需 WSI 与组学运行时；由主仓承接 |
| `singlecell.module.m10` | 单细胞转录组 · 机制深挖与验证 | 未实现 | 不迁移 | `kunai 主仓 medbio/meddrug` | 单细胞/表观/代谢/网络药理超出影像组学范围，且需 WSI 与组学运行时；由主仓承接 |
| `singlecell.module.s01` | 空间转录组 · 空间切片质控与区域定位 | 未实现 | 不迁移 | `kunai 主仓 medbio/meddrug` | 单细胞/表观/代谢/网络药理超出影像组学范围，且需 WSI 与组学运行时；由主仓承接 |
| `singlecell.module.s02` | 空间转录组 · 空间×单细胞联合解析 | 未实现 | 不迁移 | `kunai 主仓 medbio/meddrug` | 单细胞/表观/代谢/网络药理超出影像组学范围，且需 WSI 与组学运行时；由主仓承接 |
| `singlecell.module.s03` | 空间转录组 · 空间生态与共定位 | 未实现 | 不迁移 | `kunai 主仓 medbio/meddrug` | 单细胞/表观/代谢/网络药理超出影像组学范围，且需 WSI 与组学运行时；由主仓承接 |
| `singlecell.module.b01` | Bulk 转录组 · 预处理与定量质控 | 未实现 | 不迁移 | `kunai 主仓 medbio/meddrug` | 单细胞/表观/代谢/网络药理超出影像组学范围，且需 WSI 与组学运行时；由主仓承接 |
| `singlecell.module.b02` | Bulk 转录组 · 差异表达与功能富集 | 未实现 | 不迁移 | `kunai 主仓 medbio/meddrug` | 单细胞/表观/代谢/网络药理超出影像组学范围，且需 WSI 与组学运行时；由主仓承接 |
| `singlecell.module.b03` | Bulk 转录组 · 基因集打分与通路活性 | 未实现 | 不迁移 | `kunai 主仓 medbio/meddrug` | 单细胞/表观/代谢/网络药理超出影像组学范围，且需 WSI 与组学运行时；由主仓承接 |
| `singlecell.module.b04` | Bulk 转录组 · 细胞去卷积与组成估计 | 未实现 | 不迁移 | `kunai 主仓 medbio/meddrug` | 单细胞/表观/代谢/网络药理超出影像组学范围，且需 WSI 与组学运行时；由主仓承接 |
| `singlecell.module.b05` | Bulk 转录组 · 调控网络与转录因子活性 | 未实现 | 不迁移 | `kunai 主仓 medbio/meddrug` | 单细胞/表观/代谢/网络药理超出影像组学范围，且需 WSI 与组学运行时；由主仓承接 |
| `singlecell.module.b06` | Bulk 转录组 · 预后建模与生存分析 | 未实现 | 不迁移 | `kunai 主仓 medbio/meddrug` | 单细胞/表观/代谢/网络药理超出影像组学范围，且需 WSI 与组学运行时；由主仓承接 |
| `singlecell.module.b07` | Bulk 转录组 · 影像联合预后分层 | 未实现 | 不迁移 | `kunai 主仓 medbio/meddrug` | 单细胞/表观/代谢/网络药理超出影像组学范围，且需 WSI 与组学运行时；由主仓承接 |
| `singlecell.module.b08` | Bulk 转录组 · 影像联合免疫治疗响应 | 未实现 | 不迁移 | `kunai 主仓 medbio/meddrug` | 单细胞/表观/代谢/网络药理超出影像组学范围，且需 WSI 与组学运行时；由主仓承接 |
| `singlecell.module.b09` | Bulk 转录组 · 机制深挖与靶点排序 | 未实现 | 不迁移 | `kunai 主仓 medbio/meddrug` | 单细胞/表观/代谢/网络药理超出影像组学范围，且需 WSI 与组学运行时；由主仓承接 |
| `singlecell.module.b10` | Bulk 转录组 · 细胞型特异表达反推 | 未实现 | 不迁移 | `kunai 主仓 medbio/meddrug` | 单细胞/表观/代谢/网络药理超出影像组学范围，且需 WSI 与组学运行时；由主仓承接 |
| `singlecell.module.b11` | Bulk 转录组 · 表型反推单细胞关联 | 未实现 | 不迁移 | `kunai 主仓 medbio/meddrug` | 单细胞/表观/代谢/网络药理超出影像组学范围，且需 WSI 与组学运行时；由主仓承接 |
| `singlecell.pipeline.hotspot_differential_pathway` | 差异表达与通路热点 | 未实现 | 不迁移 | `kunai 主仓 medbio/meddrug` | 单细胞/表观/代谢/网络药理超出影像组学范围，且需 WSI 与组学运行时；由主仓承接 |
| `singlecell.pipeline.hotspot_cell_communication` | 细胞通讯与微环境 | 未实现 | 不迁移 | `kunai 主仓 medbio/meddrug` | 单细胞/表观/代谢/网络药理超出影像组学范围，且需 WSI 与组学运行时；由主仓承接 |
| `singlecell.pipeline.hotspot_tumor_state` | 肿瘤亚群与状态 | 未实现 | 不迁移 | `kunai 主仓 medbio/meddrug` | 单细胞/表观/代谢/网络药理超出影像组学范围，且需 WSI 与组学运行时；由主仓承接 |
| `singlecell.pipeline.imaging_bulk_prognosis` | 影像 × Bulk RNA 预后分层 | 未实现 | 不迁移 | `kunai 主仓 medbio/meddrug` | 单细胞/表观/代谢/网络药理超出影像组学范围，且需 WSI 与组学运行时；由主仓承接 |
| `singlecell.pipeline.imaging_bulk_immunotherapy` | 影像 × Bulk RNA 免疫治疗响应 | 未实现 | 不迁移 | `kunai 主仓 medbio/meddrug` | 单细胞/表观/代谢/网络药理超出影像组学范围，且需 WSI 与组学运行时；由主仓承接 |
| `singlecell.pipeline.imaging_molecular_association` | 影像/深度特征 × 分子表型 | 未实现 | 不迁移 | `kunai 主仓 medbio/meddrug` | 单细胞/表观/代谢/网络药理超出影像组学范围，且需 WSI 与组学运行时；由主仓承接 |
| `singlecell.workflow.single_cell_de_enrichment` | 差异表达与富集 | 未实现 | 不迁移 | `kunai 主仓 medbio/meddrug` | 单细胞/表观/代谢/网络药理超出影像组学范围，且需 WSI 与组学运行时；由主仓承接 |
| `singlecell.workflow.single_cell_communication` | 细胞通讯 | 未实现 | 不迁移 | `kunai 主仓 medbio/meddrug` | 单细胞/表观/代谢/网络药理超出影像组学范围，且需 WSI 与组学运行时；由主仓承接 |
| `singlecell.workflow.single_cell_cell_death` | 细胞死亡状态 | 未实现 | 不迁移 | `kunai 主仓 medbio/meddrug` | 单细胞/表观/代谢/网络药理超出影像组学范围，且需 WSI 与组学运行时；由主仓承接 |
| `singlecell.workflow.single_cell_pathway_state` | 通路活性 | 未实现 | 不迁移 | `kunai 主仓 medbio/meddrug` | 单细胞/表观/代谢/网络药理超出影像组学范围，且需 WSI 与组学运行时；由主仓承接 |
| `singlecell.workflow.single_cell_pseudotime` | 发育轨迹 | 未实现 | 不迁移 | `kunai 主仓 medbio/meddrug` | 单细胞/表观/代谢/网络药理超出影像组学范围，且需 WSI 与组学运行时；由主仓承接 |
| `singlecell.workflow.single_cell_immune_receptor` | TCR / BCR 免疫受体 | 未实现 | 不迁移 | `kunai 主仓 medbio/meddrug` | 单细胞/表观/代谢/网络药理超出影像组学范围，且需 WSI 与组学运行时；由主仓承接 |
| `singlecell.workflow.single_cell_composition` | 细胞组成：供体级两组比较 | 未实现 | 不迁移 | `kunai 主仓 medbio/meddrug` | 单细胞/表观/代谢/网络药理超出影像组学范围，且需 WSI 与组学运行时；由主仓承接 |
| `singlecell.workflow.single_cell_cnv` | 肿瘤专项：CNV 与恶性候选 | 未实现 | 不迁移 | `kunai 主仓 medbio/meddrug` | 单细胞/表观/代谢/网络药理超出影像组学范围，且需 WSI 与组学运行时；由主仓承接 |
| `singlecell.workflow.single_cell_expression_programs` | 表达状态：表达程序发现 | 未实现 | 不迁移 | `kunai 主仓 medbio/meddrug` | 单细胞/表观/代谢/网络药理超出影像组学范围，且需 WSI 与组学运行时；由主仓承接 |
| `singlecell.workflow.single_cell_trajectory_dynamics` | 轨迹专项：动态基因与两组比较 | 未实现 | 不迁移 | `kunai 主仓 medbio/meddrug` | 单细胞/表观/代谢/网络药理超出影像组学范围，且需 WSI 与组学运行时；由主仓承接 |
| `singlecell.workflow.single_cell_coexpression` | 共表达网络：hdWGCNA | 未实现 | 不迁移 | `kunai 主仓 medbio/meddrug` | 单细胞/表观/代谢/网络药理超出影像组学范围，且需 WSI 与组学运行时；由主仓承接 |
| `singlecell.workflow.single_cell_de_nebula` | 方法变体 · single_cell_de_nebula | 未实现 | 不迁移 | `kunai 主仓 medbio/meddrug` | 单细胞/表观/代谢/网络药理超出影像组学范围，且需 WSI 与组学运行时；由主仓承接 |
| `singlecell.workflow.single_cell_communication_nichenet` | 方法变体 · single_cell_communication_nichenet | 未实现 | 不迁移 | `kunai 主仓 medbio/meddrug` | 单细胞/表观/代谢/网络药理超出影像组学范围，且需 WSI 与组学运行时；由主仓承接 |
| `singlecell.workflow.single_cell_trajectory_monocle` | 方法变体 · single_cell_trajectory_monocle | 未实现 | 不迁移 | `kunai 主仓 medbio/meddrug` | 单细胞/表观/代谢/网络药理超出影像组学范围，且需 WSI 与组学运行时；由主仓承接 |
| `singlecell.workflow.single_cell_virtual_knockout` | 虚拟敲除 | 未实现 | 不迁移 | `kunai 主仓 medbio/meddrug` | 单细胞/表观/代谢/网络药理超出影像组学范围，且需 WSI 与组学运行时；由主仓承接 |
| `singlecell.workflow.single_cell_metaflux` | METAFlux 代谢通量 | 未实现 | 不迁移 | `kunai 主仓 medbio/meddrug` | 单细胞/表观/代谢/网络药理超出影像组学范围，且需 WSI 与组学运行时；由主仓承接 |

## 写作与 AI（3 条）

处置分布：{'等价替代': 3}

| 条目 | 名称 | 原状态 | 处置 | kunai_std 入口 | 说明 |
|---|---|---|---|---|---|
| `route.writing` | 写作平台 | 已实现待验 | 等价替代 | `kunai_std.llm + prompts` | 写作辅助走模板+RAG，需人工终审 |
| `programme.writing.references` | 参考文献与分析关联 | 已实现待验 | 等价替代 | `kunai_std.llm + prompts` | 写作辅助走模板+RAG，需人工终审 |
| `programme.writing.ai_services` | 已实现的 AI 能力（合法配置的服务） | 未实现 | 等价替代 | `kunai_std.llm + prompts` | 写作辅助走模板+RAG，需人工终审 |

## 数据交换与项目（4 条）

处置分布：{'部分迁移': 4}

| 条目 | 名称 | 原状态 | 处置 | kunai_std 入口 | 说明 |
|---|---|---|---|---|---|
| `route.data_exchange` | 数据交流平台 | 已验证 | 部分迁移 | `radiomics.table + Result.run_dir` | 项目=目录、结果=run 目录；接续码/跨机迁移未实现 |
| `programme.exchange.import_export` | 导入导出 | 未实现 | 部分迁移 | `radiomics.table + Result.run_dir` | 项目=目录、结果=run 目录；接续码/跨机迁移未实现 |
| `programme.exchange.project_persistence` | 项目与任务持久化 | 未实现 | 部分迁移 | `radiomics.table + Result.run_dir` | 项目=目录、结果=run 目录；接续码/跨机迁移未实现 |
| `programme.exchange.result_recovery` | 保存结果恢复 | 未实现 | 部分迁移 | `radiomics.table + Result.run_dir` | 项目=目录、结果=run 目录；接续码/跨机迁移未实现 |

## 身份与授权（5 条）

处置分布：{'不迁移': 5}

| 条目 | 名称 | 原状态 | 处置 | kunai_std 入口 | 说明 |
|---|---|---|---|---|---|
| `programme.identity.device_identity` | Linux 自有设备身份 | 已实现待验 | 不迁移 | `-` | 商业授权与会员链，kunai 走开源+院内 API Key |
| `programme.identity.secret_store` | 密钥保护 | 已验证 | 不迁移 | `-` | 商业授权与会员链，kunai 走开源+院内 API Key |
| `programme.identity.membership` | 会员校验 | 已验证 | 不迁移 | `-` | 商业授权与会员链，kunai 走开源+院内 API Key |
| `programme.identity.offline` | 离线授权 | 已验证 | 不迁移 | `-` | 商业授权与会员链，kunai 走开源+院内 API Key |
| `programme.identity.authenticated_download` | 认证下载 | 未实现 | 不迁移 | `-` | 商业授权与会员链，kunai 走开源+院内 API Key |

## 安装与发布（9 条）

处置分布：{'不迁移': 9}

| 条目 | 名称 | 原状态 | 处置 | kunai_std 入口 | 说明 |
|---|---|---|---|---|---|
| `route.welcome` | 欢迎页 | 未实现 | 不迁移 | `kunai 自有部署` | 签名安装器/离线更新链不迁移，改用 sync+venv+systemd |
| `programme.release.toolbox_source_install` | 工具箱源码安装与启动（Ubuntu 26.04 · x86_64 · ext4 · WSL2，未签名） | 已合并 | 不迁移 | `kunai 自有部署` | 签名安装器/离线更新链不迁移，改用 sync+venv+systemd |
| `programme.release.resource_bounds` | 资源上限（主机推导或部署配置，安全默认值） | 已合并 | 不迁移 | `kunai 自有部署` | 签名安装器/离线更新链不迁移，改用 sync+venv+systemd |
| `programme.release.full_dependencies` | 完整依赖安装（含深度学习科学角色与官方来源模型资产） | 未实现 | 不迁移 | `kunai 自有部署` | 签名安装器/离线更新链不迁移，改用 sync+venv+systemd |
| `programme.release.upgrade_rollback` | 升级与回滚 | 已实现待验 | 不迁移 | `kunai 自有部署` | 签名安装器/离线更新链不迁移，改用 sync+venv+systemd |
| `programme.release.data_retention` | 数据保留 | 已实现待验 | 不迁移 | `kunai 自有部署` | 签名安装器/离线更新链不迁移，改用 sync+venv+systemd |
| `programme.release.report_layout` | 实际报告排版（Word） | 已实现待验 | 不迁移 | `kunai 自有部署` | 签名安装器/离线更新链不迁移，改用 sync+venv+systemd |
| `programme.release.release_package` | 签名发布包与更新通道 | 已实现待验 | 不迁移 | `kunai 自有部署` | 签名安装器/离线更新链不迁移，改用 sync+venv+systemd |
| `programme.release.final_acceptance` | 最终交付验收（第 6 步） | 未实现 | 不迁移 | `kunai 自有部署` | 签名安装器/离线更新链不迁移，改用 sync+venv+systemd |
