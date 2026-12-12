from pathlib import Path

ROOT = Path(__file__).parents[3]

DATA_RAW       = ROOT / "data" / "raw"
DATA_PROCESSED = ROOT / "data" / "processed"
OUTPUT_TABLES  = ROOT / "output" / "tables"
OUTPUT_FIGURES = ROOT / "output" / "figures"

DURATION_COLUMN = "duration"
EVENT_COLUMN    = "result"
SURV_TIMES      = [36, 60]
SURV_LABELS     = ["3-year Survival", "5-year Survival"]
