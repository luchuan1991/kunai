"""生态距离、排序与两组解释变量的方差分解。"""
from io import StringIO

import numpy as np
import pandas as pd
from scipy.spatial.distance import pdist, squareform
from scipy.stats import linregress

from ..microbiome_core import spieceasi_mb


def tangle(df, ax):
    from Bio import Phylo
    if len(df) != 2:
        raise ValueError("tree 列需要两行 Newick 树")
    from Bio.Phylo.NewickIO import NewickError
    try:
        trees = [Phylo.read(StringIO(text), "newick") for text in df.tree]
    except (NewickError, RecursionError) as exc:
        raise ValueError("请检查 Newick 树的括号及叶标签") from exc
    leaves = [[tip.name for tip in tree.get_terminals()] for tree in trees]
    names = leaves[0]
    if not 2 <= len(names) <= 100 or set(names) != set(leaves[1]) or any(
            None in row or len(row) != len(set(row)) for row in leaves):
        raise ValueError("两棵树应包含相同的 2–100 个唯一叶标签")
    ranks = dict(zip(names, range(len(names))))
    for node in trees[1].get_nonterminals(order="postorder"):
        node.clades.sort(key=lambda child: np.mean([ranks[t.name] for t in child.get_terminals()]))
    orders = []
    for tree, side in zip(trees, [-1, 1]):
        depths = tree.depths(unit_branch_lengths=True)
        scale = max(depths.values())
        ends = tree.get_terminals()
        pos = {tip: i for i, tip in enumerate(ends)}
        orders.append({t.name: pos[t] for t in ends})
        for node in tree.get_nonterminals(order="postorder"):
            children = [pos[c] for c in node.clades]
            pos[node] = np.mean(children)
            x = side*(2-depths[node]/scale)
            ax.plot([x, x], [min(children), max(children)], color="#395573")
            for child in node.clades:
                end = side if child.is_terminal() else side*(2-depths[child]/scale)
                ax.plot([x, end], [pos[child]]*2, color="#395573")
        for tip in ends:
            ax.text(side*.89, pos[tip], tip.name, ha="center", va="center", fontsize=8)
    for name in names:
        ax.plot([-.75, .75], [o[name] for o in orders], alpha=.75)
    ax.axis("off")
    return "按左树叶序调整右树分支 · 展示拓扑及配对连线", {
        "叶序": pd.DataFrame({"leaf": names, "left": np.arange(len(names))+1,
                             "right": [orders[1][name]+1 for name in names]})}


def partition(df, rel, ax):
    y = np.sqrt(rel)
    y -= y.mean(axis=0)
    def adjusted(x):
        if not x.shape[1]:
            raise ValueError("请提供 env_ 和 space_ 两组变量")
        x = x - x.mean(axis=0)
        rank = np.linalg.matrix_rank(x)
        if not rank or len(x) <= rank+1 or not np.any(y):
            raise ValueError("需有变异的群落矩阵、env_ 和 space_ 两组变量以及充分的剩余自由度")
        residual = y - x @ np.linalg.lstsq(x, y, rcond=None)[0]
        return 1 - np.sum(residual**2)/np.sum(y**2)*(len(y)-1)/(len(y)-rank-1)
    env = df.filter(regex="^env_").to_numpy(float)
    space = df.filter(regex="^space_").to_numpy(float)
    a, b, joint = adjusted(env), adjusted(space), adjusted(np.column_stack([env, space]))
    parts = pd.DataFrame({"component": ["Environment", "Space", "Shared", "Residual"],
                          "fraction": [joint-b, joint-a, a+b-joint, 1-joint]})
    ax.bar(parts.component, parts.fraction)
    ax.axhline(0, color="#425278")
    return f"Hellinger 变换 · 校正 R² = {joint:.3f} · 保留负分量", {"方差分解": parts}


def network(df, counts, ax):
    meta = df.filter(regex="^met_")
    if not meta.shape[1] or (meta.to_numpy(float)<0).any():
        raise ValueError("需提供非负的 met_ 特征列")
    mat = pd.concat([counts, meta], axis=1)
    net = spieceasi_mb(mat.to_numpy(float).T, list(mat.columns), top_n=30, subsamples=20, seed=42)
    names = [node["id"] for node in net["nodes"]]
    edges = []
    for edge in net["edges"]:
        a, b = names[edge["a"]], names[edge["b"]]
        if a.startswith("met_") == b.startswith("met_"):
            continue
        if a.startswith("met_"):
            a, b = b, a
        edges.append([a, b, edge["weight"], edge["stability"]])
    pos = {}
    for side, prefix in enumerate(["otu_", "met_"]):
        labels = [n for n in names if n.startswith(prefix)]
        for i, label in enumerate(labels):
            y = (i+.5)/len(labels)
            pos[label] = y
            ax.text(side, y, label, ha="left" if side else "right", va="center")
    for a, b, weight, stability in edges:
        ax.plot([.03, .97], [pos[a], pos[b]], color="#b73866" if weight<0 else "#178576",
                lw=1+3*abs(weight), alpha=stability, marker="o")
    ax.set(xlim=(-.2,1.2), ylim=(0,1))
    ax.axis("off")
    return f"联合 CLR · 稀疏邻域选择 · 20 次半样本抽样 · {len(edges)} 条跨组学边", {
        "跨组学关联": pd.DataFrame(edges, columns=["OTU", "feature", "weight", "stability"]),
        "节点": pd.DataFrame(net["nodes"])}


def decay(df, distance, ax):
    coord = df[["lat", "lon"]].to_numpy(float)
    if (np.abs(coord) > [90, 180]).any():
        raise ValueError("纬度应在 ±90° 以内，经度应在 ±180° 以内")
    lat, lon = np.radians(coord).T
    sphere = np.column_stack([np.cos(lat)*np.cos(lon), np.cos(lat)*np.sin(lon), np.sin(lat)])
    km = 12742*np.arcsin(np.clip(pdist(sphere)/2, 0, 1))
    sim = 1-distance
    if np.ptp(km)==0 or np.ptp(sim)==0:
        raise ValueError("地理距离和群落相似度均须有变异")
    fit = linregress(km, sim)
    matrix = squareform(sim)
    pairs = np.triu_indices(len(df), 1)
    centered = km-km.mean()
    observed = abs(centered @ sim)
    rng = np.random.default_rng(42)
    count = 0
    for _ in range(199):
        order = rng.permutation(len(df))
        count += abs(centered @ matrix[order[pairs[0]], order[pairs[1]]]) >= observed
    ax.scatter(km, sim, alpha=.3, s=12)
    grid = np.array([min(km), max(km)])
    ax.plot(grid, fit.intercept + fit.slope*grid, color="#b73866")
    ax.set(xlabel="Distance (km)", ylabel="Bray–Curtis similarity")
    return f"距离衰减 · 斜率 {fit.slope:.4g}/km · 双侧 Mantel 置换 P = {(count+1)/200:.3f}", {
        "模型": pd.DataFrame([dict(slope=fit.slope, intercept=fit.intercept, r=fit.rvalue, p=(count+1)/200)]),
        "配对": pd.DataFrame(dict(a=df["sample"].values[pairs[0]], b=df["sample"].values[pairs[1]], km=km, similarity=sim))}


def run(key, df, ax):
    if key == "mb-tangle":
        return tangle(df, ax)
    counts = df.filter(regex="^otu_").astype(float)
    if not 5 <= len(df) <= 300 or df["sample"].duplicated().any() or counts.shape[1] < 2:
        raise ValueError("需 5–300 个不同样本，至少两个 otu_ 丰度列")
    if (counts < 0).any().any() or (counts.sum(axis=1)<=0).any():
        raise ValueError("丰度须非负，且每行总丰度须大于零")
    rel = counts.to_numpy() / counts.sum(axis=1).to_numpy()[:, None]
    if key == "mb-vpa":
        return partition(df, rel, ax)
    if key == "mb-net-multi":
        return network(df, counts, ax)
    distance = pdist(rel, "braycurtis")
    if not np.any(distance):
        raise ValueError("样本的群落组成完全相同")
    if key == "mb-decay":
        return decay(df, distance, ax)
    d = squareform(distance)
    groups = pd.unique(df.group)
    tables = {}
    if key == "mb-pcoa3d":
        center = np.eye(len(d))-1/len(d)
        eigen, vectors = np.linalg.eigh(-.5 * center @ (d**2) @ center)
        if eigen[-3] <= 1e-12:
            raise ValueError("距离矩阵不足三个正特征值")
        scores = vectors[:, :-4:-1]*np.sqrt(eigen[:-4:-1])
        fraction = eigen[:-4:-1]/eigen[eigen>0].sum()
        summary = f"Bray–Curtis PCoA · 三轴占正特征值之和的 {fraction.sum():.1%}"
        tables["特征值"] = pd.DataFrame({"eigenvalue": eigen[::-1]})
        axes = ["PCo1", "PCo2", "PCo3"]
        fig = ax.figure
        ax.remove()
        ax = fig.add_subplot(projection="3d")
        ax.set_zlabel(axes[2])
    else:
        from sklearn.manifold import smacof
        if len(groups)<2 or len(groups)>=len(d):
            raise ValueError("PERMANOVA 需要两组以上，且须有组内重复")
        scores, stress = smacof(d, metric=False, n_init=4, normalized_stress=True, random_state=42)
        axes = ["NMDS1", "NMDS2"]
        total = np.sum(distance**2)/len(d)
        labels = df.group.values
        def pseudo_f(g):
            within = 0.
            for group in groups:
                idx = np.flatnonzero(g == group)
                within += np.sum(d[np.ix_(idx, idx)]**2)/(2*len(idx))
            if within == 0:
                raise ValueError("组内距离均为零，无法估计伪 F")
            return (total-within)/(len(groups)-1) / (within/(len(d)-len(groups)))
        observed = pseudo_f(labels)
        rng = np.random.default_rng(42)
        p = (1+sum(pseudo_f(rng.permutation(labels)) >= observed for _ in range(199)))/200
        summary = f"NMDS Stress-1 = {stress:.3f} · PERMANOVA F = {observed:.3f}，P = {p:.3f}"
        tables["置换检验"] = pd.DataFrame([dict(stress=stress, pseudo_F=observed, p=p, permutations=199)])
    for group in groups:
        ax.scatter(*scores[df.group==group].T, label=str(group))
    ax.set(xlabel=axes[0], ylabel=axes[1])
    ax.legend()
    coords = pd.concat([df[["sample", "group"]], pd.DataFrame(scores, columns=axes)], axis=1)
    return summary, {"排序坐标": coords, **tables}
