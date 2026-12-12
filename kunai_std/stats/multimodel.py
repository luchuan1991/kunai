"""线性回归多模型策略：一个焦点暴露，多个递增校正模型。

对应 Zstats「线性回归多模型策略」
------------------------------
界面上的「增加回归模型 / 减少回归模型」就是逐个追加协变量组，得到 Model 1、2、3……
最后一个多因素模型是主结论，前面的模型用来展示"效应在逐步校正后是否稳定"。
这是观察性研究里回应混杂质疑最常用的排版方式（俗称"三模型表"或"四模型表"）。

三个必须守住的规矩
----------------
1. **所有模型用同一批完整样本**。若各模型各用自己的完整样本，样本一变、
   效应变化就分不清是"校正"还是"换了人"，审稿人一眼能看出来。
2. **报告效应随模型的变化幅度**，不只看最后一个 P。变化 >10% 说明存在实质混杂，
   需要在讨论里解释；几乎不变则是"稳健"的证据。
3. **R² 只在同一结局、同一样本下可比**，所以放同一张表的 ΔR² 才有意义。

支持结局
--------
``linear``（默认，连续型因变量，给 β 与 R²）、``logistic``（OR，McFadden 伪 R²）、
``cox``（HR，需 time/event）。界面上只列了连续型因变量，另外两种是顺带支持的扩展。
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats as st

from .common import parse_exports
from ..core.config import RunContext
from ..core.io import fmt_p, p_stars
from ..core.result import Result
from ..core.validate import coerce_binary, require_columns, binary_array
from .adjust import _fit_matrix_names
from .linear import design_matrix

_FAMILY_UNIT = {"linear": "β", "logistic": "OR", "cox": "HR"}


def _fit(
    data: pd.DataFrame,
    y: str,
    exposure: str,
    covariates: list[str],
    family: str,
    time: str | None,
    event: str | None,
) -> dict:
    """拟合一个模型，返回暴露各水平的效应、模型拟合指标。"""
    terms = [exposure, *covariates]
    X, names, refs = design_matrix(data, terms)
    out = _fit_matrix_names(X, names, data, y, family, time, event, )
    beta, se = np.asarray(out["beta"]), np.asarray(out["se"])
    idx = [i for i, nm in enumerate(names)
           if nm == exposure or nm.startswith(f"{exposure}=")]

    if family == "linear":
        yv = pd.to_numeric(data[y], errors="coerce").to_numpy(dtype=float)
        mask = np.isfinite(yv) & np.isfinite(X).all(axis=1)
        yv, Xm = yv[mask], X[mask]
        resid = yv - Xm @ beta
        rss = float(resid @ resid)
        tss = float(((yv - yv.mean()) ** 2).sum())
        n, p = len(yv), Xm.shape[1]
        r2 = 1 - rss / tss if tss > 0 else float("nan")
        adj = 1 - (1 - r2) * (n - 1) / max(n - p, 1) if np.isfinite(r2) else float("nan")
        aic = n * np.log(rss / n) + 2 * p if rss > 0 else float("nan")
    else:
        n = int(out["n"])
        ll = float(out["loglik"])
        p = X.shape[1]
        aic = -2 * ll + 2 * p
        # 伪 R²（McFadden）：1 − ll/ll₀，ll₀ 为仅截距（Cox 为无协变量偏似然）。
        # 它不等于线性回归的 R²，只能同结局同样本横向比较，故单独起名。
        ll0 = float("nan")
        if family == "logistic":
            yv = binary_array(data[y], y)
            p1 = float(yv.mean())
            if 0 < p1 < 1:
                ll0 = float(yv.sum() * np.log(p1) + (len(yv) - yv.sum()) * np.log(1 - p1))
        else:
            tv = pd.to_numeric(data[time], errors="coerce").to_numpy(dtype=float)
            ev = binary_array(data[event], event)
            ll0 = 0.0
            for ut in np.unique(tv[ev == 1]):
                risk = float((tv >= ut).sum())
                d = int(((tv == ut) & (ev == 1)).sum())
                if risk > 0:
                    ll0 += -d * np.log(risk)
        r2 = 1 - ll / ll0 if np.isfinite(ll0) and ll0 != 0 else float("nan")
        adj = float("nan")

    levels = []
    for i in idx:
        nm = names[i]
        b, s = float(beta[i]), float(se[i])
        z = b / s if s > 0 else float("nan")
        pval = float(2 * st.norm.sf(abs(z))) if np.isfinite(z) else float("nan")
        if family == "linear":
            est, lo, hi = b, b - 1.96 * s, b + 1.96 * s
        else:
            est, lo, hi = float(np.exp(b)), float(np.exp(b - 1.96 * s)), float(np.exp(b + 1.96 * s))
        levels.append({"level": nm.split("=", 1)[1] if "=" in nm else "",
                       "beta": b, "se": s, "p": pval,
                       "est": est, "lo": lo, "hi": hi})
    return {"levels": levels, "r2": r2, "adj_r2": adj, "aic": aic, "n": n,
            "names": names, "beta": beta, "se": se, "refs": refs}


def multi_model_strategy(
    df: pd.DataFrame,
    # Cox 模式只给 time/event（内部已有 outcome_col 兜底），但签名不给默认值
    # 就会被网页驱动判成"缺少必填参数 y"，这条入口在 Cox 下点不动
    y: str | None = None,
    exposure: str = "",
    models: list[list[str]] | None = None,
    run: RunContext | None = None,
    family: str = "linear",
    categorical: list[str] | None = None,
    time: str | None = None,
    event: str | None = None,
    digits: int = 3,
    plot: bool = True,
    export: str | tuple[str, ...] | None = None,
    r_code: bool = True,
) -> Result:
    """线性回归多模型策略（界面「线性回归多模型策略」）。

    参数
    ----
    ``y`` / ``exposure``
        连续型因变量与**焦点暴露因素**（界面各只有一个下拉框：研究问题只围绕一个暴露）。
    ``models``
        协变量分组列表，每个元素是一个模型的协变量集合，例如
        ``[["年龄", "性别"], ["年龄", "性别", "BMI", "CRP"]]``。
        函数会**自动在最前面加一个未校正模型（Model 1）**，所以传 2 组即得到 3 个模型。
        界面的「增加回归模型」= 往这个列表追加一组。
    ``categorical``
        强制按分类处理的变量（含暴露本身）。
    ``family``
        ``linear``（默认）/ ``logistic`` / ``cox``。
    ``digits`` / ``export`` / ``r_code`` / ``plot``
        小数位数、Excel/Word 导出、R 复现代码、跨模型森林图。

    输出
    ----
    ``models``：每个模型 × 暴露水平的效应、95%CI、P、相对 Model 1 的变化幅度；
    ``model_spec``：模型、协变量、n、R²、调整 R²、ΔR²、AIC；
    ``final_model``：最后一个多因素模型的全部系数（含协变量）；
    ``uni_model``：未校正模型（单因素）；
    ``forest_models``：跨模型森林图。
    """
    if family not in _FAMILY_UNIT:
        raise ValueError(f"family 只能是 {list(_FAMILY_UNIT)}")
    if not exposure:
        raise ValueError("请选择焦点暴露因素（exposure）")
    # 前端只有一个文本框（models 是嵌套列表，表单表达不了）：
    # 用 "Mn | Mn,V" 这种写法——竖线分层、逗号分变量，逐层对应 Model 2、Model 3…
    if isinstance(models, str):
        models = [[c.strip() for c in grp.replace("，", ",").split(",") if c.strip()]
                  for grp in models.replace("｜", "|").split("|") if grp.strip()]
    if not models:
        raise ValueError("至少给一组协变量（models），否则只有未校正模型，用 ols/uni_multivar 更直接")
    if family == "cox" and (not time or not event):
        raise ValueError("Cox 需要 time 与 event")

    model_sets: list[list[str]] = [[], *[list(m) for m in models]]
    flat = [c for m in model_sets for c in m]
    dup_expo = [c for c in flat if c == exposure]
    if dup_expo:
        raise ValueError(f"协变量里不能重复放入焦点暴露 {exposure}")
    # Cox 允许只给 time/event（y 可省），避免构造出 None 列名
    outcome_col = y or (time if family == "cox" else None)
    if not outcome_col:
        raise ValueError("需要连续型因变量 y")
    need = [c for c in dict.fromkeys([outcome_col, exposure, *flat,
                                      *([time] if time else []),
                                      *([event] if event else [])]) if c]
    require_columns(df, need, "线性回归多模型策略")

    data = df[need].copy()
    if family == "linear":
        data[y] = pd.to_numeric(data[y], errors="coerce")
    if family == "cox":
        data[event] = coerce_binary(data[event], event)
        data[time] = pd.to_numeric(data[time], errors="coerce")
    data = data.dropna()
    if len(data) < 20:
        raise ValueError(f"完整样本仅 {len(data)} 例，不足以拟合 {len(model_sets)} 个模型")

    title = {"linear": "线性回归多模型策略", "logistic": "Logistic 回归多模型策略",
             "cox": "Cox 回归多模型策略"}[family]
    res = Result.create(title, run, family=family, n=int(len(data)),
                        n_models=len(model_sets), exposure=exposure)
    unit = _FAMILY_UNIT[family]

    fitted: list[dict] = []
    for k, covs in enumerate(model_sets, start=1):
        try:
            fit = _fit(data, y, exposure, covs, family, time, event)
        except Exception as exc:
            res.warn(f"模型 {k} 拟合失败：{type(exc).__name__}: {exc}")
            fitted.append({})
            continue
        fit["k"] = k
        fit["covs"] = covs
        fitted.append(fit)

    if not fitted or not fitted[0].get("levels"):
        raise ValueError("未校正模型都拟合失败，请检查数据")

    base = {lv["level"]: lv["est"] for lv in fitted[0]["levels"]}

    # ---- 模型效应表 ----
    rows, spec_rows, forest_rows = [], [], []
    r2_col = "R²" if family == "linear" else "伪R²(McFadden)"
    for fit in fitted:
        if not fit.get("levels"):
            continue
        k = fit["k"]
        cov_text = "未校正" if not fit["covs"] else "、".join(fit["covs"])
        spec_rows.append({
            "模型": f"Model {k}", "协变量": cov_text, "协变量数": len(fit["covs"]),
            "n": fit["n"],
            r2_col: round(fit["r2"], digits) if np.isfinite(fit["r2"]) else "-",
            "调整R²": round(fit["adj_r2"], digits) if np.isfinite(fit["adj_r2"]) else "-",
            "AIC": round(fit["aic"], 1) if np.isfinite(fit["aic"]) else "-",
        })
        for lv in fit["levels"]:
            change = (lv["est"] - base.get(lv["level"], np.nan)) / abs(base.get(lv["level"], np.nan)) * 100 \
                if base.get(lv["level"]) not in (None, 0) else float("nan")
            rows.append({
                "模型": f"Model {k}",
                "暴露水平": lv["level"] or exposure,
                f"{unit}(95%CI)": f"{lv['est']:.{digits}f}"
                                 f" ({lv['lo']:.{digits}f}–{lv['hi']:.{digits}f})",
                "P值": fmt_p(lv["p"]) + p_stars(lv["p"]),
                "相对Model1变化%": ("-" if not np.isfinite(change) or k == 1
                                    else f"{change:+.1f}%"),
            })
            if lv["level"] in {"", exposure}:
                forest_rows.append({"label": f"Model {k}：" + ("未校正" if not fit["covs"]
                                                            else "、".join(fit["covs"])[:24]),
                                    "est": lv["est"], "lo": lv["lo"], "hi": lv["hi"],
                                    "p": lv["p"]})
    models_tbl = pd.DataFrame(rows)
    spec_tbl = pd.DataFrame(spec_rows)
    if len(spec_tbl) > 1:
        spec_tbl[f"Δ{r2_col}"] = [None, *[
            round(float(spec_tbl[r2_col].iloc[i]) - float(spec_tbl[r2_col].iloc[i - 1]), digits)
            if str(spec_tbl[r2_col].iloc[i]) not in {"-", "nan"}
            and str(spec_tbl[r2_col].iloc[i - 1]) not in {"-", "nan"} else "-"
            for i in range(1, len(spec_tbl))]]
        spec_tbl[f"Δ{r2_col}"] = spec_tbl[f"Δ{r2_col}"].fillna("-")
    if family != "linear":
        spec_tbl = spec_tbl.drop(columns=["调整R²"])
    res.add_table("models", models_tbl)
    res.add_table("model_spec", spec_tbl)

    # ---- 单因素模型与最后模型 ----
    res.add_table("uni_model", pd.DataFrame([{
        "暴露水平": lv["level"] or exposure,
        f"{unit}(95%CI)": f"{lv['est']:.{digits}f} ({lv['lo']:.{digits}f}–{lv['hi']:.{digits}f})",
        "P值": fmt_p(lv["p"]) + p_stars(lv["p"]),
    } for lv in fitted[0]["levels"]]))

    last = fitted[-1]
    if last.get("names"):
        coef_rows = []
        for i, nm in enumerate(last["names"]):
            b, s = float(last["beta"][i]), float(last["se"][i])
            if family == "linear":
                est, lo, hi = b, b - 1.96 * s, b + 1.96 * s
            else:
                est, lo, hi = np.exp(b), np.exp(b - 1.96 * s), np.exp(b + 1.96 * s)
            z = b / s if s > 0 else float("nan")
            pv = float(2 * st.norm.sf(abs(z))) if np.isfinite(z) else float("nan")
            coef_rows.append({
                "变量": nm, f"{unit}": round(float(est), digits),
                "95%CI": f"{lo:.{digits}f}–{hi:.{digits}f}",
                "P值": fmt_p(pv) + p_stars(pv),
            })
        res.add_table("final_model", pd.DataFrame(coef_rows))
        if last["refs"]:
            res.add_text("分类变量参考水平：" +
                         "；".join(f"{k}={v}" for k, v in last["refs"].items()))

    # ---- 结论文字 ----
    last_lv = {lv["level"]: lv for lv in last.get("levels", [])}
    changed = [r for r in rows if r["相对Model1变化%"] not in {"-"}
               and abs(float(r["相对Model1变化%"].rstrip("%"))) >= 10]
    res.add_text(
        f"以 {exposure} 为焦点暴露，共拟合 {len(fitted)} 个模型，全部使用同一完整样本 n={len(data)}。"
    )
    for fit in fitted:
        if fit.get("levels"):
            lv = fit["levels"][0]
            ptxt = fmt_p(lv["p"])
            res.add_text(
                f"Model {fit['k']}（{'未校正' if not fit['covs'] else '、'.join(fit['covs'])}）："
                f"{unit}={lv['est']:.{digits}f}（95%CI {lv['lo']:.{digits}f}–{lv['hi']:.{digits}f}），"
                f"P{'' if ptxt.startswith('<') else '='}{ptxt}。"
            )
    if changed:
        res.add_text(
            "以下模型的暴露效应相对未校正模型变化 ≥10%，提示存在实质混杂（或中介）："
            + "、".join(f"Model {r['模型'].split()[-1]}" for r in changed) + "。"
        )
    else:
        res.add_text("各模型效应相对未校正模型变化均 <10%，说明校正协变量后结论稳定。")
    if last_lv and last["covs"]:
        res.add_text("主结论以最后一个多因素模型为准；前面的模型用于展示校正过程的稳健性。")
    if len(model_sets) == 2:
        res.add_text("只有未校正 + 一个多因素模型，建议至少再追加一组递进协变量（如先人口学、再临床指标），"
                     "否则无法回应\"是否漏校正\"的质疑。")

    # ---- 森林图 ----
    if plot and len(forest_rows) >= 2:
        from .forest import forest_plot

        forest_plot(forest_rows, unit=unit, title=f"{exposure} 在多模型中的效应",
                    label="forest_models", res=res, digits=digits,
                    sort="none", show_values=True)

    if r_code:
        _write_r(res, data, y, exposure, model_sets, family, time, event, unit)

    if export:
        _export(res, export)
    res.save()
    return res


def _write_r(res: Result, data: pd.DataFrame, y: str, exposure: str,
             model_sets: list[list[str]], family: str, time: str | None,
             event: str | None, unit: str) -> None:
    """写出可复现的 R 脚本（界面的「R语言…回归结果复现」页签）。"""
    q = lambda s: f"`{s}`"  # noqa: E731

    keep = [c for c in dict.fromkeys([y, exposure, *[c for m in model_sets for c in m],
                                      *([time] if time else []), *([event] if event else [])])
            if c in data.columns]
    data_path = res.run.dir / f"{res.run.run_id}_data.csv"
    data[keep].to_csv(data_path, index=False, encoding="utf-8-sig")

    label = {"linear": "线性回归", "logistic": "Logistic 回归", "cox": "Cox 回归"}[family]
    head = [f"# 由 kunai_std 生成：{label}多模型策略复现代码"]
    if family == "cox":
        head.append("library(survival)")
    lines = [*head,
             f'd <- read.csv("{data_path.name}", check.names = FALSE, fileEncoding = "UTF-8-BOM")',
             ""]
    for k, covs in enumerate(model_sets, start=1):
        rhs = " + ".join([q(exposure), *[q(c) for c in covs]]) if covs else q(exposure)
        # 暴露若是分类变量，系数行名会是"变量水平"，用 grep 前缀匹配更稳
        pick = (f'cf{k} <- summary(m{k})$coefficients; '
                f'cf{k}[grep("^{exposure}", rownames(cf{k})), c(1, 4)]')
        if family == "linear":
            lines += [f"m{k} <- lm({q(y)} ~ {rhs}, data = d)",
                      f"{pick}   # {unit} 与 P"]
        elif family == "logistic":
            lines += [f"m{k} <- glm({q(y)} ~ {rhs}, data = d, family = binomial())",
                      f"cf{k} <- exp(cbind(OR = coef(m{k}), confint(m{k})))",
                      f'cf{k}[grep("^{exposure}", rownames(cf{k})), ]']
        else:
            lines += [f"m{k} <- coxph(Surv({q(time)}, {q(event)}) ~ {rhs}, data = d)",
                      f"cf{k} <- summary(m{k})$conf.int",
                      f'cf{k}[grep("^{exposure}", rownames(cf{k})), ]']
        lines.append("")
    ms = ", ".join(f"m{k}" for k in range(1, len(model_sets) + 1))
    if family == "linear":
        lines += ["# 模型比较（同一完整样本，可直接横向比较）",
                  f"sapply(list({ms}), function(m) summary(m)$r.squared)",
                  f"sapply(list({ms}), AIC)"]
    elif family == "logistic":
        lines += ["# 伪 R²（McFadden）与 AIC",
                  f"sapply(list({ms}), function(m) 1 - m$deviance / m$null.deviance)",
                  f"sapply(list({ms}), AIC)"]
    else:
        lines += ["# 伪 R²（McFadden）与 AIC：coxph 没有 r.squared",
                  f"sapply(list({ms}), function(m) 1 - m$loglik[2] / m$loglik[1])",
                  f"sapply(list({ms}), AIC)"]
    path = res.run.dir / "analysis.R"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    res.add_metric("r_code", str(path))
    res.add_text(f"R 复现代码：{path.name}（配套数据 {data_path.name}）。")


def _export(res: Result, export) -> None:
    exports = parse_exports(export)
    if not exports:
        return
    from ._docx_table import write_docx_table
    from ._xlsx_table import write_xlsx_table

    files: list[str] = []
    for key in ("models", "model_spec", "final_model"):
        if key not in res.tables:
            continue
        t = res.tables[key]
        if "excel" in exports:
            files.append(str(write_xlsx_table(res.run.tables_dir / f"{key}.xlsx",
                                              t.astype(str).values.tolist(),
                                              sheet_name=key[:28])))
        if "word" in exports:
            files.append(str(write_docx_table(res.run.tables_dir / f"{key}.docx",
                                              [list(t.columns)] + t.astype(str).values.tolist(),
                                              title="表 线性回归多模型策略")))
    if files:
        res.add_metric("files", files)
