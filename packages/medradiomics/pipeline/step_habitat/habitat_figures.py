"""Habitat summary figures derived from ``habitat_features.csv``.

The habitat backend already computes per-sub-region volume/intensity/texture
features (and, for the dual-timepoint mode, delta features). This module turns
that table into the summary figures habitat-imaging papers report — sub-region
composition, a K-selection diagnostic, a delta heatmap and a T0/T1 composition
comparison — without re-reading the voxel maps.

Research layer: never imports streamlit. Python 3.7 compatible (no walrus).
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import pandas as pd

from medradiomics.pipeline.core.queue_match import ID_COLUMN


DEFAULT_HABITAT_COLORS = ["#4F7486", "#C3A453", "#B86F78", "#7FA083", "#8F6F55", "#6D6374"]


def _plt():
    import matplotlib

    matplotlib.use("Agg")
    from matplotlib import font_manager

    for candidate in (Path(r"C:\Windows\Fonts\msyh.ttc"), Path(r"C:\Windows\Fonts\simhei.ttf")):
        if candidate.exists():
            try:
                font_manager.fontManager.addfont(str(candidate))
                matplotlib.rcParams["font.sans-serif"] = [font_manager.FontProperties(fname=str(candidate)).get_name(), "DejaVu Sans"]
                break
            except Exception:  # noqa: BLE001
                continue
    matplotlib.rcParams["axes.unicode_minus"] = False
    import matplotlib.pyplot as plt

    return plt


def parse_habitat_column(column: object) -> Optional[Dict[str, object]]:
    name = str(column)
    if not name.startswith("habitat_"):
        return None
    is_delta = name.startswith("habitat_delta_")
    label_match = re.search(r"_h(\d+)_(.+)$", name)
    if not label_match:
        return None
    k_match = re.search(r"_k(\d+)_h\d", name)
    timepoint = None
    tp_match = re.match(r"habitat_(t0|t1)_", name)
    if tp_match:
        timepoint = tp_match.group(1)
    return {
        "isDelta": is_delta,
        "timepoint": "delta" if is_delta else timepoint,
        "k": int(k_match.group(1)) if k_match else None,
        "habitat": int(label_match.group(1)),
        "feature": label_match.group(2),
    }


def _short(name: object, limit: int = 26) -> str:
    text = str(name)
    text = text.replace("habitat_", "").replace("delta_", "Δ ").replace("_", " ")
    if len(text) <= limit:
        return text
    return text[: limit - 3] + "..."


def _collect_volume_ratio(df: pd.DataFrame) -> Dict[Tuple[Optional[str], Optional[int]], Dict[int, str]]:
    groups: Dict[Tuple[Optional[str], Optional[int]], Dict[int, str]] = {}
    for column in df.columns:
        parsed = parse_habitat_column(column)
        if not parsed or parsed["isDelta"] or parsed["feature"] != "volume_ratio":
            continue
        key = (parsed["timepoint"], parsed["k"])
        groups.setdefault(key, {})[int(parsed["habitat"])] = str(column)
    return groups


def _proportion_frame(df: pd.DataFrame, habitat_columns: Dict[int, str]) -> Tuple[pd.DataFrame, List[int]]:
    habitats = sorted(habitat_columns)
    columns = [habitat_columns[habitat] for habitat in habitats]
    values = df[columns].apply(pd.to_numeric, errors="coerce").fillna(0.0)
    row_sum = values.sum(axis=1)
    row_sum = row_sum.where(row_sum != 0, 1.0)
    proportions = values.div(row_sum, axis=0)
    proportions.columns = habitats
    return proportions, habitats


def plot_habitat_composition(proportions: pd.DataFrame, habitats: Sequence[int], output_path: Path, colors: Sequence[str], title: str, max_patients: int = 40) -> bool:
    import numpy as np

    if proportions.shape[1] < 2 or len(proportions) == 0:
        return False
    data = proportions.head(max_patients)
    n = len(data)
    plt = _plt()
    fig, ax = plt.subplots(figsize=(max(6.0, 0.32 * n + 2.6), 4.8), dpi=180)
    bottom = np.zeros(n)
    x = np.arange(n)
    for index, habitat in enumerate(habitats):
        values = data[habitat].values.astype(float)
        ax.bar(x, values, bottom=bottom, color=colors[index % len(colors)], label=f"Habitat {habitat}", width=0.86, edgecolor="white", linewidth=0.3)
        bottom = bottom + values
    ax.set_ylabel("Volume fraction")
    ax.set_xlabel("Patients")
    ax.set_ylim(0.0, 1.0)
    ax.set_title(title)
    if n <= 32:
        ax.set_xticks(x)
        ax.set_xticklabels([str(item) for item in data.index], rotation=90, fontsize=6)
    else:
        ax.set_xticks([])
    ax.legend(frameon=False, ncol=min(len(habitats), 5), fontsize=8, loc="upper center", bbox_to_anchor=(0.5, -0.12))
    fig.tight_layout()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_path, bbox_inches="tight")
    plt.close(fig)
    return True


def plot_k_diagnostics(per_k_proportions: Dict[int, pd.DataFrame], output_path: Path, colors: Sequence[str], title: str) -> bool:
    import numpy as np

    ks = sorted(per_k_proportions)
    if len(ks) < 2:
        return False
    min_fraction: List[float] = []
    entropy: List[float] = []
    for k in ks:
        proportions = per_k_proportions[k].values.astype(float)
        row_sum = proportions.sum(axis=1, keepdims=True)
        row_sum[row_sum == 0] = 1.0
        p = proportions / row_sum
        min_fraction.append(float(np.mean(p.min(axis=1))))
        safe = np.where(p > 0, p, 1.0)
        normalized_entropy = -np.sum(np.where(p > 0, p * np.log(safe), 0.0), axis=1) / np.log(max(2, k))
        entropy.append(float(np.mean(normalized_entropy)))
    plt = _plt()
    fig, ax1 = plt.subplots(figsize=(6.6, 4.4), dpi=180)
    color_a = colors[0]
    color_b = colors[2 % len(colors)]
    ax1.plot(ks, min_fraction, "-o", color=color_a, linewidth=2.0)
    ax1.set_xlabel("Number of habitats K")
    ax1.set_ylabel("Mean smallest-habitat fraction", color=color_a)
    ax1.tick_params(axis="y", labelcolor=color_a)
    ax1.set_xticks(ks)
    ax1.grid(color="#EBE7DE", linewidth=0.8)
    ax2 = ax1.twinx()
    ax2.plot(ks, entropy, "-s", color=color_b, linewidth=2.0)
    ax2.set_ylabel("Mean normalized partition entropy", color=color_b)
    ax2.tick_params(axis="y", labelcolor=color_b)
    ax1.set_title(title)
    fig.tight_layout()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_path, bbox_inches="tight")
    plt.close(fig)
    return True


def plot_delta_heatmap(df: pd.DataFrame, output_path: Path, colors: Sequence[str], title: str, max_patients: int = 60, max_features: int = 26) -> bool:
    import numpy as np

    delta_columns = [str(column) for column in df.columns if str(column).startswith("habitat_delta_")]
    if not delta_columns:
        return False
    delta_columns = delta_columns[:max_features]
    data = df[delta_columns].apply(pd.to_numeric, errors="coerce").fillna(0.0).head(max_patients)
    array = data.values.astype(float)
    if array.shape[0] == 0:
        return False
    mean = array.mean(axis=0)
    std = array.std(axis=0)
    std[std <= 1e-9] = 1.0
    z = (array - mean) / std
    plt = _plt()
    fig, ax = plt.subplots(figsize=(max(6.0, 0.42 * len(delta_columns) + 2.0), max(4.0, 0.24 * len(data) + 2.0)), dpi=180)
    image = ax.imshow(z, aspect="auto", cmap="RdBu_r", vmin=-2.5, vmax=2.5)
    ax.set_xticks(range(len(delta_columns)))
    ax.set_xticklabels([_short(column) for column in delta_columns], rotation=70, ha="right", fontsize=6.4)
    ax.set_ylabel("Patients")
    ax.set_title(title)
    fig.colorbar(image, ax=ax, fraction=0.025, pad=0.02)
    fig.tight_layout()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_path, bbox_inches="tight")
    plt.close(fig)
    return True


def plot_timepoint_composition(t0_proportions: pd.DataFrame, t1_proportions: pd.DataFrame, habitats: Sequence[int], output_path: Path, colors: Sequence[str], title: str) -> bool:
    import numpy as np

    if t0_proportions.shape[1] < 1 or t1_proportions.shape[1] < 1:
        return False
    t0_mean = t0_proportions.mean(axis=0).values.astype(float)
    t1_mean = t1_proportions.mean(axis=0).values.astype(float)
    x = np.arange(len(habitats))
    width = 0.38
    plt = _plt()
    fig, ax = plt.subplots(figsize=(6.6, 4.2), dpi=180)
    ax.bar(x - width / 2, t0_mean, width, color=colors[0], label="T0")
    ax.bar(x + width / 2, t1_mean, width, color=colors[2 % len(colors)], label="T1")
    ax.set_xticks(x)
    ax.set_xticklabels([f"H{habitat}" for habitat in habitats])
    ax.set_ylabel("Mean volume fraction")
    ax.set_title(title)
    ax.legend(frameon=False)
    ax.grid(axis="y", color="#EBE7DE", linewidth=0.8)
    fig.tight_layout()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_path, bbox_inches="tight")
    plt.close(fig)
    return True


def _primary_key(groups: Dict[Tuple[Optional[str], Optional[int]], Dict[int, str]]) -> Optional[Tuple[Optional[str], Optional[int]]]:
    candidates = [key for key in groups if key[0] in (None, "t0")]
    if not candidates:
        candidates = list(groups)
    if not candidates:
        return None
    return sorted(candidates, key=lambda key: (key[1] or 0))[-1]


def render_habitat_figures(feature_table: pd.DataFrame, figures_dir: Path, colors: Optional[Sequence[str]] = None) -> Dict[str, str]:
    """Produce the applicable habitat summary figures; return their paths keyed by
    the report FIGURE_KEYS names (only keys that were actually drawn)."""
    colors = list(colors or DEFAULT_HABITAT_COLORS)
    df = feature_table.drop(columns=[ID_COLUMN], errors="ignore")
    groups = _collect_volume_ratio(df)
    result: Dict[str, str] = {}
    if not groups:
        return result
    figures_dir = Path(figures_dir)

    primary = _primary_key(groups)
    if primary is not None and len(groups[primary]) >= 2:
        proportions, habitats = _proportion_frame(df, groups[primary])
        composition_path = figures_dir / "habitat_composition.png"
        timepoint_label = f"{primary[0].upper()} " if primary[0] else ""
        k_label = f"K={primary[1]}" if primary[1] else ""
        if plot_habitat_composition(proportions, habitats, composition_path, colors, f"亚区体积构成 Habitat composition {timepoint_label}{k_label}".strip()):
            result["habitatCompositionPath"] = str(composition_path)

    single_timepoint = primary[0] if primary else None
    per_k: Dict[int, pd.DataFrame] = {}
    for (timepoint, k), habitat_columns in groups.items():
        if timepoint == single_timepoint and k is not None and len(habitat_columns) >= 2:
            proportions, _ = _proportion_frame(df, habitat_columns)
            per_k[int(k)] = proportions
    if len(per_k) >= 2:
        k_path = figures_dir / "habitat_k_selection.png"
        if plot_k_diagnostics(per_k, k_path, colors, "生境数 K 选择诊断 Habitat K diagnostics"):
            result["habitatKSelectionPath"] = str(k_path)

    delta_path = figures_dir / "habitat_delta_heatmap.png"
    if plot_delta_heatmap(df, delta_path, colors, "亚区 T0→T1 变化 Habitat delta heatmap"):
        result["habitatDeltaHeatmapPath"] = str(delta_path)

    t0_keys = [key for key in groups if key[0] == "t0"]
    t1_keys = [key for key in groups if key[0] == "t1"]
    if t0_keys and t1_keys:
        t0_key = sorted(t0_keys, key=lambda key: (key[1] or 0))[-1]
        t1_key = sorted(t1_keys, key=lambda key: (key[1] or 0))[-1]
        shared = sorted(set(groups[t0_key]) & set(groups[t1_key]))
        if len(shared) >= 2:
            t0_props, _ = _proportion_frame(df, {habitat: groups[t0_key][habitat] for habitat in shared})
            t1_props, _ = _proportion_frame(df, {habitat: groups[t1_key][habitat] for habitat in shared})
            timepoint_path = figures_dir / "habitat_timepoint_composition.png"
            if plot_timepoint_composition(t0_props, t1_props, shared, timepoint_path, colors, "T0 vs T1 亚区构成 Timepoint composition"):
                result["habitatTimepointCompositionPath"] = str(timepoint_path)

    return result


__all__ = ["render_habitat_figures", "parse_habitat_column"]
