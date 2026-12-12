import matplotlib.pyplot as plt
from zkey_algo.custom.components.comp1 import (
    draw_calibration,
    draw_matrix,
    draw_roc,
    plot_cv_roc_from_files,
    plot_DCA,
)

from .config import OUTPUT_FIGURES
from .utils import save_figure


def plot_roc(y_true, y_score, title: str = "ROC Curve",
             filename: str = "roc.png") -> None:
    fig, ax = plt.subplots(figsize=(6, 6))
    draw_roc(y_true, y_score, ax=ax, title=title)
    save_figure(fig, filename)


def plot_calibration(y_true, y_prob, filename: str = "calibration.png") -> None:
    fig, ax = plt.subplots(figsize=(6, 6))
    draw_calibration(y_true, y_prob, ax=ax)
    save_figure(fig, filename)


def plot_decision_curve(y_true, y_prob, filename: str = "dca.png") -> None:
    fig, ax = plt.subplots(figsize=(8, 5))
    plot_DCA(y_true, y_prob, ax=ax)
    save_figure(fig, filename)


def plot_confusion_matrix(y_true, y_pred, filename: str = "confusion_matrix.png") -> None:
    fig, ax = plt.subplots(figsize=(5, 5))
    draw_matrix(y_true, y_pred, ax=ax)
    save_figure(fig, filename)


def plot_cv_roc(label_file: str, fold_dir: str, prefix: str,
                title: str = "CV ROC", filename: str = "cv_roc.png") -> None:
    fig = plot_cv_roc_from_files(label_file, fold_dir, prefix=prefix,
                                 title=title, save_dir=str(OUTPUT_FIGURES))
