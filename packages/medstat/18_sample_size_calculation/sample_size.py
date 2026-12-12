#!/usr/bin/env python3
"""
Sample Size Calculator for Common Clinical Study Designs
Calculates required sample sizes for different statistical tests
"""

import math

from scipy.stats import norm


def two_proportions(p1: float, p2: float, alpha: float = 0.05, power: float = 0.80, ratio: float = 1.0) -> int:
    """
    Sample size for comparing two proportions (chi-square test)
    
    Parameters:
    - p1, p2: Proportions in group 1 and 2
    - alpha: Significance level
    - power: Statistical power (1 - beta)
    - ratio: Ratio of sample sizes (n2/n1)
    
    Returns:
    - Required sample size per group
    """
    # Critical values
    z_alpha = norm.ppf(1 - alpha/2)
    z_beta = norm.ppf(power)

    # Mean proportion
    p_bar = (p1 + ratio * p2) / (1 + ratio)

    # Sample size formula
    n1 = ((z_alpha * math.sqrt((1 + 1/ratio) * p_bar * (1 - p_bar)) +
           z_beta * math.sqrt(p1 * (1 - p1) + p2 * (1 - p2) / ratio)) ** 2) / (p1 - p2) ** 2

    return math.ceil(n1)


def two_means(mean1: float, mean2: float, sd: float, alpha: float = 0.05, power: float = 0.80, ratio: float = 1.0) -> int:
    """
    Sample size for comparing two means (t-test)
    
    Parameters:
    - mean1, mean2: Means in group 1 and 2
    - sd: Common standard deviation
    - alpha: Significance level
    - power: Statistical power (1 - beta)
    - ratio: Ratio of sample sizes (n2/n1)
    
    Returns:
    - Required sample size per group
    """
    # Critical values
    z_alpha = norm.ppf(1 - alpha/2)
    z_beta = norm.ppf(power)

    # Effect size
    delta = abs(mean1 - mean2)

    # Sample size formula
    n1 = ((z_alpha + z_beta) ** 2) * (1 + 1/ratio) * (sd ** 2) / (delta ** 2)

    return math.ceil(n1)


def paired_means(delta: float, sd_diff: float, alpha: float = 0.05, power: float = 0.80) -> int:
    """
    Sample size for paired means (paired t-test)
    
    Parameters:
    - delta: Expected mean difference
    - sd_diff: Standard deviation of differences
    - alpha: Significance level
    - power: Statistical power
    
    Returns:
    - Required sample size (number of pairs)
    """
    z_alpha = norm.ppf(1 - alpha/2)
    z_beta = norm.ppf(power)

    n = ((z_alpha + z_beta) * sd_diff / delta) ** 2
    return math.ceil(n)


def one_proportion(p_null: float, p_alt: float, alpha: float = 0.05, power: float = 0.80) -> int:
    """
    Sample size for single proportion vs null value
    
    Parameters:
    - p_null: Null hypothesis proportion
    - p_alt: Alternative hypothesis proportion
    - alpha: Significance level
    - power: Statistical power
    
    Returns:
    - Required sample size
    """
    z_alpha = norm.ppf(1 - alpha/2)
    z_beta = norm.ppf(power)

    # Variance under null and alternative
    q_null = 1 - p_null
    q_alt = 1 - p_alt

    n = ((z_alpha + z_beta) * math.sqrt(p_null * q_null) + z_beta * math.sqrt(p_alt * q_alt)) / (p_alt - p_null) ** 2
    return math.ceil(n)


def survival_logrank(hr: float, p_event: float, alpha: float = 0.05, power: float = 0.80, ratio: float = 1.0) -> int:
    """
    Sample size for comparing survival curves (log-rank test)
    
    Parameters:
    - hr: Hazard ratio
    - p_event: Proportion of patients experiencing event
    - alpha: Significance level
    - power: Statistical power
    - ratio: Ratio of sample sizes (n2/n1)
    
    Returns:
    - Required sample size per group
    """
    z_alpha = norm.ppf(1 - alpha/2)
    z_beta = norm.ppf(power)

    # Sample size formula
    lambda_term = (ratio * (hr - 1)**2) / ((ratio * hr + 1)**2)
    n1 = ((z_alpha + z_beta) ** 2) / (lambda_term * p_event)

    return math.ceil(n1)


def noninferiority_proportions(p1: float, p2: float, noninferiority_margin: float, alpha: float = 0.05, power: float = 0.80) -> int:
    """
    Sample size for non-inferiority test of proportions
    
    Parameters:
    - p1: Proportion in active control group
    - p2: Proportion in experimental group
    - noninferiority_margin: Delta margin
    - alpha: Significance level
    - power: Statistical power
    
    Returns:
    - Required sample size per group
    """
    z_alpha = norm.ppf(1 - alpha)  # One-sided
    z_beta = norm.ppf(power)

    # Adjust for non-inferiority margin
    p_diff = p2 - p1
    delta = noninferiority_margin

    p_bar = (p1 + p2) / 2
    n = ((z_alpha + z_beta) ** 2 * 2 * p_bar * (1 - p_bar)) / (abs(p_diff + delta)) ** 2

    return math.ceil(n)


if __name__ == "__main__":
    print("Sample Size Calculator for Clinical Studies")
    print("===========================================")

    # Examples
    print("\n1. Two-proportion comparison:")
    n_prop = two_proportions(p1=0.30, p2=0.45, alpha=0.05, power=0.80)
    print(f"   Groups: 30% vs 45% response rate, need {n_prop} per group")

    print("\n2. Two-means comparison:")
    n_mean = two_means(mean1=10.0, mean2=12.0, sd=4.0, alpha=0.05, power=0.80)
    print(f"   Groups: Mean diff 2.0 (SD=4.0), need {n_mean} per group")

    print("\n3. Survival analysis:")
    n_surv = survival_logrank(hr=0.7, p_event=0.6, alpha=0.05, power=0.80)
    print(f"   HR=0.7, 60% event rate, need {n_surv} per group")

    print("\n4. Single proportion vs target:")
    n_one = one_proportion(p_null=0.5, p_alt=0.7, alpha=0.05, power=0.80)
    print(f"   Target: 50% vs 70%, need {n_one} total")

    print("\n5. Paired means:")
    n_paired = paired_means(delta=2.0, sd_diff=4.0, alpha=0.05, power=0.80)
    print(f"   Mean diff 2.0 (diff SD=4.0), need {n_paired} pairs")
