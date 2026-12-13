"""多维尺度 MDS（经典/度量 MDS）平台卡片复现。

数据：data/dimred_cluster/多维尺度MDS.xlsx，47 个瑞士省份 × 6 个指标。
方法：经典 MDS（Torgerson，等价于 R 的 cmdscale）：B = -0.5·J·D²·J，
取前两个特征向量的载荷 × √特征值。B 的双中心化保证坐标已中心化。
距离：默认 euclidean；同时输出 maximum（切比雪夫）版本，因为平台图的
坐标范围与切比雪夫解吻合、与欧氏解相差近一倍。
"""

from pathlib import Path

import matplotlib
matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.spatial.distance import pdist, squareform

XLSX = "data/dimred_cluster/多维尺度MDS.xlsx"
OUT = Path("figures/多维尺度MDS_平台复现")

plt.rcParams.update({"font.family": "Arial", "font.size": 8,
                     "axes.linewidth": 0.7})


def classical_mds(D, k=2):
    n = len(D)
    J = np.eye(n) - np.ones((n, n)) / n
    B = -0.5 * J @ (D ** 2) @ J
    w, V = np.linalg.eigh(B)
    idx = np.argsort(w)[::-1]
    w, V = w[idx], V[:, idx]
    coords = V[:, :k] * np.sqrt(np.clip(w[:k], 0, None))
    return coords, w


df = pd.read_excel(XLSX)
X = df.iloc[:, 1:].to_numpy(float)
names = df["name"].tolist()

CASES = [("euclidean", "多维尺度MDS_欧氏距离", (1, 1)),
         ("chebyshev", "多维尺度MDS_最大距离", (1, -1))]

for metric, fname, flip in CASES:
    D = squareform(pdist(X, metric))
    C, w = classical_mds(D)
    C = C * np.array(flip)
    share = (w[0] + w[1]) / w[w > 0].sum() * 100

    print(f"\n=== {metric} ===")
    print(f"前两维解释 {share:.1f}%   x[{C[:,0].min():.1f},{C[:,0].max():.1f}] "
          f"y[{C[:,1].min():.1f},{C[:,1].max():.1f}]")
    for i, nm in enumerate(names):
        print(f"  {nm:<14s} {C[i,0]:7.2f} {C[i,1]:7.2f}")

    fig = plt.figure(figsize=(5.5, 5.3), dpi=300, facecolor="white")
    ax = fig.add_axes([0.105, 0.095, 0.875, 0.885])

    ax.axhline(0, color="#DDDDDD", lw=0.6, zorder=1)
    ax.axvline(0, color="#DDDDDD", lw=0.6, zorder=1)
    ax.scatter(C[:, 0], C[:, 1], s=9, c="#222222", zorder=3)

    # 标签：默认放点上方，冲突时向下/左右让位
    placed = []
    CAND = [(0, 0.030), (0, -0.052), (0.05, 0.030), (-0.05, 0.030),
            (0.05, -0.052), (-0.05, -0.052), (0, 0.062), (0, -0.086)]
    for i, nm in enumerate(names):
        w0, h0 = 0.030 * len(nm), 0.032
        for dx, dy in CAND:
            x0 = C[i, 0] + dx - w0 / 2
            y0 = C[i, 1] + dy
            box = (x0, y0, x0 + w0, y0 + h0)
            if not any(not (box[2] < b[0] or box[0] > b[2] or
                            box[3] < b[1] or box[1] > b[3]) for b in placed):
                placed.append(box)
                ax.text(C[i, 0] + dx, C[i, 1] + dy, nm, fontsize=4.6,
                        color="#333333", ha="center", va="bottom", zorder=4)
                break

    pad_x = 0.10 * np.ptp(C[:, 0])
    pad_y = 0.10 * np.ptp(C[:, 1])
    ax.set_xlim(C[:, 0].min() - pad_x, C[:, 0].max() + pad_x)
    ax.set_ylim(C[:, 1].min() - pad_y, C[:, 1].max() + pad_y)
    ax.set_xlabel("Dim.1", fontsize=8.5, labelpad=4)
    ax.set_ylabel("Dim.2", fontsize=8.5, labelpad=4)
    ax.tick_params(labelsize=7, length=2.6, width=0.7, pad=3)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    for sp in ("left", "bottom"):
        ax.spines[sp].set_color("#333333")
        ax.spines[sp].set_linewidth(0.8)

    OUT.mkdir(parents=True, exist_ok=True)
    base = OUT / fname
    fig.savefig(base.with_suffix(".png"), dpi=300)
    fig.savefig(base.with_suffix(".pdf"))
    fig.savefig(base.with_suffix(".svg"))
    fig.savefig(base.with_suffix(".tif"), dpi=300, format="tiff",
                pil_kwargs={"compression": "tiff_lzw"})
    from PIL import Image
    for ext in ("png", "tif"):
        f = base.with_suffix("." + ext)
        im = Image.open(f).convert("RGBA")
        bg = Image.new("RGB", im.size, (255, 255, 255))
        bg.paste(im, mask=im.split()[3])
        bg.save(f, dpi=(300, 300))
    plt.close(fig)
    print("saved:", base.with_suffix(".png"))
