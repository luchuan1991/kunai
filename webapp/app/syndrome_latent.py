"""证候的无金标测量：一致性、潜类别模型、误分类校正。

为什么单独建这个模块
--------------------
中医证候没有金标准。这不是「暂时没有」，而是**在可预见的将来不会有**：
证候本身是复合判断，任何单一生物标志物都无法充当参照。

没有金标准会带来三个连锁后果，逐个都必须处理：

1. **不可报告的一致性**：只报 Kappa 会误导。证候分布高度偏斜（某证型占六七成）时，
   Kappa 悖论会让「一致率 85%」显示成 κ=0.3。必须同时给 AC1 与 PABAK。
2. **不可知的判读者性能**：没人知道自己判得准不准。用 ≥3 位判读者（或 ≥3 套指标体系）
   的潜类别模型（Hui–Walter / Dawid–Skene）可**同时估计**每人的敏感度、特异度与真实患病率
   ——不需要金标准，代价是「条件独立」这一假设必须检验并声明。
3. **被稀释的关联**：拿错分的标签去做组学关联，效应会被系统性衰减。
   若 Se=0.7、Sp=0.8，观测到的组间差异只有真实值的约 50%，样本量需要 4 倍。
   这不是「统计不显著」，是**测出来的东西本来就不是你要的那个**。

本模块只做测量，不做「证候是什么」的定义。定义属于学术共识，代码不替它拍板。

三条边界
--------
* 只接受**已判定**的标签矩阵（患者 × 判读者），不接受症状原始条目；
  把症状合成为证候是另一件事（IRT/因子分析），混在一起会让责任无法追溯。
* 潜类别模型**必须报告条件独立检验**；局部依赖会让 Se/Sp 被高估，方向是「看起来更一致」，
  这正是最危险的那一侧。
* 误分类校正只在 ``Se+Sp>1`` 时有意义。低于这个门槛，标签不比抛硬币好，
  任何「校正」都是把噪声放大成结论——此时应当直接说「这套判定不可用」。
"""

from __future__ import annotations

import math
from typing import Any, Iterable, Sequence

import numpy as np
import pandas as pd

# ---------------------------------------------------------------------------
# 一、一致性：四个指标一起看，缺一个就会误读
# ---------------------------------------------------------------------------
def _item_counts(codes: np.ndarray, n_cat: int) -> np.ndarray:
    """每道「题」（患者）× 每个类别的计数矩阵。缺失用 -1 标记，不计入。"""
    n, r = codes.shape
    out = np.zeros((n, n_cat), dtype=float)
    for j in range(n_cat):
        out[:, j] = (codes == j).sum(axis=1)
    return out


def agreement(labels: pd.DataFrame) -> dict[str, Any]:
    """多判读者一致性。返回三个指标与逐对矩阵。

    ``labels``：行=患者，列=判读者，值=证候类别（字符串或整数），缺失可以是 NaN/空。

    为什么要四个指标：

    * **Fleiss κ**：教科书写法，但对偏斜分布敏感（Kappa 悖论）；
    * **Gwet AC1**：同样场景下稳定得多，是「κ 很低但一致率很高」时的解药；
    * **PABAK**：直接把一致率线性映射到 [-1,1]，最保守的解释；
    * **Krippendorff α**：允许缺失，判读者数不固定时唯一正确的选择。

    只报 κ 的稿子，在证候研究里几乎一定会被审稿人问「你的 κ 为什么和一致率差这么远」。
    """
    if labels.shape[1] < 2:
        raise ValueError("至少需要 2 名判读者")
    df = labels.copy()
    cats = sorted({str(v) for v in df.values.ravel() if pd.notna(v)})
    if len(cats) < 2:
        raise ValueError("只出现了一个类别，无法计算一致性")
    n_cat = len(cats)
    code_map = {c: i for i, c in enumerate(cats)}
    codes = np.full(df.shape, -1, dtype=int)
    for j, col in enumerate(df.columns):
        for i, v in enumerate(df[col].values):
            if pd.notna(v):
                codes[i, j] = code_map[str(v)]

    m = (codes >= 0).sum(axis=1)                      # 每例实际判读人数
    keep = m >= 2
    codes, m = codes[keep], m[keep]
    n = codes.shape[0]
    if n == 0:
        raise ValueError("没有一例被 ≥2 名判读者评判")

    counts = _item_counts(codes, n_cat)
    # Fleiss：P_i = Σ n_ij(n_ij-1) / (m_i(m_i-1))
    with np.errstate(invalid="ignore", divide="ignore"):
        p_item = (counts * (counts - 1)).sum(axis=1) / (m * (m - 1))
    po = float(np.mean(p_item))
    p_j = counts.sum(axis=0) / m.sum()
    pe = float(np.sum(p_j ** 2))
    fleiss = (po - pe) / (1 - pe) if pe < 1 else float("nan")
    # Gwet AC1：pe* = Σ p_j(1-p_j)/(q-1)
    pe_ac1 = float(np.sum(p_j * (1 - p_j)) / (n_cat - 1))
    ac1 = (po - pe_ac1) / (1 - pe_ac1) if pe_ac1 < 1 else float("nan")
    pabak = 2 * po - 1

    # Krippendorff nominal alpha（允许缺失）
    o = np.zeros((n_cat, n_cat), dtype=float)
    for i in range(n):
        row = counts[i]
        mi = row.sum()
        if mi < 2:
            continue
        for a in range(n_cat):
            for b in range(n_cat):
                # 对角项必须计入（n_c 的定义含对角）：完美一致时 off-diagonal 全 0，
                # 若只算非对角，total 会变成 0，α 恒为 nan——这个坑只在完美数据上暴露。
                num = row[a] * (row[a] - 1) if a == b else row[a] * row[b]
                o[a, b] += num / (mi - 1)
    n_c = o.sum(axis=0)
    total = n_c.sum()
    do = o.sum() - np.trace(o)          # δ²(c,c)=0，一致性只算非对角
    de = (total ** 2 - (n_c ** 2).sum())
    alpha = 1 - (total - 1) * do / de if de > 0 else float("nan")

    # 逐对：κ 与 AC1 都要（两名判读者时 Fleiss 退化为 κ）
    pairs = []
    for a in range(df.shape[1]):
        for b in range(a + 1, df.shape[1]):
            sub = codes[keep][:, [a, b]]
            ok = (sub >= 0).all(axis=1)
            if ok.sum() < 3:
                continue
            x, y = sub[ok, 0], sub[ok, 1]
            agree = float(np.mean(x == y))
            conf = np.zeros((n_cat, n_cat))
            for i, j in zip(x, y, strict=True):
                conf[i, j] += 1
            expected = float(np.sum(conf.sum(axis=0) * conf.sum(axis=1)) / conf.sum() ** 2)
            k = (agree - expected) / (1 - expected) if expected < 1 else float("nan")
            pj = conf.sum(axis=0) / conf.sum()
            pk = conf.sum(axis=1) / conf.sum()
            pe_pair = float(np.sum(pj * pk))
            k2 = (agree - pe_pair) / (1 - pe_pair) if pe_pair < 1 else float("nan")
            p_jj = (pj + pk) / 2
            pe_a = float(np.sum(p_jj * (1 - p_jj)) / (n_cat - 1))
            pairs.append({
                "rater_a": str(df.columns[a]), "rater_b": str(df.columns[b]),
                "n": int(ok.sum()), "agreement": round(agree, 4),
                "kappa": round(k, 4), "kappa_symmetric": round(k2, 4),
                "ac1": round((agree - pe_a) / (1 - pe_a), 4) if pe_a < 1 else float("nan"),
            })

    prevalence = [{"category": cats[j], "share": round(float(p_j[j]), 4),
                   "n": int(counts[:, j].sum())} for j in range(n_cat)]
    top = max(p_j) if len(p_j) else 0.0
    notes: list[str] = []
    if fleiss == fleiss and po - fleiss > 0.25:
        notes.append(
            f"一致率 {po:.1%} 但 Fleiss κ 仅 {fleiss:.3f}：典型 Kappa 悖论，"
            f"由优势类别占 {top:.0%} 造成。请同时报告 AC1（{ac1:.3f}）与 PABAK（{pabak:.3f}），"
            f"不要只写 κ。")
    if fleiss == fleiss and fleiss < 0.4:
        notes.append("κ<0.4：无论用什么指标，这套判定都不足以支撑「按证候分组比较」的结论。"
                     "先解决判定标准与培训，再做组学。")
    return {
        "n_items": int(n), "n_raters": int(df.shape[1]), "categories": cats,
        "observed_agreement": round(po, 4),
        "expected_agreement": round(pe, 4),
        "fleiss_kappa": round(fleiss, 4),
        "gwet_ac1": round(ac1, 4),
        "pabak": round(pabak, 4),
        "krippendorff_alpha": round(alpha, 4),
        "pairwise": pairs,
        "prevalence": prevalence,
        "notes": notes,
        "interpretation": _agreement_sentence(po, fleiss, ac1, pabak),
    }


def _agreement_sentence(po: float, k: float, ac1: float, pabak: float) -> str:
    def band(v: float) -> str:
        if v != v:
            return "无法判定"
        return "差" if v < 0.4 else "中等" if v < 0.6 else "良好" if v < 0.8 else "很好"

    return (f"一致率 {po:.1%}；Fleiss κ={k:.3f}（{band(k)}）、AC1={ac1:.3f}（{band(ac1)}）、"
            f"PABAK={pabak:.3f}。判断判定体系是否可用，以 AC1 与 PABAK 为主、κ 作参照。")


# ---------------------------------------------------------------------------
# 二、无金标潜类别模型（Hui–Walter / Dawid–Skene）
# ---------------------------------------------------------------------------
def _logsumexp(x: np.ndarray) -> np.ndarray:
    m = np.max(x, axis=1, keepdims=True)
    return (m + np.log(np.sum(np.exp(x - m), axis=1, keepdims=True))).ravel()


def _encode(labels: pd.DataFrame) -> tuple[np.ndarray, list[str], dict[str, int]]:
    cats = sorted({str(v) for v in labels.values.ravel() if pd.notna(v)})
    code = {c: i for i, c in enumerate(cats)}
    codes = np.full(labels.shape, -1, dtype=int)
    for j, col in enumerate(labels.columns):
        for i, v in enumerate(labels[col].values):
            if pd.notna(v):
                codes[i, j] = code[str(v)]
    return codes, cats, code


def fit_latent_class(labels: pd.DataFrame, n_classes: int = 2, *,
                     positive_class: str | None = None,
                     max_iter: int = 500, tol: float = 1e-8,
                     n_init: int = 8, seed: int = 42) -> dict[str, Any]:
    """无金标准下估计「真实类别」与每位判读者的表现。

    模型（Dawid–Skene，二分类时等价于 Hui–Walter）：

        π_k = P(真实类别=k)
        θ[r,k,j] = P(判读者 r 判为 j | 真实类别=k)
        P(观测) = Π_i Σ_k π_k Π_r θ[r,k,y_ir]

    需要 **≥3 名判读者**。两名判读者时模型不可识别（无数解），
    此时只能报一致性，不能报敏感度/特异度——这一点必须明说，不能糊过去。

    返回每位判读者的敏感度/特异度（K=2 时）、后验概率、以及**条件独立检验**。
    """
    if labels.shape[1] < 3:
        raise ValueError(
            "潜类别模型需要 ≥3 名判读者（或 ≥3 套独立指标体系）。"
            "两名判读者时敏感度与特异度不可识别——只能报一致性，不能声称「谁判得准」。")
    codes, cats, _ = _encode(labels)
    n, r = codes.shape
    k_cat = len(cats)
    if n < 20:
        raise ValueError("样本量 <20，潜类别模型不稳定，先扩大样本或做描述性一致性")

    observed = codes >= 0
    best: dict[str, Any] | None = None
    for init in range(max(1, n_init)):
        rng = np.random.default_rng(seed + init)
        # 责任度初始化：列和为 1 的随机矩阵
        gamma = rng.dirichlet(np.ones(n_classes), size=n)
        pi = gamma.mean(axis=0)
        theta = np.full((r, n_classes, k_cat), 1.0 / k_cat)
        prev_ll = -np.inf
        ll = -np.inf
        for _ in range(max_iter):
            # M 步
            pi = np.clip(gamma.mean(axis=0), 1e-8, None)
            pi = pi / pi.sum()
            for rr in range(r):
                mask = observed[:, rr]
                for kk in range(n_classes):
                    w = gamma[mask, kk]
                    if w.sum() <= 0:
                        theta[rr, kk] = 1.0 / k_cat
                        continue
                    cnt = np.bincount(codes[mask, rr], minlength=k_cat).astype(float)
                    # 按责任度加权
                    for j in range(k_cat):
                        theta[rr, kk, j] = (w * (codes[mask, rr] == j)).sum()
                    theta[rr, kk] = np.clip(theta[rr, kk], 1e-6, None)
                    theta[rr, kk] /= theta[rr, kk].sum()
            # E 步
            logp = np.tile(np.log(pi), (n, 1))
            for rr in range(r):
                mask = observed[:, rr]
                for kk in range(n_classes):
                    logp[mask, kk] += np.log(theta[rr, kk, codes[mask, rr]])
            ll = float(_logsumexp(logp).sum())
            logp -= _logsumexp(logp)[:, None]
            gamma = np.exp(logp)
            if abs(ll - prev_ll) < tol * max(1.0, abs(ll)):
                break
            prev_ll = ll
        if best is None or ll > best["loglik"]:
            best = {"loglik": ll, "pi": pi.copy(), "theta": theta.copy(),
                    "gamma": gamma.copy(), "iters": _ + 1}

    assert best is not None
    pi, theta, gamma = best["pi"], best["theta"], best["gamma"]
    # 标签排序：按估计患病率降序，保证两次运行结果可直接比较（消除标签互换）
    order = np.argsort(-pi)
    pi, theta, gamma = pi[order], theta[:, order, :], gamma[:, order]

    n_par = (n_classes - 1) + r * n_classes * (k_cat - 1)
    bic = -2 * best["loglik"] + n_par * math.log(n)
    aic = -2 * best["loglik"] + 2 * n_par

    # 潜类别的名字：用判读者的加权投票还原（否则「class 1」无法与临床对话）
    class_label: list[str] = []
    for kk in range(n_classes):
        # 按责任度加权，统计该潜类别下判读者实际给出的类别分布
        vote = np.zeros(k_cat)
        for rr in range(r):
            mask = observed[:, rr]
            for j in range(k_cat):
                vote[j] += (gamma[mask, kk] * (codes[mask, rr] == j)).sum()
        class_label.append(cats[int(np.argmax(vote))] if vote.sum() > 0 else cats[0])

    pos = str(positive_class) if positive_class is not None else None
    k_pos = class_label.index(pos) if (pos is not None and pos in class_label) else None
    not_pos_share = float(1 - pi[k_pos]) if k_pos is not None else float("nan")

    raters = []
    for rr, name in enumerate(labels.columns):
        row = {"rater": str(name), "levels": cats, "confusion": {
            f"true_{class_label[kk]}": {cats[j]: round(float(theta[rr, kk, j]), 4)
                                        for j in range(k_cat)}
            for kk in range(n_classes)}}
        if k_pos is not None:
            jpos = cats.index(pos)
            row["positive_class"] = pos
            # 敏感度：真阳性被判阳；特异度：真阴性被判阴（按各类占比加权）
            row["sensitivity"] = round(float(theta[rr, k_pos, jpos]), 4)
            if n_classes == 2:
                row["specificity"] = round(float(theta[rr, 1 - k_pos, 1 - jpos]), 4)
            else:
                w = np.array([pi[kk] for kk in range(n_classes) if kk != k_pos])
                numer = sum(pi[kk] * (1 - theta[rr, kk, jpos])
                            for kk in range(n_classes) if kk != k_pos)
                row["specificity"] = round(float(numer / not_pos_share), 4) if not_pos_share > 0 else float("nan")
        raters.append(row)

    # 条件独立诊断：观察到的判读者两两联合分布 vs 模型隐含
    ld = []
    for a in range(r):
        for b in range(a + 1, r):
            ok = observed[:, a] & observed[:, b]
            if ok.sum() < 10:
                continue
            obs = np.zeros((k_cat, k_cat))
            for i, j in zip(codes[ok, a], codes[ok, b], strict=True):
                obs[i, j] += 1
            obs /= obs.sum()
            exp = np.zeros((k_cat, k_cat))
            for kk in range(n_classes):
                exp += pi[kk] * np.outer(theta[a, kk], theta[b, kk])
            ld.append({"rater_a": str(labels.columns[a]), "rater_b": str(labels.columns[b]),
                       "max_abs_diff": round(float(np.abs(obs - exp).max()), 4),
                       "verdict": "存在局部依赖" if np.abs(obs - exp).max() > 0.10 else "大致相符"})
    # 残差检验有个盲区：两名判读者完全一致时，EM 会把他们的 Se/Sp 推到≈1，
    # 从而「解释」掉全部依赖，残差反而为 0。所以要另给一条直接判据。
    near_identical: list[str] = []
    for a in range(r):
        for b in range(a + 1, r):
            ok = observed[:, a] & observed[:, b]
            if ok.sum() >= 10 and float(np.mean(codes[ok, a] == codes[ok, b])) >= 0.97:
                near_identical.append(f"{labels.columns[a]}↔{labels.columns[b]}")
    max_ld = max((x["max_abs_diff"] for x in ld), default=0.0)

    entropy = float(-(gamma * np.log(np.clip(gamma, 1e-12, None))).sum(axis=1).mean())
    max_post = gamma.max(axis=1)
    notes: list[str] = []
    if near_identical:
        notes.append(
            "以下判读者对几乎完全一致（≥97%）：" + "、".join(near_identical) + "。"
            "此时模型会把他们的敏感度/特异度推到接近 1，条件独立假设无法检验。"
            "若他们是同院/同流派或一人复核另一人，应视为同一判读者，不能算作独立证据。")
    extreme = [r["rater"] for r in raters
               if (r.get("sensitivity") or 0) > 0.99 or (r.get("specificity") or 0) > 0.99]
    if extreme:
        notes.append("判读表现接近 100% 的：" + "、".join(extreme) + "。"
                     "真实判读很少这么准，这通常是局部依赖或类别数设置不当的征兆。")
    if max_ld > 0.10:
        notes.append(
            f"条件独立假设可能不成立（最大残差 {max_ld:.2f}）。同院/同流派判读者常违反此假设，"
            f"此时敏感度特异度会被高估。建议按流派分层重跑，或加随机效应（需更多判读者）。")
    notes.append("潜类别模型的类别是「统计类」，不是证候定义。命名必须回到临床共识，"
                 "不得把 latent class 1 直接写成「气虚证」。")
    return {
        "n_items": int(n), "n_raters": int(r), "n_classes": int(n_classes),
        "class_share": [round(float(x), 4) for x in pi],
        "class_label": class_label,
        "positive_class": pos,
        "positive_share": round(float(pi[k_pos]), 4) if k_pos is not None else None,
        "posteriors": gamma,
        "raters": raters,
        "loglik": round(float(best["loglik"]), 3),
        "n_params": int(n_par), "bic": round(float(bic), 2), "aic": round(float(aic), 2),
        "mean_entropy": round(entropy, 4),
        "confident_share": round(float(np.mean(max_post >= 0.8)), 4),
        "local_dependence": ld,
        "identified": True,
        "warnings": notes,
        "reading": _lca_sentence(pi, max_post, max_ld),
    }


def _lca_sentence(pi: np.ndarray, max_post: np.ndarray, max_ld: float) -> str:
    share = "、".join(f"{x:.0%}" for x in pi)
    conf = float(np.mean(max_post >= 0.8))
    return (f"估计各类别占比 {share}；后验≥0.8 的病例占 {conf:.0%}。"
            f"其余病例属于「测量不确定」，做组学比较时不能当硬标签用。")


def select_n_classes(labels: pd.DataFrame, ks: Iterable[int] = (2, 3, 4),
                     seed: int = 42) -> dict[str, Any]:
    """按 BIC 选类别数。K 越大越容易过拟合，BIC 惩罚项会挡住。"""
    rows = []
    for k in ks:
        try:
            fit = fit_latent_class(labels, n_classes=k, seed=seed)
        except ValueError as exc:
            rows.append({"n_classes": k, "error": str(exc)})
            continue
        rows.append({"n_classes": k, "bic": fit["bic"], "aic": fit["aic"],
                     "mean_entropy": fit["mean_entropy"],
                     "confident_share": fit["confident_share"],
                     "class_share": fit["class_share"]})
    ok = [r for r in rows if "bic" in r]
    best = min(ok, key=lambda r: r["bic"]) if ok else None
    return {"table": rows, "best_by_bic": best["n_classes"] if best else None,
            "note": "BIC 选的是统计拟合优度，不是临床可解释性；最终类别数要能和证候命名对上。"}


def bootstrap_ci(labels: pd.DataFrame, n_classes: int = 2, n_boot: int = 200,
                 seed: int = 42, alpha: float = 0.05,
                 positive_class: str | None = None) -> dict[str, Any]:
    """百分位 bootstrap：给类别占比与各判读者 Se/Sp 一个区间。

    没有区间就没法判断「两位医师的差异是真差异还是抽样噪声」——
    而「谁判得准」恰恰是证候研究最容易被追问的一句。
    """
    point = fit_latent_class(labels, n_classes=n_classes, seed=seed,
                             positive_class=positive_class)
    rng = np.random.default_rng(seed)
    n = labels.shape[0]
    pi_boot, se_boot, sp_boot = [], [], []
    done = 0
    for _ in range(n_boot):
        idx = rng.integers(0, n, n)
        try:
            f = fit_latent_class(labels.iloc[idx].reset_index(drop=True),
                                 n_classes=n_classes, seed=seed, n_init=2,
                                 positive_class=positive_class)
        except ValueError:
            continue
        pi_boot.append(f["class_share"])
        if n_classes == 2:
            se_boot.append([r.get("sensitivity", float("nan")) for r in f["raters"]])
            sp_boot.append([r.get("specificity", float("nan")) for r in f["raters"]])
        done += 1
    if done < 10:
        return {"ok": False, "reason": "有效 bootstrap 次数 <10，样本或类别太少"}
    lo, hi = 100 * alpha / 2, 100 * (1 - alpha / 2)

    def ci(arr: np.ndarray) -> list[list[float]]:
        return [[round(float(np.percentile(arr[:, j], lo)), 4),
                 round(float(np.percentile(arr[:, j], hi)), 4)] for j in range(arr.shape[1])]

    out: dict[str, Any] = {
        "ok": True, "n_boot_ok": done, "class_share": point["class_share"],
        "class_share_ci": ci(np.array(pi_boot)),
    }
    if n_classes == 2:
        out["sensitivity_ci"] = ci(np.array(se_boot))
        out["specificity_ci"] = ci(np.array(sp_boot))
        out["raters"] = [r["rater"] for r in point["raters"]]
    return out


# ---------------------------------------------------------------------------
# 三、误分类校正：把「测不准」换算成「差多少」
# ---------------------------------------------------------------------------
def attenuation_factor(se: float, sp: float) -> float:
    """非差异错分下，观测效应 ≈ 真实效应 × (Se+Sp−1)。

    这个系数小于 1 就是衰减；≤0 表示判定体系不比随机好，校正无意义。
    """
    lam = float(se) + float(sp) - 1.0
    if lam <= 0:
        raise ValueError(
            f"Se+Sp−1={lam:.2f} ≤ 0：这套判定不比抛硬币好，任何校正都只会把噪声放大。"
            "结论应当是「该判定体系不可用」，而不是继续分析。")
    return lam


def n_inflation(se: float, sp: float) -> float:
    """要在错分下保持同样的检验效能，样本量需要乘以 1/λ²。"""
    lam = attenuation_factor(se, sp)
    return 1.0 / (lam ** 2)


def correct_mean_difference(y: Sequence[float], group: Sequence[Any], *,
                            se: float, sp: float, prevalence: float | None = None,
                            positive: Any = 1) -> dict[str, Any]:
    """两组均值差在错分下的校正。

    ``y``：连续指标（菌群 α 多样性、代谢物丰度、Shannon 指数…）
    ``group``：**观测到的**分组标签（阳性=``positive``）
    ``se``/``sp``：该标签相对「真实证候状态」的敏感度/特异度（来自潜类别模型）
    ``prevalence``：真实阳性率；缺省用观测率反解

    推导（非差异错分）：
        P(观测+)=a=πSe+(1−π)(1−Sp)，P(观测−)=1−a
        E[y|观测+] = [πSe μ₁ + (1−π)(1−Sp) μ₀]/a
        E[y|观测−] = [π(1−Se) μ₁ + (1−π)Sp μ₀]/(1−a)
    两式联立解出 μ₁、μ₀。

    **只在 Se+Sp>1 时给出数字**：否则返回 ``identified=False`` 并说明原因。
    """
    yv = np.asarray([float(v) for v in y], dtype=float)
    gv = np.asarray([1 if v == positive else 0 for v in group], dtype=int)
    if len(yv) != len(gv):
        raise ValueError("y 与 group 长度不一致")
    ok = np.isfinite(yv)
    yv, gv = yv[ok], gv[ok]
    if len(yv) < 30:
        raise ValueError("有效样本 <30，校正结果不可靠")
    try:
        lam = attenuation_factor(se, sp)
    except ValueError as exc:
        return {"identified": False, "reason": str(exc), "se": se, "sp": sp}

    p_obs = float(gv.mean())
    if prevalence is None:
        # 由观测率反解真实率：p_obs = πSe + (1−π)(1−Sp)
        denom = (se + sp - 1)
        pi_hat = (p_obs + sp - 1) / denom
        prevalence = float(min(max(pi_hat, 0.001), 0.999))
    pi = float(prevalence)
    a = pi * se + (1 - pi) * (1 - sp)
    b = 1 - a
    if a <= 0 or b <= 0:
        return {"identified": False, "reason": "反解出的观测阳性率退化，无法校正",
                "se": se, "sp": sp, "prevalence": pi}

    m1 = float(yv[gv == 1].mean()) if (gv == 1).any() else float("nan")
    m0 = float(yv[gv == 0].mean()) if (gv == 0).any() else float("nan")
    if not (math.isfinite(m1) and math.isfinite(m0)):
        return {"identified": False, "reason": "某一组没有观测样本", "se": se, "sp": sp}

    # 解 2×2 线性方程组
    A = np.array([[pi * se, (1 - pi) * (1 - sp)],
                  [pi * (1 - se), (1 - pi) * sp]], dtype=float)
    rhs = np.array([m1 * a, m0 * b], dtype=float)
    try:
        mu1, mu0 = np.linalg.solve(A, rhs)
    except np.linalg.LinAlgError:
        return {"identified": False, "reason": "方程奇异（Se/Sp 组合导致无法反解）",
                "se": se, "sp": sp}

    naive = m1 - m0
    corrected = float(mu1 - mu0)
    return {
        "identified": True,
        "naive_diff": round(naive, 4),
        "corrected_diff": round(corrected, 4),
        "naive_mu_positive": round(m1, 4), "naive_mu_negative": round(m0, 4),
        "corrected_mu_positive": round(float(mu1), 4),
        "corrected_mu_negative": round(float(mu0), 4),
        "attenuation": round(naive / corrected, 4) if corrected not in (0.0,) else float("nan"),
        "lambda": round(lam, 4),
        "prevalence_used": round(pi, 4),
        "se": se, "sp": sp,
        "n": int(len(yv)),
        "n_inflation": round(n_inflation(se, sp), 2),
        "reading": (f"观测差异 {naive:.4g}，校正后 {corrected:.4g}；"
                    f"错分把效应压缩到约 {abs(naive / corrected):.0%}" if corrected
                    else f"观测差异 {naive:.4g}；校正后为 0，提示观测到的差异可由错分完全解释"),
        "caveat": "校正值依赖 Se/Sp 估计的正确性与其在两组间的一致性（非差异错分）。"
                  "若判读者对某类患者更敏感（差异错分），方向可能反转，需做敏感性分析。",
    }


def sensitivity_grid(y: Sequence[float], group: Sequence[Any], *,
                     se_range: tuple[float, float] = (0.6, 0.95),
                     sp_range: tuple[float, float] = (0.7, 0.99),
                     steps: int = 4, positive: Any = 1) -> dict[str, Any]:
    """对 Se/Sp 做网格敏感性分析：结论是否随错分程度翻转。"""
    ses = np.linspace(se_range[0], se_range[1], steps)
    sps = np.linspace(sp_range[0], sp_range[1], steps)
    rows = []
    for se in ses:
        for sp in sps:
            r = correct_mean_difference(y, group, se=float(se), sp=float(sp), positive=positive)
            rows.append({"se": round(float(se), 3), "sp": round(float(sp), 3),
                         "corrected_diff": r.get("corrected_diff"),
                         "identified": r.get("identified", False)})
    vals = [r["corrected_diff"] for r in rows if r.get("identified")]
    signs = {math.copysign(1, v) for v in vals if v}
    return {"grid": rows,
            "min": round(min(vals), 4) if vals else None,
            "max": round(max(vals), 4) if vals else None,
            "sign_stable": len(signs) <= 1,
            "note": ("在给定 Se/Sp 范围内，校正后效应方向不变" if len(signs) <= 1
                     else "校正后效应方向会随错分程度翻转——此时不应给出方向性结论")}


# ---------------------------------------------------------------------------
# 四、把后验变成能进分析的分组：三种策略，各有偏倚方向
# ---------------------------------------------------------------------------
def label_strategies(posteriors, *, threshold: float = 0.8, m: int = 10,
                     seed: int = 42) -> dict[str, Any]:
    """后验概率 → 可用于组学分析的分组。三条路，没有一条是无偏的。

    ==================  ====================================  ==============================
    策略                做法                                  偏倚方向
    ==================  ====================================  ==============================
    硬标签              取后验最大类                          错分使效应衰减（向 0）
    仅高置信亚组        只留 max 后验 ≥ threshold 的病例       选择偏倚：留下的多是「典型」病例，
                                                              效应偏大且不可外推
    后验多重插补        按后验抽样 m 次，各跑一遍再合并        方差正确，但计算量 ×m
    ==================  ====================================  ==============================

    实践中建议：主分析用多重插补，敏感性分析同时给硬标签与高置信亚组。
    只报其中一种，审稿人一定会问「换成另一种还在不在」。
    """
    p = np.asarray(posteriors, dtype=float)
    if p.ndim != 2 or p.shape[1] < 2:
        raise ValueError("posteriors 需要是 N×K（K≥2）的概率矩阵")
    if not np.allclose(p.sum(axis=1), 1.0, atol=1e-6):
        raise ValueError("posteriors 每一行必须和为 1")
    n, k = p.shape
    hard = p.argmax(axis=1)
    max_post = p.max(axis=1)
    conf = max_post >= threshold
    rng = np.random.default_rng(seed)
    draws = []
    for _ in range(max(1, min(int(m), 50))):
        u = rng.random(n)[:, None]
        draw = (np.cumsum(p, axis=1) >= u).argmax(axis=1)
        draws.append(draw.tolist())
    counts = np.bincount(hard, minlength=k).tolist()
    return {
        "n": int(n),
        "hard": {"labels": hard.tolist(), "counts": counts},
        "confident": {
            "threshold": threshold,
            "index": np.flatnonzero(conf).tolist(),
            "n": int(conf.sum()),
            "share": round(float(conf.mean()), 4),
            "class_counts": np.bincount(hard[conf], minlength=k).tolist(),
        },
        "imputations": {"m": len(draws), "draws": draws},
        "summary": (f"共 {n} 例：后验≥{threshold:.0%} 的 {int(conf.sum())} 例"
                    f"（{conf.mean():.0%}）。仅用这部分做组学，效应会偏大且不能外推；"
                    f"全样本请用 m={len(draws)} 次后验插补并合并。"),
        "references": ["Rubin 1987（多重插补合并规则）",
                       "Lanza et al. 2013（潜类别分析后的三步法）"],
    }


# ---------------------------------------------------------------------------
# 五、跨中心测量不变性（多组潜类别）
# ---------------------------------------------------------------------------
_INVARIANCE = ("configural", "metric", "scalar")


def _em_multigroup(codes: np.ndarray, gidx: np.ndarray, n_groups: int,
                   n_classes: int, invariance: str, *, max_iter: int, tol: float,
                   seed: int) -> dict[str, Any]:
    """多组 EM。``invariance`` 决定哪些参数跨组共享。

    * configural：θ、π 全按组自由 —— 假定各组连「判读行为」都不同
    * metric：θ 共享、π 自由 —— **判读标准一致，患病率可以不同**（多数多中心研究的目标）
    * scalar：θ、π 都共享 —— 连患病率都一样（很少成立，只在同质人群里有意义）
    """
    n, r = codes.shape
    k_cat = int(codes.max()) + 1
    observed = codes >= 0
    rng = np.random.default_rng(seed)
    gamma = rng.dirichlet(np.ones(n_classes), size=n)

    share_theta = invariance in ("metric", "scalar")
    share_pi = invariance == "scalar"
    theta = np.full((n_groups, r, n_classes, k_cat) if not share_theta
                    else (r, n_classes, k_cat), 1.0 / k_cat)
    pi = np.full((1 if share_pi else n_groups, n_classes), 1.0 / n_classes)

    ll = -np.inf
    for _ in range(max_iter):
        # --- M 步 ---
        if share_pi:
            pi = np.clip(gamma.mean(axis=0), 1e-8, None)
            pi = (pi / pi.sum())[None, :]
        else:
            pi = np.zeros((n_groups, n_classes))
            for gg in range(n_groups):
                m = gidx == gg
                pi[gg] = np.clip(gamma[m].mean(axis=0), 1e-8, None)
                pi[gg] /= pi[gg].sum()
        for rr in range(r):
            for kk in range(n_classes):
                for gg in range(n_groups):
                    if share_theta and gg > 0:
                        continue
                    m = (gidx == gg) if not share_theta else np.ones(n, dtype=bool)
                    sel = m & observed[:, rr]
                    w = gamma[sel, kk]
                    if w.sum() <= 0:
                        continue
                    dist = np.clip(np.array([(w * (codes[sel, rr] == j)).sum()
                                             for j in range(k_cat)]), 1e-6, None)
                    dist /= dist.sum()
                    if share_theta:
                        theta[rr, kk] = dist
                    else:
                        theta[gg, rr, kk] = dist
        # --- E 步 ---
        logp = np.zeros((n, n_classes))
        for i in range(n):
            gg = gidx[i]
            base = np.log(pi[0] if share_pi else pi[gg])
            logp[i] = base
        for rr in range(r):
            mask = observed[:, rr]
            for kk in range(n_classes):
                if share_theta:
                    logp[mask, kk] += np.log(theta[rr, kk, codes[mask, rr]])
                else:
                    for i in np.flatnonzero(mask):
                        logp[i, kk] += np.log(theta[gidx[i], rr, kk, codes[i, rr]])
        new_ll = float(_logsumexp(logp).sum())
        logp -= _logsumexp(logp)[:, None]
        gamma = np.exp(logp)
        if abs(new_ll - ll) < tol * max(1.0, abs(new_ll)):
            ll = new_ll
            break
        ll = new_ll

    n_par = 0
    n_par += (1 if share_pi else n_groups) * (n_classes - 1)
    n_par += r * n_classes * (k_cat - 1) * (1 if share_theta else n_groups)
    return {"loglik": float(ll), "n_params": int(n_par), "gamma": gamma,
            "pi": pi, "theta": theta, "invariance": invariance}


def fit_multigroup(labels: pd.DataFrame, groups: Sequence[Any], n_classes: int = 2, *,
                   invariance: str = "metric", positive_class: str | None = None,
                   max_iter: int = 400, tol: float = 1e-8, n_init: int = 3,
                   seed: int = 42) -> dict[str, Any]:
    """跨中心潜类别：判断各中心的判读标准是否可比。

    **这是多中心能不能合的前提。** 合并两中心数据做「证候-菌群」关联，若两中心医师的
    敏感度差 0.2，合并后的分组误差就不是随机的，而是**按中心分层**的——
    任何中心间的差异都会被误读成生物学差异（其实是判读差异）。
    """
    if invariance not in _INVARIANCE:
        raise ValueError(f"invariance 只能是 {_INVARIANCE}")
    labels = labels.reset_index(drop=True)
    codes, cats, _ = _encode(labels)
    gser = pd.Series(list(groups)).reset_index(drop=True)
    if len(gser) != len(labels):
        raise ValueError("groups 长度与标签表不一致")
    levels = list(pd.unique(gser.dropna()))
    if len(levels) < 2:
        raise ValueError(f"至少需要 2 个中心，实际 {len(levels)} 个")
    gidx = gser.map({v: i for i, v in enumerate(levels)}).fillna(-1).astype(int).to_numpy()
    sizes = [int((gidx == i).sum()) for i in range(len(levels))]
    small = [(levels[i], sizes[i]) for i in range(len(levels)) if sizes[i] < 20]
    if small:
        raise ValueError("以下中心样本 <20，无法单独估计：" + "、".join(f"{a}({b})" for a, b in small))
    k_cat = len(cats)
    n = len(labels)

    best = None
    for init in range(max(1, n_init)):
        cand = _em_multigroup(codes, gidx, len(levels), n_classes, invariance,
                              max_iter=max_iter, tol=tol, seed=seed + init)
        if best is None or cand["loglik"] > best["loglik"]:
            best = cand
    assert best is not None
    bic = -2 * best["loglik"] + best["n_params"] * math.log(n)

    # 每组参数（共享时各组相同，仍按组返回便于前端并排看）
    per_group = []
    for gg, name in enumerate(levels):
        pi_g = best["pi"][0] if invariance == "scalar" else best["pi"][gg]
        order = np.argsort(-pi_g)
        pi_sorted = pi_g[order]
        raters = []
        for rr, rname in enumerate(labels.columns):
            th = best["theta"][rr] if invariance != "configural" else best["theta"][gg, rr]
            row = {"rater": str(rname)}
            if positive_class is not None:
                jpos = cats.index(str(positive_class))
                k_pos = int(np.argmax(th[:, jpos]))
                row["sensitivity"] = round(float(th[k_pos, jpos]), 4)
                others = [kk for kk in range(n_classes) if kk != k_pos]
                w = np.array([pi_sorted[list(order).index(kk)] for kk in others])
                num = sum(w[i] * (1 - th[others[i], jpos]) for i in range(len(others)))
                row["specificity"] = round(float(num / w.sum()), 4) if w.sum() > 0 else float("nan")
            row["confusion"] = {f"class{i}": [round(float(v), 4) for v in th[i]]
                                for i in range(n_classes)}
            raters.append(row)
        # 类别名：用该组各判读者的 θ 加权多数票还原（否则前端只能显示 class0/class1）
        labels_k = []
        for kk in range(n_classes):
            vote = np.zeros(k_cat)
            for rr in range(len(labels.columns)):
                th = best["theta"][rr] if invariance != "configural" else best["theta"][gg, rr]
                vote += th[kk]
            labels_k.append(cats[int(np.argmax(vote))] if vote.sum() > 0 else cats[0])
        per_group.append({"group": str(name), "n": sizes[gg],
                          "class_share": [round(float(x), 4) for x in pi_sorted],
                          "class_label": [labels_k[int(k)] for k in order],
                          "raters": raters})
    return {
        "invariance": invariance, "n_classes": n_classes,
        "groups": [str(x) for x in levels], "n": n,
        "loglik": round(best["loglik"], 3), "n_params": best["n_params"],
        "bic": round(bic, 2), "aic": round(-2 * best["loglik"] + 2 * best["n_params"], 2),
        "per_group": per_group,
        "note": "metric 成立 = 各中心判读标准可比，数据可合并；不成立时必须分开报告或做中心校正。",
    }


def compare_invariance(labels: pd.DataFrame, groups: Sequence[Any], n_classes: int = 2, *,
                       positive_class: str | None = None, seed: int = 42) -> dict[str, Any]:
    """依次拟合 configural → metric → scalar，用 ΔBIC 判断不变性到哪一级。

    判定口径（ΔBIC = 更严格模型 − configural）：

    * ΔBIC ≤ −2：更严格模型更好 → 该级不变性**成立**；
    * −2 < ΔBIC < 2：证据不足，按更宽松的那一级报告（保守）；
    * ΔBIC ≥ 2：更严格模型明显变差 → 不变性**不成立**。

    这里不用 χ² 似然比：样本大时几乎必然显著，反而误导。BIC 的惩罚项更贴近
    「这两个中心到底能不能合」这个问题。
    """
    fits: dict[str, dict] = {}
    for lvl in _INVARIANCE:
        fits[lvl] = fit_multigroup(labels, groups, n_classes, invariance=lvl,
                                   positive_class=positive_class, seed=seed)
    base = fits["configural"]["bic"]
    rows = []
    for lvl in _INVARIANCE:
        f = fits[lvl]
        rows.append({"invariance": lvl, "loglik": f["loglik"], "n_params": f["n_params"],
                     "bic": f["bic"], "delta_bic_vs_configural": round(f["bic"] - base, 2)})
    d_metric = fits["metric"]["bic"] - base
    # scalar 与 metric 是嵌套的，必须和 metric 比，不能都和 configural 比：
    # 两中心患病率差得多时，scalar 相对 configural 仍可能略微更优（惩罚项占主导），
    # 拿它当「都可比」会得出「患病率一致」的错误结论。
    d_scalar_vs_metric = fits["scalar"]["bic"] - fits["metric"]["bic"]
    if d_metric > 2:
        verdict, level = "判读标准不可比：分开报告，或引入中心随机效应/中心内标准化", "configural"
    elif d_metric <= -2 and d_scalar_vs_metric <= -2:
        verdict, level = "判读标准与患病率均可比（可合并，按 scalar 报告）", "scalar"
    elif d_metric <= -2:
        verdict, level = "判读标准可比、患病率不同（可合并，按 metric 报告）", "metric"
    else:
        verdict, level = "证据不足，按 metric 报告并说明未做严格检验", "metric"

    # 找差异最大的判读者（仅 configural 下有意义）
    spread = []
    if fits["configural"]["per_group"]:
        raters = [r["rater"] for r in fits["configural"]["per_group"][0]["raters"]]
        for idx, name in enumerate(raters):
            ses = [g["raters"][idx].get("sensitivity") for g in fits["configural"]["per_group"]]
            sps = [g["raters"][idx].get("specificity") for g in fits["configural"]["per_group"]]
            if any(v is None for v in ses):
                continue
            spread.append({"rater": name,
                           "se_spread": round(float(max(ses) - min(ses)), 4),
                           "sp_spread": round(float(max(sps) - min(sps)), 4),
                           "by_group": {g["group"]: [g["raters"][idx].get("sensitivity"),
                                                     g["raters"][idx].get("specificity")]
                                        for g in fits["configural"]["per_group"]}})
    spread.sort(key=lambda x: -max(x["se_spread"], x["sp_spread"]))
    worst = spread[0] if spread else None
    advice: list[str] = []
    if level == "configural":
        advice.append("各中心判读标准不同：先统一 SOP 与培训，再谈合并；否则中心间差异会被误读为人群差异。")
        if worst and max(worst["se_spread"], worst["sp_spread"]) > 0.15:
            advice.append(f"差异最大的是「{worst['rater']}」（Se 跨中心相差 {worst['se_spread']:.2f}，"
                          f"Sp 相差 {worst['sp_spread']:.2f}），优先复训该读者。")
    elif level == "metric":
        advice.append("各中心判读标准可比，但患病率不同：合并做关联是允许的，"
                      "但描述性结果必须按中心分层报告。")
    else:
        advice.append("判读标准与患病率均一致：可直接合并，仍建议按中心做敏感性分析。")
    return {"table": rows, "best_by_bic": min(rows, key=lambda r: r["bic"])["invariance"],
            "verdict": verdict, "report_as": level, "advice": advice,
            "rater_spread": spread[:5], "fits": fits,
            "note": "ΔBIC 以 configural 为基准；负值表示更严格的模型更好（不变性成立）。"}
