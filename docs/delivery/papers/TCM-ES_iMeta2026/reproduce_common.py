"""TCM-ES 论文复现：公共工具（读表校验 + 四件套导出）。

设计原则（与原作者 fig1.Rmd / fig2.Rmd 一致）：
- 只读 figure_data  deposited 数值，不造数、不插值、不重新拟合 PCA。
- 缺失值 / 非有限值 / 重复键一律报错，绝不静默丢弃。
- 出图规格按项目交付偏好：300 dpi、RGB、无 alpha、白底、中文名。

用法：from reproduce_common import read_table, save_figure, ROOT, FD, OUT
"""
from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

# 路径：脚本位于 TCM-ES_iMeta2026/，仓库源数据在 source/figure_data
BASE = Path(__file__).resolve().parent
SOURCE = BASE.parent / "TCM-ES_iMeta2026_source"   # 与脚本目录平级
FD = SOURCE / "figure_data"          # figure_data 根
OUT = BASE / "figures"               # 成品输出
OUT.mkdir(exist_ok=True)

DPI = 300
# 作者原始配色（fig1.Rmd / fig2.Rmd 中显式给出）
PALETTE = ["#4C78A8", "#54A24B", "#C44E52", "#B279A2", "#F58518"]
GROUP_WIDTH = 0.8
POINT_SIZE = 10
POINT_ALPHA = 0.35

plt.rcParams.update({
    "font.size": 9,
    "font.family": "sans-serif",
    # 中文证候标签（1C 面板）需可显示；雅黑不存在时回退黑体/DejaVu
    "font.sans-serif": ["Microsoft YaHei", "SimHei", "DejaVu Sans"],
    "svg.fonttype": "none",   # SVG 保留文字可编辑
    "pdf.fonttype": 42,       # PDF 嵌入 TrueType
    "axes.unicode_minus": False,
})


def read_table(path: Path | str, numeric=(), keys=()) -> pd.DataFrame:
    """读 deposited CSV；缺失/非有限/重复键直接抛错，不静默处理。"""
    df = pd.read_csv(path)
    if df.empty or df.isna().any().any():
        raise ValueError(f"空表或存在缺失值: {path}")
    for col in numeric:
        df[col] = pd.to_numeric(df[col], errors="raise")
        if not np.isfinite(df[col].to_numpy(dtype=float)).all():
            raise ValueError(f"非有限值: {path}, {col}")
    if keys and df.duplicated(list(keys)).any():
        raise ValueError(f"重复键: {path}, {keys}")
    return df


def nonnegative(values) -> None:
    if np.any(np.asarray(values, dtype=float) < 0):
        raise ValueError("出现负的不确定性或计数")


def tidy_axes(fig) -> None:
    """去掉上/右边框，作者 save() 的等价实现。"""
    for ax in fig.axes:
        if ax.name != "3d":
            ax.spines[["top", "right"]].set_visible(False)


def save_figure(fig, name: str) -> dict:
    """导出 PNG(300dpi,RGB,白底) + PDF + SVG + TIFF(LZW,RGB)。

    name 用中文文件名（项目交付偏好）。返回各格式绝对路径。
    """
    tidy_axes(fig)
    fig.patch.set_facecolor("white")
    for ax in fig.axes:
        if ax.name != "3d":
            ax.set_facecolor("white")
    fig.tight_layout()
    paths = {}
    # 位图链：PNG 与 TIFF 由同一 canvas 直接导出，保证像素一致
    png = OUT / f"{name}.png"
    fig.savefig(png, dpi=DPI, facecolor="white")
    # matplotlib 默认写 RGBA；按项目交付偏好强制转 RGB 无 alpha（白底已铺）
    from PIL import Image as _Image
    _im = _Image.open(png).convert("RGB")
    _im.save(png, dpi=(DPI, DPI))
    paths["png"] = png
    # 矢量链
    pdf = OUT / f"{name}.pdf"
    svg = OUT / f"{name}.svg"
    fig.savefig(pdf, facecolor="white")
    fig.savefig(svg, facecolor="white")
    paths["pdf"], paths["svg"] = pdf, svg
    plt.close(fig)
    # TIFF：PNG 无损转 RGB，写 300dpi 元数据（无 alpha）
    from PIL import Image
    im = Image.open(png).convert("RGB")
    tif = OUT / f"{name}.tif"
    im.save(tif, compression="tiff_lzw", dpi=(DPI, DPI))
    paths["tif"] = tif
    return paths


def check_png(name: str) -> dict:
    """校验出图规格：RGB / 无 alpha / 300dpi / 四角纯白。"""
    from PIL import Image
    import numpy as np
    p = OUT / f"{name}.png"
    im = Image.open(p)
    a = np.array(im.convert("RGB"))
    corners = [tuple(a[0, 0]), tuple(a[0, -1]), tuple(a[-1, 0]), tuple(a[-1, -1])]
    return {
        "mode": im.mode, "size": im.size, "dpi": im.info.get("dpi"),
        "has_alpha": im.mode in ("RGBA", "LA", "PA"), "corners_white": all(c == (255, 255, 255) for c in corners),
    }
