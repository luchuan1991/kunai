"""数据画像可视化：把已上传表格计算成 ECharts 可直接消费的图表数据。

架构约定（与 ``docs/p0-融入-ARCH.md`` §1/#2 对齐）：
- ``app/advisor.py`` 保持「不 import 重模块（无 pandas）」契约，只消费 columns/rows 元数据；
- 本模块持有 pandas 访问权，从 DataFrame 计算缺失热图 / 各数值列直方图 / 类别平衡，
  由 API 层（app/api/advisor.py）先 ``analysis_service._load_df`` 再调用本模块；
- 统计口径复用 ``medstat/01_descriptive_normality``：scipy.stats 的
  skew（偏度）、kurtosis（超额峰度）、shapiro（Shapiro-Wilk 正态性）；scipy 缺失时
  优雅降级（pandas 偏度/峰度兜底、shapiro_p 置 null），保证画像功能不因可选依赖缺失而崩。
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

# 类别数超过该值时，只取 Top12 + Other（与设计 §1/#2 一致）。
_CATEGORY_TOP_N = 12
# 缺失值热图：列数超过该阈值时降采样（仅保留每列聚合缺失率，不做逐样本矩阵）。
_HEATMAP_MAX_COLS = 500
# 直方图自动 bins 上限。
_HIST_MAX_BINS = 60

try:
    from scipy import stats as _scipy_stats  # noqa: PLC0415
except ImportError:  # pragma: no cover - scipy 为可选 stat 组
    _scipy_stats = None


def _is_numeric(series: pd.Series) -> bool:
    return pd.api.types.is_numeric_dtype(series)


def _is_categorical(series: pd.Series, n_unique: int) -> bool:
    return not _is_numeric(series) or (2 <= n_unique <= 10)


def _float_or_none(value: Any) -> Any:
    """把 numpy 标量转成 JSON 安全的 Python 标量；非有限/缺失返回 None。"""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if pd.isna(number) or not np.isfinite(number):
        return None
    return round(number, 6)


def _missing_heatmap(df: pd.DataFrame) -> dict[str, Any]:
    columns = [str(c) for c in df.columns]
    n_rows = int(len(df))
    missing = [int(df[c].isna().sum()) for c in df.columns]
    missing_pct = [round(m / n_rows * 100, 2) if n_rows else 0.0 for m in missing]

    data: dict[str, Any] = {
        "columns": columns,
        "missing": missing,
        "missing_pct": missing_pct,
        "rows": n_rows,
    }
    # 超宽表降采样：不生成 columns×rows 的逐样本缺失矩阵，只保留聚合缺失率
    if len(columns) <= _HEATMAP_MAX_COLS:
        sample_idx = np.linspace(0, n_rows - 1, num=min(n_rows, 200), dtype=int) if n_rows else []
        matrix = []
        for c in df.columns:
            if n_rows:
                col_missing = df[c].isna().to_numpy(dtype=bool)
                matrix.append([int(bool(col_missing[i])) for i in sample_idx])
            else:
                matrix.append([])
        data["sample_rows"] = [int(i) for i in sample_idx]
        data["matrix"] = matrix
    return data


def _histograms(df: pd.DataFrame, numeric_cols: list[str]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for col in numeric_cols:
        series = pd.to_numeric(df[col], errors="coerce").dropna()
        if len(series) == 0:
            continue
        values = series.to_numpy(dtype=float)
        # 自动 bins：sturges 规则，限制在 [8, 60]
        n = len(values)
        n_bins = max(8, min(_HIST_MAX_BINS, int(np.ceil(np.log2(n)) + 1)))
        counts, edges = np.histogram(values, bins=n_bins)
        bins = [round(float(edges[i]), 6) for i in range(len(edges) - 1)]

        mean = _float_or_none(values.mean())
        std = _float_or_none(values.std(ddof=1)) if len(values) > 1 else None
        if _scipy_stats is not None:
            skew = _float_or_none(_scipy_stats.skew(values))
            kurtosis = _float_or_none(_scipy_stats.kurtosis(values))  # 超额峰度
            shapiro_p = None
            if 3 <= len(values) <= 5000:
                try:
                    _, p = _scipy_stats.shapiro(values)
                    shapiro_p = _float_or_none(p)
                except Exception:  # noqa: BLE001
                    shapiro_p = None
        else:
            skew = _float_or_none(float(pd.Series(values).skew()))
            kurtosis = _float_or_none(float(pd.Series(values).kurt()))
            shapiro_p = None

        out.append({
            "column": col,
            "dtype": "numeric",
            "bins": bins,
            "counts": [int(c) for c in counts],
            "stats": {
                "mean": mean, "std": std, "skew": skew,
                "kurtosis": kurtosis, "shapiro_p": shapiro_p,
                "n": int(len(values)),
            },
        })
    return out


def _category_balance(df: pd.DataFrame, categorical_cols: list[str]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for col in categorical_cols:
        series = df[col]
        counts = series.value_counts(dropna=True)
        total = int(len(series))
        entries: list[dict[str, Any]] = []
        top = counts.head(_CATEGORY_TOP_N)
        for value, count in top.items():
            entries.append({"value": str(value), "count": int(count)})
        rest = int(counts.iloc[_CATEGORY_TOP_N:].sum()) if len(counts) > _CATEGORY_TOP_N else 0
        if rest > 0:
            entries.append({"value": "Other", "count": rest})
        out.append({"column": col, "total": total, "counts": entries})
    return out


def build_chart_data(df: pd.DataFrame, columns: list[dict], rows: int) -> dict[str, Any]:
    """由 DataFrame 计算画像图表数据（缺失热图 + 直方图 + 类别平衡）。

    参数 ``columns``/``rows`` 复用 ``analysis_service.inspect_file`` 的列元数据，
    但**列类型判断以本模块的 pandas 口径为准**（与 advisor 的规则保持一致），
    保证空列/全缺失列不崩。
    """
    numeric_cols: list[str] = []
    categorical_cols: list[str] = []
    for c in df.columns:
        series = df[c]
        n_unique = int(series.nunique(dropna=True))
        if _is_numeric(series) and n_unique > 10:
            numeric_cols.append(str(c))
        elif _is_categorical(series, n_unique):
            categorical_cols.append(str(c))

    return {
        "ok": True,
        "rows": int(rows),
        "missing_heatmap": _missing_heatmap(df),
        "histograms": _histograms(df, numeric_cols),
        "category_balance": _category_balance(df, categorical_cols),
    }
