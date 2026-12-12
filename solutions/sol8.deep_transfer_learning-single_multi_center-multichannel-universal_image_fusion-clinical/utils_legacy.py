"""
utils.py - DTL feature extraction for sol8: 深度（迁移）学习-单（多）中心-多通道-万能图像融合-临床
Section:
  Step3: 特征深度学习提取（非必运行）(DTL Feature Extraction - Optional)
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

# ===== Step3: 特征深度学习提取（非必运行）(DTL Feature Extraction - Optional) =====

#### 获取数据

import os

os.environ['KMP_DUPLICATE_LIB_OK'] = 'True'


os.makedirs('features', exist_ok=True)
mydir = _KP('E:/kunai/data/imaging/CT/images')
samples = [os.path.join(mydir, f) for f in os.listdir(mydir) if f.endswith('.npy')]
samples

#### 获取数据

from utils.comp2 import extract, init_from_zkey, print_feature_hook, reg_hook_on_module

model_root = r'dl_models/MC2/resnet101/viz'
model, transformer, device = init_from_zkey(model_root)
for n, m in model.named_modules():
    print('Feature name:', n, "|| Module:", m)

#### 提取特征

from functools import partial

from utils.comp2 import feature_layer_mapping

model_name = os.path.basename(os.path.dirname(model_root))
feature_name = feature_layer_mapping.get(f"{model_name}_2D", 'avgpool')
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

