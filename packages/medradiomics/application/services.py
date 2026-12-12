"""Stable application-facing API for the customer frontend.

The frontend imports only this module. Pipeline modules can therefore move or
change internally without spreading implementation imports through the UI.
"""

from medradiomics.pipeline.core import (
    PipelineInputError,
    PipelineBusyError,
    PipelineCheckpointStore,
    PipelineRunGuard,
    atomic_write_json,
    build_expert_protocol_config,
    build_protocol_config,
    build_feature_fusion_table,
    checkpoint_resume_info,
    clear_pipeline_checkpoint,
    release_stale_run_lock,
    ensure_output_input_isolation,
    input_change_token,
    default_expert_config,
    default_protocol_id,
    load_fusion_summary,
    load_expert_config,
    load_protocol_config,
    load_queue_manifest,
    load_pipeline_checkpoint,
    load_preflight_report,
    pipeline_checkpoint_matches_context,
    preflight_report_matches_inputs,
    runtime_config_fingerprint,
    runtime_config_change_token,
    public_protocol_options,
    phase_blueprint,
    route_blueprint,
    run_queue_matching,
    run_pipeline_preflight,
    validate_expert_config,
    validate_protocol_requirements,
    write_contract_report,
    write_expert_config,
    write_expert_protocol_config,
    write_expert_radiomics_yaml,
    expert_deep_training_overrides,
    feature_family_counts,
    feature_family_key,
    feature_family_label,
    public_feature_families,
    write_protocol_config,
)
from medradiomics.pipeline.step0_image_preprocess import load_preprocess_summary, preprocess_images_from_manifest
from medradiomics.pipeline.step1_feature_extract.extract_features import extract_features_from_manifest
from medradiomics.pipeline.step4_modeling_validation import run_downstream_analysis
from medradiomics.pipeline.step_deep_learning import (
    default_training_preset_id,
    extract_deep_features_from_manifest,
    load_deep_feature_summary,
    public_training_config,
    train_deep_model_from_manifest,
    training_preset_by_id,
    training_presets_for_task,
)
from medradiomics.pipeline.step_digital_twin import extract_twin_features_from_inputs, load_twin_feature_summary
from medradiomics.pipeline.step_habitat import extract_habitat_features_from_manifest, load_habitat_feature_summary
from medradiomics.pipeline.step_pathology import extract_he_features_from_inputs, load_he_feature_summary
from medradiomics.pipeline.step_report import extract_report_features_from_inputs, load_report_feature_summary
from medradiomics.pipeline.step_stats_workbench import (
    ALL_MODULES as STATS_MODULES,
    StatsInputError,
    excel_sheet_names,
    inspect_table,
    run_stats_workbench,
)
from medradiomics.pipeline.core.safe_paths import UnsafePathError as _UnsafePathError
from medradiomics.pipeline.core.safe_paths import inspect_path_no_reparse as _inspect_path_no_reparse
from medradiomics.pipeline.core.safe_paths import iter_files_no_reparse as _iter_files_no_reparse
from medradiomics.pipeline.core.safe_paths import require_directory_no_reparse as _require_directory_no_reparse
from medradiomics.visualization.renderer import apply_figure_style

from .membership import resolve_membership


def iter_safe_output_files(output_dir):
    """Enumerate regular output files without crossing a link or junction."""

    try:
        if _inspect_path_no_reparse(output_dir, allow_missing=True) is None:
            return
        _require_directory_no_reparse(output_dir)
        for path in _iter_files_no_reparse(output_dir):
            yield path
    except _UnsafePathError as exc:
        raise PipelineInputError("输出目录包含不安全路径：%s" % exc) from exc


__all__ = [name for name in globals() if not name.startswith("_")]
