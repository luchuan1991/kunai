"""缺口线的演示数据生成器（合成数据，全部可复现，不含任何真实患者信息）。

为什么需要它
------------
G1–G13 的验收标准是「这条命令能跑通并产出指标」，不是「在这台机器上训出 SOTA」。
演示数据的作用是：让每条线在 CPU、2 分钟内完成一次端到端，**证明代码路径完整**；
拿到真实数据后只需换 ``--data``，算法与评估口径不变。

所有生成器都接受 ``seed``，同 seed 结果逐位一致；标签由**已知机制**生成，
因此「模型学到了什么」可以对照检查（这也是合成数据的唯一价值）。
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd


# ---------------------------------------------------------------------------
# 通用：图像块
# ---------------------------------------------------------------------------
def patches(n_per_class: int = 8, size: int = 48, classes: int = 2, seed: int = 0):
    """生成带类别纹理的图像块：0=偏红团块，1=偏白条纹（模拟舌质/病理两种表型）。"""
    rng = np.random.default_rng(seed)
    imgs, ys = [], []
    yy, xx = np.mgrid[0:size, 0:size] / size
    for c in range(classes):
        for _ in range(n_per_class):
            if c % 2 == 0:
                base = np.array([0.66, 0.26, 0.24])
                cx, cy = rng.uniform(0.3, 0.7, 2)
                blob = np.exp(-(((xx - cx) ** 2 + (yy - cy) ** 2) / (2 * 0.12**2)))
                img = base[None, None, :] * (0.7 + 0.6 * blob[..., None])
            else:
                base = np.array([0.80, 0.66, 0.62])
                freq = rng.uniform(6, 12)
                stripe = 0.5 + 0.5 * np.sin(2 * np.pi * freq * (xx + rng.uniform(0, 1)))
                img = base[None, None, :] * (0.75 + 0.3 * stripe[..., None])
            img = img + rng.normal(0, 0.04, img.shape)
            imgs.append(np.clip(img, 0, 1).astype(np.float32))
            ys.append(c)
    return np.stack(imgs), np.array(ys, dtype=int)


def write_patch_pool(root: str | Path, n_unlabeled: int = 96, n_labeled: int = 48,
                     size: int = 48, seed: int = 0) -> dict:
    """落盘成 SSL/线性探测可用的目录：pool/*.npy + labeled/{0,1}/*.npy + labels.csv。

    这里刻意用「难」版本（低对比纹理 + 全局光照随机 + 强噪声）：如果换成易分的
    颜色任务，随机初始化编码器也能到 AUC=1，SSL 的提升会被天花板掩盖，
    演示就失去意义。
    """
    root = Path(root)
    (root / "pool").mkdir(parents=True, exist_ok=True)
    (root / "labeled").mkdir(parents=True, exist_ok=True)
    unlab, _ = patches_hard(max(12, n_unlabeled // 2), size=size, seed=seed)
    for i, im in enumerate(unlab):
        np.save(root / "pool" / f"u{i:04d}.npy", im)
    lab, y = patches_hard(max(12, n_labeled // 2), size=size, seed=seed + 1)
    rows = []
    for c in (0, 1):
        (root / "labeled" / str(c)).mkdir(parents=True, exist_ok=True)
    for i, (im, yi) in enumerate(zip(lab, y)):
        p = root / "labeled" / str(int(yi)) / f"s{i:04d}.npy"
        np.save(p, im)
        rows.append({"path": str(p), "label": int(yi)})
    pd.DataFrame(rows).to_csv(root / "labels.csv", index=False, encoding="utf-8-sig")
    return {"root": str(root), "pool": len(unlab), "labeled": len(lab)}


def patches_hard(n_per_class: int = 24, size: int = 32, seed: int = 0,
                 amp: float = 0.08, noise: float = 0.12):
    """低对比纹理任务：0=局灶团块，1=条纹；每张图随机全局亮度，抹掉颜色捷径。"""
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:size, 0:size] / size
    imgs, ys = [], []
    for c in range(2):
        for _ in range(n_per_class):
            g = rng.uniform(0.35, 0.65)
            if c == 0:
                cx, cy = rng.uniform(0.35, 0.65, 2)
                pat = amp * np.exp(-(((xx - cx) ** 2 + (yy - cy) ** 2) / (2 * 0.18**2)))
            else:
                pat = amp * np.sin(2 * np.pi * rng.uniform(5, 8) * (xx + yy))
            img = g + pat[..., None] + rng.normal(0, noise, (size, size, 3))
            imgs.append(np.clip(img, 0, 1).astype(np.float32))
            ys.append(c)
    return np.stack(imgs), np.array(ys, dtype=int)


# ---------------------------------------------------------------------------
# G10 舌面配对
# ---------------------------------------------------------------------------
def tongue_set(n: int = 120, size: int = 64, seed: int = 0) -> dict:
    """舌象 + 面象 + 手工特征，标签 1=实性 0=虚性（机制：实性舌色深红苔厚、面部偏红）。"""
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:size, 0:size] / size
    tongue, face, feats, y, subj, dev = [], [], [], [], [], []
    for i in range(n):
        yi = int(i % 2 == 0)
        # 实性：暗红 + 苔厚（下半部偏黄）+ 裂纹；虚性：淡白 + 苔薄
        base = np.array([0.58, 0.20, 0.18]) if yi else np.array([0.80, 0.56, 0.52])
        coating = 0.30 if yi else 0.10
        coat_col = np.array([0.85, 0.72, 0.45]) if yi else np.array([0.88, 0.80, 0.76])
        lower = (yy > 0.55)[..., None].astype(float)
        img = base * (1 - coating * lower) + coat_col * (coating * lower)
        if yi:
            crack = (np.abs(np.sin(2 * np.pi * 9 * xx + rng.uniform(0, 6))) < 0.08).astype(float)
            img = img * (1 - 0.18 * crack[..., None])
        # 每张图给一个随机通道增益（模拟非标准采集的色偏）：全局色度不再可比，
        # 只剩「上下半区相对亮度/纹理」这类空间线索 —— 深度分支才有存在意义。
        img = img * rng.uniform(0.85, 1.15, 3)[None, None, :] + rng.normal(0, 0.035, img.shape)
        tongue.append(np.clip(img, 0, 1).astype(np.float32))
        # 面象：颊部红度
        red = 0.62 if yi else 0.50
        f = np.zeros((size, size, 3), dtype=np.float32)
        f[..., 0] = red + rng.normal(0, 0.02, (size, size))
        f[..., 1] = 0.52 + rng.normal(0, 0.02, (size, size))
        f[..., 2] = 0.46 + rng.normal(0, 0.02, (size, size))
        f = (f * rng.uniform(0.9, 1.1, 3)[None, None, :]).astype(np.float32)
        face.append(np.clip(f, 0, 1))
        feats.append(_tongue_handcrafted(tongue[-1], face[-1]))
        # 5% 标签噪声：真实体质判读有专家分歧，完全可分反而不可信
        y.append(int(rng.random() > 0.05 and yi == 1) if yi == 1 else int(rng.random() < 0.05))
        subj.append(f"S{i:04d}")
        dev.append(f"D{i % 3}")
    df = pd.DataFrame(feats)
    df.insert(0, "subject", subj)
    df.insert(1, "device", dev)
    df["label"] = y
    return {"tongue": np.stack(tongue), "face": np.stack(face), "features": df,
            "y": np.array(y, dtype=int), "device": np.array(dev)}


def _tongue_handcrafted(t: np.ndarray, f: np.ndarray) -> dict:
    """手工特征：与 tcm.tongue_features 同口径的简化版（全图，不分割）。"""
    tf = t.reshape(-1, 3)
    mean = tf.mean(0)
    sat = (tf.max(1) - tf.min(1)) / np.clip(tf.max(1), 1e-6, None)
    gray = t.mean(2)
    hist, _ = np.histogram(gray, bins=16, range=(0, 1), density=True)
    hist = hist[hist > 0]
    entropy = float(-(hist * np.log(hist)).sum())
    gx = np.abs(np.diff(gray, axis=1)).mean()
    return {
        "R": float(mean[0]), "G": float(mean[1]), "B": float(mean[2]),
        "L": float(0.299 * mean[0] + 0.587 * mean[1] + 0.114 * mean[2]),
        "a": float(mean[0] - mean[1]), "b": float(mean[1] - mean[2]),
        "sat": float(sat.mean()), "entropy": entropy, "edge": float(gx),
        "face_R": float(f[..., 0].mean()), "face_GB": float(f[..., 1:].mean()),
    }


# ---------------------------------------------------------------------------
# G4 异构图（证候-方剂-靶点-症状）
# ---------------------------------------------------------------------------
def kg_triples(n_formula: int = 30, n_target: int = 60, n_syndrome: int = 8,
               n_symptom: int = 12, seed: int = 0) -> pd.DataFrame:
    """社区化异构图：同一社区的方剂↔靶点连接概率高，跨社区低（冷启动才好考）。"""
    rng = np.random.default_rng(seed)
    k = 4
    comm_f = rng.integers(0, k, n_formula)
    comm_t = rng.integers(0, k, n_target)
    rows = []
    for s in range(n_syndrome):
        for f in range(n_formula):
            if rng.random() < 0.22:
                rows.append((f"证候{s}", "表现为", f"方剂{f}", comm_f[f]))
    # 保证每个方剂至少有一条「证候→方剂」边：否则它有属性没边（或反之），
    # 演示里的冷启动就退化成「属性缺失」而不是「结构冷启动」
    for f in range(n_formula):
        if not any(r[0].startswith("证候") and r[2] == f"方剂{f}" for r in rows):
            rows.append((f"证候{comm_f[f] % n_syndrome}", "表现为", f"方剂{f}", comm_f[f]))
    for f in range(n_formula):
        for t in range(n_target):
            p = 0.55 if comm_f[f] == comm_t[t] else 0.015
            if rng.random() < p:
                rows.append((f"方剂{f}", "作用于", f"靶点{t}", comm_f[f]))
        for s in range(n_symptom):
            if rng.random() < 0.18:
                rows.append((f"方剂{f}", "主治", f"症状{s}", comm_f[f]))
    for s in range(n_syndrome):
        for m in range(n_symptom):
            if rng.random() < 0.25:
                rows.append((f"证候{s}", "可见", f"症状{m}", -1))
    # 三元闭包：共享 ≥2 个邻居的「方剂-靶点」对补一条边。
    # 没有这一步，图的结构信息完全等价于属性，GNN 不可能超过「属性 + 手工特征」基线，
    # 演示就会得出「GNN 无用」的错误结论（这是合成数据设计最容易踩的坑）。
    from collections import defaultdict

    df0 = pd.DataFrame(rows, columns=["head", "relation", "tail", "community"])
    nbr = defaultdict(set)
    for h, t in zip(df0["head"], df0["tail"]):
        nbr[h].add(t)
        nbr[t].add(h)
    have = set(zip(df0["head"], df0["tail"]))
    extra = []
    for f in range(n_formula):
        nb_f = nbr[f"方剂{f}"]
        for t in range(n_target):
            name = f"靶点{t}"
            if (f"方剂{f}", name) in have or name in nb_f:
                continue
            if len(nb_f & nbr[name]) >= 2 and rng.random() < 0.5:
                extra.append((f"方剂{f}", "作用于", name, comm_f[f] if comm_f[f] == comm_t[t] else -1))
    df = pd.concat([df0, pd.DataFrame(extra, columns=df0.columns)], ignore_index=True)
    return df.drop_duplicates().reset_index(drop=True)


# ---------------------------------------------------------------------------
# G7 分子（SMILES-lite）
# ---------------------------------------------------------------------------
_ATOMS = ["C", "N", "O", "S", "c", "n"]


def molecules(n: int = 300, seed: int = 0):
    """生成简化 SMILES 与活性标签（机制：含 "n" 且环数≥2 → 活性概率高）。"""
    rng = np.random.default_rng(seed)
    smiles, y = [], []
    for _ in range(n):
        ln = rng.integers(6, 14)
        seq = [str(rng.choice(_ATOMS)) for _ in range(ln)]
        if rng.random() < 0.6:
            seq.insert(int(rng.integers(1, len(seq))), "(")
            seq.append(")")
        if rng.random() < 0.5:
            seq.insert(int(rng.integers(1, len(seq))), "=")
        s = "".join(seq)
        n_ring = s.count("c") + s.count("n")
        p = 0.9 if (("n" in s) and n_ring >= 2) else 0.12
        smiles.append(s)
        y.append(int(rng.random() < p))
    return smiles, np.array(y, dtype=int)


def smiles_to_graph(s: str):
    """极简 SMILES 图：原子为节点，顺序相邻原子连边，括号/等号只改键型。"""
    atoms, bonds = [], []
    prev = None
    for ch in s:
        if ch in _ATOMS:
            atoms.append(ch)
            if prev is not None:
                bonds.append((prev, len(atoms) - 1, 1))
            prev = len(atoms) - 1
        elif ch == "=" and prev is not None:
            if bonds:
                a, b, _ = bonds[-1]
                bonds[-1] = (a, b, 2)
        elif ch == "(":
            prev = None  # 分支起点断开（简化处理）
    if not atoms:
        atoms, bonds = ["C"], []
    return atoms, bonds


# ---------------------------------------------------------------------------
# G2 图文对
# ---------------------------------------------------------------------------
_REPORT_TEMPLATES = {
    0: ["左肺下叶见结节状高密度影", "边界清晰", "大小约八毫米", "未见胸腔积液"],
    1: ["双肺纹理清晰", "未见明确异常密度影", "心影大小正常", "未见胸腔积液"],
}


def report_pairs(n: int = 80, size: int = 48, seed: int = 0):
    """图像 + 结构化报告：类别由图像决定，报告按模板拼接（可控的「影像-文本」映射）。"""
    rng = np.random.default_rng(seed)
    imgs, reports, mods, views = [], [], [], []
    for i in range(n):
        yi = int(rng.random() < 0.5)
        im, _ = patches(1, size=size, classes=2, seed=int(rng.integers(0, 10**6)))
        imgs.append(im[yi].astype(np.float32))
        sent = list(_REPORT_TEMPLATES[yi])
        rng.shuffle(sent)
        reports.append("，".join(sent) + "。")
        mods.append("CT")
        views.append("轴位")
    return np.stack(imgs), reports, mods, views


# ---------------------------------------------------------------------------
# G9 中医证候语料（层级标签）
# ---------------------------------------------------------------------------
SYNDROME_TREE = {
    "虚证": ["气虚证", "阳虚证", "阴虚证"],
    "实证": ["气滞证", "血瘀证", "痰湿证"],
}
SYNDROME_MARKERS = {
    "气虚证": ["乏力气短", "少气懒言", "自汗"],
    "阳虚证": ["畏寒肢冷", "腰膝冷痛", "小便清长"],
    "阴虚证": ["五心烦热", "盗汗", "口干咽燥"],
    "气滞证": ["胸胁胀满", "嗳气叹息", "情志不畅"],
    "血瘀证": ["刺痛固定", "舌质紫暗", "脉涩"],
    "痰湿证": ["胸闷痰多", "体胖困重", "苔白腻"],
}
#: 规则基线只认识每个证候的**第一个**关键词（模拟"关键词法"的真实水平）
RULE_KEYWORDS = {k: v[0] for k, v in SYNDROME_MARKERS.items()}


def emr_docs(n: int = 180, seed: int = 0):
    """生成带层级证候标签的中医门诊病历片段（6 类，各含 3 组同义表述）。"""
    rng = np.random.default_rng(seed)
    classes = [s for subs in SYNDROME_TREE.values() for s in subs]
    texts, labels, parents = [], [], []
    filler = ["神疲", "纳差", "睡眠一般", "二便调", "面色少华", "脉细"]
    for i in range(n):
        cls = classes[i % len(classes)]
        marks = SYNDROME_MARKERS[cls]
        # 先取「非代表词」的两个表述，代表词只以 35% 概率出现：
        # 关键词基线只认代表词，这样规则法才会漏诊（真实病历也是这个分布）
        picked = list(rng.choice(marks[1:], size=2, replace=False))
        if rng.random() < 0.35:
            picked.append(marks[0])
        parts = picked + list(rng.choice(filler, size=2, replace=False))
        rng.shuffle(parts)
        texts.append("；".join(parts) + "。")
        labels.append(cls)
        parents.append([p for p, subs in SYNDROME_TREE.items() if cls in subs][0])
    return texts, np.array(labels), np.array(parents)


# ---------------------------------------------------------------------------
# G8 智能体决策轨迹
# ---------------------------------------------------------------------------
def agent_traces(n: int = 600, n_tools: int = 4, dim: int = 8, seed: int = 0):
    """(状态, 各工具证据, 正确决策)：只有「状态决定的那个工具」的证据可信。

    这样固定流水线（均权聚合全部工具）和单工具 Agent 都会被噪声拖累，
    而「学出来的门控」有机会显著超过它们 —— 这正是 Q08 要考的东西。
    """
    rng = np.random.default_rng(seed)
    state = rng.normal(0, 1, (n, 4))
    informative = np.argmax(state, axis=1) % n_tools
    evidence = rng.normal(0, 1, (n, n_tools, dim))
    y = (state[:, 0] + 0.5 * state[:, 1] > 0).astype(int)
    for i in range(n):
        evidence[i, informative[i], 0] = 2.5 * (y[i] - 0.5) + rng.normal(0, 0.5)
    return {"state": state, "evidence": evidence.astype(np.float32), "y": y,
            "informative": informative}


# ---------------------------------------------------------------------------
# G5 联邦表 + G6 bulk 反卷积 + G11 3D 影像
# ---------------------------------------------------------------------------
def federated_table(n_center: int = 3, n: int = 360, seed: int = 0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    center = np.arange(n) % n_center
    x1 = rng.normal(0, 1, n)
    x2 = rng.normal(0, 1, n)
    shift = center * 0.8  # 中心间分布漂移 → 留一中心才有意义
    logit = 1.2 * x1 + 0.9 * x2 + shift - 0.5
    y = (rng.random(n) < 1 / (1 + np.exp(-logit))).astype(int)
    return pd.DataFrame({"center": center, "x1": x1 + shift, "x2": x2, "y": y})


def bulk_deconv(n_bulk: int = 25, n_genes: int = 200, n_cell: int = 5, seed: int = 0):
    """bulk = 签名矩阵 × 细胞比例 + 噪声；返回 (bulk, truth, signature)。"""
    rng = np.random.default_rng(seed)
    sig = rng.gamma(2.0, 1.0, (n_genes, n_cell))
    sig[rng.random(sig.shape) < 0.55] = 0.0  # 稀疏：贴近真实标记基因结构
    frac = rng.dirichlet(np.ones(n_cell) * 1.2, size=n_bulk)
    clean = frac @ sig.T
    bulk = rng.poisson(np.clip(clean * 200, 0.01, None)) / 200.0
    return bulk, frac, sig


def volumes_3d(n: int = 16, size: int = 32, seed: int = 0):
    """3D 球体病灶：半径随标签变化（可直接验证 Dice 与下游可分性）。"""
    rng = np.random.default_rng(seed)
    zz, yy, xx = np.mgrid[0:size, 0:size, 0:size] / size
    vols, masks, y = [], [], []
    for i in range(n):
        yi = int(i % 2 == 0)
        r = 0.18 if yi else 0.10
        cx, cy, cz = rng.uniform(0.4, 0.6, 3)
        m = ((xx - cx) ** 2 + (yy - cy) ** 2 + (zz - cz) ** 2) < r**2
        v = m * (1.0 + 0.3 * yi) + rng.normal(0, 0.12, m.shape)
        vols.append(v.astype(np.float32))
        masks.append(m.astype(np.uint8))
        y.append(yi)
    return np.stack(vols)[:, None], np.stack(masks), np.array(y)
