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

# Auto-merged from Step files

# ============================================================
# Step1.1 深度学习模型训练.py
# ============================================================
from collections import namedtuple

from zkey_algo.classification.run_classification import main as clf_main

# 设置参数
train_f = r'split_info/train-RND-0.txt'
val_f = r'split_info/val-RND-0.txt'
labels_f = 'split_info/labels.txt'
data_pattern = _KP('E:/kunai/data/imaging/CT/images')

for model_name in ['resnet18']:
    params = dict(train=train_f,
                  valid=val_f,
                  labels_file=labels_f,
                  data_pattern=data_pattern,
                  j=0,
                  max2use=None,
                  val_max2use=None,
                  batch_balance=False,
                  normalize_method='imagenet',
                  model_name=model_name,
                  vit_settings = {'patch_size': 64, 'dim': 1024, 'depth': 6, 'heads': 16, 'mlp_dim': 2048},
                  gpus=[0],
                  batch_size=32,
                  epochs=5,
                  init_lr=0.01,
                  optimizer='sgd',
                  retrain=None,
                  model_root='models/z_yx',
                  add_date=False,
                  iters_start=0,
                  iters_verbose=1,
                  save_per_epoch=False,
                  pretrained=True)
    # 训练模型
    Args = namedtuple("Args", params)
    clf_main(Args(**params))

