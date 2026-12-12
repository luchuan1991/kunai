"""Publication-aware result visualization services."""

from .presets import (
    FIGURE_PALETTE_OPTIONS,
    FIGURE_STYLE_OPTIONS,
    STYLE_PALETTE_OPTIONS,
    build_style_manifest,
    palette_by_id,
    palettes_for_style,
    style_by_id,
)
from .renderer import apply_figure_style
from .theme import colors_for_output, configure_matplotlib, load_theme

__all__ = [
    "FIGURE_PALETTE_OPTIONS",
    "FIGURE_STYLE_OPTIONS",
    "STYLE_PALETTE_OPTIONS",
    "apply_figure_style",
    "build_style_manifest",
    "colors_for_output",
    "configure_matplotlib",
    "load_theme",
    "palette_by_id",
    "palettes_for_style",
    "style_by_id",
]
