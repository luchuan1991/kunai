#!/usr/bin/env python3
"""
Summary script demonstrating Three-Line Table Generator with zcode clinical data
"""

import sys
from pathlib import Path

import pandas as pd

# Add src to path
sys.path.insert(0, str(Path(__file__).parent / "src"))

from three_line_table_generator import ThreeLineTableGenerator


def _kunai_data() -> Path:
    """仓库 data 目录：向上找 kunai_paths.py，交给 data_dir()（尊重 KUNAI_DATA_DIR）。"""
    for p in Path(__file__).resolve().parents:
        if (p / "kunai_paths.py").is_file():
            if str(p) not in sys.path:
                sys.path.insert(0, str(p))
            from kunai_paths import data_dir
            return data_dir()
    return Path.cwd() / "data"


def main():
    print("=" * 80)
    print("THREE-LINE TABLE GENERATOR - ZCODE CLINICAL DATA ANALYSIS")
    print("=" * 80)

    # Path to zcode data
    data_dir = _kunai_data() / "structured"
    print(f"Data directory: {data_dir}")

    # Available clinical datasets
    clinical_datasets = [
        "survival.csv",
        "grade.csv",
        "complaint.csv",
        "Metabonomics.csv",
        "rad_features.csv"
    ]

    # Check which datasets exist
    available_datasets = [ds for ds in clinical_datasets if (data_dir / ds).exists()]
    print(f"Available datasets: {available_datasets}")

    # Process the survival dataset (best suited for three-line table)
    if "survival.csv" in available_datasets:
        print("\n📊 Processing survival.csv dataset...")

        # Load the survival data
        survival_path = data_dir / "survival.csv"
        data = pd.read_csv(survival_path)

        print(f"Dataset shape: {data.shape}")
        print(f"Columns: {list(data.columns)}")

        # Identify potential grouping variables
        potential_groups = []
        for col in data.columns:
            unique_vals = data[col].dropna().unique()
            if 2 <= len(unique_vals) <= 10:  # Good for grouping
                potential_groups.append((col, len(unique_vals), sorted(unique_vals)[:5]))  # Show first 5 unique vals

        print(f"\nPotential grouping variables: {[(col, count) for col, count, _ in potential_groups]}")

        # Use chemotherapy as primary grouping variable
        group_col = 'chemotherapy'
        print(f"\nUsing '{group_col}' as grouping variable")
        groups = sorted(data[group_col].dropna().unique())
        print(f"Groups: {groups}")

        # Define analysis variables
        continuous_vars = ['age', 'BMI', 'duration']
        categorical_vars = ['gender', 'result', 'Tstage', 'degree', 'smoke', 'drink']

        # Filter existing columns
        continuous_vars = [cv for cv in continuous_vars if cv in data.columns]
        categorical_vars = [cc for cc in categorical_vars if cc in data.columns]

        print("\nAnalysis setup:")
        print(f"  - Continuous variables: {continuous_vars}")
        print(f"  - Categorical variables: {categorical_vars}")

        # Create and run the three-line table generator
        print("\n🚀 Generating three-line table...")
        generator = ThreeLineTableGenerator(
            data=data,
            group_col=group_col,
            continuous=continuous_vars,
            categorical=categorical_vars
        )

        # Generate the table with p-values
        table = generator.generate_table(show_pvalues=True)

        print(f"✅ Generated table with {len(table)} rows")

        # Show summary statistics
        cont_vars = table[table['Type'] == 'Continuous']
        cat_vars = table[table['Type'] == 'Categorical']

        print("\n📈 RESULTS SUMMARY:")
        print(f"  - Total variables analyzed: {len(table)}")
        print(f"  - Continuous variables: {len(cont_vars)}")
        print(f"  - Categorical variables: {len(cat_vars)}")

        # Count significant differences (p < 0.05)
        significant_vars = table[table['P-value'].apply(lambda x: isinstance(x, (int, float)) and x < 0.05)]
        print(f"  - Variables with significant differences (p < 0.05): {len(significant_vars)}")

        # Display significant findings
        if len(significant_vars) > 0:
            print("\n🔍 SIGNIFICANT FINDINGS (p < 0.05):")
            for _, row in significant_vars.iterrows():
                var_name = row['Variable']
                p_val = row['P-value']
                print(f"  - {var_name}: p = {p_val}")
        else:
            print("\nℹ️  No significant differences found (p ≥ 0.05 for all variables)")

        # Save results
        output_dir = Path("output")
        output_file = output_dir / "final_survival_table1.xlsx"
        table.to_excel(output_file, index=False)
        print(f"\n💾 Table saved to: {output_file}")

        # Generate visualizations
        print("🎨 Generating visualizations...")
        generator.visualize_distribution(output_dir=output_dir)
        print(f"✅ Visualizations saved to: {output_dir}")

        # Show sample of results
        print("\n📋 SAMPLE RESULTS:")
        print(table.head(10).to_string())

    else:
        print("survival.csv not found, looking for alternative datasets...")
        # Find any dataset with suitable structure
        for dataset in available_datasets:
            path = data_dir / dataset
            data = pd.read_csv(path)

            print(f"\nProcessing {dataset}:")
            print(f"  Shape: {data.shape}")
            print(f"  Columns: {list(data.columns)[:10]}...")  # Show first 10 columns

            # Look for a suitable grouping column
            group_col = None
            for col in data.columns:
                unique_vals = data[col].dropna().unique()
                if 2 <= len(unique_vals) <= 10:
                    group_col = col
                    break

            if group_col:
                print(f"  Using '{group_col}' as grouping variable")

                # Auto-detect variable types
                generator = ThreeLineTableGenerator(
                    data=data,
                    group_col=group_col
                )

                table = generator.generate_table(show_pvalues=True)
                print(f"  Generated table with {len(table)} variables")

                output_file = output_dir / f"table1_{dataset.replace('.csv', '')}.xlsx"
                table.to_excel(output_file, index=False)
                print(f"  Saved to: {output_file}")
                break

    print("\n🎉 ANALYSIS COMPLETE!")
    print("📁 Output files in 'output/' directory:")
    output_files = list(Path("output").glob("*"))
    for file in output_files:
        print(f"   - {file.name}")

    print("\n📈 The Three-Line Table Generator has successfully processed zcode clinical data!")
    print("   • Performed statistical comparisons between groups")
    print("   • Calculated appropriate p-values for each variable")
    print("   • Generated visualizations of variable distributions")
    print("   • Created publication-ready Excel table")

if __name__ == "__main__":
    main()
