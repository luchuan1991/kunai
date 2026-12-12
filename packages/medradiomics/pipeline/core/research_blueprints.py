from __future__ import annotations

import copy
from typing import Dict, List

from .queue_match import PipelineInputError
from .task_specific_blueprints import TASK_ROUTE_BLUEPRINTS


BLUEPRINT_VERSION = "2026.07.1"


EVIDENCE = {
    "ibsi": {
        "label": "IBSI quantitative radiomics",
        "url": "https://pubmed.ncbi.nlm.nih.gov/32154773/",
    },
    "clear": {
        "label": "CLEAR radiomics reporting guideline",
        "url": "https://pubmed.ncbi.nlm.nih.gov/37142815/",
    },
    "claim": {
        "label": "CLAIM 2024",
        "url": "https://pubs.rsna.org/doi/10.1148/ryai.240300",
    },
    "tripod": {
        "label": "TRIPOD+AI 2024",
        "url": "https://www.bmj.com/content/385/bmj-2023-078378",
    },
    "probast": {
        "label": "PROBAST+AI 2025",
        "url": "https://www.bmj.com/content/388/bmj-2024-082505",
    },
    "survival_sample_size": {
        "label": "Sample size for time-to-event prediction models",
        "url": "https://pubmed.ncbi.nlm.nih.gov/30357870/",
    },
    "dca": {
        "label": "Decision curve analysis",
        "url": "https://pubmed.ncbi.nlm.nih.gov/17099194/",
    },
    "habitat": {
        "label": "Robust imaging habitat computation",
        "url": "https://www.nature.com/articles/s41598-021-99701-2",
    },
    "delta": {
        "label": "Delta-radiomics process",
        "url": "https://pubmed.ncbi.nlm.nih.gov/31602401/",
    },
    "landmark": {
        "label": "Landmark prediction with longitudinal data",
        "url": "https://pubmed.ncbi.nlm.nih.gov/35818025/",
    },
    "deepsurv": {
        "label": "DeepSurv Cox neural network",
        "url": "https://pubmed.ncbi.nlm.nih.gov/29482517/",
    },
    "deephit": {
        "label": "DeepHit competing-risk survival network",
        "url": "https://ojs.aaai.org/index.php/AAAI/article/view/11842",
    },
    "shortcut_learning": {
        "label": "Shortcut learning in medical imaging AI",
        "url": "https://www.nature.com/articles/s41746-024-01118-4",
    },
    "clam": {
        "label": "CLAM weakly supervised WSI",
        "url": "https://www.nature.com/articles/s41551-020-00682-w",
    },
    "wsi": {
        "label": "Clinical-grade weakly supervised WSI",
        "url": "https://www.nature.com/articles/s41591-019-0508-1",
    },
    "wsi_survival": {
        "label": "Attention-guided WSI survival learning",
        "url": "https://pubmed.ncbi.nlm.nih.gov/32739769/",
    },
    "cap_wsi": {
        "label": "CAP whole-slide imaging validation guideline",
        "url": "https://www.cap.org/cap-guidelines/validating-whole-slide-imaging-for-diagnostic-purposes-in-pathology/",
    },
    "pathology_leakage": {
        "label": "Patient-level leakage in digital pathology",
        "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC9931349/",
    },
    "virchow": {
        "label": "Virchow pathology foundation model",
        "url": "https://www.nature.com/articles/s41591-024-03141-0",
    },
    "gigapath": {
        "label": "Prov-GigaPath whole-slide foundation model",
        "url": "https://www.nature.com/articles/s41586-024-07441-w",
    },
    "conch": {
        "label": "CONCH pathology vision-language model",
        "url": "https://www.nature.com/articles/s41591-024-02856-4",
    },
    "pathology_benchmark": {
        "label": "Foundation-model pathology benchmark",
        "url": "https://www.nature.com/articles/s41551-025-01516-3",
    },
    "radgraph": {
        "label": "RadGraph entity-relation schema",
        "url": "https://datasets-benchmarks-proceedings.neurips.cc/paper/2021/hash/c8ffe9a587b126f152ed3d89a146b445-Abstract-round1.html",
    },
    "radgraph_xl": {
        "label": "RadGraph-XL expert-annotated reports",
        "url": "https://aclanthology.org/2024.findings-acl.765/",
    },
    "negbio": {
        "label": "NegBio negation and uncertainty extraction",
        "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC5961822/",
    },
    "clinicalbert": {
        "label": "ClinicalBERT",
        "url": "https://arxiv.org/abs/1904.05342",
    },
    "serial_reports": {
        "label": "Serial radiology reports for survival",
        "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC8635726/",
    },
    "measurements": {
        "label": "Radiology measurement extraction",
        "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC6646482/",
    },
    "label_leakage": {
        "label": "Label leakage in medical prediction",
        "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC10746313/",
    },
    "digital_twin": {
        "label": "MRI-calibrated cancer digital twins",
        "url": "https://www.nature.com/articles/s41746-025-01579-1",
    },
    "missing_modalities": {
        "label": "Missing-modality multimodal survival",
        "url": "https://pubmed.ncbi.nlm.nih.gov/40051298/",
    },
    "twin_vvuq": {
        "label": "Digital-twin verification, validation and uncertainty quantification",
        "url": "https://www.nature.com/articles/s41746-025-01447-y",
    },
    "nasem_twin": {
        "label": "NASEM foundational digital twin definition",
        "url": "https://www.nationalacademies.org/publications/26894",
    },
    "fda_cms": {
        "label": "FDA computational model credibility guidance",
        "url": "https://www.fda.gov/regulatory-information/search-fda-guidance-documents/assessing-credibility-computational-modeling-and-simulation-medical-device-submissions",
    },
    "target_trial": {
        "label": "Target trial emulation framework",
        "url": "https://www.bmj.com/content/378/bmj-2022-071108",
    },
}


def _phase(
    phase_id: str,
    title: str,
    goal: str,
    steps: List[str],
    quality_gates: List[str],
    outputs: List[str],
    visuals: List[str],
) -> Dict[str, object]:
    return {
        "id": phase_id,
        "title": title,
        "goal": goal,
        "steps": list(steps),
        "qualityGates": list(quality_gates),
        "outputs": list(outputs),
        "visuals": list(visuals),
    }


# Retained privately only as a migration reference for pre-v2 phase IDs. All
# public APIs and validation use TASK_ROUTE_BLUEPRINTS below.
_LEGACY_ROUTE_BLUEPRINTS_V1: Dict[str, Dict[str, object]] = {
    "clinical_radiomics": {
        "label": "临床 + Radiomics",
        "maturity": "validated_biomarker_pipeline",
        "evidence": ["ibsi", "claim", "tripod", "probast"],
        "phases": [
            _phase(
                "cohort_contract",
                "队列与研究契约",
                "在任何特征计算前固定研究问题、结局、纳排标准和数据划分。",
                ["ID/结局字段审计", "Clinic-Image-Mask 匹配", "中心/设备/序列分布检查", "开发与外部队列冻结"],
                ["无重复 ID", "结局定义唯一", "训练与验证患者不交叉", "所有排除病例有原因"],
                ["queue_manifest.json", "cohort_flow.csv", "preflight_report.json"],
                ["队列流程图", "中心与结局分布"],
            ),
            _phase(
                "standardized_radiomics",
                "标准化特征提取",
                "执行可复现的重采样、强度处理和 IBSI 对齐特征计算。",
                ["影像与 Mask 几何质控", "模态感知归一化", "统一重采样与离散化", "Original/LoG/Wavelet 特征提取"],
                ["仅接受 .nii.gz", "ROI 非空", "参数文件留档", "特征值无 Inf"],
                ["features.csv", "radiomics_parameters.yaml", "feature_extraction_summary.json"],
                ["特征类型构成", "特征矩阵"],
            ),
            _phase(
                "robust_selection",
                "稳健性与特征筛选",
                "先控制重测、中心效应和共线性，再在训练折内完成筛选。",
                ["近零方差与缺失过滤", "稳定性/ICC 接口", "相关性去冗余", "训练折内 LASSO 或单变量筛选"],
                ["筛选不接触外部集", "事件数与特征数比例受控", "中心校正只在训练折拟合"],
                ["selected_features.csv", "selection_stability.csv", "feature_audit.json"],
                ["LASSO 路径", "相关性热图"],
            ),
            _phase(
                "prediction_model",
                "统计建模",
                "建立与任务匹配的惩罚模型，并保留完整预处理对象。",
                ["生存: 惩罚 Cox", "分类: L1 Logistic", "超参数内层验证", "模型与变换器序列化"],
                ["无数据泄漏", "模型收敛", "风险方向一致", "随机种子固定"],
                ["cox_model.pkl|classifier.pkl", "predictions.csv", "model_card.json"],
                ["Cox 森林图", "系数排名"],
            ),
            _phase(
                "validation_utility",
                "验证与临床效用",
                "同时评价区分度、校准、临床净获益和不确定性。",
                ["嵌套或外部验证", "Bootstrap 置信区间", "校准评估", "DCA 与亚组/中心分析"],
                ["验证设计满足样本条件", "置信区间可计算", "外部验证不回流调参"],
                ["advanced_validation_summary.json", "validation_predictions.csv"],
                ["ROC/时间 AUC", "校准曲线", "DCA", "KM 风险分层"],
            ),
            _phase(
                "reproducible_report",
                "报告与复现包",
                "把数据契约、参数、模型、质量门和图表组合为可审计交付包。",
                ["CLAIM/TRIPOD+AI 清单", "运行环境与版本指纹", "失败与降级说明", "Word/PDF/表格归档"],
                ["每张图可追溯到数据", "无示意图冒充结果", "所有降级有标记"],
                ["formal_report.pdf", "formal_report.docx", "artifact_manifest.json"],
                ["研究流程总图", "结果索引"],
            ),
        ],
    },
    "clinical_radiomics_dl": {
        "label": "临床 + Radiomics + Deep Learning",
        "maturity": "multibranch_medical_ai_pipeline",
        "evidence": ["claim", "tripod", "probast", "ibsi"],
        "phases": [
            _phase(
                "cohort_split",
                "队列与防泄漏划分",
                "先按患者和中心划分，再拟合任何归一化、增强或特征筛选步骤。",
                ["队列匹配", "患者级分组划分", "通道顺序与缺失检查", "类别/事件分层"],
                ["同一患者不跨集合", "MRI 通道数一致", "标签分布可训练"],
                ["queue_manifest.json", "split_manifest.csv", "preflight_report.json"],
                ["数据划分图", "通道完整性图"],
            ),
            _phase(
                "dual_branch_features",
                "双路影像表征",
                "并行生成标准 Radiomics 和可训练的深度影像张量。",
                ["影像归一化/重采样", "Radiomics 特征", "2D/3D 输入构建", "增强策略审计"],
                ["训练统计量不来自验证集", "张量尺寸与通道稳定", "Mask 引导规则固定"],
                ["features.csv", "preprocessed_queue.csv", "deep_input_audit.json"],
                ["Radiomics 构成", "输入切片/体数据质控"],
            ),
            _phase(
                "deep_training",
                "深度模型训练",
                "基于任务训练或微调 CNN、Transformer 或 3D 医学骨干。",
                ["权重与许可审计", "冻结/微调策略", "早停与学习率调度", "最佳权重保存"],
                ["损失有限", "梯度裁剪", "最佳 epoch 可追溯", "显存配置受控"],
                ["deep_model_weights.pt", "training_history.csv", "deep_training_summary.json"],
                ["训练曲线", "验证指标轨迹"],
            ),
            _phase(
                "leakage_safe_fusion",
                "多分支融合",
                "融合临床、Radiomics 和深度表征，并保留单模态基线与消融。",
                ["深度 embedding 提取", "分支内标准化", "早期/晚期融合", "单模态与组合消融"],
                ["ID 一一对齐", "缺失分支有显式标记", "融合仅在训练折拟合"],
                ["deep_features.csv", "fusion_table.csv", "ablation_plan.json"],
                ["融合矩阵", "模态贡献图"],
            ),
            _phase(
                "ai_validation",
                "模型验证与解释",
                "按 CLAIM 和 TRIPOD+AI 输出性能、校准、不确定性和可解释结果。",
                ["嵌套/中心外验证", "Bootstrap", "校准与 DCA", "错误案例与亚组分析"],
                ["外部集不参与选模", "对比基线完整", "不确定性明确"],
                ["analysis_summary.json", "advanced_validation_summary.json", "error_analysis.csv"],
                ["ROC/KM", "校准/DCA", "消融比较"],
            ),
            _phase(
                "model_card_report",
                "模型卡与报告",
                "记录数据、权重、训练参数、适用边界和可复现资产。",
                ["模型卡", "数据与代码版本", "失败边界", "正式报告"],
                ["权重哈希存在", "训练配置完整", "示意和真实结果严格区分"],
                ["model_card.json", "formal_report.pdf", "artifact_manifest.json"],
                ["完整 Pipeline 图", "模型审计摘要"],
            ),
        ],
    },
    "clinical_habitat": {
        "label": "临床 + 生境",
        "maturity": "spatial_phenotype_pipeline",
        "evidence": ["habitat", "delta", "ibsi", "tripod"],
        "phases": [
            _phase(
                "habitat_cohort",
                "序列与时点队列",
                "固定单时点或双时点设计，核对序列、ROI、时间点与临床结局。",
                ["ID/序列/时点匹配", "T0/T1 时间间隔检查", "ROI 质量检查", "队列冻结"],
                ["序列命名一致", "双时点病例成对", "时间顺序有效"],
                ["queue_manifest.json", "timepoint_pairs.csv", "preflight_report.json"],
                ["病例时点图", "序列完整性图"],
            ),
            _phase(
                "voxel_alignment",
                "配准与局部表征",
                "将多参数影像对齐到统一空间并构建肿瘤内局部影像描述。",
                ["重采样/配准", "强度归一化", "局部窗口或 voxel 特征", "有效 ROI 交集"],
                ["配准质量可接受", "局部特征无 Inf", "T0/T1 同空间"],
                ["registered_index.csv", "local_feature_maps", "registration_qc.json"],
                ["配准叠加图", "局部特征图"],
            ),
            _phase(
                "stable_habitats",
                "多 K 亚区与稳定性",
                "从每轮同一版本描述符图比较 K=2-7；一键流程默认 K=4，并依据聚类稳定性、最小亚区和生物可解释性选择方案。",
                ["K-means/共识聚类", "重复扰动", "K 选择", "跨患者标签对齐"],
                ["无极小伪亚区", "重采样稳定", "亚区标签可比较"],
                ["habitat_map_index.csv", "cluster_stability.csv", "k_selection.json"],
                ["生境标签图", "K 稳定性曲线"],
            ),
            _phase(
                "regional_dynamics",
                "亚区特征与动态变化",
                "提取每个亚区特征；双时点时额外计算体积转移、Delta 与转移矩阵。",
                ["亚区 Radiomics", "空间比例/边界特征", "T0/T1 标签匹配", "Delta 与 transition 特征"],
                ["亚区体素数达标", "动态特征方向一致", "缺失亚区显式编码"],
                ["habitat_features.csv", "transition_matrix.csv", "habitat_feature_summary.json"],
                ["亚区构成", "转移矩阵", "Delta 热图"],
            ),
            _phase(
                "habitat_model",
                "生境融合建模",
                "融合临床、整体和亚区特征，验证生境增益而非只报告组合模型。",
                ["临床基线", "整体肿瘤基线", "生境增量模型", "嵌套/外部验证"],
                ["比较模型同一划分", "选择在训练折内", "增益有置信区间"],
                ["fusion_table.csv", "analysis_summary.json", "ablation_results.csv"],
                ["增量性能图", "ROC/KM/校准"],
            ),
            _phase(
                "habitat_report",
                "空间证据报告",
                "联合展示亚区地图、稳定性、动态变化、模型性能和参数溯源。",
                ["病例地图索引", "稳定性报告", "动态变化报告", "正式报告"],
                ["地图与病例 ID 对应", "K 选择有依据", "双时点结论不越界"],
                ["formal_report.pdf", "habitat_atlas.html", "artifact_manifest.json"],
                ["代表病例图谱", "生境研究总图"],
            ),
        ],
    },
    "clinical_he": {
        "label": "临床 + HE",
        "maturity": "weakly_supervised_wsi_pipeline",
        "evidence": ["wsi", "clam", "virchow", "gigapath", "conch", "pathology_benchmark", "claim"],
        "phases": [
            _phase(
                "slide_cohort",
                "病理队列与切片质控",
                "建立患者-标本-切片层级并先排除不可用 WSI。",
                ["患者/切片 ID 匹配", "文件与倍率读取", "焦外/折叠/笔迹/空白检测", "多切片患者归并"],
                ["患者不跨集合", "组织面积达标", "失败切片有原因"],
                ["he_queue/matched_he.csv", "slide_qc.csv", "queue_manifest.json"],
                ["队列流程图", "切片质控缩略图"],
            ),
            _phase(
                "tissue_tiles",
                "组织检测与标准化切块",
                "执行组织区域检测、染色归一化和多尺度切块。",
                ["组织 Mask", "Macenko/无归一化对照", "20x 主尺度切块", "tile 质量与坐标留档"],
                ["tile 组织占比达标", "染色统计可追溯", "无坐标丢失"],
                ["tile_manifest.parquet", "tissue_masks", "stain_qc.json"],
                ["组织轮廓", "染色前后对照", "tile 密度图"],
            ),
            _phase(
                "pathology_embeddings",
                "病理基础表征",
                "用可审计的 ResNet50 或病理基础模型编码 tile，并保存资产指纹。",
                ["模型权重/许可检查", "批量 embedding", "多尺度聚合入口", "特征漂移质控"],
                ["权重哈希存在", "embedding 维度一致", "失败 tile 比例受控"],
                ["he_features.csv", "tile_embeddings", "foundation_asset.json"],
                ["embedding 投影", "特征矩阵"],
            ),
            _phase(
                "mil_fusion",
                "MIL 聚合与临床融合",
                "采用 attention/CLAM/Transformer MIL 从 tile 到切片再到患者聚合。",
                ["患者级 bag 构建", "MIL 训练", "多切片聚合", "临床特征融合"],
                ["切分按患者完成", "bag 大小受控", "注意力不用于训练外泄"],
                ["slide_embeddings.csv", "attention_scores.parquet", "fusion_table.csv"],
                ["注意力热图", "患者级融合矩阵"],
            ),
            _phase(
                "pathology_validation",
                "病理模型验证",
                "比较临床、HE 与融合模型，并评估中心和染色域偏移。",
                ["弱监督模型评估", "中心外验证", "染色/扫描仪亚组", "校准与不确定性"],
                ["外部切片不调参", "患者级指标", "域偏移单独报告"],
                ["analysis_summary.json", "domain_shift.csv", "error_cases.csv"],
                ["ROC/KM", "校准", "中心森林图"],
            ),
            _phase(
                "pathology_report",
                "空间解释与报告",
                "输出可回到原始 WSI 的热点、代表 tile、失败案例和研究报告。",
                ["热图回投", "Top/Bottom tiles", "错误案例复核", "模型卡与正式报告"],
                ["热图坐标可回溯", "解释不等同因果", "切片隐私受控"],
                ["attention_heatmaps", "model_card.json", "formal_report.pdf"],
                ["WSI 热图", "代表 tile 画廊", "研究流程图"],
            ),
        ],
    },
    "clinical_report": {
        "label": "临床 + 报告",
        "maturity": "longitudinal_clinical_nlp_pipeline",
        "evidence": ["radgraph", "clinicalbert", "serial_reports", "measurements", "tripod"],
        "phases": [
            _phase(
                "report_corpus",
                "语料队列与时间轴",
                "把报告、病例文本、患者和检查日期整理成无泄漏纵向语料。",
                ["ID 与日期匹配", "重复/空报告去除", "语言与章节识别", "索引日期前截断"],
                ["预测时点之后文本禁入", "重复报告有标记", "患者级切分"],
                ["report_corpus.csv", "timeline_index.csv", "queue_manifest.json"],
                ["报告数量分布", "患者时间轴"],
            ),
            _phase(
                "clinical_information",
                "结构化临床信息",
                "提取章节、解剖、观察、否定、不确定性、测量和比较关系。",
                ["章节切分", "实体与关系", "否定/不确定性", "测量值与变化词"],
                ["实体证据可回原文", "否定作用域正确", "单位归一化"],
                ["report_entities.jsonl", "measurements.csv", "report_evidence.csv"],
                ["实体关系图", "测量变化图"],
            ),
            _phase(
                "report_representations",
                "文本与纵向表征",
                "保留可解释规则/无状态字符哈希基线，并按需要加入临床 Transformer 与纵向变化。",
                ["规则计数", "无状态字符哈希", "ClinicalBERT/中文 embedding", "baseline/latest/delta 聚合"],
                ["模型资产可追溯", "词表只在训练集拟合", "长文本分块可审计"],
                ["report_features.csv", "text_hashing_summary.json", "transformer_asset.json"],
                ["文本特征矩阵", "语义投影", "纵向 Delta 图"],
            ),
            _phase(
                "report_fusion",
                "证据融合",
                "融合结构化证据、语义 embedding 与临床变量，并保留证据来源。",
                ["ID 对齐", "规则与语义分支缩放", "缺失报告编码", "临床融合"],
                ["无文本标签泄漏", "每个派生值有 evidence span", "缺失不等同阴性"],
                ["fusion_table.csv", "evidence_lineage.jsonl", "fusion_summary.json"],
                ["证据来源构成", "融合特征图"],
            ),
            _phase(
                "report_prediction",
                "结局模型与验证",
                "比较临床、文本与融合模型，验证跨时间和跨中心稳定性。",
                ["稀疏基线", "Transformer 模型", "纵向模型", "外部/时间切分验证"],
                ["模型比较同一队列", "时间切分无未来信息", "校准与 CI 完整"],
                ["analysis_summary.json", "ablation_results.csv", "error_analysis.csv"],
                ["ROC/KM", "校准/DCA", "文本分支比较"],
            ),
            _phase(
                "evidence_report",
                "证据链报告",
                "输出患者级预测、支持证据片段、模型边界和正式研究报告。",
                ["证据片段回链", "错误类型分析", "模型卡", "正式报告"],
                ["不展示未脱敏原文", "证据与结论一致", "生成式内容不替代标注"],
                ["evidence_report.html", "model_card.json", "formal_report.pdf"],
                ["患者证据时间线", "错误分类矩阵", "研究流程图"],
            ),
        ],
    },
    "digital_twin": {
        "label": "数字孪生",
        "maturity": "staged_patient_twin_pipeline",
        "evidence": ["digital_twin", "missing_modalities", "twin_vvuq", "tripod", "probast"],
        "maturityLevels": [
            {"id": "L1", "label": "多模态患者表型", "requires": ["横断面多模态"]},
            {"id": "L2", "label": "纵向状态孪生", "requires": ["至少两个时间点"]},
            {"id": "L3", "label": "个体校准预测孪生", "requires": ["校准时点", "独立回测时点"]},
            {"id": "L4", "label": "反事实研究孪生", "requires": ["治疗", "结局", "混杂变量", "positivity"]},
        ],
        "phases": [
            _phase(
                "multimodal_contract",
                "多模态资产与时间契约",
                "登记临床、影像、病理、报告、基因和蛋白等模态的来源、时间和可用性。",
                ["患者/模态 ID 对齐", "采样时间统一", "模态版本与批次", "缺失机制初筛"],
                ["每列有来源", "时间顺序有效", "标签与治疗定义冻结"],
                ["modality_registry.json", "twin_features.csv", "queue_manifest.json"],
                ["多模态资产图", "时间覆盖图"],
            ),
            _phase(
                "missing_aware_state",
                "缺失感知患者状态",
                "为每种模态建立独立表示，显式编码缺失和测量不确定性。",
                ["模态内标准化", "缺失掩码", "模态专属编码器", "患者初始状态向量"],
                ["缺失不以零值伪装", "标准化按训练折", "模态尺度平衡"],
                ["missing_aware_representation.csv", "modality_missingness.csv", "state_schema.json"],
                ["模态缺失图", "状态空间投影"],
            ),
            _phase(
                "alignment_fusion",
                "跨模态对齐与融合",
                "比较早期、晚期和门控融合，并通过模态丢弃实验检验稳健性。",
                ["共同/专属表征", "门控融合", "患者相似网络", "modality dropout 消融"],
                ["至少一个锚定模态", "缺失场景可推理", "单模态基线完整"],
                ["patient_similarity_edges.csv", "fusion_table.csv", "modality_ablation.csv"],
                ["患者相似网络", "模态贡献图"],
            ),
            _phase(
                "personalized_twin",
                "纵向更新与个体校准",
                "用后续观测更新患者状态；有足够数据时校准机制/状态空间模型。",
                ["纵向轨迹", "状态更新", "患者特异参数校准", "独立时点回测"],
                ["校准点与评估点分离", "参数可识别", "无纵向数据时仅标记 L1"],
                ["longitudinal_trajectories.csv", "individual_calibration_backtest.csv", "twin_maturity.json"],
                ["个体轨迹", "观测-预测回测图"],
            ),
            _phase(
                "uncertainty_counterfactual",
                "不确定性与情景模拟",
                "量化预测区间；仅在因果字段和重叠条件满足时运行反事实估计。",
                ["Bootstrap/贝叶斯不确定性", "positivity 检查", "交叉拟合 AIPW", "敏感性分析"],
                ["无治疗字段不生成反事实", "极端倾向率报警", "结果标注为观察性估计"],
                ["counterfactual_effects.csv", "uncertainty_summary.json", "scenario_audit.json"],
                ["倾向重叠图", "个体效应分布", "不确定性带"],
            ),
            _phase(
                "twin_dossier",
                "孪生档案与边界",
                "按成熟等级输出患者状态、可用模拟、验证证据和禁止解释边界。",
                ["成熟等级判定", "模型/数据溯源", "回测结果", "正式研究报告"],
                ["不把 L1 多模态模型称为治疗孪生", "每个情景有假设", "临床使用边界明确"],
                ["digital_twin_dossier.html", "twin_maturity.json", "formal_report.pdf"],
                ["孪生状态卡", "成熟度阶梯", "全链路图"],
            ),
        ],
    },
}


def _normalize_task(task_id: object) -> str:
    task = str(task_id or "").strip().lower()
    if task not in {"survival", "classification"}:
        raise PipelineInputError(
            "未知研究任务：%s；仅支持 survival 或 classification。" % task_id
        )
    return task


def _protocol_variant_phase(
    template: Dict[str, object],
    *,
    phase_id: str,
    title: str,
    goal: str,
    steps: List[str],
    quality_gates: List[str],
    research_outputs: List[str],
    visuals: List[str],
    execution_status: str = "",
    execution_note: str = "",
) -> Dict[str, object]:
    phase = copy.deepcopy(template)
    phase.update(
        {
            "id": phase_id,
            "title": title,
            "goal": goal,
            "steps": list(steps),
            "qualityGates": list(quality_gates),
            "researchOutputs": list(research_outputs),
            "visuals": list(visuals),
            "executionNote": execution_note,
        }
    )
    if execution_status:
        phase["executionStatus"] = execution_status
    return phase


def _handcrafted_pathomics_blueprint(
    payload: Dict[str, object],
    task: str,
) -> Dict[str, object]:
    templates = list(payload["phases"])
    is_survival = task == "survival"
    task_label = "生存" if is_survival else "分类"
    contract_title = "患者—标本—时间契约" if is_survival else "患者—标本—参考标准"
    contract_goal = (
        "冻结患者、HE 切片、time zero、事件和患者级开发/验证边界。"
        if is_survival
        else "冻结患者、HE 切片、分类标签、参考标准和患者级开发/验证边界。"
    )
    contract_steps = (
        ["定义 time zero 与事件", "登记切片采集时点", "核对患者—切片 ID", "按患者划分队列"]
        if is_survival
        else ["定义标签与参考标准", "登记切片来源", "核对患者—切片 ID", "按患者分层划分队列"]
    )
    outcome_steps = (
        ["Clinical-only 基线", "Pathomics-only 模型", "Clinical+Pathomics 融合", "C-index、时间 AUC、校准与 DCA"]
        if is_survival
        else ["Clinical-only 基线", "Pathomics-only 模型", "Clinical+Pathomics 融合", "AUROC、AUPRC、校准与 DCA"]
    )
    specs = [
        {
            "phase_id": "he_%s_pathomics_contract" % task,
            "title": contract_title,
            "goal": contract_goal,
            "steps": contract_steps,
            "quality_gates": ["同一患者不跨集合", "切片在预测时点可用", "排除与缺失原因可审计"],
            "research_outputs": ["pathomics_cohort_contract.json", "he_queue/matched_he.csv"],
            "visuals": ["病理队列流程图", "切片来源分布"],
        },
        {
            "phase_id": "he_%s_thumbnail_qc" % task,
            "title": "HE 缩略图与组织质控",
            "goal": "以有界缩略图检查可读性、组织覆盖和颜色范围，并记录失败切片。",
            "steps": ["读取切片尺寸", "生成有界 RGB 缩略图", "识别组织区域", "记录组织不足与读取失败"],
            "quality_gates": ["切片可读取", "组织像素达到阈值", "缩略图尺度留档", "失败原因完整"],
            "research_outputs": ["slide_qc.csv", "thumbnail_qc.json"],
            "visuals": ["组织轮廓缩略图", "组织覆盖率分布"],
            "execution_note": "当前执行器完成有界缩略图读取、组织区域识别和失败切片审计。",
        },
        {
            "phase_id": "he_%s_handcrafted_features" % task,
            "title": "传统 HE 病理组学特征",
            "goal": "按固定版本提取组织形态、RGB/HED 染色、灰度纹理和边缘统计。",
            "steps": ["组织面积与边界", "RGB/HED 分布", "灰度直方图与 GLCM", "边缘强度统计"],
            "quality_gates": ["固定 38 维列顺序", "算法版本和参数留档", "所有数值有限", "患者级一行一 ID"],
            "research_outputs": ["pathomics_feature_dictionary.json", "pathomics_parameter_audit.json"],
            "visuals": ["病理组学特征矩阵", "特征族分布"],
            "execution_status": "implemented",
            "execution_note": "当前执行器直接生成固定 38 维传统 HE 病理组学特征。",
        },
        {
            "phase_id": "he_%s_pathomics_fusion" % task,
            "title": "患者级病理组学与临床融合",
            "goal": "按患者 ID 对齐传统病理组学与临床变量，形成可追溯的统一建模表。",
            "steps": ["患者 ID 唯一性检查", "缺失切片显式编码", "特征缩放仅在训练折", "Clinical+Pathomics 融合"],
            "quality_gates": ["合并关系一对一", "测试集不参与预处理拟合", "缺失不伪装为零", "融合列来源可追溯"],
            "research_outputs": ["pathomics_lineage.json", "fusion_audit.json"],
            "visuals": ["患者级融合矩阵", "缺失结构图"],
            "execution_status": "implemented",
            "execution_note": "当前执行器生成患者级 HE 特征表和临床融合表。",
        },
        {
            "phase_id": "he_%s_pathomics_validation" % task,
            "title": "病理组学%s验证" % task_label,
            "goal": "在同一患者集合比较临床、病理组学和融合模型，并量化校准与不确定性。",
            "steps": outcome_steps,
            "quality_gates": ["三组模型使用同一划分", "筛选只在训练折", "置信区间可计算", "外部集不回流调参"],
            "research_outputs": ["pathomics_model_comparison.csv", "pathomics_validation_predictions.csv"],
            "visuals": (["时间 AUC", "校准", "DCA", "KM"] if is_survival else ["ROC/PR", "校准", "DCA", "混淆矩阵"]),
            "execution_note": "当前通用验证覆盖主要结局指标；独立外部验证仍需研究者提供。",
        },
        {
            "phase_id": "he_%s_pathomics_report" % task,
            "title": "可解释病理组学报告",
            "goal": "汇总特征定义、失败切片、患者级预测、验证等级和适用边界。",
            "steps": ["特征字典与参数", "失败切片清单", "患者级结果与图表", "正式报告与产物清单"],
            "quality_gates": ["每列有算法定义", "示意与真实结果分开", "隐私受控", "不作诊断级切片解释"],
            "research_outputs": ["pathomics_feature_dictionary.json", "pathomics_failure_audit.csv"],
            "visuals": ["病理组学研究流程图", "特征组贡献", "失败案例摘要"],
        },
    ]
    payload["phases"] = [
        _protocol_variant_phase(template, **spec)
        for template, spec in zip(templates, specs)
    ]
    payload.update(
        {
            "label": "临床 + HE 病理组学 · %s" % task_label,
            "maturity": "handcrafted_pathomics_%s_pipeline" % task,
            "evidence": ["claim", "tripod", "cap_wsi", "pathology_leakage"],
            "capabilityNote": "正式引擎执行有界缩略图组织质控、固定 38 维传统 HE 病理组学和患者级临床融合。",
            "outcomePhaseId": payload["phases"][4]["id"],
            "protocolVariant": "he_handcrafted_pathomics",
        }
    )
    return payload


def _structured_report_blueprint(
    payload: Dict[str, object],
    task: str,
) -> Dict[str, object]:
    templates = list(payload["phases"])
    is_survival = task == "survival"
    task_label = "生存" if is_survival else "分类"
    outcome_steps = (
        ["Clinical-only 基线", "Rules/Hash-only 模型", "Clinical+Report 融合", "C-index、时间 AUC、校准与 DCA"]
        if is_survival
        else ["Clinical-only 基线", "Rules/Hash-only 模型", "Clinical+Report 融合", "AUROC、AUPRC、校准与 DCA"]
    )
    specs = [
        {
            "phase_id": "report_%s_structured_contract" % task,
            "title": "报告语料与预测时点契约",
            "goal": "冻结患者、报告可见时间、结局定义和患者级开发/验证边界。",
            "steps": ["核对患者—报告 ID", "记录检查与签署时间", "截断预测时点后的文本", "按患者划分队列"],
            "quality_gates": ["未来文本禁入", "同一患者不跨集合", "重复报告有标记", "标签来源独立"],
            "research_outputs": ["structured_report_contract.json", "timeline_index.csv"],
            "visuals": ["报告队列流程图", "报告时间分布"],
        },
        {
            "phase_id": "report_%s_structured_evidence" % task,
            "title": "结构化报告证据",
            "goal": "从报告中提取章节、实体、否定、不确定性、测量值和时间关系。",
            "steps": ["章节切分", "实体与观察词识别", "否定/不确定性", "测量值与时间线"],
            "quality_gates": ["证据可回原文", "否定作用域可审计", "单位归一化", "缺失不等同阴性"],
            "research_outputs": ["report_entities.jsonl", "report_evidence.csv"],
            "visuals": ["结构化证据图", "测量值分布"],
            "execution_note": "当前执行器生成规则证据、否定、测量值和时间线统计。",
        },
        {
            "phase_id": "report_%s_rules_validation" % task,
            "title": "规则抽取复核",
            "goal": "在专家复核样本上分别评价实体、否定、测量和时间抽取，避免错误被结局指标掩盖。",
            "steps": ["抽样建立复核集", "实体准确率/召回率", "否定与测量准确率", "错误类型归档"],
            "quality_gates": ["复核规则预先声明", "标注一致性留档", "未达门槛时标记探索性", "不以结局标签修正规则"],
            "research_outputs": ["rules_validation.json", "annotation_agreement.csv"],
            "visuals": ["抽取混淆矩阵", "错误类型 Pareto"],
            "execution_status": "researcher_required",
            "execution_note": "人工金标准复核不由当前执行器自动生成。",
        },
        {
            "phase_id": "report_%s_rules_hashing" % task,
            "title": "规则与无状态字符哈希",
            "goal": "将结构化证据、规则计数和固定字符哈希组合成患者级报告特征。",
            "steps": ["规则计数", "无状态字符哈希", "患者级报告聚合", "Clinical+Report 融合"],
            "quality_gates": ["哈希维度固定", "全队列不拟合词表", "未来报告禁入", "特征来源可追溯"],
            "research_outputs": ["text_hashing_summary.json", "report_feature_dictionary.json"],
            "visuals": ["报告特征矩阵", "结构化证据构成"],
            "execution_status": "implemented",
            "execution_note": "当前执行器直接生成规则、否定、时间线和无状态字符哈希特征。",
        },
        {
            "phase_id": "report_%s_structured_validation" % task,
            "title": "结构化报告%s验证" % task_label,
            "goal": "比较临床、结构化报告和融合模型，并检查时间泄漏、校准和临床效用。",
            "steps": outcome_steps,
            "quality_gates": ["三组模型使用同一患者", "阈值和筛选只在训练折", "未来信息硬失败", "置信区间完整"],
            "research_outputs": ["structured_report_model_comparison.csv", "report_error_analysis.csv"],
            "visuals": (["时间 AUC", "校准", "DCA", "KM"] if is_survival else ["ROC/PR", "校准", "DCA", "混淆矩阵"]),
        },
        {
            "phase_id": "report_%s_structured_report" % task,
            "title": "脱敏证据链报告",
            "goal": "把患者级结果回链到脱敏的章节、实体、否定、测量和时间证据。",
            "steps": ["证据回链", "错误类型分析", "能力边界", "正式报告与产物清单"],
            "quality_gates": ["不展示未脱敏原文", "证据与派生值一致", "生成内容不替代参考标准", "验证等级明确"],
            "research_outputs": ["evidence_lineage.jsonl", "structured_evidence_report.html"],
            "visuals": ["患者证据时间线", "错误分类矩阵", "研究流程图"],
        },
    ]
    payload["phases"] = [
        _protocol_variant_phase(template, **spec)
        for template, spec in zip(templates, specs)
    ]
    payload.update(
        {
            "label": "临床 + 结构化报告 · %s" % task_label,
            "maturity": "structured_report_rules_%s_pipeline" % task,
            "evidence": ["radgraph", "negbio", "measurements", "label_leakage", "tripod"],
            "capabilityNote": "正式引擎执行章节、实体、否定、测量、时间线和无状态字符哈希，并与临床变量进行患者级融合。",
            "outcomePhaseId": payload["phases"][4]["id"],
            "protocolVariant": "report_rules_tfidf",
        }
    )
    return payload


def route_blueprint(
    task_id: object,
    experiment_id: object,
    habitat_mode: object = None,
    protocol_id: object = None,
) -> Dict[str, object]:
    route = str(experiment_id or "").strip()
    task = _normalize_task(task_id)
    task_routes = TASK_ROUTE_BLUEPRINTS.get(task, {})
    if route not in task_routes:
        raise PipelineInputError("未知实验路线，无法读取研究蓝图：%s" % route)
    payload = copy.deepcopy(task_routes[route])
    requested_habitat_mode = None if habitat_mode is None else str(habitat_mode or "").strip()
    requested_protocol_id = None if protocol_id is None else str(protocol_id or "").strip()
    if route == "clinical_habitat":
        variant_phases = payload.get("workflowVariantPhases", {})
        if not isinstance(variant_phases, dict) or not variant_phases:
            raise PipelineInputError("Habitat 研究蓝图缺少单/双时点阶段定义。")
        selected_mode = requested_habitat_mode or "single_timepoint_traditional"
        if selected_mode not in variant_phases:
            raise PipelineInputError("未知 Habitat 研究模式：%s" % selected_mode)
        mode_resolved = bool(requested_habitat_mode)
        payload["habitatMode"] = selected_mode if mode_resolved else "unresolved"
        payload["habitatModeResolved"] = mode_resolved
        payload["defaultDisplayMode"] = "single_timepoint_traditional"
        payload["modeResolution"] = {
            "resolved": mode_resolved,
            "selectedMode": selected_mode if mode_resolved else "",
            "selectionArtifact": "habitat_mode_config.json",
            "instruction": (
                "未显式传入 habitat_mode 时，phases 只是单时点默认展示；"
                "实际运行模式必须与同目录 habitat_mode_config.json 联合审计。"
            ),
        }
        payload["phases"] = copy.deepcopy(variant_phases[selected_mode])
        payload["outcomePhaseId"] = str(payload["phases"][4]["id"])
    elif requested_habitat_mode:
        raise PipelineInputError("仅 clinical_habitat 路线可指定 habitat_mode。")
    protocol_routes = {
        "he_handcrafted_pathomics": "clinical_he",
        "report_rules_tfidf": "clinical_report",
    }
    if requested_protocol_id in protocol_routes:
        expected_route = protocol_routes[requested_protocol_id]
        if route != expected_route:
            raise PipelineInputError(
                "研究协议 %s 不属于路线 %s。" % (requested_protocol_id, route)
            )
        if requested_protocol_id == "he_handcrafted_pathomics":
            payload = _handcrafted_pathomics_blueprint(payload, task)
        elif requested_protocol_id == "report_rules_tfidf":
            payload = _structured_report_blueprint(payload, task)
    if requested_protocol_id:
        payload["protocolId"] = requested_protocol_id
    payload.update(
        {
            "schema": "huangsir.radiomics.research_blueprint.v2",
            "version": BLUEPRINT_VERSION,
            "taskId": task,
            "experimentId": route,
            "pipelineKey": "%s:%s" % (task, route),
            "compatibility": {
                "previousSchema": "huangsir.radiomics.research_blueprint.v1",
                "phaseIdsStable": False,
                "migration": "v2 将运行阶段与任务专属研究阶段拆分；旧 phase ID 不应继续写入新审计记录。",
            },
            "capabilityLegend": {
                "implemented": "当前正式引擎直接执行",
                "partial": "当前引擎只覆盖其中一部分，研究者需补充质量门或产物",
                "conditional": "仅在协议、资产和数据条件满足时执行",
                "researcher_required": "当前引擎不执行；必须由研究团队独立完成并留档",
                "not_implemented": "当前产品尚未实现，不得标记为完成",
            },
        }
    )
    for phase in payload["phases"]:
        phase["taskId"] = task
        if phase.get("id") == payload.get("outcomePhaseId"):
            if task == "classification":
                phase["taskOutcome"] = "AUC (AUROC) / AUPRC / locked-threshold metrics / calibration / DCA"
            else:
                phase["taskOutcome"] = "C-index / time-dependent AUC / integrated Brier / calibration / DCA"
    payload["evidenceSources"] = [copy.deepcopy(EVIDENCE[key]) for key in payload.get("evidence", [])]
    return payload


def phase_blueprint(
    task_id: object,
    experiment_id: object,
    index: int,
    habitat_mode: object = None,
    protocol_id: object = None,
) -> Dict[str, object]:
    blueprint = route_blueprint(
        task_id,
        experiment_id,
        habitat_mode,
        protocol_id,
    )
    phases = blueprint["phases"]
    if int(index) < 1 or int(index) > len(phases):
        raise PipelineInputError("研究蓝图阶段编号超出范围：%s" % index)
    phase = copy.deepcopy(phases[int(index) - 1])
    status = str(phase.get("executionStatus", "partial") or "partial")
    status_text = {
        "implemented": "当前引擎直接执行，但仍须用产物核对质量门",
        "partial": "当前引擎仅部分覆盖，运行产物已生成不代表研究目标完成",
        "conditional": "仅在协议、数据与资产条件满足时执行，不得无条件标记完成",
        "researcher_required": "需研究团队独立完成，运行产物已生成不代表该质量门通过",
        "not_implemented": "当前产品尚未实现，不得标记为完成",
    }.get(status, "执行状态未知，不得标记为完成")
    original_gates = list(phase.get("qualityGates", []))
    primary_gate = original_gates[0] if original_gates else "阶段产物与输入契约一致"
    presentation_notice = "研究目标状态：%s；首要质量门：%s" % (status_text, primary_gate)
    phase["qualityGates"] = [presentation_notice] + original_gates[1:]
    phase["presentationNotice"] = presentation_notice
    if blueprint.get("habitatModeResolved") is False:
        mode_notice = (
            "Habitat 模式尚未传入方法面板；实际选择以 habitat_mode_config.json 为准，"
            "以下单时点默认展示不得解释为已选择的运行模式"
        )
        phase["steps"] = [mode_notice] + list(phase.get("steps", []))
        phase["qualityGates"][0] = "%s；%s" % (mode_notice, phase["qualityGates"][0])
        phase["presentationNotice"] = phase["qualityGates"][0]
    return phase


def stage_titles_for_route(
    task_id: object,
    experiment_id: object,
    habitat_mode: object = None,
) -> List[str]:
    return [
        str(item["title"])
        for item in route_blueprint(task_id, experiment_id, habitat_mode)["phases"]
    ]


def public_route_blueprints(task_id: object) -> List[Dict[str, object]]:
    task = _normalize_task(task_id)
    return [route_blueprint(task, route) for route in TASK_ROUTE_BLUEPRINTS[task]]


def validate_blueprint_registry() -> None:
    required_routes = {
        "clinical_radiomics",
        "clinical_radiomics_dl",
        "clinical_habitat",
        "clinical_he",
        "clinical_report",
        "digital_twin",
    }
    allowed_statuses = {
        "implemented",
        "partial",
        "conditional",
        "researcher_required",
        "not_implemented",
    }

    def validate_phases(
        task: str,
        route: str,
        phases: object,
        outcome_phase_id: object,
        variant: str = "",
    ) -> None:
        context = "%s:%s%s" % (task, route, (":" + variant) if variant else "")
        if not isinstance(phases, list) or len(phases) != 6:
            raise PipelineInputError("研究蓝图 %s 必须包含 6 个研究阶段。" % context)
        phase_ids = [str(phase.get("id", "") or "") for phase in phases]
        normalized_outcome = str(outcome_phase_id or "")
        if not normalized_outcome or normalized_outcome not in phase_ids:
            raise PipelineInputError("研究蓝图 %s 的结局阶段无效。" % context)
        if len(set(phase_ids)) != len(phase_ids):
            raise PipelineInputError("研究蓝图 %s 的阶段 ID 重复。" % context)
        for phase in phases:
            for key in (
                "id",
                "title",
                "goal",
                "steps",
                "qualityGates",
                "outputs",
                "researchOutputs",
                "visuals",
                "executionStatus",
            ):
                if not phase.get(key):
                    raise PipelineInputError(
                        "研究蓝图 %s 的阶段字段缺失：%s" % (context, key)
                    )
            if phase.get("executionStatus") not in allowed_statuses:
                raise PipelineInputError(
                    "研究蓝图 %s 的执行状态无效：%s"
                    % (context, phase.get("executionStatus"))
                )

    if set(TASK_ROUTE_BLUEPRINTS) != {"survival", "classification"}:
        raise PipelineInputError("研究蓝图任务注册不完整。")
    for task, task_routes in TASK_ROUTE_BLUEPRINTS.items():
        if set(task_routes) != required_routes:
            raise PipelineInputError("研究蓝图路线注册不完整：%s" % task)
        for route, blueprint in task_routes.items():
            if not blueprint.get("endpointContract") or not blueprint.get("executionPlan"):
                raise PipelineInputError("研究蓝图 %s:%s 缺少结局或执行契约。" % (task, route))
            validate_phases(
                task,
                route,
                blueprint.get("phases", []),
                blueprint.get("outcomePhaseId", ""),
            )
            if route == "clinical_habitat":
                variants = blueprint.get("workflowVariantPhases", {})
                expected_variants = {"single_timepoint_traditional", "dual_timepoint_delta"}
                if not isinstance(variants, dict) or set(variants) != expected_variants:
                    raise PipelineInputError("Habitat 单/双时点研究蓝图注册不完整：%s" % task)
                for variant, variant_phases in variants.items():
                    validate_phases(task, route, variant_phases, variant_phases[4]["id"], variant)
                single_text = " ".join(
                    str(value)
                    for phase in variants["single_timepoint_traditional"]
                    for value in (phase["title"], phase["goal"], *phase["steps"])
                ).lower()
                if any(token in single_text for token in ("t1", "delta", "landmark")):
                    raise PipelineInputError("Habitat 单时点蓝图混入双时点语义：%s" % task)
                dual_text = " ".join(
                    str(value)
                    for phase in variants["dual_timepoint_delta"]
                    for value in (phase["title"], phase["goal"], *phase["steps"])
                ).lower()
                for token in ("配准", "label matching", "delta", "landmark"):
                    if token not in dual_text:
                        raise PipelineInputError(
                            "Habitat 双时点蓝图缺少 %s：%s" % (token, task)
                        )
    for route in required_routes:
        survival = TASK_ROUTE_BLUEPRINTS["survival"][route]
        classification = TASK_ROUTE_BLUEPRINTS["classification"][route]
        survival_signature = [(phase["id"], phase["title"]) for phase in survival["phases"]]
        classification_signature = [(phase["id"], phase["title"]) for phase in classification["phases"]]
        if survival_signature == classification_signature:
            raise PipelineInputError("生存与分类蓝图不得共用相同阶段：%s" % route)


validate_blueprint_registry()
