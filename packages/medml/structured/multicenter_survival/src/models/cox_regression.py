"""
Cox回归分析
"""
from lifelines import CoxPHFitter


def cox_regression_analysis(data, duration_col, event_col, covariates):
    """Cox回归分析"""
    cph = CoxPHFitter()
    cph.fit(data, duration_col=duration_col, event_col=event_col)
    return cph
