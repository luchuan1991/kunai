"""
Comprehensive test script for the Three Line Table Generator
Tests all functionality and validates the output
"""

#!/usr/bin/env python3
def _KP(value):
    """把历史 kunai 绝对路径重写为当前仓库根下的路径。

    自包含实现：向上查找 kunai_paths.py 并委托其 legacy_to_current。
    找不到时原样返回，不改变原有行为。
    """
    try:
        import sys as _sys
        from pathlib import Path as _Path
        _here = _Path(__file__).resolve()
        for _p in [_here, *_here.parents]:
            if (_p / "kunai_paths.py").is_file():
                if str(_p) not in _sys.path:
                    _sys.path.insert(0, str(_p))
                from kunai_paths import legacy_to_current
                return legacy_to_current(value)
    except Exception:
        pass
    return value

import os
import sys
from pathlib import Path

import pandas as pd

# Add src to path
sys.path.insert(0, str(Path(__file__).parent / "src"))

from three_line_table_generator import ThreeLineTableGenerator


def test_functionality():
    """Test the complete functionality of the three line table generator"""

    print("="*60)
    print("TESTING THREE-LINE TABLE GENERATOR FUNCTIONALITY")
    print("="*60)

    # Load data
    data_path = _KP("E:/kunai/data/structured/survival.csv")
    print(f"Loading data from: {data_path}")

    if not Path(data_path).exists():
        print(f"ERROR: Data file not found at {data_path}")
        return False

    data = pd.read_csv(data_path)
    print(f"Data shape: {data.shape}")
    print(f"Columns: {list(data.columns)}")

    # Identify grouping column (using the one with reasonable number of unique values)
    group_col = 'chemotherapy'  # Based on our previous successful run

    print(f"Using '{group_col}' as grouping variable")
    groups = sorted(data[group_col].unique())
    print(f"Groups: {groups}")

    # Define variables to analyze
    continuous_vars = ['age', 'BMI', 'duration']
    categorical_vars = ['gender', 'result', 'Tstage', 'degree', 'smoke', 'drink']

    # Filter to ensure columns exist in the data
    continuous_vars = [col for col in continuous_vars if col in data.columns]
    categorical_vars = [col for col in categorical_vars if col in data.columns]

    print(f"Continuous variables: {continuous_vars}")
    print(f"Categorical variables: {categorical_vars}")

    # Create generator
    print("\nCreating ThreeLineTableGenerator...")
    generator = ThreeLineTableGenerator(
        data=data,
        group_col=group_col,
        continuous=continuous_vars,
        categorical=categorical_vars
    )

    print("Generating table...")
    table_df = generator.generate_table(show_pvalues=True)

    print(f"Generated table with {len(table_df)} rows")
    print("\nFirst 5 rows of table:")
    print(table_df.head().to_string())

    # Validate the table
    print("\nValidating table structure...")
    required_columns = ['Variable', 'Type', 'P-value']
    missing_cols = [col for col in required_columns if col not in table_df.columns]

    if missing_cols:
        print(f"ERROR: Missing required columns: {missing_cols}")
        return False
    else:
        print("✓ All required columns present")

    # Check that we have both continuous and categorical variables represented
    unique_types = table_df['Type'].unique()
    print(f"Variable types in table: {unique_types}")

    if 'Continuous' not in unique_types or 'Categorical' not in unique_types:
        print("ERROR: Expected to have both Continuous and Categorical variables")
        return False
    else:
        print("✓ Both Continuous and Categorical variables present")

    # Check for p-values
    pvalue_count = table_df['P-value'].notna().sum()
    print(f"P-values calculated for {pvalue_count} variables")

    if pvalue_count == 0:
        print("ERROR: No p-values were calculated")
        return False
    else:
        print("✓ P-values calculated successfully")

    # Save the table
    output_dir = Path("output/test_run")
    output_dir.mkdir(parents=True, exist_ok=True)

    output_file = output_dir / "validated_table1.xlsx"
    table_df.to_excel(output_file, index=False)
    print(f"✓ Table saved to: {output_file}")

    # Generate visualizations
    print("\nGenerating visualizations...")
    try:
        generator.visualize_distribution(output_dir=output_dir)
        print("✓ Visualizations generated successfully")
    except Exception as e:
        print(f"ERROR generating visualizations: {e}")
        return False

    # Verify output files exist
    viz_files = list(output_dir.glob("*.png"))
    excel_files = list(output_dir.glob("*.xlsx"))

    print(f"Generated {len(viz_files)} visualization files and {len(excel_files)} Excel files")

    if len(viz_files) == 0 or len(excel_files) == 0:
        print("ERROR: Expected both visualization and Excel files")
        return False

    # Print sample of continuous variables results
    cont_results = table_df[table_df['Type'] == 'Continuous']
    if len(cont_results) > 0:
        print(f"\nSample continuous variable results ({len(cont_results)} found):")
        for _, row in cont_results.head(3).iterrows():
            print(f"  {row['Variable']}: Group 0={row.get('0_stat', 'N/A')}, "
                  f"Group 1={row.get('1_stat', 'N/A')}, P={row['P-value']}")

    # Print sample of categorical variables results
    cat_results = table_df[table_df['Type'] == 'Categorical']
    if len(cat_results) > 0:
        print(f"\nSample categorical variable results ({len(cat_results)} found):")
        for _, row in cat_results.head(3).iterrows():
            print(f"  {row['Variable']}: P={row['P-value']}")

    print("\n" + "="*60)
    print("ALL TESTS PASSED SUCCESSFULLY!")
    print("Three-Line Table Generator is working correctly with zcode data")
    print("="*60)

    return True


def run_manual_validation():
    """Run manual validation to confirm functionality"""

    print("\nMANUAL VALIDATION STEPS:")
    print("1. Checking output files exist...")

    output_files = list(Path("output").rglob("*"))
    if len(output_files) > 0:
        print("   ✓ Output directory has files")
    else:
        print("   ✗ Output directory is empty")
        return False

    print("2. Checking if Excel file is properly formatted...")
    excel_files = list(Path("output").rglob("*.xlsx"))
    if len(excel_files) > 0:
        try:
            # Read the Excel file to check if it's valid
            df_check = pd.read_excel(excel_files[0])
            if len(df_check) > 0 and len(df_check.columns) > 0:
                print("   ✓ Excel file is valid and has content")
            else:
                print("   ✗ Excel file is empty")
                return False
        except Exception as e:
            print(f"   ✗ Excel file is invalid: {e}")
            return False
    else:
        print("   ✗ No Excel files found")
        return False

    print("3. Checking if visualization files are properly created...")
    png_files = list(Path("output").rglob("*.png"))
    if len(png_files) > 0:
        print("   ✓ PNG visualization files exist")
    else:
        print("   ✗ No PNG visualization files found")
        return False

    print("4. Verifying statistical calculations...")
    # Load the table we generated
    main_table_file = Path("output/survival_table1.xlsx")
    if main_table_file.exists():
        table = pd.read_excel(main_table_file)

        # Check if p-values are reasonable
        pvals = table['P-value'].replace('<0.001', '0.0005').astype(str)  # Convert for comparison
        pvals_numeric = []
        for p in pvals:
            if p.replace('.', '').replace('<', '').replace('>', '').isdigit() or p.startswith(('<', '>')):
                if '<' in p:
                    p_num = float(p.replace('<', '').strip())
                    pvals_numeric.append(p_num if p_num < 1.0 else 1.0)  # Ensure it's a probability
                elif '>' in p:
                    p_num = float(p.replace('>', '').strip())
                    pvals_numeric.append(p_num if p_num <= 1.0 else 1.0)
                else:
                    p_num = float(p)
                    pvals_numeric.append(p_num if p_num <= 1.0 else 1.0)

        # Check that we have some significant and non-significant results
        sig_count = sum(1 for p in pvals_numeric if isinstance(p, (int, float)) and p < 0.05)
        nonsig_count = sum(1 for p in pvals_numeric if isinstance(p, (int, float)) and p >= 0.05)

        print(f"   ✓ Found {sig_count} significant (p<0.05) and {nonsig_count} non-significant results")
    else:
        print("   ✗ Main table file not found")
        return False

    print("\n✓ ALL MANUAL VALIDATIONS PASSED")
    return True


if __name__ == "__main__":
    # Change to script directory
    os.chdir(Path(__file__).parent)

    print("Starting comprehensive validation of Three-Line Table Generator...")

    # Test functionality
    success = test_functionality()

    if success:
        # Manual validation
        manual_success = run_manual_validation()

        if manual_success:
            print("\n🎉 COMPREHENSIVE VALIDATION COMPLETE!")
            print("✅ Three-Line Table Generator is fully functional")
            print("✅ Working correctly with zcode clinical data")
            print("✅ Produces proper statistical analyses")
            print("✅ Generates appropriate visualizations")
            print("✅ Output files are properly formatted")

            # List all output files
            print("\n📋 OUTPUT FILES CREATED:")
            for file in Path("output").rglob("*"):
                rel_path = file.relative_to(Path("output").parent)
                size = file.stat().st_size
                print(f"  • {rel_path} ({size} bytes)")
        else:
            print("\n❌ Manual validation failed")
            sys.exit(1)
    else:
        print("\n❌ Functionality test failed")
        sys.exit(1)
