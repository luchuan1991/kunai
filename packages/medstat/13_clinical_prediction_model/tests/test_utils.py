import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))

from clinical_prediction_model.utils import fmt_ci, fmt_pvalue


def test_fmt_pvalue_small():
    assert fmt_pvalue(0.0005) == "<0.001"


def test_fmt_pvalue_normal():
    assert fmt_pvalue(0.045) == "0.045"


def test_fmt_ci():
    assert fmt_ci(1.2, 3.4) == "1.200\u20133.400"
