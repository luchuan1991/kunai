# -*- coding: utf-8 -*-
"""环状差异柱状图（极坐标：13 层分类标签 + 内外双向柱 + 显著性星号）

复现平台卡片「环状差异柱状图」：
  第 1 列 = 最外层分类（指标）
  第 2 列 = 第二层分类（取样时间）—— 同时是灰色底纹扇区
  第 3 列 = 第三层分类（处理）—— 每根柱子
  第 4 列 = 数值

数值口径（关键，图注已写明）
  RAW      直接画原始值（卡片原样口径，正向外、负向内）
  RELATIVE 画相对参考组的变化率 %（默认）：(组均值 − 参考均值)/参考均值 × 100
           4 个指标量纲差 3 个数量级（0.7 vs 408），原始差值放同一径向轴会让
           气孔导度之类的小量纲彻底不可见，故默认用相对变化率
  DELTA    画绝对差值（组均值 − 参考均值）

检验
  指定参考组（默认 CK）→ 各组 vs 参考组两样本 t 检验（可切 wilcox）
  参考组留空 → 每个（指标×时间）做 ANOVA / Kruskal-Wallis，星号标在该扇区

误差棒：组均值标准误 SE = sd/√n；相对变化率下用 SE% = 100×√(sd_g²/n_g + sd_ref²/n_ref)/|ref|

输出：output/环状差异柱状图/
  环状差异柱状图.{png,pdf,svg,tif}
  环状柱状图结果.xlsx（分组统计 / 检验结果）
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Wedge

DATA_FILE = Path(__file__).resolve().parents[1] / "data/group_compare/环状差异柱状图.xlsx"
OUT_DIR = Path(r"D:/kunai/output/环状差异柱状图")

VALUE_MODE = "RELATIVE"      # RAW / DELTA / RELATIVE
REFERENCE = "CK"             # 参考样本组；留空字符串则改做多样本检验
MULTI_METHOD = "ANOVA"       # ANOVA / KRUSKAL（参考组为空时生效）
PAIR_METHOD = "t"            # t / wilcox（与参考组比较）
ERR = "sd"                   # sd 标准差 / se 标准误差

POS_COLOR, NEG_COLOR = "#4A4ACB", "#E23C32"     # 正向蓝（向外）/ 负向红（向内）
TREAT_COLORS = ["#4A4ACB", "#E08A2E", "#7B4FA8", "#2E8B57", "#C0392B", "#8C6D31"]
SHADE = ["#EDEDED", "#FFFFFF"]
FS = 8

plt.rcParams.update({
    "font.family": ["Arial", "Microsoft YaHei"],
    "axes.unicode_minus": False,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
    "svg.fonttype": "none",
})


def stars(p: float) -> str:
    if not np.isfinite(p):
        return ""
    if p < 0.001:
        return "***"
    if p < 0.01:
        return "**"
    if p < 0.05:
        return "*"
    return "ns"


def main() -> None:
    df = pd.read_excel(DATA_FILE)
    c1, c2, c3, c4 = df.columns[:4]
    for c in (c1, c2, c3):
        df[c] = df[c].astype(str).str.strip()
    df[c4] = pd.to_numeric(df[c4], errors="coerce")

    metrics = list(dict.fromkeys(df[c1]))
    sector_order = [(m, t) for m in metrics
                    for t in dict.fromkeys(df.loc[df[c1] == m, c2])]
    ref = REFERENCE if REFERENCE in set(df[c3]) else (None if not REFERENCE else None)
    print(f"指标 {metrics}；扇区 {len(sector_order)}；参考组 {ref or '（无，做多样本检验）'}")

    # ---------------- 统计
    desc, tests = [], []
    for (m, t) in sector_order:
        sub = df[(df[c1] == m) & (df[c2] == t)]
        treats = list(dict.fromkeys(sub[c3]))
        stats_by = {}
        for tr in treats:
            v = sub.loc[sub[c3] == tr, c4].dropna().to_numpy(float)
            stats_by[tr] = v
            desc.append({"指标": m, "取样时间": t, "处理": tr, "n": len(v),
                         "mean": round(float(v.mean()), 4),
                         "sd": round(float(v.std(ddof=1)), 4),
                         "se": round(float(v.std(ddof=1) / np.sqrt(len(v))), 4)})
        if ref and ref in stats_by and len(stats_by[ref]) > 1:
            r = stats_by[ref]
            for tr in treats:
                if tr == ref:
                    continue
                v = stats_by[tr]
                if len(v) < 2:
                    continue
                if PAIR_METHOD == "wilcox":
                    s, p = stats.mannwhitneyu(v, r, alternative="two-sided")
                else:
                    s, p = stats.ttest_ind(v, r, equal_var=False)
                tests.append({"指标": m, "取样时间": t, "组1": tr, "组2": ref,
                              "n1": len(v), "n2": len(r),
                              "mean1": round(float(v.mean()), 4),
                              "mean2": round(float(r.mean()), 4),
                              "test": PAIR_METHOD, "statistic": round(float(s), 4),
                              "p": float(p), "significance": stars(p)})
        elif len(stats_by) >= 2:
            groups = [v for v in stats_by.values() if len(v) > 1]
            if MULTI_METHOD == "KRUSKAL":
                s, p = stats.kruskal(*groups)
            else:
                s, p = stats.f_oneway(*groups)
            tests.append({"指标": m, "取样时间": t, "组1": "all", "组2": "-",
                          "n1": len(groups), "n2": "-", "mean1": None, "mean2": None,
                          "test": MULTI_METHOD, "statistic": round(float(s), 4),
                          "p": float(p), "significance": stars(p)})
    tests = pd.DataFrame(tests)
    desc = pd.DataFrame(desc)
    pd.set_option("display.width", 200)
    print(tests.to_string(index=False))

    # ---------------- 每根柱子的高度与误差
    bars = []      # (sector_idx, treat, value, err, p)
    for si, (m, t) in enumerate(sector_order):
        sub = desc[(desc["指标"] == m) & (desc["取样时间"] == t)]
        ref_row = sub[sub["处理"] == ref].iloc[0] if (ref and ref in set(sub["处理"])) else None
        for _, row in sub.iterrows():
            if ref_row is not None and row["处理"] == ref:
                continue
            if ref_row is not None and VALUE_MODE in ("RELATIVE", "DELTA"):
                d = row["mean"] - ref_row["mean"]
                if ERR == "sd":       # 差值的标准差
                    se = float(np.hypot(row["sd"], ref_row["sd"]))
                else:                 # 差值均值的标准误
                    se = float(np.hypot(row["sd"] / np.sqrt(row["n"]),
                                        ref_row["sd"] / np.sqrt(ref_row["n"])))
                val = d / ref_row["mean"] * 100 if VALUE_MODE == "RELATIVE" else d
                err = se / abs(ref_row["mean"]) * 100 if VALUE_MODE == "RELATIVE" else se
            else:
                val = row["mean"]
                err = row["sd"] if ERR == "sd" else row["se"]
            row_p = tests[(tests["指标"] == m) & (tests["取样时间"] == t) &
                          (tests["组1"] == row["处理"])]
            p = float(row_p.iloc[0]["p"]) if len(row_p) else (
                float(tests[(tests["指标"] == m) & (tests["取样时间"] == t)].iloc[0]["p"])
                if len(tests[(tests["指标"] == m) & (tests["取样时间"] == t)]) else np.nan)
            bars.append((si, row["处理"], float(val), float(err), p))
    bars = pd.DataFrame(bars, columns=["sector", "treat", "value", "err", "p"])

    # ---------------- 极坐标绘图
    n_sec = len(sector_order)
    sec_span = 2 * np.pi / n_sec
    gap = sec_span * 0.10
    inner = sec_span - gap

    vmin, vmax = float(bars["value"].min()), float(bars["value"].max())
    neg = min(0.0, vmin)
    pos = max(0.0, vmax)
    span = max(abs(neg), abs(pos)) or 1.0
    r_bot = neg * 1.12 if neg < 0 else 0.0
    r_top = (pos * 2.20 + span * 0.45) if pos > 0 else span * 0.62

    fig = plt.figure(figsize=(7.8, 7.8), facecolor="white")
    ax = fig.add_axes([0.055, 0.105, 0.89, 0.865], projection="polar")
    ax.set_theta_direction(-1)
    ax.set_theta_offset(np.pi / 2)
    ax.set_ylim(r_bot, r_top)
    ax.spines["polar"].set_visible(False)
    ax.set_xticks([])
    ax.set_yticks([])

    # 扇区底纹（只在柱区 r_bot..0）
    for si in range(n_sec):
        a0 = si * sec_span
        ax.fill_between(np.linspace(a0, a0 + sec_span, 60), r_bot, 0.0,
                        color=SHADE[si % 2], lw=0, zorder=0)

    # 径向网格 + 刻度（沿正上方半径）
    mag = abs(r_bot) if r_bot else r_top
    raw = mag / 4.0                                   # 目标 4~5 条网格线
    tick_step = 10.0 ** np.floor(np.log10(max(raw, 1e-9)))
    for mult in (1, 2, 2.5, 5, 10):
        if tick_step * mult >= raw:
            tick_step *= mult
            break
    ticks = [t for t in np.arange(0, neg, -tick_step) if abs(t) > 1e-9]
    ticks += [t for t in np.arange(tick_step, pos + 1e-9, tick_step)]
    for tv in ticks:
        ax.plot(np.linspace(0, 2 * np.pi, 361), np.full(361, tv), color="#DCDCDC",
                lw=0.6, zorder=1)
    ax.plot(np.linspace(0, 2 * np.pi, 361), np.zeros(361), color="#2B2B2B", lw=1.0,
            zorder=2)

    # 迷你径向刻度尺（画布左下，避免压在柱子上）
    sb_ax = fig.add_axes([0.055, 0.135, 0.055, 0.115])
    sb_ax.set_xlim(0, 1)
    sb_ax.set_ylim(r_bot, 0 if ticks else r_top)
    sb_ax.plot([0.55, 0.55], [r_bot, 0], color="#4A4A4A", lw=0.8, clip_on=False)
    for tv in [0.0] + ticks:
        sb_ax.plot([0.45, 0.65], [tv, tv], color="#4A4A4A", lw=0.8, clip_on=False)
        sb_ax.text(0.30, tv, "0" if tv == 0 else f"{tv:g}", fontsize=FS - 2.5,
                   color="#4A4A4A", ha="right", va="center")
    sb_ax.axis("off")

    treat_color = {tr: TREAT_COLORS[i % len(TREAT_COLORS)]
                   for i, tr in enumerate(dict.fromkeys(df[c3]))}

    # 柱子 + 误差棒 + 星号
    for si in range(n_sec):
        sb = bars[bars["sector"] == si].reset_index(drop=True)
        bw = inner / max(len(sb), 1)
        a0 = si * sec_span + gap / 2
        for k, row in sb.iterrows():
            th = a0 + bw * (k + 0.5)
            v, e = float(row["value"]), float(row["err"])
            color = POS_COLOR if v >= 0 else NEG_COLOR
            ax.bar(th, v, width=bw * 0.80, bottom=0, color=color, edgecolor="#2B2B2B",
                   linewidth=0.45, zorder=3)
            tip = v + (e if v >= 0 else -e) * 1.0
            ax.plot([th, th], [v, tip], color="#2B2B2B", lw=0.55, zorder=4)
            cap = bw * 0.22
            ax.plot([th - cap, th + cap], [tip, tip], color="#2B2B2B", lw=0.55, zorder=4)
            if np.isfinite(row["p"]) and row["p"] < 0.05:
                ax.text(th, r_top * 0.13, stars(row["p"]), ha="center", va="center",
                        fontsize=FS - 2, fontweight="bold", color="#1A1A1A", zorder=7)
            # 处理名（切向，角度归一化到 [-90,90] 防止倒置）
            ang = np.degrees(th) % 360
            screen = (90 - ang) % 360
            rot = ((screen - 90 + 90) % 180) - 90
            ax.text(th, r_top * 0.58, str(row["treat"]), rotation=rot,
                    rotation_mode="anchor", ha="center", va="center",
                    fontsize=FS - 2.8, color=treat_color.get(row["treat"], "#333333"),
                    zorder=7)
        sec_m, sec_t = sector_order[si]
        mc = si * sec_span + sec_span / 2
        ax.text(mc, r_top * 0.88, f"{sec_m}\n{sec_t}", ha="center", va="center",
                fontsize=FS - 0.5, color="#1A1A1A", fontweight="bold",
                linespacing=1.25, zorder=7)

    # 图例与图注
    from matplotlib.patches import Patch
    handles = [Patch(facecolor=POS_COLOR, edgecolor="#2B2B2B", lw=0.5, label="increase"),
               Patch(facecolor=NEG_COLOR, edgecolor="#2B2B2B", lw=0.5, label="decrease")]
    fig.legend(handles=handles, loc="lower right", bbox_to_anchor=(0.985, 0.030),
               frameon=False, fontsize=FS - 1.5, handlelength=1.0, handleheight=0.8)

    unit = (f"relative change vs {ref} (%)" if VALUE_MODE == "RELATIVE" else
            (f"difference vs {ref}" if VALUE_MODE == "DELTA" else "value"))
    fig.text(0.015, 0.052, f"Radial axis: {unit}; error bar = "
             + ("SD" if ERR == "sd" else "SE") + "; stars: P < 0.05 vs " + str(ref),
             fontsize=6.6, color="#404040", ha="left")
    fig.text(0.015, 0.020,
             f"{'Two-sample t-test' if PAIR_METHOD == 't' else 'Mann-Whitney U'} against "
             f"{ref} (unadjusted); {len(bars)} bars in {n_sec} sectors; "
             "n = 3\u201313 per group.",
             fontsize=6.6, color="#404040", ha="left")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    stem = OUT_DIR / "环状差异柱状图"
    fig.savefig(stem.with_suffix(".png"), dpi=300, facecolor="white")
    fig.savefig(stem.with_suffix(".pdf"), facecolor="white")
    fig.savefig(stem.with_suffix(".svg"), facecolor="white")
    plt.close(fig)

    from PIL import Image
    with Image.open(stem.with_suffix(".png")) as im:
        rgb = im.convert("RGB")
        rgb.save(stem.with_suffix(".png"), dpi=(300, 300))
        rgb.save(stem.with_suffix(".tif"), dpi=(300, 300), compression="tiff_lzw")

    with pd.ExcelWriter(OUT_DIR / "环状柱状图结果.xlsx", engine="openpyxl") as w:
        desc.to_excel(w, sheet_name="分组统计", index=False)
        tests.to_excel(w, sheet_name="检验结果", index=False)
        bars.to_excel(w, sheet_name="柱状图数据", index=False)
    print(f"[ok] 输出目录: {OUT_DIR}")


if __name__ == "__main__":
    main()
