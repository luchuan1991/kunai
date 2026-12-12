# # 🔍 特征筛选# > ICC一致性 → 方差阈值 → LASSO → XGBoost重要性 → 多层递进筛选
# 用真实影像组学特征（rad_features.csv 237×108）+ 真实二分类标签（label.csv）。

def _KP(value):
    """把历史 kunai 绝对路径重写为当前位置（data/imaging 可能已移出仓库）。找不到路径模块时原样返回。"""
    try:
        import sys as _sys
        from pathlib import Path as _Path
        _here = _Path(__file__).resolve()
        for _p in [_here, *_here.parents]:
            if (_p / "kunai_paths.py").is_file():
                if str(_p) not in _sys.path:
                    _sys.path.insert(0, str(_p))
                from kunai_paths import legacy_to_current
                return legacy_to_current(value)
    except Exception:
        pass
    return value

import pandas as pd
import numpy as np
from sklearn.feature_selection import VarianceThreshold, SelectFromModel
from sklearn.linear_model import LassoCV
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier

# 1. 加载真实影像组学特征矩阵 + 真实标签
features = pd.read_csv(_KP(r"E:/kunai/data/imaging/CT/rad_features.csv"))  # 237 × 108（ID + 107 特征）
labels = pd.read_csv(_KP(r"E:/kunai/data/clinical/label.csv"))              # ID + label（0/1）

df = features.merge(labels, on="ID")
X = df.drop(columns=["ID", "label"])
y = df["label"]
feature_names = X.columns
print(f"特征矩阵: {X.shape}（样本 {X.shape[0]}，特征 {X.shape[1]}）")
print(f"标签分布: {y.value_counts().sort_index().to_dict()}")

# 2. 方差阈值（模拟 ICC 一致性初筛：剔除近常数特征）
selector = VarianceThreshold(threshold=0.01)
X_filtered = selector.fit_transform(X)
kept = feature_names[selector.get_support()]
print(f"方差过滤后: {X_filtered.shape[1]} 特征")

# 3. LASSO（交叉验证选 α，稀疏化筛选）
#    组学特征量纲差异大（如 Energy=8e7 vs Entropy=3），先标准化再上 L1，否则
#    惩罚对小量纲特征不公平、α 路径失真（默认直接 fit 会选出 0 特征）。
X_scaled = StandardScaler().fit_transform(X_filtered)
lasso = LassoCV(cv=5, random_state=42, max_iter=5000).fit(X_scaled, y)
sel = SelectFromModel(lasso, prefit=True)
X_lasso = sel.transform(X_filtered)
lasso_names = kept[sel.get_support()]
print(f"LASSO 筛选后: {X_lasso.shape[1]} 特征 (alpha={lasso.alpha_:.4f})")

# 兜底：真实数据上若 LASSO 把全部系数压成 0，则回退到方差过滤后的全特征，
# 避免 xgboost 收到 0 列输入（"Data must has at least 1 column"）。
if X_lasso.shape[1] == 0:
    print("⚠️ LASSO 未选出特征，回退到方差过滤后的全特征")
    X_lasso, lasso_names = X_filtered, kept

# 4. XGBoost 重要性排序
xgb = XGBClassifier(n_estimators=100, random_state=42, eval_metric="logloss").fit(X_lasso, y)
importance = xgb.feature_importances_
top10 = np.argsort(importance)[::-1][:10]
print("\n【Top 10 XGBoost 重要性特征】")
for i in top10:
    print(f"  {lasso_names[i]:<45s} {importance[i]:.4f}")
