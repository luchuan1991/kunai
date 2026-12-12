"""Configuration settings for logistic regression analysis."""

from pathlib import Path


class Config:
    """Configuration class for logistic regression analysis."""

    # Confidence level for confidence intervals
    CONFIDENCE_LEVEL = 0.95

    # Critical p-value threshold for statistical significance
    SIGNIFICANCE_THRESHOLD = 0.05

    # Number of decimal places for rounding
    DECIMAL_PLACES = 3

    # Default directory paths
    PROJECT_ROOT = Path(__file__).parent.parent.parent.parent
    DATA_DIR = PROJECT_ROOT / "data" / "structured"

    # Default data file names
    DEFAULT_DATA_FILES = [
        "survival.csv",
        "clinical_data.csv",
        "patient_data.csv",
        "icc2.csv"
    ]

    # Default outcome variable names to try
    DEFAULT_OUTCOME_VARIABLES = [
        'result', 'outcome', 'event', 'response', 'chemotherapy',
        'survival', 'treatment_response', 'complication', 'readmission'
    ]

    # Default predictor variable types to consider
    NUMERIC_DTYPES = ['int64', 'float64', 'int32', 'float32']
    CATEGORICAL_DTYPES = ['object', 'category']

    # Plot settings
    FIGURE_SIZE = (10, 6)
    DPI = 300
    FONT_SIZE = 12
