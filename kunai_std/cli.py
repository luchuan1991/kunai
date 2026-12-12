"""命令行入口：``python -m kunai_std <能力线> <动作> [参数]``。

设计目标：**门诊场景下 30 秒能跑完**。医生不需要记 Python API，只需要：

    kunai-std list                                  # 看能做什么
    kunai-std stats table1 --data 数据.csv --by 分组
    kunai-std ml train --data 数据.csv --outcome 结局 --features 年龄,性别,BMI
    kunai-std llm ask "总结这份病历的转归"

所有命令都会打印 run 目录，产物在 ``<out>/runs/<run_id>/``（tables/figures/summary.md）。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

import kunai_std as ks


def _split(v: str | None) -> list[str] | None:
    if not v:
        return None
    return [x.strip() for x in v.replace("，", ",").split(",") if x.strip()]


def _nums(v: str | None) -> list[float] | None:
    if not v:
        return None
    return [float(x) for x in v.replace("，", ",").split(",") if x.strip()]


def _show(res, as_json: bool = False) -> int:
    if as_json:
        payload = {
            "run_id": res.run.run_id, "name": res.name,
            "metrics": res.metrics, "run_dir": str(res.run.dir),
            "warnings": res.warnings,
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2, default=str))
    else:
        print(res)
        print(f"  产物目录：{res.run.dir}")
        if res.warnings:
            for w in res.warnings:
                print(f"  ! {w}")
    return 0


# ---------------------------------------------------------------------------
def cmd_list(args) -> int:
    rows = ks.summary()
    line_cn = ks.LINES
    cur = None
    for r in rows:
        if r["line"] != cur:
            cur = r["line"]
            print(f"\n【{line_cn[cur]}】")
        mark = "✓" if r["ready"] else "·"
        print(f" {mark} {r['name']:<12} {r['desc']}" + ("" if r["ready"] else f"（{r['detail']}）"))
    print("\n用法：python -m kunai_std <能力线> <动作> --help")
    return 0


def cmd_doctor(args) -> int:
    info = ks.doctor()
    print(f"kunai_std {info['version']}")
    print("依赖：")
    for k, v in info["deps"].items():
        print(f"  {'OK ' if v else '-- '} {k:<12} {v or '未安装'}")
    print("设备：")
    for k, v in info["device"].items():
        print(f"  {k}: {v}")
    print("各线就绪度：")
    for k, v in info["lines"].items():
        print(f"  {k}: {v}")
    r = info.get("r", {})
    print("R 引擎（survey/mice/cmprsk/WeightIt/lavaan/lme4）：")
    print(f"  {'OK ' if r.get('available') else '-- '}{r.get('version') or '未安装'}")
    if r.get("available"):
        pk = ", ".join(k for k, v in (r.get("packages") or {}).items() if v) or "无"
        print(f"  可用包：{pk}")
    else:
        print(f"  {r.get('hint', '')}")
    return 0


def cmd_cite(args) -> int:
    from kunai_std.core.citation import cite_json, cite_text

    lang, style, run_id = args.lang, args.style, args.run_id
    if args.format == "bibtex":
        print(ks.bibtex())
        return 0
    if args.format == "json":
        print(json.dumps(cite_json(run_id, args.modules), ensure_ascii=False, indent=2))
        return 0
    if args.format == "md":
        print(ks.citation_block(run_id, args.modules))
        return 0
    if lang == "both":
        print("【中文】")
        print(cite_text("zh", style, run_id, args.modules))
        print("\n【English】")
        print(cite_text("en", style, run_id, args.modules))
        return 0
    print(cite_text(lang, style, run_id, args.modules))
    return 0


def cmd_stats(args) -> int:
    if getattr(args, "lang", "zh") == "en":
        ks.set_language("en")
    from kunai_std.stats import (
        adjust_covariates,
        agreement,
        batch_compare,
        calibration_binary,
        change_analysis,
        cluster_analysis,
        compare_groups,
        compare_sets,
        competing_ph,
        competing_risk,
        corr_matrix,
        cox_adjusted,
        cox_counting,
        cox_prediction_flow,
        cox_regression,
        cox_stratified,
        cox_timevarying,
        cox_zph,
        dataops,
        describe_data,
        detect_outliers,
        diagnostic_test,
        discriminant_analysis,
        factor_analysis,
        fit_cox_prediction,
        fit_logistic_prediction,
        forest_plot,
        hypothesis_test,
        impute_and_pool,
        km_analysis,
        life_table,
        linear_adjusted,
        linear_trend,
        logistic_adjusted,
        logistic_regression,
        logit,
        mediation_analysis,
        merge_datasets,
        meta_analysis,
        meta_bias,
        meta_sensitivity,
        missing_report,
        mixed_model,
        multi_model_strategy,
        multi_proportion_test,
        multi_rank_test,
        nelson_aalen,
        network_meta,
        nomogram,
        nomogram_cox,
        nomogram_ex,
        nri_idi,
        ols,
        one_proportion_ci,
        pca_analysis,
        penalized_regression,
        poisson_regression,
        prediction_flow,
        prediction_model,
        prepost_analysis,
        psm,
        psm_analysis,
        psm_km,
        psm_regression,
        psm_survival,
        quant_compare,
        r_cfa_ordinal,
        r_clpm,
        r_finegray,
        r_glmm,
        r_iptw,
        r_lmm_kr,
        r_measurement_invariance,
        r_mice_pool,
        r_survey_describe,
        r_survey_glm,
        rate_standardization,
        rcs_analysis,
        reliability,
        sample_size,
        scatter_correlation,
        split_dataset,
        subgroup_analysis,
        survey_describe,
        survey_regression,
        survival_analysis,
        survival_prediction,
        table1,
        three_line_table,
        threshold_analysis,
        train_screen,
        trajectory_lcga,
        two_proportion_test,
        uni_multivar,
        validate_cox_prediction,
        validate_prediction,
        variable_selection,
        viz,
    )

    a = args.action
    if a == "table1":
        df = ks.read_table(args.data)
        return _show(table1(df, by=args.by, vars=_split(args.vars)), args.json)
    if a == "batch":
        df = ks.read_table(args.data)
        return _show(batch_compare(
            df, by=args.by, vars=_split(args.vars),
            normal=_split(args.normal), skewed=_split(args.skewed),
            categorical=_split(args.categorical), percent=args.percent,
            missing=args.missing, digits=args.digits, p_value=not args.no_p,
            export=_split(args.export),
        ), args.json)
    if a == "compare":
        df = ks.read_table(args.data)
        return _show(compare_groups(df, by=args.by, vars=_split(args.vars)), args.json)
    if a == "quant":
        df = ks.read_table(args.data)
        return _show(quant_compare(
            df, vars=_split(args.vars) or [], group=args.group,
            normality=args.normality, digits=args.digits, p_value=not args.no_p,
            missing=not args.no_missing, export=_split(args.export),
            report=args.report,
        ), args.json)
    if a == "uni":
        df = ks.read_table(args.data)
        return _show(uni_multivar(
            df, y=args.y, candidates=_split(args.candidates) or [],
            family=args.family, time=args.time, event=args.event,
            p_enter=args.p_enter, forced=_split(args.forced),
            categorical=_split(args.categorical), max_terms=args.max_terms,
            stepwise=args.stepwise, p_step=args.p_step, digits=args.digits,
            plot=not args.no_plot, export=_split(args.export),
            r_code=not args.no_r,
        ), args.json)
    if a == "psmflow":
        df = ks.read_table(args.data)
        return _show(psm_analysis(
            df, treat=args.treat, covariates=_split(args.covariates) or [],
            normal=_split(args.normal), skewed=_split(args.skewed),
            categorical=_split(args.categorical), digits=args.digits,
            caliper=args.caliper, ratio=args.ratio, export=_split(args.export),
        ), args.json)
    if a == "psmreg":
        df = ks.read_table(args.data)
        return _show(psm_regression(
            df, y=args.y, xs=_split(args.xs) or [], kind=args.kind,
            categorical=_split(args.categorical), pair=args.pair,
            p_enter=args.p_enter, digits=args.digits,
            plot=not args.no_plot, export=_split(args.export),
        ), args.json)
    if a == "psmsurv":
        df = ks.read_table(args.data)
        return _show(psm_survival(
            df, time=args.time, event=args.event, xs=_split(args.xs) or [],
            kind=args.kind, categorical=_split(args.categorical), pair=args.pair,
            p_enter=args.p_enter, digits=args.digits,
            plot=not args.no_plot, export=_split(args.export),
        ), args.json)
    if a == "psmkm":
        df = ks.read_table(args.data)
        return _show(psm_km(
            df, time=args.time, event=args.event, treat=args.treat,
            covariates=_split(args.covariates) or [], dataset=args.dataset,
            caliper=args.caliper, ratio=args.ratio,
            median_method=args.median_method, plot=not args.no_plot,
            dpi=args.dpi, fmt=args.fmt,
        ), args.json)
    if a == "zph":
        df = ks.read_table(args.data)
        return _show(cox_zph(
            df, time=args.time, event=args.event, xs=_split(args.xs) or [],
            transform=args.transform, categorical=_split(args.categorical),
            digits=args.digits, plot=not args.no_plot, export=_split(args.export),
        ), args.json)
    if a == "cox_tv":
        df = ks.read_table(args.data)
        return _show(cox_timevarying(
            df, time=args.time, event=args.event, xs=_split(args.xs) or [],
            tt=args.tt, categorical=_split(args.categorical),
            digits=args.digits, plot=not args.no_plot, export=_split(args.export),
        ), args.json)
    if a == "cox_count":
        df = ks.read_table(args.data)
        return _show(cox_counting(
            df, start=args.start, stop=args.stop, event=args.event,
            xs=_split(args.xs) or [], categorical=_split(args.categorical),
            id_col=args.id, digits=args.digits, export=_split(args.export),
        ), args.json)
    if a == "strata":
        df = ks.read_table(args.data)
        return _show(cox_stratified(
            df, time=args.time, event=args.event, xs=_split(args.xs) or [],
            strata=args.strata, categorical=_split(args.categorical),
            digits=args.digits, export=_split(args.export),
        ), args.json)
    if a == "km":
        df = ks.read_table(args.data)
        return _show(km_analysis(
            df, time=args.time, event=args.event, group=args.group,
            median_method=args.median_method, alpha=args.alpha,
            conf_int=not args.no_ci, censor=not args.no_censor,
            p_value=not args.no_p, risk_table=not args.no_risk,
            xlabel=args.xlabel, ylabel=args.ylabel or "生存概率",
            title=args.title, fmt=args.fmt, dpi=args.dpi,
            breaks=args.breaks, export=_split(args.export),
            plot=not args.no_plot,
        ), args.json)
    if a == "cox":
        df = ks.read_table(args.data)
        return _show(cox_regression(
            df, time=args.time, event=args.event,
            candidates=_split(args.candidates) or [],
            p_enter=args.p_enter, stepwise=args.stepwise, p_step=args.p_step,
            categorical=_split(args.categorical), digits=args.digits,
            plot=not args.no_plot, export=_split(args.export), r_code=not args.no_r,
        ), args.json)
    if a == "adjust":
        df = ks.read_table(args.data)
        return _show(adjust_covariates(
            df, y=args.y, exposure=args.exposure, covariates=_split(args.covariates) or [],
            family=args.family, categorical=_split(args.categorical),
            time=args.time, event=args.event, digits=args.digits,
            plot=not args.no_plot, export=_split(args.export), r_code=not args.no_r,
        ), args.json)
    if a == "logistic":
        df = ks.read_table(args.data)
        return _show(logistic_regression(
            df, y=args.y, candidates=_split(args.candidates) or [],
            regression_type=args.type, categorical=_split(args.categorical),
            p_enter=args.p_enter, stepwise=args.stepwise, p_step=args.p_step,
            digits=args.digits, plot=not args.no_plot, export=_split(args.export),
            r_code=not args.no_r,
        ), args.json)
    if a == "multimodel":
        df = ks.read_table(args.data)
        sets = [[c for c in seg.split(",") if c.strip()]
                for seg in (args.models or "").split(";") if seg.strip()]
        if not sets:
            raise SystemExit("--models 需给至少一组协变量，如 \"年龄,性别;年龄,性别,BMI\"")
        return _show(multi_model_strategy(
            df, y=args.y, exposure=args.exposure, models=sets,
            family=args.family, categorical=_split(args.categorical),
            time=args.time, event=args.event, digits=args.digits,
            plot=not args.no_plot, export=_split(args.export), r_code=not args.no_r,
        ), args.json)
    if a == "prepost":
        df = ks.read_table(args.data)
        return _show(prepost_analysis(
            df, baseline=_split(args.baseline) or [], followup=_split(args.followup) or [],
            group=args.group, normality=args.normality, posthoc=args.posthoc,
            transpose=args.transpose, digits=args.digits, alpha=args.alpha,
            plot=not args.no_plot, export=_split(args.export),
        ), args.json)
    if a == "scatter":
        df = ks.read_table(args.data)
        return _show(scatter_correlation(
            df, x=args.x, y=args.y, method=args.method,
            compute_r=not args.no_r, trend=not args.no_trend,
            point_color=args.point_color, line_color=args.line_color,
            band_color=args.band_color, dpi=args.dpi, fmt=args.fmt,
        ), args.json)
    if a == "forest":
        df = ks.read_table(args.data)
        rows = []
        for _, r in df.iterrows():
            try:
                rows.append({"label": str(r[args.label]), "est": float(r["est"]),
                             "lo": float(r["lo"]), "hi": float(r["hi"]),
                             "p": float(r["p"]) if "p" in df.columns else None})
            except (TypeError, ValueError):
                continue
        if not rows:
            raise SystemExit("表里缺 est/lo/hi 列或数值无法解析")
        fig = forest_plot(rows, unit=args.unit, title=args.title,
                          xlabel=args.xlabel, log_scale=args.log,
                          sort=args.sort, digits=args.digits, fmt=args.fmt,
                          dpi=args.dpi, point_color=args.point_color,
                          ci_color=args.ci_color, marker_size=args.marker_size)
        out = Path(args.out or f"forest.{args.fmt}")
        out.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(out, dpi=args.dpi, bbox_inches="tight")
        print(f"已写出 {out}")
        return 0
    if a == "survey":
        df = ks.read_table(args.data)
        from kunai_std.rbridge import r_status

        use_r = args.engine == "r" or (args.engine == "auto" and r_status().available)
        if use_r:
            if args.y:
                return _show(r_survey_glm(
                    df, y=args.y, xs=_split(args.xs) or [], weight=args.weight,
                    strata=args.strata, psu=args.psu, family=args.family,
                    fallback=(args.engine == "auto"),
                ), args.json)
            return _show(r_survey_describe(
                df, vars=_split(args.vars) or [], weight=args.weight,
                strata=args.strata, psu=args.psu, by=args.by,
                fallback=(args.engine == "auto"),
            ), args.json)
        if args.y:
            return _show(survey_regression(
                df, y=args.y, xs=_split(args.xs) or [], weight=args.weight,
                strata=args.strata, psu=args.psu, family=args.family,
            ), args.json)
        return _show(survey_describe(
            df, vars=_split(args.vars) or [], weight=args.weight,
            strata=args.strata, psu=args.psu, by=args.by,
        ), args.json)
    if a == "radv":
        import inspect

        df = ks.read_table(args.data)
        params = json.loads(args.params) if args.params else {}
        table = {
            "survey_mean": r_survey_describe, "survey_glm": r_survey_glm,
            "mice": r_mice_pool, "finegray": r_finegray, "iptw": r_iptw,
            "cfa": r_cfa_ordinal, "invariance": r_measurement_invariance,
            "clpm": r_clpm, "glmm": r_glmm, "lmm_kr": r_lmm_kr,
        }
        if args.radv_action not in table:
            raise SystemExit(f"radv 动作只能是 {list(table)}")
        fn = table[args.radv_action]
        sig = inspect.signature(fn)
        params = {k: v for k, v in params.items() if k in sig.parameters}
        if args.fallback and "fallback" in sig.parameters:
            params["fallback"] = True
        return _show(fn(df, **params), args.json)
    if a == "mixed":
        df = ks.read_table(args.data)
        return _show(mixed_model(
            df, y=args.y, fixed=_split(args.fixed) or [], group=args.group,
            slope=args.slope, reml=not args.ml,
        ), args.json)
    if a == "describe":
        df = ks.read_table(args.data)
        kinds = tuple(_split(args.plots) or ("hist", "box", "qq"))
        return _show(describe_data(df, vars=_split(args.vars), plot=not args.no_plot,
                                   by=args.by, plots=kinds, n_sim=args.n_sim), args.json)
    if a == "three_line":
        df = ks.read_table(args.data)
        src = args.source
        if src == "table1":
            base = table1(df, by=args.by, vars=_split(args.vars))
        elif src == "batch":
            base = batch_compare(df, by=args.by, vars=_split(args.vars))
        elif src == "describe":
            base = describe_data(df, vars=_split(args.vars), plot=False)
        else:
            base = compare_groups(df, by=args.by, vars=_split(args.vars))
        return _show(three_line_table(base, title=args.title, note=args.note), args.json)
    if a == "merge":
        paths = _split(args.inputs) or []
        names = _split(args.names) or [Path(x).stem for x in paths]
        frames = {n: ks.read_table(x) for n, x in zip(names, paths, strict=False)}
        return _show(merge_datasets(frames, on=_split(args.keys), how=args.how,
                                    dedup_on=_split(args.dedup), keep=args.keep), args.json)
    if a == "test":
        df = ks.read_table(args.data) if args.data else None
        return _show(hypothesis_test(
            df, kind=args.kind, y=args.y, group=args.group, x=args.x,
            before=args.before, after=args.after, mu=args.mu, method=args.method,
            alpha=args.alpha, alternative=args.alternative, digits=args.digits,
            equal_var=args.equal_var, exact=args.exact, strata=args.strata,
            margin=args.margin, posthoc_method=args.posthoc, p_adjust=args.adjust,
            export=_split(args.export),
        ), args.json)
    if a == "prop":
        df = ks.read_table(args.data) if args.data else None
        if args.kind == "one":
            return _show(one_proportion_ci(
                df, var=args.var, vars=_split(args.vars), level=args.level,
                successes=args.successes, n=args.n,
                method=args.method, alpha=args.alpha, digits=args.digits,
                alternative=args.alternative, export=_split(args.export),
            ), args.json)
        if args.kind == "two":
            return _show(two_proportion_test(
                df, group=args.group, outcome=args.outcome, positive=args.positive,
                alpha=args.alpha, digits=args.digits, analysis=args.analysis,
                ci_method=args.ci_method, rd_method=args.rd_method,
                correct=not args.no_correct, export=_split(args.export),
            ), args.json)
        return _show(multi_proportion_test(
            df, group=args.group, outcome=args.outcome, alpha=args.alpha,
            digits=args.digits, ci_method=args.ci_method,
            posthoc_method=args.posthoc_method, posthoc=not args.no_posthoc,
            analysis=args.analysis, export=_split(args.export),
        ), args.json)
    if a == "rank":
        df = ks.read_table(args.data)
        return _show(multi_rank_test(
            df, vars=_split(args.vars) or [], group=args.group,
            posthoc_method=args.posthoc_method, p_adjust=args.adjust,
            digits=args.digits, alpha=args.alpha, explore=not args.no_explore,
            plots=not args.no_plot, export=_split(args.export),
        ), args.json)
    if a == "change":
        df = ks.read_table(args.data)
        return _show(change_analysis(df, group=args.group, baseline=_split(args.baseline),
                                     endpoint=_split(args.endpoint), responder=args.responder,
                                     better=args.better, covariates=_split(args.covariates)),
                     args.json)
    if a == "corr":
        df = ks.read_table(args.data)
        return _show(corr_matrix(df, cols=_split(args.cols), method=args.method), args.json)
    if a == "ols":
        df = ks.read_table(args.data)
        return _show(ols(df, y=args.y, xs=_split(args.xs) or [],
                         categorical=_split(args.categorical)), args.json)
    if a == "logit":
        df = ks.read_table(args.data)
        return _show(logit(df, y=args.y, xs=_split(args.xs) or [],
                           categorical=_split(args.categorical)), args.json)
    if a in {"linear_adjust", "logistic_adjust", "cox_adjust"}:
        df = ks.read_table(args.data)
        conf = _split(args.confounders)
        if a == "linear_adjust":
            return _show(linear_adjusted(df, y=args.y, exposure=args.exposure,
                                         confounders=conf), args.json)
        if a == "logistic_adjust":
            return _show(logistic_adjusted(df, y=args.y, exposure=args.exposure,
                                           confounders=conf), args.json)
        return _show(cox_adjusted(df, time=args.time, event=args.event,
                                  exposure=args.exposure, confounders=conf), args.json)
    if a == "survival":
        df = ks.read_table(args.data)
        return _show(survival_analysis(df, time=args.time, event=args.event,
                                       group=args.group, covariates=_split(args.covariates)),
                     args.json)
    if a == "predict":
        df = ks.read_table(args.data)
        return _show(prediction_model(df[args.y], df[args.prob]), args.json)
    if a == "nomogram":
        df = ks.read_table(args.data)
        return _show(nomogram(df, y=args.y, xs=_split(args.xs) or [],
                              categorical=_split(args.categorical)), args.json)
    if a == "psm":
        df = ks.read_table(args.data)
        return _show(psm(df, treat=args.treat, covariates=_split(args.covariates) or []), args.json)
    if a == "subgroup":
        df = ks.read_table(args.data)
        return _show(subgroup_analysis(df, outcome=args.outcome, exposure=args.exposure,
                                       subgroups=_split(args.subgroups) or [],
                                       family=args.family, time=args.time, event=args.event,
                                       adjust=_split(args.adjust)), args.json)
    if a == "trend":
        df = ks.read_table(args.data)
        if args.mode == "trend":
            return _show(linear_trend(df, outcome=args.outcome, exposure=args.exposure,
                                      family=args.family, covariates=_split(args.covariates),
                                      time=args.time, event=args.event), args.json)
        return _show(rcs_analysis(df, outcome=args.outcome, exposure=args.exposure,
                                  family=args.family, knots=args.knots, ref=args.ref,
                                  covariates=_split(args.covariates),
                                  time=args.time, event=args.event), args.json)
    if a == "threshold":
        df = ks.read_table(args.data)
        return _show(threshold_analysis(df, outcome=args.outcome, exposure=args.exposure,
                                        family=args.family, covariates=_split(args.covariates),
                                        time=args.time, event=args.event,
                                        n_boot=args.n_boot), args.json)
    if a == "mediation":
        df = ks.read_table(args.data)
        return _show(mediation_analysis(df, exposure=args.exposure, mediator=args.mediator,
                                        outcome=args.outcome, covariates=_split(args.covariates),
                                        family=args.family, n_boot=args.n_boot), args.json)
    if a == "metabias":
        df = ks.read_table(args.data)
        return _show(meta_bias(df, study=args.study, effect=args.effect, se=args.se,
                               measure=args.measure, model=args.model,
                               plot=not args.no_plot), args.json)
    if a == "metasens":
        df = ks.read_table(args.data)
        return _show(meta_sensitivity(df, study=args.study, effect=args.effect, se=args.se,
                                      measure=args.measure, model=args.model,
                                      subgroup=args.subgroup, plot=not args.no_plot),
                     args.json)
    if a == "samplesize":
        kind = args.kind
        params = json.loads(args.params) if args.params else {}
        return _show(sample_size(kind, **params), args.json)
    if a == "standardize":
        df = ks.read_table(args.data)
        std_pop = json.loads(args.std_pop) if args.std_pop else None
        return _show(rate_standardization(df, cases=args.cases, population=args.population,
                                          strata=args.strata, group=args.group,
                                          year=getattr(args, "year", None),
                                          std_pop=std_pop, per=args.per,
                                          method=args.method), args.json)
    if a == "reliability":
        df = ks.read_table(args.data)
        structure = json.loads(args.cfa_structure) if args.cfa_structure else None
        return _show(reliability(
            df, items=_split(args.items) or [], raters=_split(args.raters),
            reverse=_split(args.reverse), scale_min=args.scale_min, scale_max=args.scale_max,
            n_factors=args.factors, rotation=args.rotation,
            cfa_factors=args.cfa_factors, cfa_structure=structure,
            plot=not args.no_plot, export_code=not args.no_code,
        ), args.json)
    if a == "meta":
        df = ks.read_table(args.data)
        return _show(meta_analysis(df, measure=args.measure, model=args.model), args.json)
    if a == "calibration":
        df = ks.read_table(args.data)
        return _show(calibration_binary(df[args.y], df[args.prob], g=args.groups), args.json)
    if a == "nri":
        df = ks.read_table(args.data)
        cuts = [float(x) for x in (args.cuts or "").split(",") if x.strip()]
        if args.time:
            return _show(nri_idi(y=df[args.y] if args.y else None, p_old=df[args.p_old],
                                 p_new=df[args.p_new], time=df[args.time],
                                 event=df[args.event], t0=args.t0, cuts=cuts or None,
                                 n_boot=args.n_boot), args.json)
        return _show(nri_idi(y=df[args.y], p_old=df[args.p_old], p_new=df[args.p_new],
                             cuts=cuts or None, n_boot=args.n_boot), args.json)
    if a == "competing":
        df = ks.read_table(args.data)
        return _show(competing_risk(df, time=args.time, status=args.status, group=args.group,
                                    covariates=_split(args.covariates), cause=args.cause,
                                    horizon=args.horizon, n_boot=args.n_boot,
                                    n_perm=args.n_perm, engine=args.engine), args.json)
    if a == "cgph":
        df = ks.read_table(args.data)
        return _show(competing_ph(df, time=args.time, event=args.event,
                                  xs=_split(args.xs) or [], cause=args.cause,
                                  transform=args.transform, categorical=_split(args.categorical),
                                  digits=args.digits, alpha=args.alpha,
                                  plot=not args.no_plot), args.json)
    if a == "surveval":
        df = ks.read_table(args.data)
        return _show(survival_prediction(df[args.time], df[args.event], df[args.risk],
                                         horizon=args.horizon, n_boot=args.n_boot), args.json)
    if a == "nomogram_ex":
        df = ks.read_table(args.data)
        if args.time and args.event:
            return _show(nomogram_cox(df, time=args.time, event=args.event,
                                      xs=_split(args.xs) or [],
                                      categorical=_split(args.categorical)), args.json)
        if not args.y:
            raise SystemExit("nomogram_ex 需要 --y（二分类结局）")
        return _show(nomogram_ex(df, y=args.y, xs=_split(args.xs) or [],
                                 categorical=_split(args.categorical)), args.json)
    if a == "splitdata":
        df = ks.read_table(args.data)
        return _show(split_dataset(
            df, ratio=args.ratio, seed=args.seed, strata=_split(args.strata),
            split_col=args.split_col, labels=args.labels, outcome=args.outcome,
        ), args.json)
    if a == "setscmp":
        df = ks.read_table(args.data)
        return _show(compare_sets(df, split_col=args.split_col,
                                  vars=_split(args.vars),
                                  nonnormal=_split(args.nonnormal)), args.json)
    if a == "screen":
        df = ks.read_table(args.data)
        return _show(train_screen(
            df, y=args.y, xs=_split(args.xs) or [], p_enter=args.p_enter,
            categorical=_split(args.categorical), stepwise=args.stepwise,
        ), args.json)
    if a == "predfit":
        df = ks.read_table(args.data)
        return _show(fit_logistic_prediction(
            df, y=args.y, xs=_split(args.xs) or [], categorical=_split(args.categorical),
            digits=args.digits, plot=not args.no_plot, export=_split(args.export),
        ), args.json)
    if a == "predval":
        tr = ks.read_table(args.train)
        va = ks.read_table(args.valid)
        return _show(validate_prediction(
            tr, va, y=args.y, xs=_split(args.xs) or [], categorical=_split(args.categorical),
            digits=args.digits, n_bins=args.n_bins, plot=not args.no_plot,
        ), args.json)
    if a == "predflow":
        df = ks.read_table(args.data)
        return _show(prediction_flow(
            df, y=args.y, xs=_split(args.xs) or [], ratio=args.ratio,
            test_ratio=args.test_ratio, seed=args.seed,
            strata=_split(args.strata), split_col=args.split_col, p_enter=args.p_enter,
            stepwise=args.stepwise, categorical=_split(args.categorical),
            digits=args.digits, n_bins=args.n_bins, export=_split(args.export),
        ), args.json)
    if a == "nma":
        df = ks.read_table(args.data)
        return _show(network_meta(
            df, study=args.study, treat1=args.treat1, treat2=args.treat2,
            effect=args.effect, se=args.se, measure=args.measure,
            reference=args.reference, model=args.model,
            node_split=not args.no_node_split, plot=not args.no_plot,
        ), args.json)
    if a == "trajectory":
        df = ks.read_table(args.data)
        ks_ = [int(x) for x in str(args.k).replace("，", ",").split(",") if x.strip()]
        return _show(trajectory_lcga(
            df, y=args.y, time=args.time, subject=args.subject,
            k_range=(min(ks_), max(ks_)), degree=args.degree,
            seed=args.seed, plot=not args.no_plot,
        ), args.json)
    if a == "coxfit":
        df = ks.read_table(args.data)
        return _show(fit_cox_prediction(
            df, time=args.time, event=args.event, xs=_split(args.xs) or [],
            categorical=_split(args.categorical), times=_nums(args.times),
            digits=args.digits, plot=not args.no_plot, export=_split(args.export),
        ), args.json)
    if a == "coxval":
        tr = ks.read_table(args.train)
        va = ks.read_table(args.valid)
        return _show(validate_cox_prediction(
            tr, va, time=args.time, event=args.event, xs=_split(args.xs) or [],
            categorical=_split(args.categorical), times=_nums(args.times),
            n_boot=args.n_boot, digits=args.digits, plot=not args.no_plot,
        ), args.json)
    if a == "coxflow":
        df = ks.read_table(args.data)
        return _show(cox_prediction_flow(
            df, time=args.time, event=args.event, xs=_split(args.xs) or [],
            ratio=args.ratio, test_ratio=args.test_ratio, seed=args.seed, strata=_split(args.strata),
            split_col=args.split_col, p_enter=args.p_enter, stepwise=args.stepwise,
            categorical=_split(args.categorical), times=_nums(args.times),
            n_boot=args.n_boot, digits=args.digits, export=_split(args.export),
        ), args.json)
    if a == "penalized":
        df = ks.read_table(args.data)
        return _show(penalized_regression(df, y=args.y, xs=_split(args.xs) or [],
                                          family=args.family, alpha=args.alpha,
                                          time=args.time, event=args.event, cv=args.cv,
                                          categorical=_split(args.categorical),
                                          engine=args.engine), args.json)
    if a == "vselect":
        df = ks.read_table(args.data)
        return _show(variable_selection(df, y=args.y, xs=_split(args.xs) or [],
                                        family=args.family, time=args.time, event=args.event,
                                        force_in=_split(args.force_in), p_enter=args.p_enter,
                                        max_missing=args.max_missing,
                                        direction=args.direction,
                                        categorical=_split(args.categorical)), args.json)
    if a == "poisson":
        df = ks.read_table(args.data)
        return _show(poisson_regression(df, y=args.y, xs=_split(args.xs) or [],
                                        offset=args.offset, family=args.family,
                                        categorical=_split(args.categorical)), args.json)
    if a == "cluster":
        df = ks.read_table(args.data)
        return _show(cluster_analysis(df, vars=_split(args.vars) or [], method=args.method,
                                      k=args.k, k_range=(args.k_min, args.k_max),
                                      label=args.label), args.json)
    if a == "discriminant":
        df = ks.read_table(args.data)
        cv = args.cv if args.cv == "loo" else int(args.cv)
        return _show(discriminant_analysis(df, y=args.y, xs=_split(args.xs) or [],
                                           method=args.method, cv=cv,
                                           categorical=_split(args.categorical)), args.json)
    if a == "pca":
        df = ks.read_table(args.data)
        vars_ = _split(args.vars) or []
        if args.mode == "fa":
            return _show(factor_analysis(df, vars_, n_factors=args.n,
                                         rotate=args.rotate), args.json)
        return _show(pca_analysis(df, vars_, n_components=args.n), args.json)
    if a == "diagnostic":
        df = ks.read_table(args.data)
        return _show(diagnostic_test(df, gold=args.gold, test=args.test, cutoff=args.cutoff,
                                     rule=args.rule, direction=args.direction), args.json)
    if a == "agreement":
        df = ks.read_table(args.data)
        return _show(agreement(df[args.test1], df[args.test2]), args.json)
    if a == "missing":
        df = ks.read_table(args.data)
        if args.mode == "outlier":
            return _show(detect_outliers(df, _split(args.vars) or list(df.columns),
                                         method=args.method), args.json)
        if args.mode == "impute":
            return _show(impute_and_pool(df, y=args.y, xs=_split(args.xs) or [],
                                         m=args.m, max_iter=args.max_iter,
                                         method="pmm" if args.method == "pmm" else "norm",
                                         family=args.family, engine=args.engine), args.json)
        return _show(missing_report(df, _split(args.vars)), args.json)
    if a == "dataops":
        df = ks.read_table(args.data)
        bins = [float(x) for x in args.bins.split(",")] if args.bins else None
        return _show(dataops(df, action=args.op, col=args.col, by=args.by,
                             vars=_split(args.vars), id_vars=_split(args.id_vars),
                             names_from=args.names_from, values_from=args.values_from,
                             percent=args.percent, bins=bins,
                             labels=_split(args.labels), method=args.method,
                             expr=args.expr), args.json)
    if a == "viz":
        df = ks.read_table(args.data)
        return _show(viz(df, kind=args.kind, x=args.x, y=args.y, by=args.by,
                         vars=_split(args.vars), fit=not args.no_fit), args.json)
    if a == "lifetable":
        from kunai_std.core.result import Result

        df = ks.read_table(args.data)
        res = Result.create("寿命表与累积风险")
        res.add_table("life_table", life_table(df[args.time], df[args.event]))
        res.add_table("nelson_aalen", nelson_aalen(df[args.time], df[args.event]))
        res.save()
        return _show(res, args.json)
    raise SystemExit(f"未知 stats 动作：{args.action}")


def cmd_ml(args) -> int:
    from kunai_std.ml import (
        explain_model,
        select_features,
        split_cohort,
        train_classifier,
        train_multiple,
    )

    df = ks.read_table(args.data)
    feats = _split(args.features) or []
    if args.action == "split":
        parts = split_cohort(df, outcome=args.outcome, test_size=args.test_size,
                             by_center=args.by_center, test_center=args.test_center)
        for k, v in parts.items():
            print(f"{k}: {0 if v is None else len(v)} 例")
        return 0
    if args.action == "select":
        return _show(select_features(df, outcome=args.outcome, features=feats,
                                     max_features=args.max_features, use_lasso=not args.no_lasso), args.json)
    if args.action == "train":
        return _show(train_classifier(df, outcome=args.outcome, features=feats, model=args.model,
                                      cv=args.cv, by_center=args.by_center,
                                      test_center=args.test_center), args.json)
    if args.action == "compare":
        return _show(train_multiple(df, outcome=args.outcome, features=feats,
                                    models=_split(args.models)), args.json)
    if args.action == "explain":
        return _show(explain_model(df, outcome=args.outcome, features=feats, model=args.model), args.json)
    raise SystemExit(f"未知 ml 动作：{args.action}")


def cmd_dl(args) -> int:
    if args.action == "seg-prepare":
        from kunai_std.dl import prepare_cases

        df = prepare_cases(args.root, slice_margin=args.margin, strict=not args.loose)
        print(df.to_string(index=False))
        print(f"\n共 {len(df)} 例，前景层合计 {int(df['fg_slices'].sum())} 层；"
              f"总层数 {int(df['total_slices'].sum())}，"
              f"前景层占比 {df['fg_slices'].sum() / max(df['total_slices'].sum(), 1):.1%}")
        if args.loose:
            for k in ("only_image", "only_mask"):
                bad = df.attrs.get(k) or []
                if bad:
                    print(f"  未配对（{k}）：{bad[:5]}{' …' if len(bad) > 5 else ''}")
        return 0

    if args.action == "seg-train":
        from kunai_std.dl.segmentation import SegConfig, train_segmenter

        cfg = SegConfig(epochs=args.epochs, batch_size=args.batch_size, lr=args.lr,
                        patch_size=args.patch, base_channels=args.base, depth=args.depth,
                        loss=args.loss, val_fraction=args.val_fraction, device=args.device,
                        patience=args.patience, pos_weight=args.pos_weight)
        return _show(train_segmenter(args.root, cfg=cfg), args.json)

    if args.action == "seg-predict":
        from kunai_std.dl.segmentation import segment_folder

        return _show(segment_folder(args.root, args.ckpt, out_dir=args.out_masks), args.json)

    if args.action == "train":
        from kunai_std.dl import TrainConfig, train_image_classifier

        cfg = TrainConfig(epochs=args.epochs, batch_size=args.batch_size, lr=args.lr,
                          size=args.size, backbone=args.backbone, in_channels=args.in_channels,
                          pretrained=args.pretrained, device=args.device)
        return _show(train_image_classifier(args.data_dir, args.val_dir, cfg), args.json)
    if args.action == "predict":
        from kunai_std.dl import predict_folder

        return _show(predict_folder(args.ckpt, args.data_dir, batch_size=args.batch_size), args.json)
    if args.action == "features":
        from kunai_std.dl import extract_features

        return _show(extract_features(args.data_dir, backbone=args.backbone,
                                      checkpoint=args.ckpt, in_channels=args.in_channels), args.json)
    if args.action == "gradcam":
        from kunai_std.dl import gradcam

        return _show(gradcam(args.ckpt, args.image), args.json)
    raise SystemExit(f"未知 dl 动作：{args.action}")


def cmd_llm(args) -> int:
    if args.action == "ask":
        print(ks.llm.ask(args.question, system=args.system))
        return 0
    if args.action == "rag":
        docs = [Path(p) for p in (args.docs or [])]
        return _show(ks.llm.quick_ask(args.question, docs), args.json)
    if args.action == "guard":
        text = args.text or sys.stdin.read()
        url = args.url or __import__("os").getenv("KUNAI_LLM_BASE_URL")
        verdict = ks.llm.check_outbound(text, url)
        print(json.dumps(verdict, ensure_ascii=False, indent=2))
        if not verdict["ok"]:
            print("\n脱敏后：\n" + ks.llm.redact(text))
        return 0 if verdict["ok"] else 2
    if args.action == "health":
        from kunai_std.llm import LLMClient

        print(json.dumps(LLMClient.from_env().health(), ensure_ascii=False, indent=2))
        return 0
    raise SystemExit(f"未知 llm 动作：{args.action}")


def cmd_kg(args) -> int:
    if args.action == "build":
        return _show(ks.kg.build_graph(args.csv), args.json)
    if args.action == "query":
        return _show(ks.kg.query(args.graph, entity=args.entity, target=args.target,
                                 hops=args.hops), args.json)
    if args.action == "answer":
        return _show(ks.kg.graph_answer(args.graph, args.question, hops=args.hops), args.json)
    if args.action == "cypher":
        p = ks.kg.export_cypher(args.graph, args.out)
        print(f"Cypher 已导出：{p}")
        return 0
    raise SystemExit(f"未知 kg 动作：{args.action}")


def cmd_inventory(args) -> int:
    """kunai 主仓功能清点与迁移对照。"""
    if args.write:
        path = ks.inventory.write_markdown(args.out, args.root)
        print(ks.inventory.summary_text(args.root))
        print(f"对照表：{path}")
        return 0
    cov = ks.inventory.coverage(ks.inventory.scan(args.root))
    print(json.dumps(cov, ensure_ascii=False, indent=2))
    return 0


def cmd_ask(args) -> int:
    """论文类型问答：能写哪类论文、该用哪个入口、哪里有缺口。"""
    from .core.paper_qa import LIMITS, cli_prefix, match_question, matrix, summary, to_markdown

    if args.doc:
        out = Path(args.out) if args.out else Path(__file__).resolve().parent / "docs" / "PAPER_TYPES.md"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(to_markdown(), encoding="utf-8")
        s_ = summary()
        print(f"已生成 {out}")
        print(f"{s_['论文类型总数']} 类：可做 {s_['可做']}、部分可做 {s_['部分可做']}、"
              f"暂不可做 {s_['暂不可做']}；覆盖 {s_['问句总数']} 条常见问法")
        return 0

    if args.matrix:
        df = matrix()
        if args.json:
            print(df.to_json(orient="records", force_ascii=False, indent=2))
        else:
            print(df.to_string(index=False, max_colwidth=40))
        return 0

    if not args.question:
        s_ = summary()
        print("论文类型问答库：")
        print(f"  共 {s_['论文类型总数']} 类 —— 可做 {s_['可做']}、部分可做 {s_['部分可做']}、"
              f"暂不可做 {s_['暂不可做']}")
        print("\n用法：")
        print('  kunai-std ask "我有随访数据想预测并发症"      # 查该用哪个入口')
        print("  kunai-std ask --matrix                          # 论文类型总表")
        print("  kunai-std ask --matrix --json                   # 机器可读")
        print("  kunai-std ask --doc                             # 重新生成 docs/PAPER_TYPES.md")
        print(f"\n暂不可做的类型（共 {len(LIMITS)} 项）：")
        for lim in LIMITS:
            print(f"  - {lim['类型']}：{lim['替代']}")
        return 0

    hits = match_question(args.question, top_k=args.top_k)
    if args.json:
        print(json.dumps(hits, ensure_ascii=False, indent=2))
        return 0
    if not hits:
        print("没匹配到论文类型。用 --matrix 看全部类型，或换个说法（如「预测模型」「竞争风险」）。")
        return 1
    for i, h in enumerate(hits, 1):
        print(f"[{i}] {h['论文类型']}（{h['能否实现']}，匹配度 {h['得分']}）")
        if h["匹配关键词"]:
            print(f"    命中：{'、'.join(h['匹配关键词'])}")
        print(f"    数据前提：{h['数据前提']}")
        print(f"    入口：{h['入口']}")
        if h["命令"] != "—":
            print(f"    命令：{h['命令'].replace('python -m kunai_std', cli_prefix())}")
        if h["注意"]:
            print(f"    注意：{h['注意']}")
        print()
    return 0


def cmd_radiomics(args) -> int:
    """影像组学（HuangSir 迁移）：step0–6 流水线 + 工具箱。"""
    import kunai_std.radiomics as rx

    if args.action == "run":
        cfg = rx.RadiomicsConfig(
            root=args.root, out=args.out, clinical=args.clinical, outcome=args.outcome,
            time=args.time, event=args.event, label=args.label,
            spacing=None if args.no_spacing else tuple(args.spacing),
            normalize=args.normalize, crop_margin=args.crop_margin, bin_width=args.bin_width,
            engine=args.engine, model=args.model, task=args.task,
            max_features=args.max_features, save_preprocessed=args.save_preprocessed,
        )
        return _show(rx.run_pipeline(cfg), args.json)

    if args.action == "extract":
        img = rx.read_nifti(args.image)
        msk = rx.read_nifti(args.mask)
        cfg = rx.ExtractConfig(label=args.label, bin_width=args.bin_width,
                               feature_classes=tuple(args.classes.split(",")))
        feats = rx.extract_case(img, msk, cfg)
        print(json.dumps(feats, ensure_ascii=False, indent=2, default=float))
        if args.out:
            pd.DataFrame([feats]).to_csv(args.out, index=False, encoding="utf-8-sig")
            print(f"\n已写入 {args.out}（{len(feats)} 维）")
        return 0

    if args.action == "convert":
        vol = rx.load_any(args.src)
        out = rx.write_nifti(vol, args.dst, dtype="float32")
        print(f"{args.src} → {out}  shape={vol.shape}  spacing={tuple(round(s,3) for s in vol.spacing)}")
        return 0

    if args.action == "roi":
        img = rx.read_nifti(args.image)
        msk = rx.read_nifti(args.mask)
        rings = tuple(float(x) for x in args.rings.split(",")) if args.rings else (3.0, 5.0)
        regions = rx.multi_region(msk.data, msk.spacing, rings=rings)
        out_dir = Path(args.out or ".")
        out_dir.mkdir(parents=True, exist_ok=True)
        rows = []
        for name, m in regions.items():
            vol = rx.Volume(m.astype("int16"), msk.spacing, msk.origin)
            path = rx.write_nifti(vol, out_dir / f"{name}.nii.gz", dtype="int16")
            rows.append({"区域": name, "体素数": int(m.sum()),
                         "体积mm3": round(float(m.sum()) * img.voxel_volume, 1), "文件": path.name})
        if args.habitat:
            _, stats = rx.habitat_partition(img, regions["tumor"], k=args.habitat)
            for h in stats["habitats"]:
                rows.append({"区域": f"habitat_{h['habitat']}", "体素数": h["n_voxels"],
                             "体积mm3": h["volume_mm3"], "文件": f"占比 {h['fraction']:.1%}"})
        print(pd.DataFrame(rows).to_string(index=False))
        return 0

    if args.action == "texture":
        img = rx.read_nifti(args.image)
        mask = rx.read_nifti(args.mask).data if args.mask else None
        tmap = rx.texture_map(img, mask, kind=args.kind)
        out = rx.write_nifti(tmap, args.out or f"texture_{args.kind}.nii.gz", dtype="float32")
        print(f"纹理图（{args.kind}）→ {out}")
        return 0

    if args.action == "anonymize":
        out = rx.anonymize_file(args.src, args.dst, frac=args.frac)
        print(f"已脱敏 → {out}")
        return 0

    if args.action == "parity":
        path = rx.write_parity(args.out)
        print(rx.summary_text())
        print(f"对照表：{path}")
        return 0

    raise SystemExit(f"未知 radiomics 动作：{args.action}")


def cmd_agent(args) -> int:
    if args.action == "run":
        return _show(ks.agent.run_agent(args.question, max_steps=args.max_steps,
                                        dry_run=args.dry_run,
                                        regime=getattr(args, "regime", None)), args.json)
    if args.action == "plan":
        print(json.dumps(ks.agent.plan(args.question), ensure_ascii=False, indent=2))
        return 0
    if args.action == "skills":
        df = ks.agent.list_skills(keyword=args.keyword)
        if df.empty:
            print("未找到技能（检查 KUNAI_SKILLS_DIR 或 --root）")
            return 1
        print(df.to_string(index=False))
        return 0
    if args.action == "regimes":
        df = pd.DataFrame([
            {"阶段": r.key, "名称": r.name, "目的": r.purpose,
             "工具": ",".join(r.tools), "门禁": ",".join(r.guards) or "-",
             "下一步": r.next or "收尾"}
            for r in (ks.agent.REGIMES[k] for k in ks.agent.REGIME_ORDER)
        ])
        print(df.to_string(index=False))
        return 0
    if args.action == "gate":
        # 只看门禁：产物路径由 --artifact 显式给，避免"猜上一格产物在哪"
        gate = ks.agent.check_advance(args.regime, {"artifact": args.artifact})
        print(json.dumps(gate, ensure_ascii=False, indent=2))
        return 0 if gate["can_advance"] else 2
    if args.action == "mem":
        if args.mem_action == "recall":
            # 记忆检索的价值全在"命中了哪几条"，只打 run 目录等于没输出
            res = ks.agent.recall(args.query, kind=args.kind, top_k=args.top_k)
            df = res.tables.get("memories")
            if args.json:
                payload = [{"类型": r["记忆类型"], "目标": r["目标"], "内容": r["内容"],
                            "得分": r["得分"], "胜率": r["胜率"]}
                           for _, r in (df.iterrows() if df is not None else [])]
                print(json.dumps(payload, ensure_ascii=False, indent=2, default=str))
            elif df is None or df.empty:
                print(f"没有命中历史经验（库容量 {ks.agent.MemoryStore().count()}）")
            else:
                print(df.to_string(index=False, max_colwidth=50))
            return 0
        if args.mem_action == "log":
            return _show(ks.agent.extract_from_trace(args.trace, scope=args.scope,
                                                     strategy=args.strategy), args.json)
        if args.mem_action == "stats":
            store = ks.agent.MemoryStore()
            print(json.dumps(store.count(), ensure_ascii=False))
            print(f"目录：{store.root}")
            return 0
        raise SystemExit(f"未知 mem 动作：{args.mem_action}")
    raise SystemExit(f"未知 agent 动作：{args.action}")


# ---------------------------------------------------------------------------
def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="kunai-std", description="kunai 医学 AI 标准代码库（六线一体）"
    )
    ap.add_argument("--version", action="version", version=f"kunai_std {ks.__version__}")
    sub = ap.add_subparsers(dest="line", required=True)

    p = sub.add_parser("list", help="列出六条能力线与就绪度")
    p.set_defaults(func=cmd_list)

    p = sub.add_parser("doctor", help="依赖与设备自检")
    p.set_defaults(func=cmd_doctor)

    p = sub.add_parser("inventory", help="清点 kunai 主仓功能并生成迁移对照")
    p.add_argument("--root", default=None, help="kunai 仓库根（默认 KUNAI_HOME）")
    p.add_argument("--out", default=None, help="输出 Markdown 路径")
    p.add_argument("--write", action="store_true", help="生成 docs/PARITY_KUNAI.md")
    p.set_defaults(func=cmd_inventory)

    p = sub.add_parser("ask", help="论文类型问答：能做哪些论文、缺口在哪")
    p.add_argument("question", nargs="?", default=None, help="自然语言问题，如「随访数据想预测并发症」")
    p.add_argument("--matrix", action="store_true", help="打印论文类型总表")
    p.add_argument("--doc", action="store_true", help="生成 docs/PAPER_TYPES.md")
    p.add_argument("--out", default=None, help="--doc 的输出路径")
    p.add_argument("--top-k", type=int, default=3, dest="top_k")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_ask)

    p = sub.add_parser("cite", help="生成论文引用（中英文方法学句、BibTeX）")
    p.add_argument("--lang", default="both", choices=["zh", "en", "both"])
    p.add_argument("--style", default="full", choices=["short", "full"])
    p.add_argument("--format", default="text", choices=["text", "md", "bibtex", "json"])
    p.add_argument("--run-id", default=None, dest="run_id", help="本次分析的运行编号")
    p.add_argument("--modules", default=None, help="实际使用的模块，如 临床统计")
    p.set_defaults(func=cmd_cite)

    # ---- stats（对齐 Zstats 22 项）----
    s = sub.add_parser("stats", help="临床统计（22 项）")
    ss = s.add_subparsers(dest="action", required=True)

    def _stats(name: str, help_: str, data: bool = True):
        sp = ss.add_parser(name, help=help_)
        sp.add_argument("--json", action="store_true")
        sp.add_argument("--lang", default="zh", choices=["zh", "en"],
                        help="图表语言：zh=中文核心期刊，en=SCI（图内文字全部英文化）")
        if data:
            sp.add_argument("--data", required=True)
        sp.set_defaults(func=cmd_stats)
        return sp

    sp = _stats("table1", "基线表")
    sp.add_argument("--by", default=None)
    sp.add_argument("--vars", default=None)

    sp = _stats("batch", "分组批量差异性分析")
    sp.add_argument("--by", default=None, help="分组变量（可选）")
    sp.add_argument("--vars", default=None)
    sp.add_argument("--normal", default=None, help="按正态处理的变量（逗号分隔）")
    sp.add_argument("--skewed", default=None, help="按偏态处理的变量")
    sp.add_argument("--categorical", default=None, help="按分类处理的变量")
    sp.add_argument("--percent", default="column", choices=["column", "row", "total"])
    sp.add_argument("--missing", default="report", choices=["report", "exclude", "as_level"])
    sp.add_argument("--digits", type=int, default=2)
    sp.add_argument("--no-p", action="store_true", dest="no_p", help="不计算 P 值")
    sp.add_argument("--export", default=None, help="excel / word / both")

    sp = _stats("compare", "组间比较（batch 的别名）")
    sp.add_argument("--by", required=True)
    sp.add_argument("--vars", default=None)

    sp = _stats("quant", "定量数据批量差异性分析")
    sp.add_argument("--vars", required=True)
    sp.add_argument("--group", default=None)
    sp.add_argument("--normality", default="test", choices=["test", "normal", "skewed"])
    sp.add_argument("--digits", type=int, default=2)
    sp.add_argument("--no-p", action="store_true", dest="no_p")
    sp.add_argument("--no-missing", action="store_true", dest="no_missing")
    sp.add_argument("--report", default="full", choices=["simple", "full"])
    sp.add_argument("--export", default=None, help="excel / word / both")

    sp = _stats("uni", "一键单因素+多因素回归")
    sp.add_argument("--y", default=None)
    sp.add_argument("--candidates", required=True)
    sp.add_argument("--family", default="logistic", choices=["linear", "logistic", "cox"])
    sp.add_argument("--time", default=None)
    sp.add_argument("--event", default=None)
    sp.add_argument("--p-enter", type=float, default=0.1, dest="p_enter")
    sp.add_argument("--no-limit", action="store_const", const=None, dest="p_enter",
                    help="不限制（全部候选变量进入多因素）")
    sp.add_argument("--stepwise", default="none",
                    choices=["none", "forward", "backward", "both", "p"])
    sp.add_argument("--p-step", type=float, default=0.05, dest="p_step")
    sp.add_argument("--digits", type=int, default=3)
    sp.add_argument("--no-plot", action="store_true", dest="no_plot")
    sp.add_argument("--no-r", action="store_true", dest="no_r")
    sp.add_argument("--export", default=None, help="excel / word / both")
    sp.add_argument("--forced", default=None)
    sp.add_argument("--categorical", default=None)
    sp.add_argument("--max-terms", type=int, default=None, dest="max_terms")

    sp = _stats("survey", "复杂抽样加权（描述/回归）")
    sp.add_argument("--vars", default=None, help="描述变量（逗号分隔）")
    sp.add_argument("--y", default=None, help="结局列（给了就做加权回归）")
    sp.add_argument("--xs", default=None)
    sp.add_argument("--weight", required=True, help="抽样权重列")
    sp.add_argument("--strata", default=None)
    sp.add_argument("--psu", default=None)
    sp.add_argument("--by", default=None, help="分组描述")
    sp.add_argument("--family", default="linear", choices=["linear", "logistic"])
    sp.add_argument("--engine", default="auto", choices=["auto", "r", "python"])

    sp = _stats("radv", "R 先进方法（mice/Fine-Gray/IPTW/lavaan/GLMM）")
    sp.add_argument("--radv-action", required=True, dest="radv_action",
                    choices=["survey_mean", "survey_glm", "mice", "finegray", "iptw",
                             "cfa", "invariance", "clpm", "glmm", "lmm_kr"])
    sp.add_argument("--params", default=None, help="JSON 参数，键见文档")
    sp.add_argument("--fallback", action="store_true", help="R 不可用时回退 Python（部分方法）")

    sp = _stats("mixed", "线性混合效应模型")
    sp.add_argument("--y", required=True)
    sp.add_argument("--fixed", required=True)
    sp.add_argument("--group", required=True)
    sp.add_argument("--slope", default=None)
    sp.add_argument("--ml", action="store_true", help="用 ML 而不是 REML")

    sp = _stats("describe", "数值变量统计描述（正态性/直方图/箱式图/QQ/描述表）")
    sp.add_argument("--vars", default=None)
    sp.add_argument("--by", default=None, help="分组变量（可选）")
    sp.add_argument("--plots", default=None, help="hist,box,qq（逗号分隔）")
    sp.add_argument("--n-sim", type=int, default=500, dest="n_sim",
                    help="Lilliefors 模拟次数，0 表示跳过")
    sp.add_argument("--no-plot", action="store_true", dest="no_plot")

    sp = _stats("three_line", "一键生成规范三线表")
    sp.add_argument("--source", default="table1",
                    choices=["table1", "batch", "describe", "compare"])
    sp.add_argument("--by", default=None)
    sp.add_argument("--vars", default=None)
    sp.add_argument("--title", default=None)
    sp.add_argument("--note", default=None)

    sp = _stats("merge", "数据集合并", data=False)
    sp.add_argument("--inputs", required=True, help="逗号分隔的多个文件")
    sp.add_argument("--names", default=None, help="来源名，如 中心A,中心B")
    sp.add_argument("--keys", default=None, help="按键连接的键列")
    sp.add_argument("--how", default="concat",
                    choices=["concat", "left", "inner", "outer", "right"])
    sp.add_argument("--dedup", default=None, help="去重列（通常是患者ID）")
    sp.add_argument("--keep", default="first", choices=["first", "last"])

    sp = _stats("test", "基本假设检验", data=False)
    sp.add_argument("--data", default=None)
    sp.add_argument("--kind", default="t2",
                    choices=["t1", "t2", "paired", "mw", "wilcoxon", "chi2", "mcnemar",
                             "variance", "anova"])
    sp.add_argument("--y", default=None)
    sp.add_argument("--group", default=None)
    sp.add_argument("--x", default=None)
    sp.add_argument("--before", default=None)
    sp.add_argument("--after", default=None)
    sp.add_argument("--mu", type=float, default=0.0)
    sp.add_argument("--method", default="auto")
    sp.add_argument("--alpha", type=float, default=0.05)
    sp.add_argument("--alternative", default="two-sided",
                    choices=["two-sided", "less", "greater"])
    sp.add_argument("--digits", type=int, default=3)
    sp.add_argument("--equal-var", action="store_const", const=True, default=None,
                    dest="equal_var", help="强制方差齐（Student t / ANOVA）")
    sp.add_argument("--welch", action="store_const", const=False, dest="equal_var",
                    help="强制方差不齐（Welch t / Welch ANOVA）")
    sp.add_argument("--exact", action="store_true", help="秩和检验用精确法")
    sp.add_argument("--strata", default=None, help="分层变量")
    sp.add_argument("--margin", type=float, default=0.0, help="非劣效界值")
    sp.add_argument("--posthoc", default="tukey", choices=["tukey", "lsd"])
    sp.add_argument("--adjust", default="none",
                    choices=["none", "bonferroni", "holm", "fdr_bh"])
    sp.add_argument("--export", default=None, help="excel / word / both")

    sp = _stats("prop", "率的估计与比较（单率 CI / 两率 / 多率）", data=False)
    sp.add_argument("--data", default=None)
    sp.add_argument("--kind", default="one", choices=["one", "two", "multi"])
    sp.add_argument("--var", default=None, help="单率：分类变量列")
    sp.add_argument("--vars", default=None, help="单率：多个变量（逗号分隔）")
    sp.add_argument("--level", default=None, help="单率：目标水平（默认算每个水平）")
    sp.add_argument("--successes", type=int, default=None)
    sp.add_argument("--n", type=int, default=None)
    sp.add_argument("--group", default=None, help="两率/多率：分组变量")
    sp.add_argument("--outcome", default=None, help="两率/多率：结局变量")
    sp.add_argument("--positive", default=None, help="阳性水平")
    sp.add_argument("--method", default="wilson",
                    choices=["wilson", "exact", "wald", "agresti", "jeffreys"],
                    help="单率：率的 CI 方法")
    sp.add_argument("--ci-method", default="wilson", dest="ci_method",
                    choices=["wilson", "exact", "wald", "agresti", "jeffreys"],
                    help="两率/多率：每组率的 CI 方法")
    sp.add_argument("--rd-method", default="newcombe", dest="rd_method",
                    choices=["newcombe", "agresti", "wald"],
                    help="两率：率差的 CI 方法")
    sp.add_argument("--analysis", default="auto", choices=["auto", "chi2", "fisher"])
    sp.add_argument("--posthoc-method", default="holm", dest="posthoc_method",
                    choices=["holm", "bonferroni", "fdr_bh", "none"])
    sp.add_argument("--no-posthoc", action="store_true", dest="no_posthoc")
    sp.add_argument("--no-correct", action="store_true", dest="no_correct",
                    help="两率：卡方不做 Yates 连续性校正")
    sp.add_argument("--alternative", default="two-sided",
                    choices=["two-sided", "less", "greater"])
    sp.add_argument("--alpha", type=float, default=0.05)
    sp.add_argument("--digits", type=int, default=3)
    sp.add_argument("--export", default=None, help="excel / word / both")

    sp = _stats("rank", "多样本秩和检验与多重比较（Kruskal-Wallis + 事后）")
    sp.add_argument("--vars", required=True, help="检验变量（可多个）")
    sp.add_argument("--group", required=True)
    sp.add_argument("--posthoc-method", default="dunn", dest="posthoc_method",
                    choices=["dunn", "wilcoxon", "none"])
    sp.add_argument("--adjust", default="holm",
                    choices=["none", "bonferroni", "holm", "fdr_bh"])
    sp.add_argument("--digits", type=int, default=3)
    sp.add_argument("--alpha", type=float, default=0.05)
    sp.add_argument("--no-explore", action="store_true", dest="no_explore")
    sp.add_argument("--no-plot", action="store_true", dest="no_plot")
    sp.add_argument("--export", default=None, help="excel / word / both")

    sp = _stats("psmflow", "PSM 匹配全流程（六页签）")
    sp.add_argument("--treat", required=True, help="分组/处理变量（0/1）")
    sp.add_argument("--covariates", required=True, help="用于计算 PS 的协变量")
    sp.add_argument("--normal", default=None)
    sp.add_argument("--skewed", default=None)
    sp.add_argument("--categorical", default=None)
    sp.add_argument("--digits", type=int, default=2)
    sp.add_argument("--caliper", type=float, default=0.2)
    sp.add_argument("--ratio", type=int, default=1)
    sp.add_argument("--export", default=None, help="excel / word / both")

    sp = _stats("psmreg", "PSM 后回归（线性/常规logistic/条件logistic）")
    sp.add_argument("--y", required=True)
    sp.add_argument("--xs", required=True)
    sp.add_argument("--kind", default="linear", choices=["linear", "logistic", "clogit"])
    sp.add_argument("--categorical", default=None)
    sp.add_argument("--pair", default="_pair", help="匹配对编号列（clogit 必填）")
    sp.add_argument("--p-enter", type=float, default=0.1, dest="p_enter")
    sp.add_argument("--digits", type=int, default=3)
    sp.add_argument("--no-plot", action="store_true", dest="no_plot")
    sp.add_argument("--export", default=None)

    sp = _stats("psmsurv", "PSM 后生存分析（常规/分层/稳健/脆弱 Cox）")
    sp.add_argument("--time", required=True)
    sp.add_argument("--event", required=True)
    sp.add_argument("--xs", required=True)
    sp.add_argument("--kind", default="cox", choices=["cox", "strata", "robust", "frailty"])
    sp.add_argument("--categorical", default=None)
    sp.add_argument("--pair", default="_pair")
    sp.add_argument("--p-enter", type=float, default=0.1, dest="p_enter")
    sp.add_argument("--digits", type=int, default=3)
    sp.add_argument("--no-plot", action="store_true", dest="no_plot")
    sp.add_argument("--export", default=None)

    sp = _stats("psmkm", "PSM 前后生存曲线（匹配前/匹配后）")
    sp.add_argument("--time", required=True)
    sp.add_argument("--event", required=True)
    sp.add_argument("--treat", required=True)
    sp.add_argument("--covariates", required=True)
    sp.add_argument("--dataset", default="both", choices=["before", "after", "both"])
    sp.add_argument("--caliper", type=float, default=0.2)
    sp.add_argument("--ratio", type=int, default=1)
    sp.add_argument("--median-method", default="log", dest="median_method",
                    choices=["log", "log-log", "plain", "logit", "arcsin"])
    sp.add_argument("--no-plot", action="store_true", dest="no_plot")
    sp.add_argument("--dpi", type=int, default=300)
    sp.add_argument("--fmt", default="png", choices=["png", "pdf", "svg"])

    sp = _stats("zph", "比例风险假设检验（Schoenfeld 残差）")
    sp.add_argument("--time", required=True)
    sp.add_argument("--event", required=True)
    sp.add_argument("--xs", required=True)
    sp.add_argument("--transform", default="km",
                    choices=["km", "rank", "identity", "log"])
    sp.add_argument("--categorical", default=None)
    sp.add_argument("--digits", type=int, default=3)
    sp.add_argument("--no-plot", action="store_true", dest="no_plot")
    sp.add_argument("--export", default=None, help="excel / word / both")

    sp = _stats("cox_tv", "时依系数 Cox（x×g(t)，看 HR 随时间变化）")
    sp.add_argument("--time", required=True)
    sp.add_argument("--event", required=True)
    sp.add_argument("--xs", required=True)
    sp.add_argument("--tt", default="log", choices=["log", "identity", "sqrt"])
    sp.add_argument("--categorical", default=None)
    sp.add_argument("--digits", type=int, default=3)
    sp.add_argument("--no-plot", action="store_true", dest="no_plot")
    sp.add_argument("--export", default=None, help="excel / word / both")

    sp = _stats("cox_count", "计数过程 Cox（start-stop，时依协变量）")
    sp.add_argument("--start", required=True)
    sp.add_argument("--stop", required=True)
    sp.add_argument("--event", required=True)
    sp.add_argument("--xs", required=True)
    sp.add_argument("--id", default=None, help="受试者 ID 列（仅用于计数）")
    sp.add_argument("--categorical", default=None)
    sp.add_argument("--digits", type=int, default=3)
    sp.add_argument("--export", default=None, help="excel / word / both")

    sp = _stats("strata", "分层 Cox（strata）")
    sp.add_argument("--time", required=True)
    sp.add_argument("--event", required=True)
    sp.add_argument("--xs", required=True)
    sp.add_argument("--strata", required=True)
    sp.add_argument("--categorical", default=None)
    sp.add_argument("--digits", type=int, default=3)
    sp.add_argument("--export", default=None, help="excel / word / both")

    sp = _stats("km", "KM 曲线 + 中位生存时间（五种 CI 变换）")
    sp.add_argument("--time", required=True)
    sp.add_argument("--event", required=True)
    sp.add_argument("--group", default=None)
    sp.add_argument("--median-method", default="log", dest="median_method",
                    choices=["log", "log-log", "plain", "logit", "arcsin"])
    sp.add_argument("--alpha", type=float, default=0.05)
    sp.add_argument("--no-ci", action="store_true", dest="no_ci")
    sp.add_argument("--no-censor", action="store_true", dest="no_censor")
    sp.add_argument("--no-p", action="store_true", dest="no_p")
    sp.add_argument("--no-risk", action="store_true", dest="no_risk")
    sp.add_argument("--no-plot", action="store_true", dest="no_plot")
    sp.add_argument("--xlabel", default=None)
    sp.add_argument("--ylabel", default=None)
    sp.add_argument("--title", default=None)
    sp.add_argument("--breaks", type=int, default=6)
    sp.add_argument("--dpi", type=int, default=300)
    sp.add_argument("--fmt", default="png", choices=["png", "pdf", "svg"])
    sp.add_argument("--export", default=None, help="excel / word / both")

    sp = _stats("cox", "Cox 比例风险模型基本方法（单因素+多因素）")
    sp.add_argument("--time", required=True)
    sp.add_argument("--event", required=True)
    sp.add_argument("--candidates", required=True)
    sp.add_argument("--categorical", default=None)
    sp.add_argument("--p-enter", type=float, default=0.1, dest="p_enter")
    sp.add_argument("--no-limit", action="store_const", const=None, dest="p_enter")
    sp.add_argument("--stepwise", default="none",
                    choices=["none", "forward", "backward", "both", "p"])
    sp.add_argument("--p-step", type=float, default=0.05, dest="p_step")
    sp.add_argument("--digits", type=int, default=3)
    sp.add_argument("--no-plot", action="store_true", dest="no_plot")
    sp.add_argument("--no-r", action="store_true", dest="no_r")
    sp.add_argument("--export", default=None, help="excel / word / both")

    sp = _stats("adjust", "回归调整协变量（焦点暴露 + 指定协变量）")
    sp.add_argument("--y", default=None, help="结局变量（Cox 可省，用 --time/--event）")
    sp.add_argument("--exposure", required=True, help="焦点暴露")
    sp.add_argument("--covariates", default=None, help="需要调整的协变量（逗号分隔）")
    sp.add_argument("--family", default="logistic", choices=["logistic", "linear", "cox"])
    sp.add_argument("--categorical", default=None)
    sp.add_argument("--time", default=None)
    sp.add_argument("--event", default=None)
    sp.add_argument("--digits", type=int, default=3)
    sp.add_argument("--no-plot", action="store_true", dest="no_plot")
    sp.add_argument("--no-r", action="store_true", dest="no_r")
    sp.add_argument("--export", default=None, help="excel / word / both")

    sp = _stats("logistic", "Logistic 回归基本方法（二元/多分类/有序）")
    sp.add_argument("--y", required=True, help="结局变量（多分类/有序需 ≥3 水平）")
    sp.add_argument("--candidates", required=True, help="自变量（逗号分隔）")
    sp.add_argument("--type", default="binary",
                    choices=["binary", "multinomial", "ordinal"],
                    help="回归类型：二元 / 无序多分类 / 有序")
    sp.add_argument("--categorical", default=None)
    sp.add_argument("--p-enter", type=float, default=0.1, dest="p_enter")
    sp.add_argument("--no-limit", action="store_const", const=None, dest="p_enter")
    sp.add_argument("--stepwise", default="none",
                    choices=["none", "forward", "backward", "both", "p"])
    sp.add_argument("--p-step", type=float, default=0.05, dest="p_step")
    sp.add_argument("--digits", type=int, default=3)
    sp.add_argument("--no-plot", action="store_true", dest="no_plot")
    sp.add_argument("--no-r", action="store_true", dest="no_r")
    sp.add_argument("--export", default=None, help="excel / word / both")

    sp = _stats("multimodel", "多模型策略（线性/Logistic/Cox 递增校正）")
    sp.add_argument("--y", default=None, help="因变量（Cox 可省，用 time 代替）")
    sp.add_argument("--exposure", required=True, help="焦点暴露因素")
    sp.add_argument("--models", required=True,
                    help='协变量分组，分号分隔，如 "年龄,性别;年龄,性别,BMI,CRP"')
    sp.add_argument("--categorical", default=None)
    sp.add_argument("--family", default="linear", choices=["linear", "logistic", "cox"])
    sp.add_argument("--time", default=None)
    sp.add_argument("--event", default=None)
    sp.add_argument("--digits", type=int, default=3)
    sp.add_argument("--no-plot", action="store_true", dest="no_plot")
    sp.add_argument("--no-r", action="store_true", dest="no_r")
    sp.add_argument("--export", default=None, help="excel / word / both")

    sp = _stats("prepost", "前后差值差异性分析（多组，含两两比较）")
    sp.add_argument("--baseline", required=True, help="干预前基线值列")
    sp.add_argument("--followup", required=True, help="干预后随访值列")
    sp.add_argument("--group", default=None, help="分组变量（可选）")
    sp.add_argument("--normality", default="auto", choices=["auto", "normal", "skewed"])
    sp.add_argument("--posthoc", default="tukey",
                    choices=["tukey", "lsd", "bonferroni", "scheffe", "dunnett",
                             "dunn", "wilcoxon"])
    sp.add_argument("--transpose", default="row", choices=["row", "col"])
    sp.add_argument("--digits", type=int, default=2)
    sp.add_argument("--alpha", type=float, default=0.05)
    sp.add_argument("--no-plot", action="store_true", dest="no_plot")
    sp.add_argument("--export", default=None, help="excel / word / both")

    sp = _stats("scatter", "相关分析散点图")
    sp.add_argument("--x", required=True)
    sp.add_argument("--y", required=True)
    sp.add_argument("--method", default="pearson",
                    choices=["pearson", "spearman", "kendall"])
    sp.add_argument("--no-r", action="store_true", dest="no_r", help="不算相关系数")
    sp.add_argument("--no-trend", action="store_true", dest="no_trend")
    sp.add_argument("--point-color", default="#F4A460", dest="point_color")
    sp.add_argument("--line-color", default="#FF6A6A", dest="line_color")
    sp.add_argument("--band-color", default="#FF6A6A", dest="band_color")
    sp.add_argument("--dpi", type=int, default=300)
    sp.add_argument("--fmt", default="png", choices=["png", "pdf", "svg"])

    sp = _stats("forest", "回归森林图（读 est/lo/hi 表）")
    sp.add_argument("--label", default="label", help="变量名所在列")
    sp.add_argument("--unit", default="β", help="效应量单位：β/OR/HR/RR")
    sp.add_argument("--title", default="森林图")
    sp.add_argument("--xlabel", default=None)
    sp.add_argument("--log", action="store_true", help="对数坐标（OR/HR 常用）")
    sp.add_argument("--sort", default="none", choices=["none", "asc", "desc"])
    sp.add_argument("--digits", type=int, default=3)
    sp.add_argument("--marker-size", type=float, default=60.0, dest="marker_size")
    sp.add_argument("--point-color", default="#2f54eb", dest="point_color")
    sp.add_argument("--ci-color", default="#595959", dest="ci_color")
    sp.add_argument("--dpi", type=int, default=300)
    sp.add_argument("--fmt", default="png", choices=["png", "pdf", "svg"])
    sp.add_argument("--out", default=None, help="输出文件路径")

    sp = _stats("change", "临床试验差值分析")
    sp.add_argument("--group", required=True)
    sp.add_argument("--baseline", required=True, help="基线列（多个用逗号分隔）")
    sp.add_argument("--endpoint", required=True, help="终点列（多个用逗号分隔）")
    sp.add_argument("--responder", type=float, default=None)
    sp.add_argument("--better", default="lower", choices=["lower", "upper"])
    sp.add_argument("--covariates", default=None)

    sp = _stats("corr", "相关矩阵")
    sp.add_argument("--cols", default=None)
    sp.add_argument("--method", default="pearson", choices=["pearson", "spearman"])

    sp = _stats("ols", "线性回归")
    sp.add_argument("--y", required=True)
    sp.add_argument("--xs", required=True)
    sp.add_argument("--categorical", default=None)

    sp = _stats("logit", "Logistic 回归")
    sp.add_argument("--y", required=True)
    sp.add_argument("--xs", required=True)
    sp.add_argument("--categorical", default=None)

    sp = _stats("linear_adjust", "线性回归控制混杂偏倚")
    sp.add_argument("--y", required=True)
    sp.add_argument("--exposure", required=True)
    sp.add_argument("--confounders", default=None)

    sp = _stats("logistic_adjust", "logistic 回归控制混杂偏倚")
    sp.add_argument("--y", required=True)
    sp.add_argument("--exposure", required=True)
    sp.add_argument("--confounders", default=None)

    sp = _stats("cox_adjust", "Cox 回归控制混杂偏倚")
    sp.add_argument("--time", required=True)
    sp.add_argument("--event", required=True)
    sp.add_argument("--exposure", required=True)
    sp.add_argument("--confounders", default=None)

    sp = _stats("survival", "生存分析")
    sp.add_argument("--time", required=True)
    sp.add_argument("--event", required=True)
    sp.add_argument("--group", default=None)
    sp.add_argument("--covariates", default=None)

    sp = _stats("predict", "预测模型评价（ROC/校准/DCA）")
    sp.add_argument("--y", required=True)
    sp.add_argument("--prob", required=True)

    sp = _stats("nomogram", "临床预测模型列线图")
    sp.add_argument("--y", required=True)
    sp.add_argument("--xs", required=True)
    sp.add_argument("--categorical", default=None)

    sp = _stats("psm", "倾向性评分匹配")
    sp.add_argument("--treat", required=True)
    sp.add_argument("--covariates", required=True)

    sp = _stats("subgroup", "亚组分析与森林图")
    sp.add_argument("--outcome", required=True)
    sp.add_argument("--exposure", required=True)
    sp.add_argument("--subgroups", required=True)
    sp.add_argument("--family", default="logistic", choices=["linear", "logistic", "cox"])
    sp.add_argument("--time", default=None)
    sp.add_argument("--event", default=None)
    sp.add_argument("--adjust", default=None)

    sp = _stats("trend", "线性趋势分析 / RCS 曲线")
    sp.add_argument("--outcome", required=True)
    sp.add_argument("--exposure", required=True)
    sp.add_argument("--mode", default="rcs", choices=["trend", "rcs"])
    sp.add_argument("--family", default="linear", choices=["linear", "logistic", "cox"])
    sp.add_argument("--knots", type=int, default=4, choices=[3, 4, 5])
    sp.add_argument("--ref", type=float, default=None)
    sp.add_argument("--covariates", default=None)
    sp.add_argument("--time", default=None)
    sp.add_argument("--event", default=None)

    sp = _stats("threshold", "阈值效应分析")
    sp.add_argument("--outcome", required=True)
    sp.add_argument("--exposure", required=True)
    sp.add_argument("--family", default="linear", choices=["linear", "logistic", "cox"])
    sp.add_argument("--covariates", default=None)
    sp.add_argument("--time", default=None)
    sp.add_argument("--event", default=None)
    sp.add_argument("--n-boot", type=int, default=200, dest="n_boot")

    sp = _stats("mediation", "中介分析")
    sp.add_argument("--exposure", required=True)
    sp.add_argument("--mediator", required=True)
    sp.add_argument("--outcome", required=True)
    sp.add_argument("--covariates", default=None)
    sp.add_argument("--family", default="linear", choices=["linear", "logistic"])
    sp.add_argument("--n-boot", type=int, default=1000, dest="n_boot")

    sp = _stats("metabias", "Meta 漏斗图与发表偏倚（Egger/Begg/剪补）")
    sp.add_argument("--study", default="study")
    sp.add_argument("--effect", default="effect")
    sp.add_argument("--se", default="se")
    sp.add_argument("--measure", default="OR", choices=["OR", "RR", "HR", "MD", "SMD"])
    sp.add_argument("--model", default="random", choices=["random", "fixed"])
    sp.add_argument("--no-plot", action="store_true", dest="no_plot")

    sp = _stats("metasens", "Meta 敏感性分析（逐一剔除 + 亚组 + 权重）")
    sp.add_argument("--study", default="study")
    sp.add_argument("--effect", default="effect")
    sp.add_argument("--se", default="se")
    sp.add_argument("--measure", default="OR", choices=["OR", "RR", "HR", "MD", "SMD"])
    sp.add_argument("--model", default="random", choices=["random", "fixed"])
    sp.add_argument("--subgroup", default=None, help="亚组变量列名")
    sp.add_argument("--no-plot", action="store_true", dest="no_plot")

    sp = _stats("samplesize", "在线样本量计算", data=False)
    sp.add_argument("--kind", default="proportions",
                    choices=["proportions", "means", "one_proportion", "one_mean",
                             "correlation", "case_control", "noninferiority",
                             "survival", "diagnostic", "one_proportion_test",
                             "one_mean_test", "cox_total", "prediction", "epv"])
    sp.add_argument("--params", default=None, help='JSON，如 {"p1":0.3,"p2":0.15}')

    sp = _stats("standardize", "率的标准化")
    sp.add_argument("--cases", required=True)
    sp.add_argument("--population", required=True)
    sp.add_argument("--strata", default=None)
    sp.add_argument("--group", default=None)
    sp.add_argument("--std-pop", default=None, dest="std_pop", help='JSON，如 {"0-14":3000}')
    sp.add_argument("--year", default=None, help="年份列，给了就出标化率趋势")
    sp.add_argument("--per", type=int, default=1000)
    sp.add_argument("--method", default="both", choices=["direct", "indirect", "both"])

    sp = _stats("reliability", "量表信效度分析（α/条目分析/EFA/CFA）")
    sp.add_argument("--items", required=True)
    sp.add_argument("--raters", default=None, help="评价者列（做 ICC）")
    sp.add_argument("--reverse", default=None, help="反向计分条目（逗号分隔）")
    sp.add_argument("--scale-min", type=float, default=None, dest="scale_min")
    sp.add_argument("--scale-max", type=float, default=None, dest="scale_max")
    sp.add_argument("--factors", type=int, default=None, help="因子数（默认平行分析）")
    sp.add_argument("--rotation", default="oblimin", choices=["oblimin", "varimax"])
    sp.add_argument("--cfa-factors", type=int, default=None, dest="cfa_factors")
    sp.add_argument("--cfa-structure", default=None, dest="cfa_structure",
                    help='理论结构 JSON，如 {"维度1":["Q1","Q2"]}')
    sp.add_argument("--no-plot", action="store_true", dest="no_plot")
    sp.add_argument("--no-code", action="store_true", dest="no_code")

    sp = _stats("meta", "meta 分析")
    sp.add_argument("--measure", default="OR")
    sp.add_argument("--model", default="random", choices=["fixed", "random"])

    # ---- 两本方法学专著迁移 ----
    sp = _stats("calibration", "校准度（HL/斜率/Brier/ECE）")
    sp.add_argument("--y", required=True)
    sp.add_argument("--prob", required=True)
    sp.add_argument("--groups", type=int, default=10)

    sp = _stats("nri", "NRI / IDI 模型比较")
    sp.add_argument("--y", default=None)
    sp.add_argument("--p-old", required=True, dest="p_old")
    sp.add_argument("--p-new", required=True, dest="p_new")
    sp.add_argument("--time", default=None)
    sp.add_argument("--event", default=None)
    sp.add_argument("--t0", type=float, default=None)
    sp.add_argument("--cuts", default="0.2,0.4")
    sp.add_argument("--n-boot", type=int, default=500, dest="n_boot")

    sp = _stats("competing", "竞争风险（CIF / Fine-Gray / 列线图）")
    sp.add_argument("--time", required=True)
    sp.add_argument("--status", required=True)
    sp.add_argument("--group", default=None)
    sp.add_argument("--covariates", default=None)
    sp.add_argument("--cause", type=int, default=1)
    sp.add_argument("--horizon", type=float, default=None)
    sp.add_argument("--n-boot", type=int, default=200, dest="n_boot")
    sp.add_argument("--n-perm", type=int, default=300, dest="n_perm")
    sp.add_argument("--engine", default="auto", choices=["auto", "r", "python"],
                    help="cmprsk（R）优先，无 R 自动回退 Python")

    sp = _stats("cgph", "竞争风险 PH 检验（cause-specific Cox + Fine-Gray 两条路线）")
    sp.add_argument("--time", required=True)
    sp.add_argument("--event", required=True, help="0=删失，1=目标事件，2+=竞争事件")
    sp.add_argument("--xs", required=True)
    sp.add_argument("--cause", type=int, default=1)
    sp.add_argument("--transform", default="km", choices=["km", "rank", "identity", "log"])
    sp.add_argument("--categorical", default=None)
    sp.add_argument("--digits", type=int, default=3)
    sp.add_argument("--alpha", type=float, default=0.05)
    sp.add_argument("--no-plot", action="store_true", dest="no_plot")

    sp = _stats("surveval", "生存模型评价（C-index / 时间AUC / DCA）")
    sp.add_argument("--time", required=True)
    sp.add_argument("--event", required=True)
    sp.add_argument("--risk", required=True)
    sp.add_argument("--horizon", type=float, default=None)
    sp.add_argument("--n-boot", type=int, default=200, dest="n_boot")

    sp = _stats("nomogram_ex", "增强列线图（逐水平得分 + 公式 / Cox 生存列线图）")
    sp.add_argument("--y", default=None, help="二分类结局（Cox 列线图不需要）")
    sp.add_argument("--xs", required=True)
    sp.add_argument("--categorical", default=None)
    sp.add_argument("--time", default=None, help="Cox 列线图必填")
    sp.add_argument("--event", default=None, help="Cox 列线图必填")

    sp = _stats("splitdata", "数据集拆分（生成 split_value，导出总/训练/验证三份数据）")
    sp.add_argument("--ratio", type=float, default=0.7, help="训练集比例")
    sp.add_argument("--seed", type=int, default=1234, help="随机种子")
    sp.add_argument("--strata", default=None, help="分层变量，建议填结局列（逗号分隔）")
    sp.add_argument("--split-col", default="split_value", dest="split_col")
    sp.add_argument("--labels", default=None, help="已拆分好的分组列名（跳过随机拆分）")
    sp.add_argument("--outcome", default=None, help="结局列，用于报告两集事件率")

    sp = _stats("setscmp", "训练集与验证集的比较（SMD + 基线表）")
    sp.add_argument("--split-col", default="split_value", dest="split_col")
    sp.add_argument("--vars", default=None)
    sp.add_argument("--nonnormal", default=None, help="强制按偏态描述的变量")

    sp = _stats("screen", "训练集统计分析（单因素筛选 → 多因素 logistic）")
    sp.add_argument("--y", required=True)
    sp.add_argument("--xs", required=True)
    sp.add_argument("--categorical", default=None)
    sp.add_argument("--p-enter", type=float, default=0.05, dest="p_enter")
    sp.add_argument("--no-limit", action="store_const", const=None, dest="p_enter",
                    help="不设进入标准，全部变量进入多因素")
    sp.add_argument("--stepwise", default="none",
                    choices=["none", "forward", "backward", "both", "p"])

    sp = _stats("predfit", "logistic 预测模型（系数、拟合优度、公式、列线图）")
    sp.add_argument("--y", required=True)
    sp.add_argument("--xs", required=True)
    sp.add_argument("--categorical", default=None)
    sp.add_argument("--digits", type=int, default=3)
    sp.add_argument("--export", default=None, help="excel,word")
    sp.add_argument("--no-plot", action="store_true", dest="no_plot")

    sp = _stats("predval", "模型呈现、评价与验证（训练集 vs 验证集 AUC/校准/DCA）", data=False)
    sp.add_argument("--train", required=True, help="训练集数据文件")
    sp.add_argument("--valid", required=True, help="验证集数据文件")
    sp.add_argument("--y", required=True)
    sp.add_argument("--xs", required=True)
    sp.add_argument("--categorical", default=None)
    sp.add_argument("--digits", type=int, default=3)
    sp.add_argument("--n-bins", type=int, default=10, dest="n_bins")
    sp.add_argument("--no-plot", action="store_true", dest="no_plot")

    sp = _stats("predflow", "预测模型全流程（拆分→比较→筛选→建模→验证，一步跑完）")
    sp.add_argument("--y", required=True)
    sp.add_argument("--xs", required=True)
    sp.add_argument("--ratio", type=float, default=0.7)
    sp.add_argument("--test-ratio", type=float, default=0.0, dest="test_ratio",
                    help="测试集比例，0=两集；0.2 配合 --ratio 0.6 即 6:2:2 三集")
    sp.add_argument("--seed", type=int, default=1234)
    sp.add_argument("--strata", default=None)
    sp.add_argument("--split-col", default="split_value", dest="split_col")
    sp.add_argument("--categorical", default=None)
    sp.add_argument("--p-enter", type=float, default=0.05, dest="p_enter")
    sp.add_argument("--no-limit", action="store_const", const=None, dest="p_enter")
    sp.add_argument("--stepwise", default="none",
                    choices=["none", "forward", "backward", "both", "p"])
    sp.add_argument("--digits", type=int, default=3)
    sp.add_argument("--n-bins", type=int, default=10, dest="n_bins")
    sp.add_argument("--export", default=None, help="excel,word")

    sp = _stats("nma", "网状 Meta（GLS + 设计分解一致性 + 节点拆分 + SUCRA）")
    sp.add_argument("--study", default="study")
    sp.add_argument("--treat1", default="treat1")
    sp.add_argument("--treat2", default="treat2")
    sp.add_argument("--effect", default="effect", help="效应值（OR/RR 等比值型填原值）")
    sp.add_argument("--se", default="se")
    sp.add_argument("--measure", default="OR", choices=["OR", "RR", "HR", "MD", "SMD"])
    sp.add_argument("--reference", default=None, help="参考处理，缺省取研究数最多者")
    sp.add_argument("--model", default="random", choices=["random", "fixed"])
    sp.add_argument("--no-node-split", action="store_true", dest="no_node_split")
    sp.add_argument("--no-plot", action="store_true", dest="no_plot")

    sp = _stats("trajectory", "组基轨迹模型（LCGA，自动选组数 + 轨迹图）")
    sp.add_argument("--y", required=True, help="结局变量（如评分）")
    sp.add_argument("--time", required=True, help="时间变量")
    sp.add_argument("--subject", required=True, help="个体 ID")
    sp.add_argument("--k", default="2,3,4", help="尝试的组数，逗号分隔或范围")
    sp.add_argument("--degree", type=int, default=1, help="时间多项式阶数（1 线性，2 二次）")
    sp.add_argument("--seed", type=int, default=42)
    sp.add_argument("--no-plot", action="store_true", dest="no_plot")

    sp = _stats("coxfit", "Cox 回归预测模型（HR、拟合优度、列线图、森林图）")
    sp.add_argument("--time", required=True)
    sp.add_argument("--event", required=True)
    sp.add_argument("--xs", required=True)
    sp.add_argument("--categorical", default=None)
    sp.add_argument("--times", default=None, help="评价时点，逗号分隔（如 12,36,60）")
    sp.add_argument("--digits", type=int, default=3)
    sp.add_argument("--export", default=None)
    sp.add_argument("--no-plot", action="store_true", dest="no_plot")

    sp = _stats("coxval", "Cox 模型评价与验证（两集 C-index / 时间 AUC / 校准 / DCA）", data=False)
    sp.add_argument("--train", required=True)
    sp.add_argument("--valid", required=True)
    sp.add_argument("--time", required=True)
    sp.add_argument("--event", required=True)
    sp.add_argument("--xs", required=True)
    sp.add_argument("--categorical", default=None)
    sp.add_argument("--times", default=None)
    sp.add_argument("--n-boot", type=int, default=200, dest="n_boot")
    sp.add_argument("--digits", type=int, default=3)
    sp.add_argument("--no-plot", action="store_true", dest="no_plot")

    sp = _stats("coxflow", "Cox 预测模型全流程（拆分→比较→筛选→建模→验证）")
    sp.add_argument("--time", required=True)
    sp.add_argument("--event", required=True)
    sp.add_argument("--xs", required=True)
    sp.add_argument("--ratio", type=float, default=0.7)
    sp.add_argument("--test-ratio", type=float, default=0.0, dest="test_ratio")
    sp.add_argument("--seed", type=int, default=1234)
    sp.add_argument("--strata", default=None)
    sp.add_argument("--split-col", default="split_value", dest="split_col")
    sp.add_argument("--categorical", default=None)
    sp.add_argument("--p-enter", type=float, default=0.1, dest="p_enter")
    sp.add_argument("--no-limit", action="store_const", const=None, dest="p_enter")
    sp.add_argument("--stepwise", default="none",
                    choices=["none", "forward", "backward", "both", "p"])
    sp.add_argument("--times", default=None)
    sp.add_argument("--n-boot", type=int, default=200, dest="n_boot")
    sp.add_argument("--digits", type=int, default=3)
    sp.add_argument("--export", default=None)

    sp = _stats("penalized", "岭回归 / LASSO / 弹性网")
    sp.add_argument("--y", required=True)
    sp.add_argument("--xs", required=True)
    sp.add_argument("--family", default="binomial", choices=["binomial", "gaussian", "cox"])
    sp.add_argument("--alpha", type=float, default=1.0)
    sp.add_argument("--time", default=None)
    sp.add_argument("--event", default=None)
    sp.add_argument("--cv", type=int, default=5)
    sp.add_argument("--categorical", default=None)
    sp.add_argument("--engine", default="auto", choices=["auto", "r", "python"],
                    help="glmnet（R）优先，无 R 自动回退 Python")

    sp = _stats("vselect", "变量筛选四步法（单因素+VIF+逐步+LASSO）")
    sp.add_argument("--y", required=True)
    sp.add_argument("--xs", required=True)
    sp.add_argument("--family", default="logistic", choices=["logistic", "linear", "cox"])
    sp.add_argument("--time", default=None)
    sp.add_argument("--event", default=None)
    sp.add_argument("--categorical", default=None)
    sp.add_argument("--force-in", default=None, dest="force_in", help="临床强制纳入的变量")
    sp.add_argument("--p-enter", type=float, default=0.1, dest="p_enter")
    sp.add_argument("--no-limit", action="store_const", const=None, dest="p_enter",
                    help="不限制（全部候选变量进入多因素）")
    sp.add_argument("--stepwise", default="none",
                    choices=["none", "forward", "backward", "both", "p"])
    sp.add_argument("--p-step", type=float, default=0.05, dest="p_step")
    sp.add_argument("--digits", type=int, default=3)
    sp.add_argument("--no-plot", action="store_true", dest="no_plot")
    sp.add_argument("--no-r", action="store_true", dest="no_r")
    sp.add_argument("--export", default=None, help="excel / word / both")
    sp.add_argument("--max-missing", type=float, default=0.2, dest="max_missing")
    sp.add_argument("--direction", default="both", choices=["forward", "backward", "both"])

    sp = _stats("poisson", "Poisson / 负二项回归（IRR）")
    sp.add_argument("--y", required=True)
    sp.add_argument("--xs", required=True)
    sp.add_argument("--offset", default=None, help="暴露量列（随访人年等）")
    sp.add_argument("--family", default="poisson", choices=["poisson", "nb"])
    sp.add_argument("--categorical", default=None)

    sp = _stats("cluster", "聚类分析（层次/K-means/PAM）")
    sp.add_argument("--vars", required=True)
    sp.add_argument("--method", default="kmeans", choices=["kmeans", "hclust", "pam"])
    sp.add_argument("--k", type=int, default=None)
    sp.add_argument("--k-min", type=int, default=2, dest="k_min")
    sp.add_argument("--k-max", type=int, default=6, dest="k_max")
    sp.add_argument("--label", default=None, help="已知分型（算 ARI）")

    sp = _stats("discriminant", "判别分析（LDA/QDA/朴素贝叶斯）")
    sp.add_argument("--y", required=True)
    sp.add_argument("--xs", required=True)
    sp.add_argument("--method", default="lda", choices=["lda", "qda", "nb"])
    sp.add_argument("--cv", default="5", help="折数或 loo")
    sp.add_argument("--categorical", default=None)

    sp = _stats("pca", "主成分 / 因子分析")
    sp.add_argument("--vars", required=True)
    sp.add_argument("--mode", default="pca", choices=["pca", "fa"])
    sp.add_argument("--n", type=int, default=None)
    sp.add_argument("--rotate", default="varimax", choices=["varimax", "oblimin", "none"])

    sp = _stats("diagnostic", "诊断试验评价（DeLong/切点/似然比）")
    sp.add_argument("--gold", required=True, help="金标准列")
    sp.add_argument("--test", required=True, help="待评价指标列")
    sp.add_argument("--cutoff", type=float, default=None)
    sp.add_argument("--rule", default="youden", choices=["youden", "closest", "fixed"])
    sp.add_argument("--direction", default="greater", choices=["greater", "less"])

    sp = _stats("agreement", "一致性分析（Kappa/McNemar）")
    sp.add_argument("--test1", required=True)
    sp.add_argument("--test2", required=True)

    sp = _stats("missing", "缺失数据 / 异常值")
    sp.add_argument("--mode", default="report", choices=["report", "impute", "outlier"])
    sp.add_argument("--vars", default=None)
    sp.add_argument("--y", default=None)
    sp.add_argument("--xs", default=None)
    sp.add_argument("--m", type=int, default=5)
    sp.add_argument("--max-iter", type=int, default=10, dest="max_iter")
    sp.add_argument("--method", default="pmm", choices=["pmm", "norm", "boxplot", "z", "mad",
                                                        "mahalanobis"])
    sp.add_argument("--family", default="gaussian", choices=["gaussian", "binomial"])
    sp.add_argument("--engine", default="auto", choices=["auto", "r", "python"],
                    help="mice（R）优先，无 R 自动回退 Python")

    sp = _stats("dataops", "数据框操作（整形/分箱/聚合/频数表）")
    sp.add_argument("--op", required=True, dest="op",
                    choices=["profile", "freq", "crosstab", "aggregate", "reshape_long",
                             "reshape_wide", "recode", "cut", "standardize", "filter",
                             "duplicates", "sort"])
    sp.add_argument("--col", default=None)
    sp.add_argument("--by", default=None)
    sp.add_argument("--vars", default=None)
    sp.add_argument("--id-vars", default=None, dest="id_vars")
    sp.add_argument("--names-from", default=None, dest="names_from")
    sp.add_argument("--values-from", default=None, dest="values_from")
    sp.add_argument("--percent", default="column", choices=["column", "row", "total"])
    sp.add_argument("--bins", default=None, help="分箱切点，逗号分隔")
    sp.add_argument("--labels", default=None)
    sp.add_argument("--expr", default=None, help="筛选表达式")
    sp.add_argument("--method", default="z", choices=["z", "minmax", "robust"])

    sp = _stats("viz", "出版级图形")
    sp.add_argument("--kind", default="hist",
                    choices=["hist", "box", "violin", "bar", "scatter", "line", "corr",
                             "qq", "ecdf", "paired"])
    sp.add_argument("--x", default=None)
    sp.add_argument("--y", default=None)
    sp.add_argument("--by", default=None)
    sp.add_argument("--vars", default=None)
    sp.add_argument("--no-fit", action="store_true", dest="no_fit")

    sp = _stats("lifetable", "寿命表与 Nelson-Aalen 累积风险")
    sp.add_argument("--time", required=True)
    sp.add_argument("--event", required=True)

    # ---- ml ----
    m = sub.add_parser("ml", help="机器学习")
    ms = m.add_subparsers(dest="action", required=True)
    for name, helps in (("split", "数据划分"), ("select", "特征筛选"), ("train", "训练"),
                        ("compare", "多模型对比"), ("explain", "可解释性")):
        sp = ms.add_parser(name, help=helps)
        sp.add_argument("--data", required=True)
        sp.add_argument("--json", action="store_true")
        if name != "split":
            sp.add_argument("--outcome", required=True)
            sp.add_argument("--features", required=True)
        if name == "split":
            sp.add_argument("--outcome", default=None)
            sp.add_argument("--test-size", type=float, default=0.3, dest="test_size")
            sp.add_argument("--by-center", default=None, dest="by_center")
            sp.add_argument("--test-center", default=None, dest="test_center")
        if name == "select":
            sp.add_argument("--max-features", type=int, default=30, dest="max_features")
            sp.add_argument("--no-lasso", action="store_true")
        if name in {"train", "explain"}:
            sp.add_argument("--model", default="logit_np")
        if name == "train":
            sp.add_argument("--cv", type=int, default=5)
            sp.add_argument("--by-center", default=None, dest="by_center")
            sp.add_argument("--test-center", default=None, dest="test_center")
        if name == "compare":
            sp.add_argument("--models", default=None)
        sp.set_defaults(func=cmd_ml)

    # ---- dl ----
    d = sub.add_parser("dl", help="深度学习（需 torch）")
    ds = d.add_subparsers(dest="action", required=True)
    sp = ds.add_parser("train", help="图像分类训练")
    sp.add_argument("--data-dir", required=True, dest="data_dir")
    sp.add_argument("--val-dir", default=None, dest="val_dir")
    sp.add_argument("--epochs", type=int, default=10)
    sp.add_argument("--batch-size", type=int, default=16, dest="batch_size")
    sp.add_argument("--lr", type=float, default=1e-3)
    sp.add_argument("--size", type=int, default=224)
    sp.add_argument("--backbone", default="resnet18")
    sp.add_argument("--in-channels", type=int, default=3, dest="in_channels")
    sp.add_argument("--pretrained", action="store_true")
    sp.add_argument("--device", default="auto")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_dl)

    sp = ds.add_parser("predict", help="批量推理")
    sp.add_argument("--ckpt", required=True)
    sp.add_argument("--data-dir", required=True, dest="data_dir")
    sp.add_argument("--batch-size", type=int, default=16, dest="batch_size")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_dl)

    sp = ds.add_parser("features", help="深度特征提取")
    sp.add_argument("--data-dir", required=True, dest="data_dir")
    sp.add_argument("--backbone", default="resnet18")
    sp.add_argument("--ckpt", default=None)
    sp.add_argument("--in-channels", type=int, default=3, dest="in_channels")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_dl)

    sp = ds.add_parser("gradcam", help="热力图")
    sp.add_argument("--ckpt", required=True)
    sp.add_argument("--image", required=True)
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_dl)

    sp = ds.add_parser("seg-prepare", help="分割数据体检（不需要 torch）")
    sp.add_argument("--root", required=True, help="含 images/ 与 masks/ 的目录")
    sp.add_argument("--margin", type=int, default=2, help="前景层向两侧扩展的层数")
    sp.add_argument("--loose", action="store_true", help="容忍未配对文件（只报告不报错）")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_dl)

    sp = ds.add_parser("seg-train", help="2D U-Net 分割训练")
    sp.add_argument("--root", required=True)
    sp.add_argument("--epochs", type=int, default=40)
    sp.add_argument("--batch-size", type=int, default=8, dest="batch_size")
    sp.add_argument("--lr", type=float, default=3e-4)
    sp.add_argument("--patch", type=int, default=256, help="切片尺寸（2 的幂最好）")
    sp.add_argument("--base", type=int, default=32, help="首层通道数")
    sp.add_argument("--depth", type=int, default=4, help="下采样次数")
    sp.add_argument("--loss", default="dice_bce", choices=["dice", "bce", "dice_bce"])
    sp.add_argument("--val-fraction", type=float, default=0.2, dest="val_fraction")
    sp.add_argument("--patience", type=int, default=8)
    sp.add_argument("--pos-weight", type=float, default=3.0, dest="pos_weight")
    sp.add_argument("--device", default="auto")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_dl)

    sp = ds.add_parser("seg-predict", help="批量自动勾画 → NIfTI")
    sp.add_argument("--root", required=True)
    sp.add_argument("--ckpt", required=True)
    sp.add_argument("--out-masks", default=None, dest="out_masks")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_dl)

    # ---- llm ----
    llm_p = sub.add_parser("llm", help="大模型")
    ls = llm_p.add_subparsers(dest="action", required=True)
    sp = ls.add_parser("ask", help="单轮问答")
    sp.add_argument("question")
    sp.add_argument("--system", default=None)
    sp.set_defaults(func=cmd_llm)
    sp = ls.add_parser("rag", help="检索增强问答")
    sp.add_argument("question")
    sp.add_argument("--docs", nargs="+", required=True)
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_llm)
    sp = ls.add_parser("guard", help="出网/PHI 检查")
    sp.add_argument("--text", default=None)
    sp.add_argument("--url", default=None)
    sp.set_defaults(func=cmd_llm)
    sp = ls.add_parser("health", help="端点健康检查")
    sp.set_defaults(func=cmd_llm)

    # ---- kg ----
    k = sub.add_parser("kg", help="知识图谱")
    kgs = k.add_subparsers(dest="action", required=True)
    sp = kgs.add_parser("build", help="建图")
    sp.add_argument("--csv", required=True)
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_kg)
    sp = kgs.add_parser("query", help="查询")
    sp.add_argument("--graph", required=True)
    sp.add_argument("--entity", required=True)
    sp.add_argument("--target", default=None)
    sp.add_argument("--hops", type=int, default=1)
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_kg)
    sp = kgs.add_parser("answer", help="GraphRAG 作答")
    sp.add_argument("question")
    sp.add_argument("--graph", required=True)
    sp.add_argument("--hops", type=int, default=2)
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_kg)
    sp = kgs.add_parser("cypher", help="导出 Neo4j 脚本")
    sp.add_argument("--graph", required=True)
    sp.add_argument("--out", required=True)
    sp.set_defaults(func=cmd_kg)

    # ---- radiomics ----
    r = sub.add_parser("radiomics", help="影像组学（HuangSir 迁移）")
    rs = r.add_subparsers(dest="action", required=True)

    sp = rs.add_parser("run", help="step0–step6 端到端流水线")
    sp.add_argument("--root", required=True, help="数据根目录（含 images/ 与 masks/）")
    sp.add_argument("--out", default=None, help="产物根目录（默认 run 目录）")
    sp.add_argument("--clinical", default=None)
    sp.add_argument("--outcome", default=None)
    sp.add_argument("--time", default=None)
    sp.add_argument("--event", default=None)
    sp.add_argument("--task", default="auto", choices=["auto", "binary", "survival"])
    sp.add_argument("--label", type=int, default=1)
    sp.add_argument("--spacing", type=float, nargs=3, default=(1.0, 1.0, 1.0))
    sp.add_argument("--no-spacing", action="store_true", help="不重采样，保留原始间距")
    sp.add_argument("--normalize", default="zscore", choices=["zscore", "minmax", "ct_window"])
    sp.add_argument("--crop-margin", type=float, default=5.0, dest="crop_margin")
    sp.add_argument("--bin-width", type=float, default=25.0, dest="bin_width")
    sp.add_argument("--engine", default="auto", choices=["auto", "builtin", "pyradiomics"])
    sp.add_argument("--model", default="logit_np")
    sp.add_argument("--max-features", type=int, default=20, dest="max_features")
    sp.add_argument("--save-preprocessed", action="store_true", dest="save_preprocessed")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_radiomics)

    sp = rs.add_parser("extract", help="单例特征提取")
    sp.add_argument("--image", required=True)
    sp.add_argument("--mask", required=True)
    sp.add_argument("--label", type=int, default=1)
    sp.add_argument("--bin-width", type=float, default=25.0, dest="bin_width")
    sp.add_argument("--classes", default="firstorder,shape,glcm")
    sp.add_argument("--out", default=None)
    sp.set_defaults(func=cmd_radiomics)

    sp = rs.add_parser("convert", help="格式转换 → NIfTI")
    sp.add_argument("--src", required=True)
    sp.add_argument("--dst", required=True)
    sp.set_defaults(func=cmd_radiomics)

    sp = rs.add_parser("roi", help="瘤内/瘤周环/生境掩膜")
    sp.add_argument("--image", required=True)
    sp.add_argument("--mask", required=True)
    sp.add_argument("--rings", default="3,5")
    sp.add_argument("--habitat", type=int, default=0, help="生境分区数（0=不做）")
    sp.add_argument("--out", default=None)
    sp.set_defaults(func=cmd_radiomics)

    sp = rs.add_parser("texture", help="纹理特征图")
    sp.add_argument("--image", required=True)
    sp.add_argument("--mask", default=None)
    sp.add_argument("--kind", default="entropy", choices=["entropy", "contrast", "mean"])
    sp.add_argument("--out", default=None)
    sp.set_defaults(func=cmd_radiomics)

    sp = rs.add_parser("anonymize", help="四角脱敏（NIfTI/JPG）")
    sp.add_argument("--src", required=True)
    sp.add_argument("--dst", required=True)
    sp.add_argument("--frac", type=float, default=0.12)
    sp.set_defaults(func=cmd_radiomics)

    sp = rs.add_parser("parity", help="HuangSir 功能对照表")
    sp.add_argument("--out", default=None)
    sp.set_defaults(func=cmd_radiomics)

    # ---- agent ----
    a = sub.add_parser("agent", help="智能体")
    as_ = a.add_subparsers(dest="action", required=True)
    sp = as_.add_parser("run", help="执行任务")
    sp.add_argument("question")
    sp.add_argument("--max-steps", type=int, default=6, dest="max_steps")
    sp.add_argument("--dry-run", action="store_true", dest="dry_run")
    sp.add_argument("--regime", default=None,
                    help="研究阶段 R0_intake…R7_iterate；指定后只暴露该阶段工具并沉淀记忆")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_agent)
    sp = as_.add_parser("plan", help="离线建议工具")
    sp.add_argument("question")
    sp.set_defaults(func=cmd_agent)
    sp = as_.add_parser("skills", help="列出平台技能")
    sp.add_argument("--keyword", default=None)
    sp.set_defaults(func=cmd_agent)
    sp = as_.add_parser("regimes", help="列出研究阶段与门禁")
    sp.set_defaults(func=cmd_agent)
    sp = as_.add_parser("gate", help="检查某阶段门禁是否放行")
    sp.add_argument("regime")
    sp.add_argument("--artifact", default=None, help="该阶段产物路径")
    sp.set_defaults(func=cmd_agent)
    sp = as_.add_parser("mem", help="记忆检索与写入")
    mem = sp.add_subparsers(dest="mem_action", required=True)
    m1 = mem.add_parser("recall", help="检索历史经验")
    m1.add_argument("query")
    m1.add_argument("--kind", default=None, help="tool/planning/coding")
    m1.add_argument("--top-k", type=int, default=5, dest="top_k")
    m1.add_argument("--json", action="store_true")
    m1.set_defaults(func=cmd_agent)
    m2 = mem.add_parser("log", help="从轨迹表抽记忆")
    m2.add_argument("trace")
    m2.add_argument("--scope", default="project", choices=["project", "global"])
    m2.add_argument("--strategy", default="IMF", choices=["IMF", "CMA"])
    m2.add_argument("--json", action="store_true")
    m2.set_defaults(func=cmd_agent)
    m3 = mem.add_parser("stats", help="看记忆库容量")
    m3.set_defaults(func=cmd_agent)

    from . import cli_ext, cli_gaps

    cli_ext.register(sub)
    cli_gaps.register(sub)
    return ap


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return int(args.func(args) or 0)
    except Exception as exc:  # R 缺包/缺环境等可预期错误：给一句话，不刷堆栈
        try:
            from kunai_std.rbridge import REngineError
        except Exception:  # rbridge 可选
            REngineError = ()  # type: ignore[assignment]
        if REngineError and isinstance(exc, REngineError):
            print(f"R 引擎不可用：{exc}", file=sys.stderr)
            print("可改用 --engine python（默认 auto 在无 R 时已自动回退）。", file=sys.stderr)
            return 2
        raise


if __name__ == "__main__":
    raise SystemExit(main())
