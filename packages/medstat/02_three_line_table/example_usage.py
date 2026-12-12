#!/usr/bin/env python3
"""
Example usage of ThreeLineTableGenerator
"""

import sys
from pathlib import Path

import pandas as pd
from src.three_line_table_generator import ThreeLineTableGenerator


def _kunai_data() -> Path:
    """仓库 data 目录：向上找 kunai_paths.py，交给 data_dir()（尊重 KUNAI_DATA_DIR）。"""
    for p in Path(__file__).resolve().parents:
        if (p / "kunai_paths.py").is_file():
            if str(p) not in sys.path:
                sys.path.insert(0, str(p))
            from kunai_paths import data_dir
            return data_dir()
    return Path.cwd() / "data"


# Load your data
data = pd.read_csv(_kunai_data() / "structured" / "survival.csv")

# Specify grouping variable and variable types
# Group by chemotherapy treatment (0 = no, 1 = yes)
generator = ThreeLineTableGenerator(
    data=data,
    group_col="chemotherapy",  # Grouping variable
    continuous=["age", "BMI", "duration"],  # Continuous variables
    categorical=["gender", "result", "Tstage", "degree", "smoke", "drink"]  # Categorical variables
)

# Generate the table
table_df = generator.generate_table(show_pvalues=True)

# Display results
print("Three-line table:")
print(table_df)

# Save to file
table_df.to_excel("output/example_table1.xlsx", index=False)

# Generate visualizations
generator.visualize_distribution(output_dir="output")
