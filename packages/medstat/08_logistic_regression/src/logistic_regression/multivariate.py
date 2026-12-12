import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats

from .config import Config


def fit(df: pd.DataFrame, outcome: str, features: list) -> pd.DataFrame:
    """
    Perform multivariate logistic regression with all specified features.

    Parameters:
    - df: DataFrame with clinical data
    - outcome: Name of outcome variable
    - features: List of feature variable names

    Returns:
    - DataFrame with adjusted OR, CI, p-values
    """
    # Prepare data
    all_cols = features + [outcome]
    mask = df[all_cols].notna().all(axis=1)
    sub_df = df[mask].copy()

    # Check outcome is binary
    if sub_df[outcome].nunique() != 2:
        raise ValueError(f"Outcome {outcome} must be binary")

    # Prepare feature matrix
    X = sub_df[features].copy()

    # Handle categorical variables
    categorical_cols = X.select_dtypes(include=['object', 'category']).columns
    for col in categorical_cols:
        dummies = pd.get_dummies(X[col], prefix=col, drop_first=True)
        X = pd.concat([X.drop(col, axis=1), dummies], axis=1)

    y = sub_df[outcome]

    # Add intercept
    X = sm.add_constant(X)

    try:
        # Fit logistic regression
        model = sm.Logit(y, X).fit(disp=0)

        results = []
        for var in model.params.index:
            if var == 'const':
                continue

            coef = model.params[var]
            se = model.bse[var]
            p_val = model.pvalues[var]

            # Calculate OR and CI (using proper confidence level)
            z_score = stats.norm.ppf((1 + Config.CONFIDENCE_LEVEL) / 2)  # 1.96 for 95%
            or_val = np.exp(coef)
            ci_lower = np.exp(coef - z_score * se)
            ci_upper = np.exp(coef + z_score * se)

            results.append({
                'feature': var,
                'OR': round(or_val, Config.DECIMAL_PLACES),
                'CI_lower': round(ci_lower, Config.DECIMAL_PLACES),
                'CI_upper': round(ci_upper, Config.DECIMAL_PLACES),
                'p': round(p_val, Config.DECIMAL_PLACES + 1),
                'significant': p_val < Config.SIGNIFICANCE_THRESHOLD
            })

        return pd.DataFrame(results)

    except Exception as e:
        print(f"Error fitting multivariate model: {e}")
        return pd.DataFrame()
