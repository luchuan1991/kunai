"""2D U-Net 分割流水线（自动勾画），补齐 meddl 缺失的分割能力。

为什么是 2D 切片而不是 3D
------------------------
1. 显存：3D 全卷积在 512×512×N 上要 O(N) 级显存，910B 的 64GB 也放不开；
2. 数据量：临床单中心通常几十例，3D 网络极易过拟合；
3. 工程：2D 切片可复用分类线的增强/AMP/早停逻辑，代码量小、可解释。
所以训练用 2D（只取含病灶的切片），推理逐层预测再拼回 3D——这是 nnU-Net 的 2D
配置与多数单中心论文的实际做法。

**坐标约定**：``Volume.data`` 是 ``(x, y, z)``（与 NIfTI 一致），层在**最后一维**，
``spacing`` 为 ``(dx, dy, dz)``。所以切片是 ``data[:, :, k]``，不是 ``data[k]``。

实现边界（必须知道）
--------------------
- **不用 monai / segmentation-models-pytorch**：U-Net 自己写，内网装不上时仍能跑。
- **不做 nnU-Net 式自动配置**（自适应 patch/深度/归一化）。要 SOTA 精度用 nnU-Net；
  本模块定位是"能在医院服务器跑起来、结果可复现"。
- **torch 只在函数内部导入**：没装 torch 时，Dice/HD95/后处理/切片筛选仍可用，
  CLI 的 ``dl seg prepare`` 也能跑——先摸清数据，再装 GPU 环境训练。

数值口径（方法学可直接引用）
------------------------------
- Dice = 2|A∩B|/(|A|+|B|)；空对空记 1，一空一满记 0。
- HD95：两 mask 各取表面体素（3×3 结构元素腐蚀后取差集），互算欧氏距离
  （按 spacing 采样），取两方向 95 分位的**较大值**（保守口径）。
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from ..core.config import RunContext
from ..core.result import Result

__all__ = [
    "dice", "iou", "hausdorff95", "largest_component", "fill_holes", "postprocess",
    "foreground_slices", "case_metrics", "prepare_cases",
    "SegConfig", "build_unet", "train_segmenter", "predict_volume", "segment_folder",
]


# ---------------------------------------------------------------------------
# 指标与后处理（纯 numpy/scipy，可在无 torch 环境验证）
# ---------------------------------------------------------------------------
def dice(pred, gt) -> float:
    """Dice 相似系数。空对空记 1.0（两者都没有病灶，视为一致）。"""
    p = np.asarray(pred, dtype=bool)
    g = np.asarray(gt, dtype=bool)
    sp, sg = int(p.sum()), int(g.sum())
    if sp == 0 and sg == 0:
        return 1.0
    if sp == 0 or sg == 0:
        return 0.0
    return float(2.0 * np.logical_and(p, g).sum() / (sp + sg))


def iou(pred, gt) -> float:
    """交并比（Jaccard）。两者都空记 1.0。"""
    p = np.asarray(pred, dtype=bool)
    g = np.asarray(gt, dtype=bool)
    union = int(np.logical_or(p, g).sum())
    if union == 0:
        return 1.0
    return float(np.logical_and(p, g).sum() / union)


def _surface(mask: np.ndarray) -> np.ndarray:
    from scipy import ndimage as ndi

    m = np.asarray(mask, dtype=bool)
    if not m.any():
        return m
    eroded = ndi.binary_erosion(m, structure=np.ones((3,) * m.ndim, dtype=bool))
    return m & ~eroded


def hausdorff95(pred, gt, spacing=None) -> float:
    """95 分位 Hausdorff 距离（毫米）。任一方为空时返回 nan。"""
    from scipy import ndimage as ndi

    p = np.asarray(pred, dtype=bool)
    g = np.asarray(gt, dtype=bool)
    if not p.any() or not g.any():
        return float("nan")
    sp_, sg_ = _surface(p), _surface(g)
    if not sp_.any() or not sg_.any():
        return float("nan")
    samp = _parse_spacing(spacing)
    dt_to_g = ndi.distance_transform_edt(~sg_, sampling=samp)
    dt_to_p = ndi.distance_transform_edt(~sp_, sampling=samp)
    return float(max(np.percentile(dt_to_g[sp_], 95), np.percentile(dt_to_p[sg_], 95)))


def largest_component(mask: np.ndarray, connectivity: int = 1) -> np.ndarray:
    """只保留最大连通域（去掉伪阳性小斑块）。"""
    from scipy import ndimage as ndi

    m = np.asarray(mask, dtype=bool)
    if not m.any():
        return m
    lab, n = ndi.label(m, structure=ndi.generate_binary_structure(m.ndim, connectivity))
    if n <= 1:
        return m
    sizes = np.bincount(lab.ravel())
    sizes[0] = 0
    return lab == int(sizes.argmax())


def fill_holes(mask: np.ndarray) -> np.ndarray:
    """填内部空洞（肿瘤内部坏死区常被漏标）。"""
    from scipy import ndimage as ndi

    m = np.asarray(mask, dtype=bool)
    if not m.any():
        return m
    return ndi.binary_fill_holes(m)


def postprocess(mask, keep_largest: bool = True, fill: bool = True, min_size: int = 0,
                threshold: float = 0.5):
    """概率图/布尔图 → 干净掩膜：阈值 → 去小斑块 → 填洞 → 最小体积过滤。"""
    m = np.asarray(mask)
    m = (m >= threshold) if m.dtype.kind == "f" else m.astype(bool)
    if keep_largest:
        m = largest_component(m)
    if fill:
        m = fill_holes(m)
    if min_size and int(m.sum()) < min_size:
        m = np.zeros_like(m)
    return m


def foreground_slices(mask_vol: np.ndarray, margin: int = 2, min_pixels: int = 1,
                      axis: int = -1) -> list[int]:
    """返回含前景（该层前景体素 ≥ ``min_pixels``）的层号，并向两侧各扩 ``margin`` 层。

    默认沿**最后一维**切层（``Volume.data`` 为 ``(x, y, z)``）。
    只喂这些层的原因：肺结节 CT 常 300 层，有病灶的只有 5–15 层，
    全量喂等于 95% 负样本 + 20 倍算力浪费。
    """
    m = np.asarray(mask_vol)
    if m.ndim != 3:
        raise ValueError("mask 需要是 3D 体积 (x, y, z)")
    ax = axis if axis >= 0 else m.ndim + axis
    moved = np.moveaxis(m > 0, ax, 0).reshape(m.shape[ax], -1)
    per_slice = moved.sum(axis=1)
    idx = np.flatnonzero(per_slice >= max(1, min_pixels))
    if idx.size == 0:
        return []
    lo = max(0, int(idx[0]) - margin)
    hi = min(m.shape[ax] - 1, int(idx[-1]) + margin)
    return list(range(lo, hi + 1))


def _parse_spacing(spacing):
    """把「1,1,2.5」这类输入解析成元组。

    网页端只能填文本；原实现 ``tuple(float(s) for s in spacing)`` 会逐字符迭代，
    遇到逗号就报 ``could not convert string to float: ','``。
    """
    if spacing is None:
        return None
    if isinstance(spacing, str):
        import re

        s = (spacing.replace("，", ",").replace("；", ",")
             .replace("×", ",").replace("x", ",").replace("X", ","))
        parts = [x for x in re.split(r"[,\s]+", s.strip()) if x]
        if not parts:
            return None
        if len(parts) > 3:
            raise ValueError(f"spacing 最多三个数（x,y,z），收到 {spacing!r}")
        return tuple(float(x) for x in parts)
    return tuple(float(x) for x in spacing)


def _load_mask(obj, what: str) -> np.ndarray:
    """把「掩膜文件路径」读成数组。

    网页端只能传路径（预测掩膜在 out_dir、金标准在 masks/），原来签名只吃
    ``np.ndarray``，前端渲染成"数据列"后必报类型错误，这个入口等于点不通。
    """
    if isinstance(obj, (str, Path)):
        p = Path(str(obj))
        if not p.exists():
            raise ValueError(f"{what}文件不存在：{p}")
        low = p.name.lower()
        if low.endswith((".nii", ".nii.gz")):
            # kunai 自带 NIfTI 读写（radiomics.datasets），优先用它：
            # nibabel 是可选依赖，只因为读一个掩膜就要求装它，等于把分割评估锁死。
            try:
                from ..radiomics.datasets import load_any

                return np.asanyarray(load_any(p).data)
            except Exception:
                import nibabel as nib

                return np.asanyarray(nib.load(str(p)).dataobj)
        if low.endswith(".npy"):
            return np.load(p)
        if low.endswith(".npz"):
            z = np.load(p)
            return z[z.files[0]]
        raise ValueError(f"{what}只支持 .nii/.nii.gz/.npy/.npz，收到 {p.name}")
    return np.asarray(obj)


def case_metrics(pred: np.ndarray, gt: np.ndarray, spacing=None) -> dict:
    """单例体素级指标（pred 为概率图时按 0.5 二值化）。

    ``pred`` / ``gt`` 可以是数组，也可以是掩膜文件路径（.nii/.nii.gz/.npy/.npz）。
    """
    p = _load_mask(pred, "预测掩膜")
    g = _load_mask(gt, "金标准掩膜")
    if p.shape != g.shape:
        raise ValueError(
            f"预测与金标准形状不一致：{p.shape} vs {g.shape}；"
            "请确认两者来自同一例、同一重采样网格（层厚/层数是否一致）"
        )
    if p.dtype.kind == "f":
        p = p >= 0.5
    else:
        p = p.astype(bool)
    g = np.asarray(g).astype(bool)
    return {
        "dice": round(dice(p, g), 4),
        "iou": round(iou(p, g), 4),
        "hd95": round(hausdorff95(p, g, spacing), 4),
        "pred_voxels": int(p.sum()),
        "gt_voxels": int(g.sum()),
    }


def _robust_norm(vol: np.ndarray, lo: float = 1.0, hi: float = 99.0) -> np.ndarray:
    """按 1–99 分位裁剪后 z-score。

    为什么不直接用全量 z-score：CT 里大段空气（-1000 HU）会把均值方差拉偏，
    病灶区域被压成接近 0。裁掉极端值再标准化，是分割任务里更稳的做法。
    """
    v = np.asarray(vol, dtype=np.float32)
    fg = v[v > v.min()] if v.size else v
    if fg.size == 0:
        return v
    a, b = np.percentile(fg, [lo, hi])
    if b <= a:
        return v - float(v.mean())
    v = np.clip(v, a, b)
    sd = float(v.std())
    return (v - float(v.mean())) / (sd if sd > 1e-6 else 1.0)


# ---------------------------------------------------------------------------
# 数据准备（不需要 torch）
# ---------------------------------------------------------------------------
def prepare_cases(
    root: str | Path,
    image_dir: str = "images",
    mask_dir: str = "masks",
    slice_margin: int = 2,
    min_fg_pixels: int = 1,
    strict: bool = True,
) -> pd.DataFrame:
    """扫描 ``root/images`` 与 ``root/masks``，返回每例的形状/层数/前景层数。

    不需要 torch：可以先在医院服务器上跑，确认"影像与掩膜是否配对、标注是否为空、
    尺寸是否一致"，再决定装不装 GPU 环境。
    """
    from ..radiomics.datasets import read_nifti

    root = Path(root)
    img_dir, msk_dir = root / image_dir, root / mask_dir
    if not img_dir.exists():
        raise FileNotFoundError(f"找不到影像目录：{img_dir}")
    if not msk_dir.exists():
        raise FileNotFoundError(f"找不到掩膜目录：{msk_dir}")

    def _stem(p: Path) -> str:
        name = p.name
        for suf in (".nii.gz", ".nii", ".mha", ".nrrd"):
            if name.lower().endswith(suf):
                return name[: -len(suf)]
        return p.stem

    images = {_stem(p): p for p in sorted(img_dir.iterdir())
              if p.is_file() and not p.name.startswith(".")}
    masks = {_stem(p): p for p in sorted(msk_dir.iterdir())
             if p.is_file() and not p.name.startswith(".")}

    only_img = sorted(set(images) - set(masks))
    only_msk = sorted(set(masks) - set(images))
    rows = []
    for key in sorted(set(images) & set(masks)):
        img = read_nifti(images[key])
        msk = read_nifti(masks[key])
        fg = foreground_slices(msk.data, margin=slice_margin, min_pixels=min_fg_pixels)
        rows.append({
            "case": key,
            "shape": "x".join(str(s) for s in img.shape),
            "spacing": tuple(round(float(s), 3) for s in img.spacing),
            "shape_match": bool(img.shape == msk.shape),
            "fg_slices": len(fg),
            "total_slices": int(img.shape[-1]),
            "gt_voxels": int((np.asarray(msk.data) > 0).sum()),
        })

    df = pd.DataFrame(rows)
    if df.empty:
        raise ValueError(f"{img_dir} 与 {msk_dir} 里没有同名文件（检查命名是否一致）")
    df.attrs["only_image"] = only_img
    df.attrs["only_mask"] = only_msk

    if strict:
        if only_img or only_msk:
            raise ValueError(
                f"影像与掩膜不配对：仅影像 {len(only_img)} 个 {only_img[:3]}，"
                f"仅掩膜 {len(only_msk)} 个 {only_msk[:3]}（确认后用 strict=False 忽略）"
            )
        bad = df[~df["shape_match"]]
        if not bad.empty:
            raise ValueError(f"{len(bad)} 例影像与掩膜尺寸不一致：{bad['case'].head(3).tolist()}")
        empty = df[df["gt_voxels"] == 0]
        if not empty.empty:
            raise ValueError(f"{len(empty)} 例掩膜为空：{empty['case'].head(3).tolist()}")
    return df


# ---------------------------------------------------------------------------
# 训练配置
# ---------------------------------------------------------------------------
@dataclass
class SegConfig:
    epochs: int = 40
    batch_size: int = 8
    lr: float = 3e-4
    weight_decay: float = 1e-5
    patch_size: int = 256
    in_channels: int = 1
    base_channels: int = 32
    depth: int = 4
    loss: str = "dice_bce"          # dice / bce / dice_bce
    pos_weight: float = 3.0         # BCE 正类权重（病灶占比常 <5%）
    augment: bool = True
    val_fraction: float = 0.2
    slice_margin: int = 2
    min_fg_pixels: int = 1
    patience: int = 8
    workers: int = 0
    device: str = "auto"
    amp: bool = True
    seed: int = 42
    pos_threshold: float = 0.5
    keep_largest: bool = True
    fill: bool = True
    extra: dict = field(default_factory=dict)


def _require_torch():
    try:
        import torch
    except Exception as exc:  # pragma: no cover - 无 torch 环境
        raise RuntimeError(
            "分割训练需要 PyTorch。服务器上先装 torch_npu（见 README §4.3）；"
            "本机无 torch 时可用 `kunai-std dl seg prepare` 先检查数据。"
        ) from exc
    return torch


def _device_str(spec: str = "auto") -> str:
    from ..core.device import resolve

    return resolve(spec).spec


def build_unet(in_channels: int = 1, base: int = 32, depth: int = 4, out_channels: int = 1):
    """标准 U-Net（depth 次下采样 + 转置卷积上采样 + 跳连）。base=32/depth=4 约 7.8M 参数。"""
    torch = _require_torch()
    import torch.nn as nn

    class DoubleConv(nn.Module):
        def __init__(self, cin, cout):
            super().__init__()
            self.net = nn.Sequential(
                nn.Conv2d(cin, cout, 3, padding=1, bias=False),
                nn.BatchNorm2d(cout), nn.ReLU(inplace=True),
                nn.Conv2d(cout, cout, 3, padding=1, bias=False),
                nn.BatchNorm2d(cout), nn.ReLU(inplace=True),
            )

        def forward(self, x):
            return self.net(x)

    class UNet(nn.Module):
        def __init__(self):
            super().__init__()
            chs = [base * (2 ** i) for i in range(depth + 1)]
            self.downs = nn.ModuleList(
                [DoubleConv(in_channels, chs[0])]
                + [DoubleConv(chs[i], chs[i + 1]) for i in range(depth)]
            )
            self.pools = nn.ModuleList([nn.MaxPool2d(2) for _ in range(depth)])
            self.ups = nn.ModuleList(
                [nn.ConvTranspose2d(chs[i + 1], chs[i], 2, stride=2) for i in range(depth)][::-1]
            )
            self.convs = nn.ModuleList(
                [DoubleConv(chs[i] * 2, chs[i]) for i in range(depth)][::-1]
            )
            self.head = nn.Conv2d(chs[0], out_channels, 1)

        def forward(self, x):
            skips = []
            for i, down in enumerate(self.downs):
                x = down(x)
                if i < len(self.pools):
                    skips.append(x)
                    x = self.pools[i](x)
            for up, conv, skip in zip(self.ups, self.convs, reversed(skips)):
                x = up(x)
                if x.shape[-2:] != skip.shape[-2:]:      # 非 2 的整数次幂时对齐
                    x = torch.nn.functional.interpolate(
                        x, size=skip.shape[-2:], mode="bilinear", align_corners=False)
                x = conv(torch.cat([skip, x], dim=1))
            return self.head(x)

    return UNet()


class _SliceDataset:
    """把 3D 病例切成 2D 切片样本（只保留含前景的层 ±margin）。"""

    def __init__(self, items, patch_size: int, augment: bool, seed: int = 0):
        self.items = items
        self.patch = patch_size
        self.augment = augment
        self.rng = np.random.default_rng(seed)
        self.torch = _require_torch()

    def __len__(self):
        return len(self.items)

    def __getitem__(self, i):
        img, msk = self.items[i]
        t = self.torch
        img = np.array(img, dtype=np.float32, copy=True)
        msk = np.array(msk, dtype=np.float32, copy=True)
        if self.augment:
            if self.rng.random() < 0.5:
                img, msk = img[:, ::-1], msk[:, ::-1]
            if self.rng.random() < 0.5:
                img, msk = img[::-1, :], msk[::-1, :]
            k = int(self.rng.integers(0, 4))
            if k:
                img, msk = np.rot90(img, k), np.rot90(msk, k)
            if self.rng.random() < 0.3:                  # 强度抖动
                img = img * float(self.rng.uniform(0.9, 1.1)) + float(self.rng.uniform(-0.05, 0.05))
        return (t.from_numpy(np.ascontiguousarray(img))[None],
                t.from_numpy(np.ascontiguousarray(msk))[None])


def _pad_to(img: np.ndarray, size: int) -> np.ndarray:
    """右下补齐到 size×size。用 reflect 而不是补 0，避免网络学到"黑边=边界"。"""
    h, w = img.shape
    if h == size and w == size:
        return img
    mode = "reflect" if min(h, w) > 8 else "constant"
    return np.pad(img, ((0, max(0, size - h)), (0, max(0, size - w))), mode=mode)


def _collect_slices(root: Path, cases, cfg: SegConfig):
    """读病例 → 归一化 → 只取含病灶的层 → 补齐到 patch_size。"""
    from ..radiomics.datasets import read_nifti

    items, spacing_of = [], {}
    for case in cases:
        img = read_nifti(root / "images" / f"{case}.nii.gz")
        msk = read_nifti(root / "masks" / f"{case}.nii.gz")
        vol = _robust_norm(np.asarray(img.data, dtype=np.float32))
        m = (np.asarray(msk.data) > 0).astype(np.float32)
        spacing_of[case] = tuple(float(s) for s in img.spacing)
        for z in foreground_slices(m, margin=cfg.slice_margin, min_pixels=cfg.min_fg_pixels):
            items.append((_pad_to(vol[:, :, z], cfg.patch_size),
                          _pad_to(m[:, :, z], cfg.patch_size)))
    return items, spacing_of


def _loss_fn(cfg: SegConfig):
    torch = _require_torch()
    import torch.nn as nn

    bce = nn.BCEWithLogitsLoss(pos_weight=torch.tensor([cfg.pos_weight], dtype=torch.float32))

    def dice_loss(logits, target, eps: float = 1e-6):
        prob = torch.sigmoid(logits)
        num = 2 * (prob * target).sum(dim=(1, 2, 3)) + eps
        den = prob.sum(dim=(1, 2, 3)) + target.sum(dim=(1, 2, 3)) + eps
        return 1 - (num / den).mean()

    def total(logits, target):
        if cfg.loss == "dice":
            return dice_loss(logits, target)
        if cfg.loss == "bce":
            return bce(logits, target)
        return dice_loss(logits, target) + bce(logits, target)

    return total


def _amp_ctx(cfg: SegConfig, device: str):
    import contextlib

    if not cfg.amp or device.startswith("cpu"):
        return contextlib.nullcontext()
    torch = _require_torch()
    dtype = torch.bfloat16 if device.startswith("npu") else torch.float16
    try:
        return torch.autocast(device_type=device.split(":")[0], dtype=dtype)
    except Exception:
        return contextlib.nullcontext()


def train_segmenter(
    root: str | Path,
    cfg: SegConfig | None = None,
    run: RunContext | None = None,
    cases: list[str] | None = None,
) -> Result:
    """训练 2D U-Net。目录约定 ``root/images/*.nii.gz`` + ``root/masks/*.nii.gz``。"""
    torch = _require_torch()
    from torch.utils.data import DataLoader

    cfg = cfg or SegConfig()
    root = Path(root)
    torch.manual_seed(cfg.seed)
    np.random.seed(cfg.seed)

    table = prepare_cases(root, slice_margin=cfg.slice_margin,
                          min_fg_pixels=cfg.min_fg_pixels, strict=False)
    all_cases = list(table["case"])
    if cases:
        all_cases = [c for c in all_cases if c in set(cases)]
    if len(all_cases) < 2:
        raise ValueError(f"至少需要 2 例（影像+掩膜）才能划分训练/验证，当前 {len(all_cases)}")

    rng = np.random.default_rng(cfg.seed)
    order = list(rng.permutation(all_cases))
    n_val = max(1, int(round(len(all_cases) * cfg.val_fraction)))
    val_cases, train_cases = order[:n_val], order[n_val:]

    device = _device_str(cfg.device)
    res = Result.create("U-Net 分割训练", run, n_train=len(train_cases),
                        n_val=len(val_cases), patch_size=cfg.patch_size,
                        loss=cfg.loss, device=device)

    train_items, spacing_of = _collect_slices(root, train_cases, cfg)
    val_items, _ = _collect_slices(root, val_cases, cfg)
    if not train_items:
        raise ValueError("训练集没有含前景的切片，检查 mask 是否为空")
    res.add_metric("train_slices", len(train_items))
    res.add_metric("val_slices", len(val_items))

    model = build_unet(cfg.in_channels, cfg.base_channels, cfg.depth).to(device)
    res.add_metric("n_params", int(sum(p.numel() for p in model.parameters())))

    ds_train = _SliceDataset(train_items, cfg.patch_size, cfg.augment, seed=cfg.seed)
    ds_val = _SliceDataset(val_items or train_items, cfg.patch_size, False, seed=cfg.seed + 1)
    dl_train = DataLoader(ds_train, batch_size=cfg.batch_size, shuffle=True,
                          num_workers=cfg.workers, pin_memory=False, drop_last=False)
    dl_val = DataLoader(ds_val, batch_size=cfg.batch_size, shuffle=False,
                        num_workers=cfg.workers, pin_memory=False)

    opt = torch.optim.AdamW(model.parameters(), lr=cfg.lr, weight_decay=cfg.weight_decay)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=max(cfg.epochs, 1))
    criterion = _loss_fn(cfg)

    history, best, best_state, bad = [], -1.0, None, 0
    ckpt = res.run.path("best_model.pth")
    for epoch in range(1, cfg.epochs + 1):
        t0 = time.time()
        model.train()
        tot_loss, n_seen = 0.0, 0
        for img, msk in dl_train:
            img, msk = img.to(device), msk.to(device)
            opt.zero_grad(set_to_none=True)
            with _amp_ctx(cfg, device):
                logits = model(img)
                loss = criterion(logits, msk)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 5.0)
            opt.step()
            tot_loss += float(loss.detach()) * img.shape[0]
            n_seen += img.shape[0]
        sched.step()
        if device.startswith("npu"):
            torch.npu.synchronize()
        elif device.startswith("cuda"):
            torch.cuda.synchronize()

        model.eval()
        dices = []
        with torch.no_grad():
            for img, msk in dl_val:
                img, msk = img.to(device), msk.to(device)
                pred = (torch.sigmoid(model(img)) >= cfg.pos_threshold).float()
                inter = (pred * msk).sum(dim=(1, 2, 3))
                den = pred.sum(dim=(1, 2, 3)) + msk.sum(dim=(1, 2, 3))
                dices.extend([float(v) for v in (2 * inter + 1e-6) / (den + 1e-6)])
        val_dice = float(np.mean(dices)) if dices else 0.0
        history.append({"epoch": epoch, "loss": round(tot_loss / max(n_seen, 1), 4),
                        "val_dice": round(val_dice, 4), "seconds": round(time.time() - t0, 1)})
        print(f"epoch {epoch:3d}  loss={tot_loss / max(n_seen, 1):.4f}  "
              f"val_dice={val_dice:.4f}  ({time.time() - t0:.0f}s)")

        if val_dice > best:
            best, bad = val_dice, 0
            best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}
            torch.save({"state_dict": best_state, "cfg": dict(cfg.__dict__),
                        "val_dice": best}, ckpt)
        else:
            bad += 1
            if bad >= cfg.patience:
                res.add_text(f"验证 Dice 连续 {cfg.patience} 轮无提升，第 {epoch} 轮早停。")
                break

    res.add_table("history", pd.DataFrame(history))
    res.add_metric("best_val_dice", round(best, 4))
    res.add_metric("checkpoint", str(ckpt))

    if best_state is not None:
        model.load_state_dict(best_state)
    rows = []
    for case in val_cases:
        try:
            m = evaluate_case(model, root, case, cfg, device)
        except Exception as exc:
            res.warn(f"{case} 体积评估失败：{type(exc).__name__}: {exc}")
            continue
        if m:
            rows.append({"case": case, **m})
    if rows:
        vt = pd.DataFrame(rows)
        res.add_table("val_cases", vt)
        res.add_metric("val_volume_dice_mean", round(float(vt["dice"].mean()), 4))
        res.add_metric("val_hd95_mean", round(float(np.nanmean(vt["hd95"].to_numpy())), 3))
    res.save()
    return res


def predict_volume(model, volume: np.ndarray, spacing=None, cfg: SegConfig | None = None,
                   device=None) -> np.ndarray:
    """逐层预测并拼回 3D 概率图（不后处理，阈值交给调用方）。层在最后一维。"""
    torch = _require_torch()
    cfg = cfg or SegConfig()
    dev = device or _device_str(cfg.device)
    vol = np.asarray(volume, dtype=np.float32)
    out = np.zeros(vol.shape, dtype=np.float32)
    model.eval()
    with torch.no_grad():
        for z in range(vol.shape[-1]):
            sl = _pad_to(vol[:, :, z], cfg.patch_size)
            x = torch.from_numpy(np.ascontiguousarray(sl))[None, None].to(dev)
            prob = torch.sigmoid(model(x))[0, 0].float().cpu().numpy()
            out[:, :, z] = prob[: vol.shape[0], : vol.shape[1]]
    return out


def evaluate_case(model, root: str | Path, case: str, cfg: SegConfig, device=None) -> dict:
    """单例体积级评估：读取 → 归一化 → 逐层预测 → 后处理 → Dice/HD95。"""
    from ..radiomics.datasets import read_nifti

    root = Path(root)
    img = read_nifti(root / "images" / f"{case}.nii.gz")
    msk = read_nifti(root / "masks" / f"{case}.nii.gz")
    vol = _robust_norm(np.asarray(img.data, dtype=np.float32))
    prob = predict_volume(model, vol, img.spacing, cfg, device)
    pred = postprocess(prob, keep_largest=cfg.keep_largest, fill=cfg.fill,
                       threshold=cfg.pos_threshold)
    return case_metrics(pred, np.asarray(msk.data) > 0, img.spacing)


def segment_folder(
    root: str | Path,
    checkpoint: str | Path,
    out_dir: str | Path | None = None,
    run: RunContext | None = None,
) -> Result:
    """用训练好的权重批量勾画，mask 写成 NIfTI（可直接进影像组学流水线）。"""
    torch = _require_torch()

    from ..radiomics.datasets import Volume, read_nifti, write_nifti

    root = Path(root)
    out_dir = Path(out_dir) if out_dir else (run.dir if run else root / "pred_masks")
    out_dir.mkdir(parents=True, exist_ok=True)
    state = torch.load(checkpoint, map_location="cpu", weights_only=False)
    saved = state.get("cfg") or {}
    cfg = SegConfig(**{k: v for k, v in saved.items() if k in SegConfig().__dict__})
    cfg.device = "auto"                       # 换机器时不沿用旧设备串
    device = _device_str(cfg.device)

    model = build_unet(cfg.in_channels, cfg.base_channels, cfg.depth)
    model.load_state_dict(state["state_dict"])
    model.to(device)

    res = Result.create("U-Net 批量勾画", run, checkpoint=str(checkpoint), device=device)
    rows = []
    for p in sorted((root / "images").glob("*.nii.gz")):
        case = p.name[: -len(".nii.gz")]
        img = read_nifti(p)
        prob = predict_volume(model, _robust_norm(np.asarray(img.data, dtype=np.float32)),
                              img.spacing, cfg, device)
        mask = postprocess(prob, keep_largest=cfg.keep_largest, fill=cfg.fill,
                           threshold=cfg.pos_threshold)
        path = write_nifti(Volume(mask.astype(np.uint8), img.spacing, img.origin),
                           out_dir / f"{case}.nii.gz", dtype=np.uint8)
        rows.append({"case": case, "pred_voxels": int(mask.sum()), "file": str(path)})
    if rows:
        res.add_table("predicted", pd.DataFrame(rows))
        res.add_metric("n_cases", len(rows))
    else:
        res.warn(f"{root / 'images'} 里没有 .nii.gz 文件")
    res.save()
    return res
