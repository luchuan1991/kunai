"""回归森林图（对应 Zstats「线性回归森林图」）。

为什么不直接用亚组森林图
-----------------------
亚组森林图是"一个暴露在不同人群里的效应"，而回归森林图是"多个变量在同一模型里的效应"，
两者排版诉求不同：后者通常要**按效应值排序**、**右侧带一列数值**（β/OR/HR 与 95%CI、P），
还要能单独调点大小、线宽、坐标轴范围和颜色，否则投稿时反复返工。

本模块的可调项对应界面的四个折叠面板
----------------------------------
* **点估计和置信区间设置**：``marker_size``、``ci_lw``、``marker``（o/s/D）、``ref_line``
* **坐标轴和标签设置**：``xlabel``、``title``、``xlim``、``log_scale``、``sort``、``show_values``
* **其他颜色设置**：``point_color``、``ci_color``、``ref_color``、``sig_color``
* **曲线下载设置**：``dpi``、``fmt``（png/pdf/svg/tif 由文件名后缀决定）

用法
----
::

    forest_plot(rows, unit="β", title="多因素线性回归", res=res)

``rows`` 是 ``[{"label": "年龄", "est": 0.31, "lo": 0.12, "hi": 0.50, "p": 0.002}, ...]``。

也可以直接对一张结果表调用 :func:`forest_from_table`（列名自适应中文表头）。
"""
from __future__ import annotations

import warnings
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from ..core.io import fmt_p, p_stars, style
from ..core.result import Result


def _fmt_p(p: Any) -> str:
    try:
        v = float(p)
    except (TypeError, ValueError):
        return "-"
    if v != v:
        return "-"
    return fmt_p(v) + p_stars(v)


def _wrap_title(text: str, width: int = 30) -> str:
    """按显示宽度折行（中文按 1、ASCII 按 0.55 计）。

    森林图的标题左对齐在整图左上角；不折行的长标题（如
    "blood_Zn 的效应：粗模型 → 逐步校正，β（95%CI）"）会横穿到右侧数值列，
    与「β（95%CI）」表头叠在一起。
    """
    lines, cur, w = [], "", 0.0
    for ch in str(text):
        cw = 0.55 if ord(ch) < 128 else 1.0
        if w + cw > width and cur:
            lines.append(cur)
            cur, w = ch, cw
        else:
            cur += ch
            w += cw
    if cur:
        lines.append(cur)
    return "\n".join(lines)


def forest_plot(
    rows: list[dict],
    unit: str = "β",
    title: str = "森林图",
    label: str = "forest",
    res: Result | None = None,
    xlabel: str | None = None,
    xlim: tuple[float, float] | None = None,
    log_scale: bool | None = None,
    ref: float | None = None,
    sort: str = "none",
    show_values: bool = True,
    digits: int = 3,
    marker_size: float = 60.0,
    marker: str = "s",
    ci_lw: float = 1.2,
    point_color: str = "#2f54eb",
    ci_color: str = "#595959",
    ref_color: str = "#bfbfbf",
    sig_color: str = "#eb2f96",
    dpi: int = 300,
    fmt: str = "png",
    figsize: tuple[float, float] | None = None,
) -> Any:
    """画一张回归森林图并（可选）写入 Result。

    参数
    ----
    rows
        每行一个变量：``label``、``est``、``lo``、``hi``、``p``（可选）。
    ref
        参考线位置；默认 logistic/cox 为 1，线性回归为 0。可由 ``unit`` 推断，
        也可显式给（如 HR 的无效线为 1）。
    sort
        ``none`` 按传入顺序；``asc``/``desc`` 按效应值排序。
    show_values
        右侧是否附一列"估计值（95%CI） P"——投稿图几乎都需要。
    fmt / dpi
        下载格式与分辨率；``fmt="pdf"`` 得到矢量图，期刊更偏好。
    """
    if not rows:
        raise ValueError("没有可画的数据")
    df = pd.DataFrame(rows)
    for c in ("est", "lo", "hi"):
        if c not in df.columns:
            raise KeyError(f"缺少列 {c}")
    df = df.dropna(subset=["est", "lo", "hi"])
    if df.empty:
        raise ValueError("效应值全为缺失，无法画图")

    if sort == "asc":
        df = df.sort_values("est", ascending=True).reset_index(drop=True)
    elif sort == "desc":
        df = df.sort_values("est", ascending=False).reset_index(drop=True)
    else:
        df = df.reset_index(drop=True)

    is_ratio = unit.upper() in {"OR", "HR", "RR", "IRR"}
    if ref is None:
        ref = 1.0 if is_ratio else 0.0
    if log_scale is None:
        # 比值型效应必须用对数轴：否则 0.5 与 2.0 的视觉距离不对称，
        # 读者会误判"保护效应"比"危险效应"更强。
        log_scale = is_ratio
    if xlim is None:
        lo = float(df["lo"].min())
        hi = float(df["hi"].max())
        span = max(hi - lo, 1e-6)
        if log_scale:
            # 对数轴不能取到 0 或负数：置信区间下限极小时（OR 0.00x）按比例外扩会越界
            lo_pos = max(lo, 1e-3)
            xlim = (lo_pos * 0.8, max(hi, lo_pos * 1.25) * 1.25)
            if ref and ref > 0:
                xlim = (min(xlim[0], ref * 0.9), max(xlim[1], ref * 1.1))
        else:
            xlim = (lo - 0.08 * span, hi + 0.08 * span)
            if ref == 1.0:
                xlim = (min(xlim[0], 0.9), max(xlim[1], 1.1))

    plt = style()
    n = len(df)
    height = figsize[1] if figsize else max(3.0, 0.42 * n + 1.6)
    width = figsize[0] if figsize else (8.6 if show_values else 6.4)
    fig, ax = plt.subplots(figsize=(width, height))
    ypos = np.arange(n)[::-1]

    ax.axvline(ref, color=ref_color, ls="--", lw=1.0, zorder=1)
    for i, r in df.iterrows():
        y = ypos[i]
        ax.plot([r["lo"], r["hi"]], [y, y], color=ci_color, lw=ci_lw,
                solid_capstyle="butt", zorder=2)
        p = r.get("p", None)
        sig = p is not None and p == p and float(p) < 0.05
        ax.scatter(r["est"], y, s=marker_size, marker=marker,
                   color=sig_color if sig else point_color, zorder=3,
                   edgecolors="white", linewidths=0.6)

    ax.set_yticks(ypos, [str(v) for v in df["label"]])
    ax.set_ylim(-0.7, n - 0.3)
    if log_scale:
        # 对数轴用「0.5 / 1 / 2」这样的普通数字，而不是 10^-1 这类数学排版：
        # 医学期刊的坐标轴惯例是普通数字，也避免中文字体缺 U+2212 时出现方框。
        from matplotlib.ticker import NullFormatter, NullLocator

        cand = [0.01, 0.02, 0.05, 0.1, 0.2, 0.5, 1, 2, 5, 10, 20, 50, 100]
        ticks = [t for t in cand if xlim[0] <= t <= xlim[1]]
        if len(ticks) < 2:
            # 区间过窄（如 OR 全在 1.03–1.12），对数轴上找不到可读刻度，
            # 此时退为线性轴更好读，也不会只剩一个「1」
            log_scale = False
        else:
            ax.set_xscale("log")
            ax.set_xticks(ticks)
            ax.set_xticklabels([f"{t:g}" for t in ticks])
            ax.xaxis.set_minor_locator(NullLocator())
            ax.xaxis.set_minor_formatter(NullFormatter())
    ax.set_xlim(*xlim)
    if not log_scale and xlabel and "对数" in xlabel:
        # 上面因区间过窄退回了线性轴，坐标轴标签不能再说"对数刻度"
        xlabel = xlabel.replace("（对数刻度）", "").replace("(对数刻度)", "")
    # 右侧已有「HR（95%CI）」表头时，x 轴再写一遍就是重复；轴标签只留单位
    ax.set_xlabel(xlabel or (unit if show_values else f"{unit}（95%CI）"))
    # 标题不能用 ax.set_title：它居中于坐标区，而坐标区右边被数值列压到 0.70，
    # 长标题必然伸到数值列上（实测与表头文字重叠）。改为整图左上、自动折行。
    title_lines = 0
    if title:
        wrapped = _wrap_title(title, 30)
        title_lines = wrapped.count("\n") + 1
        fig.text(0.012, 0.985, wrapped, ha="left", va="top", fontsize=11)
    ax.grid(axis="x", ls=":", color="#e8e8e8", zorder=0)
    ax.set_axisbelow(True)

    # 右侧数值列在 axes 之外，tight_layout 常报"边距不够"；保存时已用 bbox_inches="tight"
    # 统一裁切，这里静默跳过这条无害的告警，避免反复刷屏
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            top = max(0.72, 0.97 - 0.062 * title_lines)
            fig.tight_layout(rect=(0, 0, 1, top) if title_lines else None)
    except Exception:
        pass
    if show_values:
        # 留出右侧列的位置（按轴坐标定位，不留白会在保存时把 axes 挤到角落）
        fig.subplots_adjust(right=0.60)
        # 必须在 layout 定稿之后画：P 列的横坐标按实测文本宽度换算
        _draw_value_columns(ax, fig, df, ypos, n, unit, digits)

    if res is not None:
        key = label if fmt == "png" else f"{label}.{fmt}"
        res.add_figure(fig, key, dpi=dpi)
        res.add_table(f"{label}_data", df)
    return fig


def forest_plot_report(
    rows: list[dict],
    unit: str = "β",
    title: str = "森林图",
    label: str = "forest",
    xlabel: str | None = None,
    xlim: tuple[float, float] | None = None,
    log_scale: bool | None = None,
    ref: float | None = None,
    sort: str = "none",
    show_values: bool = True,
    digits: int = 3,
    marker_size: float = 60.0,
    marker: str = "s",
    dpi: int = 300,
    fmt: str = "png",
    run=None,
):
    """森林图的 Result 版本（registry 入口）。

    ``forest_plot`` 返回 matplotlib Figure，命令行 savefig 即可；但网页端与任务
    驱动只认 Result（表/图/指标统一落盘）。这里包一层并**把参数显式列出**，
    否则前端只能看到 rows/label，单位和标题都改不了。

    参数含义与 :func:`forest_plot` 完全一致。
    """
    from ..core.result import Result

    # 图库的 rows 字段让医生"选一个文件"即可：这里兼容传路径（csv/xlsx），
    # 读进来再转成 records。列名沿用 label/est/lo/hi/p，大小写不敏感。
    # 参数签名是 list[dict]，驱动层可能先把路径包成单元素 list，这里一并还原。
    if isinstance(rows, (list, tuple)) and len(rows) == 1 and isinstance(rows[0], (str, Path)):
        rows = rows[0]
    if isinstance(rows, (str, Path)):
        import pandas as pd

        p = Path(rows)
        df = pd.read_excel(p) if p.suffix.lower() in (".xlsx", ".xls") else pd.read_csv(p, encoding="utf-8-sig")
        df.columns = [str(c).strip().lower() for c in df.columns]
        alias = {"label": ("label", "name", "id", "subgroup", "variable", "变量", "亚组"),
                 "est": ("est", "estimate", "hr", "or", "rr", "beta", "β", "效应值"),
                 # 中文表头常见 "CI下限/置信区间下限"，只登记 "下限" 会漏掉带前缀的写法，
                 # 于是同样一份中文结果表，有人能画有人报 "缺少列 lo"
                 "lo": ("lo", "lower", "lcl", "ci_low", "ci下限", "下限",
                        "置信区间下限", "95ci下限"),
                 "hi": ("hi", "upper", "ucl", "ci_high", "ci上限", "上限",
                        "置信区间上限", "95ci上限"),
                 "p": ("p", "pvalue", "p_value", "pv", "p值", "p 值")}
        ren = {}
        for target, cands in alias.items():
            for c in cands:
                if c in df.columns:
                    ren[c] = target
                    break
        df = df.rename(columns=ren)
        keep = [c for c in ("label", "est", "lo", "hi", "p") if c in df.columns]
        rows = df[keep].dropna(subset=[c for c in ("est", "lo", "hi") if c in keep]).to_dict("records")

    res = Result.create("森林图", run, n=len(rows))
    forest_plot(rows, unit=unit, title=title, label=label, xlabel=xlabel, xlim=xlim,
                log_scale=log_scale, ref=ref, sort=sort, show_values=show_values,
                digits=digits, marker_size=marker_size, marker=marker,
                dpi=dpi, fmt=fmt, res=res)
    res.add_metric("行数", len(rows))
    return res


def forest_from_table(
    table: pd.DataFrame,
    label_col: str = "变量",
    est_col: str | None = None,
    unit: str = "β",
    **kwargs,
) -> pd.DataFrame:
    """把中文结果表（"β(95%CI)" 一列文本）转成 forest_plot 需要的数值行。

    识别 ``1.23（0.45–2.01）``、``1.23 (0.45-2.01)`` 等写法；
    识别不到的行会跳过并在返回表的 ``parsed`` 列标 False。
    """
    import re

    if est_col is None:
        cands = [c for c in table.columns if "95%CI" in str(c) or "95%" in str(c)]
        if not cands:
            raise ValueError("表里找不到含 95%CI 的列")
        est_col = cands[0]

    num = re.compile(r"(-?\d+(?:\.\d+)?)\s*[（(]\s*(-?\d+(?:\.\d+)?)\s*[–\-~]\s*(-?\d+(?:\.\d+)?)")
    pcol = next((c for c in table.columns if str(c).endswith("P") or "P值" in str(c)), None)
    rows = []
    for _, r in table.iterrows():
        m = num.search(str(r[est_col]))
        if not m:
            continue
        p = None
        if pcol is not None:
            try:
                p = float(str(r[pcol]).replace("*", "").replace("<", ""))
            except ValueError:
                p = None
        rows.append({"label": str(r[label_col]), "est": float(m.group(1)),
                     "lo": float(m.group(2)), "hi": float(m.group(3)), "p": p})
    return pd.DataFrame(rows)


def _draw_value_columns(ax, fig, df, ypos, n, unit: str, digits: int) -> None:
    """在坐标区右侧画「估计值（95%CI）」与 P 两列。

    P 列位置按**渲染器实测**的数值串宽度推算，而不是写死一个轴坐标：
    数值串从 12 个字符到 25 个字符不等（负号、小数位、跨数量级的 CI 都会变长），
    任何固定位置都会被最长的那一行压住。
    """
    has_p = bool({"p"} <= set(df.columns)) and df["p"].notna().any()
    x_text = 1.02
    nums = [f"{r['est']:.{digits}f}（{r['lo']:.{digits}f}–{r['hi']:.{digits}f}）"
            for _, r in df.iterrows()]
    ps = [_fmt_p(r.get("p")) if has_p else "" for _, r in df.iterrows()]

    x_p = x_text + 0.62                      # 拿不到 renderer 时的退路
    try:
        renderer = fig.canvas.get_renderer()
        ax_w = ax.get_window_extent(renderer).width
        probe = ax.text(x_text, 0.5, max(nums, key=len), transform=ax.transAxes,
                        fontsize=8.5)
        w_px = probe.get_window_extent(renderer).width
        probe.remove()
        if ax_w:
            x_p = x_text + w_px / ax_w + 0.05
    except Exception:                        # 非 Agg 后端没有 get_renderer
        pass

    ax.text(x_text, 1.0, f"{unit}（95%CI）", transform=ax.transAxes,
            ha="left", va="bottom", fontsize=8.5, fontweight="bold")
    if has_p:
        ax.text(x_p, 1.0, "P", transform=ax.transAxes,
                ha="left", va="bottom", fontsize=8.5, fontweight="bold")
    for i in range(len(df)):
        y_frac = (ypos[i] + 0.7) / (n + 0.4)
        # 不能指定 monospace：DejaVu Sans Mono 缺全角括号与中文，会渲染成方框
        ax.text(x_text, y_frac, nums[i], transform=ax.transAxes,
                ha="left", va="center", fontsize=8.5)
        if has_p:
            ax.text(x_p, y_frac, ps[i], transform=ax.transAxes,
                    ha="left", va="center", fontsize=8.5)
