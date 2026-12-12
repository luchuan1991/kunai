# -*- coding: UTF-8 -*-
import os
from typing import List, Union

import numpy as np
import torch
import torch.nn as nn

from meddl.backbones._logger import logger
from meddl.backbones.core import create_model
from meddl.backbones.models.fusion.structure.ViT import Transformer
from meddl.backbones.models.end2end import get_encoder, BaseDNNNet

__all__ = ['ZkeyNetUltra', 'ZkeyTransNetUltra']
os.environ['KMP_DUPLICATE_LIB_OK'] = 'True'


class ZkeyNetUltra(nn.Module):
    def __init__(self, *inputs, task_settings: dict, kwarg_inputs=None, fusion_settings=None):
        super(ZkeyNetUltra, self).__init__()
        if len(inputs) and kwarg_inputs is not None:
            logger.warning(f'inputs and kwargs_input can not be set simultaneously, use `inputs`!')
        if len(inputs):
            self.layers = nn.ModuleList()
            for i in inputs:
                self.layers.append(get_encoder(i))
            total_features = sum([l.last_unit for l in self.layers])
        else:
            self.layers = nn.ModuleDict()
            for k, v in kwarg_inputs.items():
                self.layers[k] = get_encoder(v)
            total_features = sum([v.last_unit for v in self.layers.values()])
        if fusion_settings is not None:
            self.has_fusion = True
            self.fusion = BaseDNNNet(input_dim=total_features, **fusion_settings)
            total_features = fusion_settings['hidden_unit'][-1]
        else:
            self.has_fusion = False
        self.task_spec_layers = nn.ModuleDict()
        for k, v in task_settings.items():
            if k not in ['recon']:
                self.task_spec_layers[k] = nn.Linear(total_features, v['num_classes'] if 'num_classes' in v else 1)

    def forward(self, x):
        if isinstance(self.layers, nn.ModuleList):
            assert isinstance(x, list) and len(x) == len(self.layers)
            outputs = [layer(data) for data, layer in zip(x, self.layers)]
        else:
            assert isinstance(x, dict)
            outputs = []
            for k, v in self.layers.items():
                outputs.append(v(x[k]))
        concat_features = torch.cat(outputs, dim=1)
        if self.has_fusion:
            concat_features = self.fusion(concat_features)
        y = {k: v(concat_features) for k, v in self.task_spec_layers.items()}
        return y


class ZkeyTransNetUltra(nn.Module):
    def __init__(self, *inputs, task_settings: dict, kwarg_inputs=None,
                 trans_dim: int = 64, depth=2, heads=8, mlp_dim=512, pool='cls',
                 dim_head=64, dropout=0.):
        super(ZkeyTransNetUltra, self).__init__()
        self.pool = pool
        if len(inputs) and kwarg_inputs is not None:
            logger.warning(f'inputs and kwargs_input can not be set simultaneously, use `inputs`!')
        if len(inputs):
            self.layers = nn.ModuleList()
            for i in inputs:
                self.layers.append(get_encoder(i, trans_dim=trans_dim))
        else:
            self.layers = nn.ModuleDict()
            for k, v in kwarg_inputs.items():
                self.layers[k] = get_encoder(v, trans_dim=trans_dim)

        self.transformer = Transformer(trans_dim, depth, heads, dim_head, mlp_dim, dropout)
        self.to_latent = nn.Identity()
        if 'recon' in task_settings:
            recon_feature_len = task_settings['recon']['feature_len']
            self.recon = nn.Linear(trans_dim, recon_feature_len)
        else:
            self.recon = None
            recon_feature_len = 0
        # 任务层
        self.task_spec_layers = nn.ModuleDict()
        for k, v in task_settings.items():
            self.task_spec_layers[k] = nn.Linear(trans_dim + recon_feature_len,
                                                 v['num_classes'] if 'num_classes' in v else 1)

    def forward(self, x):
        if isinstance(self.layers, nn.ModuleList):
            assert isinstance(x, list) and len(x) == len(self.layers)
            outputs = [torch.unsqueeze(layer(data), dim=1) for data, layer in zip(x, self.layers)]
        else:
            assert isinstance(x, dict)
            outputs = []
            for k, v in self.layers.items():
                outputs.append(torch.unsqueeze(v(x[k]), dim=1))

        concat_features = torch.cat(outputs, dim=1)

        trans = self.transformer(concat_features)  # , register_hook=register_hook
        trans = trans.mean(dim=1)  # if self.pool == 'mean' else x[:, 0]

        trans = self.to_latent(trans)
        if self.recon is not None:
            recon = self.recon(trans)
            trans = torch.concat([trans, recon], dim=1)
            y = {k: v(trans) for k, v in self.task_spec_layers.items()}
            y['recon'] = recon
        else:
            y = {k: v(trans) for k, v in self.task_spec_layers.items()}
        return y


if __name__ == '__main__':
    # base_model = BaseDNNNet(10, [100, 1000, 20], [0.5] * 3)
    # print(base_model)
    config = {'input_dim': 8, 'hidden_unit': [32, 64, 128, 32], 'dropout': 0.5, 'encoder': 'dnn'}
    confi2 = {'image_type': '2d', 'model_name': 'resnet50', 'encoder': 'cnn'}
    input_s = {'r': config}
    task_s = {'c': {'label_file': r'C:\Users\zkey\Desktop\demo/label.csv',
                    'type': 'clf', 'num_classes': 2},
              'recon': {'label_file': r"C:\Users\zkey\Desktop\demo\clinical.csv",
                        'type': 'recon', 'feature_len': 8}
              }
    cosnet = ZkeyTransNetUltra(kwarg_inputs=input_s, task_settings=task_s, )
    print(cosnet({
        'r': torch.tensor(np.ones([2, 8]), dtype=torch.float32),
    }))
    print(cosnet)

    # model = get_encoder({'image_type': '2d', 'model_name': 'resnext101_32x8d', 'encoder': 'cnn'}, trans_dim=64)
    # print(model.last_unit)
    # print(model(torch.tensor(np.ones([2, 3, 224, 224]), dtype=torch.float32)).shape)
