"""
统计检验
"""
import pandas as pd
from scipy.stats import chi2_contingency


def statistical_significance_test(group1, group2, test_type="ttest"):
    """统计显著性检验"""
    if test_type == "ttest":
        from scipy.stats import ttest_ind
        return ttest_ind(group1, group2)
    elif test_type == "chi2":
        return chi2_contingency(pd.crosstab(group1, group2))
