"""影像组学（radiomics）：黄Sir/HuangSir 功能在 kunai_std 内的迁移实现。

与 HuangSir 的对应关系（主链路）
------------------------------
| HuangSir step | 本模块 |
|---------------|--------|
| step0 图像预处理 | :mod:`kunai_std.radiomics.preprocess` |
| step1 特征提取 | :mod:`kunai_std.radiomics.features`（内置引擎 / pyradiomics 委托） |
| step2 特征表 | :mod:`kunai_std.radiomics.table` |
| step3 特征筛选 | :mod:`kunai_std.radiomics.selection` |
| step4 建模验证 | :mod:`kunai_std.radiomics.model`（分类走 ml，生存走 Cox+C-index） |
| step5 高级验证 | :func:`kunai_std.stats.prediction.prediction_model`（校准/DCA） |
| step6 报告 | :mod:`kunai_std.radiomics.report`（MD/HTML/Word） |
| 工具箱 | :mod:`kunai_std.radiomics.tools`（脱敏/纹理图/热图） |
| 功能对照 | :mod:`kunai_std.radiomics.parity`（212 条账本逐项） |

设计原则
--------
* **零重依赖可跑**：NIfTI 读写自实现（``datasets``），特征内置 firstorder/shape/glcm；
  装了 pyradiomics 才启用全量特征（自动检测，结果里标 ``engine``）。
* **复现优先**：每步产物落盘（``step0_*`` … ``step6_*``），配置写进 ``manifest.json``。
* **不夸大**：内置引擎不是全量 1000+ 维，报告与 ``metrics.json`` 都会写明引擎。

快速开始::

    import kunai_std as ks

    res = ks.radiomics.run_pipeline(ks.radiomics.RadiomicsConfig(
        root="data/lung", outcome="label", clinical="data/clinical.csv",
    ))
    print(res.metrics["n_features"], res.metrics.get("test_auc"))
"""
from __future__ import annotations

from .datasets import Volume, load_any, read_dicom_series, read_nifti, write_nifti
from .features import ExtractConfig, extract_case, extract_with_pyradiomics, summarize
from .model import concordance_index, rad_score, train_classification, train_multiclass, train_survival
from .parity import coverage, summary_text, table as parity_table, write_markdown, write_markdown as write_parity
from .pipeline import RadiomicsConfig, discover_cases, run_pipeline
from .preprocess import (
    crop_to_mask, denoise, normalize, preprocess_case, resample_like, resample_to_spacing,
    super_resample,
)
from .report import build_report, radiomics_report
from .roi import check_geometry, habitat_partition, ith_score, multi_region, ring_mask
from .selection import corr_prune, icc_filter, lasso_select, select_features, univariate, variance_filter
from .table import build_feature_table, case_id_from_name, merge_clinical
from .tools import anonymize_border, anonymize_file, feature_heatmap, texture_map

__all__ = [
    # 数据
    "Volume", "read_nifti", "write_nifti", "load_any", "read_dicom_series",
    # 预处理
    "preprocess_case", "resample_to_spacing", "resample_like", "normalize",
    "crop_to_mask", "denoise", "super_resample",
    # ROI
    "multi_region", "ring_mask", "habitat_partition", "ith_score", "check_geometry",
    # 特征
    "ExtractConfig", "extract_case", "extract_with_pyradiomics", "summarize",
    # 表与筛选
    "build_feature_table", "merge_clinical", "case_id_from_name",
    "select_features", "icc_filter", "variance_filter", "corr_prune", "univariate", "lasso_select",
    # 建模
    "train_classification", "train_survival", "train_multiclass", "rad_score", "concordance_index",
    # 报告与工具
    "build_report", "radiomics_report", "feature_heatmap", "texture_map",
    "anonymize_border", "anonymize_file",
    # 流水线与对照
    "RadiomicsConfig", "run_pipeline", "discover_cases",
    "coverage", "summary_text", "parity_table", "write_markdown", "write_parity",
]
