# -*- coding: UTF-8 -*-

import os
import matplotlib
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from scipy import sparse as sp
import networkx as nx

import torch
import torch.nn as nn
import torch.nn.functional as F
import torch_geometric
from torch_geometric.nn import GCNConv, NNConv, global_max_pool, global_mean_pool
from torch_geometric.data import Data
from torch_scatter import scatter_mean

device = torch.device("cuda:0" if torch.cuda.is_available() else "cpu")


class EdgeNN(nn.Module):
    """
    Design: embedding according to edge type, and then modulated by edge features.
    """

    def __init__(self, in_channels, out_channels, n_edge_types=36):
        super(EdgeNN, self).__init__()
        self.in_channels = in_channels
        self.out_channels = out_channels

        # self.edge_type_embedding = nn.Embedding(n_edge_types, out_channels)
        # self.fc_h = nn.Linear(in_channels, out_channels)
        self.fc_g = nn.Linear(in_channels, out_channels)
        # self.bn = nn.BatchNorm(out_channels, eps=0.001)

    def forward(self, x):
        """
        Args:
            x: [batch_size, n_edges, 1(edge type) + in_channels]

        return: [batch_size, out_channels]
        """
        # y = self.edge_type_embedding(x[..., 0].clone().detach().type(torch.long).to(device))
        # h = self.fc_h(x[..., 1:(self.in_channels + 1)].clone().detach().type(torch.float).to(device))
        # g = self.fc_g(x[..., 1:(self.in_channels + 1)].clone().detach().type(torch.float).to(device))
        # y = y * h + g
        # x = self.bn(x)
        y = self.fc_g(x.clone().detach().type(torch.float).to(device))
        return F.relu(y, inplace=True)


class NucleiNet(torch.nn.Module):
    def __init__(self, in_channels, out_channels, batch=True, hidden_dim=32, edge_features=1, n_edge_types=36):
        """
        Args:
            in_channels: No. of node features
            out_channels: No. of output node features (e.g., No. classes for classification)
            batch: True if from DataLoader; False if single Data object
            edge_features: No. of edge features (excluding edge type)
            n_edge_types: No. of edge types
        """
        super(NucleiNet, self).__init__()
        self.batch = batch
        self.fc_feat_comp = nn.Linear(in_channels, hidden_dim)
        self.conv1 = NNConv(hidden_dim, hidden_dim // 2,
                            EdgeNN(edge_features, hidden_dim * hidden_dim // 2, n_edge_types=n_edge_types),
                            aggr='mean', root_weight=True, bias=True)
        self.conv2 = NNConv(hidden_dim // 2, hidden_dim // 4,
                            EdgeNN(edge_features, hidden_dim * hidden_dim // 8, n_edge_types=n_edge_types),
                            aggr='mean', root_weight=True, bias=True)
        self.conv3 = NNConv(hidden_dim // 4, out_channels,
                            EdgeNN(edge_features, hidden_dim // 4 * out_channels, n_edge_types=n_edge_types),
                            aggr='mean', root_weight=True, bias=True)

    def forward(self, data):
        """
        Args:
            data: Data in torch_geometric.data
        """
        x, edge_index, edge_attr = data.x, data.edge_index, data.edge_attr
        x = self.fc_feat_comp(x)
        # print(x.shape)
        x = self.conv1(x, edge_index, edge_attr)
        x = F.relu(x)
        x = F.dropout(x, training=self.training)
        x = self.conv2(x, edge_index, edge_attr)
        x = F.relu(x)
        x = F.dropout(x, training=self.training)
        x = self.conv3(x, edge_index, edge_attr)
        x = F.relu(x)

        if self.batch:
            x = global_max_pool(x, batch=data.batch).to(device)
        else:
            x = global_max_pool(x, batch=torch.tensor(np.zeros(x.shape[0]), dtype=torch.long).to(device))

        # cell_type = data.cell_type
        # gate = data.cell_type
        # gate = torch.eq(data.cell_type, 1).clone().detach().requires_grad_(False).type(torch.long).to(device)
        # print(np.unique(data.batch.cpu().numpy()))  ## [0, 1, 2, ... BATCH_SIZE-1]
        # print(gate * data.batch)  ## [[0]s, [1]s, .... [BATCH_SIZE - 1]s]
        # if self.batch:
        #     _batch_size = data.batch[-1] + 1
        #     x = scatter_mean(x, gate * (data.batch + 1), dim=0).to(device)[1:_batch_size + 1, :]  # Keep the batches
        #     # print(x.shape)  ## [BATCH_SIZE, 2]
        # else:
        #     x = scatter_mean(x, gate, dim=0).to(device)[1, :]
        # print(x.shape)  ## [2]

        # return F.log_softmax(x, dim=1)
        return x


class NucleiNetMultiTaskSur(torch.nn.Module):
    def __init__(self, in_channels, out_channels=1, batch=True, hidden_dim=32, edge_features=1, n_edge_types=36):
        """
        Args:
            in_channels: No. of node features
            out_channels: No. of output node features (e.g., No. classes for classification)
            batch: True if from DataLoader; False if single Data object
            edge_features: No. of edge features (excluding edge type)
            n_edge_types: No. of edge types
        """
        super(NucleiNetMultiTaskSur, self).__init__()
        self.batch = batch
        self.fc_feat_comp = nn.Linear(in_channels, hidden_dim)
        self.conv1 = NNConv(hidden_dim, hidden_dim // 2,
                            EdgeNN(edge_features, hidden_dim * hidden_dim // 2, n_edge_types=n_edge_types),
                            aggr='mean', root_weight=True, bias=True)
        self.conv2 = NNConv(hidden_dim // 2, hidden_dim // 4,
                            EdgeNN(edge_features, hidden_dim * hidden_dim // 8, n_edge_types=n_edge_types),
                            aggr='mean', root_weight=True, bias=True)
        self.conv3_sur1 = NNConv(hidden_dim // 4, out_channels,
                            EdgeNN(edge_features, hidden_dim // 4 * out_channels, n_edge_types=n_edge_types),
                            aggr='mean', root_weight=True, bias=True)
        self.conv3_sur2 = NNConv(hidden_dim // 4, out_channels,
                            EdgeNN(edge_features, hidden_dim // 4 * out_channels, n_edge_types=n_edge_types),
                            aggr='mean', root_weight=True, bias=True)

    def forward(self, data):
        """
        Args:
            data: Data in torch_geometric.data
        """
        x, edge_index, edge_attr = data.x, data.edge_index, data.edge_attr
        x = self.fc_feat_comp(x)
        # print(x.shape)
        x = self.conv1(x, edge_index, edge_attr)
        x = F.relu(x)
        x = F.dropout(x, training=self.training)
        x = self.conv2(x, edge_index, edge_attr)
        x = F.relu(x)
        x = F.dropout(x, training=self.training)
        x1 = self.conv3_sur1(x, edge_index, edge_attr)
        x2 = self.conv3_sur2(x, edge_index, edge_attr)

        if self.batch:
            x1 = global_mean_pool(x1, batch=data.batch).to(device)
            x2 = global_mean_pool(x2, batch=data.batch).to(device)
        else:
            x1 = global_max_pool(x1, batch=torch.tensor(np.zeros(x1.shape[0]), dtype=torch.long).to(device))
            x2 = global_max_pool(x2, batch=torch.tensor(np.zeros(x2.shape[0]), dtype=torch.long).to(device))

        # cell_type = data.cell_type
        # gate = data.cell_type
        # gate = torch.eq(data.cell_type, 1).clone().detach().requires_grad_(False).type(torch.long).to(device)
        # print(np.unique(data.batch.cpu().numpy()))  ## [0, 1, 2, ... BATCH_SIZE-1]
        # print(gate * data.batch)  ## [[0]s, [1]s, .... [BATCH_SIZE - 1]s]
        # if self.batch:
        #     _batch_size = data.batch[-1] + 1
        #     x = scatter_mean(x, gate * (data.batch + 1), dim=0).to(device)[1:_batch_size + 1, :]  # Keep the batches
        #     # print(x.shape)  ## [BATCH_SIZE, 2]
        # else:
        #     x = scatter_mean(x, gate, dim=0).to(device)[1, :]
        # print(x.shape)  ## [2]

        # return F.log_softmax(x, dim=1)
        return x1, x2
