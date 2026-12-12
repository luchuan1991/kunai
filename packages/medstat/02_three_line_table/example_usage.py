#!/usr/bin/env python3
"""
Example usage of ThreeLineTableGenerator
"""

import pandas as pd
from src.three_line_table_generator import ThreeLineTableGenerator

# Load your data
data = pd.read_csv("E:/kunai/data/structured/survival.csv")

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
