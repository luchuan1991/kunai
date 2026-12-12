from pathlib import Path

ROOT = Path(__file__).parents[3]

DATA_RAW       = ROOT / "data" / "raw"
DATA_PROCESSED = ROOT / "data" / "processed"
OUTPUT_TABLES  = ROOT / "output" / "tables"
OUTPUT_FIGURES = ROOT / "output" / "figures"

LABEL_COLUMN  = "label"
GROUP_COLUMN  = "group"
METRICS       = ["AUC", "Accuracy", "Sensitivity", "Specificity"]
RESULTS_DIR   = ROOT / "output" / "tables"
