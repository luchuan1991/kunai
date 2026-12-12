#!/usr/bin/env python3
"""
Three-line table generator for clinical studies
Generates standardized Table 1 for baseline characteristics
"""
import argparse
import os
import sys
import warnings
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats

warnings.filterwarnings('ignore')

class ThreeLineTableGenerator:
    def __init__(self, data, group_col, continuous=None, categorical=None):
        """
        Initialize the Three Line Table Generator

        Parameters:
        - data: DataFrame with clinical data
        - group_col: Column name for grouping variable
        - continuous: List of continuous variable names (if None, will auto-detect)
        - categorical: List of categorical variable names (if None, will auto-detect)
        """
        self.data = data.copy()
        self.group_col = group_col
        self.groups = self.data[group_col].unique()

        # Auto-detect variable types if not provided
        if continuous is None or categorical is None:
            auto_cont, auto_cat = self._auto_detect_variable_types()
            if continuous is None:
                continuous = auto_cont
            if categorical is None:
                categorical = auto_cat

        self.continuous_vars = continuous
        self.categorical_vars = categorical

    def _auto_detect_variable_types(self):
        """Auto-detect continuous and categorical variables"""
        continuous_vars = []
        categorical_vars = []

        for col in self.data.columns:
            if col == self.group_col:
                continue

            # Remove NA values for type checking
            series = self.data[col].dropna()

            # Check if numeric (for continuous)
            if pd.api.types.is_numeric_dtype(series):
                # Check unique values - if very few, likely categorical
                if len(series.unique()) <= min(10, len(series) * 0.05):  # Less than 5% unique or max 10 unique values
                    categorical_vars.append(col)
                else:
                    continuous_vars.append(col)
            else:
                # Non-numeric - definitely categorical
                categorical_vars.append(col)

        return continuous_vars, categorical_vars

    def _test_normality(self, series):
        """Test for normality using Shapiro-Wilk test"""
        if len(series) < 3 or len(series) > 5000:
            return False  # Assume non-normal for very small or very large samples

        try:
            _, p_value = stats.shapiro(series.sample(min(len(series), 5000)))
            return p_value > 0.05
        except:
            return False  # If test fails, assume non-normal

    def _summarize_continuous(self, var_name, group_name):
        """Summarize a continuous variable for a specific group"""
        group_data = self.data[self.data[self.group_col] == group_name][var_name].dropna()

        if len(group_data) == 0:
            return "", ""

        is_normal = self._test_normality(group_data)

        if is_normal:
            mean_val = group_data.mean()
            std_val = group_data.std()
            stat_str = f'{mean_val:.2f} ± {std_val:.2f}'
            n_str = f'n={len(group_data)}'
        else:
            median_val = group_data.median()
            q25, q75 = group_data.quantile([0.25, 0.75])
            mean_val = group_data.mean()
            stat_str = f'{median_val:.2f} [{q25:.2f}-{q75:.2f}] (mean={mean_val:.2f})'
            n_str = f'n={len(group_data)}'

        return stat_str, n_str

    def _summarize_categorical(self, var_name, group_name):
        """Summarize a categorical variable for a specific group"""
        group_data = self.data[self.data[self.group_col] == group_name]
        if len(group_data) == 0:
            return ""

        counts = group_data[var_name].value_counts(dropna=True)
        total = len(group_data.dropna(subset=[var_name]))

        if total == 0:
            return ""

        parts = []
        for val, count in counts.items():
            pct = (count / total) * 100
            parts.append(f'{val}: {count} ({pct:.1f}%)')

        return '; '.join(parts)

    def _calculate_p_values(self):
        """Calculate p-values between groups for each variable"""
        p_values = {}

        # Continuous variables - use appropriate statistical tests
        for var in self.continuous_vars:
            group_data_list = []
            for group in self.groups:
                group_data = self.data[self.data[self.group_col] == group][var].dropna()
                group_data_list.append(group_data)

            if len(group_data_list) >= 2 and all(len(g) > 0 for g in group_data_list):
                # Test for normality
                all_normal = all(self._test_normality(g) for g in group_data_list)

                if all_normal and len(group_data_list) == 2:
                    # Two-sample t-test for normally distributed data
                    _, p_val = stats.ttest_ind(*group_data_list)
                elif all_normal:
                    # ANOVA for multiple groups with normal data
                    _, p_val = stats.f_oneway(*group_data_list)
                else:
                    # Mann-Whitney U or Kruskal-Wallis for non-normal data
                    if len(group_data_list) == 2:
                        _, p_val = stats.mannwhitneyu(*group_data_list, alternative='two-sided')
                    else:
                        _, p_val = stats.kruskal(*group_data_list)

                p_values[var] = p_val

        # Categorical variables - chi-square test
        for var in self.categorical_vars:
            contingency_table = pd.crosstab(self.data[self.group_col], self.data[var])

            if contingency_table.shape[0] >= 2 and contingency_table.shape[1] >= 2:
                try:
                    chi2, p_val, dof, expected = stats.chi2_contingency(contingency_table)
                    p_values[var] = p_val
                except ValueError:
                    # Handle cases where chi2 test fails (e.g., too small expected frequencies)
                    p_values[var] = np.nan

        return p_values

    def generate_table(self, show_pvalues=True):
        """Generate the three-line table"""
        rows = []

        if show_pvalues:
            p_values = self._calculate_p_values()
        else:
            p_values = {}

        # Add continuous variables
        for var in self.continuous_vars:
            row = {
                'Variable': var,
                'Type': 'Continuous'
            }

            for group in self.groups:
                stat_str, n_str = self._summarize_continuous(var, group)
                row[f'{group}_stat'] = stat_str
                row[f'{group}_n'] = n_str

            if show_pvalues and var in p_values:
                p_val = p_values[var]
                if pd.isna(p_val):
                    row['P-value'] = 'N/A'
                else:
                    row['P-value'] = f'{p_val:.3f}' if p_val >= 0.001 else '<0.001'
            else:
                row['P-value'] = ''

            rows.append(row)

        # Add categorical variables
        for var in self.categorical_vars:
            # For categorical variables, we might want to add subrows for each category
            unique_vals = self.data[var].dropna().unique()

            for val in unique_vals:
                row = {
                    'Variable': f'{var}={val}',
                    'Type': 'Categorical'
                }

                for group in self.groups:
                    summary = self._summarize_categorical(var, group)
                    row[f'{group}_stat'] = summary
                    row[f'{group}_n'] = ''  # Already included in the summary

                if show_pvalues and var in p_values:
                    p_val = p_values[var]
                    if pd.isna(p_val):
                        row['P-value'] = 'N/A'
                    else:
                        row['P-value'] = f'{p_val:.3f}' if p_val >= 0.001 else '<0.001'
                else:
                    row['P-value'] = ''

                rows.append(row)

        df_result = pd.DataFrame(rows)
        return df_result

    def visualize_distribution(self, output_dir=None):
        """Create visualizations for the grouped data"""
        if output_dir is None:
            output_dir = "output"

        Path(output_dir).mkdir(parents=True, exist_ok=True)

        # Set up plotting style
        # 注意：plt.style.use 会**全局**重置 rcParams，连调用方设好的中文字体
        # （font.sans-serif = 微软雅黑/黑体）一起冲掉——平台里 table1 跑完之后，
        # logistic/subgroup 的「男/女」就变成方框。所以先存字体三项，套完样式再写回。
        _font_keys = ("font.family", "font.sans-serif", "axes.unicode_minus")
        _saved_fonts = {k: plt.rcParams[k] for k in _font_keys}
        plt.style.use('default')
        plt.rcParams.update(_saved_fonts)
        fig_width = 12
        fig_height = max(8, len(self.continuous_vars) * 2.5)

        if len(self.continuous_vars) > 0:
            # Plot continuous variables
            n_cols = 2
            n_rows = (len(self.continuous_vars) + 1) // n_cols

            fig, axes = plt.subplots(n_rows, n_cols, figsize=(fig_width, fig_height))
            if n_rows == 1:
                axes = [axes] if n_cols == 1 else axes
            else:
                axes = axes.flatten()

            for idx, var in enumerate(self.continuous_vars):
                ax = axes[idx]

                # Create boxplot for each group
                box_data = []
                box_labels = []
                for group in self.groups:
                    group_vals = self.data[self.data[self.group_col] == group][var].dropna()
                    box_data.append(group_vals)
                    box_labels.append(group)

                ax.boxplot(box_data, tick_labels=box_labels)
                ax.set_title(f'Distribution of {var}')
                ax.set_ylabel(var)
                ax.tick_params(axis='x', rotation=45)

            # Hide unused subplots
            for idx in range(len(self.continuous_vars), len(axes)):
                axes[idx].set_visible(False)

            plt.tight_layout()
            plt.savefig(os.path.join(output_dir, 'continuous_distributions.png'), dpi=300, bbox_inches='tight')
            plt.close()

        # Plot categorical variable distributions
        if len(self.categorical_vars) > 0:
            fig_height_cat = max(8, len(self.categorical_vars) * 3)
            n_cols = 2
            n_rows = (len(self.categorical_vars) + 1) // n_cols

            fig, axes = plt.subplots(n_rows, n_cols, figsize=(fig_width, fig_height_cat))
            if n_rows == 1:
                axes = [axes] if n_cols == 1 else axes
            else:
                axes = axes.flatten() if n_rows * n_cols > 1 else [axes]

            for idx, var in enumerate(self.categorical_vars):
                if idx >= len(axes):
                    break

                ax = axes[idx]

                # Create a cross-tabulation for stacked bar plot
                crosstab = pd.crosstab(self.data[var], self.data[self.group_col], normalize='index')

                # Create stacked bar plot
                crosstab.plot(kind='bar', stacked=True, ax=ax)
                ax.set_title(f'{var} Distribution by {self.group_col}')
                ax.set_ylabel('Proportion')
                ax.legend(title=self.group_col, bbox_to_anchor=(1.05, 1), loc='upper left')
                ax.tick_params(axis='x', rotation=45)

            # Hide unused subplots
            for idx in range(len(self.categorical_vars), len(axes)):
                if idx < len(axes):
                    axes[idx].set_visible(False)

            plt.tight_layout()
            plt.savefig(os.path.join(output_dir, 'categorical_distributions.png'), dpi=300, bbox_inches='tight')
            plt.close()

        print(f"Visualizations saved to {output_dir}/")


def main():
    parser = argparse.ArgumentParser(description="Generate clinical Table 1 (Three-line table)")
    parser.add_argument("--input", type=str, required=True, help="Input CSV file path")
    parser.add_argument("--group", type=str, required=True, help="Group column name")
    parser.add_argument("--continuous", nargs="*", help="Continuous variable names (optional - auto-detect if not provided)")
    parser.add_argument("--categorical", nargs="*", help="Categorical variable names (optional - auto-detect if not provided)")
    parser.add_argument("--output", type=str, default="table1_results.xlsx", help="Output Excel file path")
    parser.add_argument("--visualize", action="store_true", help="Generate visualizations")
    parser.add_argument("--output-dir", type=str, default="output", help="Output directory for files")

    args = parser.parse_args()

    # Load the data
    if not os.path.exists(args.input):
        print(f"Error: Input file {args.input} does not exist.")
        sys.exit(1)

    try:
        data = pd.read_csv(args.input)
        print(f"Loaded data with shape: {data.shape}")
        print(f"Columns: {list(data.columns)}")

        # Print unique values in group column
        print(f"Unique values in '{args.group}': {data[args.group].unique()}")

        # Create the generator
        generator = ThreeLineTableGenerator(
            data=data,
            group_col=args.group,
            continuous=args.continuous,
            categorical=args.categorical
        )

        print(f"Detected {len(generator.continuous_vars)} continuous variables: {generator.continuous_vars}")
        print(f"Detected {len(generator.categorical_vars)} categorical variables: {generator.categorical_vars}")

        # Generate the table
        table_df = generator.generate_table(show_pvalues=True)

        # Save to Excel
        output_path = os.path.join(args.output_dir, args.output)
        Path(args.output_dir).mkdir(parents=True, exist_ok=True)
        table_df.to_excel(output_path, index=False)
        print(f"\nTable 1 saved to: {output_path}")

        # Display first few rows of the table
        print("\nFirst 10 rows of the table:")
        print(table_df.head(10).to_string())

        # Generate visualizations if requested
        if args.visualize:
            generator.visualize_distribution(output_dir=args.output_dir)

        return table_df

    except Exception as e:
        print(f"Error processing data: {str(e)}")
        sys.exit(1)


if __name__ == "__main__":
    main()
