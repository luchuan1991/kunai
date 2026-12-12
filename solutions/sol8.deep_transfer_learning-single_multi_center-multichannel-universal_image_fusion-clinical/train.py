# -*- coding: utf-8 -*-
"""
train.py —— sol8 深度学习模型训练 (Step1)。

多通道万能图像融合：对每个 task_type × model_name 组合，
用 in_channels 通道的两通道 npy 数据训练分类模型。

用法：python main.py --mode train
"""
import os
from collections import namedtuple

from config import get_param  # unified config loader


def run(config_path="config.yaml"):
    from zkey_algo.classification.run_classification import main as clf_main

    compare_settings = get_param("compare_settings", None)
    assert compare_settings, "config.yaml 缺少 compare_settings"

    train_f = get_param("train_file", "split_info/train-RND-0.txt")
    val_f = get_param("val_file", "split_info/val-RND-0.txt")
    labels_f = "split_info/labels.txt"
    model_root = get_param("model_root", "dl_models")
    epoch = get_param("epoch", 3)
    pretrained = get_param("pretrained", False)
    batch_size = get_param("batch_size", 32)

    for task_type, dp, ic in zip(compare_settings["task_types"],
                                 compare_settings["data_patterns"],
                                 compare_settings["in_channels"]):
        for model_name in compare_settings["model_names"]:
            params = dict(train=train_f,
                          valid=val_f,
                          labels_file=labels_f,
                          data_pattern=dp,
                          j=0,
                          max2use=None,
                          val_max2use=None,
                          batch_balance=False,
                          normalize_method="imagenet",
                          model_name=model_name,
                          vit_settings={"patch_size": 64, "dim": 1024, "depth": 6,
                                        "heads": 16, "mlp_dim": 768},
                          gpus=[0],
                          batch_size=batch_size,
                          epochs=epoch,
                          init_lr=0.01,
                          optimizer="sgd",
                          retrain=None,
                          model_root=os.path.join(model_root, task_type),
                          add_date=False,
                          iters_start=0,
                          iters_verbose=1,
                          save_per_epoch=False,
                          in_channels=ic,
                          pretrained=pretrained)
            print(f"[train] task={task_type} model={model_name} in_channels={ic} "
                  f"epochs={epoch}")
            Args = namedtuple("Args", params)
            clf_main(Args(**params))
