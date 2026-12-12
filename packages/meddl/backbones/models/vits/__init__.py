import torch
from packaging import version

if version.parse(torch.__version__) >= version.parse('2.0.0'):
    from einops._torch_specific import allow_ops_in_compiled_graph

    allow_ops_in_compiled_graph()

from meddl.backbones.models.vits.vit import ViT
from meddl.backbones.models.vits.simple_vit import SimpleViT
from meddl.backbones.models.vits.twins_svt import TwinsSVT
from meddl.backbones.models.vits.crossformer import CrossFormer

from meddl.backbones.models.vits.cct_3d import CCT as CCT3D
from meddl.backbones.models.vits.vit_3d import ViT as ViT3D
from meddl.backbones.models.vits.simple_vit_3d import SimpleViT as SimpleViT3D
