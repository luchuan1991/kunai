# Copyright 2020 - 2021 MONAI Consortium
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#     http://www.apache.org/licenses/LICENSE-2.0
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

from typing import List, Optional, Sequence, Tuple, Union

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

from monai.networks.blocks.segresnet_block import ResBlock, get_conv_layer, get_upsample_layer
from monai.networks.layers.factories import Dropout
from monai.networks.layers.utils import get_act_layer, get_norm_layer
from monai.utils import UpsampleMode

from meddl.backbones.models.fusion.structure.ViT import ViT

import torch
from einops import repeat
from torch import nn

from meddl.backbones.models.fusion.structure.transformer import PreNorm, Attention, FeedForward

__all__ = ["TransSegResNet", "TransResNet"]


def squeeze_except(x, keep_dims=[1, -1]):
    """
    只压缩 keep_dims 之外的维度（大小为1的才会被压缩）
    """
    for dim in list(range(x.dim()))[::-1]:
        if dim not in keep_dims and x.size(dim) == 1:
            x = x.squeeze(dim=dim)
    return x


class SematicFeaturesEmbedding(nn.Module):
    def __init__(self, in_channels, mid_channels, out_channels, kernel_size):
        """
        3层 Conv3d 网络
        Args:
            in_channels: 输入通道数
            mid_channels: 中间层通道数
            out_channels: 输出通道数
        """
        super().__init__()

        # 使用 ModuleList 存储3个卷积层
        self.convs = nn.ModuleList([
            nn.Conv3d(in_channels, mid_channels, kernel_size=kernel_size, stride=2, padding=1),
            # nn.Conv3d(mid_channels, mid_channels, kernel_size=kernel_size, stride=1),
            nn.Conv3d(mid_channels, out_channels, kernel_size=kernel_size, stride=2, padding=1)
        ])

        # 可选：添加激活函数
        self.relu = nn.ReLU(inplace=True)

    def forward(self, x):
        for conv in self.convs:
            x = conv(x)
            x = self.relu(x)
        return x


class Transformer(nn.Module):
    def __init__(self, dim, depth, heads, dim_head, mlp_dim, dropout=0.):
        super().__init__()
        self.layers = nn.ModuleList([])
        for _ in range(depth):
            self.layers.append(nn.ModuleList([
                PreNorm(dim, Attention(dim, heads=heads, dim_head=dim_head, dropout=dropout)),
                PreNorm(dim, FeedForward(dim, mlp_dim, dropout=dropout))
            ]))

    def forward(self, x):  # , register_hook=False
        for attn, ff in self.layers:
            x = attn(x) + x  # , register_hook=register_hook
            x = ff(x) + x
        return x


class Fusion(nn.Module):
    def __init__(self, *, num_classes, input_dim=2048, dim=512, depth=2, heads=8, mlp_dim=512, pool='cls', channels=3,
                 dim_head=64, dropout=0., emb_dropout=0.):
        super().__init__()
        assert pool in {'cls', 'mean'}, 'pool type must be either cls (cls token) or mean (mean pooling)'
        self.fc = nn.Sequential(nn.Linear(input_dim, dim, bias=True), nn.ReLU())  # added by me

        self.cls_token = nn.Parameter(torch.randn(1, 1, dim))
        self.dropout = nn.Dropout(emb_dropout)

        self.transformer = Transformer(dim, depth, heads, dim_head, mlp_dim, dropout)

        self.pool = pool
        self.to_latent = nn.Identity()

        self.mlp_head = nn.Sequential(
            # nn.LayerNorm(dim),
            nn.Linear(dim, num_classes)
        )

    def forward(self, x, register_hook=False):
        # x = self.to_patch_embedding(img)
        if x.dim() == 2:
            x = x.unsqueeze(1)
        b, n, d = x.shape

        x = self.fc(x)
        # cls_tokens = repeat(self.cls_token, '1 1 d -> b 1 d', b=b)
        # x = torch.cat((cls_tokens, x), dim=1)
        # print(x.shape)
        # x += self.pos_embedding[:, :(n + 1)]
        # x = self.dropout(x)

        x = self.transformer(x)  # , register_hook=register_hook
        # print(x.shape)
        x = x.mean(dim=1) if self.pool == 'mean' else x[:, 0]

        x = self.to_latent(x)
        return self.mlp_head(x)


class TransSegResNet(nn.Module):
    """
    SegResNet based on `3D MRI brain tumor segmentation using autoencoder regularization
    <https://arxiv.org/pdf/1810.11654.pdf>`_.
    The module does not include the variational autoencoder (VAE).
    The model supports 2D or 3D inputs.

    Args:
        spatial_dims: spatial dimension of the input data. Defaults to 3.
        init_filters: number of output channels for initial convolution layer. Defaults to 8.
        in_channels: number of input channels for the network. Defaults to 1.
        out_channels: number of output channels for the network. Defaults to 2.
        dropout_prob: probability of an element to be zero-ed. Defaults to ``None``.
        act: activation type and arguments. Defaults to ``RELU``.
        norm: feature normalization type and arguments. Defaults to ``GROUP``.
        norm_name: deprecating option for feature normalization type.
        num_groups: deprecating option for group norm. parameters.
        use_conv_final: if add a final convolution block to output. Defaults to ``True``.
        blocks_down: number of down sample blocks in each layer. Defaults to ``[1,2,2,4]``.
        blocks_up: number of up sample blocks in each layer. Defaults to ``[1,1,1]``.
        upsample_mode: [``"deconv"``, ``"nontrainable"``, ``"pixelshuffle"``]
            The mode of upsampling manipulations.
            Using the ``nontrainable`` modes cannot guarantee the model's reproducibility. Defaults to``nontrainable``.

            - ``deconv``, uses transposed convolution layers.
            - ``nontrainable``, uses non-trainable `linear` interpolation.
            - ``pixelshuffle``, uses :py:class:`monai.networks.blocks.SubpixelUpsample`.

    """

    def __init__(
            self,
            spatial_dims: int = 3,
            init_filters: int = 8,
            in_channels: int = 1,
            out_channels: int = 2,
            num_classes: int = 2,
            dropout_prob: Optional[float] = None,
            act: Union[Tuple, str] = ("RELU", {"inplace": True}),
            norm: Union[Tuple, str] = ("GROUP", {"num_groups": 8}),
            norm_name: str = "",
            num_groups: int = 8,
            use_conv_final: bool = True,
            blocks_down: tuple = (1, 2, 2, 4),
            blocks_up: tuple = (1, 1, 1),
            upsample_mode: Union[UpsampleMode, str] = UpsampleMode.NONTRAINABLE,
            trans_dims: int = 32,
            **kwargs,
    ):
        super().__init__()

        if spatial_dims not in (2, 3):
            raise ValueError("`spatial_dims` can only be 2 or 3.")

        self.spatial_dims = spatial_dims
        self.init_filters = init_filters
        self.in_channels = in_channels
        self.trans_dims = trans_dims
        self.blocks_down = blocks_down
        self.blocks_up = blocks_up
        self.dropout_prob = dropout_prob
        self.act = act  # input options
        self.act_mod = get_act_layer(act)
        if norm_name:
            if norm_name.lower() != "group":
                raise ValueError(f"Deprecating option 'norm_name={norm_name}', please use 'norm' instead.")
            norm = ("group", {"num_groups": num_groups})
        self.norm = norm
        self.avgpool = nn.AdaptiveAvgPool3d((1, 1, 1))
        self.clf_layer = Fusion(num_classes=num_classes, input_dim=trans_dims)
        self.upsample_mode = UpsampleMode(upsample_mode)
        self.use_conv_final = use_conv_final
        self.convInit = get_conv_layer(spatial_dims, in_channels, init_filters)
        self.down_layers, self.trans_layers = self._make_down_layers()
        # print(self.trans_layers)
        self.up_layers, self.up_samples = self._make_up_layers()
        self.conv_final = self._make_final_conv(out_channels)

        if dropout_prob is not None:
            self.dropout = Dropout[Dropout.DROPOUT, spatial_dims](dropout_prob)

    def _make_down_layers(self):
        down_layers = nn.ModuleList()
        trans_features = nn.ModuleList()
        ksize = [3, 3, 3, 3]
        blocks_down, spatial_dims, filters, norm = (self.blocks_down, self.spatial_dims, self.init_filters, self.norm)
        for i in range(len(blocks_down)):
            layer_in_channels = filters * 2 ** i
            # trans_features.append(SematicFeaturesEmbedding(layer_in_channels, mid_channels=layer_in_channels * 2,
            #                                                out_channels=self.trans_dims, kernel_size=ksize[i]))
            if i == len(blocks_down) - 1:
                trans_features.append(SematicFeaturesEmbedding(layer_in_channels, mid_channels=layer_in_channels * 2,
                                                               out_channels=self.trans_dims, kernel_size=ksize[i]))
            # trans_features.append(nn.Conv3d(layer_in_channels, self.trans_dims, kernel_size=ksize[i], stride=3))
            pre_conv = (
                get_conv_layer(spatial_dims, layer_in_channels // 2, layer_in_channels, stride=2)
                if i > 0
                else nn.Identity()
            )
            down_layer = nn.Sequential(
                pre_conv,
                *[ResBlock(spatial_dims, layer_in_channels, norm=norm, act=self.act) for _ in range(blocks_down[i])],
            )
            down_layers.append(down_layer)
        return down_layers, trans_features

    def _make_up_layers(self):
        up_layers, up_samples = nn.ModuleList(), nn.ModuleList()
        upsample_mode, blocks_up, spatial_dims, filters, norm = (
            self.upsample_mode,
            self.blocks_up,
            self.spatial_dims,
            self.init_filters,
            self.norm,
        )
        n_up = len(blocks_up)
        for i in range(n_up):
            sample_in_channels = filters * 2 ** (n_up - i)
            up_layers.append(
                nn.Sequential(
                    *[
                        ResBlock(spatial_dims, sample_in_channels // 2, norm=norm, act=self.act)
                        for _ in range(blocks_up[i])
                    ]
                )
            )
            up_samples.append(
                nn.Sequential(
                    *[
                        get_conv_layer(spatial_dims, sample_in_channels, sample_in_channels // 2, kernel_size=1),
                        get_upsample_layer(spatial_dims, sample_in_channels // 2, upsample_mode=upsample_mode),
                    ]
                )
            )
        return up_layers, up_samples

    def _make_final_conv(self, out_channels: int):
        return nn.Sequential(
            get_norm_layer(name=self.norm, spatial_dims=self.spatial_dims, channels=self.init_filters),
            self.act_mod,
            get_conv_layer(self.spatial_dims, self.init_filters, out_channels, kernel_size=1, bias=True),
        )

    def encode(self, x: torch.Tensor) -> Tuple[torch.Tensor, List[torch.Tensor], List[torch.Tensor]]:
        x = self.convInit(x)
        if self.dropout_prob is not None:
            x = self.dropout(x)

        down_x = []
        features = []
        for idx, down in enumerate(self.down_layers):
            x = down(x)
            # features.append(self.trans_layers[idx](x))
            if idx == len(self.down_layers) - 1:
                features.append(self.trans_layers[0](x))
            down_x.append(x)

        return x, down_x, features

    def decode(self, x: torch.Tensor, down_x: List[torch.Tensor]) -> torch.Tensor:
        for i, (up, upl) in enumerate(zip(self.up_samples, self.up_layers)):
            x = up(x) + down_x[i + 1]
            x = upl(x)

        if self.use_conv_final:
            x = self.conv_final(x)

        return x

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        x, down_x, features = self.encode(x)
        down_x.reverse()
        # print(self.avgpool(features[0]).squeeze().unsqueeze(1).shape, features[1].shape)
        seg = self.decode(x, down_x)
        clf_features = torch.concat([squeeze_except(self.avgpool(f), keep_dims=[0, 1]).unsqueeze(1)
                                     for i, f in enumerate(features)], dim=1)
        # print(clf_features)
        clf = self.clf_layer(clf_features)
        return seg, clf


class TransResNet(nn.Module):
    """
    SegResNet based on `3D MRI brain tumor segmentation using autoencoder regularization
    <https://arxiv.org/pdf/1810.11654.pdf>`_.
    The module does not include the variational autoencoder (VAE).
    The model supports 2D or 3D inputs.

    Args:
        spatial_dims: spatial dimension of the input data. Defaults to 3.
        init_filters: number of output channels for initial convolution layer. Defaults to 8.
        in_channels: number of input channels for the network. Defaults to 1.
        out_channels: number of output channels for the network. Defaults to 2.
        dropout_prob: probability of an element to be zero-ed. Defaults to ``None``.
        act: activation type and arguments. Defaults to ``RELU``.
        norm: feature normalization type and arguments. Defaults to ``GROUP``.
        norm_name: deprecating option for feature normalization type.
        num_groups: deprecating option for group norm. parameters.
        use_conv_final: if add a final convolution block to output. Defaults to ``True``.
        blocks_down: number of down sample blocks in each layer. Defaults to ``[1,2,2,4]``.
        blocks_up: number of up sample blocks in each layer. Defaults to ``[1,1,1]``.
        upsample_mode: [``"deconv"``, ``"nontrainable"``, ``"pixelshuffle"``]
            The mode of upsampling manipulations.
            Using the ``nontrainable`` modes cannot guarantee the model's reproducibility. Defaults to``nontrainable``.

            - ``deconv``, uses transposed convolution layers.
            - ``nontrainable``, uses non-trainable `linear` interpolation.
            - ``pixelshuffle``, uses :py:class:`monai.networks.blocks.SubpixelUpsample`.

    """

    def __init__(
            self,
            spatial_dims: int = 3,
            init_filters: int = 8,
            in_channels: int = 1,
            out_channels: int = 2,
            num_classes: int = 2,
            dropout_prob: Optional[float] = None,
            act: Union[Tuple, str] = ("RELU", {"inplace": True}),
            norm: Union[Tuple, str] = ("GROUP", {"num_groups": 8}),
            norm_name: str = "",
            num_groups: int = 8,
            use_conv_final: bool = True,
            blocks_down: tuple = (1, 2, 2, 4),
            blocks_up: tuple = (1, 1, 1),
            upsample_mode: Union[UpsampleMode, str] = UpsampleMode.NONTRAINABLE,
            trans_dims: int = 32,
            **kwargs,
    ):
        super().__init__()

        if spatial_dims not in (2, 3):
            raise ValueError("`spatial_dims` can only be 2 or 3.")

        self.spatial_dims = spatial_dims
        self.init_filters = init_filters
        self.in_channels = in_channels
        self.trans_dims = trans_dims
        self.blocks_down = blocks_down
        self.blocks_up = blocks_up
        self.dropout_prob = dropout_prob
        self.act = act  # input options
        self.act_mod = get_act_layer(act)
        if norm_name:
            if norm_name.lower() != "group":
                raise ValueError(f"Deprecating option 'norm_name={norm_name}', please use 'norm' instead.")
            norm = ("group", {"num_groups": num_groups})
        self.norm = norm
        self.avgpool = nn.AdaptiveAvgPool3d((1, 1, 1))
        self.clf_layer = Fusion(num_classes=num_classes, input_dim=trans_dims)
        self.upsample_mode = UpsampleMode(upsample_mode)
        self.use_conv_final = use_conv_final
        self.convInit = get_conv_layer(spatial_dims, in_channels, init_filters)
        self.down_layers, self.trans_layers = self._make_down_layers()
        # print(self.trans_layers)
        # self.up_layers, self.up_samples = self._make_up_layers()
        self.conv_final = self._make_final_conv(out_channels)

        if dropout_prob is not None:
            self.dropout = Dropout[Dropout.DROPOUT, spatial_dims](dropout_prob)

    def _make_down_layers(self):
        down_layers = nn.ModuleList()
        trans_features = nn.ModuleList()
        ksize = [3, 3, 3, 3]
        blocks_down, spatial_dims, filters, norm = (self.blocks_down, self.spatial_dims, self.init_filters, self.norm)
        for i in range(len(blocks_down)):
            layer_in_channels = filters * 2 ** i
            # trans_features.append(SematicFeaturesEmbedding(layer_in_channels, mid_channels=layer_in_channels * 2,
            #                                                out_channels=self.trans_dims, kernel_size=ksize[i]))
            if i == len(blocks_down) - 1:
                trans_features.append(SematicFeaturesEmbedding(layer_in_channels, mid_channels=layer_in_channels * 2,
                                                               out_channels=self.trans_dims, kernel_size=ksize[i]))
            # trans_features.append(nn.Conv3d(layer_in_channels, self.trans_dims, kernel_size=ksize[i], stride=3))
            pre_conv = (
                get_conv_layer(spatial_dims, layer_in_channels // 2, layer_in_channels, stride=2)
                if i > 0
                else nn.Identity()
            )
            down_layer = nn.Sequential(
                pre_conv,
                *[ResBlock(spatial_dims, layer_in_channels, norm=norm, act=self.act) for _ in range(blocks_down[i])],
            )
            down_layers.append(down_layer)
        return down_layers, trans_features

    def _make_up_layers(self):
        up_layers, up_samples = nn.ModuleList(), nn.ModuleList()
        upsample_mode, blocks_up, spatial_dims, filters, norm = (
            self.upsample_mode,
            self.blocks_up,
            self.spatial_dims,
            self.init_filters,
            self.norm,
        )
        n_up = len(blocks_up)
        for i in range(n_up):
            sample_in_channels = filters * 2 ** (n_up - i)
            up_layers.append(
                nn.Sequential(
                    *[
                        ResBlock(spatial_dims, sample_in_channels // 2, norm=norm, act=self.act)
                        for _ in range(blocks_up[i])
                    ]
                )
            )
            up_samples.append(
                nn.Sequential(
                    *[
                        get_conv_layer(spatial_dims, sample_in_channels, sample_in_channels // 2, kernel_size=1),
                        get_upsample_layer(spatial_dims, sample_in_channels // 2, upsample_mode=upsample_mode),
                    ]
                )
            )
        return up_layers, up_samples

    def _make_final_conv(self, out_channels: int):
        return nn.Sequential(
            get_norm_layer(name=self.norm, spatial_dims=self.spatial_dims, channels=self.init_filters),
            self.act_mod,
            get_conv_layer(self.spatial_dims, self.init_filters, out_channels, kernel_size=1, bias=True),
        )

    def encode(self, x: torch.Tensor) -> Tuple[torch.Tensor, List[torch.Tensor], List[torch.Tensor]]:
        x = self.convInit(x)
        if self.dropout_prob is not None:
            x = self.dropout(x)

        down_x = []
        features = []
        for idx, down in enumerate(self.down_layers):
            x = down(x)
            # features.append(self.trans_layers[idx](x))
            if idx == len(self.down_layers) - 1:
                features.append(self.trans_layers[0](x))
            down_x.append(x)

        return x, down_x, features

    def decode(self, x: torch.Tensor, down_x: List[torch.Tensor]) -> torch.Tensor:
        for i, (up, upl) in enumerate(zip(self.up_samples, self.up_layers)):
            x = up(x) + down_x[i + 1]
            x = upl(x)

        if self.use_conv_final:
            x = self.conv_final(x)

        return x

    def forward(self, x: torch.Tensor, with_features=False):
        x, down_x, features = self.encode(x)
        down_x.reverse()
        # print(self.avgpool(features[0]).squeeze().unsqueeze(1).shape, features[1].shape)
        seg = self.decode(x, down_x)
        clf_features = torch.concat([squeeze_except(self.avgpool(f), keep_dims=[0, 1]).unsqueeze(1)
                                     for i, f in enumerate(features)], dim=1)
        # print(clf_features)
        clf = self.clf_layer(clf_features)
        if with_features:
            return seg, clf, clf_features
        else:
            return seg, clf


if __name__ == '__main__':
    idata = torch.rand((16, 1, 96, 96, 96))  # .to('cuda:0')
    # print(idata[0])
    # print(idata[1])
    model = TransResNet()
    seg, clf = model(idata)
    # print(seg.shape)
    print(clf, seg)

    # m = nn.AdaptiveAvgPool3d((5,7,9))
    # input = torch.randn(1, 64, 8, 9, 10)
    # output = m(input)
    # print(output.shape)
