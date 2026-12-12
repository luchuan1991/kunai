"""模型比较：净重分类改善指数（NRI）与综合判别改善指数（IDI）。

临床问题
--------
"AUC 只从 0.72 升到 0.74，说明新模型没用？"——不一定。AUC 对**中间风险人群**
的重分类不敏感。临床上真正关心的是：加了新指标后，有多少人从"低危"被正确
划到"高危"（或反之）。这正是 NRI 与 IDI 要回答的：

* **NRI（分类）**：按风险分层（如 <20%、20–40%、>40%）看上下移动的净比例
* **NRI（连续）**：不设分层，任何概率上升/下降都计入（对微小变化敏感，需谨慎解读）
* **IDI**：判别斜率之差，即"病例平均风险 − 对照平均风险"改善了多少

生存结局的 NRI/IDI 必须处理删失：用删失生存函数 Ĝ(t) 做逆概率加权（IPW），
否则删失者被当成"未发生事件"会系统性低估 NRI。

口径与 R ``nricens`` / ``survIDINRI`` 一致：
``NRI = NRI_events + NRI_nonevents``，``NRI_events = P(up|case) − P(down|case)``，
``NRI_nonevents = P(down|control) − P(up|control)``。
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..core.config import RunContext
from ..core.io import fmt_p, style
from ..core.result import Result
from ..core.validate import binary_array, coerce_binary
from .common import parse_exports, p_label, resolve_column


# ---------------------------------------------------------------------------
# 基础工具
# ---------------------------------------------------------------------------
def _cats(p: np.ndarray, cuts: list[float]) -> np.ndarray:
    """把风险概率按切点分箱（切点左闭右开，最后一箱含 1）。"""
    edges = np.asarray([0.0, *cuts, 1.0000001], dtype=float)
    return np.clip(np.digitize(np.asarray(p, float), edges[1:-1], right=False), 0, len(edges) - 2)


def _reclass_frame(p_old, p_new, cuts, mask=None) -> pd.DataFrame:
    """重分类交叉表：行=旧模型分层，列=新模型分层。"""
    co, cn = _cats(p_old, cuts), _cats(p_new, cuts)
    if mask is not None:
        co, cn = co[mask], cn[mask]
    k = len(cuts) + 1
    tab = np.zeros((k, k), dtype=int)
    for a, b in zip(co, cn, strict=False):
        tab[a, b] += 1
    labels = [f"<{cuts[0]:.2f}"] + [f"{cuts[i]:.2f}–{cuts[i+1]:.2f}" for i in range(len(cuts) - 1)] + [
        f"≥{cuts[-1]:.2f}"
    ]
    df = pd.DataFrame(tab, index=[f"旧-{x}" for x in labels], columns=[f"新-{x}" for x in labels])
    df.insert(0, "旧模型分层", df.index)
    return df.reset_index(drop=True)


def _nri_moves(up: np.ndarray, down: np.ndarray, case: np.ndarray,
               w: np.ndarray | None = None) -> dict:
    """由"上调/下调"指示计算 NRI 两分量（支持 IPW 权重）。"""
    up = np.asarray(up, float)
    down = np.asarray(down, float)
    w = np.ones(len(case)) if w is None else np.asarray(w, float)
    wc, wn = w[case == 1], w[case == 0]
    nri_e = float((w[case == 1] * (up[case == 1] - down[case == 1])).sum() / max(wc.sum(), 1e-12))
    nri_ne = float((w[case == 0] * (down[case == 0] - up[case == 0])).sum() / max(wn.sum(), 1e-12))
    up_b, down_b = up > 0, down > 0
    return {"nri_events": nri_e, "nri_nonevents": nri_ne, "nri": nri_e + nri_ne,
            "n_up_case": int((up_b & (case == 1)).sum()),
            "n_down_case": int((down_b & (case == 1)).sum()),
            "n_up_control": int((up_b & (case == 0)).sum()),
            "n_down_control": int((down_b & (case == 0)).sum())}


def _nri_terms(cat_old, cat_new, case: np.ndarray, w: np.ndarray | None = None) -> dict:
    """分类 NRI：比较两个模型的风险分层编号。"""
    return _nri_moves(np.asarray(cat_new) > np.asarray(cat_old),
                      np.asarray(cat_new) < np.asarray(cat_old), case, w)


def _nri_continuous(p_old, p_new, case: np.ndarray, w: np.ndarray | None = None) -> dict:
    """连续 NRI：任何概率上升/下降都计入（不设分层）。"""
    d = np.asarray(p_new, float) - np.asarray(p_old, float)
    return _nri_moves(d > 0, d < 0, case, w)


def _idi_value(y, p_old, p_new, w=None) -> tuple[float, float, float]:
    w = np.ones(len(y)) if w is None else np.asarray(w, float)
    case, ctrl = y == 1, y == 0
    sw_c, sw_n = w[case].sum(), w[ctrl].sum()

    def slope(p):
        mc = (w[case] * p[case]).sum() / max(sw_c, 1e-12)
        mn = (w[ctrl] * p[ctrl]).sum() / max(sw_n, 1e-12)
        return float(mc - mn)

    so, sn = slope(p_old), slope(p_new)
    return sn - so, so, sn


def _ci_p(boot: np.ndarray) -> tuple[float, float, float]:
    boot = boot[np.isfinite(boot)]
    if len(boot) < 20:
        return float("nan"), float("nan"), float("nan")
    lo, hi = float(np.percentile(boot, 2.5)), float(np.percentile(boot, 97.5))
    p = 2 * min((boot <= 0).mean(), (boot >= 0).mean())
    return lo, hi, float(min(max(p, 1 / len(boot)), 1.0))


def _km_censoring(time: np.ndarray, event: np.ndarray):
    """删失分布的 KM 估计，返回 G(t) 阶跃函数（右连续）。"""
    t = np.asarray(time, float)
    e = np.asarray(event, int)
    grid, vals = [0.0], [1.0]
    surv = 1.0
    for ut in np.unique(t[e == 0]):
        at_risk = int((t >= ut).sum())
        d = int(((t == ut) & (e == 0)).sum())
        if at_risk <= 0:
            continue
        surv *= 1 - d / at_risk
        grid.append(float(ut))
        vals.append(float(surv))
    grid_a, vals_a = np.asarray(grid), np.asarray(vals)

    def G(x):
        idx = np.searchsorted(grid_a, np.asarray(x, float), side="right") - 1
        return np.clip(vals_a[np.clip(idx, 0, len(vals_a) - 1)], 1e-3, 1.0)

    return G


# ---------------------------------------------------------------------------
# 二分类
# ---------------------------------------------------------------------------
def nri_binary(
    y, p_old, p_new, cuts: list[float] | None = None, n_boot: int = 1000, seed: int = 42
) -> dict:
    """二分类结局的 NRI（分类 + 连续）与 IDI，Bootstrap 置信区间。"""
    yy = coerce_binary(pd.Series(y), "outcome").astype(float).to_numpy()
    po = np.asarray(p_old, float)
    pn = np.asarray(p_new, float)
    cuts = [0.2, 0.4] if cuts is None else list(cuts)
    ok = np.isfinite(po) & np.isfinite(pn) & np.isfinite(yy)
    yy, po, pn = yy[ok], po[ok], pn[ok]

    case = yy == 1
    cat = _nri_terms(_cats(po, cuts), _cats(pn, cuts), case)
    cont = _nri_continuous(po, pn, case)
    idi, is_old, is_new = _idi_value(yy, po, pn)

    rng = np.random.default_rng(seed)
    n = len(yy)
    boot = {"nri": [], "nri_events": [], "nri_nonevents": [], "nri_cont": [], "idi": []}
    for _ in range(n_boot):
        idx = rng.integers(0, n, n)
        if len(np.unique(yy[idx])) < 2:
            continue
        c = _nri_terms(_cats(po[idx], cuts), _cats(pn[idx], cuts), yy[idx] == 1)
        cc = _nri_continuous(po[idx], pn[idx], yy[idx] == 1)
        iv, _, _ = _idi_value(yy[idx], po[idx], pn[idx])
        for k, v in (("nri", c["nri"]), ("nri_events", c["nri_events"]),
                     ("nri_nonevents", c["nri_nonevents"]), ("nri_cont", cc["nri"]), ("idi", iv)):
            boot[k].append(v)

    out = dict(cat)
    out["nri_continuous"] = cont["nri"]
    out["idi"] = idi
    out["is_old"] = is_old
    out["is_new"] = is_new
    out["relative_idi"] = float(idi / is_old) if is_old > 0 else float("nan")
    for k in ("nri", "nri_events", "nri_nonevents", "nri_continuous", "idi"):
        bk = "nri_cont" if k == "nri_continuous" else k
        lo, hi, p = _ci_p(np.asarray(boot[bk]))
        out[f"{k}_ci"] = (lo, hi)
        out[f"{k}_p"] = p
    out["n_case"] = int(case.sum())
    out["n_control"] = int((~case).sum())
    out["cuts"] = cuts
    return out


# ---------------------------------------------------------------------------
# 生存结局
# ---------------------------------------------------------------------------
def nri_survival(
    time, event, p_old, p_new, t0: float, cuts: list[float] | None = None,
    n_boot: int = 500, seed: int = 42,
) -> dict:
    """生存结局在 ``t0`` 时刻的 NRI/IDI（IPW 处理删失）。

    ``p_old`` / ``p_new`` 是 **t0 时刻事件发生的预测概率**（1−S(t0)），不是风险评分。
    若只有风险评分，先用 :func:`kunai_std.stats.survpred.risk_to_prob` 转换。
    """
    t = np.asarray(time, float)
    e = np.asarray(event, int)
    po, pn = np.asarray(p_old, float), np.asarray(p_new, float)
    cuts = [0.2, 0.4] if cuts is None else list(cuts)
    G = _km_censoring(t, e)

    case = (t <= t0) & (e == 1)
    ctrl = t > t0
    keep = case | ctrl
    w = np.where(case, 1 / G(np.minimum(t, t0)), 1 / G(t0))
    w = np.where(keep, w, 0.0)

    cat = _nri_terms(_cats(po, cuts), _cats(pn, cuts), case.astype(int), w)
    cont = _nri_continuous(po, pn, case.astype(int), w)
    idi, is_old, is_new = _idi_value(case.astype(int)[keep], po[keep], pn[keep], w[keep])

    rng = np.random.default_rng(seed)
    idx_all = np.where(keep)[0]
    boot = {"nri": [], "nri_events": [], "nri_nonevents": [], "nri_cont": [], "idi": []}
    for _ in range(n_boot):
        idx = rng.choice(idx_all, len(idx_all), replace=True)
        if len(np.unique(case[idx])) < 2:
            continue
        c = _nri_terms(_cats(po[idx], cuts), _cats(pn[idx], cuts), case[idx].astype(int), w[idx])
        cc = _nri_continuous(po[idx], pn[idx], case[idx].astype(int), w[idx])
        iv, _, _ = _idi_value(case[idx].astype(int), po[idx], pn[idx], w[idx])
        for k, v in (("nri", c["nri"]), ("nri_events", c["nri_events"]),
                     ("nri_nonevents", c["nri_nonevents"]), ("nri_cont", cc["nri"]), ("idi", iv)):
            boot[k].append(v)

    out = dict(cat)
    out["nri_continuous"] = cont["nri"]
    out["idi"] = idi
    out["is_old"] = is_old
    out["is_new"] = is_new
    out["relative_idi"] = float(idi / is_old) if is_old > 0 else float("nan")
    for k in ("nri", "nri_events", "nri_nonevents", "nri_continuous", "idi"):
        bk = "nri_cont" if k == "nri_continuous" else k
        lo, hi, p = _ci_p(np.asarray(boot[bk]))
        out[f"{k}_ci"] = (lo, hi)
        out[f"{k}_p"] = p
    out["n_case"] = int(case.sum())
    out["n_control"] = int(ctrl.sum())
    out["t0"] = float(t0)
    out["cuts"] = cuts
    return out


# ---------------------------------------------------------------------------
# 对外主函数
# ---------------------------------------------------------------------------
def nri_idi(
    y=None,
    p_old=None,
    p_new=None,
    df: pd.DataFrame | None = None,
    run: RunContext | None = None,
    time=None,
    event=None,
    t0: float | None = None,
    cuts: list[float] | str | None = None,
    n_boot: int = 1000,
    title: str | None = None,
    dpi: int = 300,
    fmt: str = "png",
    plot: bool = True,
    export=None,
) -> Result:
    """比较两个模型的增量价值（NRI + IDI），一次给齐表、图、结论。

    二分类：传 ``y``（0/1）与两个模型的预测概率。
    生存：传 ``time``、``event``、``t0``，概率为 t0 时刻事件概率。

    ``y`` / ``p_old`` / ``p_new`` / ``time`` / ``event`` 既可以是列名（配合 ``df``，
    网页端就是这条路），也可以是数列（脚本调用）。早期只接受数列，
    网页把列名传进来时 ``np.asarray("结局", float)`` 直接抛
    "could not convert string to float" —— 这个入口在前端等于不可用。
    """
    if y is None and (time is None or event is None):
        raise ValueError("二分类结局请给 y；生存结局请同时给 time、event 与 t0")
    if p_old is None or p_new is None:
        raise ValueError("需要旧模型与新模型的预测概率两列")
    if isinstance(cuts, str):
        cuts = [float(x) for x in cuts.replace("，", ",").split(",") if x.strip()]
    if cuts:
        cuts = [float(c) for c in cuts]
        if any(not 0 < c < 1 for c in cuts) or cuts != sorted(cuts):
            raise ValueError("cuts 必须是 0–1 之间、从小到大的风险分层切点，如 0.2,0.4")

    po = pd.to_numeric(resolve_column(p_old, df, "旧模型预测概率"), errors="coerce").to_numpy(float)
    pn = pd.to_numeric(resolve_column(p_new, df, "新模型预测概率"), errors="coerce").to_numpy(float)
    for name, arr in (("旧模型", po), ("新模型", pn)):
        if not np.all(np.isfinite(arr)):
            raise ValueError(f"{name}的预测概率含缺失或非数值")
        if arr.min() < 0 or arr.max() > 1:
            raise ValueError(f"{name}的预测值超出 0–1：这列看起来不是概率（是评分或原始指标？）")

    if time is not None and event is not None:
        if t0 is None:
            raise ValueError("生存 NRI 需指定评价时点 t0")
        tt = pd.to_numeric(resolve_column(time, df, "随访时间"), errors="coerce").to_numpy(float)
        ee = pd.to_numeric(resolve_column(event, df, "事件指示"), errors="coerce").to_numpy(float)
        ok = np.isfinite(tt) & np.isfinite(ee) & np.isfinite(po) & np.isfinite(pn)
        r = nri_survival(tt[ok], ee[ok], po[ok], pn[ok], t0, cuts, n_boot=n_boot)
        title, n = "生存 NRI/IDI", int(ok.sum())
        case_mask = (tt[ok] <= t0) & (ee[ok].astype(int) == 1)
        # t0 之前就被删失的人既不是病例也不是对照，NRI 计算里权重为 0；
        # 表格与散点必须用同一个 keep 掩码，否则图上"对照 n=154"和表里 62 对不上
        keep_mask = case_mask | (tt[ok] > t0)
    else:
        yy = coerce_binary(resolve_column(y, df, "结局"), "结局").astype(float).to_numpy()
        ok = np.isfinite(yy) & np.isfinite(po) & np.isfinite(pn)
        r = nri_binary(yy[ok], po[ok], pn[ok], cuts, n_boot=n_boot)
        title, n = "NRI/IDI", int(ok.sum())
        case_mask = yy[ok] == 1
        keep_mask = np.ones(len(case_mask), dtype=bool)

    rows = []
    for key, label in (("nri", "NRI 合计"), ("nri_events", "NRI 病例"),
                       ("nri_nonevents", "NRI 对照"), ("nri_continuous", "NRI 连续"),
                       ("idi", "IDI")):
        lo, hi = r[f"{key}_ci"]
        rows.append({"指标": label, "估计值": r[key], "95%CI下限": lo,
                     "95%CI上限": hi, "P值": fmt_p(r[f"{key}_p"])})
    tab = pd.DataFrame(rows)

    res = Result.create(title or "NRI/IDI", run, n=int(n),
                        n_case=r["n_case"], n_control=r["n_control"])
    for key, mask in (("all", keep_mask), ("case", case_mask),
                      ("control", keep_mask & ~case_mask)):
        res.add_table(f"reclass_{key}",
                      _reclass_frame(po[ok], pn[ok], r["cuts"], mask))
    res.add_table("nri_idi", tab.round(4))

    # 病例/对照各自的上调、下调、不变人数——论文里"重分类了多少人"就靠这张表
    n_case, n_ctrl = r["n_case"], r["n_control"]
    up_c, dn_c = r["n_up_case"], r["n_down_case"]
    up_n, dn_n = r["n_up_control"], r["n_down_control"]
    res.add_table("reclass_summary", pd.DataFrame([
        {"人群": "病例（发生事件）", "n": n_case, "风险上调": up_c,
         "上调占比": f"{up_c / max(n_case, 1):.1%}", "风险下调": dn_c,
         "下调占比": f"{dn_c / max(n_case, 1):.1%}",
         "未变": n_case - up_c - dn_c,
         "NRI 分量": round(r["nri_events"], 3)},
        {"人群": "对照（未发生）", "n": n_ctrl, "风险上调": up_n,
         "上调占比": f"{up_n / max(n_ctrl, 1):.1%}", "风险下调": dn_n,
         "下调占比": f"{dn_n / max(n_ctrl, 1):.1%}",
         "未变": n_ctrl - up_n - dn_n,
         "NRI 分量": round(r["nri_nonevents"], 3)},
    ]))

    res.add_metric("nri", r["nri"])
    res.add_metric("nri_ci", [round(x, 4) for x in r["nri_ci"]])
    res.add_metric("nri_p", fmt_p(r["nri_p"]))
    res.add_metric("nri_continuous", r["nri_continuous"])
    res.add_metric("idi", r["idi"])
    res.add_metric("idi_ci", [round(x, 4) for x in r["idi_ci"]])
    res.add_metric("idi_p", fmt_p(r["idi_p"]))
    res.add_metric("relative_idi", r["relative_idi"])
    res.add_metric("discrimination_slope_old", r["is_old"])
    res.add_metric("discrimination_slope_new", r["is_new"])
    res.add_metric("cuts", r["cuts"])
    if time is not None:
        res.add_metric("t0", float(t0))
    if r["n_case"] < 20 or r["n_control"] < 20:
        res.warn("病例或对照不足 20 例，NRI 的置信区间会很宽")
    # 切点与绝对风险不匹配时，所有人挤在同一层，分类 NRI 恒为 0 且看起来"很稳"
    k = len(r["cuts"]) + 1
    share_old = np.bincount(_cats(po[ok], r["cuts"]), minlength=k).max() / max(len(po[ok]), 1)
    share_new = np.bincount(_cats(pn[ok], r["cuts"]), minlength=k).max() / max(len(pn[ok]), 1)
    if max(share_old, share_new) > 0.9:
        res.warn(
            f"有 {max(share_old, share_new):.0%} 的样本落在同一个风险层："
            f"分层切点（{'、'.join(f'{c:g}' for c in r['cuts'])}）与这批人的绝对风险不匹配，"
            "分类 NRI 会被压成 0。请按实际风险范围重设切点，或改看连续 NRI"
        )

    direction = "改善" if r["nri"] > 0 else "变差"
    res.add_text(
        f"新模型相对旧模型 NRI={r['nri']:.3f}"
        f"（95%CI {r['nri_ci'][0]:.3f}–{r['nri_ci'][1]:.3f}，{p_label(r['nri_p'])}），"
        f"整体{direction}；IDI={r['idi']:.4f}"
        f"（{r['idi_ci'][0]:.4f}–{r['idi_ci'][1]:.4f}，{p_label(r['idi_p'])}）。"
    )
    res.add_text(
        f"分层切点 {'、'.join(f'{c:g}' for c in r['cuts'])}。病例中 {up_c} 例上调、"
        f"{dn_c} 例下调；对照中 {up_n} 例上调、{dn_n} 例下调。"
        "NRI 正值表示新模型把病例判高、把对照判低的比例净增加。"
    )
    res.add_text(
        "分类 NRI 依赖分层切点：换一套切点，NRI 的大小乃至显著性都可能改变。"
        "连续 NRI 不设切点但会把微小变化也算进去，容易虚高，两个都要报。"
    )
    if r["nri_p"] > 0.05:
        res.warn("NRI 未达统计学显著，不能仅凭点估计宣称新指标有增量价值")

    if plot:
        _plot_nri(res, po[ok][keep_mask], pn[ok][keep_mask], case_mask[keep_mask], r,
                  r["cuts"], title=title, dpi=dpi, fmt=fmt)
    _export_nri(res, export)
    res.save()
    return res


def _plot_nri(res: Result, po: np.ndarray, pn: np.ndarray, case: np.ndarray,
              r: dict, cuts: list[float], title: str | None, dpi: int,
              fmt: str) -> None:
    """左：NRI 三个分量 + IDI 的估计与 CI；右：旧 vs 新预测概率散点（含分层线）。"""
    plt = style()
    fig, axes = plt.subplots(1, 2, figsize=(10.4, 4.3))

    ax = axes[0]
    labels = ["NRI 病例", "NRI 对照", "NRI 合计", "IDI"]
    keys = ("nri_events", "nri_nonevents", "nri", "idi")
    vals = [r[k] for k in keys]
    los = [r[k + "_ci"][0] for k in keys]
    his = [r[k + "_ci"][1] for k in keys]
    ypos = np.arange(len(labels))[::-1]
    colors = ["#2f54eb", "#13c2c2", "#722ed1", "#eb2f96"]
    for i, (v, lo, hi, c) in enumerate(zip(vals, los, his, colors, strict=True)):
        ax.plot([lo, hi], [ypos[i], ypos[i]], color=c, lw=1.6)
        ax.scatter(v, ypos[i], s=70, color=c, zorder=3)
        txt = f"{v:.3f}" if abs(v) < 10 else f"{v:.2f}"
        ax.text(hi, ypos[i], f"  {txt}", va="center", fontsize=8.5, color=c)
    ax.axvline(0, color="black", lw=0.9)
    ax.set_yticks(ypos, labels)
    ax.set_xlabel("估计值（95%CI）")
    ax.set_title("增量价值", fontsize=10.5)
    ax.grid(axis="x", ls=":", color="#ededed")
    ax.set_axisbelow(True)
    ax.margins(x=0.18)

    ax = axes[1]
    ax.scatter(po[~case], pn[~case], s=14, alpha=0.4, label=f"对照（n={int((~case).sum())}）",
               color="#8c8c8c", edgecolors="none")
    ax.scatter(po[case], pn[case], s=16, alpha=0.6, label=f"病例（n={int(case.sum())}）",
               color="#eb2f96", edgecolors="none")
    ax.plot([0, 1], [0, 1], "--", color="#595959", lw=1)
    for c in cuts:      # 分层切点画出来，"上调/下调"才有参照
        ax.axvline(c, color="#bfbfbf", ls=":", lw=0.8)
        ax.axhline(c, color="#bfbfbf", ls=":", lw=0.8)
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.set_aspect("equal")
    ax.set_xlabel("旧模型预测概率")
    ax.set_ylabel("新模型预测概率")
    ax.set_title("重分类散点（对角线上方=风险上调）", fontsize=10.5)
    ax.legend(frameon=False, fontsize=8.5, loc="lower right")
    fig.suptitle(title or "NRI / IDI", fontsize=11)
    fig.tight_layout()
    key = "nri_idi" if fmt == "png" else f"nri_idi.{fmt}"
    res.add_figure(fig, key, dpi=dpi)
    plt.close(fig)


def _export_nri(res: Result, export) -> None:
    exports = parse_exports(export)
    if not exports:
        return
    from ._docx_table import write_docx_table
    from ._xlsx_table import write_xlsx_table

    plans = [("nri_idi", "表 NRI 与 IDI（Bootstrap 95%CI）"),
             ("reclass_summary", "表 重分类人数（病例 / 对照）"),
             ("reclass_all", "表 重分类交叉表（全部）"),
             ("reclass_case", "表 重分类交叉表（病例）"),
             ("reclass_control", "表 重分类交叉表（对照）")]
    files: list[str] = []
    for key, caption in plans:
        if key not in res.tables:
            continue
        t = res.tables[key]
        if "excel" in exports:
            files.append(str(write_xlsx_table(
                res.run.tables_dir / f"{key}.xlsx", t.astype(str).values.tolist(),
                sheet_name=key[:28])))
        if "word" in exports:
            files.append(str(write_docx_table(
                res.run.tables_dir / f"{key}.docx",
                [list(t.columns)] + [list(map(str, r)) for r in t.itertuples(index=False)],
                title=caption)))
    if files:
        res.add_metric("files", files)
