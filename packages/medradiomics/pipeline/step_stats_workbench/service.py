"""The stable entry point. The frontend calls this and nothing else.

Mirrors the contract the rest of the pipeline already follows: the caller passes
paths and a config dict, the workbench writes its artifacts into an output
directory and returns a JSON-serialisable summary. Nothing here imports
Streamlit, so the same call works from the UI, the CLI and a test.
"""

from __future__ import annotations

import json
import hashlib
import platform
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

import pandas as pd

from .correlation import build_correlation_table, correlation_matrix
from .errors import StatsInputError
from .figures import render_correlation_heatmap, render_forest_plot
from .i18n import DEFAULT_LANGUAGE
from .quality import build_quality_report
from .regression import build_regression_table
from .schema_detect import detect_schema
from .table_io import coerce_numeric_columns, excel_sheet_names, read_student_table
from .table_one import build_table_one
from .threeline_docx import export_three_line_tables
from .var_types import ANALYSABLE_TYPES, classify_table, type_summary


RESULT_DIRNAME = "spss_workbench_results"

MODULE_TABLE_ONE = "table_one"
MODULE_CORRELATION = "correlation"
MODULE_REGRESSION = "regression"
MODULE_QUALITY = "quality"
ALL_MODULES = (MODULE_QUALITY, MODULE_TABLE_ONE, MODULE_CORRELATION, MODULE_REGRESSION)
MAX_AUTOMATIC_VARIABLES = 200
DEFAULT_UI_VARIABLES = 40
WORKBENCH_VERSION = "0.2.0"


def _write_json(path: Path, payload: Dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, default=str), encoding="utf-8"
    )


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    try:
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
    except OSError:
        return ""
    return digest.hexdigest()


def inspect_table(
    table_path: object,
    sheet: object = None,
    header_row: Optional[int] = None,
) -> Dict[str, object]:
    """Read a table and report what was detected, without running any analysis.

    The UI calls this first so the student can confirm or correct the ID column,
    the survival endpoints and the variable types *before* committing to a run.
    """

    table = coerce_numeric_columns(
        read_student_table(table_path, sheet=sheet, header_row=header_row)
    )
    schema = detect_schema(table)
    profile = classify_table(table, id_column=str(schema["idColumn"]))

    analysable = [
        column
        for column, entry in profile.items()
        if str(entry.get("type", "")) in ANALYSABLE_TYPES
    ]
    endpoint_columns = set()
    for pair in schema.get("survivalPairs") or []:
        endpoint_columns.add(str(pair["timeColumn"]))
        endpoint_columns.add(str(pair["eventColumn"]))
    default_columns = [
        column
        for column in analysable
        if column != schema.get("idColumn") and column not in endpoint_columns
    ][:DEFAULT_UI_VARIABLES]

    preview = table.head(8).copy()
    preview = preview.where(preview.notna(), "")

    return {
        "tablePath": str(table_path),
        "sheet": (table.attrs.get("tableImport") or {}).get("sheet", ""),
        "sheets": excel_sheet_names(Path(str(table_path))),
        "importDiagnostics": table.attrs.get("tableImport") or {},
        "schema": schema,
        "profile": profile,
        "typeSummary": type_summary(profile),
        "columns": [str(column) for column in table.columns],
        "analysableColumns": analysable,
        "defaultAnalysisColumns": default_columns,
        "groupColumns": [
            column
            for column, entry in profile.items()
            if str(entry.get("type", "")) in ("binary", "ordinal", "nominal")
        ],
        "wideTable": len(analysable) > MAX_AUTOMATIC_VARIABLES,
        "automaticVariableLimit": MAX_AUTOMATIC_VARIABLES,
        "preview": preview.astype(str).to_dict(orient="records"),
    }


def _resolve_output_dir(table_path: Path, output_dir: object) -> Path:
    if output_dir:
        resolved = Path(str(output_dir))
    else:
        # Same convention the pipeline uses: results sit beside the source table.
        resolved = table_path.parent / "{0}_{1}".format(table_path.stem, RESULT_DIRNAME)
    try:
        resolved.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise StatsInputError("结果目录无法创建：{0}；{1}".format(resolved, exc)) from exc
    return resolved


def run_stats_workbench(
    table_path: object,
    output_dir: object = None,
    sheet: object = None,
    header_row: Optional[int] = None,
    modules: Optional[List[str]] = None,
    language: str = DEFAULT_LANGUAGE,
    # --- overrides: everything auto-detected can be corrected by the student ---
    id_column: str = "",
    type_overrides: Optional[Dict[str, str]] = None,
    variables: Optional[List[str]] = None,
    # --- Table 1 ---
    group_column: str = "",
    show_smd: bool = False,
    # --- correlation ---
    correlation_target: str = "",
    correlation_top_n: int = 30,
    # --- regression ---
    outcome: str = "",
    time_column: str = "",
    event_column: str = "",
    univariable_p_threshold: float = 0.05,
    multivariable_variables: Optional[List[str]] = None,
    # --- misc ---
    max_categories: int = 10,
    render_figures: bool = True,
    docx_name: str = "statistical_tables.docx",
) -> Dict[str, object]:
    """Run the workbench and write a DOCX of three-line tables.

    Every argument left empty falls back to auto-detection, so the minimal call is
    ``run_stats_workbench(table_path)``.
    """

    started = datetime.now()
    source = Path(str(table_path or "").strip().strip('"')).expanduser()

    table = coerce_numeric_columns(
        read_student_table(source, sheet=sheet, header_row=header_row)
    )
    import_diagnostics = table.attrs.get("tableImport") or {}
    schema = detect_schema(table)

    resolved_id = str(id_column or schema["idColumn"] or "")
    if resolved_id and resolved_id not in table.columns:
        raise StatsInputError("指定的 ID 列不存在：{0}".format(resolved_id))
    profile = classify_table(
        table,
        max_categories=max_categories,
        id_column=resolved_id,
        overrides=type_overrides or {},
    )

    result_dir = _resolve_output_dir(source, output_dir)
    figure_dir = result_dir / "figures"

    requested = list(modules) if modules else list(ALL_MODULES)
    unknown = [name for name in requested if name not in ALL_MODULES]
    if unknown:
        raise StatsInputError("未知的分析模块：{0}".format("、".join(unknown)))

    # --- decide the endpoints ---------------------------------------------------------
    survival_pairs = schema.get("survivalPairs") or []
    resolved_time = str(time_column or "")
    resolved_event = str(event_column or "")
    if not resolved_time and not resolved_event and not outcome and survival_pairs:
        primary = survival_pairs[0]
        resolved_time = str(primary["timeColumn"])
        resolved_event = str(primary["eventColumn"])

    endpoint_columns = set()
    for pair in survival_pairs:
        endpoint_columns.add(str(pair["timeColumn"]))
        endpoint_columns.add(str(pair["eventColumn"]))

    # --- decide the analysis variables -------------------------------------------------
    if variables is not None:
        analysis_variables = [
            name
            for name in variables
            if name in table.columns
            and name != resolved_id
            and name not in endpoint_columns
            and name != outcome
            and name != group_column
        ]
    else:
        analysis_variables = [
            column
            for column, entry in profile.items()
            if str(entry.get("type", "")) in ANALYSABLE_TYPES
            and column != resolved_id
            and column not in endpoint_columns
            and column != outcome
            and column != group_column
        ]
    if not analysis_variables:
        raise StatsInputError("没有可分析的变量，请检查数据表或变量类型设置。")
    if variables is None and len(analysis_variables) > MAX_AUTOMATIC_VARIABLES:
        raise StatsInputError(
            "检测到 {0} 个可分析变量。为避免高维表产生数百万次相关/回归计算，"
            "请先在界面中选择不超过 {1} 个变量，或指定一个相关目标列。".format(
                len(analysis_variables), MAX_AUTOMATIC_VARIABLES
            )
        )
    if len(analysis_variables) > MAX_AUTOMATIC_VARIABLES and any(
        module in requested for module in (MODULE_TABLE_ONE, MODULE_REGRESSION)
    ):
        raise StatsInputError(
            "Table 1 / 回归一次最多处理 {0} 个变量；当前选择 {1} 个。"
            "请按研究问题缩小变量范围。".format(
                MAX_AUTOMATIC_VARIABLES, len(analysis_variables)
            )
        )

    specs = []  # type: List[Dict[str, object]]
    artifacts = {}  # type: Dict[str, object]
    warnings_out = list(import_diagnostics.get("warnings") or [])
    warnings_out.extend(schema.get("warnings") or [])

    # --- quality -----------------------------------------------------------------------
    if MODULE_QUALITY in requested:
        quality_spec = build_quality_report(
            table,
            profile=profile,
            id_column=resolved_id,
            language=language,
            max_categories=max_categories,
        )
        specs.append(quality_spec)
        artifacts["quality"] = {
            "problemVariables": quality_spec["problemVariables"],
            "duplicateIds": quality_spec["duplicateIds"],
            "completeRows": quality_spec["completeRows"],
            "totalRows": quality_spec["totalRows"],
        }

    # --- Table 1 -----------------------------------------------------------------------
    if MODULE_TABLE_ONE in requested:
        try:
            table_one_spec = build_table_one(
                table,
                analysis_variables,
                group_column=group_column,
                profile=profile,
                language=language,
                show_smd=show_smd,
                max_categories=max_categories,
            )
            specs.append(table_one_spec)
            artifacts["tableOne"] = {
                "groupColumn": table_one_spec["groupColumn"],
                "groupLevels": table_one_spec["groupLevels"],
                "sampleSize": table_one_spec["sampleSize"],
                "testsUsed": table_one_spec["testsUsed"],
            }
        except StatsInputError as exc:
            warnings_out.append("Table 1 跳过：{0}".format(exc))

    # --- correlation --------------------------------------------------------------------
    if MODULE_CORRELATION in requested:
        try:
            target = str(correlation_target or "")
            if not target and outcome:
                target = outcome
            if not target and resolved_event:
                target = resolved_event

            correlation_spec = build_correlation_table(
                table,
                analysis_variables,
                target=target,
                profile=profile,
                language=language,
                max_categories=max_categories,
                top_n=correlation_top_n,
            )
            specs.append(correlation_spec)
            artifacts["correlation"] = {
                "target": correlation_spec["target"],
                "pairCount": correlation_spec["pairCount"],
                "reportedCount": correlation_spec["reportedCount"],
            }

            if render_figures:
                reported = [
                    str(record["variable1"])
                    for record in correlation_spec["records"][:20]
                ]
                heatmap_variables = list(dict.fromkeys(reported + ([target] if target else [])))
                if len(heatmap_variables) >= 2:
                    matrix = correlation_matrix(
                        table,
                        heatmap_variables,
                        profile=profile,
                        max_categories=max_categories,
                    )
                    heatmap_path = render_correlation_heatmap(
                        matrix,
                        figure_dir / "correlation_heatmap.png",
                        title=str(correlation_spec["title"]),
                    )
                    artifacts["correlationHeatmap"] = str(heatmap_path)
        except StatsInputError as exc:
            warnings_out.append("相关性分析跳过：{0}".format(exc))

    # --- regression ----------------------------------------------------------------------
    if MODULE_REGRESSION in requested:
        try:
            if not outcome and not (resolved_time and resolved_event):
                raise StatsInputError("没有可用的结局变量或生存列，回归分析跳过。")

            regression_spec = build_regression_table(
                table,
                analysis_variables,
                outcome=outcome,
                time_column=resolved_time if not outcome else "",
                event_column=resolved_event if not outcome else "",
                profile=profile,
                language=language,
                univariable_p_threshold=univariable_p_threshold,
                multivariable_variables=multivariable_variables,
                max_categories=max_categories,
            )
            specs.append(regression_spec)
            artifacts["regression"] = {
                "model": regression_spec["model"],
                "outcome": regression_spec["outcome"],
                "multivariableSelected": regression_spec["multivariableSelected"],
                "multivariableMeta": regression_spec["multivariableMeta"],
            }
            warnings_out.extend(regression_spec.get("warnings") or [])

            if render_figures:
                forest_path = render_forest_plot(
                    regression_spec,
                    figure_dir / "forest_plot.png",
                    title=str(regression_spec["title"]),
                    use_multivariable=bool(regression_spec["multivariableSelected"]),
                )
                if forest_path:
                    artifacts["forestPlot"] = str(forest_path)
        except StatsInputError as exc:
            warnings_out.append("回归分析跳过：{0}".format(exc))

    if not specs:
        raise StatsInputError("没有任何分析模块成功产出结果。")

    # --- export ---------------------------------------------------------------------------
    docx_path = result_dir / str(docx_name)
    export_three_line_tables(
        docx_path,
        specs,
        document_title="统计分析结果" if language == "zh" else "Statistical analysis results",
    )

    summary = {
        "status": "ok",
        "workbenchVersion": WORKBENCH_VERSION,
        "tablePath": str(source),
        "sourceSha256": _sha256_file(source),
        "sheet": import_diagnostics.get("sheet", ""),
        "headerRow": import_diagnostics.get("headerRow"),
        "importDiagnostics": import_diagnostics,
        "outputDir": str(result_dir),
        "docxPath": str(docx_path),
        "language": language,
        "modules": requested,
        "idColumn": resolved_id,
        "idConfidence": schema["idDetection"].get("confidence"),
        "survivalPairs": survival_pairs,
        "typeSummary": type_summary(profile),
        "variableCount": len(analysis_variables),
        "configuration": {
            "variables": list(analysis_variables),
            "typeOverrides": dict(type_overrides or {}),
            "groupColumn": group_column,
            "correlationTarget": correlation_target,
            "outcome": outcome,
            "timeColumn": resolved_time,
            "eventColumn": resolved_event,
            "univariablePThreshold": univariable_p_threshold,
        },
        "software": {
            "python": platform.python_version(),
            "pandas": pd.__version__,
        },
        "rowCount": int(len(table)),
        "artifacts": artifacts,
        "warnings": warnings_out,
        "elapsedSeconds": round((datetime.now() - started).total_seconds(), 2),
        "generatedAt": started.isoformat(timespec="seconds"),
    }

    _write_json(result_dir / "workbench_summary.json", summary)
    _write_json(
        result_dir / "workbench_tables.json",
        {"specs": specs, "profile": profile, "schema": schema},
    )

    return summary


__all__ = [
    "ALL_MODULES",
    "MODULE_CORRELATION",
    "MODULE_QUALITY",
    "MODULE_REGRESSION",
    "MODULE_TABLE_ONE",
    "MAX_AUTOMATIC_VARIABLES",
    "WORKBENCH_VERSION",
    "inspect_table",
    "run_stats_workbench",
]
