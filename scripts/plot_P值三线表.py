# -*- coding: utf-8 -*-
"""
P 值三线表（平台科研作图卡片复现）
----------------------------------
平台卡片：统计学分析 / P值三线表
输入：data/group_compare/P值三线表.xlsx（主表 205×7）
      data/group_compare/P值三线表 (1).xlsx（副表：label / unit / 0 / 1 / 2）

平台统计规则（经截图逐值反推并验证）
  * 分组变量 header：0=Absent(N=115)，1=Present(N=90)
  * 分类变量（status 3 类、sex 2 类）-> 列联表 χ² 检验
      2×2 表自动带 Yates 连续性校正：sex χ²=5.11, p=0.0238
  * 连续变量（age、thickness）-> Mann-Whitney U（记为 W）
      当前平台版本即使 Shapiro 提示正态（age 合并 p=0.219）仍走 W，
      与截图 W=4404 / 0.0673 一致；统计量用 Python round(U)
  * 连续变量展示两行：Mean (SD) 与 Median [Min, Max]，均按 3 位有效数字格式
  * P<0.001 写作 "<0.001"，否则 4 位小数

输出：PNG(300dpi, RGB) / PDF / SVG / TIFF，另附可编辑 XLSX
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

from scipy import stats

warnings_off = True

ROOT = Path(__file__).resolve().parents[1]
HEADER_COL = "header"

HEAD_BG = "#FFF9DB"     # 表头淡黄
BODY_BG = "#F9DFE0"     # 表体淡粉
LINE_C = "#3A3A3A"
FONT = "Arial"

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": [FONT, "Helvetica", "DejaVu Sans"],
    "svg.fonttype": "none",
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
})


# ---------------------------------------------------------------- 读表
def load():
    main = pd.read_excel(ROOT / "data" / "group_compare" / "P值三线表.xlsx")
    meta_raw = pd.read_excel(ROOT / "data" / "group_compare" / "P值三线表 (1).xlsx", header=None)
    labels = [str(x) for x in meta_raw.iloc[0].tolist()]
    meta = meta_raw.iloc[1:].copy()
    meta.columns = labels
    meta = meta.reset_index(drop=True)
    return main, meta


def sig3(x: float) -> str:
    """3 位有效数字，补足尾部 0：4 -> 4.00, 83 -> 83.0, 0.1 -> 0.100。"""
    if pd.isna(x):
        return ""
    v = float(x)
    if v == 0:
        return "0.00"
    s = f"{v:.3g}"
    if "e" in s.lower():
        return s
    t = s.lstrip("-")
    if "." in t:
        whole, dec = t.split(".")
        n_sig = len((whole.lstrip("0") + dec).lstrip("0")) or 1
        if n_sig < 3:
            s = s + "0" * (3 - n_sig)
    else:
        n_sig = len(t.lstrip("0")) or 1
        if n_sig < 3:
            s = s + "." + "0" * (3 - n_sig)
    return s


def fmt_p(p: float) -> str:
    return "<0.001" if p < 0.001 else f"{p:.4f}"


def build_rows(main, meta):
    groups = sorted(main[HEADER_COL].unique())   # 按副表 header 的 0/1 顺序：Absent, Present
    n_by = {g: int((main[HEADER_COL] == g).sum()) for g in groups}
    variables = [str(r["label"]) for _, r in meta.iterrows() if str(r["label"]) != HEADER_COL]

    # 分组标签取自副表 header 行：0 -> Absent, 1 -> Present
    hrow = meta[meta["label"] == HEADER_COL].iloc[0]
    header_names = {str(code): str(hrow[code]) for code in labels_codes(meta)
                    if pd.notna(hrow[code])}

    rows = []          # (indent_label, c1, c2, stat, p, is_group)
    for var in variables:
        row = meta[meta["label"] == var].iloc[0]
        unit = "" if pd.isna(row["unit"]) else str(row["unit"]).strip()
        disp = f"{var} ({unit})" if unit else var
        name_map = {str(v): row[v] for v in labels_codes(meta) if pd.notna(row[v])}

        rows.append((disp, "", "", "", "", True))

        is_cat = bool(name_map) and all(
            str(main[var].dropna().unique()[i]) in name_map
            for i in range(len(main[var].dropna().unique()))
        )

        if is_cat:
            codes = [c for c in name_map if c in [str(x) for x in main[var].unique()]]
            for code in codes:
                lab = str(name_map[code])
                vals = []
                for g in groups:
                    n = int(((main[HEADER_COL] == g) & (main[var].astype(str) == code)).sum())
                    pct = 100.0 * n / n_by[g]
                    vals.append(f"{n} ({pct:.1f}%)")
                rows.append((f"    {lab}", vals[0], vals[1], "", "", False))
            tab = pd.crosstab(main[var], main[HEADER_COL])
            chi2, p, _, _ = stats.chi2_contingency(tab)
            stat = f"χ²={chi2:.3g}"
            # 统计量标注在该变量的首个数据行
            first = next(i for i in range(len(rows) - 1, -1, -1) if rows[i][5] is False) \
                if False else len(rows) - len(codes)
            r = list(rows[first])
            r[3], r[4] = stat, fmt_p(p)
            rows[first] = tuple(r)
        else:
            a = main.loc[main[HEADER_COL] == groups[0], var].to_numpy(float)
            b = main.loc[main[HEADER_COL] == groups[1], var].to_numpy(float)
            a, b = a[~np.isnan(a)], b[~np.isnan(b)]
            u, p = stats.mannwhitneyu(a, b, alternative="two-sided")

            fmt_stat = lambda v: f"{v.mean():.3g} ({v.std(ddof=1):.3g})"
            fmt_range = lambda v: f"{sig3(np.median(v))} [{sig3(v.min())}, {sig3(v.max())}]"
            rows.append(("    Mean (SD)", fmt_stat(a), fmt_stat(b),
                         f"W={round(u)}", fmt_p(p), False))
            rows.append(("    Median [Min, Max]", fmt_range(a), fmt_range(b), "", "", False))

    return rows, groups, n_by, header_names


def labels_codes(meta):
    """副表中除 label/unit 外的标签数字列。"""
    return [c for c in meta.columns if c not in ("label", "unit")]


# ---------------------------------------------------------------- 绘图
def render(rows, groups, n_by, header_names, out: Path):
    nrow = len(rows) + 1                 # 含表头
    fig, ax = plt.subplots(figsize=(8.6, 4.6), dpi=300)
    fig.patch.set_facecolor("white")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")

    h = 0.90 / nrow
    y_top = 0.95
    x_edges = [0.018, 0.340, 0.560, 0.780, 0.895, 0.982]

    # 背景
    ax.add_patch(Rectangle((x_edges[0], y_top - h), x_edges[-1] - x_edges[0], h,
                           facecolor=HEAD_BG, edgecolor="none", zorder=0))
    ax.add_patch(Rectangle((x_edges[0], y_top - h * nrow), x_edges[-1] - x_edges[0],
                           h * (nrow - 1), facecolor=BODY_BG, edgecolor="none", zorder=0))

    # 三条主线
    ax.plot([x_edges[0], x_edges[-1]], [y_top, y_top], color=LINE_C, lw=1.05, zorder=3)
    ax.plot([x_edges[0], x_edges[-1]], [y_top - h, y_top - h], color=LINE_C, lw=0.75, zorder=3)
    ax.plot([x_edges[0], x_edges[-1]], [y_top - h * nrow, y_top - h * nrow],
            color=LINE_C, lw=1.05, zorder=3)

    # 表头
    hc = ["Variables"] + [f"{header_names[str(g)]}\n(N={n_by[g]})" for g in groups] \
          + ["Statistic", "P-value"]
    xs = [x_edges[0] + 0.018, x_edges[1] + 0.014, x_edges[2] + 0.014,
          x_edges[3] + 0.014, x_edges[4] + 0.014]
    y_head = y_top - h / 2
    for x, txt in zip(xs, hc):
        ax.text(x, y_head, txt, ha="left", va="center", fontsize=8.6,
                color=LINE_C, fontweight="bold", linespacing=1.15, zorder=4)

    # 表体
    for i, (lab, c1, c2, st, pv, is_group) in enumerate(rows):
        y = y_top - h * (i + 1.5)
        vals = [lab, c1, c2, st, pv]
        for j, (x, v) in enumerate(zip(xs, vals)):
            if not v:
                continue
            style = dict(ha="left", va="center", fontsize=8.4, color=LINE_C, zorder=4)
            if j == 0 and is_group:
                style.update(fontstyle="italic", fontweight="bold", fontsize=8.6)
            ax.text(x, y, v, **style)

    fig.subplots_adjust(left=0.01, right=0.99, top=0.99, bottom=0.01)
    stem = "P值三线表"
    fig.savefig(out / f"{stem}.png", dpi=300, facecolor="white")
    fig.savefig(out / f"{stem}.pdf", facecolor="white")
    fig.savefig(out / f"{stem}.svg", facecolor="white")
    fig.savefig(out / f"{stem}.tif", dpi=300, facecolor="white",
                pil_kwargs={"compression": "tiff_lzw"})
    plt.close(fig)


# ---------------------------------------------------------------- XLSX
def write_xlsx(rows, groups, n_by, header_names, path):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

    wb = Workbook()
    ws = wb.active
    ws.title = "P值三线表"
    header = ["Variables"] + [f"{header_names[str(g)]}\n(N={n_by[g]})" for g in groups] + ["Statistic", "P-value"]
    ws.append(header)
    for r in rows:
        ws.append(list(r[:5]))

    thin = Side(style="thin", color="333333")
    thick = Side(style="thick", color="333333")
    for i in range(1, ws.max_row + 1):
        for j in range(1, 6):
            c = ws.cell(i, j)
            c.font = Font(name="Arial", size=9, bold=(i == 1 or (j == 1 and str(c.value or "").strip()
                        and not str(c.value).startswith("    "))))
            c.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
            c.fill = PatternFill("solid", fgColor="FFF9DB" if i == 1 else "F9DFE0")
    for j in range(1, 6):
        ws.cell(1, j).border = Border(top=thick, bottom=thin)
    for j in range(1, 6):
        ws.cell(ws.max_row, j).border = Border(bottom=thick)
    for col, w in zip("ABCDE", [30, 24, 24, 14, 12]):
        ws.column_dimensions[col].width = w
    ws.row_dimensions[1].height = 30
    wb.save(path)


def strip_alpha(paths):
    from PIL import Image
    for p in paths:
        if p.suffix.lower() in (".png", ".tif", ".tiff"):
            with Image.open(p) as im:
                if im.mode != "RGB":
                    im.convert("RGB").save(p, dpi=im.info.get("dpi", (300, 300)))


def main():
    out = ROOT / "output" / "P值三线表"
    out.mkdir(parents=True, exist_ok=True)
    main_df, meta = load()
    rows, groups, n_by, header_names = build_rows(main_df, meta)
    render(rows, groups, n_by, header_names, out)
    write_xlsx(rows, groups, n_by, header_names, out / "P值三线表.xlsx")
    strip_alpha([out / "P值三线表.png", out / "P值三线表.tif"])

    from PIL import Image
    with Image.open(out / "P值三线表.png") as im:
        print(f"PNG {im.size[0]}x{im.size[1]} px  mode={im.mode}  dpi={im.info.get('dpi')}")
    print(f"n = {len(main_df)}  Absent={n_by[0]}  Present={n_by[1]}")
    print("分组检验:")
    for r in rows:
        if r[3]:
            print(f"  {r[0].strip():12s} {r[3]:9s} {r[4]}")
    for p in sorted(out.iterdir()):
        print(f"  {p.name}  {p.stat().st_size / 1024:.1f} KB")


if __name__ == "__main__":
    main()
