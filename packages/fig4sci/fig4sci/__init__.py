"""fig4sci —— SCI 级出版配图工具。

上游为 figures4papers（Chen Liu, Yale）的 `scientific-figure-making` skill；
原先并行的 `nature-figure` skill 已收敛入本项目（配色板、面板标号、森林图、
源码预检、PDF 字号审计、数值安全助手），本包是其唯一实现入口。

- 包名 / 命令入口：``fig4sci``
- 可复用 API：样式、面板布局、成图导出、常用图表助手、成图自检
- 29 个上游示例脚本原样随包分发，可通过 ``fig4sci run`` 直接跑出图

典型用法
--------
>>> from fig4sci import apply_publication_style, create_subplots, make_grouped_bar, finalize_figure
>>> apply_publication_style("bars")
>>> fig, axes = create_subplots(1, 2, figsize=(12, 4))
>>> make_grouped_bar(axes[0], ["A", "B", "C"], [[1, 2, 3], [2, 1, 2]], ["X", "Y"])
>>> finalize_figure(fig, "out/demo", formats=["png", "pdf"])
"""

from __future__ import annotations

from .audit_figure import AuditFinding, AuditReport, audit_figure
from .layout import (
    PANEL_ANCHORS,
    panel_anchor,
    panel_card,
    panel_label,
    reset_panel_anchor,
)
from .paths import demos_dir, output_root, package_dir, repo_root
from .pdf_audit import audit_pdf
from .plots import (
    SUPPORTED_FORMATS,
    add_panel_label,
    annotate_bars,
    create_subplots,
    finalize_figure,
    flatten_rgb,
    make_forest_plot,
    make_grouped_bar,
    make_heatmap,
    make_proportion_bar,
    make_rank_bar,
    make_scatter,
    make_sphere_illustration,
    make_trend,
    style_dark_image_ax,
)
from .primitives import (
    bus_arrow,
    ink_annotation,
    legend_box,
    pill_badge,
    stage_ruler,
    symbol_table,
    tensor_block,
    zoom_callout,
)
from .roadmap import (
    NODE_STYLES,
    Band,
    Edge,
    Node,
    Roadmap,
    draw_roadmap,
    imn_roadmap,
    setup_cjk_font,
)
from .rose import (
    ROSE_BRIDGE,
    ROSE_CATEGORICAL,
    ROSE_DONUT3D,
    build_hierarchy,
    make_bridge_rose,
    make_bullseye_rose,
    make_donut_3d,
    make_double_donut_grid,
    make_exploded_pie,
    make_half_donut,
    make_moon_matrix,
    make_parent_child,
    make_pie_3d,
    make_pie_bubbles,
    make_pie_matrix,
    make_rose_chart,
    make_scatter_pie,
    make_stacked_rose,
    make_sub_pie,
    make_sunburst,
    make_waffle,
)
from .safety import interp_monotone, label_y_above
from .scheme import LegendItem, Scheme, imn_board, mix
from .style import (
    DEFAULT_COLORS,
    DEFAULT_COLORS_NMI_PASTEL,
    FIGURE_PRESETS,
    MATH_BASE_MIN_PT,
    PALETTE,
    PALETTE_NATURE_CLINICAL,
    PALETTE_NATURE_GENOMICS,
    PALETTE_NATURE_IMAGING,
    PALETTE_NATURE_MATERIAL,
    PALETTE_NMI_PASTEL,
    PASTEL_FILLS,
    PASTEL_SEMANTIC,
    TYPE_SCALE,
    FigureStyle,
    apply_publication_style,
    is_dark,
    mm_figsize,
    type_size,
)
from .validate import validate_source

__version__ = "1.5.0"

__all__ = [
    "make_stacked_rose",
    "make_sub_pie",
    "make_rose_chart",
    "make_bridge_rose",
    "make_bullseye_rose",
    "make_donut_3d",
    "make_double_donut_grid",
    "make_exploded_pie",
    "make_half_donut",
    "make_parent_child",
    "make_pie_3d",
    "make_pie_matrix",
    "make_pie_bubbles",
    "make_scatter_pie",
    "make_sunburst",
    "make_waffle",
    "build_hierarchy",
    "flatten_rgb",
    "ROSE_CATEGORICAL",
    "ROSE_DONUT3D",
    "ROSE_BRIDGE",
    "DEFAULT_COLORS",
    "DEFAULT_COLORS_NMI_PASTEL",
    "FIGURE_PRESETS",
    "PALETTE",
    "PANEL_ANCHORS",
    "PASTEL_FILLS",
    "PASTEL_SEMANTIC",
    "PALETTE_NATURE_CLINICAL",
    "PALETTE_NATURE_GENOMICS",
    "PALETTE_NATURE_IMAGING",
    "PALETTE_NATURE_MATERIAL",
    "PALETTE_NMI_PASTEL",
    "SUPPORTED_FORMATS",
    "Band",
    "Edge",
    "FigureStyle",
    "LegendItem",
    "AuditFinding",
    "AuditReport",
    "MATH_BASE_MIN_PT",
    "NODE_STYLES",
    "Node",
    "Roadmap",
    "Scheme",
    "TYPE_SCALE",
    "__version__",
    "add_panel_label",
    "annotate_bars",
    "apply_publication_style",
    "audit_figure",
    "audit_pdf",
    "bus_arrow",
    "create_subplots",
    "demos_dir",
    "draw_roadmap",
    "finalize_figure",
    "interp_monotone",
    "imn_board",
    "imn_roadmap",
    "ink_annotation",
    "is_dark",
    "mm_figsize",
    "panel_anchor",
    "pill_badge",
    "panel_card",
    "panel_label",
    "reset_panel_anchor",
    "zoom_callout",
    "type_size",
    "label_y_above",
    "make_forest_plot",
    "legend_box",
    "make_grouped_bar",
    "make_heatmap",
    "make_moon_matrix",
    "make_proportion_bar",
    "make_rank_bar",
    "make_scatter",
    "make_sphere_illustration",
    "make_trend",
    "mix",
    "output_root",
    "package_dir",
    "repo_root",
    "setup_cjk_font",
    "stage_ruler",
    "symbol_table",
    "tensor_block",
    "style_dark_image_ax",
    "validate_source",
]
