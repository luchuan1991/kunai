# # Comp2 结构化数据## 主要适配于临床数据以及各种组学和模态提取的结构化数据建模和刻画。典型的应用场景探究rad_score最终临床诊断的作用。## ## Zkey步骤## 1. 数据校验，检查数据格式是否正确。# 3. 查看一些统计信息，检查数据时候存在异常点。# 4. 正则化，将数据变化到服从 N~(0, 1)。# 5. 通过相关系数，例如spearman、person等筛选出特征。# 6. 构建训练集和测试集，这里使用的是随机划分，正常多中心验证，需要大家根据自己的场景构建两份数据。# 7. 通过Lasso筛选特征，选取其中的非0项作为后续模型的特征。# 8. 使用机器学习算法，例如LR、SVM、RF等进行任务学习。# 9. 模型结果可视化，例如AUC、ROC曲线，混淆矩阵等。

import os

from IPython.display import display

os.environ['KMP_DUPLICATE_LIB_OK'] = 'TRUE'
import pandas as pd
from zkey_algo import get_param_in_cwd

task_type = 'DLR'
group_info = get_param_in_cwd('dataset_column')
os.makedirs('img', exist_ok=True)
os.makedirs('results', exist_ok=True)
os.makedirs('features', exist_ok=True)
# 设置数据目录
feature_file = get_param_in_cwd('combined_feature_file')
# 对应的标签文件
# label_file = r'你自己标注数据的文件地址'
label_file = get_param_in_cwd('label_file')
# 读取标签数据列名
labels = ['label']

# ## 读取数据## 数据以csv格式进行存储，这里如果是其他格式，可以使用自定义函数读取出每个样本的结果。## 要求label_data为一个`DataFrame`格式，包括ID列以及后续的labels列，可以是多列，支持Multi-Task。

from zkey_algo.custom.utils import print_join_info

label_data = pd.read_csv(label_file)
if feature_file is not None:
    feature_data = pd.read_csv(feature_file)
    display(feature_data)
else:
    dl_feature = pd.read_csv(get_param_in_cwd('dl_feature_file'), converters={'ID': lambda x: x.replace('.npy', '.nii.gz')})
    rad_feature = pd.read_csv(get_param_in_cwd('rad_feature_file'))
    print_join_info(dl_feature, rad_feature)
    feature_data = pd.merge(dl_feature, rad_feature, on='ID', how='inner')
feature_data

# ## 特征拼接 ## 将标注数据`label_data`与`rad_data`进行合并，得到训练数据。## **注意：需要删掉ID这一列**

from zkey_algo.custom.utils import print_join_info

# 删掉ID这一列。
print_join_info(feature_data, label_data)
combined_data = pd.merge(feature_data, label_data, on=['ID'], how='inner')
ids = combined_data['ID']
combined_data = combined_data.drop(['ID'], axis=1)
print(combined_data[labels].value_counts())
combined_data.columns

# ## 获取到数据的统计信息## 1. count，统计样本个数。# 2. mean、std, 对应特征的均值、方差# 3. min, 25%, 50%, 75%, max，对应特征的最小值，25,50,75分位数，最大值。

combined_data.describe()

# ## 正则化## `normalize_df` 为zkey中正则化的API，将数据变化到0均值1方差。正则化的方法为## $column = \frac{column - mean}{std}$

from zkey_algo.custom.components.comp1 import normalize_df

data = normalize_df(combined_data, not_norm=labels, group='group')
data = data.dropna(axis=1)
data.describe()

# ### 相关系数## 计算相关系数的方法有3种可供选择# 1. pearson （皮尔逊相关系数）: standard correlation coefficient## 2. kendall (肯德尔相关性系数) : Kendall Tau correlation coefficient## 3. spearman (斯皮尔曼相关性系数): Spearman rank correlation## 三种相关系数参考：https://blog.csdn.net/zmqsdu9001/article/details/82840332

pearson_corr = data[data['group'] == 'train'][[c for c in data.columns if c not in labels and c != group_info]].corr('pearson')
# kendall_corr = data[[c for c in data.columns if c not in labels]].corr('kendall')
# spearman_corr = data[[c for c in data.columns if c not in labels]].corr('spearman')

# ### 相关系数可视化## 通过修改变量名，可以可视化不同相关系数下的相关矩阵。## **注意**：当特征特别多的时候（大于100），尽量不要可视化，否则运行时间会特别长。

import matplotlib.pyplot as plt
import seaborn as sns
from zkey_algo.custom.components.comp1 import draw_matrix

if combined_data.shape[1] < 100:
    plt.figure(figsize=(50.0, 40.0))
    # 选择可视化的相关系数
    draw_matrix(pearson_corr, annot=True, cmap='YlGnBu', cbar=False)
    plt.savefig(f'img/{task_type}_feature_corr.svg', bbox_inches = 'tight')

# ### 聚类分析## 通过修改变量名，可以可视化不同相关系数下的相聚类分析矩阵。## 注意：当特征特别多的时候（大于100），尽量不要可视化，否则运行时间会特别长。

import matplotlib.pyplot as plt

if combined_data.shape[1] < 100:
    pp = sns.clustermap(pearson_corr, linewidths=.5, figsize=(50.0, 40.0), cmap='YlGnBu')
    plt.setp(pp.ax_heatmap.get_yticklabels(), rotation=0)
    plt.savefig(f'img/{task_type}_feature_cluster.svg', bbox_inches = 'tight')

# ### 特征筛选 -- 相关系数## 根据相关系数，对于相关性比较高的特征（一般文献取corr>0.9），两者保留其一。## ```python# def select_feature(corr, threshold: float = 0.9, keep: int = 1, topn=10, verbose=False):#     """#     * corr, 相关系数矩阵。#     * threshold，筛选的相关系数的阈值，大于阈值的两者保留其一（可以根据keep修改，可以是其二...）。默认阈值为0.9#     * keep，可以选择大于相关系数，保留几个，默认只保留一个。#     * topn, 每次去掉多少重复特征。#     * verbose，是否打印日志#     """# ```

from zkey_algo.custom.components.comp1 import select_feature, select_feature_mrmr

sel_feature = select_feature(pearson_corr, threshold=0.9, topn=256, verbose=False)
mrmr_sel_feature_num = get_param_in_cwd('mrmr_sel_feature_num')
if mrmr_sel_feature_num is not None:
    sel_feature = select_feature_mrmr(data[data['group'] == 'train'][sel_feature + labels], num_features=mrmr_sel_feature_num)
sel_feature = sel_feature + labels + [group_info]
sel_feature

# ### 过滤特征## 通过`sel_feature`过滤出筛选出来的特征。

sel_data = data[sel_feature]
sel_data.describe()

# ## 构建数据## 将样本的训练数据X与监督信息y分离出来，并且对训练数据进行划分，一般的划分原则为80%-20%

import numpy as np
import zkey_algo.custom.components as okcomp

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

# ### Lasso## 初始化Lasso模型，alpha为惩罚系数。具体的参数文档可以参考：[文档](https://scikit-learn.org/stable/modules/generated/sklearn.linear_model.Lasso.html?highlight=lasso#sklearn.linear_model.Lasso)## ### 交叉验证## 不同Lambda下的，特征的的权重大小。# ```python# def lasso_cv_coefs(X_data, y_data, points=50, column_names: List[str] = None, **kwargs):#     """##     Args:#         X_data: 训练数据#         y_data: 监督数据#         points: 打印多少个点。默认50#         column_names: 列名，默认为None，当选择的数据很多的时候，建议不要添加此参数#         **kwargs: 其他用于打印控制的参数。##     """#  ```

alpha = okcomp.comp1.lasso_cv_coefs(X_data, y_data, column_names=None, alpha_logmin=-3, ensure_lastn=-25)
plt.savefig(f'img/{task_type}_feature_lasso.svg', bbox_inches = 'tight')

# ### 模型效能## ```python# def lasso_cv_efficiency(X_data, y_data, points=50, **kwargs):#     """##     Args:#         Xdata: 训练数据#         ydata: 测试数据#         points: 打印的数据密度#         **kwargs: 其他的图像样式#             # 数据点标记, fmt="o"#             # 数据点大小, ms=3#             # 数据点颜色, mfc="r"#             # 数据点边缘颜色, mec="r"#             # 误差棒颜色, ecolor="b"#             # 误差棒线宽, elinewidth=2#             # 误差棒边界线长度, capsize=2#             # 误差棒边界厚度, capthick=1#     Returns:#     """#  ```

okcomp.comp1.lasso_cv_efficiency(X_data, y_data, points=50, alpha_logmin=-3, ensure_lastn=-25)
plt.savefig(f'img/{task_type}_feature_mse_label.svg', bbox_inches = 'tight')

# ### 惩罚系数## 使用交叉验证的惩罚系数作为模型训练的基础。

from sklearn import linear_model

models = []
for label in labels:
    clf = linear_model.Lasso(alpha=alpha)
    clf.fit(X_data, y_data[label])
    models.append(clf)

# ### 特征筛选## 筛选出其中coef > 0的特征。并且打印出相应的公式。

COEF_THRESHOLD = 1e-8 # 筛选的特征阈值
scores = []
selected_features = []
for label, model in zip(labels, models):
    feat_coef = [(feat_name, coef) for feat_name, coef in zip(column_names, model.coef_)
                 if COEF_THRESHOLD is None or abs(coef) > COEF_THRESHOLD]
    if not feat_coef:
        feat_coef = list(zip(column_names, model.coef_))
    selected_features.append([feat for feat, _ in feat_coef])
    formula = ' '.join([f"{coef:+.6f} * {feat_name}" for feat_name, coef in feat_coef])
    score = f"{label} = {model.intercept_} {'+' if formula[0] != '-' else ''} {formula}"
    scores.append(score)

print(scores[0])

# ### 特征权重

feat_coef = sorted(feat_coef, key=lambda x: x[1])
feat_coef_df = pd.DataFrame(feat_coef, columns=['feature_name', 'Coefficients'])
feat_coef_df.plot(x='feature_name', y='Coefficients', kind='barh')

plt.savefig(f'img/{task_type}_feature_weights.svg', bbox_inches = 'tight')

# ### 进一步筛选特征## 使用Lasso筛选出来的Coefficients比较高的特征作为训练数据。

X_data = X_data[selected_features[0]]
X_test_data = X_test_data[selected_features[0]]
X_data.columns

# ## 模型筛选## 根据筛选出来的数据，做模型的初步选择。当前主要使用到的是Zkey中的## 1. SVM，支持向量机，引用参考。# 2. KNN，K紧邻，引用参考。# 3. Decision Tree，决策树，引用参考。# 4. Random Forests, 随机森林，引用参考。# 5. XGBoost, bosting方法。引用参考。# 6. LightGBM, bosting方法，引用参考。

model_names = get_param_in_cwd('ml_models')
models = okcomp.comp1.create_clf_model_none_overfit(model_names)
model_names = list(models.keys())

# ### 交叉验证## `n_trails`指定随机次数，每次采用的是80%训练，随机20%进行测试，找到最好的模型，以及对应的最好的数据划分。## ```python# def get_bst_split(X_data: pd.DataFrame, y_data: pd.DataFrame,#             models: dict, test_size=0.2, metric_fn=accuracy_score, n_trails=10,#             cv: bool = False, shuffle: bool = False, metric_cut_off: float = None, random_state=None):#     """#     寻找数据集中最好的数据划分。#     Args:#         X_data: 训练数据#         y_data: 监督数据#         models: 模型名称，Dict类型、#         test_size: 测试集比例#         metric_fn: 评价模型好坏的函数，默认准确率，可选roc_auc_score。#         n_trails: 尝试多少次寻找最佳数据集划分。#         cv: 是否是交叉验证，默认是False，当为True时，n_trails为交叉验证的n_fold#         shuffle: 是否进行随机打乱#         metric_cut_off: 当metric_fn的值达到多少时进行截断。#         random_state: 随机种子##     Returns: {'max_idx': max_idx, "max_model": max_model, "max_metric": max_metric, "results": results}##     """# ```## **注意：这里采用了【挑数据】，如果想要严谨，请修改`n_trails=1`。**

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
plt.savefig(f'img/{task_type}_model_cv.svg', bbox_inches = 'tight')

# ## 模型筛选## 使用最好的数据划分，进行后续的模型研究。## **注意**: 一般情况下论文使用的是随机划分的数据，但也有些论文使用【刻意】筛选的数据划分。

targets = []
for l in labels:
    new_models = list(okcomp.comp1.create_clf_model_none_overfit(model_names).values())
    for m in new_models:
        m.fit(X_data, y_data[l])
        y_pred = m.predict(X_test_sel)
    targets.append(new_models)

# ## 预测结果## * predictions，二维数据，每个label对应的每个模型的预测结果。# * pred_scores，二维数据，每个label对应的每个模型的预测概率值。

from zkey_algo.custom.components.metrics import analysis_pred_binary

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
metric = pd.DataFrame(metric, index=None, columns=['Model', 'Accuracy', 'AUC', '95% CI',
                                                   'Sensitivity', 'Specificity',
                                                   'PPV', 'NPV', 'Precision', 'Recall', 'F1',
                                                   'Threshold', 'Cohort'])
metric[['Model', 'Accuracy', 'AUC', '95% CI', 'Sensitivity', 'Specificity', 'PPV', 'NPV', 'Cohort']].to_csv('results/DLR_metrics.csv',
                                                                                                            index=False)
metric

# ### 绘制曲线## 绘制的不同模型的准确率柱状图和折线图曲线。

import seaborn as sns

plt.figure(figsize=(10, 10))
plt.subplot(211)
sns.barplot(x='Model', y='Accuracy', data=metric, hue='Cohort')
plt.subplot(212)
sns.lineplot(x='Model', y='Accuracy', data=metric, hue='Cohort')
plt.savefig(f'img/{task_type}_model_acc.svg', bbox_inches = 'tight')

# ### 绘制ROC曲线# 确定最好的模型，并且绘制曲线。## ```python# def draw_roc(y_test, y_score, title='ROC', labels=None):# ```## `sel_model = ['SVM', 'KNN']`参数为想要绘制的模型对应的参数。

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
            plt.savefig(f'img/{task_type}_model_{sm}_roc.svg', bbox_inches = 'tight')

# #### 汇总所有模型

sel_model = model_names

for pred_score, label in zip(pred_scores, labels):
    pred_test_scores = []
    for sm in sel_model:
        if sm in model_names:
            sel_model_idx = model_names.index(sm)
            pred_test_scores.append(pred_score[sel_model_idx][0])
    okcomp.comp1.draw_roc([np.array(y_train_sel[label])] * len(pred_test_scores),
                          pred_test_scores,
                          labels=sel_model, title="Model AUC")
    plt.savefig(f'img/{task_type}_model_roc_train.svg', bbox_inches = 'tight')
    plt.show()

for pred_score, label in zip(pred_scores, labels):
    pred_test_scores = []
    for sm in sel_model:
        if sm in model_names:
            sel_model_idx = model_names.index(sm)
            pred_test_scores.append(pred_score[sel_model_idx][1])
    okcomp.comp1.draw_roc([np.array(y_test_sel[label])] * len(pred_test_scores),
                          pred_test_scores,
                          labels=sel_model, title="Model AUC")
    plt.savefig(f'img/{task_type}_model_roc_test.svg', bbox_inches = 'tight')

# ### DCA 决策曲线


for pred_score, label in zip(pred_scores, labels):
    pred_test_scores = []
    for sm in sel_model:
        if sm in model_names:
            sel_model_idx = model_names.index(sm)
            okcomp.comp1.plot_DCA(pred_score[sel_model_idx][1][:,1], np.array(y_test_sel[label]),
                                  title=f'Model {sm} DCA')
            plt.savefig(f'img/{task_type}_model_{sm}_dca.svg', bbox_inches = 'tight')

# ### 绘制混淆矩阵## 绘制混淆矩阵，[混淆矩阵解释](https://baike.baidu.com/item/%E6%B7%B7%E6%B7%86%E7%9F%A9%E9%98%B5/10087822?fr=aladdin)# `sel_model = ['SVM', 'KNN']`参数为想要绘制的模型对应的参数。## 如果需要修改标签到名称的映射，修改`class_mapping={1:'1', 0:'0'}`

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
            plt.title(f'Model:{sm}')
            okcomp.comp1.draw_matrix(cm, norm=False, annot=True, cmap='Blues', fmt='.3g')
            plt.savefig(f'img/{task_type}_model_{sm}_cm.svg', bbox_inches = 'tight')

# ### 样本预测直方图## 绘制每个样本的预测结果以及对应的真实结果, 图例中label=xx可以修改成自己类别的真实标签。

sel_model = model_names
c_matrix = {}

for sm in sel_model:
    if sm in model_names:
        sel_model_idx = model_names.index(sm)
        for idx, label in enumerate(labels):
            okcomp.comp1.draw_predict_score(pred_scores[idx][sel_model_idx][-1], y_test_sel[label])
            plt.title(f'{sm} sample predict score')
            plt.legend(labels=["label=0","label=1"],loc="lower right")
            plt.savefig(f'img/{task_type}_model_{sm}_sample_dis.svg', bbox_inches = 'tight')
            plt.show()

# ## 保存模型结果## 可以把模型预测的标签结果以及每个类别的概率都保存下来。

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
            result_train.to_csv(f'results/{task_type}_{sm}_train.csv', index=False)
            result_test = pd.DataFrame(np.concatenate([test_indexes, y_test_pred_scores], axis=1), columns=columns)
            result_test.to_csv(f'results/{task_type}_{sm}_test.csv', index=False)


