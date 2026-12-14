"""医案数据挖掘：全部本地计算，用自己的医案表跑。

全部指标在本机算，不依赖任何外部服务。输入是平台上的医案表（一行一案，药物列用顿号/逗号分隔），
也可从「本地病案库」按疾病/证候/药味筛出一批直接载入。

实现的模块与口径：
| 模块 | 口径 |
|---|---|
| 基本统计 | 目标出现频次与占比（药物 / 疾病 / 证候） |
| 剂量分析 | 每味药的 n、均值、中位数、最小最大、最常见剂量 |
| 关联规则 | Support = P(A∪B)、Confidence = P(A∪B)/P(A)、Lift = P(B|A)/P(B)，另给四格表 χ² 与 p、PMI |
| 社团分析 | 共现网络 + 贪心模块度划分（对应它的边介数分割，结果都是「药物群」） |
| 聚类分析 | 1−Jaccard 距离 + 层次聚类（average linkage） |
| 复杂网络 | degree / betweenness / clustering coefficient，网络图输出 SVG |

不做的：贝叶斯分类、SVM、方剂树。前两个需要「特征列 + 标签列」的监督数据，
医案表通常没有；方剂树要「类似方」的层次包含关系，实现成本高。缺就缺，列在界面上。
"""

from __future__ import annotations

import csv
import io
import math
import re
from collections import Counter
from itertools import combinations
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import networkx as nx
import numpy as np
from scipy.cluster.hierarchy import fcluster, linkage
from scipy.spatial.distance import squareform
from scipy.stats import chi2 as chi2_dist

ROOT = Path(__file__).resolve().parents[2]
FIGDIR = ROOT / "var" / "output" / "consilia"

MAX_CASES = 20000
SPLIT = re.compile(r"[、,，;；/\s]+")
DOSE = re.compile(r"^(.+?)\s*(\d+(?:\.\d+)?)\s*(g|克|mg|毫克|钱|两)?$")
PURE_NUM = re.compile(r"^\d+(?:\.\d+)?$")

DRUG_COLS = ("药物", "中药", "处方", "方药", "用药", "组成", "herb", "drug", "prescription")
DOSE_COLS = ("剂量", "用量", "dose")
DISEASE_COLS = ("疾病", "病名", "诊断", "disease")
SYNDROME_COLS = ("证候", "证型", "辨证", "syndrome")


def _find(cols: list[str], cands: tuple[str, ...]) -> str | None:
    for c in cols:
        low = str(c).strip().lower()
        if any(k.lower() in low for k in cands):
            return c
    return None


def parse_cases(text: str, drug_col: str | None = None) -> dict:
    """读医案表。一行一个医案；药物列用顿号/逗号/空格分隔。"""
    text = (text or "").strip()
    if not text:
        raise ValueError("表格内容为空")
    rows = list(csv.DictReader(io.StringIO(text)))
    if not rows:
        raise ValueError("没有数据行（第一行需为表头）")
    if len(rows) > MAX_CASES:
        rows = rows[:MAX_CASES]

    cols = list(rows[0].keys())
    dc = drug_col or _find(cols, DRUG_COLS)
    if dc is None:
        # 退一步：只有一列时直接当药物列
        dc = cols[0] if len(cols) == 1 else None
    if dc is None:
        raise ValueError("找不到药物列：列名里需含「药物 / 中药 / 处方 / 方药」之一，"
                         "或在导入时手动指定")

    dose_c = _find(cols, DOSE_COLS)
    dis_c = _find(cols, DISEASE_COLS)
    syn_c = _find(cols, SYNDROME_COLS)

    cases = []
    for r in rows:
        raw = (r.get(dc) or "").strip()
        if not raw:
            continue
        items, doses = [], {}
        # 支持「黄芪15g、当归10g」这种把剂量写在同一格里的写法
        for tok in SPLIT.split(raw):
            tok = tok.strip()
            if not tok:
                continue
            m = None if PURE_NUM.match(tok) else DOSE.match(tok)
            if m and m.group(2):
                name = m.group(1).strip()
                items.append(name)
                try:
                    doses[name] = float(m.group(2)) * (1000 if m.group(3) in ("mg", "毫克") else 1)
                except ValueError:
                    pass
            else:
                items.append(tok)
        items = [x for x in items if x]
        if not items:
            continue
        # 独立的「剂量」列只有在整行只开一味药时才说得清是谁的剂量，
        # 多味药时那一格的归属不明确，宁可不解析，也不把数字硬派给某味药。
        if dose_c and r.get(dose_c) and len(items) == 1:
            mnum = re.search(r"(\d+(?:\.\d+)?)", str(r.get(dose_c)))
            if mnum:
                doses[items[0]] = float(mnum.group(1))
        cases.append({
            "drugs": items,
            "doses": doses,
            "disease": (r.get(dis_c) or "").strip() if dis_c else "",
            "syndrome": (r.get(syn_c) or "").strip() if syn_c else "",
        })
    if not cases:
        raise ValueError("药物列里没有解析出任何药味")
    return {"cases": cases, "n": len(cases), "cols": cols,
            "drug_col": dc, "dose_col": dose_c or "", "disease_col": dis_c or "",
            "syndrome_col": syn_c or ""}


# ---------------------------------------------------------------- 基本统计

def _herb_profile(names: list[str]) -> dict[str, dict]:
    """从本地中药库补性味归经；库里没有的药返回空。"""
    try:
        from . import localdb
        con = localdb._connect()
        out = {}
        for n in names:
            r = con.execute("select * from herbs where name=?", (n,)).fetchone()
            if r:
                out[n] = {"nature": r["nature"], "flavor": r["flavor"],
                          "meridian": r["meridian"], "category": r["category"]}
        con.close()
        return out
    except Exception:  # noqa: BLE001 - 中药库没建好也不该拖垮统计
        return {}


def stats(parsed: dict, top: int = 50) -> dict:
    cases = parsed["cases"]
    n = len(cases)
    cnt = Counter()
    for c in cases:
        for d in set(c["drugs"]):
            cnt[d] += 1
    total = sum(cnt.values())
    rows = [{"name": k, "n": v, "pct": round(v * 100 / n, 2)} for k, v in cnt.most_common(top)]

    profile = _herb_profile([x["name"] for x in rows])
    nature, flavor, meridian = Counter(), Counter(), Counter()
    for name, p in profile.items():
        w = cnt.get(name, 0)
        if p["nature"]:
            nature[p["nature"]] += w
        for f in SPLIT.split(p["flavor"] or ""):
            if f:
                flavor[f] += w
        for m in re.split(r"[、,，;；\s]+", p["meridian"] or ""):
            m = re.sub(r"^归", "", m.strip())
            m = re.sub(r"经$", "", m)
            if m:
                meridian[m] += w

    diseases = Counter(c["disease"] for c in cases if c["disease"])
    syndromes = Counter(c["syndrome"] for c in cases if c["syndrome"])
    per_case = [len(set(c["drugs"])) for c in cases]
    return {
        "n_cases": n,
        "n_unique": len(cnt),
        "avg_per_case": round(float(np.mean(per_case)), 1),
        "median_per_case": float(np.median(per_case)),
        "drugs": rows,
        "diseases": [{"name": k, "n": v} for k, v in diseases.most_common(20)],
        "syndromes": [{"name": k, "n": v} for k, v in syndromes.most_common(20)],
        "nature": [{"name": k, "n": v, "pct": round(v * 100 / total, 1)}
                   for k, v in nature.most_common()],
        "flavor": [{"name": k, "n": v, "pct": round(v * 100 / total, 1)}
                   for k, v in flavor.most_common()],
        "meridian": [{"name": k, "n": v, "pct": round(v * 100 / total, 1)}
                     for k, v in meridian.most_common()],
        "covered": len(profile),
    }


def doses(parsed: dict, top: int = 30) -> dict:
    bag: dict[str, list[float]] = {}
    for c in parsed["cases"]:
        for k, v in c["doses"].items():
            bag.setdefault(k, []).append(v)
    rows = []
    for name, vals in sorted(bag.items(), key=lambda x: -len(x[1]))[:top]:
        arr = np.array(vals, dtype=float)
        common = Counter([round(x, 1) for x in vals]).most_common(3)
        rows.append({
            "name": name, "n": len(vals),
            "mean": round(float(arr.mean()), 2),
            "median": round(float(np.median(arr)), 2),
            "min": round(float(arr.min()), 2), "max": round(float(arr.max()), 2),
            "common": "、".join(f"{v:g}g×{c}" for v, c in common),
        })
    return {"rows": rows, "n_drugs": len(bag)}


# ---------------------------------------------------------------- 关联规则

def _apriori(trans: list[set], min_sup: float, max_len: int = 2) -> dict[int, dict]:
    n = len(trans)
    freq: dict[int, dict] = {}
    c1 = Counter()
    for t in trans:
        for it in t:
            c1[it] += 1
    cur = {frozenset([k]): v for k, v in c1.items() if v / n >= min_sup}
    if not cur:
        return freq
    freq[1] = cur
    k = 2
    while k <= max_len:
        items = list(freq[k - 1])
        cand = set()
        for a, b in combinations(items, 2):
            u = a | b
            if len(u) == k:
                cand.add(u)
        nxt = {}
        for c in cand:
            cnt = sum(1 for t in trans if c <= t)
            if cnt / n >= min_sup:
                nxt[c] = cnt
        if not nxt:
            break
        freq[k] = nxt
        k += 1
    return freq


def rules(parsed: dict, min_sup: float = 0.05, min_conf: float = 0.5,
          min_lift: float = 1.0, max_len: int = 2) -> dict:
    trans = [set(c["drugs"]) for c in parsed["cases"]]
    n = len(trans)
    freq = _apriori(trans, min_sup, max_len)
    out = []
    for k, items in freq.items():
        if k < 2:
            continue
        for iset, cnt in items.items():
            for head in iset:                      # A → B，单前件
                A = frozenset([head])
                B = iset - A
                if not B:
                    continue
                ca = freq[1].get(A, 0)
                cb = freq[1].get(B, 0)
                if not ca or not cb:
                    continue
                sup = cnt / n
                conf = cnt / ca
                lift = conf / (cb / n)
                if conf < min_conf or lift < min_lift:
                    continue
                # 四格表 χ² 与 p
                a = cnt
                b = ca - a
                c = cb - a
                d = n - a - b - c
                denom = (ca * (n - ca) * cb * (n - cb))
                chi2 = n * (a * d - b * c) ** 2 / denom if denom else 0.0
                p = float(chi2_dist.sf(chi2, 1))
                pmi = math.log2((a * n) / (ca * cb)) if ca and cb and a else float("-inf")
                out.append({
                    "a": "、".join(sorted(A)), "b": "、".join(sorted(B)),
                    "n": cnt, "support": round(sup * 100, 2),
                    "confidence": round(conf * 100, 2), "lift": round(lift, 2),
                    "chi2": round(chi2, 2), "p": p,
                    "pmi": None if pmi == float("-inf") else round(pmi, 3),
                })
    # BH 校正
    out.sort(key=lambda x: x["p"])
    m = len(out)
    for i, r in enumerate(out, 1):
        r["fdr"] = min(1.0, r["p"] * m / i) if m else 1.0
    for r in out:
        r["p"] = f"{r['p']:.3g}"
        r["fdr"] = f"{r['fdr']:.3g}"
    out.sort(key=lambda x: (-x["lift"], -x["support"]))
    return {"rows": out[:300], "n_rules": len(out), "n_cases": n,
            "n_items": {k: len(v) for k, v in freq.items()}}


# ---------------------------------------------------------------- 网络与社团

def _graph(parsed: dict, min_edge: int = 2) -> nx.Graph:
    g = nx.Graph()
    pair = Counter()
    for c in parsed["cases"]:
        uniq = sorted(set(c["drugs"]))
        for a, b in combinations(uniq, 2):
            pair[(a, b)] += 1
    for (a, b), w in pair.items():
        if w >= min_edge:
            g.add_edge(a, b, weight=w)
    return g


def network(parsed: dict, min_edge: int = 2, job: str = "net") -> dict:
    g = _graph(parsed, min_edge)
    if g.number_of_nodes() == 0:
        raise ValueError(f"没有共现次数 ≥ {min_edge} 的药对，把阈值调低再试")
    degree = dict(g.degree())
    between = nx.betweenness_centrality(g, weight=None, normalized=True)
    clust = nx.clustering(g)
    communities = []
    try:
        from networkx.algorithms.community import greedy_modularity_communities
        communities = [sorted(c) for c in greedy_modularity_communities(g, weight="weight")]
    except Exception:  # noqa: BLE001
        communities = [sorted(g.nodes())]

    nodes = [{
        "id": n, "degree": int(degree[n]), "weighted": int(sum(d["weight"] for _, _, d in g.edges(n, data=True))),
        "betweenness": round(float(between[n]), 4), "clustering": round(float(clust[n]), 3),
        "community": next((i for i, c in enumerate(communities) if n in c), 0),
    } for n in g.nodes()]
    nodes.sort(key=lambda x: (-x["degree"], -x["betweenness"]))
    edges = [{"source": a, "target": b, "weight": int(d["weight"])}
             for a, b, d in g.edges(data=True)]

    FIGDIR.mkdir(parents=True, exist_ok=True)
    fp = FIGDIR / f"{job}_network.svg"
    _draw(g, communities, fp)

    return {
        "n_nodes": g.number_of_nodes(), "n_edges": g.number_of_edges(),
        "density": round(nx.density(g), 4),
        "avg_clustering": round(float(nx.average_clustering(g)), 3),
        "n_communities": len(communities),
        "communities": [{"id": i, "size": len(c), "members": c[:40]}
                        for i, c in enumerate(communities)],
        "nodes": nodes[:120], "edges": edges,
        "figure": f"/api/tools/consilia/figure/{fp.name}",
    }


def _draw(g: nx.Graph, communities: list[list], fp: Path) -> None:
    pos = nx.spring_layout(g, k=0.6, iterations=80, seed=7, weight="weight")
    palette = ["#2F80ED", "#EB5757", "#27AE60", "#9B51E0", "#F2994A", "#00B8D9",
               "#BB6BD9", "#56CCF2", "#F2C94C", "#6FCF97"]
    cmap = {}
    for i, c in enumerate(communities):
        for n in c:
            cmap[n] = palette[i % len(palette)]
    sizes = [120 + 90 * g.degree(n) for n in g.nodes()]
    fig, ax = plt.subplots(figsize=(7.2, 5.6), dpi=150)
    nx.draw_networkx_edges(g, pos, ax=ax, alpha=.35, width=[
        0.6 + 0.25 * d["weight"] for _, _, d in g.edges(data=True)])
    nx.draw_networkx_nodes(g, pos, ax=ax, node_size=sizes,
                           node_color=[cmap.get(n, "#94a3b8") for n in g.nodes()],
                           edgecolors="white", linewidths=.8)
    nx.draw_networkx_labels(g, pos, ax=ax, font_size=7.5,
                            font_family="Microsoft YaHei", font_color="#1e293b")
    ax.set_axis_off()
    fig.tight_layout(pad=0.2)
    fig.savefig(fp, format="svg", facecolor="white")
    plt.close(fig)


# ---------------------------------------------------------------- 聚类

def cluster(parsed: dict, k: int = 5, min_count: int = 3) -> dict:
    trans = [set(c["drugs"]) for c in parsed["cases"]]
    cnt = Counter()
    for t in trans:
        for d in t:
            cnt[d] += 1
    keep = [d for d, v in cnt.most_common() if v >= min_count][:80]
    if len(keep) < 3:
        raise ValueError(f"频次 ≥ {min_count} 的药不足 3 味，把阈值调低再试")
    sets = {d: {i for i, t in enumerate(trans) if d in t} for d in keep}
    m = len(keep)
    dist = np.zeros((m, m))
    for i in range(m):
        for j in range(i + 1, m):
            a, b = sets[keep[i]], sets[keep[j]]
            jac = len(a & b) / len(a | b) if a | b else 1.0
            dist[i, j] = dist[j, i] = 1 - jac
    z = linkage(squareform(dist, checks=False), method="average")
    labels = fcluster(z, k, criterion="maxclust")
    groups: dict[int, list[str]] = {}
    for name, lab in zip(keep, labels):
        groups.setdefault(int(lab), []).append(name)
    rows = []
    for lab, members in sorted(groups.items(), key=lambda x: -len(x[1])):
        idx = [keep.index(m0) for m0 in members]
        rows.append({
            "id": lab, "size": len(members), "members": members,
            "avg_distance": round(float(dist[np.ix_(idx, idx)].mean()), 3) if len(idx) > 1 else 0.0,
        })
    return {"rows": rows, "k": len(rows), "n_used": m,
            "note": "距离 = 1 − Jaccard 共现相似度，层次聚类 average linkage；k 可在界面上改。"}




# ---------------------------------------------------------------- 贝叶斯（证候 → 中药）

def bayes(parsed: dict, label: str = "syndrome", top: int = 12) -> dict:
    """朴素贝叶斯：P(药 | 证候/疾病)。手动里 9.3.6 的「概率 + 次数排序」就是这个条件概率表。"""
    key = "syndrome" if label == "syndrome" else "disease"
    rows = [c for c in parsed["cases"] if c.get(key)]
    if len(rows) < 10:
        raise ValueError(f"带「{'证候' if key == 'syndrome' else '疾病'}」列且非空的医案不足 10 例，"
                         "贝叶斯没有统计意义")
    classes = Counter(c[key] for c in rows)
    classes = {k: v for k, v in classes.items() if v >= 3}
    if len(classes) < 2:
        raise ValueError("有效类别少于 2 个（每类至少 3 例），无法做条件概率对比")

    n = len(rows)
    per_class: dict[str, Counter] = {}
    for c in rows:
        if c[key] not in classes:
            continue
        per_class.setdefault(c[key], Counter()).update(set(c["drugs"]))
    overall = Counter()
    for c in rows:
        overall.update(set(c["drugs"]))

    out = []
    for cls, cnt in sorted(classes.items(), key=lambda x: -x[1]):
        bag = per_class[cls]
        items = []
        for herb, k in bag.most_common(top):
            # 一例可含多味药，每味药在一例中对应一个二元事件。
            p_cond = (k + 1) / (cnt + 2)
            p_marg = (overall[herb] + 1) / (n + 2)
            items.append({"herb": herb, "n": k,
                          "p": round(p_cond * 100, 2),
                          "lift": round(p_cond / p_marg, 2)})
        out.append({"cls": cls, "n": cnt, "prior": round(cnt * 100 / n, 1), "items": items})
    return {"rows": out, "n_cases": n, "n_classes": len(classes),
            "label": "证候" if key == "syndrome" else "疾病",
            "note": "各药按医案去重，P(药|类别) = (该类含药例数+1)/(该类例数+2)。"
                    "lift 为该条件概率除以同样平滑的总体含药率。"}


# ---------------------------------------------------------------- 多维分析（SVM）

def svm(parsed: dict, label: str = "syndrome", min_class: int = 6,
        top_features: int = 80) -> dict:
    """线性 SVM：用「用了哪些药」预测证候/疾病，输出混淆矩阵与特征权重。"""
    key = "syndrome" if label == "syndrome" else "disease"
    rows = [c for c in parsed["cases"] if c.get(key)]
    cnt = Counter(c[key] for c in rows)
    keep = {k for k, v in cnt.items() if v >= min_class}
    rows = [c for c in rows if c[key] in keep]
    if len(keep) < 2:
        raise ValueError(f"每类至少 {min_class} 例的类别不足 2 个（当前："
                         + "、".join(f"{k} {v} 例" for k, v in cnt.most_common(5)) + "）")

    from sklearn.metrics import accuracy_score, confusion_matrix
    from sklearn.model_selection import train_test_split
    from sklearn.svm import LinearSVC

    y = np.array([str(c[key]) for c in rows])
    try:
        train, test = train_test_split(np.arange(len(rows)), test_size=.3, random_state=0, stratify=y)
    except ValueError as exc:
        raise ValueError(f"样本太少，无法分层切分：{exc}") from exc

    drug_cnt = Counter()
    for i in train:
        drug_cnt.update(sorted(set(rows[i]["drugs"])))
    feats = [d for d, _ in drug_cnt.most_common(top_features)]
    if len(feats) < 5:
        raise ValueError("训练集可用药味太少（<5），无法构造特征")
    idx = {d: i for i, d in enumerate(feats)}
    X = np.zeros((len(rows), len(feats)), dtype=float)
    for i, c in enumerate(rows):
        for d in c["drugs"]:
            if d in idx:
                X[i, idx[d]] = 1.0
    Xtr, Xte, ytr, yte = X[train], X[test], y[train], y[test]
    clf = LinearSVC(C=1.0, max_iter=20000, dual="auto", random_state=0)
    clf.fit(Xtr, ytr)
    pred = clf.predict(Xte)
    acc = float(accuracy_score(yte, pred))
    labels = [str(x) for x in clf.classes_]
    cm = confusion_matrix(yte, pred, labels=labels).tolist()

    weights = []
    for ci, cls in enumerate(labels):
        if len(labels) == 2:
            w = clf.coef_[0] if ci == 1 else -clf.coef_[0]
        else:
            w = clf.coef_[ci]
        order = np.argsort(w)[::-1]
        weights.append({
            "cls": cls,
            "positive": [{"gene": feats[i], "w": round(float(w[i]), 3)} for i in order[:8] if w[i] > 0],
            "negative": [{"gene": feats[i], "w": round(float(w[i]), 3)} for i in order[::-1][:5] if w[i] < 0],
        })
    return {
        "label": "证候" if key == "syndrome" else "疾病",
        "n": len(rows), "n_train": len(Xtr), "n_test": len(Xte),
        "n_features": len(feats), "classes": labels, "accuracy": round(acc * 100, 1),
        "confusion": cm, "weights": weights,
        "note": ("特征 = 是否使用某味药（0/1，取频次前 " + str(len(feats)) + " 味）；"
                 "模型 = 线性 SVM（LinearSVC，C=1）；7:3 分层切分。"
                 "权重为正表示该药支持判为该类，为负表示相反。"),
    }


# ---------------------------------------------------------------- 方剂树

def formula_tree(parsed: dict, min_sup: float = 0.08, min_count: int = 3,
                 max_base: int = 12) -> dict:
    """方剂树：先找高频药组当「基础方」，再把各医案挂成它的加减方。"""
    cases = parsed["cases"]
    n = len(cases)
    trans = [set(c["drugs"]) for c in cases]
    freq = _apriori(trans, min_sup, max_len=5)
    bases = []
    for k in sorted(freq, reverse=True):
        for iset, cnt in freq[k].items():
            if len(iset) < 2 or cnt < min_count:
                continue
            bases.append((iset, cnt))
    bases.sort(key=lambda x: (-len(x[0]), -x[1]))
    # 只保留互不包含的极大频繁项
    chosen = []
    for iset, cnt in bases:
        if any(iset < b for b, _ in chosen):
            continue
        chosen.append((iset, cnt))
        if len(chosen) >= max_base:
            break

    tree = []
    for base, cnt in chosen:
        variants = []
        for c in cases:
            s = set(c["drugs"])
            if not base <= s:
                continue
            variants.append({"herbs": sorted(s), "added": sorted(s - base),
                             "removed": [], "disease": c["disease"], "syndrome": c["syndrome"]})
        tree.append({
            "base": sorted(base), "n_cases": cnt,
            "support": round(cnt * 100 / n, 1),
            "n_variants": len(variants),
            "variants": variants[:30],
        })
    if not tree:
        raise ValueError("没有找到出现 ≥" + str(min_count) + " 次的基础药组，把阈值调低试试")
    return {"tree": tree, "n_cases": n,
            "note": "基础方 = 出现频次最高的极大频繁药组（Apriori，支持度 ≥ "
                    + f"{round(min_sup * 100, 1)}%）；挂在它下面的每首方 = 该基础方 + 加味。"
                    "这与原平台的方剂树同构：树干是共有部分，树叶是各加减方。"}


# ---------------------------------------------------------------- 报告

def report(parsed: dict, top: int = 20) -> dict:
    """把各模块结果拼成一份 Markdown 报告，供下载或贴进论文附录。"""
    st = stats(parsed, top)
    rl = rules(parsed, 0.1, 0.5, 1.0)
    try:
        net = network(parsed, 2)
    except ValueError:
        net = None
    try:
        cl = cluster(parsed, 5, max(2, parsed["n"] // 10))
    except ValueError:
        cl = None
    lines = ["# 医案数据挖掘报告", "",
             f"- 医案数：{st['n_cases']}",
             f"- 药味数：{st['n_unique']}（平均每案 {st['avg_per_case']} 味）",
             f"- 药物列：{parsed['drug_col']}"
             + (f"；疾病列：{parsed['disease_col']}" if parsed.get("disease_col") else "")
             + (f"；证候列：{parsed['syndrome_col']}" if parsed.get("syndrome_col") else ""),
             "", "## 1 药物频次", "", "| 药物 | 次数 | 占比 |", "|---|---|---|"]
    for x in st["drugs"][:top]:
        lines.append(f"| {x['name']} | {x['n']} | {x['pct']}% |")
    if st["nature"]:
        lines += ["", "## 2 药性 / 药味 / 归经", "",
                  "| 维度 | 取值（占比） |", "|---|---|",
                  "| 药性 | " + "、".join(f"{x['name']} {x['pct']}%" for x in st["nature"][:6]) + " |",
                  "| 药味 | " + "、".join(f"{x['name']} {x['pct']}%" for x in st["flavor"][:6]) + " |",
                  "| 归经 | " + "、".join(f"{x['name']} {x['pct']}%" for x in st["meridian"][:6]) + " |"]
    if rl["rows"]:
        lines += ["", "## 3 关联规则（前 15 条）", "",
                  "| 前项 → 后项 | 支持度 | 置信度 | 提升度 | p |", "|---|---|---|---|---|"]
        for r in rl["rows"][:15]:
            lines.append(f"| {r['a']} → {r['b']} | {r['support']}% | {r['confidence']}% "
                         f"| {r['lift']} | {r['p']} |")
    if net:
        lines += ["", "## 4 共现网络", "",
                  f"- 节点 {net['n_nodes']}，边 {net['n_edges']}，社团 {net['n_communities']}",
                  "- 核心药物：" + "、".join(f"{x['id']}({x['degree']})" for x in net["nodes"][:10])]
    if cl:
        lines += ["", "## 5 药物聚类", ""]
        for c in cl["rows"]:
            lines.append(f"- 第 {c['id']} 类（{c['size']} 味）：" + "、".join(c["members"]))
    lines += ["", "---", "由 kuani 平台本地生成（医案数据挖掘模块）。"]
    md = "\n".join(lines)
    return {"markdown": md, "filename": "医案数据挖掘报告.md",
            "n_cases": st["n_cases"], "n_rules": rl["n_rules"]}


def manifest() -> dict:
    return {
        "max_cases": MAX_CASES,
        "modules": [
            {"k": "stats", "cn": "基本统计", "d": "药物 / 疾病 / 证候频次与占比，兼性味归经分布"},
            {"k": "dose", "cn": "剂量分析", "d": "每味药的剂量分布、均值、中位数与最常见剂量"},
            {"k": "rules", "cn": "关联规则", "d": "Support / Confidence / Lift，附四格表 χ²、p、PMI"},
            {"k": "network", "cn": "社团与复杂网络", "d": "共现网络、degree / betweenness / 聚类系数、模块度划分"},
            {"k": "cluster", "cn": "聚类分析", "d": "1−Jaccard 距离 + 层次聚类，给出药物群"},
        ],
        "not_implemented": ["贝叶斯分类（需特征列 + 标签列）", "SVM 多维分析（同上）",
                            "方剂树（需类似方的层次包含关系）"],
        "columns": {"drug": list(DRUG_COLS), "dose": list(DOSE_COLS),
                    "disease": list(DISEASE_COLS), "syndrome": list(SYNDROME_COLS)},
    }
