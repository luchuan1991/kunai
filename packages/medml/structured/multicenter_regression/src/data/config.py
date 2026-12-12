from pathlib import Path

ROOT = Path(__file__).parents[3]

DATA_RAW       = ROOT / "data" / "raw"
DATA_PROCESSED = ROOT / "data" / "processed"
OUTPUT_TABLES  = ROOT / "output" / "tables"
OUTPUT_FIGURES = ROOT / "output" / "figures"

ICC_THRESHOLD   = 0.75
LABEL_COLUMN    = "label"
GROUP_COLUMN    = "split"
TEST_SIZE       = 0.3
RANDOM_STATE    = 42
