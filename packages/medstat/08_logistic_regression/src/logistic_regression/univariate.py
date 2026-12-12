import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats

from .config import Config


def fit(df: pd.DataFrame, outcome: str, features: list) -> pd.DataFrame:
    """
    Perform univariate logistic regression for each feature.

    Parameters:
    - df: DataFrame with clinical data
    - outcome: Name of outcome variable
    - features: List of feature variable names

    Returns:
    - DataFrame with OR, CI, p-values
    """
    results = []

    for feature in features:
        # Clean data for this feature
        mask = df[[feature, outcome]].notna().all(axis=1)
        sub_df = df[mask].copy()

        # Skip if outcome is not binary
        if sub_df[outcome].nunique() != 2:
            print(f"Skipping {feature}: outcome is not binary")
            continue

        # Handle the feature
        X = sub_df[[feature]]
        if X.dtypes.iloc[0] in ['object', 'category']:
            X = pd.get_dummies(X.iloc[:, 0], prefix=feature, drop_first=True)

        y = sub_df[outcome]

        # Add intercept
        X = sm.add_constant(X)

        try:
            # Fit logistic regression
            model = sm.Logit(y, X).fit(disp=0)

            # Extract results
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
        except Exception as e:
            print(f"Error fitting univariate model for {feature}: {e}")
            continue

    return pd.DataFrame(results)
