# -*- coding: utf-8 -*-
"""潜在剖面分析（LPA）：k = 1..K 的模型比较表。

模型设定（对齐平台参数：variance = equal，covariance = zero）：
- 高斯混合，各类**共享同一组对角方差**（每变量一个方差），类间局部独立
- 参数个数 q = 4k + 2（k*3 个均值 + 3 个共享方差 + k-1 个比例）

统计量：
- AIC  = -2LL + 2q
- BIC  = -2LL + q·ln(n)
- SABIC= -2LL + q·ln((n+2)/24)
- Entropy = 1 - ΣΣ(-r ln r) / (n·ln k)
- BLRT = 2(LL_k - LL_{k-1})，p 由参数化 bootstrap（B 次）给出

缺失值用链式方程多重插补（MICE，M 个数据集），各指标在 M 个数据集上取平均。

输出：模型比较表（CSV + 三线表图四格式）+ 各类别参数
"""

from __future__ import annotations

import sys
from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.special import logsumexp

DATA_XLSX = Path(__file__).resolve().parents[1] / "data/dimred_cluster/潜在剖面分析LPA.xlsx"
OUT_DIR = Path("D:/kunai/output/潜在剖面分析LPA")
STEM = "潜在剖面分析LPA"

KMAX = 5
N_IMPUTE = 40
N_INIT = 8
N_BOOT = 100
SEED = 2026


# ------------------------------------------------------------------ 插补
def mice(X0: np.ndarray, m: int = N_IMPUTE, iters: int = 10, seed: int = SEED):
    rng = np.random.default_rng(seed)
    miss = np.isnan(X0)
    cols = [c for c in range(X0.shape[1]) if miss[:, c].any()]
    out = []
    for _ in range(m):
        X = X0.copy()
        for c in cols:
            X[miss[:, c], c] = np.nanmean(X0[:, c])
        for _ in range(iters):
            for c in cols:
                others = [j for j in range(X.shape[1]) if j != c]
                obs = ~miss[:, c]
                A = np.column_stack([np.ones(obs.sum()), X[obs][:, others]])
                b, *_ = np.linalg.lstsq(A, X[obs, c], rcond=None)
                A2 = np.column_stack([np.ones(miss[:, c].sum()), X[miss[:, c]][:, others]])
                res = X[obs, c] - A @ b
                X[miss[:, c], c] = A2 @ b + rng.normal(0, res.std(ddof=1), miss[:, c].sum())
        out.append(X)
    return out


# ------------------------------------------------------------------ EM
def em_diag(X: np.ndarray, K: int, n_init: int = N_INIT, seed: int = 0,
            max_iter: int = 600, tol: float = 1e-9):
    """类间共享对角方差的高斯混合 EM，多起点取最优。"""
    n, p = X.shape
    rng = np.random.default_rng(seed)
    best = None
    for t in range(n_init):
        if t == 0:
            mu = np.tile(X.mean(0), (K, 1)) + rng.normal(0, 0.25, (K, p)) * X.std(0)
        else:
            # k-means++ 风格初始化
            idx = rng.choice(n, 1)
            cen = [X[idx[0]]]
            for _k in range(1, K):
                d = np.min([((X - c) ** 2).sum(1) for c in cen], axis=0)
                idx = rng.choice(n, 1, p=d / d.sum())
                cen.append(X[idx[0]])
            mu = np.array(cen)
        pi = np.full(K, 1.0 / K)
        s2 = X.var(0)
        prev = -np.inf
        tot = -np.inf
        for _ in range(max_iter):
            lp = np.empty((n, K))
            for k in range(K):
                lp[:, k] = (np.log(pi[k]) - 0.5 * np.sum(np.log(2 * np.pi * s2))
                            - 0.5 * np.sum((X - mu[k]) ** 2 / s2, axis=1))
            ll = logsumexp(lp, axis=1)
            tot = ll.sum()
            r = np.exp(lp - ll[:, None])
            if abs(tot - prev) < tol:
                break
            prev = tot
            nk = r.sum(0)
            pi = nk / n
            mu = (r.T @ X) / nk[:, None]
            s2 = np.zeros(p)
            for k in range(K):
                s2 += (r[:, k][:, None] * (X - mu[k]) ** 2).sum(0)
            s2 /= n
        if best is None or tot > best["ll"]:
            best = {"ll": tot, "mu": mu, "pi": pi, "s2": s2, "resp": r, "K": K}
    return best


def entropy(resp: np.ndarray) -> float:
    K = resp.shape[1]
    if K == 1:
        return 1.0
    r = np.clip(resp, 1e-12, 1)
    return float(1 - (-(r * np.log(r)).sum() / resp.shape[0]) / np.log(K))


# ------------------------------------------------------------------ 主流程
def fit_all(sets, kmax=KMAX):
    fits = []
    for K in range(1, kmax + 1):
        rows = []
        for i, X in enumerate(sets):
            r = em_diag(X, K, seed=SEED + 100 * K + i)
            rows.append(r)
        fits.append(rows)
    return fits


def summarise(fits, n):
    rows = []
    for K, rows_k in enumerate(fits, start=1):
        q = 4 * K + 2
        ll = np.mean([r["ll"] for r in rows_k])
        aic = np.mean([-2 * r["ll"] + 2 * q for r in rows_k])
        bic = np.mean([-2 * r["ll"] + q * np.log(n) for r in rows_k])
        sabic = np.mean([-2 * r["ll"] + q * np.log((n + 2) / 24) for r in rows_k])
        ent = np.mean([entropy(r["resp"]) for r in rows_k])
        rows.append({"Classes": K, "logLik": ll, "AIC": aic, "BIC": bic,
                     "SABIC": sabic, "Entropy": ent, "npar": q})
    return pd.DataFrame(rows)


def blrt(fits, sets, n_boot=N_BOOT, seed=SEED):
    """参数化 bootstrap 似然比检验：k 类 vs k-1 类。"""
    rng = np.random.default_rng(seed)
    out = []
    for K in range(2, len(fits) + 1):
        base = fits[K - 2][0]           # k-1 类的基准解（用于模拟）
        alt = fits[K - 1][0]
        # 观测 LR 用多重插补的平均 logLik，保证与主表自洽
        lr_obs = 2 * (np.mean([r["ll"] for r in fits[K - 1]])
                      - np.mean([r["ll"] for r in fits[K - 2]]))
        cnt = 0
        Xref = sets[0]
        for _ in range(n_boot):
            # 从 k-1 类模型模拟
            z = rng.choice(base["K"], size=len(Xref), p=base["pi"])
            Xsim = base["mu"][z] + rng.normal(0, 1, (len(Xref), Xref.shape[1])) * np.sqrt(base["s2"])
            b0 = em_diag(Xsim, K - 1, n_init=3, seed=int(rng.integers(1e6)))
            b1 = em_diag(Xsim, K, n_init=3, seed=int(rng.integers(1e6)))
            if 2 * (b1["ll"] - b0["ll"]) >= lr_obs:
                cnt += 1
        out.append({"Classes": K, "BLRT_val": lr_obs,
                    "BLRT_p": (cnt + 1) / (n_boot + 1)})
    return pd.DataFrame(out)


def draw_table(tab: pd.DataFrame, best_k: int) -> plt.Figure:
    mpl.rcParams.update({
        "font.family": "Arial", "font.size": 10,
        "pdf.fonttype": 42, "ps.fonttype": 42, "svg.fonttype": "none",
        "savefig.facecolor": "white",
    })
    cols = ["Classes", "AIC", "BIC", "SABIC", "Entropy", "BLRT_val", "BLRT_p"]
    head = ["Classes", "AIC", "BIC", "SABIC", "Entropy", "BLRT", "BLRT p"]
    fig, ax = plt.subplots(figsize=(6.6, 2.35))
    ax.axis("off")
    nrow = len(tab)
    y0, dy = 0.80, 0.135
    xs = np.linspace(0.06, 0.94, len(cols))

    ax.plot([0.03, 0.97], [y0 + 0.09] * 2, color="black", lw=1.4, clip_on=False)
    for x, h in zip(xs, head):
        ax.text(x, y0, h, ha="center", va="center", fontsize=10.5, fontweight="bold")
    ax.plot([0.03, 0.97], [y0 - 0.065] * 2, color="black", lw=0.9, clip_on=False)

    for i, (_, r) in enumerate(tab.iterrows()):
        y = y0 - 0.065 - (i + 1) * dy + dy * 0.42
        bold = (int(r["Classes"]) == best_k)
        vals = [
            str(int(r["Classes"])),
            f"{r['AIC']:.3f}", f"{r['BIC']:.3f}", f"{r['SABIC']:.3f}",
            f"{r['Entropy']:.3f}",
            "—" if pd.isna(r.get("BLRT_val")) else f"{r['BLRT_val']:.3f}",
            "—" if pd.isna(r.get("BLRT_p")) else f"{r['BLRT_p']:.4f}",
        ]
        for x, v in zip(xs, vals):
            ax.text(x, y, v, ha="center", va="center", fontsize=10,
                    fontweight="bold" if bold else "normal",
                    color="#111111")
    ybot = y0 - 0.065 - nrow * dy + dy * 0.42 - dy * 0.58
    ax.plot([0.03, 0.97], [ybot] * 2, color="black", lw=1.4, clip_on=False)
    ax.set_xlim(0, 1)
    ax.set_ylim(ybot - 0.03, 0.945)
    return fig


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    df = pd.read_excel(DATA_XLSX)
    df.columns = [str(c).strip() for c in df.columns]
    X0 = df.to_numpy(float)
    n = len(X0)

    sets = mice(X0, m=N_IMPUTE, seed=SEED)
    fits = fit_all(sets, KMAX)
    tab = summarise(fits, n)
    tab = tab.merge(blrt(fits, sets), on="Classes", how="left")

    best_k = int(tab.loc[tab["BIC"].idxmin(), "Classes"])
    tab.to_csv(OUT_DIR / f"{STEM}_模型比较.csv", index=False, encoding="utf-8-sig")

    # 最优模型的类别参数（各类均值、比例）
    best = fits[best_k - 1][0]
    cls = pd.DataFrame(best["mu"], columns=df.columns)
    cls.insert(0, "Class", range(1, best_k + 1))
    cls["proportion"] = best["pi"]
    cls.round(3).to_csv(OUT_DIR / f"{STEM}_最优模型类别均值.csv", index=False,
                        encoding="utf-8-sig")

    fig = draw_table(tab, best_k)
    for ext, kw in (("png", {"dpi": 300}), ("pdf", {}), ("svg", {}),
                    ("tiff", {"dpi": 300, "pil_kwargs": {"compression": "tiff_lzw"}})):
        fig.savefig(OUT_DIR / f"{STEM}.{ext}", facecolor="white", **kw)
    plt.close(fig)

    from PIL import Image
    for ext, kw in (("png", {}), ("tiff", {"compression": "tiff_lzw"})):
        fp = OUT_DIR / f"{STEM}.{ext}"
        im = Image.open(fp)
        if im.mode in ("RGBA", "LA", "P"):
            im = im.convert("RGBA")
            bg = Image.new("RGB", im.size, "white")
            bg.paste(im, mask=im.split()[-1])
            im = bg
        elif im.mode != "RGB":
            im = im.convert("RGB")
        im.save(fp, dpi=(300, 300), **kw)

    pd.set_option("display.width", 200)
    print(tab.round(4).to_string(index=False))
    print(f"\nBIC 最小 -> {best_k} 类")
    print(cls.round(3).to_string(index=False))
    print("saved ->", OUT_DIR)


if __name__ == "__main__":
    main()
