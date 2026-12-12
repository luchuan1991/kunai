"""
Pure statistical implementation of ROC curve and related metrics
without external ML dependencies. Uses sklearn.metrics equivalents with scipy.
"""
from typing import Optional, Tuple

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.integrate import simpson


def calculate_roc_curve(y_true: np.ndarray, y_scores: np.ndarray) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """
    Calculate ROC curve coordinates (TPR vs FPR) from true labels and predicted scores.
    """
    # Convert inputs to numpy arrays
    y_true = np.array(y_true)
    y_scores = np.array(y_scores)

    # Validate inputs
    if len(y_true) != len(y_scores):
        raise ValueError("y_true and y_scores must have the same length")

    if len(np.unique(y_true)) != 2:
        raise ValueError("y_true must contain exactly two classes")

    # Sort scores and corresponding truth values
    desc_score_indices = np.argsort(y_scores)[::-1]
    y_scores_sorted = y_scores[desc_score_indices]
    y_true_sorted = y_true[desc_score_indices]

    # Compute the true positive and false positive rates
    distinct_value_indices = np.where(np.diff(y_scores_sorted))[0]
    threshold_idxs = np.r_[distinct_value_indices, y_true_sorted.size - 1]

    tps = np.cumsum(y_true_sorted)[threshold_idxs]
    fps = 1 + threshold_idxs - tps

    # Add origin point (0,0)
    tps = np.r_[0, tps]
    fps = np.r_[0, fps]

    # Calculate TPR and FPR
    tpr = tps.astype(float) / tps[-1]  # Sensitivity
    fpr = fps.astype(float) / fps[-1]  # Fall-out

    return fpr, tpr, y_scores_sorted[threshold_idxs]


def calculate_auc(fpr: np.ndarray, tpr: np.ndarray) -> float:
    """
    Calculate Area Under the Curve (AUC) using the trapezoidal rule.
    """
    # Use scipy's simpson integration for accuracy
    auc = simpson(tpr, fpr)

    # Alternative using trapezoidal rule:
    # auc = np.trapz(tpr, fpr)

    # Make sure AUC is positive (flip if fpr is decreasing)
    if fpr[-1] < fpr[0]:
        auc = -auc

    return abs(auc)


def plot_roc(y_true: np.ndarray, y_score: np.ndarray,
             title: str = "ROC Curve",
             label: Optional[str] = None,
             ax: Optional[plt.Axes] = None) -> Tuple[plt.Figure, float]:
    """
    Plot ROC curve and return figure and AUC value.
    """
    if ax is None:
        fig, ax = plt.subplots(figsize=(6, 6))
        own_fig = True
    else:
        fig = ax.figure
        own_fig = False

    # Calculate ROC curve
    fpr, tpr, _ = calculate_roc_curve(y_true, y_score)
    auc = calculate_auc(fpr, tpr)

    # Plot ROC curve
    label = f"{label} (AUC = {auc:.3f})" if label else f"AUC = {auc:.3f}"
    ax.plot(fpr, tpr, linewidth=2, label=label)

    # Plot diagonal line (random classifier)
    ax.plot([0, 1], [0, 1], linestyle='--', color='gray', alpha=0.5, label='Random Classifier')

    # Labels and formatting
    ax.set_xlabel('False Positive Rate (1 - Specificity)')
    ax.set_ylabel('True Positive Rate (Sensitivity)')
    ax.set_title(title)
    ax.legend(loc='lower right')
    ax.grid(True, alpha=0.3)

    if own_fig:
        plt.tight_layout()

    return fig, auc


def plot_multiple_roc(y_true: np.ndarray,
                      models_scores: dict,
                      title: str = "ROC Curves Comparison",
                      figsize: Tuple[int, int] = (8, 6)) -> Tuple[plt.Figure, dict]:
    """
    Plot multiple ROC curves on the same graph.

    Args:
        y_true: Ground truth binary labels
        models_scores: Dictionary with model names as keys and prediction scores as values
        title: Plot title
        figsize: Figure size

    Returns:
        Tuple of (figure, dictionary of AUC values for each model)
    """
    fig, ax = plt.subplots(figsize=figsize)

    auc_results = {}

    for model_name, scores in models_scores.items():
        _, auc = plot_roc(y_true, scores, ax=ax, label=model_name)
        auc_results[model_name] = auc

    ax.set_xlabel('False Positive Rate')
    ax.set_ylabel('True Positive Rate')
    ax.set_title(title)
    ax.legend()
    ax.grid(True, alpha=0.3)

    plt.tight_layout()
    return fig, auc_results


def calculate_confusion_matrix(y_true: np.ndarray, y_pred: np.ndarray,
                              threshold: float = 0.5) -> pd.DataFrame:
    """
    Calculate confusion matrix from true labels and predictions.
    """
    # Apply threshold if y_pred contains probabilities
    if y_pred.dtype in [float, np.float64, np.float32] and set(np.unique(y_pred)) != {0, 1}:
        y_pred_binary = (y_pred >= threshold).astype(int)
    else:
        y_pred_binary = y_pred.astype(int)

    y_true = y_true.astype(int)

    # Calculate confusion matrix values
    tp = ((y_true == 1) & (y_pred_binary == 1)).sum()
    tn = ((y_true == 0) & (y_pred_binary == 0)).sum()
    fp = ((y_true == 0) & (y_pred_binary == 1)).sum()
    fn = ((y_true == 1) & (y_pred_binary == 0)).sum()

    cm_df = pd.DataFrame({
        'Predicted Negative': [tn, fn],
        'Predicted Positive': [fp, tp]
    }, index=['Actual Negative', 'Actual Positive'])

    return cm_df


def calculate_metrics(y_true: np.ndarray, y_pred: np.ndarray,
                     threshold: float = 0.5) -> dict:
    """
    Calculate common classification metrics.
    """
    cm = calculate_confusion_matrix(y_true, y_pred, threshold)

    tn, fp, fn, tp = cm.iloc[0, 0], cm.iloc[0, 1], cm.iloc[1, 0], cm.iloc[1, 1]

    metrics = {
        'accuracy': (tp + tn) / (tp + tn + fp + fn) if (tp + tn + fp + fn) > 0 else 0,
        'sensitivity': tp / (tp + fn) if (tp + fn) > 0 else 0,  # Recall
        'specificity': tn / (tn + fp) if (tn + fp) > 0 else 0,
        'ppv': tp / (tp + fp) if (tp + fp) > 0 else 0,  # Precision
        'npv': tn / (tn + fn) if (tn + fn) > 0 else 0,
        'f1_score': 2 * tp / (2 * tp + fp + fn) if (2 * tp + fp + fn) > 0 else 0,
    }

    return metrics


def plot_calibration(y_true: np.ndarray, y_prob: np.ndarray,
                     n_bins: int = 10, title: str = "Calibration Plot") -> plt.Figure:
    """
    Create a calibration plot comparing predicted probabilities to observed frequencies.
    """
    fig, ax = plt.subplots(figsize=(6, 6))

    # Sort by predicted probability
    sorted_idx = np.argsort(y_prob)
    y_true_sorted = y_true[sorted_idx]
    y_prob_sorted = y_prob[sorted_idx]

    # Divide into bins
    bin_size = len(y_prob_sorted) // n_bins
    observed_freq = []
    predicted_prob_mean = []

    for i in range(n_bins):
        start_idx = i * bin_size
        if i == n_bins - 1:  # Last bin gets remaining elements
            end_idx = len(y_prob_sorted)
        else:
            end_idx = (i + 1) * bin_size

        bin_actual = y_true_sorted[start_idx:end_idx]
        bin_predicted = y_prob_sorted[start_idx:end_idx]

        observed_freq.append(bin_actual.mean())
        predicted_prob_mean.append(bin_predicted.mean())

    # Plot calibration curve
    ax.plot(predicted_prob_mean, observed_freq, marker='o', linewidth=2, label='Model Calibration')

    # Plot perfect calibration line
    ax.plot([0, 1], [0, 1], linestyle='--', color='gray', label='Perfect Calibration')

    ax.set_xlabel('Mean Predicted Probability')
    ax.set_ylabel('Fraction of Positives')
    ax.set_title(title)
    ax.legend()
    ax.grid(True, alpha=0.3)

    plt.tight_layout()
    return fig


def calculate_brier_score(y_true: np.ndarray, y_prob: np.ndarray) -> float:
    """
    Calculate Brier score for probabilistic predictions.
    """
    return np.mean((y_true - y_prob) ** 2)