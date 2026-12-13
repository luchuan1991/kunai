# -*- coding: utf-8 -*-
"""趋势预测（小多图：历史序列 + 线性趋势外推与预测区间）

复现平台卡片「趋势预测」：
  每个小图 = 一个地区（GBD region），x = 年份 1990–2021（观测）+ 2022–2040（预测）
  实线 + 浅色带 = 观测值与 GBD 95% 不确定区间 [lower, upper]
  虚线 + 深色带 = 线性趋势外推的均值与 95% 预测区间

统计口径
  观测段  直接用表中的 val / lower / upper（不再二次平滑）
  预测段  OLS：val ~ year（1990–2021），外推到 2040；
          95% 预测区间 = ŷ ± t(0.975, n−2)·s·√(1 + 1/n + (x−x̄)²/Sxx)
  结果表给斜率（每 10 年）、R²、斜率 P、2021 拟合值、2040 预测值及区间

数据处理
  表中含 21 个 GBD 地区 + 5 个超级区域（含逗号的两项以及 High-income /
  Latin America and Caribbean / Sub-Saharan Africa），卡片只画 21 个地区，故剔除超级区域；
  North Africa and Middle East、South Asia 存在完全重复行，按（地区, 年份）去重。

输出：output/趋势预测/
  趋势预测.{png,pdf,svg,tif}
  趋势预测结果.xlsx（趋势拟合 / 2040 预测）
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

DATA_FILE = Path(__file__).resolve().parents[1] / "data/regression/趋势预测.xlsx"
OUT_DIR = Path(r"D:/kunai/output/趋势预测")

MEASURE = "Deaths"      # Deaths / Incidence
SEX = "Female"          # Female / Male / Both
YEAR_END = 2040
FS = 6.5

SUPER_REGIONS = {
    "Central Europe, Eastern Europe, and Central Asia",
    "Southeast Asia, East Asia, and Oceania",
    "High-income",
    "Latin America and Caribbean",
    "Sub-Saharan Africa",
}

plt.rcParams.update({
    "font.family": ["Arial", "Microsoft YaHei"],
    "axes.unicode_minus": False,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
    "svg.fonttype": "none",
})

LINE = "#2B5D9E"
BAND_OBS = "#BBD3EA"
BAND_FC = "#DCE8F5"


def ols_forecast(x: np.ndarray, y: np.ndarray, x_new: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """OLS 线性拟合 + 95% 预测区间。"""
    n = len(x)
    slope, intercept, r, p, se = stats.linregress(x, y)
    yhat = intercept + slope * x_new
    resid = y - (intercept + slope * x)
    s = np.sqrt((resid ** 2).sum() / (n - 2))
    sxx = ((x - x.mean()) ** 2).sum()
    tcrit = stats.t.ppf(0.975, n - 2)
    half = tcrit * s * np.sqrt(1 + 1 / n + (x_new - x.mean()) ** 2 / sxx)
    return yhat, half


def main() -> None:
    df = pd.read_excel(DATA_FILE)
    df = df[(df["measure_name"] == MEASURE) & (df["sex_name"] == SEX)].copy()
    df = df[~df["location_name"].isin(SUPER_REGIONS)]
    before = len(df)
    df = df.drop_duplicates(subset=["location_name", "year"]).sort_values(
        ["location_name", "year"])
    regions = sorted(df["location_name"].unique())
    print(f"{MEASURE} / {SEX}：{len(regions)} 个地区，去重 {before - len(df)} 行，"
          f"年份 {int(df.year.min())}–{int(df.year.max())}")

    rec, series = [], {}
    x_new = np.arange(int(df["year"].min()), YEAR_END + 1)
    for rg in regions:
        s = df[df["location_name"] == rg]
        x, y = s["year"].to_numpy(float), s["val"].to_numpy(float)
        yhat, half = ols_forecast(x, y, x_new.astype(float))
        slope, intercept, r, p, se = stats.linregress(x, y)
        series[rg] = {"x": x, "y": y, "lo": s["lower"].to_numpy(float),
                      "hi": s["upper"].to_numpy(float), "x_new": x_new,
                      "yhat": yhat, "half": half}
        k40 = int(np.where(x_new == YEAR_END)[0][0])
        rec.append({"地区": rg, "n_years": len(x),
                    "斜率(每10年)": round(slope * 10, 4),
                    "R2": round(r ** 2, 4), "P_slope": round(float(p), 6),
                    "2021观测": round(float(y[-1]), 4),
                    "2040预测": round(float(yhat[k40]), 4),
                    "2040_lo": round(float(yhat[k40] - half[k40]), 4),
                    "2040_hi": round(float(yhat[k40] + half[k40]), 4)})
    trend = pd.DataFrame(rec)
    print(trend.sort_values("P_slope").head(8).to_string(index=False))

    # ---------------- 绘图：3 行 × 7 列
    ncol, nrow = 7, int(np.ceil(len(regions) / 7))
    all_hi = max(max(v["y"].max(), (v["yhat"] + v["half"]).max()) for v in series.values())
    ylim_top = np.ceil(all_hi / 5.0) * 5

    fig, axes = plt.subplots(nrow, ncol, figsize=(12.8, 6.9), facecolor="white",
                             sharex=True, sharey=True)
    for ax, rg in zip(axes.ravel(), regions):
        d = series[rg]
        i0 = int(np.where(d["x_new"] >= d["x"][-1])[0][0])       # 预测段起点
        xf, yf, hf = d["x_new"][i0:], d["yhat"][i0:], d["half"][i0:]
        ax.fill_between(d["x"], d["lo"], d["hi"], color=BAND_OBS, lw=0, zorder=1)
        ax.fill_between(xf, yf - hf, yf + hf, color=BAND_FC, lw=0, zorder=1)
        ax.plot(d["x_new"], d["yhat"], color=LINE, lw=0.8, alpha=0.55,
                ls=(0, (2.4, 1.8)), zorder=3)      # 全程趋势线，避免 2021 处断点
        ax.plot(d["x"], d["y"], color=LINE, lw=1.1, zorder=4)
        ax.axvline(d["x"][-1], color="#9A9A9A", lw=0.5, ls=(0, (1, 2)), zorder=2)

        ax.set_title(rg, fontsize=FS + 0.5, fontweight="bold", pad=3)
        ax.set_xlim(d["x"][0] - 2, YEAR_END + 2)
        ax.set_ylim(0, ylim_top)
        ax.set_xticks([1990, 2000, 2010, 2020, 2030, 2040])
        ax.set_xticklabels(["1990", "2000", "2010", "2020", "2030", "2040"],
                           fontsize=FS - 1.5, rotation=90)
        ax.set_yticks(np.arange(0, ylim_top + 1, 5))
        ax.tick_params(axis="y", labelsize=FS - 1.5, length=2, width=0.5, pad=1.5,
                       labelleft=True)
        ax.tick_params(axis="x", length=2, width=0.5, pad=1.5, labelbottom=True)
        ax.grid(True, color="#EFEFEF", lw=0.5, zorder=0)
        ax.set_axisbelow(True)
        for sp in ("top", "right"):
            ax.spines[sp].set_visible(False)
        for sp in ("left", "bottom"):
            ax.spines[sp].set_linewidth(0.6)
            ax.spines[sp].set_color("#4A4A4A")
    for k in range(len(regions), nrow * ncol):
        axes.ravel()[k].axis("off")

    fig.subplots_adjust(left=0.042, right=0.995, top=0.925, bottom=0.165,
                        wspace=0.22, hspace=0.62)
    fig.text(0.009, 0.55, f"{MEASURE} rate (per 100 000)", rotation=90,
             va="center", ha="left", fontsize=7, color="#1A1A1A")
    fig.text(0.012, 0.085,
             f"{MEASURE} rate (age-standardised, per 100 000), {SEX.lower()} \u2014 "
             "solid line and light band: observed 1990\u20132021 with 95% uncertainty interval.",
             fontsize=6.4, color="#404040", ha="left")
    fig.text(0.012, 0.042,
             f"Dashed line and pale band: OLS linear trend (val ~ year) extrapolated to "
             f"{YEAR_END} with 95% prediction interval; vertical dotted line marks 2021.",
             fontsize=6.4, color="#404040", ha="left")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    stem = OUT_DIR / "趋势预测"
    fig.savefig(stem.with_suffix(".png"), dpi=300, facecolor="white")
    fig.savefig(stem.with_suffix(".pdf"), facecolor="white")
    fig.savefig(stem.with_suffix(".svg"), facecolor="white")
    plt.close(fig)

    from PIL import Image
    with Image.open(stem.with_suffix(".png")) as im:
        rgb = im.convert("RGB")
        rgb.save(stem.with_suffix(".png"), dpi=(300, 300))
        rgb.save(stem.with_suffix(".tif"), dpi=(300, 300), compression="tiff_lzw")

    with pd.ExcelWriter(OUT_DIR / "趋势预测结果.xlsx", engine="openpyxl") as w:
        trend.to_excel(w, sheet_name="趋势与预测", index=False)
    print(f"[ok] 输出目录: {OUT_DIR}")


if __name__ == "__main__":
    main()
