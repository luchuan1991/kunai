"""药物-靶点作用模式（activation / inhibition）的本地训练与预测。

    # CSV 三列：smiles, sequence, label（label 取 activation / inhibition）
    python -m app.dt_mode_train train --csv pairs.csv
    python -m app.dt_mode_train status
    python -m app.dt_mode_train predict --smiles CCO --sequence MKTAYIAKQR

特征 = 配体（Morgan 512 + 6 个描述符）+ 序列（3-mer 组成 256 维 + 7 个理化特征）。
模型用逻辑回归——小样本上比任何深度模型都稳，系数还能看出哪些片段在推动判别。
样本 < 50 对直接拒绝训练。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np
from rdkit import Chem, RDLogger
from rdkit.Chem import AllChem, Crippen, Descriptors

RDLogger.DisableLog("rdApp.*")

MODEL_DIR = Path(__file__).resolve().parents[1] / "var" / "models" / "dt_mode"
MIN_SAMPLES = 50
KMER = 3
KMER_DIM = 256
FP_BITS = 512
LABELS = {"activation": 1, "inhibition": 0}


def _kmer_vector(seq: str) -> np.ndarray:
    """3-mer 哈希到固定维度：避免 20^3=8000 维稀疏矩阵，同时保留片段信息。"""
    v = np.zeros(KMER_DIM, dtype=float)
    if len(seq) < KMER:
        return v
    for i in range(len(seq) - KMER + 1):
        h = int(hashlib.md5(seq[i:i + KMER].encode()).hexdigest()[:8], 16) % KMER_DIM
        v[h] += 1.0
    return v / max(len(seq) - KMER + 1, 1)


def features(smiles: str, seq: str) -> np.ndarray | None:
    from .dt_mode import sequence_features

    mol = Chem.MolFromSmiles(smiles)
    if mol is None or len(seq) < 10:
        return None
    lig = [
        Descriptors.MolWt(mol), Crippen.MolLogP(mol), Descriptors.TPSA(mol),
        Descriptors.NumRotatableBonds(mol), Descriptors.RingCount(mol),
        Descriptors.NumAromaticRings(mol),
    ]
    fp = list(AllChem.GetMorganFingerprintAsBitVect(mol, 2, nBits=FP_BITS))
    f = sequence_features(seq)
    sq = [f["length"], f["mw_kda"], f["gravy"], f["pI"],
          f["charge_ph74"], f["aromatic_frac"], f["charged_frac"]]
    return np.array(lig + fp + sq + list(_kmer_vector(seq)), dtype=float)


def _path() -> Path:
    return MODEL_DIR / "label.joblib"


def available() -> dict[str, dict]:
    out: dict[str, dict] = {}
    if not MODEL_DIR.exists():
        return out
    for fp in MODEL_DIR.glob("*.joblib"):
        info = {"path": str(fp)}
        meta = fp.with_suffix(".json")
        if meta.exists():
            try:
                info.update(json.loads(meta.read_text(encoding="utf-8")))
            except ValueError:
                pass
        out[fp.stem] = info
    return out


def train(csv_path: str | Path) -> dict:
    import pandas as pd
    from sklearn.linear_model import LogisticRegression
    from sklearn.model_selection import cross_val_score
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    from .dt_mode import clean_sequence

    df = pd.read_csv(csv_path)
    need = {"smiles", "sequence", "label"}
    if not need.issubset(df.columns):
        raise ValueError(f"CSV 需要 {sorted(need)} 三列，当前为 {list(df.columns)}")
    df = df.dropna(subset=list(need))
    if len(df) < MIN_SAMPLES:
        raise ValueError(f"只有 {len(df)} 对样本，至少需要 {MIN_SAMPLES} 对；"
                         f"少于这个量训出来的是过拟合的假精度")

    X, y = [], []
    for smi, seq, lab in zip(df["smiles"], df["sequence"], df["label"]):
        lab = str(lab).strip().lower()
        if lab not in LABELS:
            continue
        f = features(str(smi), clean_sequence(str(seq)))
        if f is None:
            continue
        X.append(f)
        y.append(LABELS[lab])
    if len(X) < MIN_SAMPLES:
        raise ValueError(f"可解析的样本只有 {len(X)} 对，不足 {MIN_SAMPLES}")
    if len(set(y)) < 2:
        raise ValueError("标签只有单一类别，无法训练二分类")

    X = np.vstack(X)
    y = np.asarray(y)
    pipe = make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000, C=1.0))
    acc = float(np.mean(cross_val_score(pipe, X, y, cv=5, scoring="accuracy")))
    pipe.fit(X, y)

    import joblib
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    joblib.dump(pipe, _path())
    meta = {"n": int(len(y)), "cv_acc": round(acc, 4),
            "classes": sorted(Counter(y).items()), "model": "LogReg + Morgan512 + 3mer256",
            "source": str(csv_path)}
    _path().with_suffix(".json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return meta


_CACHE: dict[str, object] = {}


def predict_label(smiles: str, seq: str) -> dict | None:
    import joblib
    fp = _path()
    if not fp.exists():
        return None
    if "label" not in _CACHE:
        _CACHE["label"] = joblib.load(fp)
    f = features(smiles, seq)
    if f is None:
        return None
    clf = _CACHE["label"]
    proba = clf.predict_proba(f.reshape(1, -1))[0]
    idx = int(np.argmax(proba))
    cls = int(clf.classes_[idx])
    name = "activation" if cls == 1 else "inhibition"
    return {"label": name, "probability": round(float(proba[idx]), 3)}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="药物-靶点作用模式的本地训练工具")
    sub = ap.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("train", help="用 SMILES/序列/标签 训练")
    t.add_argument("--csv", required=True)
    sub.add_parser("status", help="查看已训练模型")
    p = sub.add_parser("predict", help="预测一对")
    p.add_argument("--smiles", required=True)
    p.add_argument("--sequence", required=True)

    args = ap.parse_args(argv)
    if args.cmd == "train":
        m = train(args.csv)
        print(f"已训练：n={m['n']}  CV 准确率={m['cv_acc']}  →  {_path()}")
    elif args.cmd == "status":
        av = available()
        print(av if av else "尚无模型。用 train 子命令训练。")
    else:
        print(predict_label(args.smiles, args.sequence))
    return 0


if __name__ == "__main__":
    sys.exit(main())
