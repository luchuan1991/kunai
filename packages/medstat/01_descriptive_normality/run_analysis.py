#!/usr/bin/env python3
"""
Clinical Statistics Module - Descriptive Statistics and Normality Testing

This module performs comprehensive descriptive statistical analysis and normality testing
using clinical data. It generates tables, plots, and recommendations for further analysis.
"""

import sys
from pathlib import Path

# Add the src directory to the path
module_dir = Path(__file__).parent
src_dir = module_dir / "src" / "descriptive_normality"
sys.path.insert(0, str(module_dir / "src"))

import numpy as np
from descriptive_normality.data_loader import load_data
from descriptive_normality.describe import (
    categorical_summary,
    continuous_summary,
    generate_baseline_table,
    plot_continuous_distributions,
)
from descriptive_normality.normality import (
    auto_suggest,
    histogram_with_normal_overlay,
    qq_plot,
    shapiro_test,
)


def main():
    print("="*60)
    print("Clinical Statistics: Descriptive Statistics and Normality Testing")
    print("="*60)

    try:
        # Load clinical data
        print("\n1. Loading clinical data...")
        df = load_data()  # This will try to find clinical.csv automatically
        print(f"Data loaded successfully with shape: {df.shape}")
        print(f"Columns: {list(df.columns)}")

        # Display basic info about the data
        print("\nDataset Info:")
        print(f"  Rows: {len(df)}")
        print(f"  Columns: {len(df.columns)}")
        print(f"  Missing values:\n{df.isnull().sum()}")

        # Identify numeric and categorical columns
        numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()
        categorical_cols = df.select_dtypes(include=['object', 'category']).columns.tolist()

        print(f"\nNumeric columns: {numeric_cols}")
        print(f"Categorical columns: {categorical_cols[:10]}{'...' if len(categorical_cols) > 10 else ''}")  # Show first 10

        if numeric_cols:
            print("\n2. Generating descriptive statistics for numeric variables...")

            # Generate continuous summaries
            cont_summary = continuous_summary(df, numeric_cols[:10])  # Limit to first 10 for demo
            print(f"Generated summary for {len(cont_summary)} numeric variables")
            print("\nContinuous Variables Summary:")
            print(cont_summary[['variable', 'summary', 'method', 'n', 'normal']].to_string(index=False))

            # Perform normality tests
            print("\n3. Performing normality tests...")
            normality_results = shapiro_test(df, numeric_cols[:10])  # Limit to first 10 for demo
            print("\nNormality Test Results:")
            if not normality_results.empty:
                print(normality_results.to_string(index=False))

                # Auto-suggest appropriate statistical methods
                suggestions = auto_suggest(df, numeric_cols[:10])
                print("\nStatistical Method Suggestions:")
                for var, suggestion in suggestions.items():
                    print(f"  {var}: {suggestion}")
            else:
                print("No normality tests could be performed.")

            # Create output directory
            output_dir = module_dir / "output" / "figures"
            output_dir.mkdir(parents=True, exist_ok=True)

            # Generate visualizations
            print("\n4. Creating visualizations...")

            # Create Q-Q plots
            qq_plot_path = output_dir / "qq_plots.png"
            qq_plot(df, numeric_cols[:6], save_path=str(qq_plot_path))  # Limit to first 6 for cleaner plots
            print(f"  Q-Q plots saved to: {qq_plot_path}")

            # Create histogram overlays
            hist_path = output_dir / "histograms.png"
            histogram_with_normal_overlay(df, numeric_cols[:6], save_path=str(hist_path))
            print(f"  Histograms saved to: {hist_path}")

            # Create distribution plots
            dist_path = output_dir / "distributions.png"
            plot_continuous_distributions(df, numeric_cols[:6], save_path=str(dist_path))
            print(f"  Distribution plots saved to: {dist_path}")

        if categorical_cols:
            print("\n5. Generating categorical variable summaries...")
            cat_summary = categorical_summary(df, categorical_cols[:5])  # Limit to first 5 for demo
            print("Generated summary for categorical variables")
            if not cat_summary.empty:
                print("\nCategorical Variables Summary (first 10 rows):")
                print(cat_summary.head(10).to_string(index=False))

        # Generate comprehensive baseline table
        print("\n6. Generating comprehensive baseline table...")
        baseline_path = module_dir / "output" / "tables" / "baseline_table.csv"
        baseline_path.parent.mkdir(parents=True, exist_ok=True)

        baseline_table = generate_baseline_table(
            df,
            continuous_cols=numeric_cols[:10],
            categorical_cols=categorical_cols[:5],
            save_path=str(baseline_path)
        )
        print(f"Baseline table saved to: {baseline_path}")
        print(f"Baseline table shape: {baseline_table.shape}")

        print("\n7. Analysis complete!")
        print("  - Summary statistics generated")
        print("  - Normality tests performed")
        print("  - Statistical method suggestions provided")
        print(f"  - Visualizations created in: {output_dir}")
        print(f"  - Baseline table saved to: {baseline_path}")

    except FileNotFoundError as e:
        print(f"Error: {e}")
        print("Please ensure clinical.csv exists in the expected location.")
        print("Expected locations:")
        print("  - ../../../data/clinical/clinical.csv")
        print("  - E:/kunai/data/clinical/clinical.csv")
        print("  - /zcode/data/clinical/clinical.csv")
        print("  - ../../../../data/clinical/clinical.csv")
    except Exception as e:
        print(f"An error occurred: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main()
