"""公共数据库：NHANES / CHARLS / GBD 的读取、合并与设计构造。

为什么单独一层
--------------
这三类数据不是为了"再写个分析函数"，而是**每次都要重复的脏活**：

* NHANES 一年一个 XPT 文件，按 ``SEQN`` 合并；两周期合并权重要除以 2；
  方差估计必须用 ``SDMVPSU``/``SDMVSTRA`` 做主-次级抽样（Taylor 线性化）。
* CHARLS 是户-人两级抽样，权重要用个体权重，PSU 是社区；直接跑 logistic
  会把置信区间算窄（设计效应通常 1.5–3 倍）。
* GBD 结果是长表（measure/location/sex/age/metric/year/val），分析前要转宽、
  选 metric（率还是数）、算年龄标化。

本模块只做"把文件读成能算的 DataFrame，并把设计参数整理出来"，
真正的方法学仍走 :mod:`kunai_std.stats.survey`（加权描述与加权回归）。
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

__all__ = [
    "read_public", "nhanes_merge", "nhanes_design", "nhanes_cycle_weights",
    "charls_read", "charls_design", "gbd_read", "gbd_filter", "gbd_wide",
]


# ---------------------------------------------------------------------------
# 通用读取
# ---------------------------------------------------------------------------
def read_public(path: str | Path, **kwargs) -> pd.DataFrame:
    """读取公共数据库常见格式：csv / tsv / xlsx / dta / sav / xpt。

    ``.sav``（SPSS）需要 ``pyreadstat``；``.xpt``（SAS XPORT）用 pandas 自带的
    ``read_sas(format="xport")``，NHANES 官方文件就是这种。
    """
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"文件不存在：{p}")
    suf = p.suffix.lower()
    if suf in (".csv", ".txt"):
        for enc in ("utf-8-sig", "utf-8", "gbk"):
            try:
                return pd.read_csv(p, encoding=enc, **kwargs)
            except UnicodeDecodeError:
                continue
        return pd.read_csv(p, **kwargs)
    if suf in (".tsv", ".tab"):
        return pd.read_csv(p, sep="\t", **kwargs)
    if suf in (".xlsx", ".xls"):
        return pd.read_excel(p, **kwargs)
    if suf == ".dta":
        return pd.read_stata(p, convert_categoricals=False, **kwargs)
    if suf == ".sav":
        try:
            import pyreadstat  # type: ignore
        except ImportError as exc:  # pragma: no cover
            raise ImportError("读取 .sav 需要 pyreadstat：pip install pyreadstat") from exc
        df, _ = pyreadstat.read_sav(str(p), **kwargs)
        return df
    if suf == ".xpt":
        return pd.read_sas(p, format="xport", **kwargs)
    raise ValueError(f"不支持的格式 {suf}；可用 csv/tsv/xlsx/dta/sav/xpt")


# ---------------------------------------------------------------------------
# NHANES
# ---------------------------------------------------------------------------
def nhanes_merge(tables: dict[str, str | Path], id_col: str = "SEQN",
                 how: str = "inner") -> pd.DataFrame:
    """按 SEQN 合并多个 NHANES 文件（人口学、饮食、实验室…）。

    默认 ``inner``：只保留在所有文件里都出现的人（分析变量齐全），避免"合并后
    样本量虚高、实际每列缺失不同"的假象。
    """
    if not tables:
        raise ValueError("至少给一个文件")
    out: pd.DataFrame | None = None
    for name, path in tables.items():
        df = read_public(path)
        if id_col not in df.columns:
            raise KeyError(f"{name}（{path}）里没有 {id_col} 列，确认是 NHANES 原始文件")
        df = df.copy()
        df["_source"] = name
        out = df if out is None else out.merge(
            df.drop(columns=["_source"]), on=id_col, how=how, suffixes=("", f"_{name}"))
    assert out is not None
    return out.drop(columns=["_source"], errors="ignore")


def nhanes_cycle_weights(
    frames: dict[str, pd.DataFrame], weight: str, id_col: str = "SEQN"
) -> pd.DataFrame:
    """多周期合并：纵向拼接并把权重除以周期数（NHANES 分析指南的标准做法）。

    ``frames`` 的键是周期标签（如 ``"2017-2018"``），值是该周期的数据框。
    两周期合并时每人权重 = 原权重 / 2，这样总权重仍代表美国总人口。
    """
    if not frames:
        raise ValueError("至少给一个周期的数据")
    n_cyc = len(frames)
    parts = []
    for label, df in frames.items():
        if weight not in df.columns:
            raise KeyError(f"周期 {label} 里没有权重列 {weight}")
        d = df.copy()
        d["cycle"] = label
        d[weight] = pd.to_numeric(d[weight], errors="coerce") / n_cyc
        parts.append(d)
    out = pd.concat(parts, ignore_index=True)
    if id_col in out.columns and out[id_col].duplicated().any():
        # 同一个人不该出现在两个周期；出现说明文件搞错了周期
        dup = int(out[id_col].duplicated().sum())
        raise ValueError(f"合并后 {dup} 个 {id_col} 重复，检查是否把同一周期读了两次")
    return out


def nhanes_design(
    df: pd.DataFrame,
    weight: str,
    strata: str = "SDMVSTRA",
    psu: str = "SDMVPSU",
) -> dict:
    """整理 NHANES 的抽样设计参数，直接喂给 ``stats.survey_*``。

    返回 ``{"weight": ..., "strata": ..., "psu": ...}``，列若不存在会明确报错
    （NHANES 的 PSU/STRATA 只在部分文件里，合并时容易漏）。
    """
    missing = [c for c in (weight, strata, psu) if c not in df.columns]
    if missing:
        raise KeyError(
            f"缺少设计变量 {missing}；NHANES 的 {psu}/{strata} 通常在 DEMO 文件里，"
            "合并时要把 DEMO 一起并进来"
        )
    w = pd.to_numeric(df[weight], errors="coerce")
    if (w.fillna(0) <= 0).mean() > 0.2:
        raise ValueError(
            f"权重 {weight} 有 {(w.fillna(0) <= 0).mean():.0%} 为非正/缺失，"
            "通常是选错了权重列（如把 WTMEC2YR 用到只有问卷变量的人身上）"
        )
    return {"weight": weight, "strata": strata, "psu": psu}


# ---------------------------------------------------------------------------
# CHARLS
# ---------------------------------------------------------------------------
def charls_read(path: str | Path, id_col: str = "ID") -> pd.DataFrame:
    """读取 CHARLS 文件并做基础清洗（ID 统一为字符串、去掉全空列）。"""
    df = read_public(path)
    if id_col in df.columns:
        df[id_col] = df[id_col].astype("string")
    keep = [c for c in df.columns if df[c].notna().any()]
    return df[keep]


def charls_design(
    df: pd.DataFrame,
    weight: str = "INDV_weight_adjusted",
    strata: str | None = "communityID",
    psu: str | None = "communityID",
) -> dict:
    """CHARLS 设计参数。

    CHARLS 公开数据里权重列名随版本变化（``INDV_weight_adjusted``、
    ``r1weight`` 等），PSU 一般是社区编号。缺列时返回 ``None`` 而不是硬报错，
    便于先做未加权探索，再补权重。
    """
    out: dict = {"weight": None, "strata": None, "psu": None}
    if weight in df.columns:
        w = pd.to_numeric(df[weight], errors="coerce")
        out["weight"] = weight if (w.fillna(0) > 0).mean() > 0.5 else None
    if strata and strata in df.columns:
        out["strata"] = strata
    if psu and psu in df.columns:
        out["psu"] = psu
    return out


# ---------------------------------------------------------------------------
# GBD
# ---------------------------------------------------------------------------
_GBD_ALIASES = {
    "measure": ["measure", "measure_name", "measure_id"],
    "location": ["location", "location_name", "location_id"],
    "sex": ["sex", "sex_name", "sex_id"],
    "age": ["age", "age_name", "age_group", "age_id"],
    "cause": ["cause", "cause_name", "cause_id", "rei", "rei_name"],
    "metric": ["metric", "metric_name", "metric_id"],
    "year": ["year", "year_id"],
    "val": ["val", "value", "mean", "rate"],
    "lower": ["lower", "lower_bound", "ll"],
    "upper": ["upper", "upper_bound", "ul"],
}


def gbd_read(path: str | Path) -> pd.DataFrame:
    """读取 GBD Results Tool 导出的 CSV，并把列名统一成小写标准名。

    GBD 导出文件列名随年份变化（``location_name`` / ``location``、``val`` / ``value``），
    本函数按别名表统一，后续分析不必再判断列名。找不到必要列会列出实际列名。
    """
    df = read_public(path)
    lower = {str(c).strip().lower(): c for c in df.columns}
    mapping: dict[str, str] = {}
    for std, alts in _GBD_ALIASES.items():
        for alt in alts:
            if alt in lower:
                mapping[std] = lower[alt]
                break
    need = ["location", "year", "val"]
    missing = [k for k in need if k not in mapping]
    if missing:
        raise KeyError(f"GBD 文件缺少必要列 {missing}；实际列为 {list(df.columns)[:15]}")
    out = df.rename(columns={v: k for k, v in mapping.items()})
    for c in ("year", "val", "lower", "upper"):
        if c in out.columns:
            out[c] = pd.to_numeric(out[c], errors="coerce")
    for c in ("location", "sex", "age", "cause", "metric", "measure"):
        if c in out.columns:
            out[c] = out[c].astype("string")
    return out


def gbd_filter(
    df: pd.DataFrame,
    measure: str | None = None,
    metric: str | None = None,
    cause: str | None = None,
    location: str | list[str] | None = None,
    sex: str | None = None,
    year: tuple[int, int] | None = None,
    age: str | list[str] | None = None,
) -> pd.DataFrame:
    """按 GBD 常用维度筛选（全部为"包含即保留"，不做模糊匹配）。"""
    out = df
    for col, val in (("measure", measure), ("metric", metric), ("cause", cause),
                     ("sex", sex)):
        if val is not None and col in out.columns:
            out = out[out[col].astype("string").str.contains(str(val), case=False, na=False)]
    for col, val in (("location", location), ("age", age)):
        if val is not None and col in out.columns:
            vals = [val] if isinstance(val, str) else list(val)
            out = out[out[col].astype("string").isin(vals)]
    if year is not None and "year" in out.columns:
        lo, hi = year
        out = out[(out["year"] >= lo) & (out["year"] <= hi)]
    return out.reset_index(drop=True)


def gbd_wide(
    df: pd.DataFrame,
    index: list[str] | None = None,
    columns: str = "year",
    values: str = "val",
) -> pd.DataFrame:
    """长表转宽表（默认 行=地区/性别/年龄，列=年份，值=率或数）。"""
    idx = index or [c for c in ("location", "sex", "age", "cause", "measure", "metric")
                    if c in df.columns]
    if not idx:
        raise ValueError("没有可用于做行索引的维度列")
    return df.pivot_table(index=idx, columns=columns, values=values, aggfunc="mean")
