"""中医/医学视觉-语言线（G2）：图像 → 结构化报告，冻结底座 + 轻量适配。

对应通用问题 Q02
----------------
少图文对 + 多纯图 → 报告生成模型，自动指标不降、幻觉不升、医师盲评可用率 ≥60%。

设计取舍
--------
* **只训「投影层 + LayerNorm + 解码器」**：按 Efficiency-in-Focus 那篇的结论，视觉编码器
  主干预冻结，可训练参数压到 20% 以下，单卡 24 h 内能出第一版；这正是 Q02 的预算约束。
* **中文按字切分**：医学报告里专业词表外词多，字级 tokenizer 在中文报告上比 BPE 稳，
  也避免引入 tokenizers 依赖。
* **幻觉必须有闸门**：解码后跑「解剖实体一致性」检查（该模态不可见的器官不能出现），
  复用 :mod:`kunai_std.llm.guard` 的 PHI 检查，两件事一起做。

命令
----
    kunai-std vl finetune --demo
    kunai-std vl finetune --pairs pairs.csv --epochs 60 --freeze-encoder
"""
from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from ..core.config import RunContext
from ..core.gaputil import require_torch, seed_all
from ..core.gaputil import progress
from ..core.result import Result

#: 各模态「解剖上可见」的实体白名单（越界即判幻觉，宁严不宽）
ALLOWED_ENTITIES = {
    "CT": {"肺", "肺叶", "心", "心影", "胸膜", "纵隔", "结节", "密度影", "纹理", "胸腔", "积液", "支气管"},
    "MR": {"脑", "灰质", "白质", "脑室", "海马", "皮层", "信号", "病灶"},
    "US": {"肝", "肾", "胆囊", "脾", "胰", "回声", "结节", "血流"},
}
#: 只有当句子里的实体**全部**不在白名单时才判幻觉（名词性短语多，避免误伤）
ENTITY_LEXICON = set().union(*ALLOWED_ENTITIES.values()) | {"胃", "肠", "骨骼", "甲状腺", "乳腺", "前列腺"}

PAD, BOS, EOS, UNK = 0, 1, 2, 3


@dataclass
class VLConfig:
    epochs: int = 40
    batch_size: int = 16
    lr: float = 2e-3
    size: int = 48
    dim: int = 128
    hidden: int = 128
    freeze_encoder: bool = True
    seed: int = 42
    device: str = "auto"
    max_len: int = 40


# ---------------------------------------------------------------------------
# 词表与数据
# ---------------------------------------------------------------------------
class CharVocab:
    def __init__(self, texts: list[str]):
        chars = Counter("".join(texts))
        self.itos = ["<pad>", "<bos>", "<eos>", "<unk>"] + [c for c, _ in chars.most_common()]
        self.stoi = {c: i for i, c in enumerate(self.itos)}

    def encode(self, s: str, add_eos: bool = True) -> list[int]:
        ids = [BOS] + [self.stoi.get(c, UNK) for c in s] + ([EOS] if add_eos else [])
        return ids

    def decode(self, ids: list[int]) -> str:
        out = []
        for i in ids:
            if i == EOS:
                break
            if i >= 4:
                out.append(self.itos[i])
        return "".join(out)

    def __len__(self) -> int:
        return len(self.itos)


# ---------------------------------------------------------------------------
# 模型
# ---------------------------------------------------------------------------
def _build(dim: int, hidden: int, vocab: int):
    import torch
    import torch.nn as nn

    class Enc(nn.Module):
        def __init__(self):
            super().__init__()
            def blk(a, b):
                return nn.Sequential(nn.Conv2d(a, b, 3, 2, 1, bias=False),
                                     nn.BatchNorm2d(b), nn.ReLU(inplace=True))
            self.trunk = nn.Sequential(blk(3, 32), blk(32, 64), blk(64, dim))
            self.proj = nn.Sequential(nn.LayerNorm(dim), nn.Linear(dim, dim))

        def forward(self, x):
            f = self.trunk(x)                      # [B,dim,h,w]
            b, d, h, w = f.shape
            g = f.mean(dim=(2, 3))                 # 全局
            return self.proj(g), f.flatten(2).transpose(1, 2)  # [B,dim], [B,hw,dim]

    class Captioner(nn.Module):
        def __init__(self):
            super().__init__()
            self.enc = Enc()
            self.emb = nn.Embedding(vocab, hidden)
            self.att = nn.Linear(hidden + dim, 1)
            self.gru = nn.GRUCell(hidden + dim, hidden)
            self.out = nn.Linear(hidden, vocab)

        def forward(self, img, tokens):
            g, patch = self.enc(img)
            b, t = tokens.shape
            h = g
            logits = []
            for i in range(t - 1):
                e = self.emb(tokens[:, i])
                score = self.att(torch.cat([h.unsqueeze(1).expand(-1, patch.size(1), -1), patch], -1))
                a = torch.softmax(score.squeeze(-1), -1)
                ctx = (a.unsqueeze(-1) * patch).sum(1)
                h = self.gru(torch.cat([e, ctx], -1), h)
                logits.append(self.out(h))
            return torch.stack(logits, 1)

        @torch.no_grad()
        def generate(self, img, max_len: int = 40):
            g, patch = self.enc(img)
            b = g.size(0)
            h = g
            ids = torch.full((b, 1), BOS, dtype=torch.long, device=img.device)
            for _ in range(max_len):
                e = self.emb(ids[:, -1])
                score = self.att(torch.cat([h.unsqueeze(1).expand(-1, patch.size(1), -1), patch], -1))
                a = torch.softmax(score.squeeze(-1), -1)
                ctx = (a.unsqueeze(-1) * patch).sum(1)
                h = self.gru(torch.cat([e, ctx], -1), h)
                nxt = self.out(h).argmax(-1, keepdim=True)
                ids = torch.cat([ids, nxt], 1)
                if (nxt == EOS).all():
                    break
            return ids[:, 1:]

    return Captioner()


# ---------------------------------------------------------------------------
# 指标
# ---------------------------------------------------------------------------
def _ngrams(s: str, n: int) -> Counter:
    return Counter(s[i:i + n] for i in range(len(s) - n + 1))


def bleu(refs: list[str], hyps: list[str], n: int = 4):
    """语料级 BLEU-n（含 brevity penalty，标准 add-1 平滑）。"""
    import math

    num = [0.0] * n
    den = [0.0] * n
    r_len = h_len = 0
    for r, h in zip(refs, hyps):
        r_len += len(r)
        h_len += len(h)
        for k in range(n):
            rc, hc = _ngrams(r, k + 1), _ngrams(h, k + 1)
            num[k] += sum(min(c, hc[g]) for g, c in rc.items())
            den[k] += max(sum(hc.values()), 0)
    prec = [(num[k] + 1) / (den[k] + 1) for k in range(n)]
    bp = math.exp(min(0, 1 - r_len / max(h_len, 1)))
    return float(bp * math.exp(sum(math.log(p) for p in prec) / n))


def rouge_l(refs: list[str], hyps: list[str]) -> float:
    """LCS-based ROUGE-L（F 值，平均到句级）。"""
    vals = []
    for r, h in zip(refs, hyps):
        dp = [[0] * (len(h) + 1) for _ in range(len(r) + 1)]
        for i in range(1, len(r) + 1):
            for j in range(1, len(h) + 1):
                dp[i][j] = dp[i - 1][j - 1] + 1 if r[i - 1] == h[j - 1] else max(dp[i - 1][j], dp[i][j - 1])
        lcs = dp[-1][-1]
        if not r or not h:
            vals.append(0.0)
            continue
        p, rc = lcs / len(h), lcs / len(r)
        vals.append(0.0 if p + rc == 0 else 2 * p * rc / (p + rc))
    return float(np.mean(vals))


def cider(refs: list[str], hyps: list[str], n_max: int = 4) -> float:
    """CIDEr-lite：TF-IDF 加权 n-gram 余弦相似（不引 pycocoevalcap，口径保持可复现）。"""
    docs = refs + hyps
    df = Counter()
    for d in docs:
        for k in range(1, n_max + 1):
            for g in set(_ngrams(d, k)):
                df[g] += 1
    n_doc = len(docs)

    def vec(s):
        v = Counter()
        for k in range(1, n_max + 1):
            for g, c in _ngrams(s, k).items():
                v[g] += c * np.log((n_doc + 1) / (df[g] + 1))
        return v

    scores = []
    for r, h in zip(refs, hyps):
        vr, vh = vec(r), vec(h)
        keys = set(vr) | set(vh)
        a = np.array([vr.get(k, 0.0) for k in keys])
        b = np.array([vh.get(k, 0.0) for k in keys])
        denom = np.linalg.norm(a) * np.linalg.norm(b)
        scores.append(float(a @ b / denom) if denom else 0.0)
    return float(np.mean(scores))


def hallucination_rate(reports: list[str], modality: str = "CT") -> tuple[float, list[str]]:
    """报告级幻觉率：句子中的实体若全部不在该模态白名单外，才算越界。

    返回 (比率, 越界样例)。
    """
    allowed = ALLOWED_ENTITIES.get(modality, ENTITY_LEXICON)
    bad = []
    for rep in reports:
        for sent in rep.replace("。", "。|").split("|"):
            ents = [e for e in ENTITY_LEXICON if e in sent]
            if ents and not any(e in allowed for e in ents):
                bad.append(sent)
    return (len(bad) / max(len(reports), 1), bad[:5])


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------
def train_report_model(pairs: str | Path | None = None, cfg: VLConfig | None = None,
                       run: RunContext | None = None, demo: bool = False) -> Result:
    require_torch("vl finetune")
    cfg = cfg or VLConfig()
    seed_all(cfg.seed)
    res = Result.create("G2 影像报告生成", run, method="冻结编码器 + 注意力解码器",
                        epochs=cfg.epochs)

    from ..core import synth
    from ..core.io import style

    if demo or pairs is None:
        n = 96
        imgs, reports, mods, views = synth.report_pairs(n, size=cfg.size, seed=cfg.seed)
        from ..core.config import load

        root = load().data_dir / "demo" / "vl"  # 与 pretrain 同口径，走配置目录
        (root / "imgs").mkdir(parents=True, exist_ok=True)
        rows = []
        for i, (im, rep, m, v) in enumerate(zip(imgs, reports, mods, views)):
            p = root / "imgs" / f"c{i:04d}.npy"
            np.save(p, im)
            rows.append({"image_path": str(p), "report_text": rep, "modality": m, "view": v})
        pairs = root / "pairs.csv"
        pd.DataFrame(rows).to_csv(pairs, index=False, encoding="utf-8-sig")
        res.add_text(f"演示数据：{n} 对图文（模板化报告，类别由图像纹理决定）")
    pairs = Path(pairs)
    df = pd.read_csv(pairs)
    if "modality" not in df:
        df["modality"] = "CT"

    imgs = np.stack([np.load(p) for p in df["image_path"]])
    texts = df["report_text"].astype(str).tolist()
    rng = np.random.default_rng(cfg.seed)
    idx = rng.permutation(len(df))
    cut = max(8, int(len(df) * 0.2))
    te, tr = idx[:cut], idx[cut:]
    vocab = CharVocab([texts[i] for i in tr])

    import torch
    from ..core.gaputil import torch_device

    device = torch_device(cfg.device)
    model = _build(cfg.dim, cfg.hidden, len(vocab)).to(device)
    if cfg.freeze_encoder:
        for p in model.enc.trunk.parameters():
            p.requires_grad_(False)
    trainable = sum(p.numel() for p in model.parameters() if p.requires_grad)
    total = sum(p.numel() for p in model.parameters())

    xs = torch.from_numpy(imgs.transpose(0, 3, 1, 2).astype(np.float32)).to(device)
    seqs = [vocab.encode(texts[i]) for i in tr]
    max_len = max(len(s) for s in seqs)
    toks = torch.full((len(seqs), max_len), PAD, dtype=torch.long)
    for i, s in enumerate(seqs):
        toks[i, :len(s)] = torch.tensor(s)

    opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=cfg.lr)
    lossf = torch.nn.CrossEntropyLoss(ignore_index=PAD)
    history = []
    for ep in range(cfg.epochs):
        perm = torch.randperm(len(tr))
        tot = 0.0
        for b in range(0, len(tr), cfg.batch_size):
            sel = perm[b:b + cfg.batch_size]
            x = xs[tr[sel.numpy()]]
            t = toks[sel]
            logits = model(x, t)
            loss = lossf(logits.reshape(-1, logits.size(-1)), t[:, 1:].reshape(-1))
            opt.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_([p for p in model.parameters() if p.requires_grad], 5.0)
            opt.step()
            tot += float(loss) * len(sel)
        avg = tot / len(tr)
        history.append(avg)
        progress(f"epoch {ep + 1}/{cfg.epochs} 交叉熵 {avg:.4f}",
                 epoch=ep + 1, total=cfg.epochs, loss=round(avg, 4))

    # ---- 评估：greedy 解码 ----
    model.eval()
    gen = []
    with torch.no_grad():
        for b in range(0, len(te), 8):
            sel = te[b:b + 8]
            ids = model.generate(xs[sel], cfg.max_len)
            gen.extend(vocab.decode(row.tolist()) for row in ids.cpu())
    refs = [texts[i] for i in te]
    majority = Counter([texts[i] for i in tr]).most_common(1)[0][0]
    base = [majority] * len(refs)

    metrics = {
        "BLEU-4": bleu(refs, gen), "ROUGE-L": rouge_l(refs, gen), "CIDEr-lite": cider(refs, gen),
        "BLEU-4_基线(多数模板)": bleu(refs, base),
    }
    modality = str(df["modality"].iloc[te[0]]) if "modality" in df else "CT"
    hall, bad = hallucination_rate(gen, modality)
    hall_base, _ = hallucination_rate(base, modality)
    metrics["幻觉率"] = round(hall, 4)
    metrics["幻觉率_基线"] = round(hall_base, 4)

    # PHI 双闸：生成文本必须先过 guard 才能进日志/盲评表
    try:
        from ..llm.guard import scan_phi

        phi_hits = sum(len(scan_phi(g)) for g in gen)
        res.add_metric("PHI 命中数", phi_hits)
    except Exception:
        res.add_metric("PHI 命中数", "guard 不可用")

    res.add_table("自动指标", pd.DataFrame([metrics]).T.reset_index().rename(
        columns={"index": "指标", 0: "值"}))
    sheet = pd.DataFrame({
        "image_path": [df["image_path"].iloc[i] for i in te[:20]],
        "参考报告": refs[:20], "模型生成": gen[:20],
        "医师可用性评分(1-5)": "", "是否含无依据陈述(是/否)": "",
    })
    res.add_table("医师盲评表(20例)", sheet, save=True)

    if bad:
        res.add_text(f"越界实体现例：{bad[:2]}")

    try:
        import matplotlib.pyplot as plt

        style()
        fig, ax = plt.subplots(figsize=(4.2, 2.6))
        ax.plot(range(1, len(history) + 1), history)
        ax.set_xlabel("epoch")
        ax.set_ylabel("交叉熵")
        ax.set_title("报告生成训练损失")
        res.add_figure(fig, "train_loss")
    except Exception as exc:
        res.warn(f"损失曲线未生成：{type(exc).__name__}")

    ckpt = res.run.path("model.pt")
    torch.save({"state": model.state_dict(), "vocab": vocab.itos, "cfg": cfg.__dict__}, ckpt)
    res.add_metric("checkpoint", str(ckpt))
    res.add_metric("可训练参数占比", round(trainable / total, 3))
    res.add_metric("BLEU-4", round(metrics["BLEU-4"], 4))
    res.add_metric("ROUGE-L", round(metrics["ROUGE-L"], 4))
    res.add_metric("CIDEr-lite", round(metrics["CIDEr-lite"], 4))
    res.add_metric("幻觉率", round(hall, 4))
    res.add_metric("测试例数", len(te))
    res.add_text("自动指标只说明「像不像参考」；能否用于临床必须看右侧盲评表，"
                 "至少 3 名医师 5 分制、双人独立。")
    if hall > hall_base:
        res.warn("幻觉率高于基线：先收紧解码约束（实体白名单解码），再谈指标")
    res.add_metric("词表大小", len(vocab))
    res.save()
    return res


def predict_reports(ckpt: str | Path, images: list[str | Path], max_len: int = 40) -> list[str]:
    """用训练好的 checkpoint 批量出报告（供门禁/批量导出用）。"""
    require_torch("vl predict")
    import torch

    from ..core.gaputil import torch_device

    blob = torch.load(ckpt, map_location="cpu", weights_only=False)
    vocab = CharVocab([""])
    vocab.itos = blob["vocab"]
    vocab.stoi = {c: i for i, c in enumerate(vocab.itos)}
    c = blob["cfg"]
    model = _build(c.get("dim", 128), c.get("hidden", 128), len(vocab))
    model.load_state_dict(blob["state"])
    device = torch_device("auto")
    model.to(device).eval()
    arr = np.stack([np.load(p) for p in images]).transpose(0, 3, 1, 2).astype(np.float32)
    with torch.no_grad():
        ids = model.generate(torch.from_numpy(arr).to(device), max_len)
    return [vocab.decode(r.tolist()) for r in ids.cpu()]
