"""
Dataset splitting for sol16: Multi-omics (radiology + pathology weakly supervised).

提供两个可被 main.py --mode data 调用的函数：
    generate_label_split()  —— 生成带 group 列的 split_info/label-RND-0.csv（影像组学 pipeline 使用）
    generate_patch_splits() —— 遍历病理 patch 目录生成 split_info/{train,val}.txt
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

import pandas as pd

from config import get_param

RAW_LABEL_DEFAULT = _KP('E:/kunai/data/imaging/CT/label.csv')


def generate_label_split(label_file=None, save_dir='split_info', test_size=0.3, random_state=0):
    """生成带 group 列的 label-RND-0.csv。

    影像组学 pipeline（train.run_radiomics_pipeline）依赖一个含 ID/group/label 三列
    的标签文件来做 train/test 划分（group == 'train' 为训练集）。
    """
    from sklearn.model_selection import train_test_split

    label_file = label_file or get_param('raw_label_file', RAW_LABEL_DEFAULT)
    os.makedirs(save_dir, exist_ok=True)

    data = pd.read_csv(label_file)
    id_col = 'ID' if 'ID' in data.columns else data.columns[0]
    if 'label' not in data.columns:
        raise ValueError(f"标签文件缺少 label 列: {label_file}")

    y = data['label'].astype(int)
    idx = range(len(data))
    try:
        tr_idx, va_idx = train_test_split(
            idx, test_size=test_size, random_state=random_state, stratify=y)
    except Exception:
        tr_idx, va_idx = train_test_split(
            idx, test_size=test_size, random_state=random_state)

    data = data.copy()
    data['group'] = 'test'
    data.loc[list(tr_idx), 'group'] = 'train'

    out = data[[id_col, 'group', 'label']]
    out_path = os.path.join(save_dir, 'label-RND-0.csv')
    out.to_csv(out_path, index=False)
    n_tr = int((data['group'] == 'train').sum())
    n_te = int((data['group'] == 'test').sum())
    print(f"[data] 生成 {out_path}：共 {len(data)} 样本（train={n_tr}, test={n_te}）")
    return out_path


def generate_patch_splits(patch_dir=None, label_file=None, save_dir='split_info'):
    """遍历病理 patch 目录，按样本 ID 匹配带 group 的 label split，生成
    split_info/{train,val}.txt（每行 `绝对路径\\t标签`）与 labels.txt。

    病理样本通常是影像样本的子集（例：影像 237 例、病理 91 例），
    分组沿用 label-RND-0.csv 的 train/test 划分，保证多模态分组一致。
    """
    patch_dir = patch_dir or get_param('data_pattern', None)
    os.makedirs(save_dir, exist_ok=True)

    if not patch_dir or not os.path.isdir(patch_dir):
        print(f"[data] 病理 patch 目录不存在: {patch_dir}")
        print("[data] 提示：需先在 GPU 端把 .svs 切成 patch 后再跑病理 DL。")
        return

    # 带 group 的 label split（不存在则先生成）
    label_split = label_file or os.path.join(save_dir, 'label-RND-0.csv')
    if not os.path.exists(label_split):
        generate_label_split(save_dir=save_dir)
    label_data = pd.read_csv(label_split)
    label_data['ID'] = label_data['ID'].astype(str).map(
        lambda x: x.replace('.nii.gz', '').replace('.nii', ''))

    train_lines, val_lines = [], []
    for root, _dirs, files in os.walk(patch_dir):
        for f in files:
            if not any(f.endswith(ext) for ext in ('.jpg', '.png', '.bmp')):
                continue
            patch_path = os.path.join(root, f)
            sample_id = os.path.basename(root)
            match = label_data[label_data['ID'] == sample_id]
            if len(match) == 0:
                continue
            group = match.iloc[0].get('group', 'train')
            label_val = match.iloc[0]['label']
            line = f"{patch_path}\t{label_val}"
            if group == 'train':
                train_lines.append(line)
            else:
                val_lines.append(line)

    with open(os.path.join(save_dir, 'train.txt'), 'w') as f:
        f.write('\n'.join(train_lines))
    with open(os.path.join(save_dir, 'val.txt'), 'w') as f:
        f.write('\n'.join(val_lines))
    # labels.txt：类别列表
    labels = sorted({str(l) for l in label_data['label'].astype(str)})
    with open(os.path.join(save_dir, 'labels.txt'), 'w') as f:
        f.write('\n'.join(labels))
    print(f"[data] 生成 {len(train_lines)} 条 train patch、{len(val_lines)} 条 val patch"
          f"（labels={labels}）")


if __name__ == '__main__':
    generate_label_split()
    generate_patch_splits()
