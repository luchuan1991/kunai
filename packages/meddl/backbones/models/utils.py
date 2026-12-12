try:
    from torch.hub import load_state_dict_from_url
except ImportError:
    from torch.utils.model_zoo import load_url as load_state_dict_from_url

# 迁移学习时会被删除/容忍的分类头层前缀（torchvision 各网络的末层命名）。
# 覆盖：resnet/densenet/mnasnet/mobilenetv2/shufflenetv2 用 ``fc.``；
#       vgg/alexnet/squeezenet/mobilenetv3 用 ``classifier.``；
#       googlenet/inception 用 ``fc.`` + ``aux.``/``AuxLogits.``；
#       faster_rcnn/ssd 用 ``box_predictor.`` 等。
_TRANSFER_HEAD_PREFIXES = ("fc.", "classifier.", "aux.", "AuxLogits.", "box_predictor.", "head.")


def load_state_dict_transfer(model, state_dict, head_prefixes=None):
    """
    迁移学习安全加载：严格校验 backbone（非分类头）部分，分类头允许缺失/尺寸不符。

    背景：历史代码用 ``model.load_state_dict(sd, strict=False)`` 配合「删除分类头」做迁移学习，
    会静默吞掉「3D 权重装入 2D 模型」「输入通道/层结构错配」等严重错误，
    导致 ``pretrained=True`` 静默返回随机初始化模型（数据完整性隐患）。

    本函数改为：非分类头部分的任何缺失/多余/尺寸不符一律抛 RuntimeError；
    仅以下两类键在迁移学习时允许缺失：
      - 分类头（fc/classifier/aux/box_predictor 等），迁移学习时由模型随机初始化；
      - ``num_batches_tracked``（BatchNorm 计数 buffer），旧版 torchvision 官方权重
        （PyTorch 0.4 前保存）天然缺失，加载时由模型默认值 0 补足，属无害差异。
    """
    if head_prefixes is None:
        head_prefixes = _TRANSFER_HEAD_PREFIXES

    def _is_tolerated(key):
        return any(key.startswith(p) for p in head_prefixes) or key.endswith("num_batches_tracked")

    model_sd = model.state_dict()
    missing = [k for k in model_sd if not _is_tolerated(k) and k not in state_dict]
    unexpected = [k for k in state_dict if not _is_tolerated(k) and k not in model_sd]
    mismatch = [k for k in state_dict if not _is_tolerated(k) and k in model_sd
                and state_dict[k].shape != model_sd[k].shape]
    if missing or unexpected or mismatch:
        raise RuntimeError(
            f"预训练权重与模型 backbone 不匹配（分类头/num_batches_tracked 除外）："
            f"缺失 {len(missing)}、多余 {len(unexpected)}、尺寸不符 {len(mismatch)}。"
            f"示例 缺失={missing[:3]} 多余={unexpected[:3]} 尺寸不符={mismatch[:3]}。"
            f"请核对权重与架构是否一致（2D/3D、输入通道、层结构）。"
        )
    model.load_state_dict(state_dict, strict=False)
