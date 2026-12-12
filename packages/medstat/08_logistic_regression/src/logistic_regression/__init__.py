"""
Logistic Regression Analysis Module.

This package provides tools for performing univariate and multivariate
logistic regression analysis with forest plots for visualization.
"""

from .config import Config
from .data_loader import load_data
from .forest_plot import plot as forest_plot
from .multivariate import fit as multivariate_fit
from .univariate import fit as univariate_fit
from .utils import fmt_ci, fmt_or, fmt_pvalue

__version__ = "1.0.0"
__author__ = "Clinical Statistics Team"
__all__ = [
    'load_data',
    'univariate_fit',
    'multivariate_fit',
    'forest_plot',
    'fmt_pvalue',
    'fmt_ci',
    'fmt_or',
    'Config'
]
