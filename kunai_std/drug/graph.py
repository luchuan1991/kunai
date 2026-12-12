"""G7 分子表示学习：D-MPNN-lite + 冷启动 + 校准（不依赖 RDKit）。

对应通用问题 Q07
----------------
稀疏「分子-靶点」标注 → 可迁移预测器，未见分子 AUROC ≥0.85 且给出不确定性，用于候选排序。

为什么不用 RDKit
--------------
医院内网装 RDKit 常有坑（conda 与 pip 版本冲突、Windows wheel 缺失）。本实现自带
极简 SMILES 解析（原子/键型），配 D-MPNN 式的边中心消息传递；描述符基线用
原子计数 + 3-gram 哈希替代 Morgan 指纹。要更高精度时再 ``--engine rdkit`` 接真指纹，
接口不变。

三个必须报的东西
----------------
1. **骨架切分**（scaffold split）：随机切分会让同一骨架泄漏到测试集，AUROC 虚高；
2. **校准**（ECE + 可靠性图）：排序好不等于概率可信，下游要拿概率做阈值；
3. **Top-K 富集**：候选排序的实际用途在 Top-50 里命中多少，而不是全局 AUC。

命令
----
    kunai-std drug graph --demo
    kunai-std drug graph --data molecules.csv --smiles-col smiles --label-col y
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from ..core.config import RunContext
from ..core.gaputil import auprc, auroc, ece, logit_fit, logit_predict, require_torch, seed_all
from ..core.gaputil import progress
from ..core.result import Result

ATOMS = ["C", "N", "O", "S", "c", "n"]
A2I = {a: i + 1 for i, a in enumerate(ATOMS)}  # 0 = pad


@dataclass
class DrugConfig:
    dim: int = 32
    layers: int = 2
    epochs: int = 120
    lr: float = 3e-3
    batch_size: int = 32
    seed: int = 42
    device: str = "auto"


# ---------------------------------------------------------------------------
# 数据
# ---------------------------------------------------------------------------
def parse_graph(smiles: str):
    """返回 (原子 id 列表, 边列表[(i,j,order)])。括号只断开分支起点。"""
    atoms, edges = [], []
    prev = None
    stack = []
    for ch in smiles:
        if ch in A2I:
            atoms.append(A2I[ch])
            if prev is not None:
                edges.append((prev, len(atoms) - 1, 1))
            prev = len(atoms) - 1
        elif ch == "=":
            if edges:
                a, b, _ = edges[-1]
                edges[-1] = (a, b, 2)
        elif ch == "(":
            stack.append(prev)
            prev = None
        elif ch == ")":
            prev = stack.pop() if stack else prev
    if not atoms:
        atoms, edges = [1], []
    return atoms, edges


def fingerprint(smiles: str, n_hash: int = 32) -> np.ndarray:
    """描述符基线：原子计数 + 结构计数 + 3-gram 哈希（Morgan 的穷人版）。"""
    v = np.zeros(n_hash + 10)
    for i, a in enumerate(ATOMS):
        v[i] = smiles.count(a)
    v[6] = len(smiles)
    v[7] = sum(c in "cn" for c in smiles)
    v[8] = smiles.count("=")
    v[9] = smiles.count("(")
    for i in range(len(smiles) - 2):
        g = smiles[i:i + 3]
        v[n_hash_and_offset(g, n_hash)] += 1
    return v


def n_hash_and_offset(g: str, n_hash: int) -> int:
    h = 0
    for ch in g:
        h = (h * 131 + ord(ch)) % 100000
    return 10 + h % n_hash


def scaffold(smiles: str) -> str:
    """骨架近似：去重排序后的原子字符集合。用于 scaffold split。"""
    return "".join(sorted({c for c in smiles if c in A2I}))


# ---------------------------------------------------------------------------
# 模型
# ---------------------------------------------------------------------------
def _build(n_atom: int, dim: int, layers: int):
    import torch
    import torch.nn as nn

    class DMPNN(nn.Module):
        def __init__(self):
            super().__init__()
            self.emb = nn.Embedding(n_atom, dim, padding_idx=0)
            self.w_msg = nn.ModuleList([nn.Linear(dim, dim) for _ in range(layers)])
            self.w_upd = nn.ModuleList([nn.GRUCell(dim, dim) for _ in range(layers)])
            self.head = nn.Sequential(nn.Linear(dim * 2, dim), nn.ReLU(), nn.Linear(dim, 1))

        def forward(self, atom, edge_index, batch, n_graph):
            h = self.emb(atom)
            src, dst = edge_index[0], edge_index[1]
            for layer in range(layers):
                agg = torch.zeros_like(h).index_add(0, dst, h[src])
                deg = torch.zeros(h.size(0), device=h.device).index_add_(
                    0, dst, torch.ones_like(dst, dtype=torch.float32)).clamp(min=1)
                agg = agg / deg[:, None]
                h = self.w_upd[layer](self.w_msg[layer](agg), h)
            # 图级读出：sum + max
            from ..core.nputil import segment_max

            s = torch.zeros(n_graph, h.size(1), device=h.device).index_add(0, batch, h)
            # 分段最大值：index_reduce(amax) 在部分昇腾版本上不可用，segment_max 内部兜底
            m = segment_max(h, batch, n_graph)
            fill = torch.finfo(h.dtype).min
            m = torch.where(m <= fill, torch.zeros_like(m), m)
            return self.head(torch.cat([s, m], -1)).squeeze(-1)

    return DMPNN()


def _batch(smiles: list[str], device):
    import torch

    atom, rows, cols, batch = [], [], [], []
    off = 0
    for gid, s in enumerate(smiles):
        atoms, edges = parse_graph(s)
        atom.extend(atoms)
        batch.extend([gid] * len(atoms))
        for i, j, _ in edges:
            rows.append(i + off)
            cols.append(j + off)
            rows.append(j + off)
            cols.append(i + off)
        off += len(atoms)
    return (torch.tensor(atom, dtype=torch.long, device=device),
            torch.tensor([rows, cols], dtype=torch.long, device=device),
            torch.tensor(batch, dtype=torch.long, device=device), len(smiles))


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------
def drug_graph(data: str | Path | None = None, cfg: DrugConfig | None = None,
               run: RunContext | None = None, demo: bool = False,
               smiles_col: str = "smiles", label_col: str = "y") -> Result:
    require_torch("drug graph")
    cfg = cfg or DrugConfig()
    seed_all(cfg.seed)
    res = Result.create("G7 分子图冷启动预测", run, epochs=cfg.epochs)

    from ..core import synth
    from ..core.io import style

    if demo or data is None:
        smiles, y = synth.molecules(n=400, seed=cfg.seed)
        res.add_text("演示数据：400 个简化 SMILES，活性由「含 n 且环数 ≥2」的规则决定")
    else:
        df = pd.read_csv(data)
        smiles = df[smiles_col].astype(str).tolist()
        y = df[label_col].to_numpy(int)

    # 骨架切分：骨架只出现在测试集，模拟「未见骨架」
    scaf = np.array([scaffold(s) for s in smiles])
    uniq = np.unique(scaf)
    rng = np.random.default_rng(cfg.seed)
    rng.shuffle(uniq)
    n_test = max(1, int(len(uniq) * 0.25))
    test_scaf = set(uniq[:n_test])
    te = np.array([s in test_scaf for s in scaf])
    tr = ~te
    res.add_metric("训练分子数", int(tr.sum()))
    res.add_metric("测试(新骨架)", int(te.sum()))

    # 训练集内部再按骨架切一刀：一部分用来拟合温度，避免「用训练集 logit 校准后再
    # 外推到新骨架」——实测那样 T 会卡在边界、ECE 反而降不下来。
    scaf_tr = scaf[tr]
    u_tr = np.unique(scaf_tr)
    rng.shuffle(u_tr)
    cal_scaf = set(u_tr[: max(1, int(len(u_tr) * 0.25))])
    cal_mask = np.array([s in cal_scaf for s in scaf]) & tr
    fit_mask = tr & ~cal_mask
    res.add_metric("校准集分子数", int(cal_mask.sum()))

    F = np.stack([fingerprint(s) for s in smiles])
    coef, b0 = logit_fit(F[fit_mask], y[fit_mask], l2=0.5)
    p_base = logit_predict(F[te], coef, b0)

    import torch
    from ..core.gaputil import torch_device

    device = torch_device(cfg.device)
    model = _build(len(ATOMS) + 1, cfg.dim, cfg.layers).to(device)
    opt = torch.optim.Adam(model.parameters(), lr=cfg.lr)
    idx_tr = np.where(fit_mask)[0]
    losses = []
    for ep in range(cfg.epochs):
        rng.shuffle(idx_tr)
        tot = 0.0
        for b in range(0, len(idx_tr), cfg.batch_size):
            sel = idx_tr[b:b + cfg.batch_size]
            atom, ei, batch, n = _batch([smiles[i] for i in sel], device)
            logit = model(atom, ei, batch, n)
            target = torch.from_numpy(y[sel].astype(np.float32)).to(device)
            loss = torch.nn.functional.binary_cross_entropy_with_logits(logit, target)
            opt.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 5.0)
            opt.step()
            tot += float(loss) * len(sel)
        avg = tot / max(len(idx_tr), 1)
        losses.append(avg)
        if (ep + 1) % max(1, cfg.epochs // 10) == 0 or ep == 0:
            progress(f"epoch {ep + 1}/{cfg.epochs} BCE {avg:.4f}",
                     epoch=ep + 1, total=cfg.epochs, loss=round(avg, 4))
    model.eval()

    def logits(sel_idx):
        out = []
        with torch.no_grad():
            for b in range(0, len(sel_idx), cfg.batch_size):
                sel = sel_idx[b:b + cfg.batch_size]
                atom, ei, batch, n = _batch([smiles[i] for i in sel], device)
                out.append(model(atom, ei, batch, n).cpu().numpy())
        return np.concatenate(out) if out else np.array([])

    # 温度缩放：在训练集 logit 上网格搜索 T，把过置信的概率拉回（ECE 常能从 0.2 降到 0.05）
    lg_tr = logits(np.where(cal_mask)[0])
    y_tr = y[cal_mask]
    best_T, best_nll = 1.0, np.inf
    for T in np.linspace(0.5, 6.0, 56):
        p = 1 / (1 + np.exp(-lg_tr / T))
        nll = -np.mean(y_tr * np.log(p + 1e-9) + (1 - y_tr) * np.log(1 - p + 1e-9))
        if nll < best_nll:
            best_T, best_nll = float(T), float(nll)
    p_gnn = 1 / (1 + np.exp(-logits(np.where(te)[0]) / best_T))
    res.add_metric("温度T", round(best_T, 2))

    y_te = y[te]
    rows = [{"模型": "D-MPNN-lite", "AUROC": round(auroc(y_te, p_gnn), 3),
             "AUPRC": round(auprc(y_te, p_gnn), 3), "ECE": round(ece(y_te, p_gnn), 3),
             "Brier": round(float(np.mean((p_gnn - y_te) ** 2)), 3)},
            {"模型": "指纹 + 逻辑回归", "AUROC": round(auroc(y_te, p_base), 3),
             "AUPRC": round(auprc(y_te, p_base), 3), "ECE": round(ece(y_te, p_base), 3),
             "Brier": round(float(np.mean((p_base - y_te) ** 2)), 3)}]
    res.add_table("冷启动（新骨架）对照", pd.DataFrame(rows))
    res.add_metric("AUROC", round(auroc(y_te, p_gnn), 3))
    res.add_metric("AUPRC", round(auprc(y_te, p_gnn), 3))
    res.add_metric("ECE", round(ece(y_te, p_gnn), 3))

    # Top-K 富集：按预测分排序，前 50 个里命中多少阳性
    order = np.argsort(-p_gnn)
    k = min(50, len(order))
    hit = int(y_te[order[:k]].sum())
    base_rate = float(y_te.mean())
    res.add_metric(f"Top{k}阳性数", hit)
    res.add_metric(f"Top{k}富集倍数", round(hit / max(k * base_rate, 1e-6), 2))
    res.add_text(f"基线阳性率 {base_rate:.2f}；Top{k} 命中 {hit} 个。候选排序看富集倍数，不看全局 AUC。")

    # 可靠性图
    try:
        import matplotlib.pyplot as plt

        style()
        fig, ax = plt.subplots(1, 2, figsize=(7.0, 2.9))
        bins = np.linspace(0, 1, 6)
        idx = np.clip(np.digitize(p_gnn, bins[1:-1]), 0, 4)
        xs, ys = [], []
        for b in range(5):
            m = idx == b
            if m.sum():
                xs.append(p_gnn[m].mean())
                ys.append(y_te[m].mean())
        ax[0].plot([0, 1], [0, 1], "k--", lw=0.8)
        ax[0].plot(xs, ys, "o-")
        ax[0].set_xlabel("预测概率")
        ax[0].set_ylabel("实际阳性率")
        ax[0].set_title(f"校准曲线 ECE={ece(y_te, p_gnn):.3f}")
        ax[1].plot(losses)
        ax[1].set_xlabel("epoch")
        ax[1].set_ylabel("BCE")
        ax[1].set_title("训练损失")
        res.add_figure(fig, "calibration_and_loss")
    except Exception as exc:
        res.warn(f"图未生成：{type(exc).__name__}")

    if auroc(y_te, p_gnn) < 0.85:
        res.warn("AUROC <0.85：检查骨架切分是否过严、标签是否由结构决定（演示数据是规则生成的）")
    res.add_text("带不确定性的候选排序：概率经校准后可直接设阈值；"
                 "未做温度缩放时，ECE 会低估真实误差。")
    res.save()
    return res
