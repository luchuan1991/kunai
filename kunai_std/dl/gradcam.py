"""Grad-CAM：让医生看到"模型在看哪里"。

实现要点
--------
* 用 forward/backward hook 抓最后一层卷积的特征图与梯度，按通道加权求和
* 只支持 2D CNN（3D 需要按 depth 切片，本库暂不做，避免给出错误的可视化）
* 输出叠加图（原图 + 热力）与纯热力图，均写进 run 目录

医学影像上的注意
----------------
热力图是**模型注意力**，不是病灶本身。论文里必须配一句"Grad-CAM 仅提示模型关注区域，
不作为诊断依据"，否则容易被审稿人质疑因果解读。
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from ..core.config import RunContext
from ..core.io import style
from ..core.result import Result


class GradCAM:
    """极简 Grad-CAM（Selvaraju et al., 2017）。"""

    def __init__(self, model, target_layer=None):
        import torch

        self.model = model
        self.model.eval()
        self.target_layer = target_layer or self._guess_layer(model)
        self.activations = None
        self.gradients = None
        # 最后特征图的空间尺寸：Grad-CAM 的分辨率上限就是它，
        # 2×2 的图插值回 64×64 只会得到四块色块，谈不上"定位"
        self.fm_shape: tuple[int, int] | None = None
        self._handles = [
            self.target_layer.register_forward_hook(self._save_activation),
            self.target_layer.register_full_backward_hook(self._save_gradient),
        ]

    @staticmethod
    def _guess_layer(model):
        """找最后一个卷积层（resnet/densenet/自定义 CNN/ODConv 动态卷积都适用）。"""
        import torch

        last = None
        for m in model.modules():
            # ODConv2d 不是 Conv2d 子类（核是 5 维参数），按类名兜上
            if isinstance(m, torch.nn.Conv2d) or type(m).__name__ == "ODConv2d":
                last = m
        if last is None:
            raise ValueError("模型中没有 Conv2d，无法做 Grad-CAM")
        return last

    def _save_activation(self, module, inputs, output):
        self.activations = output.detach()

    def _save_gradient(self, module, grad_in, grad_out):
        self.gradients = grad_out[0].detach()

    def __call__(self, x, class_idx: int | None = None) -> np.ndarray:
        """``x`` 为 1×C×H×W（已归一化）；返回 H×W 的热力图（0–1）。"""
        import torch

        out = self.model(x)
        if class_idx is None:
            class_idx = int(out.argmax(dim=1).item())
        self.model.zero_grad()
        out[0, class_idx].backward()

        self.fm_shape = tuple(int(v) for v in self.activations.shape[-2:])
        weights = self.gradients.mean(dim=(2, 3), keepdim=True)
        cam = (weights * self.activations).sum(dim=1, keepdim=True)
        cam = torch.relu(cam)
        cam = torch.nn.functional.interpolate(
            cam, size=x.shape[-2:], mode="bilinear", align_corners=False
        )
        cam = cam[0, 0].cpu().numpy()
        cam = (cam - cam.min()) / max(cam.max() - cam.min(), 1e-9)
        return cam

    def close(self):
        for h in self._handles:
            h.remove()


def _denorm(x: np.ndarray) -> np.ndarray:
    """把 ImageNet 归一化后的 CHW 还原成可显示的 HWC（0–1）。"""
    mean = np.array([0.485, 0.456, 0.406]).reshape(3, 1, 1)
    std = np.array([0.229, 0.224, 0.225]).reshape(3, 1, 1)
    img = x * std + mean
    img = np.clip(img, 0, 1)
    return np.transpose(img, (1, 2, 0))


def _load_cam_mask(path, size: tuple[int, int]) -> np.ndarray:
    """读病灶掩膜并缩放到热力图尺寸（返回 bool 的 H×W）。"""
    p = Path(str(path))
    if not p.exists():
        raise ValueError(f"掩膜文件不存在：{p}")
    low = p.name.lower()
    if low.endswith((".nii", ".nii.gz")):
        import nibabel as nib

        arr = np.asanyarray(nib.load(str(p)).dataobj)
        arr = np.squeeze(arr)
        while arr.ndim > 2:                      # 取前景最多的那一层
            axis = int(np.argmax(arr.shape))
            arr = arr.max(axis=axis)
    elif low.endswith(".npy"):
        arr = np.squeeze(np.load(p))
    else:
        from PIL import Image

        arr = np.asarray(Image.open(p).convert("L"))
    m = arr > 0
    h, w = size
    if m.shape != (h, w):
        from PIL import Image

        m = np.asarray(Image.fromarray(m.astype(np.uint8) * 255).resize((w, h),
                        resample=Image.NEAREST)) > 127
    return m


def localization_metrics(cam: np.ndarray, mask: np.ndarray, top_frac: float = 0.1) -> dict:
    """热力图是否落在病灶上（论文里"注意力可信"的定量证据）。

    单看叠加图很容易被"热力在脑子上"这种宽松印象骗过；这里给四个可核对的数：
    * ``peak_in_mask``：峰值像素是否落在掩膜内（最严）
    * ``energy_in_mask``：热力图能量（求和）落在掩膜内的占比
    * ``top_precision``：热力最高的 top_frac 像素里，有多少比例在掩膜内
    * ``cam_iou``：热力 ≥0.5 的区域与掩膜的交并比
    """
    cam = np.asarray(cam, dtype=float)
    m = np.asarray(mask, dtype=bool)
    if cam.shape != m.shape:
        raise ValueError(f"热力图 {cam.shape} 与掩膜 {m.shape} 尺寸不一致")
    total = float(cam.sum())
    peak = np.unravel_index(int(np.argmax(cam)), cam.shape)
    k = max(1, int(round(cam.size * top_frac)))
    # 严格取 k 个像素：用 >= 阈值在有并列值时会一次纳入整幅图
    # （实测"病灶内 10、背景 0.01"这种构造下 top-k 精确率被稀释成病灶面积占比）
    flat = cam.ravel()
    top_idx = np.argpartition(flat, -k)[-k:]
    top = np.zeros(flat.size, dtype=bool)
    top[top_idx] = True
    top = top.reshape(cam.shape)
    bin_cam = cam >= 0.5
    inter = float((bin_cam & m).sum())
    union = float((bin_cam | m).sum())
    area = float(m.mean())
    energy = float(cam[m].sum() / total) if total > 0 else 0.0
    top_prec = float((top & m).sum() / max(top.sum(), 1))
    # 富集倍数 = 落在病灶内的比例 / 病灶面积占比。
    # 1.0 等价于"随机撒点"，这是唯一能跨病灶大小比较的判据：
    # 病灶只占 2% 面积时，能量 0.5 已经是很强的定位，而 0.2 仍可能是随机。
    return {
        "peak_in_mask": bool(m[peak]),
        "peak_yx": [int(peak[0]), int(peak[1])],
        "energy_in_mask": round(energy, 4),
        "top_precision": round(top_prec, 4),
        "cam_iou": round(inter / union, 4) if union else 0.0,
        "mask_area_frac": round(area, 4),
        "energy_enrichment": round(energy / area, 2) if area > 0 else 0.0,
        "top_enrichment": round(top_prec / area, 2) if area > 0 else 0.0,
    }


def gradcam(
    checkpoint: str | Path,
    image: str | Path,
    run: RunContext | None = None,
    class_idx: int | None = None,
    device: str = "auto",
    mask: str | Path | None = None,
    top_frac: float = 0.1,
    size: int | None = None,
) -> Result:
    """对单张图生成 Grad-CAM 叠加图；给了病灶掩膜就顺带算定位指标。

    ``size`` 可覆盖训练时的输入尺寸。**热力图分辨率由最后特征图决定**：
    ResNet18 的下采样倍数是 32，输入 64 时特征图只有 2×2，插值回来就是四块色块。
    要定位病灶，输入需要让最后特征图至少 7×7（即 224 左右）。
    """
    import torch

    from .data import load_image
    from .train import load_checkpoint

    model, classes, meta = load_checkpoint(checkpoint, device)
    dev = next(model.parameters()).device
    use_size = int(size or meta.get("size", 224))
    x = load_image(Path(image), meta.get("in_channels", 3), use_size)[None].to(dev)

    cam_fn = GradCAM(model)
    fm_shape = None
    try:
        cam = cam_fn(x, class_idx)
        fm_shape = cam_fn.fm_shape
        with torch.no_grad():
            prob = torch.softmax(model(x).float(), dim=1)[0].cpu().numpy()
    finally:
        cam_fn.close()

    idx = int(np.argmax(prob)) if class_idx is None else class_idx
    plt = style()
    fig, axes = plt.subplots(1, 2, figsize=(8, 4))
    base = _denorm(x[0].detach().cpu().numpy())
    axes[0].imshow(base if base.shape[-1] == 3 else base[..., 0], cmap=None if base.shape[-1] == 3 else "gray")
    axes[0].set_title("原图")
    axes[0].axis("off")
    axes[1].imshow(base if base.shape[-1] == 3 else base[..., 0],
                   cmap=None if base.shape[-1] == 3 else "gray")
    axes[1].imshow(cam, cmap="jet", alpha=0.45)
    loc = {}
    if mask is not None:
        mbool = _load_cam_mask(mask, cam.shape)
        axes[1].contour(mbool.astype(float), levels=[0.5], colors="lime", linewidths=1.2)
        loc = localization_metrics(cam, mbool, top_frac=top_frac)
    axes[1].set_title(f"Grad-CAM（{classes[idx]}，p={prob[idx]:.3f}）"
                      + ("＋绿线=病灶边界" if mask is not None else ""))
    axes[1].axis("off")
    res = Result.create("Grad-CAM", run, image=Path(image).name, pred=classes[idx],
                        prob=round(float(prob[idx]), 4), input_size=use_size,
                        feature_map=(f"{fm_shape[0]}×{fm_shape[1]}" if fm_shape else None))
    if fm_shape and min(fm_shape) < 4:
        res.warn(
            f"最后特征图只有 {fm_shape[0]}×{fm_shape[1]}：热力图的分辨率上限就是它，"
            "插值回原图只会得到几块色块，**不能用来判断模型看的是不是病灶**。"
            f"当前输入 {use_size}；把输入尺寸提到 224 左右（或改用更浅的 target 层）再看。"
        )
    res.add_figure(fig, "gradcam")
    plt.close(fig)
    res.add_table("probs", pd.DataFrame(
        {"类别": classes, "概率": prob.round(4)}
    ))
    if loc:
        res.add_table("localization", pd.DataFrame([
            {"指标": "能量富集倍数（1=随机）", "取值": loc["energy_enrichment"]},
            {"指标": f"top {top_frac:.0%} 像素富集倍数", "取值": loc["top_enrichment"]},
            {"指标": "能量落在病灶内占比", "取值": loc["energy_in_mask"]},
            {"指标": f"top {top_frac:.0%} 像素精确率", "取值": loc["top_precision"]},
            {"指标": "热力≥0.5 区域与病灶 IoU", "取值": loc["cam_iou"]},
            {"指标": "病灶面积占比", "取值": loc["mask_area_frac"]},
            {"指标": "峰值像素是否在病灶内（严格）", "取值": "是" if loc["peak_in_mask"] else "否"},
            {"指标": "峰值坐标 (y, x)", "取值": str(loc["peak_yx"])},
        ]))
        res.add_metric("energy_enrichment", loc["energy_enrichment"])
        res.add_metric("top_enrichment", loc["top_enrichment"])
        res.add_metric("energy_in_mask", loc["energy_in_mask"])
        res.add_metric("top_precision", loc["top_precision"])
        res.add_metric("cam_iou", loc["cam_iou"])
        res.add_metric("peak_in_mask", loc["peak_in_mask"])
        # 判读必须用**富集倍数**而不是能量占比：病灶只占 6.7% 面积时，
        # 能量 0.155 已相当于 2.3 倍富集（有定位），而 0.5 的阈值永远达不到。
        # 峰值是单像素判据，7×7 上采样后偏两像素就判否——只作参考，不作结论。
        enr = loc["energy_enrichment"]
        if enr >= 2.0 and loc["top_enrichment"] >= 2.0:
            verdict = "热力明显集中在病灶附近，可作为注意力证据"
        elif enr >= 1.5:
            verdict = "热力偏向病灶但较弥散（常见于高斯样病灶与 7×7 上采样），可作弱证据"
        elif enr >= 1.2:
            verdict = "热力与病灶只有轻微重合，不能单独作为注意力证据"
        else:
            verdict = "热力与随机撒点无异，模型很可能靠全局统计量而非病灶做判断"
        res.add_text(
            f"定位评价：{verdict}（能量富集 {enr}×，top-{top_frac:.0%} 富集 {loc['top_enrichment']}×）。"
            "判读口径：1× 等于随机；峰值命中是单像素判据，上采样后易偏，只作参考。"
        )
    res.add_text("热力图仅提示模型关注区域，不作为诊断依据。")
    res.save()
    return res
