import os

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats


def continuous_summary(df: pd.DataFrame, cols: list) -> pd.DataFrame:
    """
    Generate summary for continuous variables.

    Parameters:
    - df: DataFrame with clinical data
    - cols: List of column names to summarize

    Returns:
    - DataFrame with descriptive statistics
    """
    results = []
    for col in cols:
        if col not in df.columns:
            print(f"Column '{col}' not found in data")
            continue

        data = df[col].dropna()
        if len(data) == 0:
            print(f"No valid data for '{col}'")
            continue

        mean_val = data.mean()
        std_val = data.std()
        median_val = data.median()
        q25, q75 = data.quantile([0.25, 0.75])
        min_val = data.min()
        max_val = data.max()
        n_missing = df[col].isna().sum()

        # Test normality
        normal = False
        if len(data) >= 3:  # Need at least 3 values for normality tests
            if len(data) <= 5000:
                try:
                    _, p_norm = stats.shapiro(data.sample(min(len(data), 5000)))
                    normal = p_norm > 0.05
                except:
                    # Fallback to Kolmogorov-Smirnov test
                    try:
                        mean_norm = data.mean()
                        std_norm = data.std()
                        if std_norm != 0:
                            normalized_data = (data - mean_norm) / std_norm
                            _, p_norm = stats.kstest(normalized_data, 'norm')
                            normal = p_norm > 0.05
                        else:
                            normal = True  # All values are identical
                    except:
                        normal = False
            else:
                # For large datasets, use Kolmogorov-Smirnov
                try:
                    mean_norm = data.mean()
                    std_norm = data.std()
                    if std_norm != 0:
                        normalized_data = (data - mean_norm) / std_norm
                        _, p_norm = stats.kstest(normalized_data, 'norm')
                        normal = p_norm > 0.05
                    else:
                        normal = True  # All values are identical
                except:
                    normal = False

        if normal:
            summary = f"{mean_val:.2f} ({std_val:.2f})"
            method = "Mean (SD)"
        else:
            summary = f"{median_val:.2f} [{q25:.2f}-{q75:.2f}]"
            method = "Median [IQR]"

        results.append({
            'variable': col,
            'summary': summary,
            'method': method,
            'mean': mean_val,
            'std': std_val,
            'median': median_val,
            'q25': q25,
            'q75': q75,
            'min': min_val,
            'max': max_val,
            'n': len(data),
            'n_missing': n_missing,
            'normal': normal
        })

    return pd.DataFrame(results)


def categorical_summary(df: pd.DataFrame, cols: list) -> pd.DataFrame:
    """
    Generate summary for categorical variables.

    Parameters:
    - df: DataFrame with clinical data
    - cols: List of column names to summarize

    Returns:
    - DataFrame with frequency tables
    """
    results = []
    for col in cols:
        if col not in df.columns:
            print(f"Column '{col}' not found in data")
            continue

        value_counts = df[col].value_counts(dropna=False)
        total_n = len(df)

        for category, count in value_counts.items():
            pct = (count / total_n) * 100
            results.append({
                'variable': col,
                'category': category,
                'n': count,
                'percentage': f"{pct:.1f}%",
                'total_n': total_n
            })

    return pd.DataFrame(results)


def plot_continuous_distributions(df: pd.DataFrame, cols: list, save_path: str = None) -> None:
    """
    Create distribution plots for continuous variables.

    Parameters:
    - df: DataFrame with clinical data
    - cols: List of column names to plot
    - save_path: Path to save the plot (optional)
    """
    # Only process numeric columns
    numeric_cols = [col for col in cols if col in df.columns and pd.api.types.is_numeric_dtype(df[col])]

    if not numeric_cols:
        print("No numeric columns found for distribution plots")
        return

    n_cols = len(numeric_cols)
    if n_cols == 0:
        print("No numeric columns to plot")
        return

    n_rows = (n_cols + 2) // 3  # 3 plots per row
    if n_cols == 1:
        fig, axes = plt.subplots(1, 1, figsize=(8, 6))
        axes = [axes]
    elif n_cols <= 3:
        fig, axes = plt.subplots(1, n_cols, figsize=(6*n_cols, 5))
        if n_cols == 1:
            axes = [axes]
        else:
            axes = [axes] if not hasattr(axes, '__iter__') else axes
    else:
        fig, axes = plt.subplots(n_rows, 3, figsize=(15, 5*n_rows))
        axes = axes.flatten() if n_rows > 1 else [axes] if not hasattr(axes, '__iter__') else axes

    for i, col in enumerate(numeric_cols):
        data = df[col].dropna()
        if len(data) < 1:
            print(f"Not enough data points for plot of '{col}'")
            continue

        axes[i].hist(data, bins=30, density=True, alpha=0.6, color='lightblue', edgecolor='black')
        axes[i].set_title(f'Distribution of {col}')
        axes[i].set_xlabel(col)
        axes[i].set_ylabel('Density')
        axes[i].grid(True, alpha=0.3)

    # Hide unused subplots if any
    for j in range(i+1, len(axes)):
        if j < len(axes):
            axes[j].set_visible(False)

    plt.tight_layout()

    if save_path:
        # Create directory if it doesn't exist
        os.makedirs(os.path.dirname(save_path), exist_ok=True) if os.path.dirname(save_path) else None
        plt.savefig(save_path, dpi=300, bbox_inches='tight')
        print(f"Distribution plots saved to {save_path}")
    else:
        plt.show()


def generate_baseline_table(df: pd.DataFrame, group_col: str = None, continuous_cols: list = None,
                           categorical_cols: list = None, save_path: str = None) -> pd.DataFrame:
    """
    Generate a comprehensive baseline characteristics table (Table 1).

    Parameters:
    - df: DataFrame with clinical data
    - group_col: Column name for grouping variable (optional)
    - continuous_cols: List of continuous variable names (optional)
    - categorical_cols: List of categorical variable names (optional)
    - save_path: Path to save the table as CSV (optional)

    Returns:
    - DataFrame with baseline characteristics
    """
    if continuous_cols is None:
        # Auto-detect numeric columns if not specified
        continuous_cols = df.select_dtypes(include=[np.number]).columns.tolist()

    if categorical_cols is None:
        # Auto-detect categorical columns if not specified
        categorical_cols = df.select_dtypes(include=['object', 'category']).columns.tolist()

    results = []

    if group_col and group_col in df.columns:
        # Stratified by group
        groups = sorted(df[group_col].dropna().unique())

        for col in continuous_cols:
            if col not in df.columns:
                continue
            row = {'variable': col, 'type': 'continuous'}
            for group in groups:
                group_data = df[df[group_col] == group][col].dropna()
                if len(group_data) == 0:
                    row[f'group_{group}_n'] = 0
                    row[f'group_{group}_summary'] = "No data"
                    continue

                mean_val = group_data.mean()
                std_val = group_data.std()
                median_val = group_data.median()
                q25, q75 = group_data.quantile([0.25, 0.75])

                # Determine normality to decide summary format
                normal = False
                if len(group_data) >= 3 and len(group_data) <= 5000:
                    try:
                        _, p_norm = stats.shapiro(group_data.sample(min(len(group_data), 5000)))
                        normal = p_norm > 0.05
                    except:
                        pass

                if normal:
                    summary = f"{mean_val:.2f} ({std_val:.2f})"
                else:
                    summary = f"{median_val:.2f} [{q25:.2f}-{q75:.2f}]"

                row[f'group_{group}_n'] = len(group_data)
                row[f'group_{group}_summary'] = summary

            results.append(row)

        for col in categorical_cols:
            if col not in df.columns:
                continue
            for category in df[col].dropna().unique():
                row = {'variable': f'{col}[{category}]', 'type': 'categorical'}
                for group in groups:
                    group_data = df[df[group_col] == group]
                    count = len(group_data[group_data[col] == category])
                    total_in_group = len(group_data)
                    pct = (count / total_in_group * 100) if total_in_group > 0 else 0
                    row[f'group_{group}_n'] = f'{count} ({pct:.1f}%)'
                results.append(row)
    else:
        # Overall summary
        for col in continuous_cols:
            if col not in df.columns:
                continue
            data = df[col].dropna()
            if len(data) == 0:
                continue

            mean_val = data.mean()
            std_val = data.std()
            median_val = data.median()
            q25, q75 = data.quantile([0.25, 0.75])
            n = len(data)
            n_missing = df[col].isna().sum()

            # Determine normality to decide summary format
            normal = False
            if len(data) >= 3 and len(data) <= 5000:
                try:
                    _, p_norm = stats.shapiro(data.sample(min(len(data), 5000)))
                    normal = p_norm > 0.05
                except:
                    pass

            if normal:
                summary = f"{mean_val:.2f} ({std_val:.2f})"
                method = "Mean (SD)"
            else:
                summary = f"{median_val:.2f} [{q25:.2f}-{q75:.2f}]"
                method = "Median [IQR]"

            results.append({
                'variable': col,
                'type': 'continuous',
                'summary': summary,
                'method': method,
                'n': n,
                'n_missing': n_missing,
                'normal': normal
            })

        for col in categorical_cols:
            if col not in df.columns:
                continue
            value_counts = df[col].value_counts(dropna=False)
            total_n = len(df)

            for category, count in value_counts.items():
                pct = (count / total_n) * 100
                results.append({
                    'variable': f'{col}[{category}]',
                    'type': 'categorical',
                    'category': category,
                    'n': count,
                    'percentage': f"{pct:.1f}%",
                    'total_n': total_n
                })

    result_df = pd.DataFrame(results)

    if save_path:
        result_df.to_csv(save_path, index=False)
        print(f"Baseline table saved to {save_path}")

    return result_df
