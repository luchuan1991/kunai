#!/usr/bin/env python3
"""
Enhanced Clinical Statistics Module - Comprehensive Descriptive Statistics and Normality Testing

This module performs comprehensive descriptive statistical analysis, normality testing,
skewness and kurtosis analysis, and generates detailed reports and visualizations
using clinical data.
"""

import sys
from pathlib import Path

# Add the src directory to the path
module_dir = Path(__file__).parent
src_dir = module_dir / "src" / "descriptive_normality"
sys.path.insert(0, str(module_dir / "src"))

import numpy as np
import pandas as pd
from descriptive_normality.data_loader import load_data
from descriptive_normality.describe import (
    categorical_summary,
    continuous_summary,
    generate_baseline_table,
    plot_continuous_distributions,
)
from descriptive_normality.normality import (
    auto_suggest,
    calculate_skewness_kurtosis,
    histogram_with_normal_overlay,
    qq_plot,
    shapiro_test,
)


def main():
    print("="*70)
    print("Enhanced Clinical Statistics: Comprehensive Analysis & Normality Testing")
    print("="*70)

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
            print("\n2. Generating enhanced descriptive statistics for numeric variables...")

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

                # Calculate skewness and kurtosis
                print("\n4. Calculating skewness and kurtosis...")
                skew_kurt_results = calculate_skewness_kurtosis(df, numeric_cols[:10])
                print("\nSkewness and Kurtosis Results:")
                if not skew_kurt_results.empty:
                    print(skew_kurt_results[['variable', 'skewness', 'kurtosis', 'interpretation']].to_string(index=False))

                # Combine normality and shape analysis
                combined_results = pd.merge(normality_results, skew_kurt_results, on='variable', how='outer')
                print("\nCombined Analysis Results:")
                print(combined_results[['variable', 'test', 'p_value', 'normal', 'skewness', 'kurtosis', 'interpretation']].round(3).to_string(index=False))

                # Auto-suggest appropriate statistical methods
                suggestions = auto_suggest(df, numeric_cols[:10])
                print("\nStatistical Method Suggestions:")
                for var, suggestion in suggestions.items():
                    # Add shape information to the suggestion
                    shape_info = ""
                    if var in skew_kurt_results['variable'].values:
                        shape_row = skew_kurt_results[skew_kurt_results['variable'] == var].iloc[0]
                        shape_info = f" ({shape_row['interpretation']})"
                    print(f"  {var}: {suggestion}{shape_info}")
            else:
                print("No normality tests could be performed.")

            # Create output directory
            output_dir = module_dir / "output" / "figures"
            output_dir.mkdir(parents=True, exist_ok=True)

            # Generate visualizations
            print("\n5. Creating enhanced visualizations...")

            # Create Q-Q plots
            qq_plot_path = output_dir / "enhanced_qq_plots.png"
            qq_plot(df, numeric_cols[:6], save_path=str(qq_plot_path))  # Limit to first 6 for cleaner plots
            print(f"  Enhanced Q-Q plots saved to: {qq_plot_path}")

            # Create histogram overlays
            hist_path = output_dir / "enhanced_histograms.png"
            histogram_with_normal_overlay(df, numeric_cols[:6], save_path=str(hist_path))
            print(f"  Enhanced histograms saved to: {hist_path}")

            # Create distribution plots
            dist_path = output_dir / "enhanced_distributions.png"
            plot_continuous_distributions(df, numeric_cols[:6], save_path=str(dist_path))
            print(f"  Enhanced distribution plots saved to: {dist_path}")

        if categorical_cols:
            print("\n6. Generating categorical variable summaries...")
            cat_summary = categorical_summary(df, categorical_cols[:5])  # Limit to first 5 for demo
            print("Generated summary for categorical variables")
            if not cat_summary.empty:
                print("\nCategorical Variables Summary (first 10 rows):")
                print(cat_summary.head(10).to_string(index=False))

        # Generate comprehensive baseline table
        print("\n7. Generating comprehensive baseline table...")
        baseline_path = module_dir / "output" / "tables" / "enhanced_baseline_table.csv"
        baseline_path.parent.mkdir(parents=True, exist_ok=True)

        baseline_table = generate_baseline_table(
            df,
            continuous_cols=numeric_cols[:10],
            categorical_cols=categorical_cols[:5],
            save_path=str(baseline_path)
        )
        print(f"Enhanced baseline table saved to: {baseline_path}")
        print(f"Baseline table shape: {baseline_table.shape}")

        # Save normality results to file
        normality_path = module_dir / "output" / "tables" / "normality_tests.csv"
        if not normality_results.empty:
            normality_results.to_csv(normality_path, index=False)
            print(f"Normality test results saved to: {normality_path}")

        # Save skewness and kurtosis results to file
        skew_kurt_path = module_dir / "output" / "tables" / "skewness_kurtosis.csv"
        if not skew_kurt_results.empty:
            skew_kurt_results.to_csv(skew_kurt_path, index=False)
            print(f"Skewness and kurtosis results saved to: {skew_kurt_path}")

        print("\n8. Enhanced analysis complete!")
        print("  - Summary statistics generated")
        print("  - Normality tests performed")
        print("  - Skewness and kurtosis calculated")
        print("  - Distribution shape interpretations provided")
        print("  - Statistical method suggestions provided")
        print(f"  - Enhanced visualizations created in: {output_dir}")
        print(f"  - Baseline table saved to: {baseline_path}")
        if not normality_results.empty:
            print(f"  - Normality test results saved to: {normality_path}")
        if not skew_kurt_results.empty:
            print(f"  - Skewness/kurtosis results saved to: {skew_kurt_path}")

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
