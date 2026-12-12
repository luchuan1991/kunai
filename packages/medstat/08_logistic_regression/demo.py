#!/usr/bin/env python3
"""
Demo script for the Logistic Regression Analysis Package.

This script demonstrates the usage of the standardized logistic regression
package for clinical statistics analysis. It performs univariate and
multivariate logistic regression and generates forest plots.
"""

import sys
from pathlib import Path

import pandas as pd

# Add the src directory to the Python path
module_dir = Path(__file__).parent
sys.path.insert(0, str(module_dir / "src"))

from logistic_regression import Config, forest_plot, load_data, multivariate_fit, univariate_fit


def demo_analysis():
    """Run a complete logistic regression demo."""
    print("="*70)
    print("Logistic Regression Analysis Demo")
    print("="*70)

    # Load the data
    print("\n1. Loading data...")
    df = load_data("survival.csv")
    print(f"   Loaded data with {len(df)} rows and {len(df.columns)} columns")
    print(f"   Columns: {list(df.columns)}")

    # Select outcome variable (binary variable indicating patient outcome)
    outcome_var = 'result'
    print(f"\n2. Using '{outcome_var}' as the outcome variable")

    # Select predictor variables (excluding ID and duration which is time-to-event)
    predictors = [col for col in df.columns if col not in ['ID', 'duration', outcome_var]]
    print(f"   Using {len(predictors)} predictors: {predictors}")

    # Perform univariate analysis
    print("\n3. Performing univariate analysis...")
    univariate_results = univariate_fit(df, outcome=outcome_var, features=predictors)

    print(f"   Univariate analysis completed for {len(univariate_results)} features")
    print(f"   Significant associations (p<{Config.SIGNIFICANCE_THRESHOLD}): {len(univariate_results[univariate_results['significant']])}")

    # Show univariate results
    print("\n   Univariate Results:")
    print("   " + univariate_results.to_string(index=False))

    # Perform multivariate analysis with significant variables from univariate analysis
    significant_uni = univariate_results[univariate_results['significant']]['feature'].tolist()
    print(f"\n4. Performing multivariate analysis with {len(significant_uni)} significant features...")

    if significant_uni:
        multivariate_results = multivariate_fit(df, outcome=outcome_var, features=significant_uni)
        print("   Multivariate analysis completed")

        if not multivariate_results.empty:
            print("\n   Multivariate Results:")
            print("   " + multivariate_results.to_string(index=False))

            # Identify significant associations in multivariate model
            significant_multi = multivariate_results[multivariate_results['significant']]
            print(f"\n   Significant associations in multivariate model: {len(significant_multi)}")
            for _, row in significant_multi.iterrows():
                print(f"   - {row['feature']}: OR={row['OR']}, 95% CI({row['CI_lower']}-{row['CI_upper']}), p={row['p']}")
    else:
        print("   No significant features identified in univariate analysis for multivariate modeling")
        multivariate_results = pd.DataFrame()

    # Generate forest plots
    print("\n5. Generating forest plots...")
    figures_dir = module_dir / "output" / "figures"
    figures_dir.mkdir(parents=True, exist_ok=True)

    # Univariate forest plot
    if not univariate_results.empty:
        fig_uni = forest_plot(
            univariate_results,
            title=f"Univariate Logistic Regression: {outcome_var} Prediction",
            figsize=(10, max(4, len(univariate_results) * 0.4))  # Adjust height based on number of features
        )
        if fig_uni:
            fig_path = figures_dir / f"forest_plot_univariate_{outcome_var}.png"
            fig_uni.savefig(fig_path, dpi=Config.DPI, bbox_inches='tight')
            print(f"   - Univariate forest plot saved to: {fig_path}")
            import matplotlib.pyplot as plt
            plt.close(fig_uni)  # Close the figure to free memory

    # Multivariate forest plot
    if not multivariate_results.empty:
        fig_multi = forest_plot(
            multivariate_results,
            title=f"Multivariate Logistic Regression: {outcome_var} Prediction",
            figsize=(10, max(4, len(multivariate_results) * 0.4))
        )
        if fig_multi:
            fig_path = figures_dir / f"forest_plot_multivariate_{outcome_var}.png"
            fig_multi.savefig(fig_path, dpi=Config.DPI, bbox_inches='tight')
            print(f"   - Multivariate forest plot saved to: {fig_path}")
            import matplotlib.pyplot as plt
            plt.close(fig_multi)  # Close the figure to free memory

    # Save results to CSV files
    tables_dir = module_dir / "output" / "tables"
    tables_dir.mkdir(parents=True, exist_ok=True)

    if not univariate_results.empty:
        uni_path = tables_dir / f"univariate_results_{outcome_var}.csv"
        univariate_results.to_csv(uni_path, index=False)
        print(f"   - Univariate results saved to: {uni_path}")

    if not multivariate_results.empty:
        multi_path = tables_dir / f"multivariate_results_{outcome_var}.csv"
        multivariate_results.to_csv(multi_path, index=False)
        print(f"   - Multivariate results saved to: {multi_path}")

    print("\n6. Analysis completed successfully!")
    print(f"   - Results stored in: {module_dir}/output/")
    print(f"   - Configuration: {Config.CONFIDENCE_LEVEL*100}% confidence intervals")
    print(f"   - Significance threshold: p < {Config.SIGNIFICANCE_THRESHOLD}")


if __name__ == "__main__":
    demo_analysis()
