# -*- coding: UTF-8 -*-
import os
from typing import List, Union

import numpy as np
import torch
import torch.nn as nn

from meddl.backbones._logger import logger
from meddl.backbones.core import create_model
from meddl.backbones.models.end2end.atten.cross_atten import DualCrossAttentionModule
from meddl.backbones.models.fusion.structure.ViT import Transformer
from meddl.backbones.models.end2end import get_encoder
from meddl.backbones.models.end2end.cnn_encoder.resnet2d import resnet50_2d
from meddl.backbones.models.end2end.cnn_encoder.resnet3d import resnet50_3d


class DualResNet(nn.Module):
    def __init__(self, inputs: dict, task_settings: dict,
                 trans_dim: int = 64, depth=2, heads=8, mlp_dim=512,
                 dim_head=64, dropout=0.):
        super(DualResNet, self).__init__()
        if inputs.get('before', '2D') == '2D':
            self.before_encoder = resnet50_2d(pretrained=True, trans_dim=trans_dim)
        else:
            self.before_encoder = resnet50_3d(pretrained=True, trans_dim=trans_dim, in_channels=1)

        if inputs.get('after', '3D') == '3D':
            self.after_encoder = resnet50_3d(pretrained=True, trans_dim=trans_dim, in_channels=1)
        else:
            self.after_encoder = resnet50_2d(pretrained=True, trans_dim=trans_dim)

        self.dual_atten = DualCrossAttentionModule(trans_dim, trans_dim, with_sub=True)
        self.transformer = Transformer(5 * trans_dim, depth, heads, dim_head, mlp_dim, dropout)
        self.to_latent = nn.Identity()
        # 任务层
        self.task_spec_layers = nn.ModuleDict()
        # self.task_spec_layers['OS'] = nn.Linear(4 * trans_dim, 1)
        # self.task_spec_layers['PFS'] = nn.Linear(4 * trans_dim, 1)
        for task, settings in task_settings.items():
            task_type = settings['type']
            if task_type == 'clf':
                self.task_spec_layers[task] = nn.Linear(5 * trans_dim, settings['num_classes'])
            elif task_type == 'sur':
                self.task_spec_layers[task] = nn.Linear(5 * trans_dim, 1)

    def forward(self, x):
        if isinstance(x, list) and len(x) == 2:
            before, after = x
        elif isinstance(x, dict):
            before = x['before']
            after = x['after']
        else:
            shape = x.shape
            before = x[0:shape[0] // 2, ...]
            after = x[shape[0] // 2:, ...]
            # print(before.shape, after.shape)
            # raise ValueError('输入数据有问题！')
        before_features = self.before_encoder(before)
        after_features = self.after_encoder(after)
        atten_features = self.dual_atten(before_features, after_features)
        # print(atten_features.shape)
        trans = self.transformer(torch.unsqueeze(atten_features, 1))
        # print(trans.shape)
        trans = trans.mean(dim=1)  # if self.pool == 'mean' else x[:, 0]
        # print(trans.shape)
        trans = self.to_latent(trans)
        # y = {k: self.task_spec_layers[k](trans) for k in self.task_spec_layers}
        y = self.task_spec_layers['pcr'](trans)
        return y


if __name__ == '__main__':
    indata1 = torch.rand([2, 3, 224, 224])
    indata2 = torch.rand([2, 3, 224, 224])
    task_s = {
        'pcr': {'task_column': 'label', 'type': 'clf', 'num_classes': 2},
    }
    model = DualResNet({'before': '2D', 'after': '2D'}, task_settings=task_s)
    y_pred = model([indata2, indata1])
    print(y_pred)
    # for param in model.params:
