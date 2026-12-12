"""
Sol27 train 模式：2D + 2.5D 深度学习生存模型训练。

调用 zkey_algo.survival.run_survival.main（开源实现），
对 config 中的每个 model_name 分别训练：
  - 2D：crop2d 的 .png（in_channels=3）
  - 2.5D：crop25d 的 .npy（in_channels=config 的 in_channels，即 5）

产出 {model_root}/{model}/viz/BST_{TRAIN,VAL,TEST}_RESULTS.txt 与 best_model.pth。
"""
import os
from collections import namedtuple

from config import get_param


def _train_branch(data_pattern, train_f, val_f, test_f, model_root,
                  in_channels, tag):
    from zkey_algo.survival.run_survival import main as sur_main

    for model_name in get_param('model_names', []):
        params = dict(
            train=train_f,
            valid=val_f,
            test=test_f,
            labels_file=None,
            data_pattern=data_pattern,
            j=0,
            in_channels=in_channels,
            normalize_method='imagenet',
            model_name=model_name,
            vit_settings={'patch_size': 64, 'dim': 1024, 'depth': 6,
                          'heads': 16, 'mlp_dim': 2048},
            gpus=[0],
            batch_size=32,
            epochs=get_param('epoch', 50),
            init_lr=0.001,
            optimizer='sgd',
            retrain='',
            model_root=model_root,
            add_date=False,
            iters_start=0,
            iters_verbose=1,
            save_per_epoch=True,
            pretrained=True,
        )
        Args = namedtuple('Args', params)
        print(f'[train {tag}] 开始训练 {model_name} (in_channels={in_channels})')
        sur_main(Args(**params))


def run():
    os.environ.setdefault('KMP_DUPLICATE_LIB_OK', 'TRUE')

    # ---- 2D ----
    _train_branch(
        data_pattern=get_param('data_pattern'),
        train_f=get_param('train_file'),
        val_f=get_param('val_file'),
        test_f=get_param('test_file'),
        model_root=get_param('model_root', 'dl_models'),
        in_channels=3,
        tag='2D',
    )

    # ---- 2.5D ----
    _train_branch(
        data_pattern=get_param('data25d_pattern'),
        train_f=get_param('train25d_file'),
        val_f=get_param('val25d_file'),
        test_f=get_param('test25d_file'),
        model_root=get_param('model25d_root', 'dl25d_models'),
        in_channels=get_param('in_channels', 5),
        tag='2.5D',
    )


if __name__ == '__main__':
    run()
