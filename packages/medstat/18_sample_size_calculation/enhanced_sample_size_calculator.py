import math
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.stats import norm


def _kunai_data() -> Path:
    """仓库 data 目录：向上找 kunai_paths.py，交给 data_dir()（尊重 KUNAI_DATA_DIR）。"""
    for p in Path(__file__).resolve().parents:
        if (p / "kunai_paths.py").is_file():
            if str(p) not in sys.path:
                sys.path.insert(0, str(p))
            from kunai_paths import data_dir
            return data_dir()
    return Path.cwd() / "data"


def two_proportions(p1: float, p2: float, alpha: float = 0.05, power: float = 0.80, ratio: float = 1.0) -> dict:
    """
    Sample size for comparing two proportions (chi-square test)

    Parameters:
    - p1, p2: Proportions in group 1 and 2
    - alpha: Significance level
    - power: Statistical power (1 - beta)
    - ratio: Ratio of sample sizes (n2/n1)

    Returns:
    - Dictionary containing sample sizes and related metrics
    """
    # Critical values
    z_alpha = norm.ppf(1 - alpha/2)
    z_beta = norm.ppf(power)

    # Mean proportion
    p_bar = (p1 + ratio * p2) / (1 + ratio)

    # Sample size formula
    n1 = ((z_alpha * math.sqrt((1 + 1/ratio) * p_bar * (1 - p_bar)) +
           z_beta * math.sqrt(p1 * (1 - p_bar) + p2 * (1 - p2) / ratio)) ** 2) / (p1 - p2) ** 2

    n1_calc = math.ceil(n1)
    n2_calc = math.ceil(n1 * ratio)

    return {
        'n1': n1_calc,
        'n2': n2_calc,
        'total': n1_calc + n2_calc,
        'p1': p1,
        'p2': p2,
        'alpha': alpha,
        'power': power,
        'ratio': ratio
    }


def two_means(mean1: float, mean2: float, sd: float, alpha: float = 0.05, power: float = 0.80, ratio: float = 1.0) -> dict:
    """
    Sample size for comparing two means (t-test)

    Parameters:
    - mean1, mean2: Means in group 1 and 2
    - sd: Common standard deviation
    - alpha: Significance level
    - power: Statistical power (1 - beta)
    - ratio: Ratio of sample sizes (n2/n1)

    Returns:
    - Dictionary containing sample sizes and related metrics
    """
    # Critical values
    z_alpha = norm.ppf(1 - alpha/2)
    z_beta = norm.ppf(power)

    # Effect size
    delta = abs(mean1 - mean2)

    # Sample size formula
    n1 = ((z_alpha + z_beta) ** 2) * (1 + 1/ratio) * (sd ** 2) / (delta ** 2)

    n1_calc = math.ceil(n1)
    n2_calc = math.ceil(n1 * ratio)

    return {
        'n1': n1_calc,
        'n2': n2_calc,
        'total': n1_calc + n2_calc,
        'mean1': mean1,
        'mean2': mean2,
        'sd': sd,
        'alpha': alpha,
        'power': power,
        'ratio': ratio
    }


def paired_means(delta: float, sd_diff: float, alpha: float = 0.05, power: float = 0.80) -> dict:
    """
    Sample size for paired means (paired t-test)

    Parameters:
    - delta: Expected mean difference
    - sd_diff: Standard deviation of differences
    - alpha: Significance level
    - power: Statistical power

    Returns:
    - Dictionary containing sample size and related metrics
    """
    z_alpha = norm.ppf(1 - alpha/2)
    z_beta = norm.ppf(power)

    n = ((z_alpha + z_beta) * sd_diff / delta) ** 2
    n_calc = math.ceil(n)

    return {
        'n_pairs': n_calc,
        'delta': delta,
        'sd_diff': sd_diff,
        'alpha': alpha,
        'power': power
    }


def one_proportion(p_null: float, p_alt: float, alpha: float = 0.05, power: float = 0.80) -> dict:
    """
    Sample size for single proportion vs null value

    Parameters:
    - p_null: Null hypothesis proportion
    - p_alt: Alternative hypothesis proportion
    - alpha: Significance level
    - power: Statistical power

    Returns:
    - Dictionary containing sample size and related metrics
    """
    z_alpha = norm.ppf(1 - alpha/2)
    z_beta = norm.ppf(power)

    # Variance under null and alternative
    q_null = 1 - p_null
    q_alt = 1 - p_alt

    # Calculate sample size
    numerator = (z_alpha * math.sqrt(p_null * q_null) + z_beta * math.sqrt(p_alt * q_alt)) ** 2
    denominator = (p_alt - p_null) ** 2
    n = numerator / denominator

    n_calc = math.ceil(n)

    return {
        'n': n_calc,
        'p_null': p_null,
        'p_alt': p_alt,
        'alpha': alpha,
        'power': power
    }


def survival_logrank(hr: float, p_event: float, alpha: float = 0.05, power: float = 0.80, ratio: float = 1.0) -> dict:
    """
    Sample size for comparing survival curves (log-rank test)

    Parameters:
    - hr: Hazard ratio
    - p_event: Proportion of patients experiencing event
    - alpha: Significance level
    - power: Statistical power
    - ratio: Ratio of sample sizes (n2/n1)

    Returns:
    - Dictionary containing sample sizes and related metrics
    """
    z_alpha = norm.ppf(1 - alpha/2)
    z_beta = norm.ppf(power)

    # Sample size formula
    lambda_term = (ratio * (hr - 1)**2) / ((ratio * hr + 1)**2)
    n1 = ((z_alpha + z_beta) ** 2) / (lambda_term * p_event)

    n1_calc = math.ceil(n1)
    n2_calc = math.ceil(n1 * ratio)

    return {
        'n1': n1_calc,
        'n2': n2_calc,
        'total': n1_calc + n2_calc,
        'hr': hr,
        'p_event': p_event,
        'alpha': alpha,
        'power': power,
        'ratio': ratio
    }


def calculate_power_proportions(n1: int, n2: int, p1: float, p2: float, alpha: float = 0.05) -> float:
    """
    Calculate achieved power for given sample sizes and proportions
    """
    # Effect size
    delta = abs(p1 - p2)

    # Standard errors
    se1 = math.sqrt(p1 * (1 - p1) / n1)
    se2 = math.sqrt(p2 * (1 - p2) / n2)
    pooled_se = math.sqrt((p1 * (1 - p1) / n1) + (p2 * (1 - p2) / n2))

    # Z-score for effect
    z_stat = delta / pooled_se

    # Critical value
    z_alpha = norm.ppf(1 - alpha/2)

    # Power calculation
    z_beta = z_stat - z_alpha
    power = norm.cdf(z_beta)

    return power


def calculate_power_means(n1: int, n2: int, mean1: float, mean2: float, sd: float, alpha: float = 0.05) -> float:
    """
    Calculate achieved power for given sample sizes and means
    """
    # Effect size
    delta = abs(mean1 - mean2)

    # Pooled standard error
    pooled_se = sd * math.sqrt(1/n1 + 1/n2)

    # Z-score for effect
    z_stat = delta / pooled_se

    # Critical value
    z_alpha = norm.ppf(1 - alpha/2)

    # Power calculation
    z_beta = z_stat - z_alpha
    power = norm.cdf(z_beta)

    return power


def plot_sample_size_sensitivity(calc_func, param_name, param_range, fixed_params, title, xlabel):
    """
    Plot sensitivity of sample size to parameter changes
    """
    sample_sizes = []
    param_values = []

    for val in param_range:
        params = fixed_params.copy()
        params[param_name] = val
        result = calc_func(**params)

        # Extract total sample size depending on the function return
        if 'total' in result:
            n = result['total']
        elif 'n' in result:
            n = result['n']
        elif 'n_pairs' in result:
            n = result['n_pairs']
        else:
            # For two-group designs, sum both groups
            n = result.get('n1', 0) + result.get('n2', 0)

        sample_sizes.append(n)
        param_values.append(val)

    plt.figure(figsize=(10, 6))
    plt.plot(param_values, sample_sizes, marker='o', linewidth=2, markersize=6)
    plt.title(title)
    plt.xlabel(xlabel)
    plt.ylabel('Required Sample Size')
    plt.grid(True, alpha=0.3)
    plt.tight_layout()
    plt.show()


def analyze_clinical_data():
    """
    Analyze clinical data to inform sample size calculations
    """
    # Try to locate the clinical data files
    base_paths = [
        './vscode/zcode/data/',
        '../zcode/data/',
        str(_kunai_data()) + '/',
        './data/',
    ]

    survival_data_path = None
    ai_assist_data_path = None

    for base_path in base_paths:
        try:
            survival_file = Path(base_path) / 'clinical' / 'survival_data.csv'
            ai_assist_file = Path(base_path) / 'clinical' / 'ai_assist.csv'

            if survival_file.exists():
                survival_data_path = str(survival_file)
            if ai_assist_file.exists():
                ai_assist_data_path = str(ai_assist_file)

            if survival_data_path or ai_assist_data_path:
                break
        except:
            continue

    if not survival_data_path:
        print("Warning: Could not find survival data file")
        return None

    # Load the clinical data
    try:
        df = pd.read_csv(survival_data_path)
        print(f"Successfully loaded clinical data from: {survival_data_path}")
        print(f"Dataset shape: {df.shape}")
        print(f"Columns: {list(df.columns)}")
        print("\nBasic statistics:")
        print(df.describe())

        # Analyze relevant columns for sample size calculations
        relevant_cols = ['label', 'TTS', 'Exp_VD', 'Cov_Age', 'Cov_Gen', 'InflammatoryIndex']
        for col in relevant_cols:
            if col in df.columns:
                if df[col].dtype in ['int64', 'float64']:
                    print(f"\n{col} statistics:")
                    print(f"  Mean: {df[col].mean():.2f}")
                    print(f"  Std: {df[col].std():.2f}")
                    print(f"  Min: {df[col].min():.2f}")
                    print(f"  Max: {df[col].max():.2f}")

                    # Identify potential binary variables
                    if len(df[col].unique()) <= 10:
                        print(f"  Unique values: {sorted(df[col].unique())}")
                        print(f"  Value counts:\n{df[col].value_counts()}")
                else:
                    print(f"\n{col} - Value distribution:")
                    print(df[col].value_counts())

        return df
    except Exception as e:
        print(f"Error loading clinical data: {e}")
        return None


def main():
    """
    Main function demonstrating sample size calculations with clinical data
    """
    print("Enhanced Sample Size Calculator for Clinical Studies")
    print("="*60)

    # Analyze clinical data
    clinical_df = analyze_clinical_data()

    if clinical_df is not None:
        print("\nUsing clinical data to inform sample size calculations...")

        # Example: Calculate sample size based on observed proportions in data
        if 'label' in clinical_df.columns:
            prop_outcome = clinical_df['label'].mean()
            print(f"Observed outcome proportion: {prop_outcome:.3f}")

            # Calculate for detecting a meaningful difference
            target_diff = 0.15  # 15% difference
            alt_prop = min(0.95, max(0.05, prop_outcome + target_diff))

            print("\nSample size for comparing proportions:")
            print(f"  Current: {prop_outcome:.3f}, Target: {alt_prop:.3f}")

            result_prop = two_proportions(
                p1=prop_outcome,
                p2=alt_prop,
                alpha=0.05,
                power=0.80
            )

            print(f"  Required sample: {result_prop['n1']} per group ({result_prop['total']} total)")

    print("\n" + "="*60)
    print("Sample Size Calculations Examples:")

    # Example 1: Two-proportion comparison
    print("\n1. Two-proportion comparison:")
    result_prop = two_proportions(p1=0.30, p2=0.45, alpha=0.05, power=0.80)
    print("   Groups: 30% vs 45% response rate")
    print(f"   Need {result_prop['n1']} per group ({result_prop['total']} total)")
    print(f"   Power achieved: {calculate_power_proportions(result_prop['n1'], result_prop['n2'], 0.30, 0.45):.3f}")

    # Example 2: Two-means comparison
    print("\n2. Two-means comparison:")
    result_mean = two_means(mean1=10.0, mean2=12.0, sd=4.0, alpha=0.05, power=0.80)
    print("   Groups: Mean diff 2.0 (SD=4.0)")
    print(f"   Need {result_mean['n1']} per group ({result_mean['total']} total)")
    print(f"   Power achieved: {calculate_power_means(result_mean['n1'], result_mean['n2'], 10.0, 12.0, 4.0):.3f}")

    # Example 3: Survival analysis
    print("\n3. Survival analysis:")
    result_surv = survival_logrank(hr=0.7, p_event=0.6, alpha=0.05, power=0.80)
    print("   HR=0.7, 60% event rate")
    print(f"   Need {result_surv['n1']} per group ({result_surv['total']} total)")

    # Example 4: Single proportion vs target
    print("\n4. Single proportion vs target:")
    result_one = one_proportion(p_null=0.5, p_alt=0.7, alpha=0.05, power=0.80)
    print("   Target: 50% vs 70%")
    print(f"   Need {result_one['n']} total")

    # Example 5: Paired means
    print("\n5. Paired means:")
    result_paired = paired_means(delta=2.0, sd_diff=4.0, alpha=0.05, power=0.80)
    print("   Mean diff 2.0 (diff SD=4.0)")
    print(f"   Need {result_paired['n_pairs']} pairs")

    # Generate sensitivity plots
    print("\nGenerating sensitivity analyses...")

    # Sensitivity to power
    plot_sample_size_sensitivity(
        calc_func=two_proportions,
        param_name='power',
        param_range=np.arange(0.7, 0.95, 0.05),
        fixed_params={'p1': 0.3, 'p2': 0.45, 'alpha': 0.05},
        title='Sample Size vs Power (Two Proportions)',
        xlabel='Power'
    )

    # Sensitivity to effect size
    plot_sample_size_sensitivity(
        calc_func=two_means,
        param_name='mean2',
        param_range=np.arange(11.0, 14.0, 0.5),
        fixed_params={'mean1': 10.0, 'sd': 4.0, 'alpha': 0.05, 'power': 0.8},
        title='Sample Size vs Effect Size (Two Means)',
        xlabel='Mean of Group 2'
    )

    # Sensitivity to significance level
    plot_sample_size_sensitivity(
        calc_func=two_proportions,
        param_name='alpha',
        param_range=np.arange(0.01, 0.11, 0.01),
        fixed_params={'p1': 0.3, 'p2': 0.45, 'power': 0.8},
        title='Sample Size vs Alpha Level (Two Proportions)',
        xlabel='Alpha Level'
    )

    print("\nAnalysis complete!")


if __name__ == "__main__":
    main()
