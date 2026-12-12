import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))

from hypothesis_testing.utils import (
    fmt_mean_sd,
    fmt_median_iqr,
    fmt_pvalue,
    fmt_statistic,
)


def test_fmt_pvalue_small():
    assert fmt_pvalue(0.0005) == "<0.001"


def test_fmt_pvalue_normal():
    assert fmt_pvalue(0.045) == "0.045"


def test_fmt_pvalue_nan():
    assert fmt_pvalue(float("nan")) == "NA"


def test_fmt_pvalue_none():
    assert fmt_pvalue(None) == "NA"


def test_fmt_statistic():
    assert fmt_statistic(2.3456) == "2.346"
    assert fmt_statistic(None) == "NA"


def test_fmt_mean_sd():
    assert fmt_mean_sd(63.67, 27.29) == "63.67 (27.29)"


def test_fmt_median_iqr():
    assert fmt_median_iqr(60.85, 43.60, 78.20) == "60.85 [43.60-78.20]"
