# Three-Line Table Generator for Clinical Studies

This module generates standardized Table 1 (baseline characteristics table) for clinical studies, comparing patient demographics and clinical variables between different groups.

## Features

- Automatically detects continuous and categorical variables
- Applies appropriate statistical tests based on data distribution
- Generates publication-ready tables with p-values
- Creates visualizations of variable distributions by group
- Handles missing data appropriately
- Supports both continuous (mean±SD or median[IQR]) and categorical (n (%)) summaries

## Files Structure

```
├── run_analysis.py          # Main script to run the analysis
├── src/
│   └── three_line_table_generator.py  # Core class implementation
├── output/                 # Generated results and visualizations
├── config.json             # Configuration settings
└── three_line_table.py     # Original implementation (preserved)
```

## Usage

### Command Line Usage

```bash
python run_analysis.py
```

Or with specific parameters:

```bash
python src/three_line_table_generator.py \
    --input /mnt/data/vscode/zcode/data/structured/survival.csv \
    --group chemotherapy \
    --continuous age BMI duration \
    --categorical gender result Tstage degree \
    --output survival_table1.xlsx \
    --visualize
```

### Programmatic Usage

```python
import pandas as pd
from src.three_line_table_generator import ThreeLineTableGenerator

# Load your data
data = pd.read_csv("/mnt/data/vscode/zcode/data/structured/survival.csv")

# Create generator
generator = ThreeLineTableGenerator(
    data=data,
    group_col="chemotherapy",           # Variable to group by
    continuous=["age", "BMI"],         # Continuous variables
    categorical=["gender", "result"]   # Categorical variables
)

# Generate table
table_df = generator.generate_table(show_pvalues=True)

# Save results
table_df.to_excel("table1_results.xlsx", index=False)

# Generate visualizations
generator.visualize_distribution(output_dir="output")
```

## Statistical Methods

- **Continuous variables (Normal distribution)**: Mean ± Standard Deviation, compared using t-test (2 groups) or ANOVA (>2 groups)
- **Continuous variables (Non-normal)**: Median [IQR], compared using Mann-Whitney U (2 groups) or Kruskal-Wallis (>2 groups)
- **Categorical variables**: Counts (%) with Chi-square test (or Fisher's exact if expected cell counts < 5)

## Output

The tool generates:

1. **Excel file** with the three-line table containing:
   - Variable names and types
   - Summary statistics by group
   - P-values for between-group comparisons
   
2. **Visualization files** (if enabled):
   - Box plots for continuous variables by group
   - Stacked bar charts for categorical variables by group

## Example Analysis

The main script (`run_analysis.py`) will automatically analyze the `survival.csv` dataset if available, comparing patient characteristics between treatment groups.