# # Comp1-传统组学## 主要适配于传统组学的建模和刻画。典型的应用场景探究rad_score最最终临床诊断的作用。## 数据的一般形式为(具体文件,文件夹名可以不同)：# 1. `images`文件夹，存放研究对象所有的CT、MRI等数据。# 2. `masks`文件夹, 存放手工（Manuelly）勾画的ROI区域。与images文件夹的文件意义对应。# 3. `label.txt`文件，每个患者对应的标签，例如肿瘤的良恶性、5年存活状态等。## ## Zkey步骤## 1. 数据校验，检查数据格式是否正确。# 2. 组学特征提取，如果第一步检查数据通过，则提取对应数据的特征。# 3. 读取标注数据信息。# 4. 特征与标注数据拼接。形成数据集。# 5. 查看一些统计信息，检查数据时候存在异常点。# 6. 正则化，将数据变化到服从 N~(0, 1)。# 7. 通过相关系数，例如spearman、person等筛选出特征。# 8. 构建训练集和测试集，这里使用的是随机划分，正常多中心验证，需要大家根据自己的场景构建两份数据。# 9. 通过Lasso筛选特征，选取其中的非0项作为后续模型的特征。# 10. 使用机器学习算法，例如LR、SVM、RF等进行任务学习。# 11. 模型结果可视化，例如AUC、ROC曲线，混淆矩阵等。

# ### 指定数据## 此模块有3个需要自己定义的参数## 1. `mydir`: 数据存放的路径。# 2. `labelf`: 每个样本的标注信息文件。# 3. `labels`: 要让AI系统学习的目标，例如肿瘤的良恶性、T-stage等。

import os

import pandas as pd
from IPython.display import display

os.environ['KMP_DUPLICATE_LIB_OK'] = 'TRUE'
from zkey_algo import ZkeyDS as okds
from zkey_algo import get_param_in_cwd

os.makedirs('img', exist_ok=True)
os.makedirs('results', exist_ok=True)
os.makedirs('features', exist_ok=True)

# 设置任务Task前缀
task_type = 'Radiomics_'
# 设置数据目录
# mydir = r'你自己数据的路径'
mydir = get_param_in_cwd('radio_dir')
if mydir == okds.ct:
    print(f'正在使用Zkey数据：{okds.ct}，如果不符合预期，请修改目录位置！')
# 对应的标签文件
group_info = get_param_in_cwd('dataset_column') or 'group'
labelf = get_param_in_cwd('label_file') or os.path.join(mydir, 'label.csv')
# 读取标签数据列名
labels = [get_param_in_cwd('task_column') or 'label']

# ### images和masks匹配## 这里要求images和masks文件夹中的文件名必须一一对应。e.g. `1.nii.gz`为images中的一个文件，在masks文件夹必须也存在一个`1.nii.gz`文件。## 当然也可以使用自定义的函数，获取解析数据。

from zkey_algo.custom.components.Radiology import get_image_mask_from_dir

# 生成images和masks对，一对一的关系。也可以自定义替换。
images, masks = get_image_mask_from_dir(mydir, images='images', masks='masks')
# diagnose_3d_image_mask_settings(images, masks, verbose=True, assume_masks=[0, 1])
print(f'获取到{len(images)}个样本。')

# # 传统组学特征## 使用pyradiomics提取传统组学特征，正常这块不需要修改，下面是具体的Zkey封装的接口。## ```python# def extract(self, images: Union[str, List[str]], #             masks: Union[str, List[str]], labels: Union[int, List[int]] = 1, settings=None)# """#     * images: List结构，待提取的图像列表。#     * masks: List结构，待提取的图像对应的mask，与Images必须一一对应。#     * labels: 提取标注为什么标签的特征。默认为提取label=1的。#     * settings: 其他提取特征的参数。默认为None。## """# ```## ```python# def get_label_data_frame(self, label: int = 1, column_names=None, images='images', masks='labels')# """#     * label: 获取对应label的特征。#     * columns_names: 默认为None，使用程序设定的列名即可。# """# ```## ```python# def get_image_mask_from_dir(root, images='images', masks='labels')# """#     * root: 待提取特征的目录。#     * images: root目录中原始数据的文件夹名。#     * masks: root目录中标注数据的文件夹名。# """# ```

import warnings

warnings.filterwarnings("ignore")

from zkey_algo.custom.components.Radiology import ConventionalRadiomics

rad_ = None
if os.path.exists('features/rad_features.csv'):
    rad_data = pd.read_csv('features/rad_features.csv', header=0)
else:
    images, masks = get_image_mask_from_dir(mydir, images='images', masks='masks')
    # 如果要自定义一些特征提取方式，可以使用param_file。
    param_file = get_param_in_cwd('extractor_settings')
    radiomics = ConventionalRadiomics(param_file, correctMask=True)
    radiomics.extract(images, masks, workers=1,
                      with_fd=get_param_in_cwd('with_fd'),
                      with_top=get_param_in_cwd('with_top'),
                      with_hessian=get_param_in_cwd('with_hessian'))
    rad_data = radiomics.get_label_data_frame(label=1)
    rad_data.columns = [f"intra_{c.replace('-', '_')}" if c != 'ID' else c for c in rad_data.columns]
    rad_data.to_csv('features/rad_features.csv', header=True, index=False)
if rad_ is None:
    rad_ = rad_data
else:
    rad_ = pd.merge(rad_, rad_data, on='ID', how='inner')
rad_data = rad_
rad_data

dl_features = pd.read_csv(get_param_in_cwd('dl_feature_file', 'features/compress_features.csv'))
rad_data = rad_data.merge(dl_features, on='ID', how='inner')
rad_data

# ## 特征统计

import matplotlib.pyplot as plt
import seaborn as sns

sorted_counts = pd.DataFrame([c.split('_')[-2] for c in rad_data.columns if c !='ID']).value_counts()
sorted_counts = pd.DataFrame(sorted_counts, columns=['count']).reset_index()
sorted_counts = sorted_counts.sort_values(0)
sorted_counts.columns = ['feature_group', 'count']
display(sorted_counts)

plt.figure(figsize=(20, 10))
ax = plt.subplot(121)
plt.pie(sorted_counts['count'], labels=[i for i in sorted_counts['feature_group']], startangle=0,
        counterclock = False, autopct = '%.1f%%')
# plt.bar_label(bar.containers[0])
ax = plt.subplot(122)
ax.spines['top'].set_visible(False)
ax.spines['right'].set_visible(False)
bar = sns.barplot(data=sorted_counts, x='feature_group', y='count', )
plt.savefig(f'img/{task_type}feature_ratio.svg', bbox_inches = 'tight')

# ## 标注数据## 数据以csv格式进行存储，这里如果是其他格式，可以使用自定义函数读取出每个样本的结果。## 要求label_data为一个`DataFrame`格式，包括ID列以及后续的labels列，可以是多列，支持Multi-Task。

label_data = pd.read_csv(labelf, dtype={'ID': str})
label_data['ID'] = label_data['ID'].map(lambda x: f"{x}.nii.gz" if not (f"{x}".endswith('.nii.gz') or  f"{x}".endswith('.nii')) else x)
label_data

# ## 特征拼接 ## 将标注数据`label_data`与`rad_data`进行合并，得到训练数据。## **注意：** # 1. 需要删掉ID这一列# 2. 如果发现数据少了，需要自行检查数据是否匹配。

from zkey_algo.custom.utils import print_join_info

event_col = get_param_in_cwd('event_col')
duration_col= get_param_in_cwd('duration_col')

print_join_info(rad_data, label_data)
combined_data = pd.merge(rad_data, label_data[['ID', event_col, duration_col, 'group']], on=['ID'], how='inner')
print(combined_data[event_col].value_counts())
combined_data

# ## 正则化## `normalize_df` 为zkey中正则化的API，将数据变化到0均值1方差。正则化的方法为## $column = \frac{column - mean}{std}$

from zkey_algo.custom.components.comp1 import normalize_df

data = normalize_df(combined_data, not_norm=['ID', event_col, duration_col], group='group', use_train=True)
data = data.dropna(axis=1)
data.describe()

from zkey_algo.custom.components.comp1 import normalize_df, select_feature

corr_name = get_param_in_cwd('corr_name', 'pearson')
if os.path.exists(f'features/{task_type}rad_features_sel.csv') and False:
    data = pd.read_csv(f'features/{task_type}rad_features_sel.csv', header=0)
else:
    tgroup = data[data['group'] == 'train']
    sel_feature = select_feature(tgroup[[c for c in tgroup.columns if c not in [event_col, duration_col, 'ID', 'group']]].corr(corr_name),
                                 threshold=0.9, topn=2048, verbose=False)
    data = data[['ID'] + sel_feature + [event_col, duration_col, 'group']]
    data.to_csv(f'features/{task_type}rad_features_sel.csv', header=True, index=False)
data

# ## 构建数据## 将样本的训练数据X与监督信息y分离出来，并且对训练数据进行划分，一般的划分原则为80%-20%

from collections import OrderedDict

train_data = data[(data[group_info] == 'train')]

# subsets = [s for s in label_data['group'].value_counts().index if s != 'train']
subsets = get_param_in_cwd('subsets')
val_datasets = OrderedDict()
for subset in subsets:
    val_data = data[data[group_info] == subset]
    val_datasets[subset] = val_data
    val_data.to_csv(f'features/{task_type}{subset}_features_norm.csv', index=False)

print('，'.join([f"{subset}样本数：{d_.shape}" for subset, d_ in val_datasets.items()]))

# # 单因素Cox## 如果你觉得特征比较多## **verbose**: 默认False，不输出日志。## **topk**：可以自己指定保存的topk个特征。

from zkey_algo.custom.components.survival import uni_cox

if os.path.exists(f'features/{task_type}rad_features_unisel.csv') and False:
    train_data = pd.read_csv(f'features/{task_type}rad_features_unisel.csv')
else:
    sel_features = uni_cox(train_data, duration_col=duration_col, event_col=event_col,
                           cols=[c for c in train_data.columns if c not in [event_col, duration_col, 'ID', 'group']],
                           verbose=False, pvalue_thres=get_param_in_cwd('pvalue', 0.05), topk=16)
    train_data = train_data[['ID'] + sel_features + [event_col, duration_col, 'group']]
    train_data.to_csv(f'features/{task_type}rad_features_unisel.csv', header=True, index=False)
train_data

# # Cox-Lasso特征筛选

from zkey_algo.custom.components.survival import get_x_y_survival, lasso_cox_cv

COEF_THRESHOLD = 1e-6

X, y = get_x_y_survival(train_data, val_outcome=1, event_col=event_col, duration_col=duration_col)
sel_features = lasso_cox_cv(X, y, max_iter=100,  norm_X=False, prefix=f"{task_type}", l1_ratio=0.5, cv=10, weights_fig_size=(10, 15))

# ### 筛选特征## 使用Lasso-Cox之后的特征。

train_data = train_data[['ID'] + list(sel_features.index) + [event_col, duration_col]]
for subset in subsets:
    val_datasets[subset] = val_datasets[subset][['ID'] + list(sel_features.index) + [event_col, duration_col]]
    val_datasets[subset].to_csv(f'features/{task_type}{subset}_cox.csv', index=False)

# ### 聚类分析## 通过修改变量名，可以可视化不同相关系数下的相聚类分析矩阵。## 注意：当特征特别多的时候（大于100），尽量不要可视化，否则运行时间会特别长。

import matplotlib.pyplot as plt
import seaborn as sns

if train_data.shape[1] < 150:
    pp = sns.clustermap(train_data[[c for c in train_data.columns if c not in [event_col, duration_col, 'ID', 'group']]].corr(corr_name),
                        linewidths=.5, figsize=(20.0, 16.0), cmap='YlGnBu')
    plt.setp(pp.ax_heatmap.get_yticklabels(), rotation=0)
    plt.savefig(f'img/{task_type}feature_cluster.svg', bbox_inches = 'tight')

from lifelines import CoxPHFitter

cph = CoxPHFitter(penalizer=0.1)
cph.fit(train_data[[c for c in train_data.columns if c != 'ID']], duration_col=duration_col, event_col=event_col)
cph.print_summary()

print(cph.concordance_index_)
su = cph.summary[['exp(coef)', 'exp(coef) lower 95%', 'exp(coef) upper 95%', 'p']]
su.columns = ['HR', 'HR lower 95%', 'HR upper 95%', 'pvalue']
su.reset_index().to_csv(f'features/{task_type}features_HR.csv', index=False)
su

import matplotlib.pyplot as plt

plt.figure(figsize=(10, 8))
cph.plot(hazard_ratios=True)
plt.savefig(f'img/{task_type}feature_pvalue.svg')
plt.show()

from lifelines import CoxPHFitter, KaplanMeierFitter
from lifelines.plotting import add_at_risk_counts
from lifelines.statistics import logrank_test

thres = 1e-4
bst_split = {'train': 1.0, 'val':1, 'test': 1}
for subset, test_data in val_datasets.items():
    c_index = cph.score(test_data[[c for c in test_data.columns if c != 'ID']], scoring_method="concordance_index")
    # 根据模型预测的生存时间与人群中位数进行分组
    # y_pred = cph.predict_median(test_data[[c for c in test_data.columns if c != 'ID']])
    # cox_data = pd.concat([test_data, y_pred], axis=1)
    # mean = cox_data.describe()[0.5]['mean']
    # cox_data['HR'] = cox_data[0.5] < mean

    # 根据模型预测HR的分位数进行分组
    y_pred = cph.predict_partial_hazard(test_data[[c for c in test_data.columns if c != 'ID']])
    cox_data = pd.concat([test_data, y_pred], axis=1)
    mean = cox_data.describe()[0]['50%']
    cox_data['HR'] = cox_data[0] > mean

    # 根据模型预测HR进行分组
#     cox_data['HR'] = cox_data[0] > 1
    # 根据你自己设置的阈值
#     cox_data['HR'] = cox_data[0] > bst_split[subset]

    dem = (cox_data["HR"] == True)
    results = logrank_test(cox_data[duration_col][dem], cox_data[duration_col][~dem],
                           event_observed_A=cox_data[event_col][dem], event_observed_B=cox_data[event_col][~dem])
    p_value = f"={results.p_value:.3f}" if results.p_value > thres else f'<{thres}'
    plt.title(f"Cohort {subset} C-index:{c_index:.3f}")
    plt.ylabel('Probability')
    if sum(dem):
        kmf_high = KaplanMeierFitter()
        kmf_high.fit(cox_data[duration_col][dem], event_observed=cox_data[event_col][dem], label="High Risk")
        kmf_high.plot_survival_function(color='r')
    if sum(~dem):
        kmf_low = KaplanMeierFitter()
        kmf_low.fit(cox_data[duration_col][~dem], event_observed=cox_data[event_col][~dem], label="Low Risk")
        kmf_low.plot_survival_function(color='g')
    plt.legend(loc=3)
    y_min, y_max = plt.ylim()
    plt.text(0.5, y_min + (y_max-y_min) / 4, f"P{p_value}")
    plt.xlabel('Time(months)')
    add_at_risk_counts(kmf_high, kmf_low, rows_to_show=['At risk'])
    plt.savefig(f'img/{task_type}KM_{subset}.svg', bbox_inches='tight')
    plt.show()

import os


def get_prediction(model: CoxPHFitter, data, ID=None, **kwargs):
    hr = model.predict_partial_hazard(data)
    expectation = model.predict_expectation(data)

    predictions = pd.concat([hr, expectation], axis=1)
    predictions.columns = ['HR', 'expectation']
    if ID is not None:
        predictions = pd.concat([ID, hr, expectation], axis=1)
        predictions.columns = ['ID', 'HR', 'expectation']
    else:
        predictions = pd.concat([hr, expectation], axis=1)
        predictions.columns = ['HR', 'expectation']
    return predictions

os.makedirs('results', exist_ok=True)
info = []
for subset, test_data in val_datasets.items():
    if subset in get_param_in_cwd('subsets'):
        results = get_prediction(cph, test_data, ID=test_data['ID'])
        results.to_csv(f'results/{task_type}cox_predictions_{subset}.csv', index=False)
        results['group'] = subset
        info.append(results)
        pd.merge(results, label_data[['ID', event_col, duration_col]], on='ID', how='inner').to_csv(f'features/{task_type}4xtile_{subset}.txt',
                                                                                                    index=False, sep='\t')
info = pd.concat(info, axis=0)
info

