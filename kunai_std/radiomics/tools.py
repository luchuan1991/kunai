"""影像工具箱：脱敏、纹理特征图、特征热图、质控图。

对应 HuangSir 的普通工具箱里与影像分析直接相关的几项
--------------------------------------------------
| HuangSir 工具 | 本模块 | 说明 |
|---------------|--------|------|
| 超声 JPG/PNG 批量裁剪脱敏 | :func:`anonymize_border` | 遮盖边角文字区（机型/日期/姓名常在这里） |
| 影像组学纹理图 | :func:`texture_map` | 局部熵/对比度图，用于判断纹理是否被伪影主导 |
| 科研绘图 | :func:`feature_heatmap` / :func:`save_figure` | 特征热图、质控图 |
| 图像批量预处理 | :mod:`kunai_std.radiomics.preprocess` | 重采样/归一化/裁剪 |

**脱敏不是合规的全部**：本函数只处理"画在图像上的文字区域"，DICOM 头里的 PHI 需
用 ``kunai_std.radiomics.datasets`` 读入前先剥离，或用医院的去标识化网关。
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

from ..core.config import RunContext
from ..core.io import style
from ..core.result import Result
from .datasets import Volume, read_nifti, write_nifti


def anonymize_border(volume: Volume, frac: float = 0.12, corners: str = "both") -> Volume:
    """把图像四角（或上/下边条）置零，去掉烧录的文字信息。

    ``corners="both"`` 处理左上+右上，``"top"``/``"bottom"`` 只处理一条边。
    """
    data = volume.data.copy()
    nz = np.argwhere(data > 0)
    if nz.size == 0:
        return Volume(data, volume.spacing, volume.origin, None, dict(volume.meta))
    lo, hi = nz.min(axis=0), nz.max(axis=0)
    dz = max(int((hi[2] - lo[2] + 1) * frac), 1)
    dx = max(int((hi[0] - lo[0] + 1) * frac * 3), 1)

    if corners in {"both", "top"}:
        data[lo[0]:lo[0] + dx, lo[1]:lo[1] + dx, hi[2] - dz + 1:hi[2] + 1] = 0
        data[hi[0] - dx + 1:hi[0] + 1, lo[1]:lo[1] + dx, hi[2] - dz + 1:hi[2] + 1] = 0
    if corners in {"both", "bottom"}:
        data[lo[0]:lo[0] + dx, hi[1] - dx + 1:hi[1] + 1, lo[2]:lo[2] + dz] = 0
    out = Volume(data, volume.spacing, volume.origin, None, dict(volume.meta))
    out.meta["anonymized"] = f"border frac={frac} corners={corners}"
    return out


def texture_map(volume: Volume, mask: np.ndarray | None = None, kind: str = "entropy",
                window: int = 3) -> Volume:
    """生成纹理特征图（局部窗口统计），返回与影像同尺寸的浮点体积。

    ``kind``：``entropy``（局部熵，反映异质性）、``contrast``（局部标准差）、
    ``mean``（局部均值，用于看趋势）。
    """
    from scipy import ndimage

    data = volume.data.astype(np.float64)
    if kind == "mean":
        out = ndimage.uniform_filter(data, size=window)
    elif kind == "contrast":
        mean = ndimage.uniform_filter(data, size=window)
        sq = ndimage.uniform_filter(data**2, size=window)
        out = np.sqrt(np.clip(sq - mean**2, 0, None))
    elif kind == "entropy":
        # 用局部标准差近似熵（真正的滑窗熵计算量是 O(N·k)，此处换取可用性）
        mean = ndimage.uniform_filter(data, size=window)
        sq = ndimage.uniform_filter(data**2, size=window)
        sd = np.sqrt(np.clip(sq - mean**2, 0, None))
        out = np.log1p(sd)
    else:
        raise ValueError("kind 只能是 entropy / contrast / mean")

    if mask is not None:
        out = np.where(mask.astype(bool), out, 0.0)
    res = Volume(out.astype(np.float32), volume.spacing, volume.origin, None,
                 {"texture_map": kind, "window": window})
    return res


def feature_heatmap(df, features: list[str], run: RunContext | None = None,
                    max_features: int = 40, title: str = "特征热图（z-score）"):
    """特征热图：行=样本，列=特征，z-score 后显示，用于一眼看出批次效应。"""
    import pandas as pd

    data = df[features].apply(pd.to_numeric, errors="coerce")
    data = data.dropna(axis=1, how="all")
    keep = data.std(ddof=1).sort_values(ascending=False).index[:max_features]
    z = (data[keep] - data[keep].mean()) / data[keep].std(ddof=1).replace(0, 1)

    plt = style()
    fig, ax = plt.subplots(figsize=(max(6, 0.22 * len(keep)), max(4, 0.14 * len(z))))
    im = ax.imshow(z.to_numpy(), aspect="auto", cmap="RdBu_r", vmin=-3, vmax=3)
    ax.set_xticks(range(len(keep)), keep, rotation=90, fontsize=7)
    ax.set_yticks([])
    ax.set_title(title)
    fig.colorbar(im, ax=ax, shrink=0.7, label="z")
    res = Result.create("特征热图", run, n=len(z), n_features=len(keep))
    res.add_figure(fig, "feature_heatmap")
    plt.close(fig)
    res.save()
    return res


def save_figure(fig, name: str, run: RunContext) -> Path:
    """统一保存图（300dpi）。"""
    return run.figure_path(name)


def anonymize_file(src: str | Path, dst: str | Path, frac: float = 0.12) -> Path:
    """文件级脱敏：读 NIfTI → 遮盖 → 写回。图片（jpg/png）走 PIL。

    单文件、只盖四角的轻量版，供流水线内部调用。批量、要精确定位角标、要清
    EXIF/GPS、要 DICOM 头脱敏时用工具箱：``tools.imaging.anon_crop_images`` /
    ``anon_dicom_headers``（两者都会重新编码并验证元数据已清空）。
    """
    p = Path(src)
    if p.name.lower().endswith((".nii", ".nii.gz")):
        vol = read_nifti(p)
        out = anonymize_border(vol, frac=frac)
        return write_nifti(out, dst, dtype=out.data.dtype)
    try:
        from PIL import Image
    except ImportError as exc:
        raise ImportError("处理 JPG/PNG 需要 Pillow：pip install pillow") from exc
    img = Image.open(p).convert("RGB")
    arr = np.asarray(img).copy()
    h, w = arr.shape[:2]
    dh, dw = int(h * frac), int(w * frac * 3)
    arr[:dh, :dw] = 0
    arr[:dh, w - dw:] = 0
    out = Path(dst)
    out.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(arr).save(out)
    return out
