"""增强版列线图：逐水平得分表（nomogramEx）+ 总分→风险公式（nomogramFormula）。

普通列线图的痛点
----------------
图上只能读出"最小/中位/最大"三个点，护士拿着表格算分时，分类变量的每个水平
（如 NYHA I/II/III/IV）到底多少分、总分 187 分对应几个百分点的风险，都得靠目测。
nomogramEx 与 nomogramFormula 解决的正是这件事：

* **得分表**：每个变量、每个水平的精确得分（保留 1 位小数）
* **换算公式**：``lp = lp_min + k × 总分``，``p = 1/(1+e^(−lp))``，可直接写进 Excel
* **映射表**：总分 0 到满分逐档对应的预测概率，方便床旁查表

本模块输出三样东西都可以直接打印成 A4 附页，不需要 R。
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from ..core.config import RunContext
from ..core.io import style
from ..core.result import Result
from ..core.validate import coerce_binary, require_columns, binary_array
from .linear import design_matrix
from .logistic import logit_fit


@dataclass
class NomogramModel:
    """可计算的风险评分卡（列线图的程序化版本）。"""

    intercept: float
    per_point: float                     # 每 1 分对应的线性预测增量
    lp_min: float
    terms: list[dict] = field(default_factory=list)

    def points(self, values: dict) -> dict:
        """按变量取值算各项得分与总分。"""
        out, total = {}, 0.0
        for t in self.terms:
            v = values.get(t["name"])
            if t["kind"] == "numeric":
                contrib = t["beta"] * float(v)
            else:
                lv = str(v)
                contrib = t["beta"] * float(lv == t["level"]) if t["level"] != t["ref"] else 0.0
            pts = 100 * (contrib - t["min"]) / (self.per_point * 100)
            out[t["label"]] = round(pts, 1)
            total += pts
        out["总分"] = round(total, 1)
        out["风险"] = round(self.risk(total), 4)
        return out

    def risk(self, total: float) -> float:
        lp = self.lp_min + self.per_point * total
        return float(1 / (1 + np.exp(-lp)))

    def formula(self) -> str:
        return (f"线性预测值 lp = {self.lp_min:.4f} + {self.per_point:.4f} × 总分；"
                f"风险 p = 1 / (1 + exp(-lp))")


def _build_model(data: pd.DataFrame, y: str, xs: list[str],
                 categorical: list[str] | None) -> tuple[NomogramModel, pd.DataFrame, dict]:
    X, names, refs = design_matrix(data, xs, categorical)
    fit = logit_fit(X, data[y].to_numpy(float))
    beta = fit["beta"]

    terms: list[dict] = []
    # 数值变量
    for j, nm in enumerate(names):
        if j == 0:
            continue
        if "=" in nm:
            src, lv = nm.split("=", 1)
            terms.append({"name": src, "level": lv, "ref": refs.get(src, ""), "beta": float(beta[j]),
                          "kind": "categorical", "label": f"{src}={lv}",
                          "x": 1.0 if lv != refs.get(src, "") else 0.0})
        else:
            terms.append({"name": nm, "level": None, "ref": None, "beta": float(beta[j]),
                          "kind": "numeric", "label": nm, "x": None})

    # 每个变量的贡献范围
    variables: list[str] = []
    for t in terms:
        if t["name"] not in variables:
            variables.append(t["name"])
    scorecard = []
    for v in variables:
        ts = [t for t in terms if t["name"] == v]
        if ts[0]["kind"] == "numeric":
            j = names.index(v)
            xv = X[:, j]
            contrib = ts[0]["beta"] * xv
            ts[0].update({"min": float(contrib.min()), "max": float(contrib.max()),
                          "x_min": float(xv.min()), "x_med": float(np.median(xv)),
                          "x_max": float(xv.max())})
            for tag, val, c in (("最小", ts[0]["x_min"], ts[0]["min"]),
                                ("中位", ts[0]["x_med"], ts[0]["beta"] * ts[0]["x_med"]),
                                ("最大", ts[0]["x_max"], ts[0]["max"])):
                scorecard.append({"变量": v, "取值": round(val, 3), "水平": tag, "贡献": c,
                                  "得分": np.nan})
        else:
            # 参考水平的贡献为 0，其余为 β
            contribs = [0.0] + [t["beta"] for t in ts]
            lo, hi = min(contribs), max(contribs)
            ts[0]["ref_level"] = ts[0]["ref"]
            for t in ts:
                t["min"], t["max"] = lo, hi
            scorecard.append({"变量": v, "取值": ts[0]["ref"], "水平": "参考", "贡献": 0.0,
                              "得分": np.nan})
            for t in ts:
                scorecard.append({"变量": v, "取值": t["level"], "水平": t["level"],
                                  "贡献": t["beta"], "得分": np.nan})

    ranges = []
    for v in variables:
        ts = [t for t in terms if t["name"] == v]
        ranges.append(ts[0]["max"] - ts[0]["min"])
    R = max(ranges) if ranges else 1.0
    R = R or 1.0
    lp_min = float(beta[0] + sum(t["min"] for t in terms))
    total_max = 100 * sum(ranges) / R

    model = NomogramModel(intercept=float(beta[0]), per_point=R / 100, lp_min=lp_min,
                          terms=terms)
    sc = pd.DataFrame(scorecard)
    sc["得分"] = (100 * (sc["贡献"] - [next(t["min"] for t in terms if t["name"] == v)
                                       for v in sc["变量"]]) / R).round(1)
    return model, sc, {"refs": refs, "total_max": total_max, "R": R, "beta": beta,
                       "names": names, "variables": variables}


def nomogram_ex(
    df: pd.DataFrame, y: str, xs: list[str], run: RunContext | None = None,
    categorical: list[str] | None = None, n_grid: int = 21, plot: bool = True,
) -> Result:
    """增强版列线图：逐水平得分表 + 总分风险映射 + 可复现公式。"""
    require_columns(df, [y, *xs], "增强列线图")
    data = df[[y, *xs]].copy()
    data[y] = coerce_binary(data[y], y).astype(float)
    data = data.dropna()
    if len(data) < 30:
        raise ValueError("样本过少（<30），列线图不稳定")
    model, sc, info = _build_model(data, y, xs, categorical)
    total_max = info["total_max"]

    grid = np.linspace(0, total_max, max(n_grid, 5))
    mapping = pd.DataFrame({"总分": np.round(grid, 1),
                            "线性预测值": np.round(model.lp_min + model.per_point * grid, 4),
                            "预测风险": [round(model.risk(x), 4) for x in grid]})

    res = Result.create("增强版列线图", run, n=int(len(data)), n_terms=len(info["variables"]))
    res.add_table("scorecard", sc)
    res.add_table("points_to_risk", mapping)
    coef = pd.DataFrame({"设计列": info["names"], "β": np.round(info["beta"], 4)})
    res.add_table("coefficients", coef)
    res.add_metric("total_points_max", round(total_max, 1))
    res.add_metric("points_per_lp", round(1 / model.per_point, 2))
    res.add_metric("lp_min", round(model.lp_min, 4))
    res.add_metric("formula", model.formula())
    if info["refs"]:
        res.add_metric("reference_levels", info["refs"])
    res.add_text(model.formula())
    res.add_text(
        f"满分 {total_max:.0f}；总分每增加 1 分，线性预测值增加 {model.per_point:.4f}。"
        f"总分 {total_max / 2:.0f} 对应风险约 {model.risk(total_max / 2):.1%}。"
    )
    res.add_text("得分表按 1 位小数四舍五入，床旁手算的误差通常 <0.5 分，不影响风险分层。")

    if plot:
        plt = style()
        terms = model.terms
        # 按变量聚合展示（分类变量展示参考与最高风险水平）
        rows = []
        for v in info["variables"]:
            ts = [t for t in terms if t["name"] == v]
            if ts[0]["kind"] == "numeric":
                rows.append((v, ts[0]))
            else:
                best = max(ts, key=lambda t: t["beta"])
                rows.append((f"{v}（{best['level']} vs {ts[0]['ref']}）", best))
        nrow = len(rows)
        fig, ax = plt.subplots(figsize=(7.6, 0.62 * nrow + 2.3))
        ax.set_xlim(-8, 108)
        ax.set_ylim(-2.2, nrow + 0.8)
        ax.axis("off")
        ax.plot([0, 100], [nrow, nrow], color="black", lw=1.2)
        for q in range(0, 101, 20):
            ax.plot([q, q], [nrow, nrow - 0.12], color="black", lw=0.9)
            ax.text(q, nrow + 0.12, str(q), ha="center", va="bottom", fontsize=9)
        ax.text(-6, nrow, "得分", ha="right", va="center", fontsize=10, fontweight="bold")
        for k, (label, t) in enumerate(rows):
            yv = nrow - 1 - k
            span = 100 * (t["max"] - t["min"]) / info["R"]
            ax.plot([0, span], [yv, yv], color="#2f54eb", lw=1.6)
            lo_lab = t.get("x_min", t.get("ref", ""))
            hi_lab = t.get("x_max", t.get("level", ""))
            for frac, lab in ((0, lo_lab), (span, hi_lab)):
                ax.plot([frac, frac], [yv, yv + 0.1], color="#2f54eb", lw=1)
                ax.text(frac, yv - 0.16, f"{lab}", ha="center", va="top", fontsize=8.5)
            ax.text(-6, yv, label, ha="right", va="center", fontsize=9)
        ax.plot([0, total_max], [-1.0, -1.0], color="black", lw=1.2)
        for q in np.linspace(0, total_max, 6):
            ax.plot([q, q], [-1.0, -0.86], color="black", lw=0.9)
            ax.text(q, -1.2, f"{model.risk(q):.2f}", ha="center", va="top", fontsize=8.5)
        ax.text(-6, -1.0, "总分→风险", ha="right", va="center", fontsize=9.5, fontweight="bold")
        ax.set_title("增强版列线图（nomogramEx）")
        res.add_figure(fig, "nomogram_ex")
        plt.close(fig)

    res.save()
    return res


def nomogram_cox(
    df: pd.DataFrame, time: str, event: str, xs: list[str],
    run: RunContext | None = None, categorical: list[str] | None = None,
    times: tuple[float, ...] = (12.0, 36.0, 60.0), plot: bool = True,
) -> Result:
    """Cox 列线图：把 HR 换算成得分，总分读 3 个时点的预测生存率。

    与 Logistic 列线图的差别仅在最后一步：``S(t|总分)=exp(−H₀(t)·exp(lp))``，
    因此一张图上有**多条生存率轴**（如 1/3/5 年），这是临床最常用的形式。
    基线累积风险用 Breslow 估计（与 :mod:`kunai_std.stats.survival` 同口径）。
    """
    from ..core.validate import require_columns
    from .linear import design_matrix
    from .survival import cox_fit

    cols = list(dict.fromkeys([time, event, *xs]))
    require_columns(df, cols, "Cox 列线图")
    data = df[cols].dropna().copy()
    data[event] = binary_array(data[event], event)
    data[time] = pd.to_numeric(data[time], errors="coerce")
    data = data[np.isfinite(data[time]) & (data[time] >= 0)]
    if len(data) < 30:
        raise ValueError("样本过少（<30），Cox 列线图不稳定")

    X, names, refs = design_matrix(data, xs, categorical)
    X = X[:, 1:]
    names = names[1:]
    t = data[time].to_numpy(float)
    e = data[event].to_numpy(int)
    fit = cox_fit(X, t, e)
    beta = fit["beta"]

    terms: list[dict] = []
    for j, nm in enumerate(names):
        if "=" in nm:
            src, lv = nm.split("=", 1)
            terms.append({"name": src, "level": lv, "ref": refs.get(src, ""), "beta": float(beta[j]),
                          "kind": "categorical", "label": f"{src}={lv}", "x": 1.0})
        else:
            terms.append({"name": nm, "level": None, "ref": None, "beta": float(beta[j]),
                          "kind": "numeric", "label": nm, "x": None})

    variables = list(dict.fromkeys(t_["name"] for t_ in terms))
    rows = []
    for v in variables:
        ts = [t_ for t_ in terms if t_["name"] == v]
        if ts[0]["kind"] == "numeric":
            j = names.index(v)
            xv = X[:, j]
            contrib = ts[0]["beta"] * xv
            ts[0].update({"min": float(contrib.min()), "max": float(contrib.max()),
                          "x_min": float(xv.min()), "x_med": float(np.median(xv)),
                          "x_max": float(xv.max())})
            for tag, val in (("最小", ts[0]["x_min"]), ("中位", ts[0]["x_med"]),
                             ("最大", ts[0]["x_max"])):
                rows.append({"变量": v, "取值": round(val, 3), "水平": tag,
                             "贡献": ts[0]["beta"] * val})
        else:
            contribs = [0.0] + [t_["beta"] for t_ in ts]
            lo, hi = min(contribs), max(contribs)
            for t_ in ts:
                t_["min"], t_["max"] = lo, hi
            rows.append({"变量": v, "取值": ts[0]["ref"], "水平": "参考", "贡献": 0.0})
            for t_ in ts:
                rows.append({"变量": v, "取值": t_["level"], "水平": t_["level"],
                             "贡献": t_["beta"]})

    ranges = []
    for v in variables:
        ts = [t_ for t_ in terms if t_["name"] == v]
        ranges.append(ts[0]["max"] - ts[0]["min"])
    R = max(ranges) if ranges else 1.0
    R = R or 1.0
    lp_min = float(sum(t_["min"] for t_ in terms))
    total_max = 100 * sum(ranges) / R
    per_point = R / 100

    # Breslow 基线累积风险
    eta = X @ beta
    ev_times = np.unique(t[e == 1])
    h0 = []
    for ut in ev_times:
        risk = t >= ut
        d = int(((t == ut) & (e == 1)).sum())
        h0.append(d / max(float(np.exp(eta[risk]).sum()), 1e-12))
    H = np.cumsum(np.asarray(h0))

    def surv(total: float, tt: float) -> float:
        k = int(np.searchsorted(ev_times, tt, side="right"))
        Ht = float(H[k - 1]) if k > 0 else 0.0
        return float(np.exp(-Ht * np.exp(lp_min + per_point * total)))

    sc = pd.DataFrame(rows)
    sc["得分"] = (100 * (sc["贡献"] - [next(t_["min"] for t_ in terms if t_["name"] == v)
                                       for v in sc["变量"]]) / R).round(1)
    grid = np.linspace(0, total_max, 21)
    mapping = pd.DataFrame({"总分": np.round(grid, 1)})
    for tt in times:
        mapping[f"{tt:g} 时生存率"] = [round(surv(x, tt), 4) for x in grid]

    res = Result.create("Cox 列线图", run, n=int(len(data)), events=int(e.sum()),
                        n_terms=len(variables))
    res.add_table("scorecard", sc)
    res.add_table("points_to_survival", mapping)
    res.add_metric("total_points_max", round(total_max, 1))
    res.add_metric("lp_min", round(lp_min, 4))
    res.add_metric("formula", f"S(t)=exp(-H0(t)·exp({lp_min:.4f}+{per_point:.4f}×总分))")
    res.add_metric("c_index", float(ks_cindex(t, e, eta)))
    if refs:
        res.add_metric("reference_levels", refs)
    res.add_text(
        f"满分 {total_max:.0f}；总分越高生存率越低。"
        f"示例：总分 {total_max / 2:.0f} 时 {times[0]:g} 生存率约 {surv(total_max / 2, times[0]):.1%}。"
    )
    res.add_text("结点用 Breslow 近似；预测生存率应在外部队列校准后再用于临床决策。")

    if plot:
        plt = style()
        show = []
        for v in variables:
            ts = [t_ for t_ in terms if t_["name"] == v]
            if ts[0]["kind"] == "numeric":
                show.append((v, ts[0], ts[0]["x_min"], ts[0]["x_max"]))
            else:
                best = max(ts, key=lambda z: z["beta"])
                show.append((f"{v}（{best['level']}）", best, ts[0]["ref"], best["level"]))
        nrow = len(show)
        fig, ax = plt.subplots(figsize=(8.0, 0.62 * nrow + 0.55 * len(times) + 2.4))
        # 上界必须覆盖 total_max：写死 108 时总分轴（常 150–300）会被裁掉，
        # 图右端出现几个挤在一起的 0.00
        x_hi = max(104.0, float(total_max) * 1.08)
        y_tot = -0.95          # 最后一个变量行在 y=0，其下方还要放它的刻度标签
        y_bottom = y_tot - 0.60 * len(times) - 0.50
        ax.set_xlim(-8, x_hi)
        ax.set_ylim(y_bottom, nrow + 0.8)
        ax.axis("off")
        ax.plot([0, 100], [nrow, nrow], color="black", lw=1.2)
        for q in range(0, 101, 20):
            ax.plot([q, q], [nrow, nrow - 0.12], color="black", lw=0.9)
            ax.text(q, nrow + 0.12, str(q), ha="center", va="bottom", fontsize=9)
        ax.text(-6, nrow, "得分", ha="right", va="center", fontsize=10, fontweight="bold")
        for k, (label, t_, lo_lab, hi_lab) in enumerate(show):
            yv = nrow - 1 - k
            span = 100 * (t_["max"] - t_["min"]) / R
            ax.plot([0, span], [yv, yv], color="#2f54eb", lw=1.6)
            for frac, lab in ((0, lo_lab), (span, hi_lab)):
                ax.plot([frac, frac], [yv, yv + 0.1], color="#2f54eb", lw=1)
                ax.text(frac, yv - 0.16, f"{lab}", ha="center", va="top", fontsize=8.5)
            ax.text(-6, yv, label, ha="right", va="center", fontsize=9)
        # 总分轴：各变量得分相加后落到这条轴，再往下读生存率。
        # 缺了它，列线图无法床旁使用——读者不知道分数怎么加、加完该读哪一行
        ax.plot([0, total_max], [y_tot, y_tot], color="black", lw=1.2)
        for q in np.linspace(0, total_max, 6):
            ax.plot([q, q], [y_tot, y_tot + 0.10], color="black", lw=0.9)
            ax.text(q, y_tot + 0.13, f"{q:.0f}", ha="center", va="bottom", fontsize=8.5)
        ax.text(-6, y_tot, "总分", ha="right", va="center", fontsize=10, fontweight="bold")

        for i, tt in enumerate(times):
            yy = y_tot - 0.60 - 0.58 * i
            ax.plot([0, total_max], [yy, yy], color="black", lw=1.2)
            for q in np.linspace(0, total_max, 6):
                ax.plot([q, q], [yy, yy + 0.12], color="black", lw=0.9)
                ax.text(q, yy - 0.1, f"{surv(q, tt):.2f}", ha="center", va="top", fontsize=8)
            ax.text(-6, yy, f"{tt:g} 时点生存率", ha="right", va="center", fontsize=9.5,
                    fontweight="bold")
        ax.set_title("Cox 列线图")
        res.add_figure(fig, "nomogram_cox")
        plt.close(fig)

    res.save()
    return res


def ks_cindex(time, event, risk) -> float:
    """内部用的 Harrell C-index（避免循环导入）。"""
    t = np.asarray(time, float)
    e = np.asarray(event, int)
    r = np.asarray(risk, float)
    num = den = 0.0
    for i in np.where(e == 1)[0]:
        later = (t > t[i]) | ((t == t[i]) & (e == 0))
        if not later.any():
            continue
        d = r[i] - r[later]
        num += float((d > 0).sum() + 0.5 * (d == 0).sum())
        den += float(later.sum())
    return num / den if den > 0 else float("nan")
