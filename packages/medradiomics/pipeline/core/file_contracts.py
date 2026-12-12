from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path
from typing import Dict, Optional


PIPELINE_FILE_CONTRACTS = {
    "schema": "huangsir.radiomics.file_contracts.v2",
    "inputs": {
        "clinic": {
            "extensions": [".xlsx", ".xls", ".csv"],
            "requiredColumns": ["ID"],
            "survivalColumns": [
                "OS_time",
                "OS_event",
                "PFS_time",
                "PFS_event",
                "DFS_time",
                "DFS_event",
            ],
            "classificationTargetAliases": ["label", "group", "class", "target", "y"],
        },
        "image": {
            "extensions": [".nii.gz"],
            "kind": "folder",
            "rule": (
                "患者 ID 可对应标量/向量 2D、3D、4D NIfTI；支持 <序列>/<ID>、<ID>/<序列>、"
                "<ID>_<序列> 三种布局。同名 JSON sidecar 可声明 Modality、ChannelNames、"
                "ChannelModalities、ChannelTimepoints 与 AxisSemantic。"
            ),
        },
        "mask": {
            "extensions": [".nii.gz"],
            "kind": "folder",
            "rule": (
                "支持 ID.nii.gz、ID_mask/seg/roi.nii.gz、逐通道 Mask 与 4D selector；default Mask 或唯一"
                " SharedMask:true 可广播，exact/selector 绑定优先。正整数 labelmap 逐标签保留并校验。"
            ),
        },
        "precomputedDeepFeatures": {
            "extensions": [".csv", ".xlsx", ".xls"],
            "requiredColumns": ["ID"],
            "optional": True,
        },
        "precomputedHabitatFeatures": {
            "extensions": [".csv", ".xlsx", ".xls"],
            "requiredColumns": ["ID"],
            "optional": True,
        },
        "he": {
            "extensions": [".svs", ".tif", ".tiff", ".ndpi", ".mrxs", ".scn", ".png", ".jpg", ".jpeg"],
            "kind": "folder_or_file",
            "rule": "HE 文件名去掉扩展名后作为患者 ID；支持 ID_he.svs、ID_slide.tif、ID_wsi.ndpi 等后缀。",
        },
        "precomputedHeFeatures": {
            "extensions": [".csv", ".xlsx", ".xls"],
            "requiredColumns": ["ID"],
            "optional": True,
        },
        "report": {
            "extensions": [".txt", ".md", ".json", ".csv", ".xlsx", ".xls"],
            "kind": "folder_or_file",
            "rule": "报告文件名去掉扩展名后作为患者 ID；支持 ID_report.txt、ID_radiology.json，或带 ID 列的报告/报告特征表。",
        },
        "multimodal": {
            "extensions": [".csv", ".xlsx", ".xls"],
            "kind": "folder_or_file",
            "rule": "数字孪生数据目录可包含多张带 ID 列的影像、病历、基因、生信、蛋白、病理等特征表，允许不同模态缺失。",
        },
    },
    "outputs": {
        "queue": [
            "queue_manifest.json",
            "queue_match/matched_cohort.csv",
            "queue_match/unmatched_cohort.csv",
            "queue_match/clinical_features.csv",
            "queue_match/matched_clinical.csv",
        ],
        "imagingIntake": [
            "preflight_report.json",
            ".pipeline_runtime/preflight_report.json",
            "imaging_profile.json",
            "channel_registry.json",
        ],
        "imagePreprocess": [
            "image_preprocess_config.json",
            "image_preprocess_request.json",
            "image_preprocess/preprocessed_queue.csv",
            "image_preprocess/image_preprocess_summary.json",
            "image_preprocess/standardized/images/{CASE_STORAGE}/{CHANNEL_STORAGE}.nii.gz",
            "image_preprocess/standardized/masks/{CASE_STORAGE}/{CHANNEL_STORAGE}_mask.nii.gz (shared masks may reuse one materialized path)",
        ],
        "radiomics": [
            "features.csv",
            "feature_extraction_summary.json",
            "feature_extraction_parameters.json",
        ],
        "deepLearning": [
            "deep_learning_model_config.json",
            "deep_learning_model_request.json",
            "deep_features.csv",
            "deep_feature_summary.json",
            "analysis/deep_embedding.png",
            "analysis/deep_embedding_projection.png",
            "analysis/deep_shap_explanation.png",
            "analysis/deep_training_curve.png (when weights trained in-run)",
            "analysis/deep_result_manifest.json",
            "analysis/deep_explainability_manifest.json (when traceable medical explanations are generated)",
            "analysis/model_comparison_predictions.csv (held-out/OOF branch evidence)",
            "analysis/model_comparison_bootstrap.csv (saved resampling distribution)",
            "analysis/deep_embedding_coordinates.csv",
            "analysis/deep_feature_matrix.csv",
            "analysis/deep_performance_dashboard.png",
            "analysis/deep_feature_diagnostics.png",
            "analysis/deep_prediction_consistency.png",
            "analysis/deep_attention_atlas.png (when traceable image/model evidence supports attribution)",
            "analysis/deep_patch_attribution.png (when traceable patch attribution is estimable)",
            "analysis/deep_patient_explanations.png (when traceable patient-level explanation is estimable)",
            "analysis/deep_explainability_cases.csv (when traceable medical explanations are generated)",
            "medical3d_queue.csv (3D MedicalNet route)",
            "medical3d_foundation/medical3d_features.csv (3D MedicalNet route)",
            "medical3d_foundation/medical3d_model_asset.json (3D MedicalNet route)",
            "medical3d_foundation/medical3d_summary.json (3D MedicalNet route)",
            "ai_requests/medical3d_foundation.{request,response}.json and .log.txt (3D MedicalNet route)",
        ],
        "deepTraining": [
            "deep_training/deep_model_weights.pt",
            "deep_training/trained_model_config.json",
            "deep_training/training_history.csv",
            "deep_training/deep_training_summary.json",
            "deep_training/medical3d_finetuned_weights.pt (3D MedicalNet route)",
            "deep_training/medical3d_training_summary.json (3D MedicalNet route)",
        ],
        "habitat": [
            "habitat_request.json",
            "habitat/habitat_backend_config.json",
            "habitat/habitat_map_index.csv",
            "habitat_features.csv",
            "habitat_feature_summary.json",
            "habitat/figures/{ID}_habitat_preview.png",
            "habitat/figures/habitat_composition.png",
            "habitat/figures/habitat_k_selection.png (multi-K single-timepoint)",
            "habitat/figures/habitat_delta_heatmap.png (dual-timepoint)",
            "habitat/figures/habitat_timepoint_composition.png (dual-timepoint)",
        ],
        "he": [
            "he_feature_request.json",
            "he_queue/matched_he.csv",
            "he_queue/unmatched_he.csv",
            "he_features.csv",
            "he_feature_summary.json",
            "pathology_foundation/wsi_qc.csv",
            "pathology_foundation/wsi_qc/{ID}_sampling.jpg",
            "pathology_foundation/pathology_model_asset.json",
            "pathology_foundation/tile_embeddings/{ID}.npz",
        ],
        "report": [
            "report_feature_request.json",
            "report_queue/matched_report.csv",
            "report_queue/unmatched_report.csv",
            "report_features.csv",
            "report_feature_summary.json",
            "report_nlp/report_corpus.jsonl",
            "report_nlp/report_entities.jsonl",
            "report_nlp/report_rule_features.csv",
            "report_transformer/report_transformer_features.csv (Transformer protocol)",
            "report_transformer/report_transformer_asset.json (Transformer protocol)",
        ],
        "digitalTwin": [
            "digital_twin_request.json",
            "twin_queue/matched_twin.csv",
            "twin_features.csv",
            "twin_feature_summary.json",
            "digital_twin/missing_aware_representation.csv",
            "digital_twin/modality_completeness.png",
            "digital_twin/patient_similarity_network.png",
            "digital_twin/longitudinal_trajectory_heatmap.png (longitudinal protocol)",
            "digital_twin/counterfactual_effects.csv (AIPW-ready cohort)",
            "digital_twin/counterfactual_diagnostics.png (AIPW-ready cohort)",
        ],
        "fusion": [
            "fusion_table.csv",
            "fusion_summary.json",
        ],
        "modeling": [
            "analysis/analysis_summary.json",
            "analysis/analysis_report.xlsx",
            "analysis/cohort_flow.png",
            "analysis/table_one.png",
            "analysis/table_one.csv",
            "analysis/selected_features.csv",
            "analysis/radiomics_score_formula.csv",
            "analysis/classification_penalty_validation.csv",
            "analysis/feature_matrix_heatmap.png",
            "analysis/feature_correlation_heatmap.png",
            "analysis/annotated_feature_cluster_heatmap.png",
            "analysis/annotated_feature_cluster_heatmap.json",
            "analysis/lasso_feature_selection.png",
            "analysis/lasso_logistic_path.csv",
            "analysis/lasso_logistic_path.png",
            "analysis/lasso_logistic_cv.png",
            "analysis/lasso_cox_cv.png",
            "analysis/calibration_curve.png",
            "analysis/calibration_curve.csv",
            "analysis/calibration_hosmer_lemeshow.csv",
            "analysis/decision_curve.png",
            "analysis/nomogram.png",
            "analysis/external_validation_roc.png (multi-center classification: external-center cohort)",
            "analysis/external_validation_km.png (multi-center survival: external-center cohort)",
            "analysis/shap_summary.png",
            "analysis/shap_values.csv",
            "analysis/shap_waterfall.png",
            "analysis/shap_waterfall.csv",
            "analysis/shap_force.png",
            "analysis/shap_force.csv",
            "analysis/model_comparison.png",
            "analysis/model_comparison.csv",
            "analysis/model_comparison_delong.csv",
            "analysis/model_comparison_roc.csv",
            "analysis/radiomics_holdout_probability_distribution.png",
            "analysis/modality_holdout_probability_distribution.png",
            "analysis/publication_evidence_manifest.json",
            "analysis/external_validation_aggregate_evidence.csv",
            "analysis/external_validation.png",
            "analysis/external_multicenter_performance.png",
            "analysis/radiogenomics_association.png",
            "analysis/subgroup_forest.png",
            "analysis/reader_study.png",
            "analysis/cox_model.pkl or analysis/classifier.pkl",
            "analysis/km_risk_stratification.png or analysis/roc_curve.png",
        ],
        "researchProtocol": [
            "research_protocol.json",
        ],
        "advancedValidation": [
            "advanced_validation/advanced_validation_summary.json",
            "advanced_validation/oof_predictions.csv or advanced_validation/oof_risk_scores.csv",
            "advanced_validation/fold_metrics.csv",
            "advanced_validation/selection_stability.csv",
            "advanced_validation/oof_roc_curve.png or advanced_validation/oof_km_curve.png",
            "advanced_validation/conformal_prediction.png",
            "advanced_validation/conformal_prediction.csv",
            "advanced_validation/harmonization/combat_summary.json (ComBat protocol)",
            "advanced_validation/harmonization/combat_parameters.npz (ComBat protocol)",
        ],
        "formalReport": [
            "formal_report/formal_report.html",
            "formal_report/formal_report.docx",
            "formal_report/formal_report.pdf",
            "formal_report/reporting_checklist.csv",
            "formal_report/artifact_manifest.csv",
            "formal_report/report_provenance.json",
            "formal_report/formal_report_summary.json",
            "formal_report/publication_results.zip",
            "formal_report/publication_package/Methods.md (compatibility fixed delivery file)",
            "formal_report/publication_package/Methods.html (compatibility fixed delivery file)",
            "formal_report/publication_package/manifest.json (compatibility fixed delivery file)",
            "formal_report/publication_package/reproducibility.json (compatibility fixed delivery file)",
            "formal_report/publication_package/README.md (fixed delivery file in both layouts)",
            "formal_report/publication_package/methods/Methods.md (versioned fixed delivery file)",
            "formal_report/publication_package/methods/Methods.html (versioned fixed delivery file)",
            "formal_report/publication_package/manifest/deliverable_manifest.csv (versioned fixed delivery file)",
            "formal_report/publication_package/manifest/reproducibility_manifest.json (versioned fixed delivery file)",
        ],
        "figureStyle": [
            "figure_style.json",
            "figure_style_apply_request.json",
            "figure_style_render_manifest.json",
            "styled_figures/current/**/*.png",
            "styled_figures/<STYLE>_<PALETTE>/**/*.(png|svg|pdf)",
            "figure_style_originals/** (first-apply backup)",
        ],
    },
    "routes": {
        "clinical_radiomics": ["queue", "imagingIntake", "researchProtocol", "imagePreprocess", "radiomics", "fusion", "modeling", "advancedValidation", "formalReport", "figureStyle"],
        "clinical_radiomics_dl": ["queue", "imagingIntake", "researchProtocol", "imagePreprocess", "radiomics", "deepLearning", "deepTraining", "fusion", "modeling", "advancedValidation", "formalReport", "figureStyle"],
        "clinical_habitat": ["queue", "imagingIntake", "researchProtocol", "imagePreprocess", "habitat", "fusion", "modeling", "advancedValidation", "formalReport", "figureStyle"],
        "clinical_he": ["queue", "researchProtocol", "he", "fusion", "modeling", "advancedValidation", "formalReport", "figureStyle"],
        "clinical_report": ["queue", "researchProtocol", "report", "fusion", "modeling", "advancedValidation", "formalReport", "figureStyle"],
        "digital_twin": ["queue", "researchProtocol", "digitalTwin", "fusion", "modeling", "advancedValidation", "formalReport", "figureStyle"],
    },
    "evidenceManifests": {
        "publicationEvidence": {
            "path": "analysis/publication_evidence_manifest.json",
            "schema": "huangsir.radiomics.publication_evidence_manifest.v1",
            "externalValidationAggregateEvidence": {
                "path": "analysis/external_validation_aggregate_evidence.csv",
                "schema": "huangsir.radiomics.external_validation_aggregate_evidence.v1",
                "producer": "pipeline.step5_advanced_validation.external_validation.v1",
                "rowRole": "one aggregate row per external center",
                "countBindings": ["sum(centerSampleCount)", "unique(centerFingerprint)"],
                "fingerprintBindings": [
                    "cohortFingerprint",
                    "developmentFingerprint",
                    "cohortFingerprint != developmentFingerprint",
                ],
            },
            "registeredAggregateFigures": [
                "analysis/external_validation.png",
                "analysis/external_multicenter_performance.png",
                "analysis/radiogenomics_association.png",
                "analysis/subgroup_forest.png",
                "analysis/reader_study.png",
            ],
            "fileExistenceSufficientForReady": False,
            "requiredBindings": [
                "figure-specific evidence schema",
                "provenance",
                "aggregate cohort count",
                "fixed-schema aggregate evaluation CSV and SHA-256 for external validation",
                "recomputed external sample and center counts",
                "distinct external and development cohort fingerprints",
                "relative path below the current Output",
                "SHA-256 of the current Output artifact",
            ],
        },
    },
    "normalization": {
        "strategy": "imaging_profile_routed",
        "profiles": {
            "ct_hu_preserve_v1": {
                "normalizeMethod": "none",
                "radiomicsProfileId": "ct_fixed_bin_width_25_v1",
                "radiomicsBinWidth": 25.0,
            },
            "mr_roi_zscore_v1": {
                "normalizeMethod": "zscore",
                "radiomicsProfileId": "normalized_fixed_bin_width_0_25_v1",
                "radiomicsBinWidth": 0.25,
            },
            "us_roi_zscore_v1": {
                "normalizeMethod": "zscore",
                "radiomicsProfileId": "normalized_fixed_bin_width_0_25_v1",
                "radiomicsBinWidth": 0.25,
            },
            "generic_roi_zscore_v1": {
                "normalizeMethod": "zscore",
                "radiomicsProfileId": "normalized_fixed_bin_width_0_25_v1",
                "radiomicsBinWidth": 0.25,
            },
        },
        "roiPolicy": "preserve_positive_integer_labels",
        "supportedMethods": ["zscore", "minmax", "none"],
        "supportedScopes": ["mask", "nonzero", "whole"],
    },
}


def expected_outputs_for_route(experiment_id: str) -> Dict[str, list]:
    stages = PIPELINE_FILE_CONTRACTS["routes"].get(experiment_id, [])
    outputs = PIPELINE_FILE_CONTRACTS["outputs"]
    return {stage: outputs.get(stage, []) for stage in stages}


def build_contract_report(experiment_id: Optional[str] = None) -> Dict[str, object]:
    report = {
        "schema": "huangsir.radiomics.file_contract_report.v1",
        "createdAt": datetime.now().isoformat(timespec="seconds"),
        "contracts": PIPELINE_FILE_CONTRACTS,
    }
    if experiment_id:
        report["experimentId"] = experiment_id
        report["expectedOutputs"] = expected_outputs_for_route(experiment_id)
    return report


def write_contract_report(output_path: object, experiment_id: Optional[str] = None) -> Dict[str, object]:
    path = Path(str(output_path))
    path.parent.mkdir(parents=True, exist_ok=True)
    report = build_contract_report(experiment_id)
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Write radiomics workflow file contract report.")
    parser.add_argument("--output", required=True, help="Output JSON path")
    parser.add_argument("--experiment", default="", help="Optional experiment id")
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    report = write_contract_report(args.output, args.experiment or None)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
