"""ADME/t 待训练字段的本地训练与预测。

用法（不需要联网、不需要 GPU）：

    # 1. 训练一个字段（CSV 第一列 SMILES，第二列目标值）
    python -m app.admet_train train --csv mydata.csv --target ob

    # 2. 看当前有哪些字段已有模型
    python -m app.admet_train status

    # 3. 直接预测
    python -m app.admet_train predict --smiles "CCO" --target ob

模型存在 `webapp/var/models/admet/<字段>.joblib`，服务重启后自动加载，
界面上的「模型待训练」会自动变成可算值——不需要改任何代码。

特征 = 20 个 RDKit 描述符 + 512 位 Morgan 指纹，模型 = 岭回归（小样本稳健）。
样本 < 50 直接拒绝训练：少于这个量，任何回归器给出的都是过拟合的假精度。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from rdkit import Chem, RDLogger
from rdkit.Chem import AllChem, Crippen, Descriptors, rdMolDescriptors

RDLogger.DisableLog("rdApp.*")

MODEL_DIR = Path(__file__).resolve().parents[1] / "var" / "models" / "admet"
MIN_SAMPLES = 50
FP_BITS = 512


def _features(mol) -> np.ndarray:
    desc = [
        Descriptors.MolWt(mol), Descriptors.TPSA(mol), Crippen.MolLogP(mol),
        Descriptors.NumRotatableBonds(mol),
        sum(a.GetTotalNumHs() for a in mol.GetAtoms() if a.GetSymbol() in ("N", "O")),
        sum(1 for a in mol.GetAtoms() if a.GetSymbol() in ("N", "O")),
        rdMolDescriptors.CalcFractionCSP3(mol), Descriptors.NumAromaticRings(mol),
        Descriptors.NumHeteroatoms(mol), Descriptors.RingCount(mol),
        Descriptors.MolMR(mol), Descriptors.LabuteASA(mol),
        Descriptors.NumValenceElectrons(mol), Descriptors.MaxPartialCharge(mol),
        Descriptors.MinPartialCharge(mol), Descriptors.BalabanJ(mol),
        Descriptors.Chi1(mol), Descriptors.Kappa1(mol),
        Crippen.MolLogP(mol) - Descriptors.TPSA(mol) / 100.0,
        Chem.Descriptors.NumRadicalElectrons(mol),
    ]
    fp = AllChem.GetMorganFingerprintAsBitVect(mol, 2, nBits=FP_BITS)
    arr = np.array(desc + list(fp), dtype=float)
    # RDKit 的部分描述符对特殊结构会返回 NaN（如 MaxPartialCharge 在无电荷时、
    # BalabanJ 在环系异常时），不清洗会让 RidgeCV 直接抛 "Input X contains NaN"
    return np.nan_to_num(arr, nan=0.0, posinf=0.0, neginf=0.0)


def _model_path(target: str) -> Path:
    return MODEL_DIR / f"{target}.joblib"


def available() -> dict[str, dict]:
    """已训练的字段 → 元信息。供界面显示「已训练」。"""
    out: dict[str, dict] = {}
    if not MODEL_DIR.exists():
        return out
    for fp in MODEL_DIR.glob("*.joblib"):
        meta = fp.with_suffix(".json")
        info = {"path": str(fp)}
        if meta.exists():
            try:
                info.update(json.loads(meta.read_text(encoding="utf-8")))
            except ValueError:
                pass
        out[fp.stem] = info
    return out


def train(csv_path: str | Path, target: str, smiles_col: str | None = None,
          value_col: str | None = None) -> dict:
    import pandas as pd
    from sklearn.linear_model import RidgeCV
    from sklearn.model_selection import cross_val_score
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    df = pd.read_csv(csv_path)
    scol = smiles_col or df.columns[0]
    vcol = value_col or target if target in df.columns else df.columns[1]
    df = df[[scol, vcol]].dropna()
    if len(df) < MIN_SAMPLES:
        raise ValueError(f"样本只有 {len(df)} 个，至少需要 {MIN_SAMPLES} 个再训练；"
                         f"少于这个量训出来的模型只会给你过拟合的假精度")

    X, y = [], []
    for smi, val in zip(df[scol], df[vcol]):
        mol = Chem.MolFromSmiles(str(smi))
        if mol is None:
            continue
        X.append(_features(mol))
        y.append(float(val))
    if len(X) < MIN_SAMPLES:
        raise ValueError(f"可解析的样本只有 {len(X)} 个，不足 {MIN_SAMPLES}")

    X = np.vstack(X)
    y = np.asarray(y)
    pipe = make_pipeline(StandardScaler(), RidgeCV(alphas=np.logspace(-3, 3, 13)))
    r2 = float(np.mean(cross_val_score(pipe, X, y, cv=5, scoring="r2")))
    mae = float(-np.mean(cross_val_score(pipe, X, y, cv=5,
                                         scoring="neg_mean_absolute_error")))
    pipe.fit(X, y)

    import joblib
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    joblib.dump(pipe, _model_path(target))
    meta = {"target": target, "n": int(len(y)), "cv_r2": round(r2, 4),
            "cv_mae": round(mae, 4), "model": "RidgeCV + Morgan512",
            "source": str(csv_path)}
    _model_path(target).with_suffix(".json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return meta


_CACHE: dict[str, object] = {}


def predict(smiles: str, targets: list[str]) -> dict[str, float]:
    """只对已训练的目标给值；未训练的直接跳过（宁可缺，不给假数）。"""
    import joblib
    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        return {}
    feats = None
    out: dict[str, float] = {}
    for t in targets:
        fp = _model_path(t)
        if not fp.exists():
            continue
        if t not in _CACHE:
            _CACHE[t] = joblib.load(fp)
        if feats is None:
            feats = _features(mol).reshape(1, -1)
        out[t] = float(round(float(_CACHE[t].predict(feats)[0]), 4))
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="ADME/t 待训练字段的本地训练工具")
    sub = ap.add_subparsers(dest="cmd", required=True)

    t = sub.add_parser("train", help="用 CSV 训练一个字段")
    t.add_argument("--csv", required=True)
    t.add_argument("--target", required=True, help="字段 key，如 ob / hl / ppb")
    t.add_argument("--smiles-col", default=None)
    t.add_argument("--value-col", default=None)

    sub.add_parser("status", help="列出已训练的字段")

    p = sub.add_parser("predict", help="预测单个分子")
    p.add_argument("--smiles", required=True)
    p.add_argument("--target", action="append", required=True)

    args = ap.parse_args(argv)
    if args.cmd == "train":
        meta = train(args.csv, args.target, args.smiles_col, args.value_col)
        print(f"已训练 {args.target}：n={meta['n']}  CV R²={meta['cv_r2']}  "
              f"MAE={meta['cv_mae']}  →  {_model_path(args.target)}")
    elif args.cmd == "status":
        av = available()
        if not av:
            print("尚无已训练模型。用 `train` 子命令训练后再看。")
        for k, v in sorted(av.items()):
            print(f"  {k:10s} n={v.get('n', '?')}  CV R²={v.get('cv_r2', '?')}  {v.get('model', '')}")
    else:
        print(predict(args.smiles, args.target))
    return 0


if __name__ == "__main__":
    sys.exit(main())
