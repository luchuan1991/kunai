"""症状网络虚拟扰动（Symptom Network Virtual Perturbation）。

把文章里的六类扰动抽成能直接算的工具，本机跑，不联网：

    ko     虚拟敲除    —— 目标节点阈值极端下调，看整网负荷变化
    kd     敲降 / 敲升 —— 按 k 倍标准差调阈值，正负双向
    dose   剂量-反应   —— 扫描 k，给出「扰动强度—总负荷」曲线
    edge   边扰动      —— 切断或按比例削弱指定连边（通讯阻断）
    combo  组合扰动    —— 多节点同时扰动，看是否超加性
    seq    序贯优化    —— 贪心排干预顺序（NIRA 思路）

两种网络模型：
    linear  线性阈值网络 x = W·x + τ，闭式解 x* = (I-W)⁻¹τ
    ising   Ising 逻辑斯蒂网络，平均场迭代 p_i = sigmoid(τ_i + Σ w_ij p_j)

两条边界必须说清楚（页面上也要写）：
1) 扰动结果是**模型内的反事实推演**，不是临床试验效应；
2) 网络本身估得准不准，取决于上游建模（bootnet / qgraph / 偏相关），
   这里只负责「网络给定之后，动它一下会怎样」。
"""
from __future__ import annotations

import re

import numpy as np

# 示例网络：维持性血液透析常见症状（12 个），权重取自常见症状网络文献里
# 「疲劳—睡眠—抑郁—疼痛」这一簇的定性结构，只用于演示流程，不是某篇论文的原表。
EXAMPLE_NODES = [
    "疲乏", "睡眠障碍", "疼痛", "抑郁", "焦虑", "皮肤瘙痒",
    "口干", "食欲下降", "便秘", "呼吸困难", "不宁腿", "注意力下降",
]

# 上三角给出正权重，其余按对称填充
_EXAMPLE_EDGES = [
    (0, 1, 0.42), (0, 3, 0.38), (0, 2, 0.31), (0, 11, 0.35), (0, 7, 0.22),
    (1, 3, 0.40), (1, 4, 0.33), (1, 11, 0.30), (1, 8, 0.18),
    (2, 3, 0.29), (2, 4, 0.20), (2, 10, 0.26),
    (3, 4, 0.45), (3, 7, 0.24), (3, 11, 0.28),
    (4, 11, 0.27), (4, 5, 0.16),
    (5, 6, 0.34), (5, 8, 0.17),
    (6, 7, 0.21), (7, 8, 0.19), (8, 9, 0.12),
    (9, 10, 0.14), (9, 4, 0.15),
]

MODES = {
    "ko": "虚拟敲除",
    "kd": "敲降 / 敲升",
    "dose": "剂量-反应",
    "edge": "边扰动（通讯阻断）",
    "combo": "组合扰动",
    "seq": "序贯优化",
}


def example() -> dict:
    """示例网络：节点名 + 方阵权重 + 说明。"""
    n = len(EXAMPLE_NODES)
    W = np.zeros((n, n), dtype=float)
    for i, j, w in _EXAMPLE_EDGES:
        W[i, j] = w
        W[j, i] = w
    # 示例网络按谱半径 0.62 归一：演示数据不该一上来就触发「权重被缩小」的提示，
    # 也让线性模型的 (I-W)⁻¹ 落在稳定区间。
    rho = float(np.max(np.abs(np.linalg.eigvals(W)))) or 1.0
    W = W * (0.62 / rho)
    return {
        "nodes": EXAMPLE_NODES,
        "weights": [[round(float(x), 4) for x in row] for row in W],
        "source": "示例：维持性血液透析 12 症状网络（流程演示用，非某篇论文原表）",
        "edges": len(_EXAMPLE_EDGES),
    }


def parse_edges(text: str) -> dict:
    """解析边表：每行 `A,B,权重` 或 `A<TAB>B<TAB>权重`，也接受 `A,B`（默认 0.3）。

    列名写 `from,to,weight` 的表头会被自动跳过。权重允许负数（抑制作用）。
    """
    rows = [ln for ln in str(text or "").replace("\r", "").split("\n") if ln.strip()]
    if not rows:
        raise ValueError("边表是空的：每行写 `症状A,症状B,权重`")
    nodes: list[str] = []
    edges: list[tuple[int, int, float]] = []
    for k, raw in enumerate(rows):
        parts = [p.strip() for p in re.split(r"[,;\t]+", raw) if p.strip()]
        if len(parts) < 2:
            raise ValueError("第 %d 行只有一列：%s" % (k + 1, raw[:40]))
        a, b = parts[0], parts[1]
        # 表头可能出现在任意一行（有人把说明写在第一行），统一按「表头词对」识别
        if (a.lower(), b.lower()) in (("from", "to"), ("source", "target"), ("node1", "node2")) \
                or a in ("节点A", "节点a", "症状A"):
            continue
        try:
            w = float(parts[2]) if len(parts) > 2 else 0.3
        except ValueError:
            raise ValueError("第 %d 行的权重不是数字：%s" % (k + 1, parts[2]))
        if a not in nodes:
            nodes.append(a)
        if b not in nodes:
            nodes.append(b)
        edges.append((nodes.index(a), nodes.index(b), w))
    if len(nodes) < 3:
        raise ValueError("至少需要 3 个不同节点，现在只有 %d 个" % len(nodes))
    if len(nodes) > 120:
        raise ValueError("节点太多（%d 个），症状网络一般不超过 60 个" % len(nodes))
    n = len(nodes)
    W = np.zeros((n, n), dtype=float)
    for i, j, w in edges:
        W[i, j] = w
        if i != j:
            W[j, i] = w          # 症状网络按无向处理，边表只写一条即可
    return {"nodes": nodes, "weights": W, "edges": len(edges)}


def _stabilize(W: np.ndarray, cap: float = 0.85) -> tuple[np.ndarray, str | None]:
    """把权重压到谱半径 < cap，否则线性模型的 (I-W)⁻¹ 会把结果放大到没意义。"""
    n = W.shape[0]
    try:
        rho = float(np.max(np.abs(np.linalg.eigvals(W))))
    except np.linalg.LinAlgError:
        rho = 0.0
    if rho > cap:
        return W * (cap / max(rho, 1e-9)), ("权重整体缩小到谱半径 %.2f（原为 %.2f），"
                                            "否则网络会自激发散" % (cap, rho))
    if rho == 0:
        return W, None
    return W, None


def _default_tau(n: int, W: np.ndarray, model: str) -> np.ndarray:
    """没给基线阈值时按度生成一个温和的默认值，保证基线负荷在合理区间。"""
    deg = np.abs(W).sum(axis=1)
    if model == "ising":
        # 基线激活概率落在 0.25~0.45 之间：τ 取负，度数越高越负一点
        return -1.1 - 0.15 * deg
    scale = float(np.mean(deg)) or 1.0
    return 0.55 * (1.0 + 0.15 * deg / scale)


def _sigmoid(z: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-np.clip(z, -40, 40)))


def equilibrium(W: np.ndarray, tau: np.ndarray, model: str) -> np.ndarray:
    """求扰动后的系统平衡：线性模型闭式解，Ising 用平均场迭代。"""
    n = W.shape[0]
    if model == "ising":
        p = _sigmoid(tau)
        for _ in range(300):
            nxt = _sigmoid(tau + W @ p)
            if float(np.max(np.abs(nxt - p))) < 1e-8:
                p = nxt
                break
            p = 0.5 * p + 0.5 * nxt      # 阻尼，避免强耦合时来回振荡
        return p
    A = np.eye(n) - W
    try:
        return np.linalg.solve(A, tau)
    except np.linalg.LinAlgError:
        return np.linalg.lstsq(A, tau, rcond=None)[0]


def _burden(x: np.ndarray, model: str) -> float:
    """总负荷：线性模型取正值之和（症状水平），Ising 取期望激活数。"""
    return float(np.sum(np.clip(x, 0, None))) if model != "ising" else float(np.sum(x))


def _unit(tau: np.ndarray, idx: list[int]) -> np.ndarray:
    """一个节点「一单位」扰动有多大：该节点自主驱动 τ 的绝对值 + 1。

    这样 k=1 恰好把它的自主激活拿掉（等价虚拟敲除），k=-1 则是加倍；
    比按全网络标准差取单位好解释：每个症状的尺度不同，统一用 1 会让大症状几乎不动。
    """
    out = np.zeros(len(idx), dtype=float)
    for n, i in enumerate(idx):
        out[n] = abs(float(tau[i])) + 1.0
    return out


def _shift(tau: np.ndarray, idx: list[int], amount: float) -> np.ndarray:
    out = tau.copy()
    for i in idx:
        out[i] += amount
    return out


def _node_table(nodes, x0, x1, model, k: int = 30) -> list[dict]:
    rows = []
    order = np.argsort(-np.abs(x1 - x0))[:k]
    for i in order:
        d = float(x1[i] - x0[i])
        rows.append({
            "node": nodes[int(i)],
            "x0": round(float(x0[int(i)]), 4),
            "x1": round(float(x1[int(i)]), 4),
            "delta": round(d, 4),
            "pct": round(100.0 * d / abs(float(x0[int(i)])) if abs(float(x0[int(i)])) > 1e-9 else 0.0, 2),
        })
    return rows


def _resolve_targets(nodes: list[str], raw) -> list[int]:
    if not raw:
        raise ValueError("先选扰动目标节点")
    idx = []
    for name in raw:
        name = str(name).strip()
        if name not in nodes:
            raise ValueError("网络里没有这个节点：%s" % name)
        idx.append(nodes.index(name))
    return idx


def run(payload: dict) -> dict:
    """主入口：payload 由前端组好，返回基线 / 扰动后 / 表格 / 曲线 / 顺序。"""
    model = str(payload.get("model") or "linear").lower()
    if model not in ("linear", "ising"):
        raise ValueError("模型只支持 linear / ising")

    src = payload.get("weights")
    if src is None:
        net = example()
        nodes = net["nodes"]
        W = np.array(net["weights"], dtype=float)
    else:
        nodes = payload.get("nodes") or []
        W = np.array(src, dtype=float)
        if not nodes or len(nodes) != W.shape[0]:
            raise ValueError("节点数与权重矩阵对不上")

    n = len(nodes)
    if n < 3:
        raise ValueError("至少 3 个节点")
    W, warn = _stabilize(W)
    tau0 = payload.get("thresholds")
    tau = np.array(tau0, dtype=float) if tau0 else _default_tau(n, W, model)
    if tau.shape[0] != n:
        raise ValueError("阈值个数与节点数不一致")

    mode = str(payload.get("mode") or "ko").lower()
    if mode not in MODES:
        raise ValueError("未知扰动类型：%s" % mode)
    _k = payload.get("k", None)
    k = float(_k) if _k not in (None, "") else (-1.0 if mode in ("kd", "seq") else 1.0)
    if mode == "seq" and k > 0:
        k = -k        # 序贯的语义就是「降」，传正数也按降处理；敲降敲升的方向另由 direction 决定
    notes: list[str] = []
    if warn:
        notes.append(warn)

    x0 = equilibrium(W, tau, model)
    b0 = _burden(x0, model)
    res: dict = {"ok": True, "model": model, "mode": mode, "nodes": nodes,
                 "base": {"x": [round(float(v), 4) for v in x0], "burden": round(b0, 4)},
                 "notes": notes}

    if mode == "ko":
        idx = _resolve_targets(nodes, payload.get("targets"))
        tau1 = tau.copy()
        for i in idx:
            tau1 = _shift(tau1, [i], -_unit(tau, [i])[0])
        x1 = equilibrium(W, tau1, model)
        notes.append("敲除按「把该症状的自主激活压到 0」实现（阈值下调 |τ|+1），"
                     "连边保持不变，因此下游变化全部来自网络传导。")

    elif mode == "kd":
        idx = _resolve_targets(nodes, payload.get("targets"))
        direction = -1.0 if float(payload.get("direction") or -1) < 0 else 1.0
        tau1 = tau.copy()
        for i in idx:
            tau1 = _shift(tau1, [i], direction * k * _unit(tau, [i])[0])
        x1 = equilibrium(W, tau1, model)
        notes.append(("敲降" if direction < 0 else "敲升") +
                     "幅度 = %0.2f 个单位（1 个单位 = 该症状自主激活 |τ|+1）" % abs(k))

    elif mode == "dose":
        idx = _resolve_targets(nodes, payload.get("targets"))
        lo = float(payload.get("kmin", -3.0))
        hi = float(payload.get("kmax", 3.0))
        step = max(0.05, float(payload.get("step", 0.25)))
        curve = []
        kk = lo
        while kk <= hi + 1e-9:
            tau_k = tau.copy()
            for i in idx:
                tau_k = _shift(tau_k, [i], kk * _unit(tau, [i])[0])
            xx = equilibrium(W, tau_k, model)
            bb = _burden(xx, model)
            curve.append({"k": round(kk, 3), "burden": round(bb, 4),
                          "delta": round(bb - b0, 4),
                          "pct": round(100.0 * (bb - b0) / b0, 2) if b0 > 1e-9 else 0.0})
            kk += step
        tau_k = tau.copy()
        for i in idx:
            tau_k = _shift(tau_k, [i], k * _unit(tau, [i])[0])
        x1 = equilibrium(W, tau_k, model)
        res["curve"] = curve
        notes.append("剂量-反应：横轴为扰动强度 k（阈值标准差倍数），纵轴为总负荷。"
                     "曲线出现平台或转折点的地方，就是「再加大剂量也没用」的位置。")

    elif mode == "edge":
        pairs = payload.get("edges") or []
        if not pairs:
            raise ValueError("先在边表里勾选或填写要干预的连边")
        W1 = W.copy()
        cut = []
        for item in pairs:
            a, b = item[0], item[1]
            frac = float(item[2]) if len(item) > 2 else 1.0
            i, j = _resolve_targets(nodes, [a, b])
            old = float(W1[i, j])
            W1[i, j] = old * (1.0 - max(0.0, min(1.0, frac)))
            W1[j, i] = old * (1.0 - max(0.0, min(1.0, frac)))
            cut.append("%s—%s %.0f%%" % (a, b, 100 * frac))
        x1 = equilibrium(W1, tau, model)
        notes.append("边扰动：" + "、".join(cut) + "（按比例削弱，100% 即切断）")

    elif mode == "combo":
        groups = payload.get("groups") or []
        if not groups:
            raise ValueError("组合扰动至少要一组")
        tau1 = tau.copy()
        label = []
        for g in groups:
            idx = _resolve_targets(nodes, [g.get("node")])
            kk = float(g.get("k", -1.0))
            tau1 = _shift(tau1, idx, kk * _unit(tau, idx)[0])
            label.append("%s(%+.1fk)" % (g.get("node"), kk))
        x1 = equilibrium(W, tau1, model)
        # 单独做的效应之和 vs 一起做的效应：>1 说明协同，<1 说明重叠
        singles = []
        for g in groups:
            idx = _resolve_targets(nodes, [g.get("node")])
            xx = equilibrium(W, _shift(tau, idx, float(g.get("k", -1.0)) * _unit(tau, idx)[0]), model)
            singles.append(b0 - _burden(xx, model))
        joint = b0 - _burden(x1, model)
        ssum = sum(singles)
        res["additivity"] = {
            "joint": round(joint, 4), "sum_single": round(ssum, 4),
            "ratio": round(joint / ssum, 3) if abs(ssum) > 1e-9 else None,
            "single": [round(s, 4) for s in singles],
        }
        notes.append("组合 " + " + ".join(label) + "；比值 = 联合效应 / 各单独效应之和，"
                     ">1 表示协同（值得联合干预），<1 表示重叠（做一件就够）")

    elif mode == "seq":
        pool = payload.get("pool") or nodes
        order: list[dict] = []
        tau_cur = tau.copy()
        W_cur = W.copy()
        b_cur = b0
        remaining = _resolve_targets(nodes, pool)
        max_steps = int(payload.get("steps_max") or min(len(remaining), 6))
        for step in range(max_steps):
            best = None
            for i in remaining:
                xx = equilibrium(W_cur, _shift(tau_cur, [i], k * _unit(tau_cur, [i])[0]), model)
                bb = _burden(xx, model)
                if best is None or bb < best[1]:
                    best = (i, bb)
            if best is None:
                break
            gain = b_cur - best[1]
            if gain <= 1e-4:
                break
            tau_cur = _shift(tau_cur, [best[0]], k * _unit(tau_cur, [best[0]])[0])
            b_cur = best[1]
            order.append({"step": step + 1, "node": nodes[best[0]],
                          "burden": round(b_cur, 4), "gain": round(gain, 4),
                          "pct": round(100.0 * gain / b0, 2) if b0 > 1e-9 else 0.0})
            remaining.remove(best[0])
        x1 = equilibrium(W_cur, tau_cur, model)
        res["seq"] = order
        notes.append("序贯优化：每步在剩余候选里挑「当前网络下负荷降得最多」的那个，"
                     "施加后重算网络再挑下一个 —— 顺序本身是结果的一部分。")
    else:
        raise ValueError("未知扰动类型")

    b1 = _burden(x1, model)
    res["pert"] = {"x": [round(float(v), 4) for v in x1], "burden": round(b1, 4)}
    res["delta"] = round(b1 - b0, 4)
    res["delta_pct"] = round(100.0 * (b1 - b0) / b0, 2) if b0 > 1e-9 else 0.0
    res["table"] = _node_table(nodes, x0, x1, model)
    res["n_edges"] = int(np.count_nonzero(np.triu(np.abs(W) > 1e-9, 1)))
    res["mode_cn"] = MODES[mode]
    res["caveat"] = ("以上是网络模型内的反事实推演，不是临床试验效应；"
                     "结论的可靠性取决于上游网络估计（样本量、稳定性、是否控制混杂）。")
    return res
