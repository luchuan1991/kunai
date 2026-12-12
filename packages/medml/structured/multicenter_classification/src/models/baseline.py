"""
Baseline characteristics and statistical summaries for logistic regression analysis.
Pure statistical implementation without external ML dependencies.
"""
import warnings
from typing import List, Optional

import pandas as pd
from scipy import stats


def create_baseline_table(df: pd.DataFrame,
                         group_col: str,
                         continuous_vars: Optional[List[str]] = None,
                         categorical_vars: Optional[List[str]] = None) -> pd.DataFrame:
    """
    Create a baseline characteristic table (Table 1) for comparing groups in logistic regression studies.

    Args:
        df: Dataframe containing the variables
        group_col: Column name for grouping variable
        continuous_vars: List of continuous variable names
        categorical_vars: List of categorical variable names

    Returns:
        DataFrame with baseline characteristics by group
    """
    if continuous_vars is None:
        continuous_vars = []
    if categorical_vars is None:
        categorical_vars = []

    results = []

    # Process continuous variables
    for var in continuous_vars:
        if var not in df.columns:
            continue

        row_data = {'variable': var, 'type': 'continuous'}

        # For each group, calculate summary statistics
        for group_val in sorted(df[group_col].unique()):
            group_data = df[df[group_col] == group_val][var].dropna()

            if len(group_data) == 0:
                row_data.update({f'group_{group_val}_n': 0,
                                f'group_{group_val}_stat': 'None',
                                f'group_{group_val}_missing': 0})
                continue

            # Check for normality
            if len(group_data) >= 3 and len(group_data) <= 5000:
                try:
                    _, p_norm = stats.shapiro(group_data.sample(min(len(group_data), 5000)))
                except:
                    # If sample too small for Shapiro-Wilk, use skewness as proxy
                    p_norm = 0.05  # Default to non-normal
            else:
                p_norm = 0.05  # Default to non-normal for large samples

            if p_norm > 0.05:
                # Normal distribution - use mean (SD)
                mean_val = group_data.mean()
                std_val = group_data.std()
                row_data[f'group_{group_val}_n'] = len(group_data)
                row_data[f'group_{group_val}_stat'] = f'{mean_val:.2f} ({std_val:.2f})'
                row_data[f'group_{group_val}_missing'] = df[df[group_col] == group_val][var].isna().sum()
            else:
                # Non-normal - use median [IQR]
                median_val = group_data.median()
                q25, q75 = group_data.quantile([0.25, 0.75])
                row_data[f'group_{group_val}_n'] = len(group_data)
                row_data[f'group_{group_val}_stat'] = f'{median_val:.2f} [{q25:.2f}-{q75:.2f}]'
                row_data[f'group_{group_val}_missing'] = df[df[group_col] == group_val][var].isna().sum()

        results.append(row_data)

    # Process categorical variables
    for var in categorical_vars:
        if var not in df.columns:
            continue

        # Create crosstab
        ctab = pd.crosstab(df[var], df[group_col])

        for cat_level in ctab.index:
            row_data = {'variable': f'{var}_{cat_level}', 'type': 'categorical'}

            for group_val in ctab.columns:
                n_total = (df[group_col] == group_val).sum()
                n_this_category = ctab.loc[cat_level, group_val] if cat_level in ctab.index and group_val in ctab.columns else 0
                pct = (n_this_category / n_total * 100) if n_total > 0 else 0

                row_data[f'group_{group_val}_n'] = n_this_category
                row_data[f'group_{group_val}_pct'] = f'{pct:.1f}%'

            results.append(row_data)

    return pd.DataFrame(results)


def test_between_group_differences(df: pd.DataFrame,
                                  group_col: str,
                                  continuous_vars: Optional[List[str]] = None,
                                  categorical_vars: Optional[List[str]] = None) -> pd.DataFrame:
    """
    Test for differences between groups for baseline characteristics.

    Args:
        df: Dataframe containing the variables
        group_col: Column name for grouping variable
        continuous_vars: List of continuous variable names
        categorical_vars: List of categorical variable names

    Returns:
        DataFrame with p-values for group comparisons
    """
    if continuous_vars is None:
        continuous_vars = []
    if categorical_vars is None:
        categorical_vars = []

    results = []

    # Test continuous variables
    for var in continuous_vars:
        if var not in df.columns:
            continue

        groups = []
        for group_val in sorted(df[group_col].unique()):
            group_data = df[df[group_col] == group_val][var].dropna()
            groups.append(group_data.values)

        if len(groups) < 2:
            continue

        # Check for normality in each group
        normality_results = []
        for g in groups:
            if len(g) >= 3 and len(g) <= 5000:
                try:
                    _, p_norm = stats.shapiro(g[:5000])  # Limit sample size for Shapiro-Wilk
                    normality_results.append(p_norm > 0.05)
                except:
                    normality_results.append(False)
            else:
                normality_results.append(False)

        # If all groups appear normal, use t-test or ANOVA; otherwise use non-parametric
        if all(normality_results) and len(groups) == 2:
            # Two-sample t-test
            try:
                stat, p_val = stats.ttest_ind(groups[0], groups[1])
                test_type = 't-test'
            except:
                # Use Mann-Whitney U if t-test fails
                stat, p_val = stats.mannwhitneyu(groups[0], groups[1])
                test_type = 'Mann-Whitney U'
        elif all(normality_results) and len(groups) > 2:
            # One-way ANOVA
            try:
                stat, p_val = stats.f_oneway(*groups)
                test_type = 'ANOVA'
            except:
                # Use Kruskal-Wallis if ANOVA fails
                stat, p_val = stats.kruskal(*groups)
                test_type = 'Kruskal-Wallis'
        else:
            # Use non-parametric tests
            if len(groups) == 2:
                stat, p_val = stats.mannwhitneyu(groups[0], groups[1])
                test_type = 'Mann-Whitney U'
            else:
                stat, p_val = stats.kruskal(*groups)
                test_type = 'Kruskal-Wallis'

        results.append({
            'variable': var,
            'test': test_type,
            'statistic': stat,
            'p_value': p_val,
            'significant': p_val < 0.05
        })

    # Test categorical variables
    for var in categorical_vars:
        if var not in df.columns:
            continue

        # Create contingency table
        ctab = pd.crosstab(df[var], df[group_col])

        if ctab.shape[0] >= 2 and ctab.shape[1] >= 2:
            try:
                chi2, p_val, dof, expected = stats.chi2_contingency(ctab)

                # Check if expected frequencies are too low (< 5 in more than 20% of cells)
                expected_low = (expected < 5).sum() / expected.size
                if expected_low > 0.2 or ctab.shape == (2, 2):
                    # Use Fisher's exact test for small expected frequencies or 2x2 tables
                    if ctab.shape == (2, 2):
                        # Fisher's exact for 2x2
                        oddsratio, p_val = stats.fisher_exact(ctab)
                        test_type = "Fisher's Exact"
                    else:
                        # For larger tables with low expected, warn but still use chi-square
                        warnings.warn(f"More than 20% of cells in {var} have expected count < 5. Chi-square may be invalid.")
                        test_type = "Chi-square (caution)"
                else:
                    test_type = "Chi-square"

                results.append({
                    'variable': var,
                    'test': test_type,
                    'statistic': chi2,
                    'p_value': p_val,
                    'significant': p_val < 0.05
                })
            except Exception as e:
                warnings.warn(f"Could not compute chi-square test for {var}: {e}")

    return pd.DataFrame(results)


def summarize_missing_data(df: pd.DataFrame) -> pd.DataFrame:
    """
    Summarize missing data patterns in the dataset.

    Args:
        df: Input dataframe

    Returns:
        DataFrame with missing data summary
    """
    missing_summary = pd.DataFrame({
        'variable': df.columns,
        'total_count': len(df),
        'missing_count': df.isnull().sum(),
        'missing_percent': (df.isnull().sum() / len(df)) * 100,
        'complete_count': df.notnull().sum(),
        'complete_percent': (df.notnull().sum() / len(df)) * 100
    })

    missing_summary = missing_summary.sort_values('missing_percent', ascending=False)
    return missing_summary