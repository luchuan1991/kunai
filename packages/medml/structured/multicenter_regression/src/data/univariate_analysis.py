"""
单变量分析
"""
import pandas as pd
from scipy.stats import ttest_ind, chi2_contingency

def univariate_analysis(df: pd.DataFrame, target_col: str):
    """单变量分析"""
    results = {}
    for col in df.columns:
        if col != target_col:
            if df[col].dtype in ['int64', 'float64']:
                # 连续变量 t检验
                pass
            else:
                # 分类变量卡方检验
                pass
    return results
