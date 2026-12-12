# Auto-merged from Step files

# ============================================================
# Step0.5 ZkeyStyle预览.py
# ============================================================
nc = 4

import matplotlib.pyplot as plt
import numpy as np
from config import get_param  # unified config loader
from matplotlib.colors import to_hex
from matplotlib.patches import Rectangle
from sklearn.datasets import make_classification
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split
from utils.comp1 import draw_roc, get_colors_from_config


def get_colors_from_colormap(n_colors, colormap_name='viridis'):
    """
    从色彩映射中获取指定数量的颜色
    
    Args:
        n_colors: 需要的颜色数量
        colormap_name: 色彩映射名称，如 'viridis', 'plasma', 'rainbow', 'tab10'等
    
    Returns:
        list: 颜色列表
    """
    if colormap_name is None:
        colors = get_colors_from_config(n_colors)
    else:
        colormap = plt.cm.get_cmap(colormap_name)
        colors = [colormap(i) for i in np.linspace(0, 1, n_colors)]
    return colors

def show_color_palette(colors, title="颜色调色板", figsize=(10, 2)):
    """
    以色卡形式展示颜色列表
    
    Args:
        colors: 颜色列表
        title: 图表标题
        figsize: 图表大小
    """
    n_colors = len(colors)

    fig, ax = plt.subplots(1, 1, figsize=figsize)

    # 创建色卡
    for i, color in enumerate(colors):
        # 绘制颜色方块
        rect = Rectangle((i, 0), 0.8, 0.8, facecolor=color, edgecolor='black', linewidth=1)
        ax.add_patch(rect)

        # 添加颜色值文本
        hex_color = to_hex(color)
        ax.text(i + 0.4, -0.1, hex_color, ha='center', va='top', fontsize=8, rotation=45)
        ax.text(i + 0.4, 0.9, f'#{i+1}', ha='center', va='bottom', fontsize=10, weight='bold')

    # 设置坐标轴
    ax.set_xlim(0, n_colors)
    ax.set_ylim(-0.3, 1)
    ax.set_title(title, fontsize=14, pad=20)
    ax.set_xticks([])
    ax.set_yticks([])

    # 移除边框
    for spine in ax.spines.values():
        spine.set_visible(False)

    plt.tight_layout()
    return fig, ax

def compare_colormaps(n_colors=8, colormap_names=None, figsize=(15, 80)):
    """
    比较不同色彩映射的颜色
    
    Args:
        n_colors: 每种色彩映射的颜色数量
        colormap_names: 要比较的色彩映射名称列表
        figsize: 图表大小
    """
    if colormap_names is None:
        colormap_names = [
            'viridis', 'plasma', 'inferno', 'magma', 'cividis',
            'tab10', 'tab20', 'Set1', 'Set2', 'Set3',
            'Pastel1', 'Pastel2', 'Dark2', 'Accent',
            'rainbow', 'jet', 'cool', 'hot', 'spring', 'summer'
        ]

    n_maps = len(colormap_names)
    cols = 4
    rows = (n_maps + cols - 1) // cols

    fig, axes = plt.subplots(rows, cols, figsize=figsize)
    axes = axes.flatten()

    for i, cmap_name in enumerate(colormap_names):
        if i >= len(axes):
            break

        try:
            colors = get_colors_from_colormap(n_colors, cmap_name)
            ax = axes[i]

            # 绘制色卡
            for j, color in enumerate(colors):
                rect = Rectangle((j, 0), 0.8, 0.8, facecolor=color, edgecolor='black', linewidth=0.5)
                ax.add_patch(rect)

            # 设置子图
            ax.set_xlim(0, n_colors)
            ax.set_ylim(0, 1)
            ax.set_title(cmap_name, fontsize=10, pad=5)
            ax.set_xticks([])
            ax.set_yticks([])

            # 移除边框
            for spine in ax.spines.values():
                spine.set_visible(False)

        except Exception as e:
            print(f"无法加载色彩映射 {cmap_name}: {e}")
            axes[i].set_visible(False)

    # 隐藏多余的子图
    for j in range(i + 1, len(axes)):
        axes[j].set_visible(False)

#     plt.suptitle(f'{n_colors} colors', fontsize=16, y=0.95)
    plt.tight_layout()
    return fig, axes

def create_custom_palette(n_colors, colormap_name='viridis', show_palette=True):
    """
    创建自定义调色板并展示
    
    Args:
        n_colors: 颜色数量
        colormap_name: 色彩映射名称
        show_palette: 是否显示色卡
    
    Returns:
        tuple: (颜色列表, 十六进制颜色列表)
    """
    colors = get_colors_from_colormap(n_colors, colormap_name)
    hex_colors = [to_hex(color) for color in colors]

    print(f"调色板: {colormap_name}")
    print(f"颜色数量: {n_colors}")
    print("颜色值:")
    for i, (color, hex_color) in enumerate(zip(colors, hex_colors)):
        print(f"  {i+1}: {hex_color} (RGB: {color[:3]})")

    if show_palette:
        show_color_palette(colors, f"{colormap_name} 调色板 - {n_colors}种颜色")

    return colors, hex_colors

# 示例使用
colormap_names = [
    'Accent', 'Accent_r', 'Blues', 'Blues_r', 'BrBG', 'BrBG_r', 'BuGn', 'BuGn_r', 'BuPu', 'BuPu_r', 'CMRmap',
    'CMRmap_r', 'Dark2', 'Dark2_r', 'GnBu', 'GnBu_r', 'Greens', 'Greens_r', 'Greys', 'Greys_r', 'OrRd', 'OrRd_r',
    'Oranges', 'Oranges_r', 'PRGn', 'PRGn_r', 'Paired', 'Paired_r', 'Pastel1', 'Pastel1_r', 'Pastel2', 'Pastel2_r',
    'PiYG', 'PiYG_r', 'PuBu', 'PuBuGn', 'PuBuGn_r', 'PuBu_r', 'PuOr', 'PuOr_r', 'PuRd', 'PuRd_r', 'Purples',
    'Purples_r', 'RdBu', 'RdBu_r', 'RdGy', 'RdGy_r', 'RdPu', 'RdPu_r', 'RdYlBu', 'RdYlBu_r', 'RdYlGn', 'RdYlGn_r',
    'Reds', 'Reds_r', 'Set1', 'Set1_r', 'Set2', 'Set2_r', 'Set3', 'Set3_r', 'Spectral', 'Spectral_r', 'Wistia',
    'Wistia_r', 'YlGn', 'YlGnBu', 'YlGnBu_r', 'YlGn_r', 'YlOrBr', 'YlOrBr_r', 'YlOrRd', 'YlOrRd_r', 'afmhot',
    'afmhot_r', 'autumn', 'autumn_r', 'binary', 'binary_r', 'bone', 'bone_r', 'brg', 'brg_r', 'bwr', 'bwr_r', 'cividis',
    'cividis_r', 'cool', 'cool_r', 'coolwarm', 'coolwarm_r', 'copper', 'copper_r', 'crest', 'crest_r', 'cubehelix',
    'cubehelix_r', 'flag', 'flag_r', 'flare', 'flare_r', 'gist_earth', 'gist_earth_r', 'gist_gray', 'gist_gray_r',
    'gist_heat', 'gist_heat_r', 'gist_ncar', 'gist_ncar_r', 'gist_rainbow', 'gist_rainbow_r', 'gist_stern',
    'gist_stern_r', 'gist_yarg', 'gist_yarg_r', 'gnuplot', 'gnuplot2', 'gnuplot2_r', 'gnuplot_r', 'gray', 'gray_r',
    'hot', 'hot_r', 'hsv', 'hsv_r', 'icefire', 'icefire_r', 'inferno', 'inferno_r', 'jet', 'jet_r', 'magma', 'magma_r',
    'mako', 'mako_r', 'nipy_spectral', 'nipy_spectral_r', 'ocean', 'ocean_r', 'pink', 'pink_r', 'plasma', 'plasma_r',
    'prism', 'prism_r', 'rainbow', 'rainbow_r', 'rocket', 'rocket_r', 'seismic', 'seismic_r', 'spring', 'spring_r',
    'summer', 'summer_r', 'tab10', 'tab10_r', 'tab20', 'tab20_r', 'tab20b', 'tab20b_r', 'tab20c', 'tab20c_r', 'terrain',
    'terrain_r', 'twilight', 'twilight_r', 'twilight_shifted', 'twilight_shifted_r', 'viridis', 'viridis_r', 'vlag',
    'vlag_r', 'winter', 'winter_r'
]

print("\n                                                          === 你自己设置的颜色 ===")
colors = get_colors_from_colormap(nc, None)
show_color_palette(colors, f"Yours settings for {nc} colors")
plt.show()

print("\n                                                          === 不同数量的颜色 ===")
fig, axes = plt.subplots(2, 2, figsize=(12, 8))

if isinstance(get_param_in_cwd('display.colors'), str):
    color_counts = [4, 8, 12, 16]
    for i, count in enumerate(color_counts):
        ax = axes[i//2, i%2]
        colors = get_colors_from_colormap(count, get_param_in_cwd('display.colors'))

        for j, color in enumerate(colors):
            rect = Rectangle((j, 0), 0.8, 0.8, facecolor=color, edgecolor='black', linewidth=1)
            ax.add_patch(rect)
            ax.text(j + 0.4, -0.1, f'#{j+1}', ha='center', va='top', fontsize=8)

        ax.set_xlim(0, count)
        ax.set_ylim(-0.2, 1)
        ax.set_title(f'{count} Colors', fontsize=12)
        ax.set_xticks([])
        ax.set_yticks([])

    #     plt.suptitle('不同数量颜色的调色板', fontsize=16)
    plt.tight_layout()
    plt.show()

# 3. 比较不同色彩映射
print("\n                                                          === 比较不同色彩映射 ===")
compare_colormaps(n_colors=8, colormap_names=colormap_names)
plt.show()

import random

import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle


def generate_sample_data(num):
    y_tests = []
    y_scores = []
    X, y = make_classification(n_samples=1000, n_features=20, n_informative=10,
                               n_redundant=5, n_classes=2, random_state=0)
    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.3, random_state=42)
    for i in range(num):
        # 生成分类数据
        # 划分训练测试集

        rf_model = RandomForestClassifier(n_estimators=random.randint(10, 100), random_state=i)
        rf_model.fit(X_train, y_train)
        rf_probs = rf_model.predict_proba(X_test)
        y_tests.append(y_test)
        y_scores.append(rf_probs)

    return y_tests, y_scores

y_test, y_score = generate_sample_data(nc)
labels = [f"Model{i}" for i in range(nc)]
model_names = labels
draw_roc(y_test, y_score, labels=labels)
plt.show()

from utils.comp1 import draw_calibration

draw_calibration(pred_scores=y_score, n_bins=5, y_test=y_test, model_names=labels)
plt.show()

from utils.comp1 import plot_DCA

plot_DCA([s[:, 1] for s in y_score], y_test[0], title=None, labels=labels, y_min=-0.15,)
plt.show()

import pandas as pd
from utils.comp1 import draw_matrix
from utils.delong import delong_roc_test

delong = []
delong_columns = []
this_delong = []
plt.figure(figsize=(8, 6))
cm = np.zeros((len(model_names), len(model_names)))
for i, mni in enumerate(model_names):
    for j, mnj in enumerate(model_names):
        if i <= j:
            cm[i][j] = np.nan
        else:
            cm[i][j] = delong_roc_test(y_test[0], y_score[i][:,1], y_score[j][:,1])[0][0]
cm = pd.DataFrame(cm[1:, :-1], index=model_names[1:], columns=model_names[:-1])
draw_matrix(cm, annot=True, cmap='jet_r', cbar=True)
plt.show()

# ============================================================
# Step2.3 特征深度学习提取.py
# ============================================================

#### 获取数据

import os

os.environ['KMP_DUPLICATE_LIB_OK'] = 'True'

import matplotlib.pyplot as plt

os.makedirs('features', exist_ok=True)
mydir = get_param('data_pattern', None)
samples = [os.path.join(mydir, f) for f in os.listdir(mydir) if f.endswith('.jpg') or f.endswith('.png')]
samples

#### 获取数据

from utils.comp2 import extract, init_from_zkey, print_feature_hook, reg_hook_on_module

model_name = get_param('model_name', None)
model, transformer, device = init_from_zkey(os.path.join(get_param('model_root', None), model_name, 'viz'))
for n, m in model.named_modules():
    print('Feature name:', n, "|| Module:", m)

#### 提取特征

from functools import partial

from utils.comp2 import feature_layer_mapping

feature_name = feature_layer_mapping[get_param('model_name', None) + '_2D']
assert feature_name is not None, f"由于{get_param('model_name', None)}不常用，Zkey针对这个模型设置可视化的默认层，请你自己运行后续代码，选择合适的层！"
with open(f'features/{model_name}_features.csv', 'w') as outfile:
    hook = partial(print_feature_hook, fp=outfile)
    find_num = reg_hook_on_module(feature_name, model, hook)
    results = extract(samples, model, transformer, device, fp=outfile)

#### 特征读取

import pandas as pd

features = pd.read_csv(f'features/{model_name}_features.csv', header=None)
features.columns=['ID'] + [f"DL_{i}" for i in range(features.shape[1] - 1)]
features.to_csv(f'features/{model_name}_features.csv', index=False)
features

from utils.comp1 import compress_df_feature

cm_features = compress_df_feature(features=features, dim=8, prefix='DL_', not_compress='ID')
cm_features.to_csv(f'features/{model_name}_compress_features.csv', header=True, index=False)

#### 特征读取

