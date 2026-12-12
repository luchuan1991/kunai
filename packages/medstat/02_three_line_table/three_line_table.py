#!/usr/bin/env python3
"""
Three-line table generator for clinical studies (Legacy Module)
This is the legacy version. For new implementations, use src/three_line_table_generator.py
"""
import os
import sys

# Add the src directory to path to import the new implementation
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats


def _kunai_data() -> Path:
    """仓库 data 目录：向上找 kunai_paths.py，交给 data_dir()（尊重 KUNAI_DATA_DIR）。"""
    for p in Path(__file__).resolve().parents:
        if (p / "kunai_paths.py").is_file():
            if str(p) not in sys.path:
                sys.path.insert(0, str(p))
            from kunai_paths import data_dir
            return data_dir()
    return Path.cwd() / "data"


def generate_table1(data, group_col, continuous=None, categorical=None, output="table1.xlsx"):
    """
    Generate a three-line table (Table 1) for baseline characteristics

    Parameters:
    - data: DataFrame with clinical data
    - group_col: Column name for grouping variable
    - continuous: List of continuous variable names
    - categorical: List of categorical variable names
    - output: Output file path
    """
    if continuous is None:
        continuous = []
    if categorical is None:
        categorical = []

    # Separate data by group
    groups = data[group_col].unique()
    summary_data = []

    for var in continuous:
        row_data = {'variable': var, 'type': 'continuous'}
        for group in groups:
            group_data = data[data[group_col] == group][var].dropna()
            if len(group_data) == 0:
                continue

            # Test for normality to choose appropriate summary
            if len(group_data) >= 3 and len(group_data) <= 5000:
                try:
                    _, p_norm = stats.shapiro(group_data.sample(min(len(group_data), 5000)))
                except:
                    p_norm = 0.05  # Assume non-normal if test fails
            else:
                p_norm = 0.05  # Assume non-normal for large samples

            if p_norm > 0.05:  # Normal
                mean_val = group_data.mean()
                std_val = group_data.std()
                row_data[f'{group}_stat'] = f'{mean_val:.2f} ± {std_val:.2f}'
                row_data[f'{group}_n'] = f'n={len(group_data)}'
            else:  # Non-normal
                median_val = group_data.median()
                q25, q75 = group_data.quantile([0.25, 0.75])
                mean_val = group_data.mean()
                row_data[f'{group}_stat'] = f'{median_val:.2f} [{q25:.2f}-{q75:.2f}] (mean={mean_val:.2f})'
                row_data[f'{group}_n'] = f'n={len(group_data)}'

        summary_data.append(row_data)

    # Add categorical variables
    for var in categorical:
        unique_vals = data[var].dropna().unique()
        for val in unique_vals:
            row_data = {'variable': f'{var}={val}', 'type': 'categorical'}
            for group in groups:
                group_data = data[data[group_col] == group]
                count = len(group_data[group_data[var] == val])
                total = len(group_data.dropna(subset=[var]))
                pct = (count / total * 100) if total > 0 else 0
                row_data[f'{group}_stat'] = f'{val}: {count} ({pct:.1f}%)'
                row_data[f'{group}_n'] = ''

            summary_data.append(row_data)

    df_summary = pd.DataFrame(summary_data)
    df_summary.to_excel(output, index=False)
    print(f"Table 1 saved to {output}")
    return df_summary


if __name__ == "__main__":
    print("Note: This is the legacy implementation. For enhanced features, use the new implementation in src/three_line_table_generator.py")

    parser = argparse.ArgumentParser(description="Generate clinical Table 1 (Legacy)")
    parser.add_argument("--input", type=str, help="Input CSV file")
    parser.add_argument("--group", type=str, help="Group column name")
    parser.add_argument("--continuous", nargs="+", help="Continuous variable names")
    parser.add_argument("--categorical", nargs="+", help="Categorical variable names")
    parser.add_argument("--output", type=str, default="table1.xlsx", help="Output file path")

    args = parser.parse_args()

    if args.input:
        data = pd.read_csv(args.input)
        generate_table1(
            data=data,
            group_col=args.group,
            continuous=args.continuous,
            categorical=args.categorical,
            output=args.output
        )
    else:
        # Example usage with real data from zcode
        print("Loading survival data for demonstration...")
        try:
            # Try to load real data from zcode if available
            survival_data = pd.read_csv(_kunai_data() / "structured" / "survival.csv")

            # Select appropriate columns for demonstration
            demo_data = survival_data[['chemotherapy', 'age', 'BMI', 'gender', 'result']].dropna()

            generate_table1(
                data=demo_data,
                group_col='chemotherapy',
                continuous=['age', 'BMI'],
                categorical=['gender', 'result'],
                output='demo_table1.xlsx'
            )
        except FileNotFoundError:
            print("Real data not found, using sample data...")
            # Fallback to sample data if real data unavailable
            sample_data = pd.DataFrame({
                'group': ['control'] * 50 + ['treatment'] * 50,
                'age': np.random.normal(60, 10, 100),
                'BMI': np.random.normal(25, 3, 100),
                'gender': np.random.choice([0, 1], 100),  # 0: female, 1: male
                'smoking': np.random.choice([0, 1], 100)  # 0: no, 1: yes
            })
            generate_table1(
                data=sample_data,
                group_col='group',
                continuous=['age', 'BMI'],
                categorical=['gender', 'smoking'],
                output='sample_table1.xlsx'
            )
