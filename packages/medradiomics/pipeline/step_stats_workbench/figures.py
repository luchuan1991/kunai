"""Correlation heatmap and forest plot.

These reuse the project's existing journal-style engine (``visualization.theme``)
when the workbench is running inside the product, so a figure produced here obeys
the same journal preset, palette, DPI and export formats as every other figure in
the pipeline. When the workbench runs standalone (before integration, or from the
CLI), it falls back to a plain Matplotlib style rather than failing.
"""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


DEFAULT_COLORS = ["#285A6B", "#4F8C9D", "#89A889", "#D0A34D", "#B85D6B"]
DIVERGING_COLORS = ["#2B6A78", "#7FB0BB", "#F2F2F0", "#E0A46A", "#B85D6B"]

CJK_FONT_CANDIDATES = (
    "Microsoft YaHei",
    "SimHei",
    "SimSun",
    "Source Han Sans SC",
    "Noto Sans CJK SC",
    "WenQuanYi Zen Hei",
    "Arial Unicode MS",
)

_CJK_FONT_CACHE = {}  # type: Dict[str, object]


def available_cjk_font() -> Optional[str]:
    """First installed CJK font, or None.

    Matplotlib renders missing glyphs as tofu boxes and only emits a warning, so a
    Chinese axis label silently becomes a row of squares. Resolving the font up
    front lets the caller fall back to English text instead of shipping a broken
    figure into a manuscript.
    """

    if "resolved" in _CJK_FONT_CACHE:
        return _CJK_FONT_CACHE["resolved"]  # type: ignore[return-value]

    resolved = None
    try:
        from matplotlib import font_manager

        installed = set(str(font.name) for font in font_manager.fontManager.ttflist)
        for candidate in CJK_FONT_CANDIDATES:
            if candidate in installed:
                resolved = candidate
                break
    except Exception:  # noqa: BLE001
        resolved = None

    _CJK_FONT_CACHE["resolved"] = resolved
    return resolved


def _configure_theme(output_dir: Optional[Path]):
    """Adopt the product's journal theme if we are running inside it."""

    try:
        from medradiomics.visualization.theme import configure_matplotlib

        theme = configure_matplotlib(output_dir)
    except Exception:  # noqa: BLE001 - standalone mode
        theme = None
        plt.rcParams.update(
            {
                "font.size": 9,
                "axes.spines.top": False,
                "axes.spines.right": False,
                "figure.facecolor": "#FFFFFF",
                "savefig.facecolor": "#FFFFFF",
                "axes.unicode_minus": False,
            }
        )

    cjk = available_cjk_font()
    if cjk:
        existing = list(plt.rcParams.get("font.sans-serif", []))
        plt.rcParams["font.sans-serif"] = [cjk] + [
            name for name in existing if name != cjk
        ]
        plt.rcParams["axes.unicode_minus"] = False
    return theme


def _safe_text(text: str) -> str:
    """Strip CJK from figure text when no CJK font is installed.

    An English-only title beats a title made of empty boxes.
    """

    if not text:
        return ""
    if available_cjk_font():
        return text
    if any("一" <= character <= "鿿" for character in text):
        ascii_only = "".join(character for character in text if ord(character) < 128)
        return ascii_only.strip() or ""
    return text


def _save(fig, path: Path, dpi: int = 300) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(str(path), dpi=dpi, bbox_inches="tight", facecolor="#FFFFFF", pad_inches=0.08)
    plt.close(fig)
    return path


def render_correlation_heatmap(
    matrix: pd.DataFrame,
    output_path: object,
    title: str = "",
    max_variables: int = 30,
    annotate_threshold: int = 15,
) -> Path:
    """Heatmap of a (possibly mixed-method) correlation matrix."""

    path = Path(str(output_path))
    _configure_theme(path.parent)

    frame = matrix.copy()
    if frame.shape[0] > max_variables:
        # Keep the variables that actually carry signal.
        strength = frame.abs().mean(axis=1).sort_values(ascending=False)
        keep = list(strength.head(max_variables).index)
        frame = frame.loc[keep, keep]

    size = max(4.0, min(14.0, 0.42 * len(frame.columns) + 2.4))
    fig, ax = plt.subplots(figsize=(size, size * 0.86))

    colormap = matplotlib.colors.LinearSegmentedColormap.from_list(
        "workbench_diverging", DIVERGING_COLORS
    )
    image = ax.imshow(frame.values, cmap=colormap, vmin=-1.0, vmax=1.0, aspect="auto")

    ax.set_xticks(np.arange(len(frame.columns)))
    ax.set_yticks(np.arange(len(frame.index)))
    ax.set_xticklabels(
        [_safe_text(str(name))[:22] for name in frame.columns],
        rotation=45,
        ha="right",
        fontsize=8,
    )
    ax.set_yticklabels([_safe_text(str(name))[:22] for name in frame.index], fontsize=8)

    if len(frame.columns) <= annotate_threshold:
        for row in range(frame.shape[0]):
            for column in range(frame.shape[1]):
                value = frame.values[row, column]
                if pd.isna(value):
                    continue
                ax.text(
                    column,
                    row,
                    "{0:.2f}".format(value),
                    ha="center",
                    va="center",
                    fontsize=7,
                    color="#FFFFFF" if abs(value) > 0.6 else "#222222",
                )

    colorbar = fig.colorbar(image, ax=ax, shrink=0.82)
    colorbar.set_label("Correlation coefficient", fontsize=8)
    colorbar.ax.tick_params(labelsize=7)

    if title:
        ax.set_title(_safe_text(title), fontsize=10, pad=10)

    for spine in ax.spines.values():
        spine.set_visible(False)
    ax.tick_params(length=0)

    fig.tight_layout()
    return _save(fig, path)


def render_forest_plot(
    regression_spec: Dict[str, object],
    output_path: object,
    title: str = "",
    use_multivariable: bool = True,
    max_rows: int = 25,
) -> Optional[Path]:
    """Forest plot from a regression result.

    Ratio scales (OR/HR) are drawn on a log axis with the null at 1; a linear beta
    is drawn on a linear axis with the null at 0. Putting an OR on a linear axis is
    a classic way to make a protective effect look smaller than the matching risk
    effect -- halving the risk and doubling it are the same distance from the null
    only on a log scale.
    """

    records = regression_spec.get("records") or []
    model = str(regression_spec.get("model", ""))
    if not records:
        return None

    key = "multivariable" if use_multivariable else "univariable"
    points = []  # type: List[Dict[str, object]]
    for record in records:
        effect = record.get(key) or {}
        if not effect or effect.get("estimate") is None:
            continue
        lower = effect.get("lower")
        upper = effect.get("upper")
        if lower is None or upper is None:
            continue
        name = str(record.get("variable", ""))
        level = record.get("level")
        if level:
            name = "{0} = {1}".format(name, level)
        points.append(
            {
                "label": name,
                "estimate": float(effect["estimate"]),
                "lower": float(lower),
                "upper": float(upper),
                "p": effect.get("p"),
            }
        )

    if not points:
        return None
    points = points[:max_rows]

    path = Path(str(output_path))
    _configure_theme(path.parent)

    is_ratio = model in ("cox", "logistic")
    null_value = 1.0 if is_ratio else 0.0

    height = max(3.0, 0.42 * len(points) + 1.8)
    fig, ax = plt.subplots(figsize=(7.4, height))

    positions = np.arange(len(points))[::-1]
    for position, point in zip(positions, points):
        significant = point["p"] is not None and float(point["p"]) < 0.05
        colour = DEFAULT_COLORS[4] if significant else DEFAULT_COLORS[0]
        ax.plot(
            [point["lower"], point["upper"]],
            [position, position],
            color=colour,
            linewidth=1.4,
            solid_capstyle="round",
        )
        ax.plot(
            [point["estimate"]],
            [position],
            marker="s",
            markersize=6,
            color=colour,
            linestyle="none",
        )

    ax.axvline(null_value, color="#9AA3A8", linewidth=1.0, linestyle="--")

    if is_ratio:
        ax.set_xscale("log")
        ax.set_xlabel("HR (95% CI)" if model == "cox" else "OR (95% CI)", fontsize=9)
    else:
        ax.set_xlabel("Beta (95% CI)", fontsize=9)

    ax.set_yticks(positions)
    ax.set_yticklabels(
        [_safe_text(str(point["label"]))[:34] for point in points], fontsize=8
    )
    ax.tick_params(axis="x", labelsize=8)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_visible(False)
    ax.tick_params(axis="y", length=0)

    if title:
        ax.set_title(_safe_text(title), fontsize=10, pad=10)

    fig.tight_layout()
    return _save(fig, path)


__all__ = [
    "available_cjk_font",
    "render_correlation_heatmap",
    "render_forest_plot",
]
