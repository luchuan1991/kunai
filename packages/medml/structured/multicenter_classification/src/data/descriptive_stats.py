"""
描述性统计分析
"""
import pandas as pd
import numpy as np

def descriptive_analysis(df: pd.DataFrame) -> pd.DataFrame:
    """生成描述性统计"""
    return df.describe()

def categorical_summary(df: pd.DataFrame, categorical_cols: list) -> pd.DataFrame:
    """分类变量总结"""
    summary = {}
    for col in categorical_cols:
        summary[col] = df[col].value_counts()
    return summary
