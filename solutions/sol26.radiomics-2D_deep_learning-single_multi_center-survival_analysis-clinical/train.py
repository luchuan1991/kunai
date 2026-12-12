"""
Sol26 train 模式：2D 深度学习生存模型训练。

调用 zkey_algo.survival.run_survival.main（开源实现），
对 config 中的每个 model_name 训练一个单输出风险分数模型，
产出 dl_models/{model}/viz/BST_{TRAIN,VAL,TEST}_RESULTS.txt 与 best_model.pth。
"""
import os
from collections import namedtuple

from config import get_param


def run():
    os.environ.setdefault('KMP_DUPLICATE_LIB_OK', 'TRUE')

    from zkey_algo.survival.run_survival import main as sur_main

    train_f = get_param('train_file', 'split_info/train-RND-0.txt')
    val_f = get_param('val_file', 'split_info/val-RND-0.txt')
    test_f = get_param('test_file', None)
    data_pattern = get_param('data_pattern', None)

    for model_name in get_param('model_names', []):
        params = dict(
            train=train_f,
            valid=val_f,
            test=test_f,
            labels_file=None,
            data_pattern=data_pattern,
            j=0,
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
            model_root=get_param('model_root', 'dl_models'),
            add_date=False,
            iters_start=0,
            iters_verbose=1,
            save_per_epoch=True,
            pretrained=True,
        )
        Args = namedtuple('Args', params)
        sur_main(Args(**params))


if __name__ == '__main__':
    run()
