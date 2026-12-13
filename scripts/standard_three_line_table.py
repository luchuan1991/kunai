# -*- coding: utf-8 -*-
"""标准三线表（Standard three-line table）

复现平台卡片：主表首列必须为 header（分组标签数字），副表给出 label/unit/标签映射。
标签列输出 "n (百分比%)"，连续列输出 Mean (SD) 与 Median [Min, Max]，
数值按 3 位有效数字排版（保留末尾 0，如 4.00、0.160）。

输出：
    output/标准三线表/标准三线表.{png,pdf,svg,tif}
    output/标准三线表/标准三线表.xlsx
    output/标准三线表/标准三线表.csv
"""

from __future__ import annotations

import math
import os
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

import numpy as np
import pandas as pd

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

MAIN_FILE = Path(__file__).resolve().parents[1] / "data/group_compare/标准三线表.xlsx"
MAP_FILE = Path(__file__).resolve().parents[1] / "data/group_compare/标准三线表 (1).xlsx"
OUT_DIR = Path(r"D:/kunai/output/标准三线表")

TITLE = ""            # 表题，留空则不出
FOOTNOTE = ""         # 表注
SKIP_MISSING = False  # TRUE 时不显示 Missing 行
SHOW_TOTAL = False    # TRUE 时加 Total 列

BG = "#EEF0FB"
HEAD_BG = "#DCDCF5"
FS = 9

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Arial", "DejaVu Sans"],
    "axes.unicode_minus": False,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
})


def sig3(v: float) -> str:
    """3 位有效数字，保留末尾 0：4.0→'4.00'，0.16→'0.160'，65.3→'65.3'。"""
    if not np.isfinite(v):
        return "NA"
    if v == 0:
        return "0.00"
    dec = max(0, 2 - int(math.floor(math.log10(abs(v)))))
    # R/summary 用四舍五入（1.355→1.36），Python f-string 是银行家舍入（→1.35）
    q = Decimal(1).scaleb(-dec)
    return str(Decimal(str(v)).quantize(q, rounding=ROUND_HALF_UP))


def load() -> tuple[pd.DataFrame, pd.DataFrame]:
    main = pd.read_excel(MAIN_FILE)
    info = pd.read_excel(MAP_FILE)
    main.columns = [str(c).strip() for c in main.columns]
    info.columns = [str(c).strip() for c in info.columns]
    if main.columns[0] != "header":
        raise SystemExit("主表第一列必须是 header")
    if info.columns[0] != "label" or info.columns[1] != "unit":
        raise SystemExit("副表前两列必须是 label / unit")
    return main, info


def build_rows(main: pd.DataFrame, info: pd.DataFrame):
    groups = [c for c in info.columns[2:] if c != "unit"]
    labels = info.iloc[:, 0].astype(str).str.strip().tolist()
    units = info.iloc[:, 1].tolist()
    mapping = {}
    for _, r in info.iterrows():
        key = str(r.iloc[0]).strip()
        mapping[key] = {g: (None if pd.isna(r[g]) else str(r[g]).strip()) for g in groups}

    cols = list(main.columns[1:])
    # 行的排列顺序按副表 label 列，不按主表列顺序（卡片规则）
    ordered = [c for c in labels if c in cols and c != "header"]
    N = {g: int((main["header"].astype(str).str.strip() == g).sum()) for g in groups}
    headers = [f"{mapping.get('header', {}).get(g, g)}\n(N={N[g]})" for g in groups]

    rows: list[tuple[str, list[str], bool]] = []   # (label, values, is_var_header)
    for col in ordered:
        unit = units[labels.index(col)]
        title = col + (f" ({unit})" if isinstance(unit, str) and unit.strip() else "")
        rows.append((title, ["", "", ""], True))
        m = mapping.get(col, {})
        categorical = any(m.get(g) not in (None, "") for g in groups)
        if categorical:
            for code in groups:
                lab = m.get(code)
                if not lab:
                    continue
                vals = []
                for g in groups:
                    sub = main[main["header"].astype(str).str.strip() == g]
                    v = pd.to_numeric(sub[col], errors="coerce")
                    n = int((v == pd.to_numeric(code, errors="coerce")).sum())
                    vals.append(f"{n} ({100.0 * n / N[g]:.1f}%)" if N[g] else "NA")
                rows.append((lab, vals, False))
            if not SKIP_MISSING:
                miss = []
                for g in groups:
                    sub = main[main["header"].astype(str).str.strip() == g]
                    n = int(pd.to_numeric(sub[col], errors="coerce").isna().sum())
                    miss.append(f"{n} ({100.0 * n / N[g]:.1f}%)" if N[g] else "NA")
                if any(x != "0 (0.0%)" for x in miss):
                    rows.append(("Missing", miss, False))
        else:
            means, sds, meds, mins, maxs = [], [], [], [], []
            for g in groups:
                sub = main[main["header"].astype(str).str.strip() == g]
                v = pd.to_numeric(sub[col], errors="coerce").dropna().to_numpy(float)
                means.append(sig3(v.mean()) if len(v) else "NA")
                sds.append(sig3(v.std(ddof=1)) if len(v) > 1 else "NA")
                meds.append(sig3(np.median(v)) if len(v) else "NA")
                mins.append(sig3(v.min()) if len(v) else "NA")
                maxs.append(sig3(v.max()) if len(v) else "NA")
            rows.append(("Mean (SD)", [f"{a} ({b})" for a, b in zip(means, sds)], False))
            rows.append(("Median [Min, Max]",
                         [f"{a} [{b}, {c}]" for a, b, c in zip(meds, mins, maxs)], False))
    if SHOW_TOTAL:
        totals = [f"Total (N={len(main)})"] * len(rows)
        rows = [(lab, vals + [totals[i]], isv) for i, (lab, vals, isv) in enumerate(rows)]
        headers = headers + [f"Total\n(N={len(main)})"]
    return headers, rows, groups


def draw(headers, rows, groups) -> None:
    nrow = len(rows) + 1
    fig_h = max(3.6, 0.34 * nrow + 1.2)
    fig, ax = plt.subplots(figsize=(10.2, fig_h), facecolor="white")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")

    x0, x1 = 0.02, 0.98
    label_x = x0 + 0.01
    col_w = (x1 - x0) * 0.74 / len(headers)
    col_x = [x0 + (x1 - x0) * 0.26 + (i + 0.5) * col_w for i in range(len(headers))]
    y_top, y_bot = 0.96, 0.06
    row_h = (y_top - y_bot) / nrow
    y_line = y_top - row_h                     # 栏目线（细）

    # 背景
    ax.add_patch(plt.Rectangle((x0, y_bot), x1 - x0, y_top - y_bot,
                               facecolor=BG, edgecolor="none", zorder=0))
    ax.add_patch(plt.Rectangle((x0, y_line), x1 - x0, y_top - y_line,
                               facecolor=HEAD_BG, edgecolor="none", zorder=0))

    # 三线：顶线粗、栏目线细、底线粗
    ax.plot([x0, x1], [y_top, y_top], color="black", lw=1.4, zorder=3)
    ax.plot([x0, x1], [y_line, y_line], color="black", lw=0.7, zorder=3)
    ax.plot([x0, x1], [y_bot, y_bot], color="black", lw=1.4, zorder=3)

    # 表头
    for x, h in zip(col_x, headers):
        ax.text(x, y_top - row_h / 2, h, ha="center", va="center",
                fontsize=FS, fontweight="bold", linespacing=1.1)

    # 表身
    for i, (lab, vals, is_var) in enumerate(rows):
        y = y_top - (i + 1.5) * row_h
        ax.text(label_x, y, lab, ha="left", va="center",
                fontsize=FS, fontweight="bold" if is_var else "normal")
        for x, v in zip(col_x, vals):
            if v:
                ax.text(x, y, v, ha="center", va="center", fontsize=FS)

    if TITLE:
        ax.text(0.5, 0.99, TITLE, ha="center", va="bottom",
                fontsize=FS + 3, fontweight="bold")
    if FOOTNOTE:
        ax.text(x0, 0.015, FOOTNOTE, ha="left", va="bottom", fontsize=FS - 1)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    stem = "标准三线表"
    png = OUT_DIR / f"{stem}.png"
    fig.savefig(png, dpi=300, facecolor="white")
    fig.savefig(OUT_DIR / f"{stem}.pdf", facecolor="white")
    fig.savefig(OUT_DIR / f"{stem}.svg", facecolor="white")
    plt.close(fig)
    from PIL import Image
    with Image.open(png) as im:
        rgb = im.convert("RGB")
        rgb.save(png, dpi=(300, 300))
        rgb.save(OUT_DIR / f"{stem}.tif", dpi=(300, 300), compression="tiff_lzw")


def main() -> None:
    main_df, info = load()
    headers, rows, groups = build_rows(main_df, info)
    print("表头:", headers)
    for lab, vals, isv in rows:
        print(("  " if not isv else "") + lab + " | " + " | ".join(vals))
    draw(headers, rows, groups)

    table = pd.DataFrame([r[1] for r in rows],
                         index=[r[0] for r in rows], columns=headers)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    table.to_csv(OUT_DIR / "标准三线表.csv", encoding="utf-8-sig")
    with pd.ExcelWriter(OUT_DIR / "标准三线表.xlsx", engine="openpyxl") as w:
        table.to_excel(w, sheet_name="三线表")
    print(f"\n[ok] 输出目录: {OUT_DIR}")
    for f in sorted(OUT_DIR.iterdir()):
        print(f"  {f.name}  {os.path.getsize(f) / 1024:.0f} KB")


if __name__ == "__main__":
    main()
