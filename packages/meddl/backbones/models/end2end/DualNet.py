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
    def __init__(self, inputs: dict,
                 trans_dim: int = 64, depth=2, heads=8, mlp_dim=512,
                 dim_head=64, dropout=0.):
        super(DualResNet, self).__init__()
        if inputs.get('brain_encoder', '2D') == '2D':
            self.brain_encoder = resnet50_2d(pretrained=True, trans_dim=trans_dim)
        else:
            self.brain_encoder = resnet50_3d(pretrained=True, trans_dim=trans_dim, in_channels=1)
        self.brain_respond_clf = nn.Linear(trans_dim, 2)
        self.brain_hyper_clf = nn.Linear(trans_dim, 2)

        if inputs.get('lung_encoder', '3D') == '3D':
            self.lung_encoder = resnet50_3d(pretrained=True, trans_dim=trans_dim, in_channels=1)
        else:
            self.lung_encoder = resnet50_2d(pretrained=True, trans_dim=trans_dim)

        self.lung_respond_clf = nn.Linear(trans_dim, 2)
        self.lung_hyper_clf = nn.Linear(trans_dim, 2)

        self.dual_atten = DualCrossAttentionModule(trans_dim, trans_dim)
        self.transformer = Transformer(4 * trans_dim, depth, heads, dim_head, mlp_dim, dropout)
        self.to_latent = nn.Identity()
        # 任务层
        self.task_spec_layers = nn.ModuleDict()
        self.task_spec_layers['OS'] = nn.Linear(4 * trans_dim, 1)
        # self.task_spec_layers['PFS'] = nn.Linear(4 * trans_dim, 1)
        self.task_spec_layers['response'] = nn.Linear(4 * trans_dim, 4)
        self.task_spec_layers['hyper'] = nn.Linear(4 * trans_dim, 2)
        # self.task_spec_layers['brain_respond'] = self.brain_respond_clf
        # self.task_spec_layers['brain_hyperprogression'] = self.brain_hyper_clf
        # self.task_spec_layers['lung_respond'] = self.lung_respond_clf
        # self.task_spec_layers['lung_hyperprogression'] = self.lung_hyper_clf

    def forward(self, x):
        if isinstance(x, list) and len(x) == 2:
            brain, lung = x
        elif isinstance(x, dict):
            brain = x['brain']
            lung = x['lung']
        else:
            raise ValueError('输入数据有问题！')
        brain_features = self.brain_encoder(brain)
        lung_features = self.lung_encoder(lung)
        atten_features = self.dual_atten(brain_features, lung_features)
        # print(atten_features.shape)
        trans = self.transformer(torch.unsqueeze(atten_features, 1))
        trans = trans.mean(dim=1)  # if self.pool == 'mean' else x[:, 0]
        trans = self.to_latent(trans)
        y = {k: self.task_spec_layers[k](trans) for k in ['OS', 'response', 'hyper']}
        # y.update({k: self.task_spec_layers[k](brain_features) for k in ['brain_respond', 'brain_hyperprogression']})
        # y.update({k: self.task_spec_layers[k](brain_features) for k in ['lung_respond', 'lung_hyperprogression']})
        return y


if __name__ == '__main__':
    indata1 = torch.rand([2, 1, 16, 48, 48])
    indata2 = torch.rand([2, 3, 224, 224])
    model = DualResNet({'brain_encoder': '2D', 'lung_encoder': '3D'})
    y_pred = model([indata2, indata1])
    print(y_pred)
    # for param in model.params:
