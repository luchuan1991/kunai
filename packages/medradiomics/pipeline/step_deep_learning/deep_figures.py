"""Deep-learning route summary figures: the training curve and a 2D projection
of the learned embeddings.

Derived from ``deep_training/training_history.csv`` and the fused ``deep__``
embedding columns — no torch or GPU needed, so they render anywhere the modeling
step runs. Grad-CAM (which needs the weights + input volumes) is intentionally
left to a heavier follow-up.

Research layer: never imports streamlit. Python 3.7 compatible.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional, Sequence

import pandas as pd


DEFAULT_COLORS = ["#355F70", "#6E94A6", "#91A77F", "#C5A24A", "#B96D78"]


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


def plot_training_history(history: pd.DataFrame, output_path: Path, colors: Optional[Sequence[str]] = None) -> bool:
    """Loss and validation metric against epoch (dual axis)."""
    import numpy as np

    colors = list(colors or DEFAULT_COLORS)
    if history is None or history.empty or "epoch" not in history.columns:
        return False
    data = history.copy()
    data["epoch"] = pd.to_numeric(data["epoch"], errors="coerce")
    data = data.dropna(subset=["epoch"]).sort_values("epoch")
    if data.empty:
        return False
    epochs = data["epoch"].values
    loss = pd.to_numeric(data.get("loss"), errors="coerce").values if "loss" in data.columns else None
    metric = pd.to_numeric(data.get("metric"), errors="coerce").values if "metric" in data.columns else None
    metric_name = str(data["metricName"].dropna().iloc[0]) if "metricName" in data.columns and data["metricName"].notna().any() else "metric"

    plt = _plt()
    fig, ax1 = plt.subplots(figsize=(6.8, 4.4), dpi=180)
    single_point = len(epochs) == 1
    style = "o" if single_point else "-o"
    drew = False
    if loss is not None and np.isfinite(loss).any():
        ax1.plot(epochs, loss, style, color=colors[0], linewidth=2.0, label="Loss")
        drew = True
    ax1.set_xlabel("Epoch")
    ax1.set_ylabel("Loss", color=colors[0])
    ax1.tick_params(axis="y", labelcolor=colors[0])
    ax1.grid(color="#EBE7DE", linewidth=0.8)
    if metric is not None and np.isfinite(metric).any():
        ax2 = ax1.twinx()
        ax2.plot(epochs, metric, style, color=colors[4 % len(colors)], linewidth=2.0, label=metric_name)
        ax2.set_ylabel(metric_name, color=colors[4 % len(colors)])
        ax2.tick_params(axis="y", labelcolor=colors[4 % len(colors)])
        drew = True
    if not drew:
        plt.close(fig)
        return False
    title = "深度模型训练曲线 Training history"
    if single_point:
        title += "（单 epoch 冒烟运行）"
    ax1.set_title(title)
    ax1.set_xticks(np.unique(epochs.astype(int)) if np.all(np.isfinite(epochs)) else epochs)
    fig.tight_layout()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_path, bbox_inches="tight")
    plt.close(fig)
    return True


def _project_2d(matrix, random_state: int = 42):
    import numpy as np
    from sklearn.decomposition import PCA

    values = np.asarray(matrix, dtype=float)
    mean = np.nanmean(values, axis=0)
    inds = np.where(~np.isfinite(values))
    if inds[0].size:
        values[inds] = np.take(mean, inds[1])
    std = values.std(axis=0)
    std[std <= 1e-9] = 1.0
    values = (values - values.mean(axis=0)) / std
    n = values.shape[0]
    if n >= 15:
        try:
            from sklearn.manifold import TSNE

            perplexity = max(5.0, min(30.0, (n - 1) / 3.0))
            init = PCA(n_components=2, random_state=random_state).fit_transform(values)
            projected = TSNE(n_components=2, perplexity=perplexity, init=init, random_state=random_state).fit_transform(values)
            return projected, "t-SNE"
        except Exception:  # noqa: BLE001
            pass
    projected = PCA(n_components=2, random_state=random_state).fit_transform(values)
    return projected, "PCA"


def plot_embedding_projection(
    embeddings: pd.DataFrame,
    output_path: Path,
    colors: Optional[Sequence[str]] = None,
    labels: Optional[Sequence[object]] = None,
    label_name: str = "",
) -> bool:
    """2D projection (t-SNE for larger cohorts, otherwise PCA) of the deep
    embeddings, optionally colored by the outcome label."""
    import numpy as np

    colors = list(colors or DEFAULT_COLORS)
    numeric = embeddings.apply(pd.to_numeric, errors="coerce")
    numeric = numeric.loc[:, numeric.notna().any(axis=0)]
    if numeric.shape[0] < 3 or numeric.shape[1] < 2:
        return False
    projected, method = _project_2d(numeric.values)
    plt = _plt()
    fig, ax = plt.subplots(figsize=(6.4, 5.2), dpi=180)
    if labels is not None and len(list(labels)) == len(projected):
        label_series = pd.Series(list(labels)).astype(str).reset_index(drop=True)
        unique = [value for value in pd.unique(label_series) if value not in ("", "nan", "None")]
        if 2 <= len(unique) <= 8:
            for index, value in enumerate(unique):
                mask = (label_series == value).values
                ax.scatter(projected[mask, 0], projected[mask, 1], s=42, color=colors[index % len(colors)], alpha=0.82, edgecolors="white", linewidths=0.4, label=f"{value}")
            ax.legend(frameon=False, title=label_name or None, fontsize=8)
        else:
            ax.scatter(projected[:, 0], projected[:, 1], s=42, color=colors[0], alpha=0.82, edgecolors="white", linewidths=0.4)
    else:
        ax.scatter(projected[:, 0], projected[:, 1], s=42, color=colors[0], alpha=0.82, edgecolors="white", linewidths=0.4)
    ax.set_xlabel(f"{method}-1")
    ax.set_ylabel(f"{method}-2")
    ax.set_title(f"深度嵌入投影 Deep embedding ({method})")
    ax.grid(color="#EBE7DE", linewidth=0.8)
    fig.tight_layout()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_path, bbox_inches="tight")
    plt.close(fig)
    return True


__all__ = ["plot_training_history", "plot_embedding_projection"]
