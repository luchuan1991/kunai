# Auto-merged from Step files

# ============================================================
# Step1.3.1 深度学习模型可视化-2D.py
# ============================================================
import os

os.environ['KMP_DUPLICATE_LIB_OK'] = 'True'


import matplotlib.pyplot as plt
import monai
from config import get_param  # unified config loader

# 目录模式
os.makedirs('features/', exist_ok=True)
mydir = get_param('data_pattern', None)
directory = os.path.expanduser(mydir)
samples = [os.path.join(directory, p) for p in os.listdir(directory) if p.endswith('.png') or p.endswith('.jpg')]
samples

import os
import random

from config import get_param  # unified config loader
from utils.comp2 import (
    init_from_zkey,
    show_cam_on_image,
    target_layer_mapping,
)
from zkey_algo.datasets.image_loader import default_loader

os.environ['KMP_DUPLICATE_LIB_OK'] = 'True'

import matplotlib
import pandas as pd

matplotlib.use('Agg')

random.shuffle(samples)
sel_model = get_param('dl_sel_model', None)
model_root = os.path.join(get_param('model_root', None), sel_model)
model, transformer, device = init_from_zkey(os.path.join(model_root, 'viz'))
for n, m in model.named_modules():
    print('Feature name:', n, "|| Module:", m)

if os.path.basename(model_root) + '_2D' in target_layer_mapping:
    target_layer = target_layer_mapping[os.path.basename(model_root) + '_2D']
else:
    # 未找到默认的target layer，请自己选择!
    target_layer = ''
gradcam = monai.visualize.GradCAM(nn_module=model, target_layers=target_layer)
viz_dir = os.path.join(model_root, 'Grad-CAM')
os.makedirs(viz_dir, exist_ok=True)
for sample in samples:
    if os.path.exists(os.path.join(viz_dir, os.path.basename(sample))):
        continue
    img = default_loader(sample)
    sample_ = transformer(img)
    sample_  = sample_.view(1, *sample_.size()).to(device)
    res_cam = gradcam(x=sample_, class_idx=None)
    fig, axes = plt.subplots(1, 3, figsize=(12, 4), facecolor='white')
#     axes[0].imshow(-res_cam[0][0].cpu(), cmap='jet')
    axes[0].imshow(img.resize(sample_.size()[2:]))
    axes[0].axis('off')
#     plt.savefig(f"viz/{os.path.basename(sample).replace('.png', '_se.png')}", bbox_inches = 'tight')
#     plt.show()
#     plt.figure(figsize=(10, 10))
#     plt.axis('off')
    imshow = axes[1].imshow(-res_cam[0][0].cpu(),cmap='jet')
    axes[1].axis('off')
    imshow = axes[2].imshow(show_cam_on_image(img.resize(sample_.size()[2:]), -res_cam[0][0].cpu(), use_rgb=True, reverse=False),
                            cmap='jet')
    axes[2].axis('off')
    cax = fig.add_axes([0.92, 0.17, 0.02, axes[2].get_position().height])
    plt.colorbar(imshow, cax=cax)
    plt.savefig(f'{viz_dir}/{os.path.basename(sample).replace(".npy", ".png")}', bbox_inches = 'tight')
    plt.show()
    plt.close(fig)
# MultiProcess(func=viz_sample, samples=samples, num_process=1).run()

# ============================================================
# Step1.3.2 深度学习模型可视化-2.5D.py
# ============================================================
import os

os.environ['KMP_DUPLICATE_LIB_OK'] = 'True'

import matplotlib.pyplot as plt
import monai
from config import get_param  # unified config loader

# 目录模式
os.makedirs('features/', exist_ok=True)
mydir = get_param('data25d_pattern', None)
directory = os.path.expanduser(mydir)
samples = [os.path.join(directory, p) for p in os.listdir(directory) if p.endswith('.npy') or p.endswith('.jpg')]
samples

import os
import random

from config import get_param  # unified config loader
from utils.comp2 import init_from_zkey, show_cam_on_image, target_layer_mapping
from zkey_algo.datasets.image_loader import default_loader

os.environ['KMP_DUPLICATE_LIB_OK'] = 'True'

import matplotlib
import matplotlib.pyplot as plt
import monai

matplotlib.use('Agg')

random.shuffle(samples)
sel_model = get_param('dl25d_sel_model', None)
model_root = os.path.join(get_param('model25d_root', None), sel_model)
model, transformer, device = init_from_zkey(os.path.join(model_root, 'viz'))
for n, m in model.named_modules():
    print('Feature name:', n, "|| Module:", m)

if os.path.basename(model_root) + '_2D' in target_layer_mapping:
    target_layer = target_layer_mapping[os.path.basename(model_root) + '_2D']
else:
    # 未找到默认的target layer，请自己选择!
    target_layer = ''
gradcam = monai.visualize.GradCAM(nn_module=model, target_layers=target_layer)
viz_dir = os.path.join(model_root, 'Grad-CAM')
os.makedirs(viz_dir, exist_ok=True)
for sample in samples:
    if os.path.exists(os.path.join(viz_dir, os.path.basename(sample))):
        continue
    img = default_loader(sample)
    num_channels = img.shape[-1]
    sample_ = transformer(img)
    sample_  = sample_.view(1, *sample_.size()).to(device)
    res_cam = gradcam(x=sample_, class_idx=None)
    fig, axes = plt.subplots(1, num_channels + 1, figsize=(4 * (num_channels + 1), 4), facecolor='white')
    for i in range(num_channels):
        axes[i].imshow(img[..., i], cmap='gray')
        axes[i].axis('off')
    imshow = axes[num_channels].imshow(-res_cam[0][0].cpu(),cmap='jet')
    axes[num_channels].axis('off')
    cax = fig.add_axes([0.92, 0.17, 0.02, axes[num_channels].get_position().height])
    plt.colorbar(imshow, cax=cax)
    plt.savefig(f'{viz_dir}/{os.path.basename(sample).replace(".npy", ".png")}', bbox_inches = 'tight')
    plt.show()
    plt.close(fig)

# ============================================================
# Step3.1 Combined模型.py
# ============================================================
import os

from config import get_param  # unified config loader
from lifelines import CoxPHFitter
from lifelines.utils import concordance_index

event_col = get_param('event_col', None)
group_info = 'group'
task_type = 'Combined_'
duration_col= get_param('duration_col', None)
data = pd.read_csv('features/Clinical_features_mulsel.csv')
# data = normalize_df(data, not_norm='ID')
label_data = pd.read_csv(get_param('label_file', 'E:/kunai/data/imaging/CT/label.csv'))
label_data['ID'] = label_data['ID'].map(lambda x: f"{x}.nii.gz" if not (f"{x}".endswith('.nii.gz') or  f"{x}".endswith('.nii')) else x)

data = pd.merge(data, label_data[['ID', event_col, duration_col, 'group']], on='ID', how='inner')
data

def get_sig(prefix):
    results = [pd.read_csv(f'results/{prefix}_cox_predictions_{subset}.csv')for subset in get_param('subsets', None)]
    results = pd.concat(results, axis=0)
    return results

mn = {'Radiomics': 'Radiomics'}
for sig in mn:
    signature = get_sig(mn[sig])
    signature.columns = ['ID', sig, '-']
    data = pd.merge(data, signature, on='ID', how='inner')
data

def get_dl():
    sel_model = get_param('dl_sel_model', None)
    model_root = os.path.join(get_param('model_root', None), sel_model)
    if not os.path.exists(model_root):
        raise ValueError(f'配置有问题: dl_sel_model, 选择的模型{sel_model}不存在！')
    sel_epoch = get_param('dl_sel_epoch', None)
    if sel_epoch is None:
        results = [pd.read_csv(os.path.join(model_root, 'viz', f'BST_{subset}_RESULTS.txt'), sep='\t', header=None,
                               names=['ID', 'DL', 'event_', 'duration_']) for subset in ['TRAIN', 'VAL']]
    else:
        results = [pd.read_csv(os.path.join(model_root, subset, f'Epoch-{sel_epoch}.txt'), sep='\t', header=None,
                               names=['ID', 'DL', 'event_', 'duration_']) for subset in ['train', 'valid']]
    results = pd.concat(results, axis=0)
    results['ID'] = results['ID'].map(lambda x: os.path.basename(x).replace('.png', '.gz'))
    return results

data = pd.merge(data, get_dl()[['ID', 'DL']], on='ID', how='inner')
for subset in get_param('subsets', None):
    sdata = data[data[group_info] == subset]
    sdata[['ID', '-', 'DL']].to_csv(f'results/DL_cox_predictions_{subset}.csv', index=False)
data

def get_dl():
    sel_model = get_param('dl25d_sel_model', None)
    model_root = os.path.join(get_param('model25d_root', None), sel_model)
    if not os.path.exists(model_root):
        raise ValueError(f'配置有问题: dl_sel_model, 选择的模型{sel_model}不存在！')
    sel_epoch = get_param('dl25d_sel_epoch', None)
    if sel_epoch is None:
        results = [pd.read_csv(os.path.join(model_root, 'viz', f'BST_{subset}_RESULTS.txt'), sep='\t', header=None,
                               names=['ID', 'DL25D', 'event_', 'duration_']) for subset in ['TRAIN', 'VAL']]
    else:
        results = [pd.read_csv(os.path.join(model_root, subset, f'Epoch-{sel_epoch}.txt'), sep='\t', header=None,
                               names=['ID', 'DL25D', 'event_', 'duration_']) for subset in ['train', 'valid']]
    results = pd.concat(results, axis=0)
    results['ID'] = results['ID'].map(lambda x: os.path.basename(x).replace('.npy', '.gz'))
    return results

data = pd.merge(data, get_dl()[['ID', 'DL25D']], on='ID', how='inner')
for subset in get_param('subsets', None):
    sdata = data[data[group_info] == subset]
    sdata[['ID', '-', 'DL25D']].to_csv(f'results/DL25D_cox_predictions_{subset}.csv', index=False)
data

from collections import OrderedDict

group_info = 'group'
train_data = data[(data[group_info] == 'train')]

subsets = get_param('subsets', None)
val_datasets = OrderedDict()
for subset in subsets:
    val_data = data[data[group_info] == subset]
    val_datasets[subset] = val_data
    val_data.to_csv(f'features/{task_type}{subset}_cox.csv', index=False)

print('，'.join([f"{subset}样本数：{d_.shape}" for subset, d_ in val_datasets.items()]))

import matplotlib.pyplot as plt
from lifelines import KaplanMeierFitter
from lifelines.plotting import add_at_risk_counts
from lifelines.statistics import logrank_test

c_index_list = []
thres = 1e-4
bst_split = {'train': 1.0, 'val':1, 'test': 1}
loc = {'train': 0.5, 'val':0.5, 'test': 0.5}
for subset, test_data in val_datasets.items():
    c_index = concordance_index(test_data[get_param('duration_col', None)], test_data['DL'],
                                test_data[get_param('event_col', None)])
    cox_data = test_data.copy()
    mean = float(cox_data[['DL']].describe().loc['50%'])
    cox_data['HR'] = test_data['DL'] > mean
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
    plt.text(0.5, loc[subset] if subset in loc else 0.2, f"P{p_value}")
    plt.xlabel('Time(months)')
    add_at_risk_counts(kmf_high, kmf_low, rows_to_show=['At risk'])
    plt.savefig(f'img/DL_KM_{subset}.svg', bbox_inches='tight')
    plt.show()

import matplotlib.pyplot as plt
from lifelines import KaplanMeierFitter
from lifelines.plotting import add_at_risk_counts
from lifelines.statistics import logrank_test
from lifelines.utils import concordance_index

c_index_list = []
thres = 1e-4
bst_split = {'train': 1.0, 'val':1, 'test': 1}
loc = {'train': 0.5, 'val':0.5, 'test': 0.5}
for subset, test_data in val_datasets.items():
    c_index = concordance_index(test_data[get_param('duration_col', None)], test_data['DL25D'],
                                test_data[get_param('event_col', None)])
    cox_data = test_data.copy()
    mean = float(cox_data[['DL25D']].describe().loc['50%'])
    cox_data['HR'] = test_data['DL25D'] > mean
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
    plt.text(0.5, loc[subset] if subset in loc else 0.2, f"P{p_value}")
    plt.xlabel('Time(months)')
    add_at_risk_counts(kmf_high, kmf_low, rows_to_show=['At risk'])
    plt.savefig(f'img/DL25D_KM_{subset}.svg', bbox_inches='tight')
    plt.show()


cph = CoxPHFitter(penalizer=0.3)
cph.fit(train_data[[c for c in train_data.columns if c not in ['ID', 'group'] and not c.startswith('-')]],
        duration_col=duration_col, event_col=event_col)
cph.print_summary()

cph.concordance_index_

import matplotlib.pyplot as plt

plt.figure(figsize=(10, train_data.shape[1]-4))
cph.plot(hazard_ratios=True)
plt.savefig(f'img/{task_type}_feature_pvalue.svg')
plt.show()

from config import get_param  # unified config loader
from utils import nomogram

cox_data = train_data.round(decimals=2)
sur_name = get_param('time_settings', None)
nomogram.nomogram(train_data, duration=duration_col, result=event_col,
                  columns=[c for c in train_data.columns if c not in ['ID', 'group', duration_col, event_col] and not c.startswith('-')],
                  survs=list(sur_name.values()), surv_names=list(sur_name.keys()), with_r=False,
                  width=7000, height=5000, save_name='img/nomogram.png',
                  x_range='0.01,0.25,0.5,0.75,0.95')

from lifelines import CoxPHFitter, KaplanMeierFitter
from lifelines.plotting import add_at_risk_counts
from lifelines.statistics import logrank_test

c_index_list = []
thres = 1e-4
bst_split = {'train': 1.0, 'val':1, 'test': 1}
loc = {'train': 0.5, 'val':0.5, 'test': 0.5}
for subset, test_data in val_datasets.items():
    c_index = cph.score(test_data[[c for c in test_data.columns if c != 'ID']], scoring_method="concordance_index")
#     y_pred = cph.predict_median(test_data[[c for c in test_data.columns if c != 'ID']])
#     cox_data = pd.concat([test_data, y_pred], axis=1)
#     mean = cox_data.describe()[0.5]['mean']
#     cox_data['HR'] = cox_data[0.5] < mean
    y_pred = cph.predict_partial_hazard(test_data[[c for c in test_data.columns if c != 'ID']])
    cox_data = pd.concat([test_data, y_pred], axis=1)
    mean = cox_data.describe()[0]['50%']
    cox_data['HR'] = cox_data[0] > mean
#     cox_data['HR'] = cox_data[0] > 1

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
    plt.text(0.5, loc[subset] if subset in loc else 0.2, f"P{p_value}")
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
    if subset in get_param('subsets', None):
        results = get_prediction(cph, test_data, ID=test_data['ID'])
        results.to_csv(f'results/{task_type}cox_predictions_{subset}.csv', index=False)
        results['group'] = subset
        info.append(results)
        pd.merge(results, label_data[['ID', event_col, duration_col]], on='ID', how='inner').to_csv(f'features/{task_type}4xtile_{subset}.txt',
                                                                                                    index=False, sep='\t')
info = pd.concat(info, axis=0)
info

