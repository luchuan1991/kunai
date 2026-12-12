import os

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats


def calculate_skewness_kurtosis(df: pd.DataFrame, cols: list) -> pd.DataFrame:
    """
    Calculate skewness and kurtosis for the given columns.

    Parameters:
    - df: DataFrame with clinical data
    - cols: List of column names to calculate skewness and kurtosis

    Returns:
    - DataFrame with skewness and kurtosis values
    """
    results = []
    for col in cols:
        if col not in df.columns:
            print(f"Column '{col}' not found in data")
            continue

        data = df[col].dropna()
        if len(data) < 3:
            print(f"Not enough data points for '{col}' (minimum 3 required)")
            continue

        # Calculate skewness and kurtosis
        skewness = stats.skew(data)
        kurtosis = stats.kurtosis(data)  # This is excess kurtosis (kurtosis - 3)

        results.append({
            'variable': col,
            'skewness': skewness,
            'kurtosis': kurtosis,
            'interpretation': interpret_distribution_shape(skewness, kurtosis)
        })

    return pd.DataFrame(results)

def interpret_distribution_shape(skewness: float, kurtosis: float) -> str:
    """
    Interpret the shape of the distribution based on skewness and kurtosis.

    Parameters:
    - skewness: Skewness value
    - kurtosis: Kurtosis value (excess kurtosis)

    Returns:
    - String interpretation of the distribution shape
    """
    interpretations = []

    # Skewness interpretation
    if abs(skewness) < 0.5:
        interpretations.append("symmetric")
    elif skewness > 0.5:
        interpretations.append("right-skewed")
    else:
        interpretations.append("left-skewed")

    # Kurtosis interpretation
    if abs(kurtosis) < 0.5:
        interpretations.append("mesokurtic")
    elif kurtosis > 0.5:
        interpretations.append("leptokurtic")
    else:
        interpretations.append("platykurtic")

    return ", ".join(interpretations)

def shapiro_test(df: pd.DataFrame, cols: list) -> pd.DataFrame:
    """
    Perform Shapiro-Wilk normality test.

    Parameters:
    - df: DataFrame with clinical data
    - cols: List of column names to test for normality

    Returns:
    - DataFrame with test results
    """
    results = []
    for col in cols:
        if col not in df.columns:
            print(f"Column '{col}' not found in data")
            continue

        data = df[col].dropna()
        if len(data) < 3:
            print(f"Not enough data points for '{col}' (minimum 3 required)")
            continue
        if len(data) > 5000:
            # Use Kolmogorov-Smirnov for large samples
            try:
                # Normalize data for KS test
                mean_val = data.mean()
                std_val = data.std()
                if std_val != 0:
                    normalized_data = (data - mean_val) / std_val
                    stat, p = stats.kstest(normalized_data, 'norm')
                    test_type = "KS"
                else:
                    print(f"All values identical for '{col}', cannot test normality")
                    continue
            except:
                print(f"KS test failed for '{col}'")
                continue
        else:
            # Use Shapiro-Wilk for smaller samples
            try:
                stat, p = stats.shapiro(data.sample(min(len(data), 5000)))
                test_type = "SW"
            except:
                print(f"Shapiro-Wilk test failed for '{col}', trying Kolmogorov-Smirnov")
                # Fallback to KS test
                try:
                    mean_val = data.mean()
                    std_val = data.std()
                    if std_val != 0:
                        normalized_data = (data - mean_val) / std_val
                        stat, p = stats.kstest(normalized_data, 'norm')
                        test_type = "KS"
                    else:
                        print(f"All values identical for '{col}', cannot test normality")
                        continue
                except:
                    print(f"All tests failed for '{col}'")
                    continue

        results.append({
            'variable': col,
            'test': test_type,
            'statistic': stat,
            'p_value': p,
            'normal': p > 0.05
        })

    return pd.DataFrame(results)

def qq_plot(df: pd.DataFrame, cols: list, save_path: str = None) -> None:
    """
    Create Q-Q plots to visualize normality.

    Parameters:
    - df: DataFrame with clinical data
    - cols: List of column names to create Q-Q plots for
    - save_path: Path to save the plot (optional)
    """
    # Only process numeric columns
    numeric_cols = [col for col in cols if col in df.columns and pd.api.types.is_numeric_dtype(df[col])]

    if not numeric_cols:
        print("No numeric columns found for Q-Q plot")
        return

    n_cols = len(numeric_cols)
    n_rows = (n_cols + 2) // 3  # 3 plots per row
    if n_cols == 1:
        fig, axes = plt.subplots(1, 1, figsize=(6, 6))
        axes = [axes]
    elif n_cols <= 3:
        fig, axes = plt.subplots(1, n_cols, figsize=(5*n_cols, 5))
        if n_cols == 1:
            axes = [axes]
        else:
            axes = [axes] if not hasattr(axes, '__iter__') else axes
    else:
        n_rows = (n_cols + 2) // 3
        fig, axes = plt.subplots(n_rows, 3, figsize=(15, 5*n_rows))
        if n_cols == 1:
            axes = [axes]
        else:
            axes = axes.flatten() if n_rows > 1 else [axes] if not hasattr(axes, '__iter__') else axes

    for i, col in enumerate(numeric_cols):
        data = df[col].dropna()
        if len(data) < 3:
            print(f"Not enough data points for Q-Q plot of '{col}'")
            continue

        stats.probplot(data, dist="norm", plot=axes[i])
        axes[i].set_title(f'Q-Q Plot for {col}')
        axes[i].grid(True)

    # Hide unused subplots if any
    for j in range(i+1, len(axes)):
        if j < len(axes):
            axes[j].set_visible(False)

    plt.tight_layout()

    if save_path:
        # Create directory if it doesn't exist
        os.makedirs(os.path.dirname(save_path), exist_ok=True) if os.path.dirname(save_path) else None
        plt.savefig(save_path, dpi=300, bbox_inches='tight')
        print(f"Q-Q plot saved to {save_path}")
    else:
        plt.show()

def auto_suggest(df: pd.DataFrame, cols: list) -> dict:
    """
    Auto-suggest parametric vs non-parametric methods based on normality.

    Parameters:
    - df: DataFrame with clinical data
    - cols: List of column names to test

    Returns:
    - Dictionary with suggestions for each variable
    """
    normality_results = shapiro_test(df, cols)
    suggestions = {}
    for _, row in normality_results.iterrows():
        if row['normal']:
            suggestions[row['variable']] = "parametric (use t-test, ANOVA)"
        else:
            suggestions[row['variable']] = "non-parametric (use Mann-Whitney, Kruskal-Wallis)"
    return suggestions

def histogram_with_normal_overlay(df: pd.DataFrame, cols: list, save_path: str = None) -> None:
    """
    Create histograms with normal distribution overlay to visualize normality.

    Parameters:
    - df: DataFrame with clinical data
    - cols: List of column names to create histograms for
    - save_path: Path to save the plot (optional)
    """
    # Only process numeric columns
    numeric_cols = [col for col in cols if col in df.columns and pd.api.types.is_numeric_dtype(df[col])]

    if not numeric_cols:
        print("No numeric columns found for histogram")
        return

    n_cols = len(numeric_cols)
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
        n_rows = (n_cols + 2) // 3
        fig, axes = plt.subplots(n_rows, 3, figsize=(15, 5*n_rows))
        if n_cols == 1:
            axes = [axes]
        else:
            axes = axes.flatten() if n_rows > 1 else [axes] if not hasattr(axes, '__iter__') else axes

    for i, col in enumerate(numeric_cols):
        data = df[col].dropna()
        if len(data) < 3:
            print(f"Not enough data points for histogram of '{col}'")
            continue

        axes[i].hist(data, bins=30, density=True, alpha=0.6, color='skyblue', edgecolor='black', label='Data')

        # Overlay normal distribution
        mu, sigma = data.mean(), data.std()
        x = np.linspace(data.min(), data.max(), 100)
        normal_curve = stats.norm.pdf(x, mu, sigma)
        axes[i].plot(x, normal_curve, 'r-', linewidth=2, label=f'Normal(μ={mu:.2f}, σ={sigma:.2f})')

        axes[i].set_title(f'Histogram for {col}')
        axes[i].set_xlabel(col)
        axes[i].set_ylabel('Density')
        axes[i].legend()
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
        print(f"Histogram plot saved to {save_path}")
    else:
        plt.show()
