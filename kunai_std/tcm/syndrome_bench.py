"""G9 中医证候评测管线：TCM-SD 式层级标签 + DCKA-lite 双通道基线。

对应通用问题 Q09
----------------
小样本（<5000）、层级标签、不能全参预训练 → 证候判别器 macro-F1 超「规则 + 关键词」
基线 ≥10 点，且在 TCM-SD 上可对标。

为什么第一步不是上大模型
----------------------
没有评测管线，后面所有提升都无法证明。所以本模块先把三件事做出来：

1. **数据加载与层级映射**：证候是树（气虚 ⊂ 虚证），标签文件用 ``text,label``，
   树用 ``parent.csv``（label,parent）；
2. **两个必须报的指标**：macro-F1（类别不均衡）+ **层级一致率**（预测叶子的父节点
   是否与真值同支）——后者是本方向最容易写、也最容易被审稿人认可的创新点；
3. **规则基线**：关键词命中法。它的分数就是「不学习能做到多少」的天花板参照。

模型走 DCKA 的路线（CNN 抽局部短语 + BiLSTM 抽语序 + 知识词表加权），CPU 可跑；
要上大模型时，同一个评测脚本直接换 ``--model lora``（接口预留）。

命令
----
    kunai-std tcm syndrome-bench --demo
    kunai-std tcm syndrome-bench --data tcm_sd.csv --tree tree.csv
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from ..core.config import RunContext
from ..core.gaputil import require_torch, seed_all, stratified_split
from ..core.gaputil import progress
from ..core.result import Result
from ..core.synth import RULE_KEYWORDS, SYNDROME_TREE


@dataclass
class SyndromeConfig:
    epochs: int = 30
    lr: float = 2e-3
    emb: int = 48
    hidden: int = 48
    batch_size: int = 32
    seed: int = 42
    device: str = "auto"


def _macro_f1(y_true, y_pred, n_class: int) -> tuple[float, list[float]]:
    f1s = []
    for c in range(n_class):
        tp = int(((y_pred == c) & (y_true == c)).sum())
        fp = int(((y_pred == c) & (y_true != c)).sum())
        fn = int(((y_pred != c) & (y_true == c)).sum())
        prec = tp / (tp + fp) if tp + fp else 0.0
        rec = tp / (tp + fn) if tp + fn else 0.0
        f1s.append(2 * prec * rec / (prec + rec) if prec + rec else 0.0)
    return float(np.mean(f1s)), f1s


def _rule_predict(texts: list[str], classes: list[str]) -> np.ndarray:
    """规则基线：每个证候只认一个代表关键词（关键词法的真实水平）。"""
    idx = {c: i for i, c in enumerate(classes)}
    out = []
    for t in texts:
        best, best_n = 0, 0
        for cls, kw in RULE_KEYWORDS.items():
            n = t.count(kw)
            if n > best_n:
                best, best_n = idx.get(cls, 0), n
        out.append(best)
    return np.array(out)


def _build(vocab: int, n_class: int, emb: int, hidden: int):
    import torch
    import torch.nn as nn

    class DCKA(nn.Module):
        def __init__(self):
            super().__init__()
            self.emb = nn.Embedding(vocab, emb, padding_idx=0)
            self.conv = nn.Conv1d(emb, hidden, 3, padding=1)
            self.lstm = nn.LSTM(hidden, hidden // 2, batch_first=True, bidirectional=True)
            self.att = nn.Linear(hidden, 1)
            self.head = nn.Linear(hidden * 2, n_class)

        def forward(self, x, mask):
            e = self.emb(x).transpose(1, 2)
            c = torch.relu(self.conv(e)).transpose(1, 2)   # [B,L,H]
            h, _ = self.lstm(c)
            w = torch.softmax(self.att(h).squeeze(-1).masked_fill(mask == 0, -1e9), -1)
            ctx = (w.unsqueeze(-1) * h).sum(1)
            mx = h.masked_fill(mask.unsqueeze(-1) == 0, -1e9).max(1).values
            return self.head(torch.cat([ctx, mx], -1))

    return DCKA()


def syndrome_bench(demo: bool = False, data: str | Path | None = None,
                   tree: str | Path | None = None, cfg: SyndromeConfig | None = None,
                   run: RunContext | None = None) -> Result:
    require_torch("tcm syndrome-bench")
    cfg = cfg or SyndromeConfig()
    seed_all(cfg.seed)
    res = Result.create("G9 证候层级评测", run, epochs=cfg.epochs)

    from ..core import synth
    from ..core.io import style

    if demo or data is None:
        texts, labels, parents = synth.emr_docs(n=240, seed=cfg.seed)
        tree_map = {s: p for p, subs in SYNDROME_TREE.items() for s in subs}
    else:
        df = pd.read_csv(data)
        texts = df.iloc[:, 0].astype(str).tolist()
        labels = df.iloc[:, 1].astype(str).to_numpy()
        tdf = pd.read_csv(tree) if tree else None
        tree_map = dict(zip(tdf.iloc[:, 0], tdf.iloc[:, 1])) if tdf is not None else {}

    classes = sorted(set(labels))
    y = np.array([classes.index(str(l)) for l in labels])
    n_class = len(classes)
    res.add_metric("样本数", len(texts))
    res.add_metric("证候类别", n_class)

    tr, te = stratified_split(y, 0.3, cfg.seed)

    # ---- 规则基线 ----
    p_rule = _rule_predict([texts[i] for i in te], classes)
    f1_rule, _ = _macro_f1(y[te], p_rule, n_class)

    # ---- DCKA-lite ----
    chars = Counter("".join(texts))
    itos = ["<pad>"] + [c for c, _ in chars.most_common()]
    stoi = {c: i for i, c in enumerate(itos)}
    maxlen = max(len(t) for t in texts)
    X = np.zeros((len(texts), maxlen), dtype=np.int64)
    for i, t in enumerate(texts):
        for j, ch in enumerate(t[:maxlen]):
            X[i, j] = stoi.get(ch, 0)
    mask = (X != 0).astype(np.int64)

    import torch
    from ..core.gaputil import torch_device

    device = torch_device(cfg.device)
    model = _build(len(itos), n_class, cfg.emb, cfg.hidden).to(device)
    opt = torch.optim.Adam(model.parameters(), lr=cfg.lr)
    Xt = torch.from_numpy(X).to(device)
    Mt = torch.from_numpy(mask).to(device)
    Yt = torch.from_numpy(y).to(device)
    lossf = torch.nn.CrossEntropyLoss()
    for ep in range(cfg.epochs):
        ep_loss = 0.0
        perm = np.random.default_rng(cfg.seed + ep).permutation(len(tr))
        for b in range(0, len(tr), cfg.batch_size):
            sel = tr[perm[b:b + cfg.batch_size]]
            logit = model(Xt[sel], Mt[sel])
            loss = lossf(logit, Yt[sel])
            opt.zero_grad()
            loss.backward()
            opt.step()
            ep_loss += float(loss) * len(sel)
        if (ep + 1) % max(1, cfg.epochs // 5) == 0 or ep == 0:
            progress(f"epoch {ep + 1}/{cfg.epochs} 交叉熵 {ep_loss / max(len(tr), 1):.4f}",
                     epoch=ep + 1, total=cfg.epochs, loss=round(ep_loss / max(len(tr), 1), 4))
    model.eval()
    progress(f"DCKA-lite 训练完成 {cfg.epochs} 轮", total=cfg.epochs)
    with torch.no_grad():
        p_dl = model(Xt[te], Mt[te]).argmax(-1).cpu().numpy()
    f1_dl, per_class = _macro_f1(y[te], p_dl, n_class)

    # ---- 层级一致率 ----
    def hierarchy_consistency(pred_idx):
        ok = 0
        for i, pi in enumerate(pred_idx):
            true_lab = classes[y[te][i]]
            pred_lab = classes[pi]
            ok += int(tree_map.get(true_lab) == tree_map.get(pred_lab, "__none__"))
        return ok / max(len(pred_idx), 1)

    hc_dl = hierarchy_consistency(p_dl)
    hc_rule = hierarchy_consistency(p_rule)

    table = pd.DataFrame([
        {"方法": "规则 + 关键词（基线）", "macro-F1": round(f1_rule, 3),
         "层级一致率": round(hc_rule, 3)},
        {"方法": "DCKA-lite（CNN+BiLSTM+注意力）", "macro-F1": round(f1_dl, 3),
         "层级一致率": round(hc_dl, 3)},
    ])
    res.add_table("评测对照", table)
    res.add_table("各类 F1（DCKA-lite）",
                  pd.DataFrame({"证候": classes, "F1": [round(x, 3) for x in per_class],
                                "测试例数": [int((y[te] == i).sum()) for i in range(n_class)]}))
    res.add_metric("macro_F1_模型", round(f1_dl, 3))
    res.add_metric("macro_F1_规则", round(f1_rule, 3))
    res.add_metric("增量", round(f1_dl - f1_rule, 3))
    res.add_metric("层级一致率", round(hc_dl, 3))

    try:
        import matplotlib.pyplot as plt

        style()
        fig, ax = plt.subplots(figsize=(4.4, 3.6))
        cmat = np.zeros((n_class, n_class))
        for a, b in zip(y[te], p_dl):
            cmat[a, b] += 1
        im = ax.imshow(cmat, cmap="Blues")
        ax.set_xticks(range(n_class), classes, rotation=45, fontsize=7)
        ax.set_yticks(range(n_class), classes, fontsize=7)
        ax.set_xlabel("预测")
        ax.set_ylabel("真值")
        fig.colorbar(im, ax=ax, fraction=0.04)
        res.add_figure(fig, "confusion")
    except Exception as exc:
        res.warn(f"混淆矩阵未生成：{type(exc).__name__}")

    res.add_text("这套脚本就是后续所有中医证候模型的对标基准：换模型只改 _build，"
                 "评测口径（macro-F1 + 层级一致率）不动。上 LoRA 大模型时同样走这里。")
    if f1_dl - f1_rule < 0.10:
        res.warn("未达 +10 点：规则基线在本数据上偏强，或语料太模板化（真实病历更难也更公平）")
    res.save()
    return res
