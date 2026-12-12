# -*- coding: UTF-8 -*-
import os
from typing import List, Union

import numpy as np
import torch
import torch.nn as nn

from meddl.backbones._logger import logger
from meddl.backbones.models.fusion.structure.ViT import Transformer

__all__ = ['CostumeNet', 'ZkeyNet', 'ZkeyTransNet']
os.environ['KMP_DUPLICATE_LIB_OK'] = 'True'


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


class CostumeNet(nn.Module):
    def __init__(self, *inputs, kwarg_inputs=None, output_unit=2):
        super(CostumeNet, self).__init__()
        self.output_unit = output_unit
        if len(inputs) and kwarg_inputs is not None:
            logger.warning(f'inputs and kwargs_input can not be set simultaneously, use `inputs`!')
        if len(inputs):
            self.layers = nn.ModuleList()
            for i in inputs:
                self.layers.append(BaseDNNNet(**_check_drop(i)))
            total_features = sum([l.last_unit for l in self.layers])
        else:
            self.layers = nn.ModuleDict()
            for k, v in kwarg_inputs.items():
                self.layers[k] = BaseDNNNet(**_check_drop(v))
            total_features = sum([v.last_unit for v in self.layers.values()])
        self.task_spec_layer = nn.Linear(total_features, output_unit)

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
        y = self.task_spec_layer(concat_features)
        return y


class ZkeyNet(nn.Module):
    def __init__(self, *inputs, task_settings: dict, kwarg_inputs=None, fusion_settings=None):
        super(ZkeyNet, self).__init__()
        if len(inputs) and kwarg_inputs is not None:
            logger.warning(f'inputs and kwargs_input can not be set simultaneously, use `inputs`!')
        if len(inputs):
            self.layers = nn.ModuleList()
            for i in inputs:
                self.layers.append(BaseDNNNet(**_check_drop(i)))
            total_features = sum([l.last_unit for l in self.layers])
        else:
            self.layers = nn.ModuleDict()
            for k, v in kwarg_inputs.items():
                self.layers[k] = BaseDNNNet(**_check_drop(v))
            total_features = sum([v.last_unit for v in self.layers.values()])
        if fusion_settings is not None:
            self.has_fusion = True
            self.fusion = BaseDNNNet(input_dim=total_features, **fusion_settings)
            total_features = fusion_settings['hidden_unit'][-1]
        else:
            self.has_fusion = False
        self.task_spec_layers = nn.ModuleDict()
        for k, v in task_settings.items():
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


class ZkeyTransNet(nn.Module):
    def __init__(self, *inputs, task_settings: dict, kwarg_inputs=None,
                 trans_dim: int = 64, depth=2, heads=8, mlp_dim=512, pool='cls',
                 dim_head=64, dropout=0.):
        super(ZkeyTransNet, self).__init__()
        self.pool = pool
        if len(inputs) and kwarg_inputs is not None:
            logger.warning(f'inputs and kwargs_input can not be set simultaneously, use `inputs`!')
        if len(inputs):
            self.layers = nn.ModuleList()
            for i in inputs:
                i['hidden_unit'].append(trans_dim)
                self.layers.append(BaseDNNNet(**_check_drop(i)))
            total_features = sum([l.last_unit for l in self.layers])
        else:
            self.layers = nn.ModuleDict()
            for k, v in kwarg_inputs.items():
                v['hidden_unit'].append(trans_dim)
                self.layers[k] = BaseDNNNet(**_check_drop(v))
            total_features = sum([v.last_unit for v in self.layers.values()])

        self.transformer = Transformer(trans_dim, depth, heads, dim_head, mlp_dim, dropout)
        self.to_latent = nn.Identity()
        # 任务层
        self.task_spec_layers = nn.ModuleDict()
        for k, v in task_settings.items():
            self.task_spec_layers[k] = nn.Linear(trans_dim, v['num_classes'] if 'num_classes' in v else 1)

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
        trans = trans.mean(dim=1) #if self.pool == 'mean' else x[:, 0]

        trans = self.to_latent(trans)
        y = {k: v(trans) for k, v in self.task_spec_layers.items()}
        return y


if __name__ == '__main__':
    # base_model = BaseDNNNet(10, [100, 1000, 20], [0.5] * 3)
    # print(base_model)
    config = {'input_dim': 8, 'hidden_unit': [32, 64, 128, 32], 'dropout': 0.5}
    confi2 = {'input_dim': 8, 'hidden_unit': [32, 64, 128, 32], 'dropout': 0.5}
    input_s = {'r': config, 'c': confi2}
    task_s = {'c': {'label_file': r'C:\Users\zkey\Desktop\demo\20250627\Demodata/label.csv',
                    'type': 'clf', 'num_classes': 2},
              's': {'label_file': r'C:\Users\zkey\Desktop\demo\20250627\Demodata/label-RND-0.csv',
                    'type': 'sur', 'event_column': 'event', 'duration_column': 'duration'}}
    cosnet = ZkeyNet(kwarg_inputs=input_s, task_settings=task_s,
                       fusion_settings={'hidden_unit': [10], 'dropout':0.5})
    # print(cosnet({
    #     'r': torch.tensor(np.ones([16, 8]), dtype=torch.float32),
    #     'c': torch.tensor(np.ones([16, 8]), dtype=torch.float32),
    # }))
    print(cosnet)
