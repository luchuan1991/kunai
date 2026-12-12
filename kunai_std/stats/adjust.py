"""混杂偏倚控制：粗模型 → 部分校正 → 全校正的三模型递进表（线性 / Logistic / Cox）。

为什么必须给三列
--------------
审稿人看观察性研究只认这一张表：**未校正、部分校正、全校正**。
如果只报全校正模型，无法判断结论是不是被某几个变量"调"出来的；
如果只报粗模型，则明显存在混杂。三列并列，结论稳健性一目了然。

实现要点
--------
* 三个模型用**同一批样本**（按所有变量完整观测计算），否则样本不同会导致不可比的"伪变化"
* 线性给 β、Logistic 给 OR、Cox 给 HR，统一附 95%CI 与 P
* 暴露为等级变量时自动补 **P for trend**（以等级得分作连续变量检验）
* 分类暴露按哑变量展开，表里逐水平列出，参考水平写进表注

与 ``ols``/``logit``/``survival_analysis`` 的分工：那两个是"单模型全表"，
本模块是"多模型一张表"，专用于混杂控制与敏感性分析。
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
from .linear import design_matrix
from .logistic import logit_fit
from .survival import cox_fit

FAMILIES = {"linear": "线性回归（β）", "logistic": "Logistic（OR）", "cox": "Cox（HR）"}


def _fit_matrix_names(X: np.ndarray, names: list[str], df: pd.DataFrame, y: str,
                      family: str, time: str | None, event: str | None) -> dict:
    """按给定设计矩阵拟合，返回 β/SE/对数似然。供亚组交互检验复用。"""
    X = np.asarray(X, dtype=float)
    if family == "linear":
        yv = pd.to_numeric(df[y], errors="coerce").to_numpy(dtype=float)
        mask = np.isfinite(yv) & np.isfinite(X).all(axis=1)
        X, yv = X[mask], yv[mask]
        beta, *_ = np.linalg.lstsq(X, yv, rcond=None)
        resid = yv - X @ beta
        dof = max(len(yv) - X.shape[1], 1)
        rss = float(resid @ resid)
        sigma2 = rss / dof
        se = np.sqrt(np.maximum(np.diag(np.linalg.pinv(X.T @ X)) * sigma2, 0))
        # 似然比检验必须用 MLE 的 σ²（除以 n，而不是 n−k）：
        # 若用自由度校正的 σ²，加入无用变量会使 loglik 变小，LRT 出现负值被截成 P=1，
        # 单因素筛选就会漏掉真正相关的变量。
        sigma2_mle = rss / max(len(yv), 1)
        loglik = (-0.5 * len(yv) * (np.log(2 * np.pi * sigma2_mle) + 1)
                  if sigma2_mle > 0 else float("nan"))
        return {"beta": beta, "se": se, "loglik": float(loglik), "n": int(len(yv)),
                "k": X.shape[1], "cov": np.linalg.pinv(X.T @ X) * sigma2}
    if family == "logistic":
        yv = coerce_binary(df[y], y).astype(float).to_numpy()
        fit = logit_fit(X, yv)
        return {"beta": fit["beta"], "se": fit["se"], "loglik": fit["loglik"],
                "n": int(fit["n"]), "events": int(yv.sum()), "k": X.shape[1], "cov": fit["cov"]}
    if not time or not event:
        raise ValueError("Cox 模型需要 time 与 event 列名")
    yv = binary_array(df[event], event)
    t = pd.to_numeric(df[time], errors="coerce").to_numpy(dtype=float)
    if X.shape[1] <= 1:
        # 零协变量的 Cox（空模型）：只需偏似然，用于 LRT 的参照模型
        ll = 0.0
        for ut in np.unique(t[yv == 1]):
            risk = t >= ut
            d = int(((t == ut) & (yv == 1)).sum())
            if risk.sum() > 0:
                ll += -d * np.log(float(risk.sum()))
        return {"beta": np.zeros(1), "se": np.zeros(1), "loglik": float(ll),
                "n": int(len(t)), "events": int(yv.sum()), "k": 1,
                "cov": np.zeros((1, 1))}
    fit = cox_fit(X[:, 1:], t, yv)
    # Cox 无截距：系数从第 2 列开始，返回时补一个 0 占位以保持索引对齐
    k = X.shape[1]
    cov = np.zeros((k, k))
    cov[1:, 1:] = fit["cov"]
    return {"beta": np.r_[0.0, fit["beta"]], "se": np.r_[0.0, fit["se"]],
            "loglik": fit["loglik"], "n": int(fit["n"]), "events": int(fit["events"]),
            "k": k, "cov": cov}


def _fit(df: pd.DataFrame, y: str, exposure: str, adjust: list[str],
         family: str, time: str | None, event: str | None) -> dict:
    """拟合一个模型，返回暴露项系数、SE、P、对数似然与样本信息。"""
    xs = [exposure] + adjust
    X, names, refs = design_matrix(df, xs)
    out = _fit_matrix_names(X, names, df, y, family, time, event)
    idx = [i for i, nm in enumerate(names) if nm == exposure or nm.startswith(f"{exposure}=")]
    out.update({"idx": idx, "names": names, "refs": refs})
    return out


def _p_trend(df: pd.DataFrame, y: str, exposure: str, adjust: list[str],
             family: str, time: str | None, event: str | None) -> tuple[float, str]:
    """P for trend：把暴露编码成等级得分后做单自由度检验，返回 (P, 方法说明)。

    **连续暴露不能直接拿原值当得分**：那样算出来的 P 与全校正模型里暴露项的 P
    完全相同，等于把同一个数字换个名字报一遍，而正文写「P for trend」暗示做过
    等级分析，读者会以为暴露被分成 Q1–Q4。这里对连续变量先按四分位分组，
    再以各组中位数为得分，才是标准做法。
    """
    v = pd.to_numeric(df[exposure], errors="coerce") \
        if pd.api.types.is_numeric_dtype(df[exposure]) else None

    if v is not None and v.nunique() > 6:
        try:
            grp = pd.qcut(v, 4, labels=False, duplicates="drop")
        except ValueError:
            grp = None
        if grp is not None and grp.nunique() >= 3:
            med = v.groupby(grp).median()
            score = grp.map(med).astype(float)
            note = (f"暴露按四分位分为 {int(grp.nunique())} 组，"
                    "以各组中位数为等级得分")
        else:
            score, note = v, "连续暴露按原值作等级得分（分位失败）"
    elif v is not None:
        score, note = v, "暴露水平数≤6，按原值作等级得分"
    else:
        levels = sorted(df[exposure].astype("string").dropna().unique().tolist())
        mapping = {lv: i + 1 for i, lv in enumerate(levels)}
        score = df[exposure].astype("string").map(mapping).astype(float)
        # 分类暴露的"等级得分"依赖排序，而排序是我们按字典序给的、不是数据给的：
        # 若这些水平本身没有等级含义（如 腺癌/鳞癌/小细胞癌），P for trend 没有解释力
        note = ("暴露按水平顺序赋 1…k 得分（" + " < ".join(levels) + "）"
                "；若这些水平本身没有等级含义，P for trend 不宜报告")

    d = df.copy()
    d["_trend_score"] = score
    out = _fit(d, y, "_trend_score", adjust, family, time, event)
    i = out["idx"][0]
    z = out["beta"][i] / out["se"][i] if out["se"][i] > 0 else float("nan")
    return float(2 * st.norm.sf(abs(z))), note


def adjust_models(
    df: pd.DataFrame,
    y: str,
    exposure: str,
    confounders: list[str] | None = None,
    run: RunContext | None = None,
    family: str = "linear",
    time: str | None = None,
    event: str | None = None,
    model_sets: list[list[str]] | None = None,
    trend: bool = True,
    plot: bool = True,
    exposure_scale: str = "raw",
) -> Result:
    """三模型递进校正（粗模型 / 部分校正 / 全校正）。

    参数
    ----
    exposure
        主要暴露/处理变量；连续、二分类、有序等级都可以。
    confounders
        需要校正的混杂因素；``model_sets`` 给出时以 model_sets 为准。
    family
        ``linear``（连续结局）/ ``logistic``（二分类结局）/ ``cox``（生存结局）。
    model_sets
        自定义模型序列，例如 ``[[], ["年龄"], ["年龄","BMI","糖尿病"]]``。
    trend
        暴露为等级/连续时是否计算 P for trend。连续暴露按四分位分组、
        以组中位数为得分，避免与主模型的 P 重复。
    exposure_scale
        连续暴露的单位：``raw`` 原始单位（默认）/ ``iqr`` 每 1 个四分位间距 /
        ``sd`` 每 1 个标准差。原始单位的 β 常是"每升高 1 个单位"这种没有临床
        含义的数字（如血锌每 1 单位对应血铁 70），按 IQR 缩放才能写进论文。

    示例
    ----
    >>> adjust_models(df, y="结局", exposure="CRP", confounders=["年龄","性别","糖尿病"],
    ...               family="logistic")           # 三模型 OR 表
    >>> adjust_models(df, y="随访月", exposure="分组", event="结局", time="随访月",
    ...               family="cox")                # Cox 三模型 HR 表
    """
    if family not in FAMILIES:
        raise ValueError(f"family 只能是 {list(FAMILIES)}")
    conf = list(dict.fromkeys(confounders or []))
    sets = model_sets or ([[]] if not conf else [[], conf[: max(1, len(conf) // 2)], conf])
    sets = [list(dict.fromkeys(s)) for s in sets]
    need = list(dict.fromkeys([y, exposure, time or "", event or "", *conf, *sum(sets, [])]))
    need = [c for c in need if c]
    require_columns(df, need, "混杂控制分析")

    # 统一完整样本集：三模型必须同一样本，否则无法比较
    data = df[need].copy()
    event_note = ""
    if family == "logistic" and y:
        # logistic 的结局常写成 TB / Cured TB、是 / 否 这类字符串。
        # 先 pd.to_numeric 会把整列变成 NaN，紧接着 dropna 就把样本清成 0 例
        # （实测报「完整样本仅 0 例，不足以做多模型校正」），必须按二分类编码处理。
        raw_y = data[y].astype("string").copy()
        data[y] = coerce_binary(data[y], y)
        pos_lv = sorted(raw_y[data[y] == 1].dropna().unique().tolist())
        neg_lv = sorted(raw_y[data[y] == 0].dropna().unique().tolist())
        event_note = (f"结局编码：{neg_lv[0] if neg_lv else '0'} = 0（参照），"
                      f"{pos_lv[0] if pos_lv else '1'} = 1（事件）；"
                      "OR>1 表示该因素增加事件风险。")
    for c in [y, time, event]:
        if c and c in data.columns and c != event and not (family == "logistic" and c == y):
            data[c] = pd.to_numeric(data[c], errors="coerce")
    if event:
        data[event] = coerce_binary(data[event], event)
    data = data.dropna()
    if len(data) < 20:
        raise ValueError(f"完整样本仅 {len(data)} 例，不足以做多模型校正")

    # 连续暴露按 IQR / SD 缩放：β 与 CI 等比变化、P 不变，但"每 1 个 IQR"才读得懂。
    # 只缩放不平移（β 与截距不受平移影响，缩放系数直接乘到 β 上）。
    scale_note = ""
    if exposure_scale not in {"raw", "none", ""} and pd.api.types.is_numeric_dtype(data[exposure]):
        v = pd.to_numeric(data[exposure], errors="coerce")
        if exposure_scale == "iqr":
            step = float(v.quantile(0.75) - v.quantile(0.25))
            unit = "IQR"
        elif exposure_scale == "sd":
            step = float(v.std(ddof=1))
            unit = "SD"
        else:
            raise ValueError(f"exposure_scale 只能是 raw / iqr / sd，收到 {exposure_scale}")
        if np.isfinite(step) and step > 0:
            data[exposure] = v / step
            scale_note = f"连续暴露按 1 个{unit}（{step:.4g} 原始单位）缩放，效应值为每升高 1 个{unit}"
        else:
            res_scale_warn = True
    else:
        res_scale_warn = False

    res = Result.create("混杂偏倚控制", run, family=family, n=int(len(data)),
                        exposure=exposure, n_confounders=len(conf))
    if event_note:
        res.add_text(event_note)
    rows: list[dict] = []
    coef_tables: dict[str, pd.DataFrame] = {}

    for mi, s in enumerate(sets, start=1):
        out = _fit(data, y, exposure, s, family, time, event)
        label = "模型1（未校正）" if not s else f"模型{mi}（校正：{'、'.join(s)}）"
        for i in out["idx"]:
            name = out["names"][i]
            b, se = float(out["beta"][i]), float(out["se"][i])
            z = b / se if se > 0 else float("nan")
            p = float(2 * st.norm.sf(abs(z))) if family != "linear" else float(2 * st.t.sf(abs(z), max(out["n"] - len(out["beta"]), 1)))
            est = b if family == "linear" else float(np.exp(b))
            lo = b - 1.96 * se
            hi = b + 1.96 * se
            rows.append({
                "模型": label,
                "暴露项": name,
                "效应值": round(est, 3),
                # linear 家族：CI 就在原尺度（b ± 1.96se），不能用点估计顶替——
                # 早先写成 est，导致 β 的 95%CI 恒等于 β（宽度 0），实测已复现
                "95%CI下限": round(lo if family == "linear" else float(np.exp(lo)), 3),
                "95%CI上限": round(hi if family == "linear" else float(np.exp(hi)), 3),
                "P值": fmt_p(p) + p_stars(p),
                "_p": float(p),          # 森林图要在右侧画 P 列，表格里只留星号串
                "n": out["n"],
            })
        # 全模型系数表（附录用）
        # 全模型系数表是附录里"所有变量的效应"的唯一来源，
        # 只给 β 与 SE 没法用；补 CI 与 P
        b_arr, se_arr = np.asarray(out["beta"], float), np.asarray(out["se"], float)
        nm_arr = np.asarray(out["names"], dtype=object)
        if family == "cox":
            # Cox 没有截距，但 names 里仍带着占位项，留着会出现 β=0、SE=0、P="-" 的怪行
            keep = np.array([str(x) != "(截距)" for x in nm_arr])
            b_arr, se_arr, nm_arr = b_arr[keep], se_arr[keep], nm_arr[keep]
        with np.errstate(divide="ignore", invalid="ignore"):
            z_arr = np.where(se_arr > 0, b_arr / se_arr, np.nan)
        p_arr = 2 * st.norm.sf(np.abs(z_arr))
        # logistic / cox 的 β 是 log-odds / log-HR，直接标「β」会被人当 OR 用
        beta_col = {"linear": "β", "logistic": "β（log-odds）", "cox": "β（log-HR）"}[family]
        coef_tables[f"model{mi}"] = pd.DataFrame({
            "变量": nm_arr,
            beta_col: np.round(b_arr, 4),
            "SE": np.round(se_arr, 4),
            "95%CI": [f"{b - 1.96 * s_:.4g} ~ {b + 1.96 * s_:.4g}"
                      for b, s_ in zip(b_arr, se_arr, strict=False)],
            "P": [fmt_p(float(v)) + p_stars(float(v)) for v in p_arr],
        })

    table = pd.DataFrame(rows)
    p_col = table.pop("_p") if "_p" in table.columns else None
    if family != "linear" and "n" in table:
        table["效应值类型"] = "OR" if family == "logistic" else "HR"

    res.add_table("models", table)
    res.add_table("coef_full", coef_tables[f"model{len(sets)}"])

    if trend:
        try:
            p_t, trend_note = _p_trend(data, y, exposure, sets[-1], family, time, event)
            res.add_metric("p_trend", fmt_p(p_t))
            res.add_text(f"P for trend={fmt_p(p_t)}（全校正模型）。{trend_note}。")
        except Exception as exc:  # pragma: no cover
            res.warn(f"P for trend 未能计算：{type(exc).__name__}")

    refs = {}
    for s in sets:
        _, _, r = design_matrix(data, [exposure] + s)
        refs.update(r)
    if refs:
        res.add_metric("reference_levels", refs)
        res.add_text("分类变量参考水平：" + "；".join(f"{k}={v}" for k, v in refs.items()))

    # 稳健性解读
    if len(sets) >= 2 and not table.empty:
        first = table[table["模型"].str.startswith("模型1")]["效应值"].tolist()
        last = table[table["模型"].str.startswith(f"模型{len(sets)}")]["效应值"].tolist()
        if first and last:
            # 分类暴露在表里是"每个水平一行"，只看第一行会低估混杂影响
            # （AVG 变化 1.4% 而 CVC 变化 10.3%，只报前者等于说"没有混杂"）
            chs = [abs(l - f) / abs(f) for f, l in zip(first, last, strict=False) if f]
            change = max(chs) if chs else float("nan")
            res.add_metric("effect_change_pct", round(float(change) * 100, 1))
            if change == change and change > 0.2:
                res.warn("全校正后效应值相对粗模型变化>20%，提示混杂影响较大，需在讨论中说明")
            elif change == change and change >= 0.1:
                # 流行病学惯用 10% 作为"有意义混杂"的门槛：达到就该在讨论里交代，
                # 但不到 20% 不必报警，写成一句结论更合适
                res.add_text(f"全校正后效应值相对粗模型变化 {change * 100:.1f}%（≥10%），"
                             "按通行标准提示存在有意义的混杂，讨论中应说明；"
                             "若该协变量可能是中介而非混杂，需另行判断是否应当校正。")

    if scale_note:
        res.add_metric("exposure_scale", scale_note)
        res.add_text(scale_note + "。")
    elif res_scale_warn:
        res.warn("暴露的 IQR/SD 为 0 或无效，已按原始单位计算")
    res.add_text(
        "三模型使用同一完整样本；效应值在 linear 下为 β（原尺度），"
        "logistic 为 OR、cox 为 HR（指数尺度）。"
    )

    if plot and not table.empty:
        # 三模型递进的森林图是这类分析的标配：一眼看出校正后效应是否稳定
        from .forest import forest_plot

        unit = {"linear": "β", "logistic": "OR", "cox": "HR"}[family]
        rows_f = []
        for pos, (_, r) in enumerate(table.iterrows()):
            try:
                est_v = float(r["效应值"])
                lo_v, hi_v = float(r["95%CI下限"]), float(r["95%CI上限"])
            except (TypeError, ValueError):
                continue
            if not np.isfinite([est_v, lo_v, hi_v]).all():
                continue
            label_txt = str(r["模型"])
            if str(r["暴露项"]) and str(r["暴露项"]) not in ("暴露", exposure):
                label_txt += f" · {r['暴露项']}"
            row_d = {"label": label_txt, "est": est_v, "lo": lo_v, "hi": hi_v}
            if p_col is not None and pos < len(p_col) and np.isfinite(p_col.iloc[pos]):
                row_d["p"] = float(p_col.iloc[pos])
            rows_f.append(row_d)
        if len(rows_f) >= 2:
            forest_plot(rows_f, unit=unit,
                        title=f"{exposure} 的效应：粗模型 → 逐步校正",
                        label="forest_models", res=res, digits=3)

    res.save()
    return res


def logistic_adjusted(df: pd.DataFrame, y: str, exposure: str, confounders: list[str] | None = None,
                      run: RunContext | None = None, trend: bool = True, plot: bool = True,
                      exposure_scale: str = "raw") -> Result:
    """便捷入口：Logistic 三模型（对应 Zstats「logistic 回归控制混杂偏倚」）。"""
    return adjust_models(df, y=y, exposure=exposure, confounders=confounders,
                         run=run, family="logistic", trend=trend, plot=plot,
                         exposure_scale=exposure_scale)


def linear_adjusted(df: pd.DataFrame, y: str, exposure: str, confounders: list[str] | None = None,
                    run: RunContext | None = None, trend: bool = True, plot: bool = True,
                    exposure_scale: str = "raw") -> Result:
    """便捷入口：线性回归三模型（对应 Zstats「线性回归控制混杂偏倚」）。"""
    return adjust_models(df, y=y, exposure=exposure, confounders=confounders,
                         run=run, family="linear", trend=trend, plot=plot,
                         exposure_scale=exposure_scale)


def cox_adjusted(df: pd.DataFrame, time: str, event: str, exposure: str,
                 confounders: list[str] | None = None, run: RunContext | None = None,
                 trend: bool = True, plot: bool = True, exposure_scale: str = "raw") -> Result:
    """便捷入口：Cox 三模型（对应 Zstats「Cox 回归控制混杂偏倚」）。"""
    return adjust_models(df, y=time, exposure=exposure, confounders=confounders,
                         run=run, family="cox", time=time, event=event,
                         trend=trend, plot=plot, exposure_scale=exposure_scale)


# ---------------------------------------------------------------------------
# 焦点暴露 + 指定协变量（界面的「Logistic 回归调整协变量」）
# ---------------------------------------------------------------------------
def adjust_covariates(
    df: pd.DataFrame,
    y: str | None,
    exposure: str,
    covariates: list[str],
    run: RunContext | None = None,
    family: str = "logistic",
    categorical: list[str] | None = None,
    time: str | None = None,
    event: str | None = None,
    digits: int = 3,
    plot: bool = True,
    export: str | tuple[str, ...] | None = None,
    r_code: bool = True,
) -> Result:
    """焦点暴露 + 指定协变量的单因素/多因素对照（界面「Logistic 回归调整协变量」）。

    与 :func:`uni_multivar` 的区别
    -----------------------------
    * ``uni_multivar``：候选变量一视同仁，谁显著谁进来（**探索式**）；
    * 本函数：**已经选定一个焦点暴露**，协变量由研究者按临床先验指定（**验证式**）。
      这是把"我们想校正年龄、性别、BMI、CRP"写进方案书的标准做法，
      也是审稿人最认可的形式——协变量不是由 P 值挑出来的。

    参数
    ----
    ``covariates``
        需要调整的协变量（界面"请选择需要调整的协变量"）。给空列表等价于单因素模型。
    ``family``
        ``logistic``（OR，默认）/ ``linear``（β）/ ``cox``（HR，需 time/event）。
    ``categorical`` / ``digits`` / ``plot`` / ``export`` / ``r_code``
        分类变量、小数位、暴露效应森林图、Excel/Word、R 复现代码。

    输出
    ----
    ``uni``：暴露的单因素模型（逐水平）；``multi``：调整后的全模型系数；
    ``uni_multivar``：暴露的单因素与多因素并排（含变化幅度）；
    ``multi_levels``：暴露为多分类时逐水平对照。
    """
    if family not in {"logistic", "linear", "cox"}:
        raise ValueError("family 只能是 logistic / linear / cox")
    if family == "cox" and (not time or not event):
        raise ValueError("Cox 需要 time 与 event")
    # Cox 的结局是"时间+事件"，y 可省（界面也只有这两列）
    outcome_col = y or (time if family == "cox" else None)
    if not outcome_col:
        raise ValueError("需要结局列 y")
    dropped = [c for c in dict.fromkeys(covariates) if c in {outcome_col, exposure}]
    covs = [c for c in dict.fromkeys(covariates) if c not in {outcome_col, exposure}]
    need = [c for c in dict.fromkeys([outcome_col, exposure, *covs,
                                      *([time] if time else []),
                                      *([event] if event else [])]) if c]
    require_columns(df, need, "调整协变量")

    data = df[need].copy()
    if family == "linear":
        data[outcome_col] = pd.to_numeric(data[outcome_col], errors="coerce")
    if family == "cox":
        data[event] = coerce_binary(data[event], event)
        data[time] = pd.to_numeric(data[time], errors="coerce")
    data = data.dropna()
    if len(data) < 20:
        raise ValueError(f"完整样本仅 {len(data)} 例，无法拟合校正模型")

    unit = {"logistic": "OR", "linear": "β", "cox": "HR"}[family]
    res = Result.create("Logistic 回归调整协变量" if family == "logistic"
                        else ("线性回归调整协变量" if family == "linear" else "Cox 回归调整协变量"),
                        run, family=family, n=int(len(data)),
                        exposure=exposure, n_covariates=len(covs))
    if dropped:
        # 静默剔除会让用户以为校对了 4 个变量、实际只有 3 个，方法学段写错就麻烦了
        res.warn(f"协变量里包含结局列或焦点暴露，已自动剔除：{dropped}")

    def _fit(terms: list[str]) -> dict:
        X, names, refs = design_matrix(data, terms, categorical)
        out = _fit_matrix_names(X, names, data, outcome_col, family, time, event)
        return {"X": X, "names": names, "refs": refs, **out}

    fit_uni = _fit([exposure])
    fit_multi = _fit([exposure, *covs])

    def _tidy(fit: dict, prefix: str) -> pd.DataFrame:
        rows = []
        for i, nm in enumerate(fit["names"]):
            if i == 0:
                continue
            b, s = float(fit["beta"][i]), float(fit["se"][i])
            if family == "linear":
                est, lo, hi = b, b - 1.96 * s, b + 1.96 * s
            else:
                est, lo, hi = (float(np.exp(b)), float(np.exp(b - 1.96 * s)),
                               float(np.exp(b + 1.96 * s)))
            z = b / s if s > 0 else float("nan")
            pv = float(2 * st.norm.sf(abs(z))) if np.isfinite(z) else float("nan")
            rows.append({
                "变量": nm, f"{unit}": round(est, digits),
                "95%CI": f"{lo:.{digits}f}–{hi:.{digits}f}",
                "P值": fmt_p(pv) + p_stars(pv),
                "模型": prefix,
            })
        return pd.DataFrame(rows)

    uni_tbl = _tidy(fit_uni, "单因素")
    multi_tbl = _tidy(fit_multi, "多因素")
    res.add_table("uni", uni_tbl)
    res.add_table("multi", multi_tbl)
    if len(multi_tbl) > len(uni_tbl):
        res.add_table("multi_levels", multi_tbl)

    # 暴露的单因素 vs 多因素（同一行）
    def _expo_row(tbl: pd.DataFrame) -> pd.DataFrame:
        return tbl[tbl["变量"].str.startswith(exposure)]

    ue, me = _expo_row(uni_tbl), _expo_row(multi_tbl)
    rows = []
    for i in range(max(len(ue), len(me))):
        u = ue.iloc[i] if i < len(ue) else None
        m = me.iloc[i] if i < len(me) else None
        u_est = float(u[unit]) if u is not None else float("nan")
        m_est = float(m[unit]) if m is not None else float("nan")
        change = ((m_est - u_est) / abs(u_est) * 100
                  if np.isfinite(u_est) and np.isfinite(m_est) and u_est != 0 else float("nan"))
        rows.append({
            "暴露水平": (u["变量"] if u is not None else m["变量"]).split("=", 1)[-1]
                        if "=" in str((u if u is not None else m)["变量"]) else exposure,
            f"单因素{unit}(95%CI)": (f"{u[unit]} ({u['95%CI']})" if u is not None else "-"),
            "单因素P": u["P值"] if u is not None else "-",
            f"多因素{unit}(95%CI)": (f"{m[unit]} ({m['95%CI']})" if m is not None else "-"),
            "多因素P": m["P值"] if m is not None else "-",
            "变化%": "-" if not np.isfinite(change) else f"{change:+.1f}%",
        })
    compare = pd.DataFrame(rows)
    res.add_table("uni_multivar", compare)

    if fit_multi["refs"]:
        res.add_text("分类变量参考水平：" +
                     "；".join(f"{k}={v}" for k, v in fit_multi["refs"].items()))
    res.add_text(
        f"焦点暴露 {exposure}：单因素 {unit}={compare.iloc[0][f'单因素{unit}(95%CI)']}，"
        f"调整 {'、'.join(covs) if covs else '（无协变量）'} 后 "
        f"{unit}={compare.iloc[0][f'多因素{unit}(95%CI)']}，"
        f"变化 {compare.iloc[0]['变化%']}。"
    )
    big = [r for _, r in compare.iterrows() if r["变化%"] != "-"
           and abs(float(r["变化%"].rstrip("%"))) >= 10]
    if big:
        res.add_text("效应变化 ≥10%，说明所选协变量对暴露-结局关系有实质影响（混杂或中介），"
                     "需在讨论中解释；不能只报校正后的结果。")
    else:
        res.add_text("调整前后暴露效应变化 <10%，结果对协变量选择不敏感。")
    if not covs:
        res.warn("未指定协变量，只得到单因素模型")

    if plot:
        from .forest import forest_plot

        rows_f = []
        for tbl, lab in ((ue, "未校正"), (me, "校正后")):
            if tbl is None or tbl.empty:
                continue
            r0 = tbl.iloc[0]
            rows_f.append({"label": lab, "est": float(r0[unit]),
                           "lo": float(r0["95%CI"].split("–")[0]),
                           "hi": float(r0["95%CI"].split("–")[1]),
                           "p": float(str(r0["P值"]).replace("*", "").replace("<", ""))})
        if len(rows_f) == 2:
            forest_plot(rows_f, unit=unit, title=f"{exposure} 的未校正与校正效应",
                        label="forest_adjust", res=res, digits=digits,
                        show_values=True)

    if r_code:
        _write_adjust_r(res, data, outcome_col, exposure, covs, family, time, event, unit)
    if export:
        _export_adjust(res, export)
    res.save()
    return res


def _write_adjust_r(res: Result, data: pd.DataFrame, y: str, exposure: str,
                    covs: list[str], family: str, time: str | None,
                    event: str | None, unit: str) -> None:
    q = lambda s: f"`{s}`"  # noqa: E731
    keep = [c for c in dict.fromkeys([y, exposure, *covs, *([time] if time else []),
                                      *([event] if event else [])]) if c in data.columns]
    path_data = res.run.dir / f"{res.run.run_id}_data.csv"
    data[keep].to_csv(path_data, index=False, encoding="utf-8-sig")
    rhs1 = q(exposure)
    rhs2 = " + ".join([q(exposure), *[q(c) for c in covs]])
    if family == "logistic":
        lines = ["library(broom)",
                 f'd <- read.csv("{path_data.name}", check.names = FALSE, fileEncoding = "UTF-8-BOM")',
                 f"m1 <- glm({q(y)} ~ {rhs1}, data = d, family = binomial())",
                 f"m2 <- glm({q(y)} ~ {rhs2}, data = d, family = binomial())",
                 "tidy(m1, exponentiate = TRUE, conf.int = TRUE)",
                 "tidy(m2, exponentiate = TRUE, conf.int = TRUE)"]
    elif family == "linear":
        lines = ["library(broom)",
                 f'd <- read.csv("{path_data.name}", check.names = FALSE, fileEncoding = "UTF-8-BOM")',
                 f"m1 <- lm({q(y)} ~ {rhs1}, data = d)",
                 f"m2 <- lm({q(y)} ~ {rhs2}, data = d)",
                 "tidy(m1, conf.int = TRUE)", "tidy(m2, conf.int = TRUE)"]
    else:
        lines = ["library(survival); library(broom)",
                 f'd <- read.csv("{path_data.name}", check.names = FALSE, fileEncoding = "UTF-8-BOM")',
                 f"m1 <- coxph(Surv({q(time)}, {q(event)}) ~ {rhs1}, data = d)",
                 f"m2 <- coxph(Surv({q(time)}, {q(event)}) ~ {rhs2}, data = d)",
                 "tidy(m1, exponentiate = TRUE, conf.int = TRUE)",
                 "tidy(m2, exponentiate = TRUE, conf.int = TRUE)"]
    path = res.run.dir / "analysis.R"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    res.add_metric("r_code", str(path))


def _export_adjust(res: Result, export) -> None:
    exports = parse_exports(export)
    if not exports:
        return
    from ._docx_table import write_docx_table
    from ._xlsx_table import write_xlsx_table

    files: list[str] = []
    for key in ("uni_multivar", "multi", "uni"):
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
                                              title="表 调整协变量")))
    if files:
        res.add_metric("files", files)
