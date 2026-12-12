"""多定义稳健性：同一结局换几种定义，结论还成立吗。

文档里 IDH 有三种定义（收缩压降≥20 或 MAP 降≥10 伴症状；最低收缩压<90 且需干预；
收缩压降≥30 不论症状）。定义不同，事件率能差一倍，AUC 也会跟着动。
审稿人一定会问"换成另一种定义还显著吗"，所以要**并行报告**，而不是只报最好看的那套。

判读规则（写进结果里）
----------------------
* 定义间 AUC 极差 ≤0.06：结论稳健，正文可只报主定义，其余放附表；
* 极差 >0.06：必须在讨论里解释，并说明主定义为哪一个、为什么。
* 定义间一致性用 Cohen's κ 描述：κ<0.5 说明三套定义识别的是不同人群，
  不能混着说"IDH 发生率"。
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats as st

from ..core.config import RunContext
from ..core.io import fmt_p, p_stars
from ..core.result import Result
from ..core.validate import coerce_binary, require_columns
from ..stats.linear import design_matrix
from ..stats.logistic import logit_fit
from .landmark import temporal_split


def _kappa(a: np.ndarray, b: np.ndarray) -> float:
    """两套二分类定义的 Cohen's κ。"""
    a = np.asarray(a, int)
    b = np.asarray(b, int)
    n = len(a)
    if n == 0:
        return float("nan")
    po = float((a == b).mean())
    pe = float((a.mean() * b.mean()) + ((1 - a.mean()) * (1 - b.mean())))
    return (po - pe) / (1 - pe) if pe < 1 else float("nan")


def multi_definition(
    panel: pd.DataFrame,
    outcomes: dict[str, str],
    features: list[str],
    time: str,
    id: str,
    primary: str | None = None,
    holdout_frac: float = 0.3,
    run: RunContext | None = None,
) -> Result:
    """同一批特征、多套结局定义并行建模，比较区分度与定义间一致性。

    ``outcomes``
        ``{"定义1": "idh_def1", "定义2": "idh_def2", ...}``，列名须已在 panel 里。
    ``primary``
        主定义（写进结论），缺省取第一项。
    """
    require_columns(panel, [time, id, *outcomes.values(), *features], "多定义稳健性")
    res = Result.create("多定义稳健性检验", run, n_definitions=len(outcomes),
                        n=int(len(panel)))
    rows, preds = [], {}
    for label, col in outcomes.items():
        try:
            base = panel.dropna(subset=[col, *features])
            train, test = temporal_split(base, time, holdout_frac=holdout_frac)
            X, names, _ = design_matrix(train, features)
            yv = coerce_binary(train[col], col).astype(float).to_numpy()
            if yv.sum() < 10 or (1 - yv).sum() < 10:
                raise ValueError("事件过少")
            fit = logit_fit(X, yv)
            Xt, _, _ = design_matrix(test, features)
            pt = 1.0 / (1.0 + np.exp(-(Xt @ fit["beta"])))
            yt = coerce_binary(test[col], col).astype(float).to_numpy()
            from ..stats.prediction import auc

            a = float(auc(yt, pt))
            preds[label] = (test.index, pt, yt)
            rows.append({"定义": label, "列名": col, "事件率": f"{yv.mean():.1%}",
                         "训练 AUC": round(float(auc(yv, fit["p_hat"])), 3),
                         "验证 AUC": round(a, 3), "n": len(yt)})
        except Exception as exc:
            rows.append({"定义": label, "列名": col, "事件率": "-", "训练 AUC": "-",
                         "验证 AUC": "-", "n": 0,
                         "备注": f"{type(exc).__name__}: {str(exc)[:40]}"})
    tbl = pd.DataFrame(rows)
    if "备注" not in tbl.columns:
        tbl["备注"] = ""
    else:
        tbl["备注"] = tbl["备注"].fillna("")
    res.add_table("definitions", tbl)

    aucs = [r["验证 AUC"] for r in rows if isinstance(r["验证 AUC"], float)]
    if aucs:
        spread = max(aucs) - min(aucs)
        res.add_metric("auc_min", min(aucs))
        res.add_metric("auc_max", max(aucs))
        res.add_metric("auc_spread", round(spread, 3))
        res.add_text(
            f"三套定义的验证 AUC 在 {min(aucs):.3f}–{max(aucs):.3f} 之间（极差 {spread:.3f}）；"
            + ("结论稳健，正文报主定义、其余放附表即可。" if spread <= 0.06
               else "差异超过 0.06，必须在讨论中说明主定义及选择理由。")
        )
        if spread > 0.06:
            res.warn(f"不同定义下 AUC 极差 {spread:.3f}，结论依赖定义，需在讨论中交代")
        # 同一批特征下某个定义明显更好，通常是"该定义由入模变量直接派生"
        valid = [r for r in rows if isinstance(r["验证 AUC"], float)]
        if len(valid) >= 2:
            order = sorted(valid, key=lambda r: r["验证 AUC"])
            best, second = order[-1], order[-2]
            rate_txt = str(best["事件率"]).rstrip("%")
            try:
                rate = float(rate_txt) / 100
            except ValueError:
                rate = float("nan")
            if best["验证 AUC"] - second["验证 AUC"] > 0.15 and rate < 0.10:
                res.warn(
                    f"「{best['定义']}」的 AUC（{best['验证 AUC']:.3f}）比次优定义高 "
                    f"{best['验证 AUC'] - second['验证 AUC']:.3f}，且事件率仅 {best['事件率']}，"
                    "很可能是该结局由某个入模变量直接派生（例如用同一次血压定义低血压、"
                    "又把该血压放进特征）。请检查特征与结局定义是否有重叠"
                )

    # 定义间一致性
    labels = list(outcomes)
    krows = []
    for i in range(len(labels)):
        for j in range(i + 1, len(labels)):
            a = pd.to_numeric(panel[outcomes[labels[i]]], errors="coerce")
            b = pd.to_numeric(panel[outcomes[labels[j]]], errors="coerce")
            m = a.notna() & b.notna()
            if m.sum() < 10:
                continue
            k = _kappa(a[m].to_numpy(), b[m].to_numpy())
            krows.append({"定义 A": labels[i], "定义 B": labels[j],
                          "Cohen κ": round(float(k), 3),
                          "一致性": "差" if k < 0.4 else ("中等" if k < 0.6 else "较好")})
    if krows:
        res.add_table("agreement", pd.DataFrame(krows))
        low = [r for r in krows if r["Cohen κ"] < 0.5]
        if low:
            res.warn(f"有 {len(low)} 对定义的一致性 κ<0.5，说明它们识别的不是同一批事件，"
                     "不能把不同定义的『发生率』混着引用")

    if primary:
        sub = [r for r in rows if r["定义"] == primary]
        if sub:
            res.add_text(f"主定义为「{primary}」（列 {sub[0]['列名']}），"
                         "其余定义作为敏感性分析报告。")
    res.add_text(
        "多定义并行是稳健性检验，不是挑选最好看的那个；"
        "主定义应在方案阶段预先声明，这一点写进 Methods。"
    )
    res.save()
    return res
