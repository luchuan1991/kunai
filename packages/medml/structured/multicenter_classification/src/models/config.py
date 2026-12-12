from pathlib import Path

ROOT = Path(__file__).parents[3]

DATA_RAW       = ROOT / "data" / "raw"
DATA_PROCESSED = ROOT / "data" / "processed"
OUTPUT_TABLES  = ROOT / "output" / "tables"
OUTPUT_FIGURES = ROOT / "output" / "figures"

LABEL_COLUMN    = "label"
GROUP_COLUMN    = "group"
CONTINUOUS_COLS = ["age", "BMI", "duration"]
ALPHA           = 0.05
