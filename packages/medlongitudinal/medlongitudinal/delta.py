"""delta-radiomics 绝对/相对变化模块（对应需求 R1）。

顶层仅 import numpy + ``medlongitudinal._utils``；pandas 经 ``_get_pandas()`` 局部导入，
保证 ``import medlongitudinal`` 不触发重依赖。
"""

from __future__ import annotations

import warnings
from typing import Optional

import numpy as np

from medlongitudinal._utils import _get_pandas, _safe_divide, validate_long

__all__ = ["delta", "pairwise_delta"]


def _pick_timepoint(df, subject_id: str, time: str, value: str, spec, col_name: str):
    """按 spec 抽取每患者单个时点的值，返回 DataFrame(subject_id, col_name)。

    spec ∈ {"first", "last"} 或具体时点值。df 已由 validate_long 按 (subject_id, time) 排序。
    """
    if spec == "first":
        sub = df.drop_duplicates(subject_id, keep="first")
    elif spec == "last":
        sub = df.drop_duplicates(subject_id, keep="last")
    else:
        sub = df[df[time] == spec]
        if len(sub) == 0:
            warnings.warn(f"时点 {spec} 不存在于任何患者，返回空结果", stacklevel=3)
        sub = sub.drop_duplicates(subject_id, keep="first")
    return sub[[subject_id, value]].rename(columns={value: col_name})


def delta(data, subject_id: str = "subject_id", time: str = "time", value: str = "value",
          kind: str = "absolute", baseline="first", end="last"):
    """末次 vs 首次（或指定 baseline/end 时点）的绝对/相对变化（R1）。

    绝对变化 ``Δ = X_end − X_base``；相对变化 ``Δ% = (X_end − X_base) / X_base``。
    相对变化分母为 0 → NaN + warnings.warn（不中断队列）。

    参数:
        data: 长格式 DataFrame（含 subject_id/time/value 列）。
        subject_id: 患者 ID 列名。
        time: 时点列名。
        value: 指标值列名。
        kind: "absolute"（仅 delta）/ "relative"（仅 delta_pct）/ "both"（两列）。
        baseline: 基线时点，∈ {"first", "last"} 或具体时点值。
        end: 终点时点，∈ {"first", "last"} 或具体时点值。

    返回:
        pandas.DataFrame，列：subject_id, x_base, x_end, [delta], [delta_pct]。
    """
    pd = _get_pandas()
    if kind not in ("absolute", "relative", "both"):
        raise ValueError(f"未知 kind：{kind}（可选 absolute/relative/both）")
    df = validate_long(data, subject_id, time, value)

    base = _pick_timepoint(df, subject_id, time, value, baseline, "x_base")
    endv = _pick_timepoint(df, subject_id, time, value, end, "x_end")
    out = base.merge(endv, on=subject_id, how="inner")

    out["delta"] = out["x_end"] - out["x_base"]
    if kind in ("relative", "both"):
        den = out["x_base"].to_numpy(dtype=float)
        if np.any(np.abs(den) < 1e-8):
            n_zero = int(np.sum(np.abs(den) < 1e-8))
            warnings.warn(
                f"相对变化分母为 0 的 {n_zero} 个患者已处置为 NaN（不中断队列）",
                stacklevel=2,
            )
        out["delta_pct"] = _safe_divide(
            out["x_end"].to_numpy(dtype=float) - out["x_base"].to_numpy(dtype=float),
            den,
            fill=np.nan,
        )

    cols = [subject_id, "x_base", "x_end"]
    if kind == "absolute":
        cols.append("delta")
    elif kind == "relative":
        cols.append("delta_pct")
    else:
        cols += ["delta", "delta_pct"]
    return out[cols].reset_index(drop=True)


def pairwise_delta(data, subject_id: str = "subject_id", time: str = "time",
                   value: str = "value", pairs=None):
    """任意两时点成对变化（R1）。

    pairs=None 时输出所有两两组合（每患者 C(T,2) 行，后时点 − 前时点）；
    pairs 可为 ``[(time_a, time_b), ...]`` 时点对列表。

    参数:
        data: 长格式 DataFrame。
        subject_id: 患者 ID 列名。
        time: 时点列名。
        value: 指标值列名。
        pairs: 可选时点对列表；None 表示全部两两组合。

    返回:
        pandas.DataFrame，列：subject_id, time_a, time_b, delta, delta_pct。
    """
    pd = _get_pandas()
    df = validate_long(data, subject_id, time, value)
    rows = []
    for sid, grp in df.groupby(subject_id, sort=False):
        grp = grp.sort_values(time, kind="mergesort")
        t = grp[time].to_numpy(dtype=float)
        v = grp[value].to_numpy(dtype=float)
        n = len(t)
        if pairs is None:
            combos = [(t[i], t[j]) for i in range(n) for j in range(i + 1, n)]
        else:
            combos = list(pairs)
        for ta, tb in combos:
            ia = np.where(np.isclose(t, float(ta)))[0]
            ib = np.where(np.isclose(t, float(tb)))[0]
            if len(ia) == 0 or len(ib) == 0:
                rows.append(
                    {
                        subject_id: sid,
                        "time_a": ta,
                        "time_b": tb,
                        "delta": np.nan,
                        "delta_pct": np.nan,
                    }
                )
                continue
            va = v[ia[0]]
            vb = v[ib[0]]
            d = vb - va
            pct = np.nan if abs(va) < 1e-8 else d / va
            rows.append(
                {
                    subject_id: sid,
                    "time_a": ta,
                    "time_b": tb,
                    "delta": d,
                    "delta_pct": pct,
                }
            )
    return pd.DataFrame(rows, columns=[subject_id, "time_a", "time_b", "delta", "delta_pct"])
