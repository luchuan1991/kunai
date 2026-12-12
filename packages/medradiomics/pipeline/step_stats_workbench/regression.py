"""Univariable and multivariable regression, with the model chosen by the outcome.

    survival (time + event)  -> Cox proportional hazards   -> HR
    binary outcome           -> logistic regression        -> OR
    continuous outcome       -> ordinary least squares     -> beta

The output is the table every clinical paper carries: one row per variable, with
univariable and multivariable effects side by side. Categorical predictors are
dummy coded against an explicit reference level, and the reference level gets its
own printed row — leaving it out is the single most common way these tables
become unreadable.

Guardrails that a naive implementation skips, and reviewers do not:

* events-per-variable is checked before fitting a multivariable model, because a
  Cox model with 8 events and 12 covariates will happily return numbers;
* perfect separation in logistic regression is caught and reported rather than
  being emitted as an OR of 4.6 x 10^7;
* continuous predictors are *not* silently standardised, so an HR reads per one
  natural unit of the variable.
"""

from __future__ import annotations

import warnings
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from medradiomics.pipeline.core.dependency_compat import ensure_lifelines_formulaic_compatibility

from . import fmt
from .errors import StatsInputError
from .i18n import DEFAULT_LANGUAGE, label
from .schema_detect import encode_event_series
from .var_types import (
    BINARY,
    CATEGORICAL_TYPES,
    CONTINUOUS,
    NOMINAL,
    ORDINAL,
    classify_table,
)


LOGISTIC = "logistic"
COX = "cox"
LINEAR = "linear"

# Rule of thumb from Peduzzi et al.: fewer than 10 events per variable and the
# effect estimates are not trustworthy. We warn rather than refuse.
MIN_EVENTS_PER_VARIABLE = 10


def _design_matrix(
    frame: pd.DataFrame,
    variables: List[str],
    profile: Dict[str, Dict[str, object]],
) -> Tuple[pd.DataFrame, Dict[str, Dict[str, object]]]:
    """Dummy-code categoricals; keep a map from design column back to source."""

    pieces = []  # type: List[pd.DataFrame]
    mapping = {}  # type: Dict[str, Dict[str, object]]

    for variable in variables:
        var_type = str(profile.get(variable, {}).get("type", ""))
        series = frame[variable]

        if var_type == CONTINUOUS:
            column = pd.to_numeric(series, errors="coerce").rename(variable)
            pieces.append(column.to_frame())
            mapping[variable] = {
                "source": variable,
                "type": var_type,
                "level": None,
                "reference": None,
            }
            continue

        if var_type not in CATEGORICAL_TYPES:
            continue

        levels = list(pd.unique(series.dropna()))
        try:
            levels = sorted(levels)
        except TypeError:
            levels = sorted(levels, key=lambda value: str(value))
        if len(levels) < 2:
            continue

        reference = levels[0]
        for level in levels[1:]:
            design_name = "{0}::{1}".format(variable, level)
            indicator = (series == level).astype(float)
            indicator[series.isna()] = np.nan
            pieces.append(indicator.rename(design_name).to_frame())
            mapping[design_name] = {
                "source": variable,
                "type": var_type,
                "level": level,
                "reference": reference,
            }

    if not pieces:
        return pd.DataFrame(index=frame.index), mapping
    return pd.concat(pieces, axis=1), mapping


def _fit_logistic(design: pd.DataFrame, outcome: pd.Series) -> Dict[str, object]:
    import statsmodels.api as sm

    exog = sm.add_constant(design, has_constant="add")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            model = sm.Logit(outcome, exog)
            result = model.fit(disp=0, maxiter=200)
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "error": str(exc)}

    params = result.params
    confidence = result.conf_int()
    separated = bool((params.abs() > 15).any())

    effects = {}
    for name in design.columns:
        if name not in params.index:
            continue
        effects[name] = {
            "estimate": float(np.exp(params[name])),
            "lower": float(np.exp(confidence.loc[name, 0])),
            "upper": float(np.exp(confidence.loc[name, 1])),
            "p": float(result.pvalues[name]),
            "coef": float(params[name]),
        }
    return {
        "ok": True,
        "effects": effects,
        "separated": separated,
        "converged": bool(getattr(result, "mle_retvals", {}).get("converged", True)),
        "n": int(len(outcome)),
        "pseudoR2": float(getattr(result, "prsquared", float("nan"))),
    }


def _fit_linear(design: pd.DataFrame, outcome: pd.Series) -> Dict[str, object]:
    import statsmodels.api as sm

    exog = sm.add_constant(design, has_constant="add")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            result = sm.OLS(outcome, exog).fit()
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "error": str(exc)}

    confidence = result.conf_int()
    effects = {}
    for name in design.columns:
        if name not in result.params.index:
            continue
        effects[name] = {
            "estimate": float(result.params[name]),
            "lower": float(confidence.loc[name, 0]),
            "upper": float(confidence.loc[name, 1]),
            "p": float(result.pvalues[name]),
            "coef": float(result.params[name]),
        }
    return {
        "ok": True,
        "effects": effects,
        "separated": False,
        "n": int(len(outcome)),
        "r2": float(result.rsquared),
    }


def _fit_cox(
    design: pd.DataFrame,
    duration: pd.Series,
    event: pd.Series,
) -> Dict[str, object]:
    ensure_lifelines_formulaic_compatibility()
    from lifelines import CoxPHFitter

    frame = design.copy()
    frame["__duration__"] = pd.to_numeric(duration, errors="coerce")
    frame["__event__"] = pd.to_numeric(event, errors="coerce")
    frame = frame.dropna()
    # lifelines rejects non-positive durations outright.
    frame = frame[frame["__duration__"] > 0]
    if frame.empty or int(frame["__event__"].sum()) < 2:
        return {"ok": False, "error": "有效事件数不足，无法拟合 Cox 模型"}

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        used_penalizer = 0.0
        try:
            fitter = CoxPHFitter(penalizer=0.0)
            fitter.fit(frame, duration_col="__duration__", event_col="__event__")
        except Exception:  # noqa: BLE001
            # A tiny ridge penalty rescues near-collinear designs that would
            # otherwise fail outright; it is reported in the model note.
            try:
                used_penalizer = 0.1
                fitter = CoxPHFitter(penalizer=used_penalizer)
                fitter.fit(frame, duration_col="__duration__", event_col="__event__")
            except Exception as exc:  # noqa: BLE001
                return {"ok": False, "error": str(exc)}

    summary = fitter.summary
    effects = {}
    for name in design.columns:
        if name not in summary.index:
            continue
        row = summary.loc[name]
        effects[name] = {
            "estimate": float(row["exp(coef)"]),
            "lower": float(row["exp(coef) lower 95%"]),
            "upper": float(row["exp(coef) upper 95%"]),
            "p": float(row["p"]),
            "coef": float(row["coef"]),
        }
    return {
        "ok": True,
        "effects": effects,
        "separated": False,
        "n": int(len(frame)),
        "events": int(frame["__event__"].sum()),
        "cIndex": float(fitter.concordance_index_),
        "penalizer": used_penalizer,
    }


def _resolve_model(
    table: pd.DataFrame,
    outcome: str,
    time_column: str,
    event_column: str,
    profile: Dict[str, Dict[str, object]],
) -> str:
    if time_column and event_column:
        return COX
    if not outcome:
        raise StatsInputError("必须指定结局变量，或指定生存时间与生存状态列。")
    outcome_type = str(profile.get(outcome, {}).get("type", ""))
    if outcome_type == BINARY:
        return LOGISTIC
    if outcome_type == CONTINUOUS:
        return LINEAR
    raise StatsInputError(
        "结局变量「{0}」是{1}，回归分析只支持二分类或连续结局。".format(outcome, outcome_type)
    )


def build_regression_table(
    table: pd.DataFrame,
    variables: List[str],
    outcome: str = "",
    time_column: str = "",
    event_column: str = "",
    profile: Optional[Dict[str, Dict[str, object]]] = None,
    language: str = DEFAULT_LANGUAGE,
    univariable_p_threshold: float = 0.05,
    multivariable_variables: Optional[List[str]] = None,
    max_categories: int = 10,
    run_multivariable: bool = True,
) -> Dict[str, object]:
    """Univariable + multivariable regression, rendered as one three-line table."""

    if not variables:
        raise StatsInputError("没有可纳入回归分析的自变量。")

    profile = profile or classify_table(table, max_categories=max_categories)
    model = _resolve_model(table, outcome, time_column, event_column, profile)

    reserved = set([outcome, time_column, event_column])
    candidates = [
        variable
        for variable in variables
        if variable in table.columns
        and variable not in reserved
        and str(profile.get(variable, {}).get("type", ""))
        in (CONTINUOUS, BINARY, ORDINAL, NOMINAL)
    ]
    if not candidates:
        raise StatsInputError("所选自变量都不能进入回归分析。")

    warnings_out = []  # type: List[str]

    # ---- outcome vectors -------------------------------------------------------------
    if model == COX:
        duration_all = pd.to_numeric(table[time_column], errors="coerce")
        event_all = encode_event_series(table[event_column])
        total_events = int(pd.to_numeric(event_all, errors="coerce").fillna(0).sum())
        effect_key = "effect_hr"
        model_key = "model_cox"
    elif model == LOGISTIC:
        outcome_series = table[outcome]
        levels = list(pd.unique(outcome_series.dropna()))
        try:
            levels = sorted(levels)
        except TypeError:
            levels = sorted(levels, key=lambda value: str(value))
        positive = levels[-1]
        outcome_all = outcome_series.map(
            lambda value: float("nan") if pd.isna(value) else (1.0 if value == positive else 0.0)
        )
        total_events = int(pd.to_numeric(outcome_all, errors="coerce").fillna(0).sum())
        effect_key = "effect_or"
        model_key = "model_logistic"
        warnings_out.append(
            "Logistic 回归以「{0} = {1}」为阳性结局。".format(outcome, positive)
        )
    else:
        outcome_all = pd.to_numeric(table[outcome], errors="coerce")
        total_events = int(outcome_all.notna().sum())
        effect_key = "effect_beta"
        model_key = "model_linear"

    # ---- univariable pass -------------------------------------------------------------
    univariable = {}  # type: Dict[str, Dict[str, object]]
    univariable_source_p = {}  # type: Dict[str, float]

    for variable in candidates:
        design, mapping = _design_matrix(table, [variable], profile)
        if design.empty or design.shape[1] == 0:
            continue

        if model == COX:
            fitted = _fit_cox(design, duration_all, event_all)
        else:
            joined = pd.concat([design, outcome_all.rename("__y__")], axis=1).dropna()
            if joined.empty or joined["__y__"].nunique() < 2:
                continue
            endog = joined["__y__"]
            exog = joined.drop(columns=["__y__"])
            fitted = (
                _fit_logistic(exog, endog) if model == LOGISTIC else _fit_linear(exog, endog)
            )

        if not fitted.get("ok"):
            warnings_out.append("变量「{0}」单因素拟合失败：{1}".format(variable, fitted.get("error", "")))
            continue
        if fitted.get("separated"):
            warnings_out.append(
                "变量「{0}」出现完全分离，OR 不可信，已从多因素候选中剔除。".format(variable)
            )
            continue
        if model == LOGISTIC and not fitted.get("converged", True):
            warnings_out.append(
                "变量「{0}」的 Logistic 回归未收敛，结果仅供诊断，未纳入多因素筛选。".format(
                    variable
                )
            )
            continue
        if model == COX and float(fitted.get("penalizer", 0.0) or 0.0) > 0:
            warnings_out.append(
                "变量「{0}」的 Cox 模型因普通拟合失败，使用 ridge penalizer={1}；"
                "效应值属于惩罚估计。".format(variable, fitted.get("penalizer"))
            )

        effects = fitted.get("effects", {})
        univariable[variable] = {"effects": effects, "mapping": mapping}
        # A categorical variable contributes several design columns; the variable
        # enters multivariable screening if any of its levels is significant.
        p_values = [
            float(entry["p"]) for entry in effects.values() if entry.get("p") is not None
        ]
        if p_values:
            univariable_source_p[variable] = min(p_values)

    if not univariable:
        raise StatsInputError("所有自变量的单因素回归都失败了，请检查数据。")

    # ---- multivariable pass -----------------------------------------------------------
    if multivariable_variables is not None:
        selected = [
            variable for variable in multivariable_variables if variable in univariable
        ]
        selection_note = label("foot_multivariable_manual", language)
    else:
        selected = [
            variable
            for variable in candidates
            if univariable_source_p.get(variable, 1.0) < float(univariable_p_threshold)
        ]
        selection_note = label(
            "foot_multivariable", language, threshold=univariable_p_threshold
        )

    multivariable = {}  # type: Dict[str, Dict[str, object]]
    multivariable_meta = {}  # type: Dict[str, object]

    if run_multivariable and selected:
        design, mapping = _design_matrix(table, selected, profile)
        parameter_count = int(design.shape[1])

        if model in (COX, LOGISTIC) and parameter_count > 0:
            if model == COX:
                epv_frame = design.copy()
                epv_frame["__duration__"] = duration_all
                epv_frame["__event__"] = event_all
                epv_frame = epv_frame.dropna()
                epv_frame = epv_frame[epv_frame["__duration__"] > 0]
                effective_events = int(epv_frame["__event__"].sum())
                effective_total = int(len(epv_frame))
                event_basis = effective_events
            else:
                epv_frame = pd.concat(
                    [design, outcome_all.rename("__event__")], axis=1
                ).dropna()
                effective_events = int(epv_frame["__event__"].sum())
                effective_total = int(len(epv_frame))
                event_basis = min(effective_events, effective_total - effective_events)
            epv = float(event_basis) / float(parameter_count)
            if epv < MIN_EVENTS_PER_VARIABLE:
                warnings_out.append(
                    "多因素模型 complete-case EPV = {0:.1f}（有效事件基数 {1} / 参数 {2}），"
                    "低于 10 的经验下限，效应估计可能过拟合。".format(
                        epv, event_basis, parameter_count
                    )
                )
            multivariable_meta["eventsPerVariable"] = round(epv, 2)
            multivariable_meta["completeCaseN"] = effective_total
            multivariable_meta["completeCaseEvents"] = effective_events

        if model == COX:
            fitted = _fit_cox(design, duration_all, event_all)
        else:
            joined = pd.concat([design, outcome_all.rename("__y__")], axis=1).dropna()
            if joined.empty or joined["__y__"].nunique() < 2:
                fitted = {"ok": False, "error": "多因素模型没有可用样本"}
            else:
                endog = joined["__y__"]
                exog = joined.drop(columns=["__y__"])
                fitted = (
                    _fit_logistic(exog, endog)
                    if model == LOGISTIC
                    else _fit_linear(exog, endog)
                )

        if fitted.get("ok"):
            multivariable = {"effects": fitted.get("effects", {}), "mapping": mapping}
            multivariable_meta["n"] = fitted.get("n")
            multivariable_meta["events"] = fitted.get("events")
            multivariable_meta["cIndex"] = fitted.get("cIndex")
            multivariable_meta["pseudoR2"] = fitted.get("pseudoR2")
            multivariable_meta["r2"] = fitted.get("r2")
            multivariable_meta["penalizer"] = fitted.get("penalizer")
            if fitted.get("separated"):
                warnings_out.append("多因素模型出现完全分离，结果不可信。")
            if model == LOGISTIC and not fitted.get("converged", True):
                warnings_out.append("多因素 Logistic 模型未收敛，结果不可信。")
            if model == COX and float(fitted.get("penalizer", 0.0) or 0.0) > 0:
                warnings_out.append(
                    "多因素 Cox 普通拟合失败，已使用 ridge penalizer={0}；"
                    "表中 HR 为惩罚估计。".format(fitted.get("penalizer"))
                )
        else:
            warnings_out.append("多因素模型拟合失败：{0}".format(fitted.get("error", "")))
    elif run_multivariable:
        warnings_out.append(
            "没有变量满足多因素纳入标准（单因素 P < {0}）。".format(univariable_p_threshold)
        )

    # ---- assemble the table -----------------------------------------------------------
    show_multivariable = bool(multivariable)
    columns = [
        {"key": "variable", "label": label("characteristic", language), "align": "left"},
        {"key": "uni_effect", "label": label(effect_key, language), "align": "center"},
        {"key": "uni_p", "label": label("p_value", language), "align": "center"},
    ]
    if show_multivariable:
        columns.append(
            {"key": "multi_effect", "label": label(effect_key, language), "align": "center"}
        )
        columns.append({"key": "multi_p", "label": label("p_value", language), "align": "center"})

    # A two-level header would be ideal here; a group band row keeps it single-level
    # while still telling the reader which pair of columns is which.
    band_cells = {
        "variable": "",
        "uni_effect": label("univariable", language),
        "uni_p": "",
    }
    if show_multivariable:
        band_cells["multi_effect"] = label("multivariable", language)
        band_cells["multi_p"] = ""

    rows = [{"cells": band_cells, "indent": 0, "bold": True}]
    records = []  # type: List[Dict[str, object]]

    multivariable_effects = multivariable.get("effects", {}) if show_multivariable else {}

    for variable in candidates:
        if variable not in univariable:
            continue
        entry = univariable[variable]
        effects = entry["effects"]
        mapping = entry["mapping"]
        var_type = str(profile.get(variable, {}).get("type", ""))

        design_names = [
            name for name in mapping if str(mapping[name]["source"]) == variable
        ]
        if not design_names:
            continue

        if var_type == CONTINUOUS:
            name = design_names[0]
            uni = effects.get(name, {})
            multi = multivariable_effects.get(name, {})
            cells = {
                "variable": variable,
                "uni_effect": fmt.effect_with_ci(
                    uni.get("estimate"), uni.get("lower"), uni.get("upper")
                ),
                "uni_p": fmt.p_value(uni.get("p")),
            }
            if show_multivariable:
                cells["multi_effect"] = (
                    fmt.effect_with_ci(multi.get("estimate"), multi.get("lower"), multi.get("upper"))
                    if multi
                    else fmt.NOT_AVAILABLE
                )
                cells["multi_p"] = fmt.p_value(multi.get("p")) if multi else fmt.NOT_AVAILABLE
            rows.append({"cells": cells, "indent": 0, "bold": False})
            records.append(
                {
                    "variable": variable,
                    "level": None,
                    "type": var_type,
                    "univariable": uni,
                    "multivariable": multi,
                }
            )
            continue

        # Categorical: header row, then the reference level, then each contrast.
        header_cells = {"variable": variable, "uni_effect": "", "uni_p": ""}
        if show_multivariable:
            header_cells["multi_effect"] = ""
            header_cells["multi_p"] = ""
        rows.append({"cells": header_cells, "indent": 0, "bold": False})

        reference = mapping[design_names[0]]["reference"]
        reference_cells = {
            "variable": str(reference),
            "uni_effect": label("reference", language),
            "uni_p": "",
        }
        if show_multivariable:
            reference_cells["multi_effect"] = label("reference", language)
            reference_cells["multi_p"] = ""
        rows.append({"cells": reference_cells, "indent": 1, "bold": False})

        for name in design_names:
            level = mapping[name]["level"]
            uni = effects.get(name, {})
            multi = multivariable_effects.get(name, {})
            cells = {
                "variable": str(level),
                "uni_effect": fmt.effect_with_ci(
                    uni.get("estimate"), uni.get("lower"), uni.get("upper")
                ),
                "uni_p": fmt.p_value(uni.get("p")),
            }
            if show_multivariable:
                cells["multi_effect"] = (
                    fmt.effect_with_ci(multi.get("estimate"), multi.get("lower"), multi.get("upper"))
                    if multi
                    else fmt.NOT_AVAILABLE
                )
                cells["multi_p"] = fmt.p_value(multi.get("p")) if multi else fmt.NOT_AVAILABLE
            rows.append({"cells": cells, "indent": 1, "bold": False})
            records.append(
                {
                    "variable": variable,
                    "level": str(level),
                    "reference": str(reference),
                    "type": var_type,
                    "univariable": uni,
                    "multivariable": multi,
                }
            )

    outcome_label = outcome if outcome else "{0}".format(time_column)
    if model == COX:
        outcome_label = "{0} / {1}".format(time_column, event_column)

    title = label(
        "title_regression",
        language,
        outcome=outcome_label,
        model=label(model_key, language),
    )

    footnotes = []  # type: List[str]
    if show_multivariable:
        footnotes.append(selection_note)
    footnotes.append(
        label("foot_abbrev_hr" if model == COX else "foot_abbrev_or", language)
        if model in (COX, LOGISTIC)
        else ""
    )
    footnotes.append(label("foot_significance", language))
    footnotes.extend(warnings_out)
    footnotes = [note for note in footnotes if str(note).strip()]

    return {
        "kind": "regression",
        "title": title,
        "columns": columns,
        "rows": rows,
        "footnotes": footnotes,
        "records": records,
        "model": model,
        "outcome": outcome_label,
        "multivariableSelected": selected,
        "multivariableMeta": multivariable_meta,
        "warnings": warnings_out,
        "language": language,
    }


__all__ = ["COX", "LINEAR", "LOGISTIC", "build_regression_table"]
