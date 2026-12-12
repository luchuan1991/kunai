"""患者—次（patient–visit）面板：把重复测量构造成可动态预测的样本。

为什么单独一层
--------------
透析、ICU、门诊随访这类数据是"同一人反复测量"。直接按行建模有两个硬伤：

1. **泄漏**：第 t 次的特征里混进了第 t 次之后的信息（最常见的是"当次血压"预测
   "当次低血压"）。动态预测必须只用 t 之前的数据。
2. **维度爆炸**：每人 100 次透析，12 个变量就是 1200 列，样本量却只有 450 人。

本模块做两件事：按时间排序后**只向前取窗口**（shift(1) 之后再 rolling），
并把窗口压成少数几个有临床含义的统计量（近 k 次均值/最低值/波动/趋势）。

窗口特征怎么选
--------------
* ``mean``：近期平均水平（如近 3 次透前收缩压）
* ``min``/``max``：极端值（低血压风险更看最低值）
* ``sd``：波动性（同一均值下波动大的患者更易发生 IDH）
* ``slope``：趋势（连续下降比单次偏低更危险）
* ``gap``：距上次四诊/上次住院的间隔（文档里的"距本次四诊的透析次数"）

缺失与不平衡
------------
每人首次透析没有历史，窗口特征为缺失。默认丢弃（``min_history``），
也可用患者基线值填补（``fill="baseline"``）。
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..core.config import RunContext
from ..core.result import Result
from ..core.validate import require_columns

__all__ = ["build_patient_visit", "window_features", "panel_summary"]


def _slope(s: pd.Series) -> float:
    """窗口内线性趋势（每次变化的平均量），不足 2 点返回 0。"""
    v = s.dropna().to_numpy(dtype=float)
    if len(v) < 2:
        return 0.0
    x = np.arange(len(v), dtype=float)
    xm = x.mean()
    denom = float(((x - xm) ** 2).sum())
    if denom <= 0:
        return 0.0
    return float(((x - xm) * (v - v.mean())).sum() / denom)


def window_features(
    df: pd.DataFrame,
    id: str,
    time: str,
    features: list[str],
    window: int = 12,
    stats: tuple[str, ...] = ("mean", "min", "max", "sd", "slope"),
) -> pd.DataFrame:
    """生成"只看过去"的窗口特征。

    关键实现：先 ``shift(1)`` 再 ``rolling(window)``。顺序反了就会把当次值算进窗口，
    等于用结局预测结局，AUC 会虚高到 0.95 以上（这类错误在透析 IDH 论文里很常见）。
    """
    require_columns(df, [id, time, *features], "患者—次样本")
    out = df.copy()
    out[time] = pd.to_numeric(out[time], errors="coerce")
    out = out.sort_values([id, time]).reset_index(drop=True)
    g = out.groupby(id, sort=False)

    for c in features:
        s = pd.to_numeric(out[c], errors="coerce")
        out[c] = s
        past = g[c].shift(1)             # 严格只用 t 之前
        grp = past.groupby(out[id], sort=False)
        roll = grp.rolling(window, min_periods=1)
        if "mean" in stats:
            out[f"{c}_mean{window}"] = roll.mean().reset_index(level=0, drop=True)
        if "min" in stats:
            out[f"{c}_min{window}"] = roll.min().reset_index(level=0, drop=True)
        if "max" in stats:
            out[f"{c}_max{window}"] = roll.max().reset_index(level=0, drop=True)
        if "sd" in stats:
            out[f"{c}_sd{window}"] = roll.std().reset_index(level=0, drop=True)
        if "slope" in stats:
            out[f"{c}_slope{window}"] = past.groupby(out[id], sort=False).transform(
                lambda x: x.rolling(window, min_periods=2).apply(_slope, raw=False)
            )
        # 当次值另存（不作为特征时便于做"事后对照"）
    # 累计次数（第几次透析）与距上次的间隔
    out["_visit_index"] = g.cumcount() + 1
    out["_gap"] = g[time].diff()
    return out


def build_patient_visit(
    df: pd.DataFrame,
    id: str,
    time: str,
    features: list[str],
    outcome: str,
    window: int = 12,
    stats: tuple[str, ...] = ("mean", "min", "max", "sd", "slope"),
    min_history: int = 1,
    extra: list[str] | None = None,
    run: RunContext | None = None,
) -> Result:
    """构造"患者—次"建模表（文档里 4.5 万条观测的那一层）。

    参数
    ----
    ``id`` / ``time``
        患者标识与时间（透析序号或日期毫秒）。
    ``features``
        每次透析采集的变量（文档的 12 个：超滤量、超滤率、血流量、透析液温度、
        透前/透中/透后收缩压、心率、干体重、spKt/V、URR 等）。
    ``outcome``
        当次结局（如 IDH 0/1）。
    ``window``
        回看窗口（文档取近 12 次）。
    ``min_history``
        至少需要几次历史才保留该行；1 表示首次透析被丢弃（没有历史可看）。
    ``extra``
        不需要做窗口统计、直接沿用的列（如患者年龄、性别、证候）。

    输出
    ----
    ``panel_head``：前 20 行预览；``feature_list``：实际进入模型的列；
    ``panel_summary``：每次数分布、事件率、缺失率。建模表写到 ``<run>/data/panel.csv``。
    """
    require_columns(df, [id, time, outcome, *features], "患者—次样本")
    panel = window_features(df, id=id, time=time, features=features,
                            window=window, stats=stats)
    panel[outcome] = pd.to_numeric(panel[outcome], errors="coerce")

    win_cols = [c for c in panel.columns
                if any(c.endswith(f"_{s}{window}") for s in stats)]
    use = [*win_cols, "_visit_index", "_gap"]
    if extra:
        use += [c for c in extra if c in panel.columns]

    before = len(panel)
    panel = panel[panel["_visit_index"] > min_history].copy()
    panel = panel.dropna(subset=win_cols, how="all")
    dropped = before - len(panel)

    res = Result.create("患者—次面板构建", run, n_rows=int(len(panel)),
                        n_patients=int(panel[id].nunique()), window=int(window),
                        n_features=len(win_cols))
    res.add_table("feature_list", pd.DataFrame({
        "特征": use,
        "类型": ["窗口统计" if c in win_cols else
                 ("累计/间隔" if c.startswith("_") else "患者层面") for c in use],
    }))
    summ = []
    for pid, g in panel.groupby(id, sort=False):
        summ.append({"患者": str(pid), "观测次数": len(g),
                     "事件数": int(pd.to_numeric(g[outcome], errors="coerce").fillna(0).sum())})
    sdf = pd.DataFrame(summ)
    res.add_table("panel_summary", pd.DataFrame([{
        "患者数": len(sdf), "总观测": int(sdf["观测次数"].sum()),
        "每人中位观测": float(sdf["观测次数"].median()),
        "事件总数": int(sdf["事件数"].sum()),
        "事件率": f"{sdf['事件数'].sum() / max(sdf['观测次数'].sum(), 1):.1%}",
        "特征数": len(use),
    }]))
    res.add_table("panel_head", panel[[id, time, outcome, *use]].head(20), save=False)
    res.add_metric("events", int(sdf["事件数"].sum()))
    res.add_metric("event_rate", round(float(sdf["事件数"].sum()
                                             / max(sdf["观测次数"].sum(), 1)), 4))

    if dropped:
        res.add_text(f"{dropped} 行因历史不足 {min_history} 次被丢弃（首次透析没有窗口可看）。")
    res.add_text(
        "窗口特征全部由 shift(1) 后再 rolling 生成，第 t 次只使用 t 之前的记录；"
        "若把当次值放进特征，等于用结局预测结局。"
    )
    miss = float(panel[win_cols].isna().mean().mean()) if win_cols else 0.0
    if miss > 0.2:
        res.warn(f"窗口特征平均缺失 {miss:.0%}，考虑缩小窗口或改用基线填补")
    try:
        p = res.run.path("panel.csv")
        panel.to_csv(p, index=False, encoding="utf-8-sig")
        res.add_metric("panel_csv", str(p))
    except Exception:
        pass
    res.save()
    return res


def panel_summary(panel: pd.DataFrame, id: str, outcome: str) -> pd.DataFrame:
    """快速体检：每人观测数分布与事件率。"""
    g = panel.groupby(id, sort=False)
    rows = [{"患者": str(k), "观测": len(v),
             "事件": int(pd.to_numeric(v[outcome], errors="coerce").fillna(0).sum())}
            for k, v in g]
    return pd.DataFrame(rows)
