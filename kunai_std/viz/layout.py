"""多面板拼图与投稿格式导出。

设计取舍（重要）
----------------
Matplotlib 没有"把两张 Figure 合成一张"的官方接口。试过把 Axes 从旧画布重新挂到
新画布（``ax.remove()`` → ``set_figure`` → ``add_axes``），结果是 Axes 的
``transData`` 在首次绘制时被重新自动缩放，图形直接被拉飞出画布——这个坑很难在
不同 matplotlib 版本上稳定绕开。

所以本模块给两条路：

1. **推荐**：面板传"画图函数" ``lambda ax: waterfall(v, ax=ax)``，
   我们建好坐标轴再调用它，输出是**纯矢量**，期刊排版最理想。
2. **兜底**：面板传已有 Figure，我们按目标 dpi（默认 600）把它渲染成位图嵌进去，
   任何图都能拼，代价是 PDF 里该面板是位图（600dpi 位图多数期刊可接受）。
"""
from __future__ import annotations

import io
import math
from pathlib import Path

from ..core.io import style

__all__ = ["panel_grid", "save"]

#: 期刊常用格式：PNG 供预览，PDF 供排版（矢量），TIFF 供多数投稿系统
_FORMATS = ("png", "pdf")
_TIFF_DPI = 600


def _embed_figure(src, ax, dpi: int = 600, transparent: bool = False):
    """把一张图放进 ``ax``（兜底路径）。

    接受两种输入：已有 ``Figure``（先按 dpi 渲染成位图），以及**图片文件路径**
    —— 网页端只能给出路径，早期实现只认 Figure，传路径直接
    ``'str' object has no attribute 'savefig'``，等于这条命令在页面上必失败。
    """
    import matplotlib.pyplot as plt

    if isinstance(src, (str, Path)):
        path = Path(src)
        if not path.is_absolute():
            path = Path(__file__).resolve().parents[2] / path
        if not path.exists():
            raise FileNotFoundError(f"找不到面板文件：{src}")
        img = plt.imread(str(path))
        ax.imshow(img, interpolation="lanczos")
        ax.set_axis_off()
        return

    buf = io.BytesIO()
    src.savefig(buf, format="png", dpi=dpi, bbox_inches="tight",
                transparent=transparent, facecolor="white")
    buf.seek(0)
    img = plt.imread(buf)
    ax.imshow(img, interpolation="lanczos")
    ax.set_axis_off()
    buf.close()


def panel_grid(
    panels,
    ncol: int = 2,
    labels: list[str] | None = None,
    figsize: tuple[float, float] | None = None,
    label_size: int = 15,
    label_xy: tuple[float, float] = (-0.02, 1.02),
    title: str | None = None,
    embed_dpi: int = 600,
    panel_size: tuple[float, float] = (3.6, 3.0),
    wspace: float = 0.10,
    hspace: float = 0.14,
):
    """把多个面板拼成一张投稿图（Figure 1A/1B/1C）。

    参数
    ----
    panels : 列表，元素可以是
             - 可调用对象 ``fn(ax)``：**推荐**，矢量输出
             - 已有 ``Figure``：按 ``embed_dpi`` 渲染后嵌入（位图兜底）
    ncol : 每行几格
    labels : 面板字母，默认 A/B/C…；传 ``[]`` 不标注
    figsize : 目标尺寸（英寸）。不传时按 ``panel_size`` × 行列数估算
    label_xy : 字母位置（轴坐标系），默认左上角外侧

    返回
    ----
    新的 Figure（单一 Figure，直接交给 :func:`save` 即可）
    """
    style()
    import matplotlib.pyplot as plt

    panels = list(panels)
    if not panels:
        raise ValueError("至少给一个面板")

    n = len(panels)
    ncol = max(1, min(ncol, n))
    nrow = math.ceil(n / ncol)
    if figsize is None:
        figsize = (round(panel_size[0] * ncol + 0.3 * (ncol - 1), 2),
                   round(panel_size[1] * nrow + 0.3 * (nrow - 1), 2))

    fig = plt.figure(figsize=figsize, layout="constrained")
    gs = fig.add_gridspec(nrow, ncol, wspace=wspace, hspace=hspace)

    if labels is None:
        labels = [chr(ord("A") + i) for i in range(n)]
    labels = list(labels) if labels else []

    for i, panel in enumerate(panels):
        ax = fig.add_subplot(gs[i // ncol, i % ncol])
        if callable(panel) and not hasattr(panel, "savefig"):
            panel(ax)
        else:
            _embed_figure(panel, ax, dpi=embed_dpi)
        if i < len(labels):
            ax.text(label_xy[0], label_xy[1], labels[i], transform=ax.transAxes,
                    fontsize=label_size, fontweight="bold", va="top", ha="left")

    if title:
        fig.suptitle(title, fontsize=13)
    return fig


def save(
    fig,
    path: str | Path,
    formats: tuple[str, ...] = _FORMATS,
    dpi: int = 300,
    tight: bool = True,
    close: bool = False,
) -> dict[str, Path]:
    """按"主路径 + 多格式"保存，返回 ``{格式: 实际路径}``。

    - ``png``：dpi（默认 300），用于预览与 PPT
    - ``pdf``：矢量，用于 LaTeX/Word 排版
    - ``tiff``：600dpi + LZW 压缩，多数投稿系统要求
    - ``eps`` / ``svg``：需要时显式传入

    例：``save(fig, "figures/Figure1.png")`` → 同时产出 ``Figure1.pdf``；
    传 ``formats=("png","pdf","tiff")`` 再加一份 600dpi TIFF。
    """
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    out: dict[str, Path] = {}
    for fmt in formats:
        fmt = fmt.lower().lstrip(".")
        target = p.with_suffix(f".{fmt}")
        kw = {"bbox_inches": "tight"} if tight else {}
        if fmt in ("tif", "tiff"):
            fig.savefig(target, dpi=max(dpi, _TIFF_DPI),
                        pil_kwargs={"compression": "tiff_lzw"}, **kw)
        elif fmt == "pdf":
            fig.savefig(target, **kw)
        else:
            fig.savefig(target, dpi=dpi, **kw)
        out[fmt] = target
    if close:
        import matplotlib.pyplot as plt

        plt.close(fig)
    return out
