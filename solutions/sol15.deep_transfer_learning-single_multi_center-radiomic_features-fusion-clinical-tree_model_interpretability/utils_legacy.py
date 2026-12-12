"""
Utils for sol15: Tree model interpretability — feature importance, tree visualization,
and LR formula printing for XGBoost, LightGBM, and sklearn models.
"""

def _KP(value):
    """把历史 kunai 绝对路径重写为当前仓库根下的路径。

    自包含实现：向上查找 kunai_paths.py 并委托其 legacy_to_current。
    找不到时原样返回，不改变原有行为。
    """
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

import os

import joblib
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from config import get_param  # unified config loader

# ===== Part 6, Step 2: Machine learning model interpretability =====

def run_ml_interpretability(model_dir='models', save_dir='img'):
    """
    Load trained ML models and generate feature importance plots and tree visualizations.
    Supports sklearn tree models, XGBoost, and LightGBM.
    """
    os.makedirs(save_dir, exist_ok=True)

    model_files = [f for f in os.listdir(model_dir) if f.endswith('.pkl')]
    print(f"Found {len(model_files)} model files")

    for model_file in model_files:
        model_path = os.path.join(model_dir, model_file)
        model_name = model_file.replace('.pkl', '')
        try:
            model = joblib.load(model_path)
        except Exception as e:
            print(f"Failed to load {model_file}: {e}")
            continue

        model_type = type(model).__name__
        print(f"\nModel: {model_name} ({model_type})")

        # Feature importance for tree-based models
        if hasattr(model, 'feature_importances_'):
            importances = model.feature_importances_
            feature_names = getattr(model, 'feature_names_in_', [f'f{i}' for i in range(len(importances))])
            feat_imp = pd.DataFrame({'feature': feature_names, 'importance': importances})
            feat_imp = feat_imp.sort_values('importance', ascending=True)

            plt.figure(figsize=(10, max(6, len(feat_imp) * 0.3)))
            plt.barh(feat_imp['feature'], feat_imp['importance'])
            plt.title(f'{model_name} Feature Importance')
            plt.tight_layout()
            plt.savefig(os.path.join(save_dir, f'{model_name}_feature_importance.svg'), bbox_inches='tight')
            plt.show()

        # XGBoost tree plot
        if 'XGB' in model_type or 'xgb' in model_type.lower():
            try:
                import xgboost as xgb
                xgb.plot_tree(model, num_trees=0)
                plt.title(f'{model_name} XGBoost Tree')
                plt.savefig(os.path.join(save_dir, f'{model_name}_tree.svg'), bbox_inches='tight')
                plt.show()
            except Exception as e:
                print(f"XGB plot_tree failed: {e}")

        # LightGBM tree plot
        if 'LGBM' in model_type or 'lgbm' in model_type.lower() or 'LightGBM' in model_type:
            try:
                import lightgbm as lgb
                lgb.plot_tree(model, tree_index=0)
                plt.title(f'{model_name} LightGBM Tree')
                plt.savefig(os.path.join(save_dir, f'{model_name}_tree.svg'), bbox_inches='tight')
                plt.show()
            except Exception as e:
                print(f"LGB plot_tree failed: {e}")

        # Logistic Regression formula
        if 'LogisticRegression' in model_type or model_type == 'LR':
            if hasattr(model, 'coef_') and hasattr(model, 'intercept_'):
                feature_names = getattr(model, 'feature_names_in_', [f'f{i}' for i in range(model.coef_.shape[1])])
                coefs = model.coef_[0]
                intercept = model.intercept_[0]
                formula_parts = [f"{coef:+.6f} * {fname}" for fname, coef in zip(feature_names, coefs)
                                  if abs(coef) > 1e-10]
                formula = f"logit(p) = {intercept:.6f} " + " ".join(formula_parts)
                print(f"LR Formula: {formula}")
                with open(os.path.join(save_dir, f'{model_name}_formula.txt'), 'w') as f:
                    f.write(formula)

if __name__ == '__main__':
    run_ml_interpretability()

# ============================================================
# Part1. Step2. 提取深度学习特征.py
# ============================================================

#### OKT-convert2jpg

#### OKT-convert2jpg

#### 获取数据

# 目录模式
mydir = _KP('E:/kunai/data/imaging/CT/images')
# mydir = r'/home/user/Project/ZkeyDS/CT/full'
directory = os.path.expanduser(mydir)
test_samples = [os.path.join(directory, p) for p in os.listdir(directory) if p.endswith('.png') or p.endswith('.jpg')]

# 文件模式
# test_file = ''
# with open(test_file) as f:
#     test_samples = [l.strip() for l in f.readlines()]

# 自定义模式
# test_sampleses = ['path2jpg']
test_samples

#### 获取数据

from utils.comp2 import extract, init_from_zkey, print_feature_hook, reg_hook_on_module

model_name = 'googlenet'
# model, transformer, device = init_from_model(model_name=model_name)
model, transformer, device = init_from_zkey(r'models/dl/4/resnet18/viz')
for n, m in model.named_modules():
    print('Feature name:', n, "|| Module:", m)

#### 提取特征

from functools import partial

feature_name = 'avgpool'
with open('feature.csv', 'w') as outfile:
    hook = partial(print_feature_hook, fp=outfile)
    find_num = reg_hook_on_module(feature_name, model, hook)
    results = extract(test_samples, model, transformer, device, fp=outfile)

#### 特征读取

features = pd.read_csv('feature.csv', header=None)
features.columns=['ID'] + list(features.columns[1:])
features.head()

from utils.comp1 import compress_df_feature

cm_features = compress_df_feature(features=features, dim=64, prefix='DL_', not_compress='ID')
cm_features.to_csv('compress_features.csv', header=True, index=False)

#### 特征读取

# ============================================================
# Part3. Step2. DL.py
# ============================================================
import os

from IPython.display import display

os.environ['KMP_DUPLICATE_LIB_OK'] = 'TRUE'

import pandas as pd

os.makedirs('img', exist_ok=True)
os.makedirs('results', exist_ok=True)
os.makedirs('features', exist_ok=True)
# 设置数据目录
# label_file = r'你自己数据的路径'
feature_file = r'features/compress_features.csv'
# 对应的标签文件
# label_file = r'你自己标注数据的文件地址'
label_file = r'split_info/label-RND-4.csv'
# 读取标签数据列名
labels = ['label']

feature_data = pd.read_csv(feature_file)
display(feature_data)
label_data = pd.read_csv(label_file)
label_data.head()

from zkey_algo.custom.utils import print_join_info

# 删掉ID这一列。
print_join_info(feature_data, label_data)
combined_data = pd.merge(feature_data, label_data, on=['ID'], how='inner')
ids = combined_data['ID']
combined_data = combined_data.drop(['ID'], axis=1)
print(combined_data[labels].value_counts())
combined_data.columns

combined_data.describe()

from utils.comp1 import normalize_df

data = normalize_df(combined_data, not_norm=labels, group='group')
data = data.dropna(axis=1)
data.describe()

pearson_corr = data[data['group'] == 'train'][[c for c in data.columns if c not in labels]].corr('pearson')
# kendall_corr = data[[c for c in data.columns if c not in labels]].corr('kendall')
# spearman_corr = data[[c for c in data.columns if c not in labels]].corr('spearman')

import seaborn as sns
from utils.comp1 import draw_matrix

if combined_data.shape[1] < 100:
    plt.figure(figsize=(50.0, 40.0))
    # 选择可视化的相关系数
    draw_matrix(pearson_corr, annot=True, cmap='YlGnBu', cbar=False)
    plt.savefig('img/feature_corr.svg', bbox_inches = 'tight')

import matplotlib.pyplot as plt

if combined_data.shape[1] < 100:
    pp = sns.clustermap(pearson_corr, linewidths=.5, figsize=(50.0, 40.0), cmap='YlGnBu')
    plt.setp(pp.ax_heatmap.get_yticklabels(), rotation=0)
    plt.savefig('img/feature_cluster.svg', bbox_inches = 'tight')

from utils.comp1 import select_feature

sel_feature = select_feature(pearson_corr, threshold=0.9, topn=32, verbose=False)

sel_feature = sel_feature + labels + ['group']
sel_feature

sel_data = data[sel_feature]
sel_data.describe()

import utils as okcomp

n_classes = 2
train_data = sel_data[(sel_data['group'] == 'train')]
train_ids = ids[train_data.index]
train_data = train_data.reset_index()
train_data = train_data.drop('index', axis=1)
y_data = train_data[labels]
X_data = train_data.drop(labels + ['group'], axis=1)

test_data = sel_data[sel_data['group'] != 'train']
test_ids = ids[test_data.index]
test_data = test_data.reset_index()
test_data = test_data.drop('index', axis=1)
y_test_data = test_data[labels]
X_test_data = test_data.drop(labels + ['group'], axis=1)

y_all_data = sel_data[labels]
X_all_data = sel_data.drop(labels + ['group'], axis=1)

column_names = X_data.columns
print(f"训练集样本数：{X_data.shape}, 验证集样本数：{X_test_data.shape}")

alpha = okcomp.comp1.lasso_cv_coefs(X_data, y_data, column_names=None, alpha_logmin=-3)
plt.savefig('img/feature_lasso.svg', bbox_inches = 'tight')

okcomp.comp1.lasso_cv_efficiency(X_data, y_data, points=50, alpha_logmin=-3)
plt.savefig('img/feature_mse_label.svg', bbox_inches = 'tight')

from sklearn import linear_model

models = []
for label in labels:
    clf = linear_model.Lasso(alpha=alpha)
    clf.fit(X_data, y_data[label])
    models.append(clf)

COEF_THRESHOLD = 1e-8 # 筛选的特征阈值
scores = []
selected_features = []
for label, model in zip(labels, models):
    feat_coef = [(feat_name, coef) for feat_name, coef in zip(column_names, model.coef_)
                 if COEF_THRESHOLD is None or abs(coef) > COEF_THRESHOLD]
    selected_features.append([feat for feat, _ in feat_coef])
    formula = ' '.join([f"{coef:+.6f} * {feat_name}" for feat_name, coef in feat_coef])
    score = f"{label} = {model.intercept_} {'+' if formula[0] != '-' else ''} {formula}"
    scores.append(score)

print(scores[0])

feat_coef = sorted(feat_coef, key=lambda x: x[1])
feat_coef_df = pd.DataFrame(feat_coef, columns=['feature_name', 'Coefficients'])
feat_coef_df.plot(x='feature_name', y='Coefficients', kind='barh')

plt.savefig('img/feature_weights.svg', bbox_inches = 'tight')

X_data = X_data[selected_features[0]]
X_test_data = X_test_data[selected_features[0]]
X_data.columns

model_names = ['SVM', 'KNN', 'RandomForest', 'ExtraTrees', 'XGBoost', 'LightGBM', 'NaiveBayes', 'AdaBoost', 'GradientBoosting', 'LR', 'MLP']
models = okcomp.comp1.create_clf_model(model_names)
model_names = list(models.keys())

import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns
from sklearn.metrics import roc_auc_score

# 随机使用n_trails次数据划分，找到最好的一次划分方法，并且保存在results中。
results = okcomp.comp1.get_bst_split(X_data, y_data, models, test_size=0.5, metric_fn=roc_auc_score, n_trails=2, cv=True, random_state=0)
_, (X_train_sel, X_test_sel, y_train_sel, y_test_sel) = results['results'][results['max_idx']]
X_train_sel, X_test_sel, y_train_sel, y_test_sel = X_data, X_test_data, y_data, y_test_data
trails, _ = zip(*results['results'])
cv_results = pd.DataFrame(trails, columns=model_names)
# 可视化每个模型在不同的数据划分中的效果。
sns.boxplot(data=cv_results)
plt.ylabel('AUC %')
plt.xlabel('Model Nmae')
plt.savefig('img/model_cv.svg', bbox_inches = 'tight')

from utils.comp1 import plot_feature_importance

targets = []
os.makedirs('models', exist_ok=True)
for l in labels:
    new_models = list(okcomp.comp1.create_clf_model(model_names).values())
    for mn, m in zip(model_names, new_models):
        X_train_smote, y_train_smote = X_train_sel, y_train_sel
        # 取消下一行的注释可以使用Smote进行采样，解决样本不均衡的问题。
#         X_train_smote, y_train_smote = smote_resample(X_train_sel, y_train_sel)
        m.fit(X_train_smote, y_train_smote[l])
        # 保存训练的模型
        joblib.dump(m, f'models/DL_{mn}_{l}.pkl')
        # 输出模型特征重要性，只针对高级树模型有用
        plot_feature_importance(m, selected_features[0], save_dir='img')

#         plot_learning_curve(m, X_train_sel, y_train_sel, title=f'Learning Curve {mn}')
#         plt.savefig(f"img/Rad_{mn}_learning_curve.svg", bbox_inches='tight')
        plt.show()
    targets.append(new_models)

from utils.metrics import analysis_pred_binary

predictions = [[(model.predict(X_train_sel), model.predict(X_test_sel))
                for model in target] for label, target in zip(labels, targets)]
pred_scores = [[(model.predict_proba(X_train_sel), model.predict_proba(X_test_sel))
                for model in target] for label, target in zip(labels, targets)]

metric = []
pred_sel_idx = []
for label, prediction, scores in zip(labels, predictions, pred_scores):
    pred_sel_idx_label = []
    for mname, (train_pred, test_pred), (train_score, test_score) in zip(model_names, prediction, scores):
        # 计算训练集指数
        acc, auc, ci, tpr, tnr, ppv, npv, precision, recall, f1, thres = analysis_pred_binary(y_train_sel[label],
                                                                                              train_score[:, 1])
        ci = f"{ci[0]:.4f} - {ci[1]:.4f}"
        metric.append((mname, acc, auc, ci, tpr, tnr, ppv, npv, precision, recall, f1, thres, f"{label}-train"))

        # 计算验证集指标
        acc, auc, ci, tpr, tnr, ppv, npv, precision, recall, f1, thres = analysis_pred_binary(y_test_sel[label],
                                                                                              test_score[:, 1])
        ci = f"{ci[0]:.4f} - {ci[1]:.4f}"
        metric.append((mname, acc, auc, ci, tpr, tnr, ppv, npv, precision, recall, f1, thres, f"{label}-test"))
        # 计算thres对应的sel idx
        pred_sel_idx_label.append(np.logical_or(test_score[:, 0] >= thres, test_score[:, 1] >= thres))

    pred_sel_idx.append(pred_sel_idx_label)
metric = pd.DataFrame(metric, index=None, columns=['model_name', 'Accuracy', 'AUC', '95% CI',
                                                   'Sensitivity', 'Specificity',
                                                   'PPV', 'NPV', 'Precision', 'Recall', 'F1',
                                                   'Threshold', 'Task'])
metric

import seaborn as sns

plt.figure(figsize=(10, 10))
plt.subplot(211)
sns.barplot(x='model_name', y='Accuracy', data=metric, hue='Task')
plt.subplot(212)
sns.lineplot(x='model_name', y='Accuracy', data=metric, hue='Task')
plt.savefig('img/model_acc.svg', bbox_inches = 'tight')

sel_model = model_names

for sm in sel_model:
    if sm in model_names:
        sel_model_idx = model_names.index(sm)

        # Plot all ROC curves
        plt.figure(figsize=(8, 8))
        for pred_score, label in zip(pred_scores, labels):
            okcomp.comp1.draw_roc([np.array(y_train_sel[label]), np.array(y_test_sel[label])],
                                  pred_score[sel_model_idx],
                                  labels=['Train', 'Test'], title=f"Model: {sm}")
            plt.savefig(f'img/model_{sm}_roc.svg', bbox_inches = 'tight')

sel_model = model_names

for pred_score, label in zip(pred_scores, labels):
    pred_test_scores = []
    for sm in sel_model:
        if sm in model_names:
            sel_model_idx = model_names.index(sm)
            pred_test_scores.append(pred_score[sel_model_idx][1])
    okcomp.comp1.draw_roc([np.array(y_test_sel[label])] * len(pred_test_scores),
                          pred_test_scores,
                          labels=sel_model, title="Model AUC")
    plt.savefig('img/model_roc.svg', bbox_inches = 'tight')


for pred_score, label in zip(pred_scores, labels):
    pred_test_scores = []
    for sm in sel_model:
        if sm in model_names:
            sel_model_idx = model_names.index(sm)
            okcomp.comp1.plot_DCA(pred_score[sel_model_idx][1][:,1], np.array(y_test_sel[label]),
                                  title=f'Rad Model {sm} DCA')
            plt.savefig(f'img/model_{sm}_dca.svg', bbox_inches = 'tight')

# 设置绘制参数
sel_model = model_names
c_matrix = {}

for sm in sel_model:
    if sm in model_names:
        sel_model_idx = model_names.index(sm)
        for idx, label in enumerate(labels):
            cm = okcomp.comp1.calc_confusion_matrix(predictions[idx][sel_model_idx][-1], y_test_sel[label],
#                                                     sel_idx = pred_sel_idx[idx][sel_model_idx],
                                                    class_mapping={1:'1', 0:'0'}, num_classes=2)
            c_matrix[label] = cm
            plt.figure(figsize=(5, 4))
            plt.title(f'Rad Model:{sm}')
            okcomp.comp1.draw_matrix(cm, norm=False, annot=True, cmap='Blues', fmt='.3g')
            plt.savefig(f'img/model_{sm}_cm.svg', bbox_inches = 'tight')

sel_model = model_names
c_matrix = {}

for sm in sel_model:
    if sm in model_names:
        sel_model_idx = model_names.index(sm)
        for idx, label in enumerate(labels):
            okcomp.comp1.draw_predict_score(pred_scores[idx][sel_model_idx][-1], y_test_sel[label])
            plt.title(f'{sm} sample predict score')
            plt.legend(labels=["label=0","label=1"],loc="lower right")
            plt.savefig(f'img/model_{sm}_sample_dis.svg', bbox_inches = 'tight')
            plt.show()

import os

import numpy as np

os.makedirs('results', exist_ok=True)
sel_model = sel_model

for idx, label in enumerate(labels):
    for sm in sel_model:
        if sm in model_names:
            sel_model_idx = model_names.index(sm)
            target = targets[idx][sel_model_idx]
            # 预测训练集和测试集数据。
            train_indexes = np.reshape(np.array(train_ids), (-1, 1)).astype(str)
            test_indexes = np.reshape(np.array(test_ids), (-1, 1)).astype(str)
            y_train_pred_scores = target.predict_proba(X_train_sel)
            y_test_pred_scores = target.predict_proba(X_test_sel)
            columns = ['ID'] + [f"{label}-{i}"for i in range(y_test_pred_scores.shape[1])]
            # 保存预测的训练集和测试集结果
            result_train = pd.DataFrame(np.concatenate([train_indexes, y_train_pred_scores], axis=1), columns=columns)
            result_train.to_csv(f'results/DL_{sm}_train.csv', index=False)
            result_test = pd.DataFrame(np.concatenate([test_indexes, y_test_pred_scores], axis=1), columns=columns)
            result_test.to_csv(f'results/DL_{sm}_test.csv', index=False)

# ============================================================
# Part6. Step2. 机器学习算法可解释性.py
# ============================================================
import os

import joblib
import lightgbm as lgb
import matplotlib.pyplot as plt
import pandas as pd
import xgboost as xgb
from utils.comp1 import plot_feature_importance

init_CN()
COEF_THRESHOLD = 1e-6

save_dir = get_param('save_dir', 'viz')
os.makedirs(save_dir, exist_ok=True)
model_root = get_param('viz_model_root', None)
os.environ['PATH'] += ';' + os.path.join(os.environ['ZKEY_HOME'], r'zkey_envs\Library\graphviz')
for pkl in os.listdir(model_root):
    try:
        model = joblib.load(os.path.join(model_root, pkl))
        save_name = os.path.splitext(pkl)[0]
        print(model.__class__.__name__, "，模型位置：", pkl)
        if 'xgboost' in pkl.lower():
            plot_feature_importance(model, feature_names=list(model.get_booster().get_score().keys()), show=False)
            plt.savefig(os.path.join(save_dir, f"{save_name}_fimp.svg"), bbox_inches='tight')
            xgb.plot_tree(model, save_name=os.path.join(save_dir, save_name))
        elif 'lightgbm' in pkl.lower():
            plot_feature_importance(model, feature_names=model.feature_name_, show=False)
            plt.savefig(os.path.join(save_dir, f"{save_name}_fimp.svg"), bbox_inches='tight')
            lgb.plot_tree(model, orientation='vertical', save_name=os.path.join(save_dir, save_name), dpi=300)
        elif 'lr' in pkl.lower():
            feature_names = list(model.feature_names_in_)
            feat_coef = [(feat_name, coef) for feat_name, coef in zip(feature_names, model.coef_[0])
                         if COEF_THRESHOLD is None or abs(coef) > COEF_THRESHOLD]
            formula = ' '.join([f"{coef:+.6f} * {feat_name}" for feat_name, coef in feat_coef])
            score = f"label = {model.intercept_[0]} {'+' if formula[0] != '-' else ''} {formula}"
            print(score)
        else:
            r = plot_feature_importance(model, feature_names=list(model.feature_names_in_), show=False)
            if r:
                plt.savefig(os.path.join(save_dir, f"{save_name}_fimp.svg"), bbox_inches='tight')
        plt.show()
    except Exception as e:
        import traceback
        traceback.print_exc()
        print(f"可视化{model.__class__.__name__}遇到:{e}")

