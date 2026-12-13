"""O2PLS 双组学整合分析 + 样品得分图.

两组学数据 (X: 代谢物, Y: 蛋白) 经 log10 变换与 UV 标准化后做 O2PLS 分解:
    X = T P' + T_orth P_orth' + E
    Y = U Q' + U_orth Q_orth' + F,  U = T B
共同(预测)成分得分 pq1..pqa, X 正交成分得分 po1..poax.

输出 data/O2PLS_output/:
    O2PLS.png / .pdf / .svg / .tiff  (300dpi, RGB, LZW)
    O2PLS_样品得分.csv, O2PLS_模型摘要.csv
"""
import os

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from scipy import stats

plt.rcParams.update({
    "font.family": ["Arial", "Microsoft YaHei"],
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
    "svg.fonttype": "none",
    "axes.unicode_minus": False,
})

X_FILE = "data/dimred_cluster/O2PLS.xlsx"      # 数据一 (代谢物)
Y_FILE = "data/dimred_cluster/O2PLS1.xlsx"     # 数据二 (蛋白)
OUTDIR = "data/O2PLS_output"
STEM = "O2PLS"

A_JOINT = 1      # 共同成分数
A_XORTH = 1      # X 正交成分数
A_YORTH = 1      # Y 正交成分数

XLAB, YLAB = "pq1", "po1"
COL_A, COL_B = "#E8494A", "#2E9B57"


def load(path):
    df = pd.read_excel(path)
    ids = df.iloc[:, 0].astype(str).str.strip()
    mat = df.iloc[:, 1:].apply(pd.to_numeric, errors="coerce")
    mat.index = ids
    mat = mat.loc[:, mat.notna().any(axis=0)]
    mat = mat.loc[mat.notna().all(axis=1)]
    return mat.astype(float)


def transform(mat):
    """log10(x+1) 压缩 5 个数量级的动态范围, 再 UV 标准化 (列).

    输入为 物质 x 样本, 返回 样本 x 物质.
    """
    v = np.log10(mat.values + 1.0).T
    v = v - v.mean(axis=0)
    sd = v.std(axis=0, ddof=1)
    sd[sd < 1e-12] = 1.0
    return v / sd


def o2pls(X, Y, a=1, ax=1, ay=1, tol=1e-12, max_iter=2000):
    """O2PLS (Trygg & Wold 2003; 预测成分用 NIPALS, 正交成分用残差 PCA)."""
    n, k = X.shape
    m = Y.shape[1]
    Xr, Yr = X.copy(), Y.copy()

    T = np.zeros((n, a)); P = np.zeros((k, a)); W = np.zeros((k, a))
    Q = np.zeros((m, a)); Ux = np.zeros((n, a))

    r2x_def = np.sum(X ** 2)
    r2y_def = np.sum(Y ** 2)

    for i in range(a):
        u = Yr[:, 0].copy()
        for _ in range(max_iter):
            w = Xr.T @ u
            nw = np.linalg.norm(w)
            if nw < 1e-14:
                break
            w /= nw
            t = Xr @ w
            c = Yr.T @ t
            nc = np.linalg.norm(c)
            if nc < 1e-14:
                break
            c /= nc
            u_new = Yr @ c
            if np.linalg.norm(u_new - u) <= tol * max(np.linalg.norm(u_new), 1e-12):
                u = u_new
                break
            u = u_new
        p = Xr.T @ t / (t @ t)
        q = Yr.T @ t / (t @ t)          # 共同成分对 Y 的载荷
        Xr = Xr - np.outer(t, p)
        Yr = Yr - np.outer(t, q)
        T[:, i], P[:, i], W[:, i], Q[:, i], Ux[:, i] = t, p, w, q, u

    def orth_pca(R, ncomp):
        """残差 PCA: 返回得分与载荷 (按奇异值降序)."""
        if ncomp == 0:
            return np.zeros((n, 0)), np.zeros((R.shape[1], 0))
        U, s, Vt = np.linalg.svd(R, full_matrices=False)
        ncomp = min(ncomp, len(s))
        return U[:, :ncomp] * s[:ncomp], Vt[:ncomp].T

    To, Po = orth_pca(Xr, ax)        # X 正交成分 (与 Y 无关的变异)
    Uo, Qo = orth_pca(Yr, ay)        # Y 正交成分

    # R2 口径: joint = 仅共同成分; total = 共同 + 正交成分
    ex_joint_x = 1.0 - np.sum(Xr ** 2) / r2x_def
    ex_joint_y = 1.0 - np.sum(Yr ** 2) / r2y_def
    Ex = Xr - (To @ Po.T if ax else 0.0)
    Ey = Yr - (Uo @ Qo.T if ay else 0.0)
    model = {
        "R2X(joint)": float(ex_joint_x),
        "R2Y(joint)": float(ex_joint_y),
        "R2X(total)": float(1.0 - np.sum(Ex ** 2) / r2x_def),
        "R2Y(total)": float(1.0 - np.sum(Ey ** 2) / r2y_def),
        "a": a, "a_xorth": ax, "a_yorth": ay,
    }
    return T, P, W, Q, To, Po, Uo, Qo, model


def place_labels(fig, ax, xs, ys, labels, colors, fontsize=5.4, pad=3.5):
    """贪心避让: 为每个样本标签选一个不与已放置标签/数据点重叠的方向."""
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    x0, x1 = ax.get_xlim()
    y0, y1 = ax.get_ylim()
    to_px = ax.transData.transform

    occupied = []
    for xi, yi in zip(xs, ys):                      # 数据点自身占位
        px, py = to_px((xi, yi))
        occupied.append(matplotlib.transforms.Bbox.from_bounds(px - 4, py - 4, 8, 8))

    dirs = [(1, 1), (1, -1), (-1, 1), (-1, -1), (1, 0), (-1, 0), (0, 1), (0, -1)]
    # 外侧点先放置, 聚集点在中间互相让位
    cx, cy = np.mean(xs), np.mean(ys)
    order = np.argsort(-(np.hypot(xs - cx, (ys - cy) * (y1 - y0) / (x1 - x0))))
    for idx in order:
        best, best_score, best_txt = None, np.inf, None
        for dx, dy in dirs:
            txt = ax.annotate(labels[idx], xy=(xs[idx], ys[idx]),
                              xytext=(dx * pad, dy * pad), textcoords="offset points",
                              ha="left" if dx > 0 else "right" if dx < 0 else "center",
                              va="bottom" if dy > 0 else "top" if dy < 0 else "center",
                              fontsize=fontsize, color=colors[idx], zorder=6,
                              annotation_clip=False)
            bb = txt.get_window_extent(renderer)
            score = sum(max(0.0, min(bb.x1, o.x1) - max(bb.x0, o.x0)) *
                        max(0.0, min(bb.y1, o.y1) - max(bb.y0, o.y0)) for o in occupied)
            if score < best_score:
                if best_txt is not None:
                    best_txt.remove()
                best_score, best_txt = score, txt
                if score == 0:
                    break
            else:
                txt.remove()
        bb = best_txt.get_window_extent(renderer)
        occupied.append(matplotlib.transforms.Bbox.from_bounds(bb.x0 - 1, bb.y0 - 1,
                                                              bb.width + 2, bb.height + 2))
        best_txt.set_bbox(dict(boxstyle="square,pad=0.12", facecolor="white",
                               edgecolor="none", alpha=0.82))


def main():
    os.makedirs(OUTDIR, exist_ok=True)
    mx, my = load(X_FILE), load(Y_FILE)
    samples = [s for s in mx.columns if s in set(my.columns)]
    assert len(samples) >= 5, "样本数至少 5 个"
    mx, my = mx[samples], my[samples]

    X = transform(mx)
    Y = transform(my)
    T, P, W, Q, To, Po, Uo, Qo, model = o2pls(X, Y, A_JOINT, A_XORTH, A_YORTH)

    scores = pd.DataFrame({
        "sample": samples,
        "group": ["Group1" if s[0].upper() == "A" else "Group2" for s in samples],
        "pq1": T[:, 0],
    })
    if A_XORTH:
        scores["po1"] = To[:, 0]
    scores.to_csv(f"{OUTDIR}/{STEM}_样品得分.csv", index=False, encoding="utf-8-sig",
                  float_format="%.4f")
    summary = {k: (f"{v:.4f}" if isinstance(v, float) else str(v)) for k, v in model.items()}
    pd.DataFrame([summary]).T.rename(columns={0: "value"}).to_csv(
        f"{OUTDIR}/{STEM}_模型摘要.csv", encoding="utf-8-sig")

    # ------------------------------------------------ 作图
    fig, ax = plt.subplots(figsize=(6.0, 4.6), facecolor="white")
    fig.subplots_adjust(left=0.145, right=0.805, bottom=0.135, top=0.965)

    ax.set_axisbelow(True)
    ax.grid(True, color="#EDEDED", linewidth=0.7)
    ax.axhline(0, color="#DDDDDD", linewidth=0.8, zorder=1)
    ax.axvline(0, color="#DDDDDD", linewidth=0.8, zorder=1)

    xs = scores["pq1"].values
    ys = scores["po1"].values if "po1" in scores else np.zeros_like(xs)
    for grp, col in (("Group1", COL_A), ("Group2", COL_B)):
        m = (scores["group"] == grp).values
        ax.scatter(xs[m], ys[m], s=46, color=col, edgecolor="white",
                   linewidth=0.6, zorder=4, label=grp)
    label_colors = [COL_A if s[0].upper() == "A" else COL_B for s in samples]
    place_labels(fig, ax, xs, ys, samples, label_colors)

    ax.set_xlabel(XLAB, fontsize=9)
    ax.set_ylabel(YLAB, fontsize=9)
    ax.tick_params(axis="both", labelsize=7.5, length=3, width=0.7, colors="#333333")
    for sp in ax.spines.values():
        sp.set_linewidth(0.7)
        sp.set_color("#B5B5B5")

    ax.legend(title="分组", loc="center left", bbox_to_anchor=(1.02, 0.5),
              frameon=False, fontsize=7.0, title_fontsize=7.4,
              handletextpad=0.4, labelspacing=0.6, borderpad=0.1)

    for ext, kw in (("png", dict(dpi=300)), ("pdf", {}), ("svg", {}),
                    ("tiff", dict(dpi=300, pil_kwargs={"compression": "tiff_lzw"}))):
        fig.savefig(f"{OUTDIR}/{STEM}.{ext}", facecolor="white", **kw)
    fig.savefig(f"{OUTDIR}/{STEM}_preview.png", dpi=130, facecolor="white")
    plt.close(fig)

    from PIL import Image
    for ext in ("png", "tiff"):
        path = f"{OUTDIR}/{STEM}.{ext}"
        im = Image.open(path)
        if im.mode != "RGB":
            kwargs = {"dpi": (300, 300)}
            if ext == "tiff":
                kwargs["compression"] = "tiff_lzw"
            im.convert("RGB").save(path, **kwargs)

    # 组间差异 (用于图注)
    stat, p = stats.ttest_ind(xs[scores.group == "Group1"], xs[scores.group == "Group2"])
    print(f"X {mx.shape[0]} 物质 / Y {my.shape[0]} 物质 / 样本 {len(samples)}")
    print(scores.round(3).to_string(index=False))
    print(f"pq1 组间 t 检验: t={stat:.2f}, p={p:.4g}")
    print("模型:", {k: (round(v, 4) if isinstance(v, float) else v) for k, v in model.items()})
    print(f"[ok] {OUTDIR}")


if __name__ == "__main__":
    main()
