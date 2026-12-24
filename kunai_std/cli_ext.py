"""CLI 扩展：因果、不确定性、纵向、组学、光谱、药物、中医七条线的子命令。

与 :mod:`kunai_std.cli` 分离，避免主文件过长；注册方式为 ``register(subparsers)``。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

import kunai_std as ks


def _show(res, as_json: bool = False) -> int:
    if as_json:
        print(json.dumps({"run_id": res.run.run_id, "name": res.name, "metrics": res.metrics,
                          "run_dir": str(res.run.dir), "warnings": res.warnings},
                         ensure_ascii=False, indent=2, default=str))
    else:
        print(res)
        print(f"  产物目录：{res.run.dir}")
        for w in res.warnings:
            print(f"  ! {w}")
    return 0


def _split(v: str | None) -> list[str]:
    if not v:
        return []
    return [x.strip() for x in v.replace("，", ",").split(",") if x.strip()]


# ---------------------------------------------------------------------------
# causal
# ---------------------------------------------------------------------------
def cmd_causal(args) -> int:
    if args.action == "evalue":
        return _show(ks.causal.estimate("evalue", estimate=args.estimate, ci_low=args.ci_low,
                                        ci_high=args.ci_high, measure=args.measure), args.json)
    df = ks.read_table(args.data) if getattr(args, "data", None) else None
    if args.action == "iptw":
        return _show(ks.causal.estimate("iptw", data=df, treat=args.treat, outcome=args.outcome,
                                        covariates=_split(args.covariates),
                                        estimand=args.estimand), args.json)
    if args.action == "did":
        return _show(ks.causal.estimate("did", data=df, outcome=args.outcome, treat=args.treat,
                                        post=args.post, covariates=_split(args.covariates) or None,
                                        cluster=args.cluster), args.json)
    if args.action == "mediation":
        return _show(ks.causal.estimate("mediation", data=df, x=args.x, m=args.m, y=args.y,
                                        covariates=_split(args.covariates) or None,
                                        n_boot=args.n_boot), args.json)
    if args.action == "iv":
        return _show(ks.causal.estimate("iv", y=df[args.y], d=df[args.d], z=df[args.z],
                                        covariates=df[_split(args.x)] if args.x else None), args.json)
    if args.action == "mr":
        expo = ks.read_table(args.exposure)
        outc = ks.read_table(args.outcome) if args.outcome else None
        return _show(ks.causal.mr.mr_report(
            expo, outc, outcome_name=args.name_y, exposure_name=args.name_x,
            n_boot=args.n_boot, snp=args.snp,
            bx=args.bx, sx=args.sx, by=args.by, sy=args.sy,
            ea=args.ea, oa=args.oa, eaf=args.eaf), args.json)

    raise SystemExit(f"未知 causal 动作：{args.action}")


# ---------------------------------------------------------------------------
# uncertainty
# ---------------------------------------------------------------------------
def cmd_uncertainty(args) -> int:
    df = ks.read_table(args.data)
    if args.action == "report":
        y_cal = df[args.y]
        p_cal = df[args.prob]
        return _show(ks.uncertainty.uncertainty_report(
            y_cal, p_cal, alpha=args.alpha, n_bins=args.bins), args.json)
    if args.action == "conformal":
        # 保形的覆盖保证依赖"校准集与测试集独立"。早先这里把同一列同时当两者
        # （split_conformal(y, prob, prob)），阈值 q 是在测试集上算的，报出的覆盖率
        # 会偏乐观——论文里写"覆盖 0.90"实际不成立。改为按 test_size 切分。
        n = len(df)
        n_test = max(1, int(round(n * args.test_size)))
        if n - n_test < 30:
            raise SystemExit(
                f"校准集只有 {n - n_test} 例，保形预测需要 ≥30 例才能稳住 1−α 分位数。"
                f"请补充样本，或改用 uncertainty report（不需要留出集）。")
        cal, test = df.iloc[:n - n_test], df.iloc[n - n_test:]
        out = ks.uncertainty.split_conformal(cal[args.y], cal[args.prob], test[args.prob],
                                            alpha=args.alpha)
        out["n_test"] = len(test)
        out["note"] = (f"校准集 {len(cal)} 例 / 测试集 {len(test)} 例，"
                       "两者不重叠；覆盖率按测试集报才有有限样本保证。")
        print(json.dumps({k: v for k, v in out.items() if k not in {"sets", "prob_test"}},
                         ensure_ascii=False, indent=2, default=str))
        return 0
    raise SystemExit(f"未知 uncertainty 动作：{args.action}")


# ---------------------------------------------------------------------------
# longitudinal
# ---------------------------------------------------------------------------
def cmd_longitudinal(args) -> int:
    df = ks.read_table(args.data)
    cov = _split(args.covariates) or None
    if args.action == "lmm":
        return _show(ks.longitudinal.longitudinal_report(
            "lmm", df, y=args.y, time=args.time, subject=args.subject, covariates=cov,
            random_slope=not args.random_intercept), args.json)
    if args.action == "gee":
        return _show(ks.longitudinal.longitudinal_report(
            "gee", df, y=args.y, subject=args.subject,
            covariates=[args.time, *(cov or [])]), args.json)
    if args.action == "trajectory":
        return _show(ks.longitudinal.longitudinal_report(
            "trajectory", df, y=args.y, time=args.time, subject=args.subject, k=args.k), args.json)
    if args.action == "its":
        return _show(ks.longitudinal.longitudinal_report(
            "its", df, y=args.y, time=args.time, intervention_time=args.intervention_time,
            covariates=cov), args.json)
    raise SystemExit(f"未知 longitudinal 动作：{args.action}")


# ---------------------------------------------------------------------------
# dynamic（患者—次 / 时间验证 / 多定义 / 联合建模）
# ---------------------------------------------------------------------------
def _auto_features(df: pd.DataFrame, given: list[str] | None) -> list[str]:
    """没指定特征时，从面板里认出窗口统计列。

    面板由 ``dynamic panel`` 生成，窗口列形如 ``sbp_mean12``/``ufr_sd12``，
    另有 ``_visit_index`` 与 ``_gap``。让用户手抄 30 个列名不现实。
    """
    if given:
        return given
    cols = [c for c in df.columns
            if c.endswith(("_mean12", "_mean6", "_mean10", "_sd12", "_min12", "_max12",
                           "_slope12", "_mean5", "_sd5", "_mean24", "_sd24"))
            or c in {"_visit_index", "_gap"}]
    if not cols:
        num = [c for c in df.columns
               if pd.api.types.is_numeric_dtype(df[c]) and not c.startswith("_")]
        cols = num[:8]
    return cols


def cmd_dynamic(args) -> int:
    df = ks.read_table(args.data)
    feats = _split(getattr(args, "features", None))

    if args.action == "panel":
        extra = _split(getattr(args, "extra", None))
        return _show(ks.dynamic.build_patient_visit(
            df, id=args.id, time=args.time, features=feats, outcome=args.outcome,
            window=args.window, min_history=args.min_history, extra=extra), args.json)

    if args.action == "eval":
        use = _auto_features(df, feats)
        return _show(ks.dynamic.dynamic_eval(
            df, y=args.y, features=use, time=args.time, id=args.id,
            holdout_frac=args.holdout_frac, holdout_units=args.holdout_units,
            bins=args.bins, refit_every=args.refit_every, plot=not args.no_plot), args.json)

    if args.action == "multi":
        # 形如 "定义1=idh,定义2=idh_def2"
        mapping: dict[str, str] = {}
        for part in (args.outcomes or "").split(","):
            if not part.strip():
                continue
            if "=" in part:
                k, v = part.split("=", 1)
                mapping[k.strip()] = v.strip()
            else:
                mapping[part.strip()] = part.strip()
        if not mapping:
            raise SystemExit('--outcomes 形如 "定义1=idh,定义2=idh_def2"')
        use = _auto_features(df, feats)
        return _show(ks.dynamic.multi_definition(
            df, mapping, features=use, time=args.time, id=args.id,
            primary=args.primary, holdout_frac=args.holdout_frac), args.json)

    if args.action == "joint":
        surv = ks.read_table(args.surv)
        long_df = ks.read_table(args.long)
        return _show(ks.dynamic.joint_model(
            long_df, surv, id=args.id, time_long=args.time_long, marker=args.marker,
            time_surv=args.time_surv, event=args.event,
            covariates=_split(args.covariates), min_points=args.min_points), args.json)

    raise SystemExit(f"未知 dynamic 动作：{args.action}")


# ---------------------------------------------------------------------------
# omics
# ---------------------------------------------------------------------------
def _expr(path: str) -> pd.DataFrame:
    df = pd.read_csv(path, index_col=0, encoding="utf-8-sig")
    return df.apply(pd.to_numeric, errors="coerce").dropna(how="all")


def cmd_omics(args) -> int:
    if args.action == "deg":
        expr = _expr(args.expr)
        meta = pd.read_csv(args.group, encoding="utf-8-sig")
        g = meta.set_index(meta.columns[0])[args.group_col].reindex(expr.columns)
        return _show(ks.omics.omics_report("deg", expr=expr, group=g,
                                           method=args.method), args.json)
    if args.action == "wgcna":
        expr = _expr(args.expr)
        return _show(ks.omics.omics_report("wgcna", expr=expr, power=args.power,
                                           min_module=args.min_module), args.json)
    if args.action == "signature":
        expr = _expr(args.expr)
        meta = pd.read_csv(args.clinical, encoding="utf-8-sig").set_index(
            pd.read_csv(args.clinical, encoding="utf-8-sig").columns[0]
        ).reindex(expr.columns)
        return _show(ks.omics.omics_report(
            "signature", expr=expr, time=meta[args.time_col].to_numpy(),
            event=meta[args.event_col].to_numpy(), top_k=args.top_k), args.json)
    if args.action in ("enrich", "gsea"):
        def _read_genes(path):
            df = pd.read_csv(path, encoding="utf-8-sig")
            col = args.gene_col if args.gene_col in df.columns else df.columns[0]
            return [str(g) for g in df[col].dropna()]

        if args.action == "enrich":
            if not args.deg:
                raise SystemExit("enrich 需要 --deg（差异基因表，含基因列）")
            genes = _read_genes(args.deg)
            universe = None
            if args.universe:
                if str(args.universe).lower().endswith(".csv"):
                    universe = _read_genes(args.universe)
                else:
                    universe = [ln.strip() for ln in open(args.universe, encoding="utf-8")
                                if ln.strip()]
            elif args.expr:
                universe = list(_expr(args.expr).index.astype(str))
            return _show(ks.omics.enrichment(
                "ora", genes=genes, gene_sets=args.library, universe=universe,
                top=args.top), args.json)

        # gsea
        if args.ranks:
            df = pd.read_csv(args.ranks, encoding="utf-8-sig")
            if df.shape[1] < 2:
                raise SystemExit("--ranks 需要两列：基因、排序值")
            ranks = pd.Series(df.iloc[:, 1].to_numpy(float), index=df.iloc[:, 0].astype(str))
        elif args.deg:
            df = pd.read_csv(args.deg, encoding="utf-8-sig")
            gcol = args.gene_col if args.gene_col in df.columns else df.columns[0]
            if "logFC" not in df.columns:
                raise SystemExit("--deg 里没有 logFC 列，请改用 --ranks 提供排序值")
            ranks = pd.Series(df["logFC"].to_numpy(float),
                              index=df[gcol].astype(str).to_numpy())
        else:
            raise SystemExit("gsea 需要 --ranks（基因,排序值）或 --deg（含 logFC）")
        return _show(ks.omics.enrichment(
            "gsea", ranks=ranks, gene_sets=args.library, top=args.top,
            n_perm=args.n_perm), args.json)

    raise SystemExit(f"未知 omics 动作：{args.action}")


# ---------------------------------------------------------------------------
# viz（出版图表）
# ---------------------------------------------------------------------------
def _viz_count(made) -> int:
    return len(made)


def cmd_viz(args) -> int:
    import numpy as np

    from .viz import (
        clustered_heatmap,
        km_with_risk_table,
        network,
        panel_grid,
        raincloud,
        sankey,
        save,
        waterfall,
    )

    out = args.out or "figures"
    if args.action == "demo":
        rng = np.random.default_rng(0)
        f1 = sankey([("筛查 412", "纳入 356", 356), ("筛查 412", "排除 56", 56),
                     ("纳入 356", "训练集 249", 249), ("纳入 356", "验证集 107", 107)])
        f2 = waterfall(rng.normal(0, 12, 25), labels=[f"GENE{i}" for i in range(25)],
                       cumulative=True, ylabel="突变频率 %")
        f3 = network([(f"T{i}", f"P{i % 4}", rng.uniform(0.2, 1)) for i in range(15)],
                     title="靶点-通路")
        mat = pd.DataFrame(rng.normal(0, 1, (20, 12)),
                           index=[f"G{i}" for i in range(20)],
                           columns=[f"S{i}" for i in range(12)])
        mat.iloc[:7, :6] += 1.4
        f4 = clustered_heatmap(mat)
        dfd = pd.DataFrame({"v": np.r_[rng.normal(10, 2, 50), rng.normal(13, 2.5, 45)],
                            "g": ["对照"] * 50 + ["干预"] * 45})
        f5 = raincloud(dfd, "v", "g", ylabel="评分")
        t = np.r_[rng.exponential(18, 90), rng.exponential(26, 90)]
        c = rng.exponential(30, 180)
        kdf = pd.DataFrame({"time": np.minimum(t, c), "event": (t <= c).astype(int),
                            "grp": ["A"] * 90 + ["B"] * 90})
        f6 = km_with_risk_table(kdf, "time", "event", "grp")

        made = {}
        for name, fig in (("demo_sankey", f1), ("demo_waterfall", f2), ("demo_network", f3),
                          ("demo_heatmap", f4), ("demo_raincloud", f5), ("demo_km", f6)):
            made[name] = save(fig, f"{out}/{name}.png", formats=("png", "pdf"))
        panel = panel_grid([f2, f5, f3], ncol=3, figsize=(15, 4.4))
        made["demo_panel"] = save(panel, f"{out}/demo_panel.png",
                                  formats=("png", "pdf", "tiff"))
        for name, paths in made.items():
            print(f"  {name:18} → " + ", ".join(str(p) for p in paths.values()))
        print(f"\n{_viz_count(made)} 张示例图已写入 {out}/（含 600dpi TIFF）")
        return 0

    if args.action == "km":
        df = pd.read_csv(args.data, encoding="utf-8-sig")
        if args.time not in df.columns or args.event not in df.columns:
            raise SystemExit(f"数据里没有 {args.time}/{args.event} 列，现有列：{list(df.columns)}")
        fig = km_with_risk_table(df, args.time, args.event,
                                 group=args.group or None, xlabel=args.xlabel)
        paths = save(fig, args.out_file or f"{out}/km.png", formats=("png", "pdf", "tiff"))
        for k, v in paths.items():
            print(f"  {k}: {v}")
        return 0

    raise SystemExit(f"未知 viz 动作：{args.action}")


# ---------------------------------------------------------------------------
# spectra
# ---------------------------------------------------------------------------
def cmd_spectra(args) -> int:
    if args.action == "pretreat":
        mat = pd.read_csv(args.matrix, index_col=0, encoding="utf-8-sig")
        return _show(ks.spectra.spectral_report(
            "pretreat", X=mat.to_numpy(float), steps=tuple(_split(args.steps))), args.json)
    if args.action == "plsr":
        mat = pd.read_csv(args.matrix, index_col=0, encoding="utf-8-sig")
        y = pd.read_csv(args.y, encoding="utf-8-sig")
        return _show(ks.spectra.spectral_report(
            "plsr", X=mat.to_numpy(float), y=y.iloc[:, -1].to_numpy(float),
            n_comp=args.n_comp), args.json)
    if args.action == "color":
        rgb = [float(v) for v in _split(args.rgb)]
        if len(rgb) % 3:
            raise SystemExit("--rgb 需要 3 的倍数个数值（R,G,B,...）")
        return _show(ks.spectra.spectral_report(
            "color", rgb=[rgb[i:i + 3] for i in range(0, len(rgb), 3)]), args.json)
    raise SystemExit(f"未知 spectra 动作：{args.action}")


# ---------------------------------------------------------------------------
# drug
# ---------------------------------------------------------------------------
def cmd_drug(args) -> int:
    if args.action == "similarity":
        return _show(ks.drug.drug_report("similarity", smiles=_split(args.smiles)), args.json)
    if args.action == "network":
        return _show(ks.drug.drug_report("network", drug_targets=_split(args.targets),
                                         disease_genes=_split(args.genes)), args.json)
    if args.action == "compat":
        return _show(ks.drug.drug_report("compatibility", herbs=_split(args.herbs)), args.json)
    if args.action == "qsar":
        df = ks.read_table(args.data)
        return _show(ks.drug.drug_report("qsar", df=df, smiles=args.smiles_col,
                                         outcome=args.outcome, model=args.model), args.json)
    raise SystemExit(f"未知 drug 动作：{args.action}")


# ---------------------------------------------------------------------------
# tcm
# ---------------------------------------------------------------------------
def cmd_tcm(args) -> int:
    if args.action == "tongue":
        return _show(ks.tcm.tcm_report("tongue", image=args.image), args.json)
    if args.action == "pulse":
        wave = pd.read_csv(args.wave, encoding="utf-8-sig").iloc[:, -1].to_numpy(float)
        return _show(ks.tcm.tcm_report("pulse", wave=wave, fs=args.fs), args.json)
    if args.action == "syndrome":
        df = ks.read_table(args.data)
        return _show(ks.tcm.tcm_report("syndrome", df=df, items=_split(args.items),
                                       cutoff=args.cutoff), args.json)
    if args.action == "constitution":
        df = ks.read_table(args.data)
        mapping = json.loads(Path(args.map).read_text(encoding="utf-8"))
        return _show(ks.tcm.tcm_report("constitution", df=df, item_map=mapping,
                                       cutoff=args.cutoff), args.json)
    raise SystemExit(f"未知 tcm 动作：{args.action}")


# ---------------------------------------------------------------------------
# 注册
# ---------------------------------------------------------------------------
# ---------------------------------------------------------------------------
# solutions / serving
# ---------------------------------------------------------------------------
def _solution_vars(args) -> dict:
    """把命令行里的列名参数收成 vars；只收给了值的。"""
    pairs = {
        "outcome": getattr(args, "outcome", None),
        "time": getattr(args, "time", None),
        "event": getattr(args, "event", None),
        "root": getattr(args, "root", None),
        "group": getattr(args, "group", None),
        "center_col": getattr(args, "center_col", None),
        "test_center": getattr(args, "test_center", None),
    }
    out = {k: v for k, v in pairs.items() if v}
    feats = _split(getattr(args, "features", None))
    if feats:
        out["features"] = feats
    return out


def _add_col_args(p) -> None:
    """方案相关的列名参数（构建与执行共用）。"""
    p.add_argument("--outcome", default=None, help="结局列")
    p.add_argument("--time", default=None, help="随访时间列（生存）")
    p.add_argument("--event", default=None, help="事件列（生存）")
    p.add_argument("--root", default=None, help="影像目录（组学）")
    p.add_argument("--group", default=None, help="分组列")
    p.add_argument("--features", default=None, help="特征列，逗号分隔")
    p.add_argument("--center-col", dest="center_col", default=None,
                   help="中心列；给了就按中心留出外部验证（即多中心），不给为单中心随机划分")
    p.add_argument("--test-center", dest="test_center", default=None,
                   help="外部验证用哪个中心；默认取字母序最后一个")


def cmd_solutions(args) -> int:
    from kunai_std.solutions import SolutionRunner, SolutionSpec, catalog, library

    if args.action == "list":
        print(catalog.list_templates().to_string(index=False))
        return 0

    if args.action == "library":
        table = library.list_solutions(
            task=getattr(args, "task", None), coverage=getattr(args, "coverage", None),
            recipe=getattr(args, "recipe", None), modality=getattr(args, "modality", None))
        print(table.to_string(index=False))
        print("\n覆盖度统计：", json.dumps(library.coverage_summary()["coverage"],
                                       ensure_ascii=False))
        print("单条详情：kunai-std solutions recipe --solution <id>")
        return 0

    if args.action == "export":
        out = args.out or library.PLANS
        paths = library.export_plans(out)
        print(f"已导出 {len(paths)} 条方案 → {Path(out).resolve()}")
        print(f"索引：{Path(out).resolve() / 'README.md'}")
        return 0

    if args.action == "recipe":
        r = library.get(args.solution)
        centers = "/".join(r["centers"]) or "n/a"
        print(f"# {r['id']} — {r['name']}")
        if r.get("_resolved_by"):
            print(f"# 解析：{args.solution} 按此编号 = {r['id']}（新目录编号优先于原方案编号）")
        print(f"# task={r['task']} | coverage={r['coverage']} | centres={centers} | "
              f"merged from {', '.join(r['merged_from'])} "
              f"({r['original_steps']} original steps)")
        if r.get("gaps"):
            print(f"# gaps: {r['gaps'][0]}")
        print(library.recipe(args.solution).to_string(index=False))
        return 0

    if args.action == "code":
        print(library.code(args.solution, data=args.data or "data/features.csv",
                           **_solution_vars(args)))
        return 0

    if args.action == "build":
        if not (getattr(args, "solution", None) or getattr(args, "template", None)):
            print("请给 --template 或 --solution 之一", file=sys.stderr)
            return 2
        if getattr(args, "solution", None):
            spec = library.build(args.solution, data=args.data,
                                 as_id=args.solution_id, **_solution_vars(args))
        else:
            spec = catalog.build(args.template, data=args.data,
                                 solution_id=args.solution_id, **_solution_vars(args))
        if args.out:
            path = spec.save(args.out)
            print(f"方案已写入：{path}")
            if spec.meta.get("skipped"):
                print(f"未纳入 {len(spec.meta['skipped'])} 步（见 JSON 的 meta.skipped）")
        else:
            print(json.dumps(spec.to_dict(), ensure_ascii=False, indent=2))
        return 0

    if args.action == "status":
        if getattr(args, "solution", None):
            spec = library.build(args.solution, data=args.data, **_solution_vars(args))
        elif args.plan:
            spec = SolutionSpec.load(args.plan)
        else:
            spec = catalog.build(args.template, data=args.data,
                                 solution_id=args.solution_id, **_solution_vars(args))
        runner = SolutionRunner(spec, workdir=args.workdir, verbose=False)
        print(runner.status().to_string(index=False))
        return 0

    # run
    if not (getattr(args, "solution", None) or args.plan or args.template):
        print("请给 --solution / --plan / --template 之一", file=sys.stderr)
        return 2
    if getattr(args, "solution", None):
        spec = library.build(args.solution, data=args.data, **_solution_vars(args))
    elif args.plan:
        spec = SolutionSpec.load(args.plan)
    else:
        spec = catalog.build(args.template, data=args.data,
                             solution_id=args.solution_id, **_solution_vars(args))
    problems = spec.validate()
    if problems:
        print("方案校验未通过：", file=sys.stderr)
        for p in problems:
            print(f"  - {p}", file=sys.stderr)
        return 2

    runner = SolutionRunner(spec, workdir=args.workdir, verbose=True)
    if args.step:
        rec = runner.run_step(args.step, force=not args.resume)
        print(json.dumps(rec, ensure_ascii=False, indent=2, default=str))
    else:
        out = runner.run_all(force=not args.resume, stop_on_error=not args.keep_going)
        print(json.dumps({k: out[k] for k in ("spec", "steps", "success", "failed")},
                         ensure_ascii=False, indent=2))
    print(f"凭证：{runner.report()}")
    return 0


def cmd_serve(args) -> int:
    from kunai_std.serving import main as serve_main

    argv = ["--host", args.host, "--port", str(args.port), "--data", args.data]
    if args.static:
        argv += ["--static", args.static]
    return serve_main(argv)


def _parse_grid(text: str) -> dict | list:
    """参数网格：支持 JSON，也支持 ``max_iter=20,40;tol=1e-4`` 这种手写形式。

    医生手敲 JSON 容易漏引号，所以给个更省事的写法；两种都能用。
    """
    text = (text or "").strip()
    if not text:
        raise ValueError("--grid 不能为空")
    if text.startswith("{") or text.startswith("["):
        return json.loads(text)
    grid: dict[str, list] = {}
    for part in text.split(";"):
        if not part.strip():
            continue
        key, _, vals = part.partition("=")
        items = []
        for v in vals.split(","):
            v = v.strip()
            try:
                items.append(int(v))
                continue
            except ValueError:
                pass
            try:
                items.append(float(v))
                continue
            except ValueError:
                items.append(v)
        grid[key.strip()] = items
    return grid


def cmd_tune(args) -> int:
    from kunai_std.ml.queue import TuneQueue

    q = TuneQueue(args.root)

    if args.action == "estimate":
        print(json.dumps(q.estimate(_parse_grid(args.grid), cv=args.cv), ensure_ascii=False))
        return 0

    if args.action == "submit":
        job = q.submit(
            data=args.data, outcome=args.outcome, features=_split(args.features),
            grid=_parse_grid(args.grid), model=args.model, cv=args.cv, seed=args.seed,
            metric=args.metric, name=args.name,
        )
        print(f"任务已创建：{job['id']}（{len(job['items'])} 组参数）")
        if args.start:
            q.start(job["id"])
            print("已启动" + ("，等待完成…" if args.wait else "（后台执行）"))
            if args.wait:
                _wait_tune(q, job["id"])
        return 0

    if args.action == "list":
        df = q.list_jobs(args.status)
        print(df.to_string(index=False) if len(df) else "队列为空")
        return 0

    job_id = args.job
    if not job_id:
        print("需要 --job", file=sys.stderr)
        return 2

    if args.action == "status":
        j = q.get(job_id)
        items = j["items"]
        print(f"{j['id']}｜{j['name']}")
        print(f"  状态 {j['status']}｜模型 {j['model']}｜CV {j['cv']}｜"
              f"共 {len(items)} 组｜更新 {j['updated']}")
        if j.get("note"):
            print(f"  备注 {j['note']}")
        print(f"  成功 {sum(1 for i in items if i['status'] == 'success')}"
              f"｜失败 {sum(1 for i in items if i['status'] == 'failed')}"
              f"｜待跑 {sum(1 for i in items if i['status'] == 'pending')}")
        best = q.best(job_id)
        if best:
            warn = "（与次优差距 <0.01，差异在噪声范围内）" if best.get("unstable") else ""
            print(f"  最优 {best['params']}｜CV={best['score']} ± {best['sd']} {warn}")
        return 0

    if args.action == "items":
        print(q.items(job_id).to_string(index=False))
        return 0

    if args.action == "best":
        best = q.best(job_id)
        print(json.dumps(best, ensure_ascii=False) if best else "还没有成功的组合")
        return 1 if best is None else 0

    if args.action == "start":
        q.start(job_id)
        print(f"已启动 {job_id}")
        if args.wait:
            _wait_tune(q, job_id)
        return 0

    if args.action == "pause":
        print(json.dumps(q.pause(job_id), ensure_ascii=False))
        return 0
    if args.action == "resume":
        q.resume(job_id)
        print(f"已续跑 {job_id}")
        if args.wait:
            _wait_tune(q, job_id)
        return 0
    if args.action == "retry":
        print(json.dumps(q.retry(job_id, only_failed=not args.all), ensure_ascii=False))
        if args.wait:
            _wait_tune(q, job_id)
        return 0
    if args.action == "cancel":
        print(json.dumps(q.cancel(job_id), ensure_ascii=False))
        return 0
    if args.action == "export":
        print(q.export(job_id, args.out))
        return 0
    if args.action == "delete":
        print("已删除" if q.delete(job_id) else "任务不存在")
        return 0
    return 2


def _wait_tune(q, job_id: str, timeout: float = 3600.0) -> None:
    """命令行等待任务结束（默认一小时上限，超时只是停止等待，任务仍在后台跑）。"""
    import time

    end = time.time() + timeout
    while time.time() < end:
        job = q.get(job_id)
        if job["status"] in ("success", "partial", "failed", "cancelled", "paused"):
            items = job["items"]
            print(f"结束：{job['status']}｜成功 "
                  f"{sum(1 for i in items if i['status'] == 'success')}/{len(items)}")
            return
        time.sleep(1.0)
    print("等待超时；任务仍在后台执行，可用 status 查看")


def cmd_theme(args) -> int:
    from kunai_std.core import theme

    if args.action == "list":
        for name, n in theme.available().items():
            print(f"{name:<12} {n} 色  {' '.join(theme.PALETTES[name])}")
        print(f"\n当前：{theme.describe()}")
        print("用法：theme.use('<名字>')，或环境变量 KUNAI_PALETTE=<名字>")
        return 0

    if args.action == "from-config":
        info = theme.from_config(args.path)
        print(theme.describe())
        print(" ".join(info["colors"]))
        if args.save:
            print("已写出：", theme.save(args.save))
        return 0

    if args.action == "export":
        cols = theme.PALETTES.get(args.name)
        if cols is None:
            print(f"没有主题 {args.name}；可用：{sorted(theme.PALETTES)}", file=sys.stderr)
            return 2
        print(",".join(cols))
        return 0

    if args.action == "preview":
        plt = ks.core.io.style()
        names = list(theme.PALETTES)
        fig, ax = plt.subplots(figsize=(7.2, 0.5 * len(names) + 0.8))
        for row, name in enumerate(names):
            cols = theme.PALETTES[name]
            for i, c in enumerate(cols):
                ax.add_patch(plt.Rectangle((i, len(names) - row - 1), 0.94, 0.8,
                                           facecolor=c, edgecolor="white", lw=1.2))
            ax.text(-0.15, len(names) - row - 0.6, name, ha="right", va="center", fontsize=9)
        ax.set_xlim(-2.6, len(max(theme.PALETTES.values(), key=len)))
        ax.set_ylim(-0.1, len(names))
        ax.axis("off")
        ax.set_title("kunai_std 内置配色（theme.use('<名字>') 切换）", fontsize=10)
        out = args.out or "theme_palettes.png"
        ks.viz.save(fig, out)
        plt.close(fig)
        print(f"已生成配色对照图：{Path(out).resolve()}")
        return 0
    return 2


def register(sub) -> None:
    # causal
    c = sub.add_parser("causal", help="因果推断：E-value/IV/IPTW/DiD/中介/孟德尔随机化")
    cs = c.add_subparsers(dest="action", required=True)

    sp = cs.add_parser("evalue", help="E-value 敏感性分析")
    sp.add_argument("--estimate", type=float, required=True)
    sp.add_argument("--ci-low", type=float, default=None, dest="ci_low")
    sp.add_argument("--ci-high", type=float, default=None, dest="ci_high")
    sp.add_argument("--measure", default="RR", choices=["RR", "OR", "HR"])
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_causal)

    for name, extra in [("iptw", "treat outcome"), ("did", "treat outcome post"),
                        ("mediation", "x m y"), ("iv", "y d z")]:
        sp = cs.add_parser(name)
        sp.add_argument("--data", required=True)
        for col in extra.split():
            sp.add_argument(f"--{col}", required=True)
        sp.add_argument("--covariates", default=None)
        if "x" not in extra.split():  # mediation 已在上面加过 --x，避免重复注册
            sp.add_argument("--x", default=None, help="iv 的协变量列（逗号分隔）")
        sp.add_argument("--cluster", default=None)
        sp.add_argument("--estimand", default="ATE", choices=["ATE", "ATT"])
        sp.add_argument("--n-boot", type=int, default=500, dest="n_boot")
        sp.add_argument("--json", action="store_true")
        sp.set_defaults(func=cmd_causal)

    sp = cs.add_parser("mr", help="孟德尔随机化（IVW/Egger/加权中位数）")
    sp.add_argument("--exposure", required=True,
                    help="暴露汇总统计 CSV（SNP, beta, se, effect_allele, other_allele, eaf）")
    sp.add_argument("--outcome", default=None,
                    help="结局汇总统计 CSV；不传则 --exposure 视为已合并的单表（bx/sx/by/sy）")
    sp.add_argument("--snp", default="SNP")
    sp.add_argument("--bx", default="beta", help="暴露效应列名")
    sp.add_argument("--sx", default="se", help="暴露 SE 列名")
    sp.add_argument("--by", default="beta", help="结局效应列名")
    sp.add_argument("--sy", default="se", help="结局 SE 列名")
    sp.add_argument("--ea", default="effect_allele")
    sp.add_argument("--oa", default="other_allele")
    sp.add_argument("--eaf", default="eaf")
    sp.add_argument("--name-x", default="暴露", dest="name_x")
    sp.add_argument("--name-y", default="结局", dest="name_y")
    sp.add_argument("--n-boot", type=int, default=1000, dest="n_boot")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_causal)

    # uncertainty
    u = sub.add_parser("uncertainty", help="不确定性：校准/保形预测/风险-覆盖率")
    us = u.add_subparsers(dest="action", required=True)
    for name in ("report", "conformal"):
        sp = us.add_parser(name)
        sp.add_argument("--data", required=True)
        sp.add_argument("--y", required=True)
        sp.add_argument("--prob", required=True)
        sp.add_argument("--alpha", type=float, default=0.1)
        sp.add_argument("--bins", type=int, default=10)
        sp.add_argument("--test-size", type=float, default=0.3, dest="test_size",
                        help="conformal 用：留作测试集的比例（校准集与测试集必须不重叠）")
        sp.add_argument("--json", action="store_true")
        sp.set_defaults(func=cmd_uncertainty)

    # longitudinal
    lg = sub.add_parser("longitudinal", help="纵向：LMM/GEE/轨迹/ITS")
    ls = lg.add_subparsers(dest="action", required=True)
    for name in ("lmm", "gee", "trajectory", "its"):
        sp = ls.add_parser(name)
        sp.add_argument("--data", required=True)
        sp.add_argument("--y", required=True)
        sp.add_argument("--subject", required=True)
        sp.add_argument("--time", default=None)
        sp.add_argument("--covariates", default=None)
        sp.add_argument("--random-intercept", action="store_true", dest="random_intercept")
        sp.add_argument("--k", type=int, default=2)
        sp.add_argument("--intervention-time", type=float, default=0.0, dest="intervention_time")
        sp.add_argument("--json", action="store_true")
        sp.set_defaults(func=cmd_longitudinal)

    # dynamic
    dy = sub.add_parser("dynamic", help="动态预测：患者—次面板/时间验证/多定义/联合建模")
    ds = dy.add_subparsers(dest="action", required=True)

    sp = ds.add_parser("panel", help="构造患者—次面板（窗口特征只看过去）")
    sp.add_argument("--data", required=True, help="长表：一行一次测量")
    sp.add_argument("--id", required=True, help="患者 ID 列")
    sp.add_argument("--time", required=True, help="次序/时间列")
    sp.add_argument("--features", required=True, help="每次测量的变量，逗号分隔")
    sp.add_argument("--outcome", required=True, help="当次结局列（如 IDH）")
    sp.add_argument("--window", type=int, default=12)
    sp.add_argument("--min-history", type=int, default=1, dest="min_history")
    sp.add_argument("--extra", default=None, help="患者层面变量，原样保留")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_dynamic)

    sp = ds.add_parser("eval", help="时间验证 + 滚动重训 + 动态 AUC")
    sp.add_argument("--data", required=True, help="面板 CSV（dynamic panel 的产物）")
    sp.add_argument("--y", required=True)
    sp.add_argument("--features", default=None, help="缺省自动识别窗口列")
    sp.add_argument("--time", required=True)
    sp.add_argument("--id", required=True)
    sp.add_argument("--holdout-frac", type=float, default=0.3, dest="holdout_frac")
    sp.add_argument("--holdout-units", type=float, default=None, dest="holdout_units",
                    help="最后 N 个时间单位作验证期（如最后 6 个月传 6）")
    sp.add_argument("--bins", type=int, default=6, help="验证期按时间分几段")
    sp.add_argument("--refit-every", type=int, default=None, dest="refit_every",
                    help="每隔多少时间单位重训一次；不给则不更新")
    sp.add_argument("--no-plot", action="store_true", dest="no_plot")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_dynamic)

    sp = ds.add_parser("multi", help="多定义稳健性（各定义 AUC + κ + 泄漏告警）")
    sp.add_argument("--data", required=True)
    sp.add_argument("--outcomes", required=True, help='形如 "定义1=idh,定义2=idh_def2"')
    sp.add_argument("--features", default=None)
    sp.add_argument("--time", required=True)
    sp.add_argument("--id", required=True)
    sp.add_argument("--primary", default=None)
    sp.add_argument("--holdout-frac", type=float, default=0.3, dest="holdout_frac")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_dynamic)

    sp = ds.add_parser("joint", help="纵向指标 + 生存联合建模（两步法 + R JM 脚本）")
    sp.add_argument("--long", required=True, help="纵向长表")
    sp.add_argument("--surv", required=True, help="生存表：一行一人")
    sp.add_argument("--id", required=True)
    sp.add_argument("--time-long", required=True, dest="time_long")
    sp.add_argument("--marker", required=True, help="纵向指标列")
    sp.add_argument("--time-surv", required=True, dest="time_surv")
    sp.add_argument("--event", required=True)
    sp.add_argument("--covariates", default=None)
    sp.add_argument("--min-points", type=int, default=3, dest="min_points")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_dynamic)

    # omics
    o = sub.add_parser("omics", help="组学：差异表达/WGCNA/签名/富集分析")
    os_ = o.add_subparsers(dest="action", required=True)
    sp = os_.add_parser("deg")
    sp.add_argument("--expr", required=True, help="表达矩阵 CSV（行=基因，列=样本）")
    sp.add_argument("--group", required=True, help="分组表 CSV（首列样本ID）")
    sp.add_argument("--group-col", default="group", dest="group_col")
    sp.add_argument("--method", default="t", choices=["t", "wilcoxon"])
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_omics)
    sp = os_.add_parser("wgcna")
    sp.add_argument("--expr", required=True)
    sp.add_argument("--power", type=int, default=6)
    sp.add_argument("--min-module", type=int, default=20, dest="min_module")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_omics)
    sp = os_.add_parser("signature")
    sp.add_argument("--expr", required=True)
    sp.add_argument("--clinical", required=True)
    sp.add_argument("--time-col", default="time", dest="time_col")
    sp.add_argument("--event-col", default="event", dest="event_col")
    sp.add_argument("--top-k", type=int, default=10, dest="top_k")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_omics)
    for act, helptext in (("enrich", "富集分析 ORA（差异基因 → GO/KEGG）"),
                          ("gsea", "预排序 GSEA（全基因排序）")):
        sp = os_.add_parser(act, help=helptext)
        sp.add_argument("--deg", default=None, help="差异基因表 CSV（含基因列与 logFC）")
        sp.add_argument("--ranks", default=None, help="排序表 CSV（基因,排序值）")
        sp.add_argument("--expr", default=None, help="表达矩阵（用于推断背景基因）")
        sp.add_argument("--universe", default=None,
                        help="背景基因：CSV 或每行一个基因的 txt；不传则用通路并集（p 偏小）")
        sp.add_argument("--library", default="kegg",
                        help="内置：kegg/go_bp/go_mf/go_cc/reactome/hallmark，或 .gmt 路径")
        sp.add_argument("--gene-col", default="gene", dest="gene_col")
        sp.add_argument("--top", type=int, default=15)
        sp.add_argument("--n-perm", type=int, default=1000, dest="n_perm")
        sp.add_argument("--json", action="store_true")
        sp.set_defaults(func=cmd_omics)

    # viz
    v = sub.add_parser("viz", help="出版图表：拼图/桑基/瀑布/网络/热图/雨云/KM")
    vs = v.add_subparsers(dest="action", required=True)
    sp = vs.add_parser("demo", help="生成六张示例图 + 一张拼图（验收环境用）")
    sp.add_argument("--out", default="figures")
    sp.set_defaults(func=cmd_viz)
    sp = vs.add_parser("km", help="KM 曲线 + 风险人数表")
    sp.add_argument("--data", required=True, help="CSV（含时间、事件、分组列）")
    sp.add_argument("--time", required=True)
    sp.add_argument("--event", required=True, help="1=事件，0=删失")
    sp.add_argument("--group", default=None)
    sp.add_argument("--xlabel", default="随访时间")
    sp.add_argument("--out-file", default=None, dest="out_file")
    sp.set_defaults(func=cmd_viz)

    # spectra
    s = sub.add_parser("spectra", help="光谱：预处理/PLSR/色度")
    ss = s.add_subparsers(dest="action", required=True)
    sp = ss.add_parser("pretreat")
    sp.add_argument("--matrix", required=True)
    sp.add_argument("--steps", default="sg,snv")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_spectra)
    sp = ss.add_parser("plsr")
    sp.add_argument("--matrix", required=True)
    sp.add_argument("--y", required=True, help="参考值 CSV（取最后一列）")
    sp.add_argument("--n-comp", type=int, default=5, dest="n_comp")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_spectra)
    sp = ss.add_parser("color")
    sp.add_argument("--rgb", required=True, help="R,G,B[,R,G,B...]")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_spectra)

    # drug
    d = sub.add_parser("drug", help="药物：相似性/网络药理/配伍禁忌/QSAR")
    ds = d.add_subparsers(dest="action", required=True)
    sp = ds.add_parser("similarity")
    sp.add_argument("--smiles", required=True, help="逗号分隔的多个 SMILES")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_drug)
    sp = ds.add_parser("network")
    sp.add_argument("--targets", required=True)
    sp.add_argument("--genes", required=True)
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_drug)
    sp = ds.add_parser("compat")
    sp.add_argument("--herbs", required=True, help="逗号分隔的药味")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_drug)
    sp = ds.add_parser("qsar")
    sp.add_argument("--data", required=True)
    sp.add_argument("--smiles-col", required=True, dest="smiles_col")
    sp.add_argument("--outcome", required=True)
    sp.add_argument("--model", default="logit_np")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_drug)

    # tcm
    t = sub.add_parser("tcm", help="中医客观化：舌象/脉波/证候/体质")
    ts = t.add_subparsers(dest="action", required=True)
    sp = ts.add_parser("tongue")
    sp.add_argument("--image", required=True)
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_tcm)
    sp = ts.add_parser("pulse")
    sp.add_argument("--wave", required=True)
    sp.add_argument("--fs", type=float, default=200.0)
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_tcm)
    sp = ts.add_parser("syndrome")
    sp.add_argument("--data", required=True)
    sp.add_argument("--items", required=True)
    sp.add_argument("--cutoff", type=float, default=60.0)
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_tcm)
    sp = ts.add_parser("constitution")
    sp.add_argument("--data", required=True)
    sp.add_argument("--map", required=True, help="JSON：体质→条目列表")
    sp.add_argument("--cutoff", type=float, default=60.0)
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_tcm)

    # solutions
    s = sub.add_parser("solutions", help="方案编排：模板/方案库/构建/执行/状态")
    ss = s.add_subparsers(dest="action", required=True)

    sp = ss.add_parser("list", help="列出 5 个通用模板")
    sp.set_defaults(func=cmd_solutions)

    sp = ss.add_parser("library", help="列出 19 条内置研究设计（由 42 条原方案去重）")
    sp.add_argument("--task", default=None, help="binary/multiclass/survival/...")
    sp.add_argument("--coverage", default=None, help="full/partial/blocked")
    sp.add_argument("--recipe", default=None, help="按配方过滤")
    sp.add_argument("--modality", default=None, help="radiomics/deep2d/pathology/...")
    sp.set_defaults(func=cmd_solutions)

    sp = ss.add_parser("export", help="把 19 条设计导出成独立文件（每条一个 .plan.json）")
    sp.add_argument("--out", default=None, help="输出目录，默认 solutions/plans")
    sp.set_defaults(func=cmd_solutions)

    sp = ss.add_parser("recipe", help="查看某条方案的执行路径与缺口")
    sp.add_argument("--solution", required=True, help="方案 id，如 sol14")
    sp.set_defaults(func=cmd_solutions)

    sp = ss.add_parser("code", help="生成某条方案的可复制 Python 片段")
    sp.add_argument("--solution", required=True)
    sp.add_argument("--data", default=None)
    _add_col_args(sp)
    sp.set_defaults(func=cmd_solutions)

    sp = ss.add_parser("build", help="生成方案 JSON（模板或方案库）")
    sp.add_argument("--template", default=None, help="模板 id（与 --solution 二选一）")
    sp.add_argument("--solution", default=None, help="方案 id，如 sol14")
    sp.add_argument("--data", default=None)
    sp.add_argument("--out", default=None, help="输出路径；不给则打印到标准输出")
    sp.add_argument("--solution-id", dest="solution_id", default=None)
    _add_col_args(sp)
    sp.set_defaults(func=cmd_solutions)

    sp = ss.add_parser("run", help="执行方案（加 --resume 才跳过已成功步骤）")
    sp.add_argument("--plan", default=None, help="方案 JSON 路径")
    sp.add_argument("--template", default=None)
    sp.add_argument("--solution", default=None)
    sp.add_argument("--data", default=None)
    sp.add_argument("--workdir", default="solution_runs")
    sp.add_argument("--solution-id", dest="solution_id", default=None)
    sp.add_argument("--step", default=None, help="只跑某一步")
    sp.add_argument("--resume", action="store_true", help="跳过已成功步骤（断点续跑）")
    sp.add_argument("--keep-going", dest="keep_going", action="store_true",
                    help="某步失败后继续跑不依赖它的步骤")
    _add_col_args(sp)
    sp.set_defaults(func=cmd_solutions)

    sp = ss.add_parser("status", help="查看各步状态")
    sp.add_argument("--plan", default=None)
    sp.add_argument("--template", default=None)
    sp.add_argument("--solution", default=None)
    sp.add_argument("--data", default=None)
    sp.add_argument("--workdir", default="solution_runs")
    sp.add_argument("--solution-id", dest="solution_id", default=None)
    _add_col_args(sp)
    sp.set_defaults(func=cmd_solutions)

    # tune（调参队列）
    t = sub.add_parser("tune", help="调参队列：批量提交/暂停/续跑/重试/导出")
    ts = t.add_subparsers(dest="action", required=True)
    common = dict(default="tune_queue")

    sp = ts.add_parser("submit", help="提交参数网格（每组合一行）")
    sp.add_argument("--data", required=True)
    sp.add_argument("--outcome", required=True)
    sp.add_argument("--features", required=True, help="特征列，逗号分隔")
    sp.add_argument("--grid", required=True, help='JSON 或 max_iter=20,40;tol=1e-4')
    sp.add_argument("--model", default="logit_np")
    sp.add_argument("--cv", type=int, default=5)
    sp.add_argument("--seed", type=int, default=42)
    sp.add_argument("--metric", default="auc")
    sp.add_argument("--name", default=None)
    sp.add_argument("--root", **common)
    sp.add_argument("--start", action="store_true", help="提交后立即启动")
    sp.add_argument("--wait", action="store_true", help="等待跑完再返回")
    sp.set_defaults(func=cmd_tune)

    sp = ts.add_parser("estimate", help="预估组合数与拟合次数")
    sp.add_argument("--grid", required=True)
    sp.add_argument("--cv", type=int, default=5)
    sp.add_argument("--root", **common)
    sp.set_defaults(func=cmd_tune)

    sp = ts.add_parser("list", help="任务列表")
    sp.add_argument("--status", default=None)
    sp.add_argument("--root", **common)
    sp.set_defaults(func=cmd_tune)

    for name, helptext, waiting in (
        ("status", "查看进度与最优", False),
        ("items", "逐组合明细", False),
        ("best", "最优参数", False),
        ("start", "启动", True),
        ("pause", "暂停（当前组合算完后生效）", False),
        ("resume", "续跑（跳过已完成）", True),
        ("retry", "重试失败项", True),
        ("cancel", "取消", False),
        ("export", "导出结果 CSV", False),
        ("delete", "删除任务", False),
    ):
        sp = ts.add_parser(name, help=helptext)
        sp.add_argument("--job", required=True)
        sp.add_argument("--root", **common)
        if waiting:
            sp.add_argument("--wait", action="store_true", help="等待跑完再返回")
        if name == "retry":
            sp.add_argument("--all", action="store_true", help="全部重跑（含已成功）")
        if name == "export":
            sp.add_argument("--out", default=None)
        sp.set_defaults(func=cmd_tune)

    # theme（配图配色）
    th = sub.add_parser("theme", help="配图配色：列出/导出/预览内置色板")
    ths = th.add_subparsers(dest="action", required=True)
    sp = ths.add_parser("list", help="列出全部色板与色值")
    sp.set_defaults(func=cmd_theme)
    sp = ths.add_parser("export", help="导出某个色板的 hex 列表")
    sp.add_argument("--name", required=True)
    sp.set_defaults(func=cmd_theme)
    sp = ths.add_parser("from-config", help="按配置文件里的 display.colors 切配色")
    sp.add_argument("--path", required=True, help="config.yaml / json 路径")
    sp.add_argument("--save", default=None, help="把当前配色另存为新配置")
    sp.set_defaults(func=cmd_theme)
    sp = ths.add_parser("preview", help="生成色板对照图（挑配色用）")
    sp.add_argument("--out", default=None)
    sp.set_defaults(func=cmd_theme)

    # serve
    sv = sub.add_parser("serve", help="启动本地 HTTP 服务（默认仅本机）")
    sv.add_argument("--host", default="127.0.0.1")
    sv.add_argument("--port", type=int, default=8848)
    sv.add_argument("--data", default="server_data", help="方案与运行记录目录")
    sv.add_argument("--static", default=None, help="前端静态目录（可选）")
    sv.set_defaults(func=cmd_serve)
