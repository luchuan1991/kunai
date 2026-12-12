# -*- coding: UTF-8 -*-

import torch

from meddl.backbones.models.classification25d.resnet_fusion import resnet101


def test_resnet_fusion():
    img = torch.rand([8, 3, 3, 224, 224])
    cli = torch.rand([8, 32])
    model = resnet101(pretrained=True, slice_size=3, clinic_size=32, num_classes=2, e2e_comp=32)
    # print(model({'image': img, 'clinic': cli}))


if __name__ == '__main__':
    pass
