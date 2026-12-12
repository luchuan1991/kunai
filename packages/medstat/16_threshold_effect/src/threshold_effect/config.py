"""
Configuration for threshold_effect module.

Holds default paths, column conventions, and significance levels for
piecewise (segmented) linear regression threshold-effect analysis.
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


# Base directories (module is self-contained under 16_threshold_effect/)
BASE_DIR = Path(__file__).parent.parent.parent
RAW_DATA_PATH = BASE_DIR / "data" / "raw"
OUTPUT_PATH = BASE_DIR / "output"
TABLE_OUTPUT = OUTPUT_PATH / "tables"
FIGURE_OUTPUT = OUTPUT_PATH / "figures"

# Default dataset shipped inside the module (copied from E:/kunai/data/clinical/)
DEFAULT_DATASET = RAW_DATA_PATH / "clinical.csv"

# Absolute fallback in the shared clinical data directory
CLINICAL_DATA_PATH = Path(_data_root() + "/clinical/clinical.csv")

# Significance thresholds
ALPHA = 0.05

# Piecewise-regression settings
N_CANDIDATES = 100                # number of candidate breakpoints to scan
CANDIDATE_LOW_PCT = 5             # candidate range lower percentile
CANDIDATE_HIGH_PCT = 95           # candidate range upper percentile

# Visualization settings
FIGURE_SIZE = (10, 6)
DPI = 300
COLOR_PALETTE = ["#4C72B0", "#DD8452", "#55A868", "#C44E52", "#8172B3"]
