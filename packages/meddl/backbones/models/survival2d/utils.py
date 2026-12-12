try:
    from torch.hub import load_state_dict_from_url
except ImportError:
    from torch.utils.model_zoo import load_url as load_state_dict_from_url

# 与 models/utils.py 同源：迁移学习安全加载（严格校验 backbone、容忍分类头）。
from meddl.backbones.models.utils import load_state_dict_transfer  # noqa: F401
