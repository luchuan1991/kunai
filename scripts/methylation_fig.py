"""甲基化差异分析火山图 · 命令行入口（把网页端「图形设置」面板搬到终端）。

用法
----
::

    # 1) β 矩阵 + 自动分组（列名 Normal1… Tumor1…）
    python scripts/methylation_fig.py --beta data/methylation/demo_methyl_450k.tsv

    # 2) 已有 DMP 表（CpG / delta_beta / padj）
    python scripts/methylation_fig.py --dmp dmp.csv --delta-col delta_beta

    # 3) 换期刊样式：字号、点径、图例位置、画布尺寸
    python scripts/methylation_fig.py --beta b.tsv --font "Times New Roman" \\
        --title-size 13 --tick-size 8 --point-size 8 --legend-loc "outside right" \\
        --width 680 --height 520

    # 4) 非甲基化矩阵（代谢组 log2 强度等）：关掉 0–1 校验，横轴改成均值差
    python scripts/methylation_fig.py --beta data/misc/MS.csv --generic --ref "Cured TB" --alt TB

产物（默认落 ``D:/kunai_data/_outputs/methylation/``）
-----------------------------------------------------
``<name>.png / .pdf / .tif / .svg``   四格式成图
``<name>.dmp.csv``                    全量 DMP 表（按 padj 排序）
``<name>.params.json``                本次全部参数（复现用）
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from kunai_std.viz.methylation import (  # noqa: E402
    VolcanoStyle,
    dmp_from_beta,
    dmp_volcano,
    load_beta_matrix,
    save_volcano,
    simulate_beta,
)

DEFAULT_OUT = Path("D:/kunai_data/_outputs/methylation")


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        description="甲基化差异分析（DMP）火山图：Δβ ~ −log10(FDR)",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    src = ap.add_argument_group("数据")
    src.add_argument("--beta", help="β 矩阵（行=CpG，列=样本，0–1）")
    src.add_argument("--simulate", type=int, metavar="N",
                     help="不读文件，生成 N 个 CpG 的模拟 β 矩阵（只验证管线，不可当结果）")
    src.add_argument("--seed", type=int, default=42, help="模拟数据的随机种子")
    src.add_argument("--n-per-group", type=int, default=6, help="模拟数据每组样本数")
    src.add_argument("--dmp", help="已算好的 DMP 表（需含 Δβ 列与 padj 列）")
    src.add_argument("--generic", action="store_true",
                     help="输入不是 0–1 的 β（如 log2 强度），关掉范围校验")
    src.add_argument("--ref", help="参照组；缺省取分组第一层")
    src.add_argument("--alt", help="比较组；缺省取分组第二层")
    src.add_argument("--groups", help="样本分组表：sample<TAB>group 两列")
    src.add_argument("--group-col", help="分组列名：表为「样本 × 特征 + 一列分组」时用它，自动转置")
    src.add_argument("--log2", action="store_true",
                     help="先做 log2(x+1) 再检验（原始强度/浓度用，β 矩阵不要加）")
    src.add_argument("--method", default="welch", choices=["welch", "mvalue"],
                     help="welch=直接检验 β；mvalue=转 M 值再检验（limma 口径）")
    src.add_argument("--delta-col", default="delta_beta", help="DMP 表里的效应量列名")
    src.add_argument("--q-col", default="padj", help="DMP 表里的 FDR 列名")

    thr = ap.add_argument_group("阈值")
    thr.add_argument("--delta", type=float, help="|Δβ| 阈值（甲基化默认 0.1，generic 默认 1）")
    thr.add_argument("--q", type=float, default=0.05, help="FDR(padj) 阈值")
    thr.add_argument("--ycap", type=float, default=40.0,
                     help="纵轴封顶（FDR 下溢为 0 时防止 300 撑爆画布）")
    thr.add_argument("--annotate", type=int, default=0, help="每侧标注最显著的 CpG 数，0=不标（默认）")

    sty = ap.add_argument_group("图形设置（对应网页面板）")
    sty.add_argument("--width", type=int, default=720, help="画布宽（px，100px=1in）")
    sty.add_argument("--height", type=int, default=560, help="画布高（px）")
    sty.add_argument("--pad-top", type=int, default=10)
    sty.add_argument("--pad-bottom", type=int, default=10)
    sty.add_argument("--pad-left", type=int, default=10)
    sty.add_argument("--pad-right", type=int, default=20)
    sty.add_argument("--font", default="Arial", help="字体：Arial / Times New Roman / Calibri / 微软雅黑")
    sty.add_argument("--title", default="", help="图内标题；默认不画（期刊惯例：标题写进图注）")
    sty.add_argument("--title-auto", action="store_true", help="图内自动生成标题")
    sty.add_argument("--title-size", type=float, default=11.0)
    sty.add_argument("--title-color", default="#1c2230")
    sty.add_argument("--axis-size", type=float, default=10.0, help="轴名（XY 轴标题）字号")
    sty.add_argument("--tick-size", type=float, default=9.0, help="刻度字号")
    sty.add_argument("--xlab", default="Delta Beta")
    sty.add_argument("--ylab", default="-log10(FDR)")
    sty.add_argument("--xmin", type=float)
    sty.add_argument("--xmax", type=float)
    sty.add_argument("--ymax", type=float)
    sty.add_argument("--xtick-angle", type=float, default=0.0)
    sty.add_argument("--point-size", type=float, default=0.0,
                     help="点面积（pt²）；0=按位点数自适应")
    sty.add_argument("--grid-x", action="store_true", help="显示 X 网格线")
    sty.add_argument("--no-grid-y", action="store_true", help="关闭 Y 网格线")
    sty.add_argument("--legend-loc", default="outside right",
                     choices=["outside right", "auto", "upper right", "upper left", "lower right", "lower left"])
    sty.add_argument("--no-legend", action="store_true")
    sty.add_argument("--legend-frame", action="store_true", help="图例加边框")
    sty.add_argument("--legend-size", type=float, default=9.0)
    sty.add_argument("--no-legend-counts", action="store_true", help="图例不带计数")

    out = ap.add_argument_group("输出")
    out.add_argument("--out", default=str(DEFAULT_OUT), help="输出目录")
    out.add_argument("--name", default="dmp_volcano", help="文件名主干（不含扩展名）")
    out.add_argument("--formats", default="png,pdf,tiff,svg")
    out.add_argument("--dpi", type=int, default=300)
    return ap


def _read_groups(path: str | None) -> dict[str, str] | None:
    if not path:
        return None
    out: dict[str, str] = {}
    for line in Path(path).read_text(encoding="utf-8-sig").splitlines():
        parts = [s.strip() for s in line.replace(",", "\t").split("\t") if s.strip()]
        if len(parts) >= 2 and not parts[0].lower().startswith("sample"):
            out[parts[0]] = parts[1]
    return out


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if not (args.beta or args.dmp or args.simulate):
        print("需要 --beta / --dmp / --simulate 之一", file=sys.stderr)
        return 2

    style = VolcanoStyle(
        width_px=args.width, height_px=args.height,
        pad_top=args.pad_top, pad_bottom=args.pad_bottom,
        pad_left=args.pad_left, pad_right=args.pad_right,
        font_family=args.font, title=args.title, title_auto=args.title_auto,
        title_size=args.title_size, title_color=args.title_color,
        axis_label_size=args.axis_size, tick_size=args.tick_size,
        legend_size=args.legend_size, xlab=args.xlab, ylab=args.ylab,
        x_min=args.xmin, x_max=args.xmax, y_max=args.ymax,
        y_cap=args.ycap,
        x_tick_angle=args.xtick_angle, grid_x=args.grid_x, grid_y=not args.no_grid_y,
        point_size=args.point_size, legend_show=not args.no_legend,
        legend_loc=args.legend_loc, legend_frame=args.legend_frame,
        legend_counts=not args.no_legend_counts, annotate_top=args.annotate,
    )

    delta_cut = args.delta if args.delta is not None else (1.0 if args.generic else 0.1)
    dmp = None
    if args.simulate:
        beta, groups = simulate_beta(args.simulate, args.n_per_group, seed=args.seed)
        args.ref = args.ref or "Normal"
        args.alt = args.alt or "Tumor"
        dmp = dmp_from_beta(beta, groups, args.ref, args.alt, method=args.method)
        dmp.attrs["contrast"] = f"{args.alt} vs {args.ref}（模拟数据）"
    elif args.dmp:
        import pandas as pd

        p = Path(args.dmp)
        head = p.read_text(encoding="utf-8-sig", errors="replace").split("\n", 1)[0]
        sep = "\t" if head.count("\t") >= head.count(",") else ","
        dmp = pd.read_csv(p, sep=sep, encoding="utf-8-sig")
        if args.generic:
            style.xlab = args.xlab if args.xlab != "Delta Beta" else "log2FC"
        dmp.attrs["contrast"] = args.alt and f"{args.alt} vs {args.ref}" or "DMP 表"
    else:
        beta, groups = load_beta_matrix(args.beta, _read_groups(args.groups),
                                        beta_check=not args.generic,
                                        group_col=args.group_col)
        if args.generic and args.xlab == "Delta Beta":
            style.xlab = "log2FC"
        if args.alt is None:
            levels = list(dict.fromkeys(groups.values()))
            args.ref = args.ref or levels[0]
            args.alt = levels[1] if len(levels) > 1 else levels[0]
        dmp = dmp_from_beta(beta, groups, args.ref, args.alt, method=args.method,
                            log2=args.log2)
        dmp.attrs["contrast"] = f"{args.alt} vs {args.ref}"

    res = dmp_volcano(dmp, delta_cut=delta_cut, q_cut=args.q,
                      delta_col=args.delta_col, q_col=args.q_col, style=style)

    out_dir = Path(args.out)
    stem = out_dir / args.name
    files = save_volcano(res, stem, formats=[f.strip() for f in args.formats.split(",") if f.strip()],
                         dpi=args.dpi)
    res["dmp"].to_csv(f"{stem}.dmp.csv", index=False, encoding="utf-8-sig")

    params = {
        "input": {"beta": args.beta, "dmp": args.dmp, "generic": args.generic,
                  "ref": args.ref, "alt": args.alt, "method": args.method},
        "threshold": {"delta": delta_cut, "q": args.q},
        "style": {k: v for k, v in vars(style).items()},
        "output": {k: str(v) for k, v in files.items()},
        "summary": res["summary"],
    }
    Path(f"{stem}.params.json").write_text(
        json.dumps(params, ensure_ascii=False, indent=2), encoding="utf-8")

    s = res["summary"]
    c = s["counts"]
    sim = "（模拟数据，非真实结果）" if args.simulate else ""
    caption = (
        f"Figure X. Differential methylation analysis ({s['contrast']}){sim}. "
        f"Volcano plot of CpG sites: x axis, difference in mean beta value between groups "
        f"(Delta Beta); y axis, -log10(FDR). Dashed lines mark |Delta Beta| = {delta_cut:g} "
        f"and FDR = {args.q:g}. Hyper- ({c['up']}) and hypomethylated ({c['down']}) CpG sites "
        f"are coloured dark red and dark blue; sites significant by FDR but below the Delta Beta "
        f"cut-off are light red ({c['lightred']}) and light blue ({c['lightblue']}); "
        f"non-significant sites are grey ({c['ns']}). "
        f"Statistics: Welch t-test with Benjamini-Hochberg FDR "
        f"({'M-value scale' if args.method == 'mvalue' else 'beta scale'}).\n"
        f"图注：{s['contrast']}差异甲基化火山图{sim}。横轴为组间平均 β 值差（Delta Beta），"
        f"纵轴为 −log10(FDR)；虚线为 |Δβ| = {delta_cut:g} 与 FDR = {args.q:g}。"
        f"高甲基化 {c['up']} 个、低甲基化 {c['down']} 个；显著但未过 Δβ 阈值者 "
        f"{c['lightred'] + c['lightblue']} 个；不显著 {c['ns']} 个，共 {s['n_total']} 个 CpG。"
    )
    Path(f"{stem}.caption.txt").write_text(caption, encoding="utf-8")
    print(f"比较：{s['contrast']}    阈值 |Δ| ≥ {delta_cut}，FDR ≤ {args.q}")
    if s.get("n_capped", 0) > max(3, s["n_total"] * 0.2):
        print(f"[注意] {s['n_capped']}/{s['n_total']} 个位点的 FDR 下溢（p 达到双精度下限），"
              f"纵轴已按 {args.ycap:g} 封顶。这类数据（样本量大 + 组间差异大）用 t 检验会退化，"
              f"建议改用效应量排序、非参数检验，或先做 log2 转换（--log2）。")
    print(f"共 {s['n_total']} 个位点：Up {c['up']} / lightred {c['lightred']} / "
          f"lightblue {c['lightblue']} / Down {c['down']} / Not {c['ns']}")
    print(f"成图：{', '.join(str(p) for p in files.values())}")
    print(f"表格：{stem}.dmp.csv")
    print(f"参数：{stem}.params.json")
    print(f"图注：{stem}.caption.txt")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
