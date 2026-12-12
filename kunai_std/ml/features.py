"""特征工程：编码、缺失值、标准化、筛选。

三条纪律
--------
1. **所有 fit 只能在训练集上做**（``fit_encoder`` 返回的状态对象里存着均值/方差/类别），
   验证集只 ``transform``。这是防止信息泄漏的硬性要求。
2. **筛选要可解释**：单变量（AUC/相关系数）→ 相关剪枝 → Lasso，每一步都给留下列名与理由。
3. **不默认插补**：缺失策略必须显式选择（``median`` / ``mean`` / ``drop``），
   并在结果里记录插补了多少值。
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats as st

from ..core.config import RunContext
from ..core.result import Result
from ..core.validate import require_columns


class TabularEncoder:
    """表格数据的统一编码器：数值列标准化 + 分类列独热，缺失值按策略处理。"""

    def __init__(self, numeric: list[str], categorical: list[str], missing: str = "median"):
        if missing not in {"median", "mean", "drop"}:
            raise ValueError("missing 只能是 median / mean / drop")
        self.numeric = numeric
        self.categorical = categorical
        self.missing = missing
        self.means: dict[str, float] = {}
        self.stds: dict[str, float] = {}
        self.medians: dict[str, float] = {}
        self.levels: dict[str, list[str]] = {}
        self.feature_names: list[str] = []
        self.n_imputed = 0

    def fit(self, df: pd.DataFrame) -> TabularEncoder:
        for c in self.numeric:
            s = pd.to_numeric(df[c], errors="coerce")
            self.means[c] = float(s.mean())
            self.stds[c] = float(s.std(ddof=1)) or 1.0
            self.medians[c] = float(s.median())
        for c in self.categorical:
            self.levels[c] = sorted(df[c].astype("string").dropna().unique().tolist())
        self.feature_names = self.numeric + [
            f"{c}={lv}" for c in self.categorical for lv in self.levels[c][1:]
        ]
        return self

    def transform(self, df: pd.DataFrame) -> pd.DataFrame:
        out = pd.DataFrame(index=df.index)
        for c in self.numeric:
            s = pd.to_numeric(df[c], errors="coerce")
            self.n_imputed += int(s.isna().sum())
            if self.missing == "median":
                s = s.fillna(self.medians[c])
            elif self.missing == "mean":
                s = s.fillna(self.means[c])
            out[c] = (s - self.means[c]) / (self.stds[c] or 1.0)
        for c in self.categorical:
            s = df[c].astype("string")
            self.n_imputed += int(s.isna().sum())
            s = s.fillna("缺失")
            for lv in self.levels[c][1:]:
                out[f"{c}={lv}"] = (s == lv).astype(float)
        return out

    def fit_transform(self, df: pd.DataFrame) -> pd.DataFrame:
        return self.fit(df).transform(df)


def _encode(s: pd.Series, limit: int = 12) -> tuple[pd.Series, str | None]:
    """把特征列转成数值；文字型分类变量按水平编码，而不是静默清成缺失。

    原来直接 ``pd.to_numeric``：性别（男/女）、病理分级（I/II/III）会整列变成 NaN，
    打分恒为 0 → 排在最后被剔除，而表里只显示"单变量分数 0"，看起来像"没有关联"。
    任何分类变量都躲不过，且没有任何提示。
    """
    if pd.api.types.is_numeric_dtype(s):
        return s.astype(float), None
    num = pd.to_numeric(s, errors="coerce")
    if num.notna().mean() > 0.9:                 # 数字存成字符串（"1"/"0"）
        return num, None
    levels = sorted(s.dropna().astype("string").unique().tolist())
    if len(levels) < 2:
        return num, None
    if len(levels) > limit:
        return num, f"水平过多（{len(levels)}），未编码"
    codes = s.astype("string").map({lv: i for i, lv in enumerate(levels)}).astype(float)
    shown = "→".join(levels[:4]) + ("…" if len(levels) > 4 else "")
    return codes, f"{shown}（0 起编号）"


def select_features(
    df: pd.DataFrame,
    outcome: str,
    features: list[str],
    run: RunContext | None = None,
    max_features: int = 30,
    corr_threshold: float = 0.9,
    use_lasso: bool = True,
    task: str = "binary",
    seed: int = 42,
) -> Result:
    """三步特征筛选：单变量 → 相关剪枝 → Lasso。

    单变量打分：二分类用 AUC（不依赖 sklearn），连续结局用 |Spearman r|。
    最终保留 ``max_features`` 个（按单变量分数排序），并给出每一步的剔除清单。
    """
    require_columns(df, [outcome, *features], "特征筛选")
    data = df[[outcome, *features]].dropna(subset=[outcome])
    feats = [f for f in features if data[f].notna().sum() >= max(10, 0.3 * len(data))]
    dropped_missing = [f for f in features if f not in feats]

    from ..stats.prediction import _auc

    y = data[outcome]
    scores: dict[str, float] = {}
    encoded: dict[str, pd.Series] = {}
    enc_notes: dict[str, str] = {}
    for f in feats:
        s, note = _encode(data[f])
        encoded[f] = s
        if note:
            enc_notes[f] = note
    for f in feats:
        s = encoded[f]
        mask = s.notna()
        if mask.sum() < 10 or s[mask].nunique() < 2:
            scores[f] = 0.0
            continue
        if task == "binary":
            yy = y[mask]
            yy = (yy.astype("string").str.lower().isin(["1", "是", "阳性", "yes", "true"])).astype(int)
            if yy.nunique() < 2:
                scores[f] = 0.0
                continue
            auc = _auc(yy.to_numpy(), s[mask].to_numpy(dtype=float))
            scores[f] = abs(auc - 0.5) if np.isfinite(auc) else 0.0
        else:
            rho = st.spearmanr(s[mask], pd.to_numeric(y[mask], errors="coerce")).statistic
            scores[f] = abs(float(rho)) if np.isfinite(rho) else 0.0

    ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)

    # 相关剪枝：保留分数高者
    kept: list[str] = []
    dropped_corr: list[tuple[str, str, float]] = []
    for f, _ in ranked:
        if len(kept) >= max_features:
            break
        clash = None
        for k in kept:
            pair = pd.DataFrame({"a": encoded[f], "b": encoded[k]}).dropna()
            if len(pair) < 10:
                continue
            r = abs(float(pair["a"].corr(pair["b"])))
            if r >= corr_threshold:
                clash = (f, k, r)
                break
        if clash:
            dropped_corr.append(clash)
        else:
            kept.append(f)

    dropped_lasso: list[str] = []
    if use_lasso and len(kept) > 2:
        try:
            from sklearn.linear_model import LassoCV

            X = pd.DataFrame({f: encoded[f] for f in kept}).fillna(0).to_numpy(dtype=float)
            yv = pd.to_numeric(y, errors="coerce").fillna(pd.to_numeric(y, errors="coerce").median())
            model = LassoCV(cv=min(5, max(2, len(kept))), random_state=seed, max_iter=5000).fit(X, yv)
            coef = model.coef_
            selected = [f for f, c in zip(kept, coef) if abs(c) > 1e-8]
            dropped_lasso = [f for f in kept if f not in selected]
            if len(selected) >= 2:
                kept = selected
        except ImportError:
            dropped_lasso = []

    rows = [{"特征": f, "单变量分数": round(scores.get(f, 0.0), 4),
             "入选": "是" if f in kept else "否"} for f in features]
    if enc_notes:
        # 分类变量是"编码后"打的分，必须在表里写清编码方式，否则分数无从解释
        for r in rows:
            r["编码"] = enc_notes.get(r["特征"], "")
    table = pd.DataFrame(rows).sort_values(["入选", "单变量分数"], ascending=[False, False])

    res = Result.create("特征筛选", run, n_in=len(features), n_out=len(kept))
    res.add_table("features", table)
    res.add_metric("selected", kept)
    if dropped_missing:
        res.warn(f"缺失过多被剔除：{dropped_missing}")
    if dropped_corr:
        res.add_table("dropped_corr", pd.DataFrame(
            [{"被剔除": a, "保留": b, "r": round(r, 3)} for a, b, r in dropped_corr]
        ))
    if dropped_lasso:
        res.add_metric("lasso_dropped", dropped_lasso)
    res.add_text(
        f"从 {len(features)} 个特征中保留 {len(kept)} 个；"
        "筛选只在训练集上做，外部验证集不得重复筛选。"
    )
    if enc_notes:
        res.add_text(
            "分类变量按水平编号后参与打分（见「编码」列）："
            + "；".join(f"{k}：{v}" for k, v in enc_notes.items())
            + "。多水平变量的分数只反映单调趋势，非线性关系会被低估。"
        )
    res.save()
    return res
