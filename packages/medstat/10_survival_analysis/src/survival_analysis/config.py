"""
Configuration for survival_analysis module
"""
from pathlib import Path

# Define data and output paths
BASE_DIR = Path(__file__).parent.parent.parent
DATA_PATH = BASE_DIR / "data" / "processed"
RAW_DATA_PATH = BASE_DIR / "data" / "raw"
OUTPUT_PATH = BASE_DIR / "output"

# Column names for different types of analysis
DURATION_COLUMN = "survival_time"
EVENT_COLUMN = "event"
GROUP_COLUMN = "treatment_group"

# Analysis parameters
ALPHA_LEVEL = 0.05  # Significance level
CONFIDENCE_LEVEL = 0.95
