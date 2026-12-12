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


class TransGI(nn.Module):
    def __init__(self, inputs: dict, fusion_settings, task_settings: dict,
                 trans_dim: int = 64, depth=2, heads=8, mlp_dim=512, pool='cls',
                 dim_head=64, dropout=0.):
        super(TransGI, self).__init__()
        self.pool = pool
        self.layers = {}
        self.num_features = {}
        assert isinstance(inputs, dict), f"输入必须是dict类型。"
        self.layers = nn.ModuleDict()
        for g, gs in inputs.items():
            total_features = 0
            for k, v in gs.items():
                self.layers[f"{g}_{k}"] = get_encoder(v, trans_dim=None)
                total_features += v['hidden_unit'][-1]
            self.num_features[f"{g}"] = total_features

        self.fusion_settings = fusion_settings
        for fusion in fusion_settings:
            logger.info(f"正在构建融合分支：{fusion}")
            a, b = fusion.split('|')
            self.layers[fusion] = DualCrossAttentionModule(self.num_features[a], self.num_features[b])
            self.num_features[fusion] = 2 * (self.num_features[a] + self.num_features[b])
            if trans_dim is not None:
                self.layers[f'{fusion}_trans'] = nn.Linear(self.num_features[fusion], trans_dim)

        self.transformer = Transformer(trans_dim, depth, heads, dim_head, mlp_dim, dropout)
        self.to_latent = nn.Identity()
        # 任务层
        self.task_spec_layers = nn.ModuleDict()
        for k, v in task_settings.items():
            self.task_spec_layers[k] = nn.Linear(trans_dim, v['num_classes'] if 'num_classes' in v else 1)

    def forward(self, x):
        assert isinstance(x, dict)
        outputs = {}
        for g, gs in x.items():
            o = []
            for k, v in gs.items():
                o.append(self.layers[f"{g}_{k}"](v))
            outputs[g] = torch.cat(o, dim=-1)
            # print(outputs[g].shape)
        for fusion in self.fusion_settings:
            a, b = fusion.split('|')
            group_fusion = self.layers[f"{fusion}"](outputs[a], outputs[b])
            if f'{fusion}_trans' in self.layers:
                outputs[f"{fusion}_out"] = self.layers[f'{fusion}_trans'](group_fusion)
            else:
                outputs[f"{fusion}_out"] = group_fusion
            # print(group_fusion.shape)
        concat_features = torch.cat([torch.unsqueeze(outputs[f"{f}_out"], dim=1) for f in self.fusion_settings], dim=1)
        # print(concat_features.shape)
        trans = self.transformer(concat_features)  # , register_hook=register_hook
        trans = trans.mean(dim=1)  # if self.pool == 'mean' else x[:, 0]

        trans = self.to_latent(trans)
        y = {k: v(trans) for k, v in self.task_spec_layers.items()}
        return y


if __name__ == '__main__':
    # base_model = BaseDNNNet(10, [100, 1000, 20], [0.5] * 3)
    # print(base_model)
    input_s = {"T1Habitat": {'H1': {'input_dim': 8, 'hidden_unit': [32, 32], 'dropout': 0.5, 'encoder': 'dnn'},
                             'H2': {'input_dim': 8, 'hidden_unit': [32, 32], 'dropout': 0.5, 'encoder': 'dnn'},
                             'H3': {'input_dim': 8, 'hidden_unit': [64, 128, 32], 'dropout': 0.5, 'encoder': 'dnn'}},
               'T1Peri': {'T1Peri': {'input_dim': 8, 'hidden_unit': [32, 64], 'dropout': 0.5, 'encoder': 'dnn'}
                          },
               "T1CEHabitat": {'H1': {'input_dim': 8, 'hidden_unit': [32, 32], 'dropout': 0.5, 'encoder': 'dnn'},
                             'H2': {'input_dim': 8, 'hidden_unit': [32, 32], 'dropout': 0.5, 'encoder': 'dnn'},},
               'T1CEPeri': {'T1CEPeri': {'input_dim': 8, 'hidden_unit': [32, 64], 'dropout': 0.5, 'encoder': 'dnn'}
                          },
               "T2Habitat": {'H1': {'input_dim': 8, 'hidden_unit': [32, 32], 'dropout': 0.5, 'encoder': 'dnn'},
                             'H2': {'input_dim': 8, 'hidden_unit': [32, 32], 'dropout': 0.5, 'encoder': 'dnn'},
                             'H3': {'input_dim': 8, 'hidden_unit': [64, 128, 32], 'dropout': 0.5, 'encoder': 'dnn'},
                             'H4': {'input_dim': 8, 'hidden_unit': [64, 128, 32], 'dropout': 0.5, 'encoder': 'dnn'}},
               'T2Peri': {'T2Peri': {'input_dim': 8, 'hidden_unit': [32, 64], 'dropout': 0.5, 'encoder': 'dnn'}
                          }
               }
    # input_s = {'r': config, 'c': confi2}
    task_s = {'c': {'label_file': r'C:\Users\zkey\Desktop\demo\20250627\Demodata/label.csv',
                    'type': 'clf', 'num_classes': 2}}
    cosnet = TransGI(inputs=input_s, fusion_settings=['T1Habitat|T1Peri'], task_settings=task_s, trans_dim=64)
    # print(cosnet)
    print(cosnet(
        {"T1Habitat": {'H1': torch.tensor(np.ones([2, 8]), dtype=torch.float32),
                       'H2': torch.tensor(np.ones([2, 8]), dtype=torch.float32),
                       'H3': torch.tensor(np.ones([2, 8]), dtype=torch.float32)},
         'T1Peri': {'T1Peri': torch.tensor(np.ones([2, 8]), dtype=torch.float32)},
         "T1CEHabitat": {'H1': torch.tensor(np.ones([2, 8]), dtype=torch.float32),
                       'H2': torch.tensor(np.ones([2, 8]), dtype=torch.float32)},
         'T1CEPeri': {'T1CEPeri': torch.tensor(np.ones([2, 8]), dtype=torch.float32)},
         "T2Habitat": {'H1': torch.tensor(np.ones([2, 8]), dtype=torch.float32),
                       'H2': torch.tensor(np.ones([2, 8]), dtype=torch.float32),
                       'H3': torch.tensor(np.ones([2, 8]), dtype=torch.float32),
                       'H4': torch.tensor(np.ones([2, 8]), dtype=torch.float32)},
         'T2Peri': {'T2Peri': torch.tensor(np.ones([2, 8]), dtype=torch.float32)},
         }))
    # print(cosnet)

    # model = get_encoder({'image_type': '2d', 'model_name': 'resnext101_32x8d', 'encoder': 'cnn'}, trans_dim=64)
    # print(model.last_unit)
    # print(model(torch.tensor(np.ones([2, 3, 224, 224]), dtype=torch.float32)).shape)
