"""图像数据管线：目录即数据集（ImageFolder 约定），NPU 友好。

目录约定
--------
::

    data/
    ├─ train/
    │  ├─ classA/*.png
    │  └─ classB/*.png
    └─ val/
       ├─ classA/*.png
       └─ classB/*.png

为什么不用 torchvision.ImageFolder
--------------------------------
ImageFolder 在中文类名、灰度图、单通道医学影像上容易踩坑（类名排序、通道数）。
这里自己实现 60 行，行为可预期，并支持 ``in_channels=1`` 的 CT/MRI 灰度输入。
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

#: 支持的图像后缀（医学影像常见）
IMG_EXTS = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".npy"}


@dataclass
class FolderIndex:
    """目录扫描结果：样本路径、标签、类别名。"""

    paths: list[Path]
    labels: list[int]
    classes: list[str]

    def __len__(self) -> int:
        return len(self.paths)


def scan_folder(root: str | Path) -> FolderIndex:
    """扫描 ``root`` 下的类别子目录，返回索引。"""
    root = Path(root)
    if not root.is_dir():
        raise FileNotFoundError(f"图像目录不存在：{root}")
    classes = sorted([d.name for d in root.iterdir() if d.is_dir()])
    if not classes:
        raise ValueError(f"{root} 下没有类别子目录（应形如 {root}/classA/*.png）")
    paths, labels = [], []
    for i, c in enumerate(classes):
        for p in sorted((root / c).iterdir()):
            if p.suffix.lower() in IMG_EXTS:
                paths.append(p)
                labels.append(i)
    if not paths:
        raise ValueError(f"{root} 下没有找到图像文件（支持 {sorted(IMG_EXTS)}）")
    return FolderIndex(paths, labels, classes)


def load_image(path: Path, in_channels: int = 3, size: int = 224):
    """读一张图为 CHW float 张量（0–1）。``.npy`` 直接按数组读（已是切片/体素）。"""
    import numpy as np
    import torch

    if path.suffix.lower() == ".npy":
        arr = np.load(path).astype("float32")
        if arr.ndim == 2:
            arr = arr[None]
        tensor = torch.from_numpy(arr)
    else:
        from PIL import Image

        img = Image.open(path)
        img = img.convert("L") if in_channels == 1 else img.convert("RGB")
        arr = np.asarray(img, dtype="float32") / 255.0
        tensor = torch.from_numpy(arr).permute(2, 0, 1) if arr.ndim == 3 else torch.from_numpy(arr)[None]

    # 统一通道数
    if tensor.shape[0] == 1 and in_channels == 3:
        tensor = tensor.repeat(3, 1, 1)
    if tensor.shape[0] == 3 and in_channels == 1:
        tensor = tensor.mean(dim=0, keepdim=True)

    # resize（双线性）
    if tensor.shape[-1] != size or tensor.shape[-2] != size:
        tensor = torch.nn.functional.interpolate(
            tensor[None], size=(size, size), mode="bilinear", align_corners=False
        )[0]
    return tensor


class ImageFolderDataset:
    """最小 Dataset 实现（避免依赖 torchvision.datasets）。

    ``augment="medaugment"`` 时改用 :class:`kunai_std.dl.pnp.MedAugment`（几何+灰度，
    禁用破坏解剖先验的竖直翻转），否则用下面内置的轻量增广（水平翻转 + 亮度）。
    """

    def __init__(
        self,
        index: FolderIndex,
        size: int = 224,
        in_channels: int = 3,
        train: bool = False,
        augment: str | None = None,
    ):
        self.index = index
        self.size = size
        self.in_channels = in_channels
        self.train = train
        self.augment = augment
        self._aug = None
        if train and augment:
            from .pnp.augment import MedAugment

            if augment.lower() != "medaugment":
                raise ValueError(f"不支持的增广 {augment}，目前只有 'medaugment'")
            self._aug = MedAugment()

    def __len__(self) -> int:
        return len(self.index)

    def __getitem__(self, i: int):
        import torch

        x = load_image(self.index.paths[i], self.in_channels, self.size)
        if self.train:
            if self._aug is not None:
                x = self._aug(x)
            else:
                # 轻量增广：随机水平翻转 + 亮度扰动（numpy/torch 即可，不引入 albumentations）
                if torch.rand(1).item() < 0.5:
                    x = torch.flip(x, dims=[-1])
                x = (x * (0.9 + 0.2 * torch.rand(1).item())).clamp(0, 1)
        # ImageNet 归一化（预训练权重需要；从头训练也无害）
        mean = torch.tensor([0.485, 0.456, 0.406]).view(3, 1, 1)
        std = torch.tensor([0.229, 0.224, 0.225]).view(3, 1, 1)
        if x.shape[0] == 3:
            x = (x - mean) / std
        else:
            x = (x - 0.5) / 0.5
        return x, self.index.labels[i]


def make_loader(
    root: str | Path,
    size: int = 224,
    batch_size: int = 16,
    in_channels: int = 3,
    train: bool = False,
    workers: int = 0,
    augment: str | None = None,
):
    """构造 DataLoader。``workers`` 在 NPU 上建议 0–4（pickle 开销大）。"""
    import torch

    index = scan_folder(root)
    ds = ImageFolderDataset(index, size=size, in_channels=in_channels, train=train,
                            augment=augment)
    return torch.utils.data.DataLoader(
        ds, batch_size=batch_size, shuffle=train, num_workers=workers,
        pin_memory=False, drop_last=False,  # NPU 不支持锁页内存
    ), index.classes
