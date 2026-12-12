"""Statistics workbench — the SPSS replacement inside the research toolbox.

Reads a student spreadsheet, works out what its columns mean, picks the right
statistical test for each variable, and exports publication-ready three-line
tables.

Designed to be dropped into ``pipeline/step_stats_workbench/`` without editing
any existing pipeline module. The frontend should reach it only through
``application.services``, in line with the project's dependency rules.

Typical use::

    from medradiomics.pipeline.step_stats_workbench import inspect_table, run_stats_workbench

    preview = inspect_table("cohort.xlsx")          # show detections, let user fix
    summary = run_stats_workbench("cohort.xlsx")    # run and export the DOCX
"""

from __future__ import annotations

from .correlation import build_correlation_table, correlation_matrix
from .errors import StatsInputError
from .figures import render_correlation_heatmap, render_forest_plot
from .i18n import LANGUAGES, label
from .quality import build_quality_report
from .regression import COX, LINEAR, LOGISTIC, build_regression_table
from .schema_detect import (
    detect_binary_outcomes,
    detect_id_column,
    detect_schema,
    detect_survival_pairs,
)
from .service import (
    ALL_MODULES,
    MODULE_CORRELATION,
    MODULE_QUALITY,
    MODULE_REGRESSION,
    MODULE_TABLE_ONE,
    WORKBENCH_VERSION,
    inspect_table,
    run_stats_workbench,
)
from .table_io import excel_sheet_names, read_student_table
from .table_one import build_table_one
from .threeline_docx import describe_border_geometry, export_three_line_tables
from .var_types import ANALYSABLE_TYPES, classify_table, type_summary


__version__ = WORKBENCH_VERSION

__all__ = [
    "ALL_MODULES",
    "ANALYSABLE_TYPES",
    "COX",
    "LANGUAGES",
    "LINEAR",
    "LOGISTIC",
    "MODULE_CORRELATION",
    "MODULE_QUALITY",
    "MODULE_REGRESSION",
    "MODULE_TABLE_ONE",
    "WORKBENCH_VERSION",
    "StatsInputError",
    "__version__",
    "build_correlation_table",
    "build_quality_report",
    "build_regression_table",
    "build_table_one",
    "classify_table",
    "correlation_matrix",
    "describe_border_geometry",
    "detect_binary_outcomes",
    "detect_id_column",
    "detect_schema",
    "detect_survival_pairs",
    "excel_sheet_names",
    "export_three_line_tables",
    "inspect_table",
    "label",
    "read_student_table",
    "render_correlation_heatmap",
    "render_forest_plot",
    "run_stats_workbench",
    "type_summary",
]
