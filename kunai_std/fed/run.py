"""G5 联邦学习：数据不出域的联合训练（单机多进程模拟）。

对应通用问题 Q05
----------------
P 个中心数据不可出院 → 全局模型在**未参与训练的 Q 个中心**上掉点 ≤2（相对集中式上界），
单轮通信量 ≤ 模型参数量的 1 倍。

三种算法各解决一个具体问题
--------------------------
* ``fedavg``：加权平均，最基础的对照；
* ``feddg``：客户端只上传**特征统计量**（均值/方差），全局统一标准化 —— 抹平中心间
  分布漂移，对应 FedDG 的「共享频率空间」在表格数据上的等价做法；
* ``grace``：全局模型下发后再在本地做几步个性化，解决「全局不如本地」。

隐私口径（必须写进方法学段）
--------------------------
单机多进程只是**流程级模拟**：数据确实没离开各自目录，但没有差分隐私/同态加密，
**不能声称「已实现隐私保护」**。真分布式需要 ≥3 台机器 + TLS + 审计日志。

命令
----
    kunai-std fed run --demo --clients 3 --rounds 6
    kunai-std fed run --data centers.csv --center-col center --procs 3
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from ..core.config import RunContext
from ..core.gaputil import auroc, seed_all
from ..core.gaputil import progress
from ..core.result import Result


@dataclass
class FedConfig:
    clients: int = 3
    rounds: int = 8
    local_epochs: int = 60
    lr: float = 0.08
    algo: str = "fedavg"        # fedavg | feddg | grace
    mu: float = 0.01            # FedProx 近端项
    personal_steps: int = 15
    procs: int = 0              # 0=顺序执行；>0=进程池（真模拟「各自训练」）
    seed: int = 42
    device: str = "auto"        # 保留字段：本线是 numpy 实现，不占加速器；仅为表单统一


# ---------------------------------------------------------------------------
# 客户端：逻辑回归的 SGD（numpy，进程间只传数组）
# ---------------------------------------------------------------------------
def _sigmoid(z):
    return 1.0 / (1.0 + np.exp(-np.clip(z, -30, 30)))


def _client_fit(X, y, w, b, cfg: dict) -> tuple[np.ndarray, float]:
    """本地训练：返回 (w, b)。``prox`` 给 FedProx 的近端项。"""
    prox_w, prox_b = cfg.get("prox_w"), cfg.get("prox_b")
    mu = cfg.get("mu", 0.0)
    for _ in range(cfg["epochs"]):
        p = _sigmoid(X @ w + b)
        g = X.T @ (p - y) / max(len(y), 1)
        if prox_w is not None:
            g = g + mu * (w - prox_w)
        w = w - cfg["lr"] * g
        gb = float((p - y).mean())
        if prox_b is not None:
            gb += mu * (b - prox_b)
        b = b - cfg["lr"] * gb
    return w, b


def _client_worker(payload: dict) -> dict:
    """进程池入口（必须是模块级函数，Windows spawn 才能 pickle）。"""
    X, y = payload["X"], payload["y"]
    w, b = payload["w"], payload["b"]
    w, b = _client_fit(X, y, w, b, payload)
    return {"w": w, "b": b, "n": len(y),
            "mean": X.mean(0), "std": X.std(0) + 1e-8}


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------
def fed_run(data: str | Path | None = None, cfg: FedConfig | None = None,
            run: RunContext | None = None, demo: bool = False,
            center_col: str = "center", outcome: str = "y",
            features: list[str] | None = None) -> Result:
    cfg = cfg or FedConfig()
    seed_all(cfg.seed)
    res = Result.create(f"G5 联邦学习（{cfg.algo}）", run, algo=cfg.algo, rounds=cfg.rounds)

    from ..core import synth
    from ..core.io import style

    if demo or data is None:
        df = synth.federated_table(n_center=cfg.clients, n=120 * cfg.clients, seed=cfg.seed)
        res.add_text(f"演示数据：{len(df)} 例 × {cfg.clients} 个中心（中心间有分布漂移）")
    else:
        df = pd.read_csv(data)
    feats = features or [c for c in df.columns if c not in (center_col, outcome)]
    centers = sorted(df[center_col].unique())
    P = len(centers)
    res.add_metric("中心数", P)

    def prep(sub):
        """取特征与结局；feddg 时**按中心**各自标准化。

        原来用的是"全体数据的全局 z-score"，这在数学上抹不平中心间差异：
        一次全局仿射变换会原样保留各中心的均值/方差差别（实测标准化后三个中心的
        x1 仍是 -0.15±0.27 / +0.86±1.28 / -0.71±0.15）。真正的域泛化必须用**各中心
        自己的统计量**——而且统计量在本地算即可，不必上传原始数据。
        """
        X = sub[feats].to_numpy(float)
        if cfg.algo == "feddg" and center_col in sub.columns:
            order = sub.index
            parts = []
            for _, g in sub.groupby(center_col, sort=True):
                A = g[feats].to_numpy(float)
                sd = A.std(0) + 1e-8
                parts.append(pd.DataFrame((A - A.mean(0)) / sd, index=g.index))
            X = pd.concat(parts).loc[order].to_numpy(float)
        return X, sub[outcome].to_numpy(int)

    # 留一中心：每个中心轮流当「未参与训练的 Q」
    loo_rows = []
    grace_gains: list[float] = []

    for hold in centers:
        tr = df[df[center_col] != hold]
        te = df[df[center_col] == hold]
        # ---- 集中式（同轮数合并训练）----
        Xtr, ytr = prep(tr)
        w0 = np.zeros(Xtr.shape[1])
        wc, bc = _client_fit(Xtr, ytr, w0, 0.0, {"epochs": cfg.local_epochs * cfg.rounds,
                                                 "lr": cfg.lr})
        Xte, yte = prep(te)
        auc_central = auroc(yte, _sigmoid(Xte @ wc + bc))

        # ---- 本地单独训练（各扫门前雪）----
        locals_auc = []
        for c in tr[center_col].unique():
            sub = tr[tr[center_col] == c]
            Xc, yc = prep(sub)
            wl, bl = _client_fit(Xc, yc, np.zeros(Xtr.shape[1]), 0.0,
                                 {"epochs": cfg.local_epochs * cfg.rounds, "lr": cfg.lr})
            locals_auc.append(auroc(yte, _sigmoid(Xte @ wl + bl)))
        auc_local = float(np.mean(locals_auc))

        # ---- 联邦主循环 ----
        w, b = np.zeros(Xtr.shape[1]), 0.0
        comm_bytes = 0
        for r in range(cfg.rounds):
            payloads = []
            for c in tr[center_col].unique():
                sub = tr[tr[center_col] == c]
                Xc, yc = prep(sub)
                payload = {"X": Xc, "y": yc, "w": w.copy(), "b": b,
                           "epochs": cfg.local_epochs, "lr": cfg.lr,
                           "prox_w": w.copy(), "prox_b": b, "mu": cfg.mu}
                payloads.append(payload)
            if cfg.procs and cfg.procs > 1:
                from concurrent.futures import ProcessPoolExecutor

                with ProcessPoolExecutor(max_workers=min(cfg.procs, len(payloads))) as ex:
                    outs = list(ex.map(_client_worker, payloads))
            else:
                outs = [_client_worker(p) for p in payloads]
            tot = sum(o["n"] for o in outs)
            w = sum(o["w"] * o["n"] for o in outs) / tot
            b = float(sum(o["b"] * o["n"] for o in outs) / tot)
            comm_bytes += 2 * len(outs) * (w.nbytes + 8)
            if cfg.algo == "grace":
                # 个性化必须**各自独立**地从同一个全局快照出发。
                # 原实现是在循环里就地 w = 0.5w + 0.5wl：每个中心依次把全局模型往自己
                # 那边拽一半，结果依赖遍历顺序、最后一个中心影响最大——那不是个性化。
                snap_w, snap_b = w.copy(), b
                gains = []
                for c in sorted(tr[center_col].unique()):
                    sub = tr[tr[center_col] == c]
                    Xc, yc = prep(sub)
                    wl, bl = _client_fit(Xc, yc, snap_w.copy(), snap_b,
                                         {"epochs": cfg.personal_steps, "lr": cfg.lr})
                    # 个性化模型只留在本地（留出中心没有它），所以这里只记录"本地增益"
                    auc_g = auroc(yc, _sigmoid(Xc @ snap_w + snap_b))
                    auc_p = auroc(yc, _sigmoid(Xc @ wl + bl))
                    gains.append(float(auc_p - auc_g))
                grace_gains.append(float(np.mean(gains)))
        progress(f"中心 {hold} 完成 {cfg.rounds} 轮聚合",
                 center=str(hold), total=len(centers))
        auc_fed = auroc(yte, _sigmoid(Xte @ w + b))
        # 与集中式解的**参数**距离（相对 L2）：AUC 差只能说明"效果差不多"，
        # 参数距离才能说明"是不是学到的同一个解"。local_epochs=1 时两者应≈0。
        dist = float(np.linalg.norm(np.append(w - wc, b - bc))
                     / max(np.linalg.norm(np.append(wc, bc)), 1e-9))
        loo_rows.append({"留出中心": str(hold), "集中式(同轮数合并训练)": round(auc_central, 4),
                         "本地单独": round(auc_local, 4), f"{cfg.algo}": round(auc_fed, 4),
                         "掉点(相对集中式)": round(auc_central - auc_fed, 4),
                         "与集中式参数距离": round(dist, 6)})

    loo = pd.DataFrame(loo_rows)
    res.add_table("留一中心对照", loo)
    mean_fed = float(loo[f"{cfg.algo}"].mean())
    mean_central = float(loo["集中式(同轮数合并训练)"].mean())
    res.add_metric("平均AUC_集中式", round(mean_central, 4))
    res.add_metric(f"平均AUC_{cfg.algo}", round(mean_fed, 4))
    res.add_metric("掉点", round(mean_central - mean_fed, 4))
    res.add_metric("与集中式参数距离", round(float(loo["与集中式参数距离"].mean()), 6))
    res.add_metric("单轮通信量(字节)", comm_bytes // max(cfg.rounds, 1))
    res.add_metric("参数量", int(w.size + 1))
    if grace_gains:
        gain = float(np.mean(grace_gains))
        res.add_metric("本地个性化增益", round(gain, 4))
        res.add_text(
            f"个性化（grace）：各中心从同一全局模型出发、本地再走 {cfg.personal_steps} 步后，"
            f"在本中心**训练数据**上的 AUC 平均提升 {gain:+.4f}。"
            "该值是训练集内评估（对全局与个性化同样乐观），看差值与方向，不要当泛化性能。"
            "个性化模型只留在本地，不参与留出中心的预测——留出中心没有可用的个性化模型。"
        )
    if cfg.algo == "feddg":
        res.add_text(
            "标准化口径（feddg）：按**各中心自身**的均值/方差标准化（统计量在本地计算，"
            "不用上传原始数据）。全局 z-score 无法抹平中心间差异——一次仿射变换会原样保留"
            "各中心的均值与方差差别，实测留一 AUC 反而从 0.757 降到 0.742。"
        )
    res.add_text("隐私口径：单机多进程只做『数据不出域』的流程验证，不能声称已实现隐私保护。")
    res.add_text(
        "口径说明：「集中式」是**同样的总步数**在合并数据上训练，不是「无限算力的上界」；"
        "本地全批量梯度按样本量加权平均后，若 local_epochs=1，FedAvg 与集中式在一轮内"
        "数学等价（推一步就是合并梯度）。因此 local_epochs=1 时的参数距离应≈0，可当作"
        "聚合逻辑的自检；距离随 local_epochs 增大而变大，就是客户端漂移（client drift）。"
    )
    if cfg.local_epochs == 1 and float(loo["与集中式参数距离"].mean()) > 1e-6:
        res.warn("local_epochs=1 时 FedAvg 应与集中式完全等价（参数距离≈0），"
                 "实测不为 0：检查聚合是否按样本量加权、偏置是否一并平均")
    dist_mean = float(loo["与集中式参数距离"].mean())
    if mean_central - mean_fed > 0.02:
        res.warn("掉点 >2：检查中心间分布漂移（feddg 的全局标准化）与轮数是否足够")
    elif dist_mean > 0.02 and abs(mean_central - mean_fed) < 0.01:
        # 实测（3 中心、每中心 60 例、漂移 2.5）：参数已偏离集中式解 6.6%，AUC 却几乎不变，
        # 甚至略高。低维逻辑回归的 AUC 对参数不敏感，掉点这一指标在这里没有分辨力。
        res.warn(
            f"参数已偏离集中式解 {dist_mean * 100:.1f}%（客户端漂移），但 AUC 几乎没变"
            f"（掉点 {mean_central - mean_fed:+.4f}）。低维/强信号任务里 AUC 对参数不敏感，"
            "不能据此宣称「联邦无损」——要判断是否学到同一个解，请看参数距离；"
            "要证明联邦在真实任务上的代价，需要更高维特征或更小的中心样本量。"
        )

    try:
        import matplotlib.pyplot as plt

        style()
        fig, ax = plt.subplots(figsize=(4.6, 2.8))
        ax.bar(loo["留出中心"].astype(str).tolist(), loo[f"{cfg.algo}"].tolist(), label=cfg.algo)
        ax.plot(loo["留出中心"].astype(str).tolist(),
                loo["集中式(同轮数合并训练)"].tolist(), "o--", label="集中式（同轮数）")
        ax.set_ylabel("AUC")
        ax.set_title("留一中心泛化")
        ax.legend(fontsize=8)
        res.add_figure(fig, "loo_auc")
    except Exception as exc:
        # 只报异常类型时，KeyError 这类"列名改了但绘图没跟着改"的问题查不出来
        res.warn(f"图未生成：{type(exc).__name__}: {str(exc)[:120]}")
    res.save()
    return res
