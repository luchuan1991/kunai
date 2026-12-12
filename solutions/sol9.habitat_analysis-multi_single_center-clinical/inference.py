"""
inference.py - Inference and visualization for sol9: 生境分析-(多)单中心-临床
Section:
  Step3: 生境特征可视化 (Habitat Feature Visualization)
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
import glob
import os

from config import get_param
from utils.habitat import habitat_viz

# 生境聚类标签图目录（prepare_habitat.py 生成）
radio_dir = get_param('radio_dir', 'E:/kunai/data/imaging/CT')
sep_dir = os.path.join(radio_dir, 'habitat_sep')

path2npy = None
if os.path.isdir(sep_dir):
    npys = sorted(glob.glob(os.path.join(sep_dir, 'clusters_*.npy')))
    if npys:
        path2npy = npys[0]
        print(f'[infer] 使用生境聚类标签图：{path2npy}')

if path2npy is None:
    # 回退到默认固定路径
    path2npy = _KP('E:/kunai/data/imaging/CT/habitat_sep/clusters_164.nii.gz.npy')

habitat_viz(path2npy, with_voxels=True)
