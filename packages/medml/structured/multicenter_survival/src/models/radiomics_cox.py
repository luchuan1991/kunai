"""
Placeholder for radiomics Cox regression functions.
The original implementation depended on zkey_algo and has been moved to ML module.
This file maintains the directory structure.
"""
import warnings
from typing import Any, Optional


def extract_radiomics(data_dir: str) -> Optional[Any]:
    """
    Placeholder function for radiomics feature extraction.
    Original implementation was in ML module using zkey_algo.
    """
    warnings.warn(
        "Radiomics extraction functions have been moved to the ML module. "
        "See 2_machine_learning/imaging/multicenter_survival/src/models/radiomics_cox.py"
    )
    return None


def lasso_cox_select(features, label, group_col: str, train_group: str,
                     duration_col: str = "time", event_col: str = "event",
                     cv: int = 10):
    """
    Placeholder function for LASSO-Cox selection.
    Original implementation was in ML module using zkey_algo.
    """
    warnings.warn(
        "LASSO-Cox functions have been moved to the ML module. "
        "See 2_machine_learning/imaging/multicenter_survival/src/models/radiomics_cox.py"
    )
    return [], None


def score_and_evaluate(cph, features, label, group_col: str,
                       duration_col: str = "time", event_col: str = "event"):
    """
    Placeholder function for scoring and evaluation.
    Original implementation was in ML module using zkey_algo.
    """
    warnings.warn(
        "LASSO-Cox evaluation functions have been moved to the ML module. "
        "See 2_machine_learning/imaging/multicenter_survival/src/models/radiomics_cox.py"
    )
