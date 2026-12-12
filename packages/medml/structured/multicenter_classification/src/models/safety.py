"""
Adverse event (AE) analysis and safety summary table.
Covers incidence rate, grade distribution, and Fisher exact tests.
"""
import pandas as pd
from scipy.stats import fisher_exact

from .config import LABEL_COLUMN
from .utils import fmt_pvalue, save_table


def ae_summary(df: pd.DataFrame, ae_cols: list,
               group_col: str = LABEL_COLUMN) -> pd.DataFrame:
    groups = sorted(df[group_col].unique())
    rows = []
    for ae in ae_cols:
        row = {"AE": ae}
        group_counts = []
        for g in groups:
            sub = df[df[group_col] == g]
            n = sub[ae].sum()
            total = len(sub)
            pct = 100 * n / total if total > 0 else 0
            row[f"{g}_n"] = int(n)
            row[f"{g}_pct"] = round(pct, 1)
            group_counts.append([n, total - n])

        if len(groups) == 2:
            _, p = fisher_exact(group_counts)
            row["p"] = fmt_pvalue(p)
        rows.append(row)

    result = pd.DataFrame(rows)
    save_table(result, "ae_summary.csv")
    return result


def ae_grade_distribution(df: pd.DataFrame, ae_col: str,
                           grade_col: str, group_col: str = LABEL_COLUMN) -> pd.DataFrame:
    pivot = df.groupby([group_col, grade_col])[ae_col].sum().unstack(fill_value=0)
    save_table(pivot.reset_index(), f"ae_grade_{ae_col}.csv")
    return pivot
