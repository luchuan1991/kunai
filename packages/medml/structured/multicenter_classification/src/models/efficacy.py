"""
Pure statistical implementation of logistic regression functions
without external ML dependencies. Uses statsmodels for logistic regression.
"""
from typing import List

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import statsmodels.api as sm


def univariate(df: pd.DataFrame, outcome: str, features: List[str]) -> pd.DataFrame:
    """
    Perform univariate logistic regression for each feature.
    Returns odds ratios, confidence intervals, and p-values.
    """
    results = []

    for feature in features:
        # Prepare data - drop rows with NaN in either feature or outcome
        mask = df[[feature, outcome]].notna().all(axis=1)
        sub_df = df[mask].copy()

        # Ensure outcome is binary
        if sub_df[outcome].nunique() != 2:
            print(f"Warning: Outcome {outcome} is not binary for feature {feature}")
            continue

        # Handle different types of features
        X = sub_df[[feature]]
        if X.iloc[:, 0].dtype in ['object', 'category']:
            # Convert categorical to dummy variables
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

                # Calculate odds ratio and CI
                or_val = np.exp(coef)
                ci_lower = np.exp(coef - 1.96 * se)
                ci_upper = np.exp(coef + 1.96 * se)

                results.append({
                    'feature': var,
                    'OR': round(or_val, 3),
                    'CI_lower': round(ci_lower, 3),
                    'CI_upper': round(ci_upper, 3),
                    'coef': round(coef, 3),
                    'SE': round(se, 3),
                    'p': round(p_val, 4),
                    'significant': p_val < 0.05
                })
        except Exception as e:
            print(f"Error fitting univariate model for {feature}: {e}")
            continue

    return pd.DataFrame(results)


def multivariate(df: pd.DataFrame, outcome: str, features: List[str]) -> pd.DataFrame:
    """
    Perform multivariate logistic regression with all specified features.
    Returns adjusted odds ratios, confidence intervals, and p-values.
    """
    # Prepare data - drop rows with NaN in any feature or outcome
    all_cols = features + [outcome]
    mask = df[all_cols].notna().all(axis=1)
    sub_df = df[mask].copy()

    # Ensure outcome is binary
    if sub_df[outcome].nunique() != 2:
        raise ValueError(f"Outcome {outcome} must be binary")

    # Prepare feature matrix
    X = sub_df[features].copy()

    # Handle categorical variables by converting to dummy variables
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
        # Extract results for each coefficient (excluding constant)
        for var in model.params.index:
            if var == 'const':
                continue

            coef = model.params[var]
            se = model.bse[var]
            p_val = model.pvalues[var]

            # Calculate odds ratio and CI
            or_val = np.exp(coef)
            ci_lower = np.exp(coef - 1.96 * se)
            ci_upper = np.exp(coef + 1.96 * se)

            results.append({
                'feature': var,
                'OR': round(or_val, 3),
                'CI_lower': round(ci_lower, 3),
                'CI_upper': round(ci_upper, 3),
                'coef': round(coef, 3),
                'SE': round(se, 3),
                'p': round(p_val, 4),
                'significant': p_val < 0.05
            })

        return pd.DataFrame(results)

    except Exception as e:
        print(f"Error fitting multivariate model: {e}")
        return pd.DataFrame()


def forest_plot(result_df: pd.DataFrame, figsize=(10, 6)) -> plt.Figure:
    """
    Create a forest plot from logistic regression results.
    Expects a DataFrame with 'feature', 'OR', 'CI_lower', 'CI_upper' columns.
    """
    if result_df.empty:
        print("No results to plot")
        return None

    fig, ax = plt.subplots(figsize=figsize)

    # Get features and their CIs
    features = result_df['feature'].astype(str)
    or_values = result_df['OR']
    ci_lower = result_df['CI_lower']
    ci_upper = result_df['CI_upper']

    # Plot points and error bars
    y_pos = np.arange(len(features))
    ax.scatter(or_values, y_pos, s=100, alpha=0.7)
    ax.errorbar(or_values, y_pos, xerr=[or_values - ci_lower, ci_upper - or_values],
                fmt='none', ecolor='black', capsize=5)

    # Add vertical line at OR=1 (no effect)
    ax.axvline(x=1, color='red', linestyle='--', alpha=0.5, label='No effect (OR=1)')

    # Formatting
    ax.set_yticks(y_pos)
    ax.set_yticklabels(features)
    ax.set_xlabel('Odds Ratio (95% CI)')
    ax.set_title('Forest Plot - Logistic Regression Results')
    ax.grid(axis='x', alpha=0.3)
    ax.legend()

    plt.tight_layout()
    return fig