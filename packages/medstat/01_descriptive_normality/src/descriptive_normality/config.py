"""
Configuration for descriptive_normality module

Contains default paths and settings for the analysis
"""
import os
from pathlib import Path


def _data_root():
    """数据根目录：KUNAI_DATA_DIR 优先，其次向上查找仓库根，最后回退当前目录。"""
    env = os.getenv("KUNAI_DATA_DIR", "").strip()
    if env:
        return env
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "kunai_paths.py").is_file():
            return str(parent / "data")
    for parent in here.parents:
        if (parent / "packages").is_dir() and (parent / "solutions").is_dir():
            return str(parent / "data")
    return str(Path.cwd() / "data")


# Define data and output paths
BASE_DIR = Path(__file__).parent.parent.parent
DATA_PATH = BASE_DIR / "data" / "processed"
RAW_DATA_PATH = BASE_DIR / "data" / "raw"
OUTPUT_PATH = BASE_DIR / "output"

# Clinical data paths
CLINICAL_DATA_PATH = Path(_data_root() + "/clinical/clinical.csv")

# Column names for different types of analysis
DEFAULT_NUMERIC_COLUMNS = [
    'age', 'bmi', 'height', 'weight', 'lab_value1', 'lab_value2'
]
DEFAULT_CATEGORICAL_COLUMNS = [
    'gender', 'race', 'smoking', 'treatment_group'
]

# Analysis parameters
ALPHA_LEVEL = 0.05  # Significance level for normality tests
SAMPLE_SIZE_THRESHOLD = 5000  # Threshold for switching from Shapiro-Wilk to KS
CONFIDENCE_LEVEL = 0.95

# Visualization settings
FIGURE_SIZE = (10, 6)
DPI = 300
COLOR_PALETTE = ['skyblue', 'lightcoral', 'lightgreen', 'gold', 'plum']
