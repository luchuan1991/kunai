import numpy as np
import pandas as pd
from zkey_algo.custom.components.delong import delong_roc_test
from zkey_algo.custom.components.metrics import analysis_pred_binary

from .utils import save_table


def binary_metrics(y_true: list, y_score: list) -> dict:
    acc, auc, ci, tpr, tnr, ppv, npv, precision, recall, f1, thres = \
        analysis_pred_binary(y_true, y_score)
    return dict(Acc=acc, AUC=auc, CI_95=f"{ci[0]:.4f}-{ci[1]:.4f}",
                Sensitivity=tpr, Specificity=tnr, PPV=ppv, NPV=npv,
                Precision=precision, Recall=recall, F1=f1, Threshold=thres)


def multiclass_metrics(log_df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for label in log_df["pred_label"].unique():
        scores = [s if l == label else 1 - s
                  for s, l in zip(log_df["pred_score"], log_df["pred_label"])]
        gt = [1 if g == label else 0 for g in log_df["gt"]]
        row = binary_metrics(gt, scores)
        row["Label"] = f"label={label}"
        rows.append(row)
    result = pd.DataFrame(rows)
    save_table(result, "multiclass_metrics.csv")
    return result


def delong_test(y_true, scores_a, scores_b) -> float:
    stat, p = delong_roc_test(np.array(y_true), np.array(scores_a), np.array(scores_b))
    return float(p)
