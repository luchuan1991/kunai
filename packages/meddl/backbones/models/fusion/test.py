# -*- coding: UTF-8 -*-
import torch
from torch import nn
from torch.nn import functional as F

from meddl.backbones.models.fusion.MultiCubeNet import MultiCubeNet


def test_multi_cube():
    indata = torch.rand([1, 3, 96, 96, 96])
    model = MultiCubeNet(5, [256, 128, 64, 32, 16], num_clf_classes=[2, 2])
    # print(model.downsample_layer)
    print(model(indata))
