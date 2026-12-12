"""
Utility functions for EHR disease prediction.
"""

from __future__ import annotations

import logging

import numpy as np

logger = logging.getLogger(__name__)


def get_logger(
    name: str,
    level: str = "INFO",
    log_file: str | None = None,
) -> logging.Logger:
    """Configure and return a named logger."""
    fmt = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
    handlers: list[logging.Handler] = [logging.StreamHandler()]

    if log_file:
        fh = logging.FileHandler(log_file, encoding="utf-8")
        fh.setFormatter(logging.Formatter(fmt))
        handlers.append(fh)

    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format=fmt,
        handlers=handlers,
    )
    return logging.getLogger(name)


def compute_auroc(labels: np.ndarray, probs: np.ndarray) -> float:
    """
    Compute Area Under the ROC Curve (AUROC).

    Args:
        labels: Binary ground-truth array of shape [N]
        probs: Predicted probability array of shape [N]

    Returns:
        AUROC score as float in [0, 1]
    """
    from sklearn.metrics import roc_auc_score  # type: ignore

    try:
        score = roc_auc_score(labels, probs)
        return float(score)
    except ValueError as exc:
        logger.warning("AUROC computation failed: %s. Returning 0.5.", exc)
        return 0.5


def compute_auprc(labels: np.ndarray, probs: np.ndarray) -> float:
    """
    Compute Area Under the Precision-Recall Curve (AUPRC).

    Args:
        labels: Binary ground-truth array of shape [N]
        probs: Predicted probability array of shape [N]

    Returns:
        AUPRC score as float in [0, 1]
    """
    from sklearn.metrics import average_precision_score  # type: ignore

    try:
        score = average_precision_score(labels, probs)
        return float(score)
    except ValueError as exc:
        logger.warning("AUPRC computation failed: %s. Returning 0.0.", exc)
        return 0.0


def calibration_curve_data(
    labels: np.ndarray,
    probs: np.ndarray,
    n_bins: int = 10,
) -> dict:
    """
    Compute calibration curve data for reliability diagram.

    Args:
        labels: Binary ground-truth array of shape [N]
        probs: Predicted probability array of shape [N]
        n_bins: Number of equal-width bins

    Returns:
        dict with keys:
            bin_centers: list[float]        midpoint of each bin
            fraction_of_positives: list[float]  empirical positive rate per bin
            mean_predicted_value: list[float]   mean predicted prob per bin
            bin_counts: list[int]           number of samples in each bin
            ece: float                      Expected Calibration Error
    """
    from sklearn.calibration import calibration_curve  # type: ignore

    fraction_pos, mean_pred = calibration_curve(
        labels, probs, n_bins=n_bins, strategy="uniform"
    )

    # Compute bin edges and centers
    bin_edges = np.linspace(0.0, 1.0, n_bins + 1)
    bin_centers = [(bin_edges[i] + bin_edges[i + 1]) / 2 for i in range(n_bins)]

    # Compute bin counts
    bin_indices = np.digitize(probs, bin_edges[1:-1])
    bin_counts = [int((bin_indices == i).sum()) for i in range(n_bins)]

    # Expected Calibration Error
    n = len(labels)
    ece = float(
        sum(
            abs(fpos - mpred) * cnt / n
            for fpos, mpred, cnt in zip(fraction_pos, mean_pred, bin_counts[:len(fraction_pos)])
        )
    )

    return {
        "bin_centers": bin_centers[: len(fraction_pos)],
        "fraction_of_positives": fraction_pos.tolist(),
        "mean_predicted_value": mean_pred.tolist(),
        "bin_counts": bin_counts[: len(fraction_pos)],
        "ece": ece,
    }
