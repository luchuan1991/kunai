# # 🤖 结构化数据机器学习建模# > 多模型比较 (SVM/RF/XGBoost/LightGBM/Logistic) + 5折交叉验证 + ROC曲线对比

import pandas as pd; import numpy as np
from sklearn.model_selection import train_test_split, StratifiedKFold, cross_val_score
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from xgboost import XGBClassifier
from lightgbm import LGBMClassifier
from sklearn.metrics import roc_auc_score, accuracy_score, f1_score, roc_curve
import matplotlib.pyplot as plt

# 生成演示数据
np.random.seed(42); n = 500
X = np.random.randn(n, 20)
y = (X[:,0]*1.5 + X[:,1]*0.8 + X[:,2]*0.5 + np.random.randn(n)*2 > 0).astype(int)
print(f"Sample size: {n}, Positive: {y.sum()} ({y.mean()*100:.1f}%)")

X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, stratify=y, random_state=42)
scaler = StandardScaler()
X_train_s = scaler.fit_transform(X_train)
X_test_s = scaler.transform(X_test)

# 定义模型 + 5折交叉验证
models = {
    'Logistic': LogisticRegression(max_iter=1000),
    'SVM (RBF)': SVC(kernel='rbf', probability=True),
    'Random Forest': RandomForestClassifier(n_estimators=200, max_depth=10),
    'XGBoost': XGBClassifier(n_estimators=200, max_depth=6, learning_rate=0.05, use_label_encoder=False, eval_metric='logloss'),
    'LightGBM': LGBMClassifier(n_estimators=200, max_depth=6, learning_rate=0.05, verbose=-1),
}

cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
results = []
for name, model in models.items():
    model.fit(X_train_s, y_train)
    y_prob = model.predict_proba(X_test_s)[:, 1]
    y_pred = model.predict(X_test_s)
    cv_scores = cross_val_score(model, X_train_s, y_train, cv=cv, scoring='roc_auc')
    results.append({
        'Model': name, 
        'AUC': roc_auc_score(y_test, y_prob),
        'CV AUC (mean)': cv_scores.mean(),
        'CV AUC (std)': cv_scores.std(),
        'Accuracy': accuracy_score(y_test, y_pred),
        'F1': f1_score(y_test, y_pred)
    })

results_df = pd.DataFrame(results).sort_values('AUC', ascending=False)
results_df.round(4)

# ROC曲线对比
fig, ax = plt.subplots(figsize=(8, 6))
colors = plt.cm.tab10(np.linspace(0, 1, len(models)))
for (name, model), c in zip(models.items(), colors):
    model.fit(X_train_s, y_train)
    y_prob = model.predict_proba(X_test_s)[:, 1]
    fpr, tpr, _ = roc_curve(y_test, y_prob)
    auc = roc_auc_score(y_test, y_prob)
    ax.plot(fpr, tpr, label=f'{name} (AUC={auc:.3f})', color=c, lw=2)
ax.plot([0,1],[0,1],'k--',alpha=0.3)
ax.set_xlabel('1 - Specificity'); ax.set_ylabel('Sensitivity')
ax.set_title('ROC Curves Comparison', fontweight='bold', fontsize=14)
ax.legend(loc='lower right'); ax.grid(alpha=0.3)
plt.tight_layout(); plt.show()

