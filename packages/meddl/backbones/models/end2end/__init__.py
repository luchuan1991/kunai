# -*- coding: UTF-8 -*-
import os
from typing import List, Union

import numpy as np
import torch
import torch.nn as nn

from meddl.backbones._logger import logger

# Zkey 核心（core.create_model 模型工厂）已随加密算法剥离。此处做优雅降级：
# 保留 import 链不断，仅当实际调用 create_model 时才报清晰的 NotImplementedError，
# 引导用户基于 backbones 模型库 + 标准 PyTorch 重建端到端 CNN encoder。
try:
    from meddl.backbones.core import create_model
except ImportError:

    def create_model(*_args, **_kwargs):
        raise NotImplementedError(
            "Zkey 核心 create_model 模型工厂已随加密算法剥离（见 packages/meddl/README.md）。"
            "端到端 CNN encoder 请基于 backbones 模型库 + 标准 PyTorch 重建。"
        )

from meddl.backbones.models.end2end.cnn_encoder.resnet2d import *


class BaseDNNNet(nn.Module):
    def __init__(self, input_dim: int, hidden_unit: List[int], dropout: Union[List[float], float] = None, **kwargs):
        super(BaseDNNNet, self).__init__()
        if dropout is None:
            dropout = [0] * len(hidden_unit)
        elif isinstance(dropout, (int, float)):
            dropout = [dropout] * len(hidden_unit)
        assert len(hidden_unit) == len(dropout)
        self.input_dim = input_dim
        self.hidden_unit = hidden_unit
        self.f_hidden_unit = [input_dim] + hidden_unit
        self.dropout = dropout
        dnn_units = []
        for former_unit, this_unit, dropout_prob in zip(self.f_hidden_unit, self.hidden_unit, self.dropout):
            dnn_unit = nn.Sequential(nn.Dropout(dropout_prob),
                                     nn.Linear(former_unit, this_unit),
                                     nn.ReLU(inplace=True))
            dnn_units.append(dnn_unit)
        self.layers = nn.Sequential(*dnn_units)

    def forward(self, x):
        return self.layers(x)

    @property
    def last_unit(self):
        return self.hidden_unit[-1]


def _check_drop(settings):
    dropout_settings = settings.get('dropout', None)
    hidden_len = len(settings['hidden_unit'])
    if dropout_settings is None:
        settings['dropout'] = [0] * hidden_len
    elif isinstance(dropout_settings, (list, tuple)):
        dropout_settings = list(dropout_settings)
        if dropout_settings[0] > 0:
            logger.warning(f'Dropout at input {dropout_settings[0]} may damage accuracy. We set to 0!')
            dropout_settings[0] = 0
            settings['dropout'] = dropout_settings
    elif isinstance(dropout_settings, (int, float)):
        if dropout_settings > 0:
            logger.info(f'Dropout at input {dropout_settings} may damage accuracy. We set to 0!')
        settings['dropout'] = [0] + [dropout_settings] * (hidden_len - 1)
    else:
        raise ValueError(f"dropout type{type(dropout_settings)} not found!")
    assert all(0 <= s < 1 for s in settings['dropout'])
    return settings


def get_encoder(config: dict, trans_dim=None):
    if config['encoder'] == 'dnn':
        if 'model_name' in config:
            layer = config['model_name']
            if trans_dim is not None:
                assert 'feature_dim' in config
                fc = nn.Linear(config['feature_dim'], trans_dim)
                layer = nn.Sequential(layer, fc)
            return layer
        else:
            if trans_dim is not None:
                config['hidden_unit'].append(trans_dim)
            return BaseDNNNet(**_check_drop(config))
    elif config['encoder'] == 'cnn':
        if config['image_type'].lower() == '2d':
            if isinstance(config['model_name'], str):
                model_name = config['model_name'].lower()
                layer = create_model(f"end2end.{model_name}_{config['image_type']}",
                                     pretrained=config.get('pretrained', False), trans_dim=trans_dim)
            else:
                layer = config['model_name']
                if trans_dim is not None:
                    assert 'feature_dim' in config
                    fc = nn.Linear(config['feature_dim'], trans_dim)
                    layer = nn.Sequential(layer, fc)
        else:
            raise ValueError(f"设置有问题：{config}, CNN作为encoder时，目前只支持2d图像的resnet|自定义模型!")
        return layer
