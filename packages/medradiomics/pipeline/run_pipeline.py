from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path

os.environ.setdefault("MKL_THREADING_LAYER", "SEQUENTIAL")
os.environ.setdefault("OMP_NUM_THREADS", "1")

from medradiomics.pipeline.core.file_contracts import write_contract_report
from medradiomics.pipeline.core.feature_fusion import build_feature_fusion_table
from medradiomics.pipeline.core.protocols import (
    build_protocol_config,
    default_protocol_id,
    protocol_by_id,
    validate_protocol_requirements,
    write_protocol_config,
)
from medradiomics.pipeline.core.queue_match import (
    SURVIVAL_TIME_UNITS,
    PipelineInputError,
    run_queue_matching,
)
from medradiomics.pipeline.core.resilience import (
    PipelineBusyError,
    PipelineRunGuard,
    clear_pipeline_checkpoint,
    ensure_output_input_isolation,
    run_pipeline_preflight,
    write_completed_cli_checkpoint,
)
from medradiomics.pipeline.core.result_report import (
    RunJournal,
    build_process_archive,
    build_result_report,
    write_troubleshooting_log,
)
from medradiomics.pipeline.step0_image_preprocess import preprocess_images_from_manifest
from medradiomics.pipeline.step1_feature_extract.extract_features import extract_features_from_manifest
from medradiomics.pipeline.step4_modeling_validation import run_downstream_analysis
from medradiomics.pipeline.step_deep_learning import extract_deep_features_from_manifest, train_deep_model_from_manifest
from medradiomics.pipeline.step_digital_twin import extract_twin_features_from_inputs
from medradiomics.pipeline.step_habitat import extract_habitat_features_from_manifest
from medradiomics.pipeline.step_pathology import extract_he_features_from_inputs
from medradiomics.pipeline.step_report import extract_report_features_from_inputs


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run radiomics workflow from queue matching to modeling outputs.")
    parser.add_argument("--task", default="survival", choices=["survival", "classification"])
    parser.add_argument(
        "--experiment",
        default="clinical_radiomics",
        choices=["clinical_radiomics", "clinical_radiomics_dl", "clinical_habitat", "clinical_he", "clinical_report", "digital_twin"],
    )
    parser.add_argument("--clinic", required=True, help="Clinic table path: .xlsx, .xls, or .csv")
    parser.add_argument("--images", default="", help="Folder containing image .nii.gz files or sequence folders")
    parser.add_argument("--masks", default="", help="Folder containing mask .nii.gz files or sequence folders")
    parser.add_argument("--output", required=True, help="Output folder")
    parser.add_argument("--sequence-filter", default="", help="Optional sequence filter, e.g. T0_ for baseline MRI")
    parser.add_argument(
        "--roi-label",
        default=0,
        type=int,
        help="Analyse a single mask ROI label (e.g. 1 for primary tumour) when masks carry more "
        "than one label or the cohort's label sets differ; 0 means use every positive label",
    )
    parser.add_argument("--limit", default=0, type=int, help="Fast-mode sample limit after queue matching")
    parser.add_argument("--settings", default="", help="Optional PyRadiomics YAML parameter file")
    parser.add_argument("--radiomics-engine", default="", choices=["", "pyradiomics", "fast"], help="Radiomics engine; fast uses SimpleITK/NumPy statistics")
    parser.add_argument("--skip-radiomics", action="store_true", help="Skip PyRadiomics extraction")
    parser.add_argument("--skip-analysis", action="store_true", help="Skip feature selection/modeling analysis")
    parser.add_argument("--dl-config", default="", help="Optional deep_learning_model_config.json")
    parser.add_argument("--deep-source", default="", help="Optional precomputed deep feature table or folder")
    parser.add_argument("--dl-engine", default="torch", choices=["torch", "interface"], help="Deep Learning engine")
    parser.add_argument("--train-dl", action="store_true", help="Train Deep Learning weights before feature extraction")
    parser.add_argument("--dl-training-preset", "--dl-train-preset", default="auto", help="Deep Learning training template id")
    parser.add_argument("--dl-train-epochs", default=None, type=int, help="Legacy debug override for training epochs")
    parser.add_argument("--dl-train-lr", default=None, type=float, help="Legacy debug override for learning rate")
    parser.add_argument("--dl-train-limit", default=0, type=int, help="Optional sample limit for Deep Learning training")
    parser.add_argument("--dl-train-task", default="auto", choices=["auto", "classification", "survival"], help="Legacy debug override for training objective")
    parser.add_argument("--dl-train-target", default="", help="Legacy debug override for classification target")
    parser.add_argument("--dl-freeze-backbone", action="store_true", help="Legacy debug override: train only the DL prediction head")
    parser.add_argument(
        "--exploratory-dl-training",
        action="store_true",
        help="Explicitly allow legacy full-cohort supervised DL training for debug/teaching only",
    )
    parser.add_argument("--habitat-source", default="", help="Optional precomputed habitat feature table or folder")
    parser.add_argument("--habitats", default=4, type=int, help="Selected habitat region count for habitat modeling")
    parser.add_argument("--habitat-mode", default="single_timepoint_traditional", choices=["single_timepoint_traditional", "dual_timepoint_delta"], help="Habitat workflow mode")
    parser.add_argument("--habitat-range", default="2,3,4,5,6,7", help="Comma-separated K values for single-timepoint habitat")
    parser.add_argument(
        "--habitat-compute-backend",
        default="cpu",
        choices=["auto", "cpu", "cuda"],
        help=(
            "Habitat clustering backend; defaults to CPU. "
            "Explicit auto may use CUDA when available, while explicit cuda fails if unavailable."
        ),
    )
    parser.add_argument("--baseline-prefix", default="T0", help="Baseline prefix for dual-timepoint habitat")
    parser.add_argument("--followup-prefix", default="T1", help="Follow-up prefix for dual-timepoint habitat")
    parser.add_argument("--habitat-registration-evidence", default="", help="Per-patient completed registration evidence table")
    parser.add_argument("--habitat-label-correspondence", default="", help="Per-patient T0/T1 habitat label correspondence table")
    parser.add_argument(
        "--exploratory-habitat-delta",
        action="store_true",
        help="Allow clearly labelled exploratory dual-timepoint output without formal evidence",
    )
    parser.add_argument("--he", default="", help="HE slide folder or precomputed HE feature table for clinical_he route")
    parser.add_argument("--report", default="", help="Report folder/table for clinical_report route")
    parser.add_argument(
        "--survival-endpoint",
        default="",
        choices=["", "OS", "PFS", "DFS"],
        help="Explicit OS/PFS/DFS endpoint when the Clinic table contains more than one complete pair",
    )
    parser.add_argument(
        "--survival-time-unit",
        default="",
        choices=[""] + list(SURVIVAL_TIME_UNITS),
        help=(
            "Explicit follow-up time unit: days/weeks/months/years. "
            "Legacy omission is allowed but is never guessed."
        ),
    )
    parser.add_argument(
        "--positive-class",
        default="",
        help="Explicit positive class label for binary classification; common labels may be auto-inferred",
    )
    parser.add_argument(
        "--classification-target",
        default="",
        help="Explicit Clinic classification target column when multiple candidates are present",
    )
    parser.add_argument("--report-index-time-column", default="", help="Clinic time-zero/index timestamp column for formal report NLP")
    parser.add_argument("--report-time-column", default="", help="Per-document timestamp column for formal report NLP")
    parser.add_argument(
        "--exploratory-report-nlp",
        action="store_true",
        help="Allow clearly labelled exploratory report analysis without a verified time-zero contract",
    )
    parser.add_argument("--multimodal", default="", help="Multimodal table/folder for digital_twin route")
    parser.add_argument("--preprocess-config", default="", help="Optional image_preprocess_config.json")
    parser.add_argument("--protocol", default="", help="Locked research protocol id; defaults to the route baseline")
    parser.add_argument("--skip-advanced-validation", action="store_true", help="Skip nested/external validation")
    parser.add_argument("--skip-formal-report", action="store_true", help="Skip HTML/DOCX/PDF report export")
    return parser


def default_settings_path() -> str:
    candidate = Path(__file__).resolve().parent / "step1_feature_extract" / "params_default.yaml"
    return str(candidate) if candidate.exists() else ""


def fast_settings_path() -> str:
    candidate = Path(__file__).resolve().parent / "step1_feature_extract" / "params_fast.yaml"
    return str(candidate) if candidate.exists() else ""


def _main_args(args: argparse.Namespace, guard: object = None, journal: object = None) -> int:
    output_dir = Path(args.output)
    if journal is None:
        journal = RunJournal(task_id=args.task, experiment_id=args.experiment)

    def mark(phase: str, message: str, percent: int) -> None:
        # Advance the run-lock phase/percent so a polling UI shows real progress
        # instead of freezing on the initial "preparing" for the whole run.
        # Also record the milestone into the concise troubleshooting journal.
        journal.milestone(phase, message)
        if guard is None:
            return
        try:
            guard.update_status(phase, message, percent)
        except Exception:  # noqa: BLE001 - progress is best-effort, never fatal
            pass

    def fail(code: int, message: str) -> int:
        # Record the failure reason into the concise log, then surface it as before.
        journal.error(message)
        print(message)
        return code

    def _format_eta_hint(seconds: float) -> str:
        # Coarse, whitelist-friendly ETA ("45 秒" / "3 分钟"): digits + a fixed
        # unit word only, so it survives the run-lock message sanitizer.
        s = int(max(0.0, seconds))
        if s < 90:
            return "%d 秒" % max(10, (s // 10) * 10)
        return "%d 分钟" % max(1, min(9999, int(round(s / 60.0))))

    def _stage_progress(phase: str, start_pct: int, end_pct: int):
        # Report per-case movement for the slow full-resolution stages so a polling
        # UI shows "（X/N 例·约剩 …）" instead of a frozen bar. ETA is derived from
        # elapsed time and cases done since this stage's first callback.
        state = {"t0": None}

        def _cb(completed: object, total: object, _name: object = "") -> None:
            try:
                done = max(0, int(completed))
                tot = max(1, int(total))
            except (TypeError, ValueError):
                done, tot = 0, 1
            if state["t0"] is None:
                state["t0"] = time.monotonic()
            ratio = min(1.0, done / tot)
            percent = int(start_pct + (end_pct - start_pct) * ratio)
            eta_suffix = ""
            elapsed = time.monotonic() - state["t0"]
            if 1 <= done < tot and elapsed > 1.0:
                eta_suffix = "·约剩 " + _format_eta_hint(elapsed / done * (tot - done))
            mark(phase, "（%d/%d 例%s）" % (done, tot, eta_suffix), percent)

        return _cb

    try:
        protocol_id = args.protocol or default_protocol_id(args.experiment, args.task)
        protocol_by_id(args.experiment, protocol_id, args.task)
        protocol_config = build_protocol_config(args.task, args.experiment, protocol_id)
        validate_protocol_requirements(
            protocol_config,
            habitat_mode=args.habitat_mode if args.experiment == "clinical_habitat" else "",
        )
    except PipelineInputError as exc:
        return fail(2, "研究方案无效：" + str(exc))

    sequence_filter = args.sequence_filter
    if args.experiment == "clinical_habitat" and args.habitat_mode == "dual_timepoint_delta" and not sequence_filter:
        sequence_filter = "all"
    preflight_inputs = {
        "clinic": args.clinic,
        "image": args.images,
        "mask": args.masks,
        "he": args.he,
        "report": args.report,
        "multimodal": args.multimodal,
    }
    runtime_config = {
        "entrypoint": "cli",
        "radiomicsEngine": args.radiomics_engine or ("fast" if args.limit else "pyradiomics"),
        "settingsPath": args.settings,
        "preprocessConfigPath": args.preprocess_config,
        "deepConfigPath": args.dl_config,
        "deepSourcePath": args.deep_source,
        "habitatSourcePath": args.habitat_source,
        "habitatRegistrationEvidencePath": args.habitat_registration_evidence,
        "habitatLabelCorrespondencePath": args.habitat_label_correspondence,
        "exploratoryHabitatDelta": bool(args.exploratory_habitat_delta),
        "sequenceFilter": sequence_filter,
        "roiLabel": int(args.roi_label) if int(args.roi_label or 0) > 0 else "",
        "researchProtocol": protocol_config,
        "survivalEndpoint": args.survival_endpoint,
        "survivalTimeUnit": args.survival_time_unit,
        "classificationTarget": str(args.classification_target or "").strip(),
        "positiveClass": str(args.positive_class or "").strip(),
        "reportTimeZero": {
            "indexTimeColumn": args.report_index_time_column,
            "reportTimeColumn": args.report_time_column,
            "exploratory": bool(args.exploratory_report_nlp),
        },
        "skipAnalysis": bool(args.skip_analysis),
        "skipAdvancedValidation": bool(args.skip_advanced_validation),
        "skipFormalReport": bool(args.skip_formal_report),
    }
    if args.dl_config:
        try:
            dl_payload = json.loads(Path(args.dl_config).read_text(encoding="utf-8"))
        except (OSError, TypeError, ValueError):
            dl_payload = {}
        if isinstance(dl_payload, dict):
            weight_values = [
                str(dl_payload.get(key, "") or "").strip()
                for key in ("weightPath", "weightsPath", "checkpoint", "checkpointPath")
                if str(dl_payload.get(key, "") or "").strip()
            ]
            if len(set(weight_values)) > 1:
                return fail(2, "Deep Learning 配置包含互相冲突的权重路径别名。")
            runtime_config["weightPath"] = weight_values[0] if weight_values else ""
    if args.experiment == "clinical_habitat":
        runtime_config["habitat"] = {
            "modeId": args.habitat_mode,
            "baselinePrefix": args.baseline_prefix,
            "followupPrefix": args.followup_prefix,
        }
    def preflight_progress(phase: str, completed: object, total: object, detail: object) -> None:
        # Advance run.lock through the preflight so a polling UI shows real
        # per-file movement instead of freezing on "preparing" for the whole
        # (often slow) fingerprint/NIfTI verification pass.
        ranges = {
            "preparing": (2, 8),
            "fingerprint": (8, 45),
            "clinical": (45, 52),
            "queue": (52, 58),
            "nifti": (58, 90),
            "finalizing": (90, 95),
        }
        start, end = ranges.get(str(phase), (8, 90))
        try:
            ratio = float(max(0, int(completed))) / max(1, int(total))
        except (TypeError, ValueError):
            ratio = 0.0
        percent = int(start + (end - start) * min(1.0, max(0.0, ratio)))
        mark(str(phase), str(detail or ""), percent)

    mark("fingerprint", "正在读取输入并计算指纹", 8)
    try:
        preflight_report = run_pipeline_preflight(
            task_id=args.task,
            experiment_id=args.experiment,
            inputs=preflight_inputs,
            output_dir=output_dir,
            sequence_filter=sequence_filter,
            runtime_config=runtime_config,
            progress_callback=preflight_progress,
        )
    except PipelineInputError as exc:
        return fail(2, "数据预检失败：" + str(exc))
    if not bool(preflight_report.get("passed", False)):
        messages = [
            str(check.get("message", "") or "")
            for check in list(preflight_report.get("checks", []) or [])
            if check.get("status") == "error"
        ]
        return fail(2, "数据预检未通过：" + "；".join(message for message in messages if message))

    mark("clinical", "数据预检通过，正在建立分析队列", 22)
    # The CLI has no resume semantics. A successful new preflight therefore
    # starts from a clean allow-listed output set while preserving user config.
    try:
        clear_pipeline_checkpoint(output_dir, archive=True, preserve_preflight=True)
        protocol_config = write_protocol_config(output_dir, args.task, args.experiment, protocol_id)
    except PipelineInputError as exc:
        return fail(2, "无法隔离上一轮输出：" + str(exc))

    try:
        if args.experiment == "clinical_he":
            if not args.he:
                raise PipelineInputError("clinical_he 路线需要 --he 指向 HE 切片文件夹或 HE 特征表。")
            he_summary = extract_he_features_from_inputs(
                task_id=args.task,
                clinic_path=args.clinic,
                he_path=args.he,
                output_dir=args.output,
                protocol_config=protocol_config,
                survival_endpoint=args.survival_endpoint,
                survival_time_unit=args.survival_time_unit,
                positive_class=args.positive_class,
                classification_target=args.classification_target,
            )
            manifest = json.loads((Path(args.output) / "queue_manifest.json").read_text(encoding="utf-8"))
        elif args.experiment == "clinical_report":
            if not args.report:
                raise PipelineInputError("clinical_report 路线需要 --report 指向报告文件夹、报告表或报告特征表。")
            report_summary = extract_report_features_from_inputs(
                task_id=args.task,
                clinic_path=args.clinic,
                report_path=args.report,
                output_dir=args.output,
                protocol_config=protocol_config,
                survival_endpoint=args.survival_endpoint,
                survival_time_unit=args.survival_time_unit,
                positive_class=args.positive_class,
                classification_target=args.classification_target,
                time_zero_config=runtime_config["reportTimeZero"],
            )
            manifest = json.loads((Path(args.output) / "queue_manifest.json").read_text(encoding="utf-8"))
        elif args.experiment == "digital_twin":
            if not args.multimodal:
                raise PipelineInputError("digital_twin 路线需要 --multimodal 指向多模态特征表或数据目录。")
            twin_summary = extract_twin_features_from_inputs(
                task_id=args.task,
                clinic_path=args.clinic,
                multimodal_path=args.multimodal,
                output_dir=args.output,
                protocol_config=protocol_config,
                survival_endpoint=args.survival_endpoint,
                survival_time_unit=args.survival_time_unit,
                positive_class=args.positive_class,
                classification_target=args.classification_target,
            )
            manifest = json.loads((Path(args.output) / "queue_manifest.json").read_text(encoding="utf-8"))
        else:
            if not args.images or not args.masks:
                raise PipelineInputError("该路线需要 --images 和 --masks。")
            manifest = run_queue_matching(
                task_id=args.task,
                experiment_id=args.experiment,
                clinic_path=args.clinic,
                image_dir=args.images,
                mask_dir=args.masks,
                output_dir=args.output,
                sequence_filter=sequence_filter,
                survival_endpoint=args.survival_endpoint,
                survival_time_unit=args.survival_time_unit,
                positive_class=args.positive_class,
                classification_target=args.classification_target,
            )
    except PipelineInputError as exc:
        return fail(2, "队列匹配失败：" + str(exc))
    except Exception as exc:  # noqa: BLE001
        return fail(1, f"队列匹配发生未预期异常：{exc.__class__.__name__}：{exc}")

    output_path = output_dir / "queue_manifest.json"
    journal.set_header(
        样本数=manifest.get("counts", {}).get("matched", "") if isinstance(manifest, dict) else "",
        引擎=runtime_config.get("radiomicsEngine", ""),
    )
    extra = {}
    extra["preflight"] = preflight_report
    extra["researchProtocol"] = protocol_config
    if args.experiment == "clinical_he":
        extra["he"] = he_summary
    elif args.experiment == "clinical_report":
        extra["report"] = report_summary
    elif args.experiment == "digital_twin":
        extra["digitalTwin"] = twin_summary
    fast_limit = args.limit or None

    try:
        write_contract_report(output_dir / "pipeline_file_contracts.json", args.experiment)
        if args.experiment not in {"clinical_he", "clinical_report", "digital_twin"}:
            mark("preprocess", "队列已建立，正在标准化影像与 ROI", 40)
            extra["preprocess"] = preprocess_images_from_manifest(
                manifest_path=output_path,
                config_path=args.preprocess_config or None,
                output_dir=output_dir,
                progress_callback=_stage_progress("preprocess", 40, 55),
                limit=fast_limit,
            )

        if args.experiment in {"clinical_radiomics", "clinical_radiomics_dl"} and not args.skip_radiomics:
            radiomics_engine = args.radiomics_engine or ("fast" if fast_limit else "pyradiomics")
            if args.settings:
                settings_path = args.settings
            elif radiomics_engine == "fast":
                settings_path = fast_settings_path() or default_settings_path() or None
            else:
                # The extractor resolves the archived modality/channel profile
                # when no explicit settings file is supplied.
                settings_path = None
            mark("radiomics", "正在提取影像组学特征（数据量大时耗时较长）", 55)
            extra["radiomics"] = extract_features_from_manifest(
                manifest_path=output_path,
                output_csv=output_dir / "features.csv",
                settings_path=settings_path,
                label=int(args.roi_label) if int(args.roi_label or 0) > 0 else None,
                progress_callback=_stage_progress("radiomics", 55, 85),
                limit=fast_limit,
                engine=radiomics_engine,
            )

        if args.experiment == "clinical_radiomics_dl":
            deep_config_path = Path(args.dl_config) if args.dl_config else None
            if args.train_dl:
                train_config = {"presetId": args.dl_training_preset}
                if args.exploratory_dl_training:
                    train_config.update({"researchUse": "exploratory", "exploratoryOnly": True})
                legacy_overrides = {}
                if args.dl_train_epochs is not None:
                    legacy_overrides["epochs"] = args.dl_train_epochs
                if args.dl_train_lr is not None:
                    legacy_overrides["learningRate"] = args.dl_train_lr
                if args.dl_train_task != "auto":
                    legacy_overrides["taskMode"] = args.dl_train_task
                if args.dl_train_target:
                    legacy_overrides["targetColumn"] = args.dl_train_target
                if args.dl_freeze_backbone:
                    legacy_overrides["freezeBackbone"] = True
                if legacy_overrides:
                    train_config.update(legacy_overrides)
                    train_config["allowTemplateOverrides"] = True
                extra["deepTraining"] = train_deep_model_from_manifest(
                    manifest_path=output_path,
                    config_path=deep_config_path,
                    output_dir=output_dir,
                    train_config=train_config,
                    limit=args.dl_train_limit or fast_limit,
                )
                deep_config_path = Path(str(extra["deepTraining"]["trainedConfigPath"]))
            extra["deep"] = extract_deep_features_from_manifest(
                manifest_path=output_path,
                config_path=deep_config_path,
                source_path=args.deep_source or None,
                output_csv=output_dir / "deep_features.csv",
                engine=args.dl_engine,
            )
            extra["fusion"] = build_feature_fusion_table(
                manifest_path=output_path,
                output_csv=output_dir / "fusion_table.csv",
                include_sources=["clinic", "rad", "deep"],
            )
        elif args.experiment == "clinical_radiomics":
            extra["fusion"] = build_feature_fusion_table(
                manifest_path=output_path,
                output_csv=output_dir / "fusion_table.csv",
                include_sources=["clinic", "rad"],
            )
        elif args.experiment == "clinical_habitat":
            habitat_counts = [
                item.strip()
                for item in str(args.habitat_range).split(",")
                if item.strip()
            ]
            extra["habitat"] = extract_habitat_features_from_manifest(
                manifest_path=output_path,
                source_path=args.habitat_source or None,
                output_csv=output_dir / "habitat_features.csv",
                habitat_count=args.habitats,
                habitat_counts=habitat_counts,
                compute_backend=args.habitat_compute_backend,
                habitat_mode=args.habitat_mode,
                baseline_prefix=args.baseline_prefix,
                followup_prefix=args.followup_prefix,
                registration_evidence=args.habitat_registration_evidence or None,
                label_correspondence_evidence=args.habitat_label_correspondence or None,
                exploratory=bool(args.exploratory_habitat_delta),
            )
            extra["fusion"] = build_feature_fusion_table(
                manifest_path=output_path,
                output_csv=output_dir / "fusion_table.csv",
                include_sources=["clinic", "habitat"],
            )
        elif args.experiment == "clinical_he":
            extra["fusion"] = build_feature_fusion_table(
                manifest_path=output_path,
                output_csv=output_dir / "fusion_table.csv",
                include_sources=["clinic", "he"],
            )
        elif args.experiment == "clinical_report":
            extra["fusion"] = build_feature_fusion_table(
                manifest_path=output_path,
                output_csv=output_dir / "fusion_table.csv",
                include_sources=["clinic", "report"],
            )
        elif args.experiment == "digital_twin":
            extra["fusion"] = build_feature_fusion_table(
                manifest_path=output_path,
                output_csv=output_dir / "fusion_table.csv",
                include_sources=["clinic", "twin"],
            )

        def analysis_progress(completed: object, total: object, detail: object) -> None:
            # Advance run.lock across modeling → validation → report sub-steps so
            # a polling UI keeps moving instead of freezing at 85% during the
            # multi-minute formal-report/publication-package rendering.  The lock
            # message is sanitized elsewhere; only the percentage carries here.
            try:
                ratio = float(max(0, int(completed))) / max(1, int(total))
            except (TypeError, ValueError):
                ratio = 0.0
            percent = int(85 + (96 - 85) * min(1.0, max(0.0, ratio)))
            mark("analysis", str(detail or ""), percent)

        if not args.skip_analysis and args.experiment in {"clinical_radiomics", "clinical_radiomics_dl", "clinical_habitat", "clinical_he", "clinical_report", "digital_twin"}:
            mark("analysis", "特征已就绪，正在建模、验证并生成报告", 85)
            extra["analysis"] = run_downstream_analysis(
                manifest_path=output_path,
                output_dir=output_dir,
                run_advanced=not args.skip_advanced_validation,
                generate_formal_report=not args.skip_formal_report,
                progress_callback=analysis_progress,
            )
    except PipelineInputError as exc:
        return fail(2, "后续接口准备失败：" + str(exc))
    except Exception as exc:  # noqa: BLE001
        error_payload = {
            "schema": "huangsir.radiomics.pipeline_error.v1",
            "stage": "backend",
            "errorType": exc.__class__.__name__,
            "message": str(exc),
        }
        output_dir.mkdir(parents=True, exist_ok=True)
        (output_dir / "pipeline_error.json").write_text(
            json.dumps(error_payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return fail(1, f"Pipeline 发生未预期异常：{exc.__class__.__name__}：{exc}")

    mark("finalizing", "正在汇总结果并建立可复跑断点", 97)
    try:
        extra["checkpoint"] = write_completed_cli_checkpoint(
            output_dir=output_dir,
            task_id=args.task,
            experiment_id=args.experiment,
            inputs=preflight_inputs,
            config=runtime_config,
            preflight_report=preflight_report,
            require_report_provenance=bool(
                not args.skip_analysis and not args.skip_formal_report
            ),
        )
    except PipelineInputError as exc:
        return fail(2, "CLI 结果已生成，但无法建立安全复跑 checkpoint：" + str(exc))

    # Curate a customer-facing 结果报告/ view AFTER the completion checkpoint, so
    # the copied files never perturb the checkpoint's derived-artifact inventory.
    # Best-effort: a curation failure must never turn a successful run into a
    # failure — the machine outputs and checkpoint are already valid.
    report_summary = build_result_report(
        output_dir,
        task_label=args.task,
        experiment_label=args.experiment,
    )
    extra["resultReport"] = report_summary
    # Also archive the method-documenting intermediate files into a tidy, ordered
    # 中间过程文件/ view (copy, non-destructive) for research reproducibility.
    process_summary = build_process_archive(output_dir)
    extra["processArchive"] = process_summary
    if report_summary.get("created"):
        journal.milestone(
            "report",
            "结果报告已生成（图 %s · 表 %s）；中间过程文件 %s 个"
            % (
                report_summary.get("figures", 0),
                report_summary.get("tables", 0),
                process_summary.get("files", 0),
            ),
        )
    else:
        journal.milestone("report", "结果报告未生成（不影响机器产物）")

    print(json.dumps({"ok": True, "manifest": str(output_path), "counts": manifest["counts"], **extra}, ensure_ascii=False, indent=2))
    return 0


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    output_dir = Path(args.output)
    journal = RunJournal(task_id=args.task, experiment_id=args.experiment)
    # Collect library warnings (sklearn/pyradiomics/lifelines …) into the concise
    # troubleshooting log so a broken run's few relevant lines are captured.
    journal.install_capture()
    inputs = {
        "clinic": args.clinic,
        "image": args.images,
        "mask": args.masks,
        "he": args.he,
        "report": args.report,
        "multimodal": args.multimodal,
    }
    guarded = False
    succeeded = False
    try:
        # This check is deliberately lexical and precedes lock creation so a
        # misspelled/non-existent input parent cannot be polluted by Output.
        ensure_output_input_isolation(inputs, output_dir)
        with PipelineRunGuard(output_dir, task_id=args.task, experiment_id=args.experiment) as guard:
            guarded = True
            code = _main_args(args, guard=guard, journal=journal)
            succeeded = code == 0
            return code
    except PipelineBusyError as exc:
        journal.error("Pipeline 输出目录正在被另一个会话使用：" + str(exc))
        print("Pipeline 输出目录正在被另一个会话使用：" + str(exc))
        return 2
    except PipelineInputError as exc:
        journal.error("Pipeline 输入输出隔离失败：" + str(exc))
        print("Pipeline 输入输出隔离失败：" + str(exc))
        return 2
    finally:
        journal.remove_capture()
        # Only write the concise log once the run guard has validated the Output
        # as safe to own; pre-guard isolation/busy failures leave it to stdout so
        # we never write into an unvalidated (possibly input-overlapping) tree.
        if guarded:
            write_troubleshooting_log(output_dir, journal, succeeded)


if __name__ == "__main__":
    raise SystemExit(main())
