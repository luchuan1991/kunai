import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sklearn.linear_model import LassoCV, lasso_path
from sklearn.preprocessing import StandardScaler
from sklearn.model_selection import train_test_split
from .config import ICC_THRESHOLD
from .utils import save_figure, save_table


def lasso_select(df: pd.DataFrame, feature_cols: list, label_col: str,
                 cv: int = 10, n_alphas: int = 200,
                 test_size: float = 0.3, random_state: int = 42) -> list[str]:
    X = StandardScaler().fit_transform(df[feature_cols])
    y = df[label_col]
    X_train, _, y_train, _ = train_test_split(X, y, test_size=test_size,
                                               random_state=random_state)
    alphas = np.linspace(0, 0.5, n_alphas)
    lasso = LassoCV(alphas=alphas, cv=cv, random_state=random_state)
    lasso.fit(X_train, y_train)

    coef = pd.Series(lasso.coef_, index=feature_cols)
    selected = coef[coef != 0].index.tolist()

    report = pd.DataFrame({"feature": feature_cols, "coef": lasso.coef_})
    save_table(report, "lasso_coefficients.csv")
    return selected


def plot_lasso_path(df: pd.DataFrame, feature_cols: list, label_col: str,
                    filename: str = "lasso_path.png") -> None:
    X = StandardScaler().fit_transform(df[feature_cols])
    y = df[label_col]
    alphas, coefs, _ = lasso_path(X, y)
    fig, ax = plt.subplots(figsize=(8, 5))
    for coef in coefs:
        ax.plot(-np.log10(alphas), coef)
    ax.set_xlabel("-log10(alpha)")
    ax.set_ylabel("Coefficient")
    ax.set_title("LASSO Path")
    save_figure(fig, filename)
