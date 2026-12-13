"""Rebuild the bundled classifier with python -m scripts.train_herg var/herg_karim.tab."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path

import numpy as np
import rdkit
import sklearn
from rdkit import Chem
from rdkit.Chem.Scaffolds import MurckoScaffold
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, balanced_accuracy_score, roc_auc_score
from sklearn.model_selection import GroupShuffleSplit
from threadpoolctl import threadpool_limits

from app import herg
from app.admet import _standardize

SOURCE = "https://dataverse.harvard.edu/api/access/datafile/6822246?format=original"
SHA256 = "b47cbff0d65bbb5c6ade5ecd4c5bab20158c6cbf631a68f355efbe7e5fafc099"


def samples(path: Path):
    if hashlib.sha256(path.read_bytes()).hexdigest() != SHA256:
        raise ValueError(f"Expected TDC hERG_Karim, download from {SOURCE}")
    labels = {}
    with path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle, delimiter="\t"):
            mol, _ = _standardize(row["Drug"])
            if mol is not None:
                key = Chem.MolToSmiles(mol, isomericSmiles=False)
                labels.setdefault(key, set()).add(int(row["Y"]))

    features, targets, groups = [], [], []
    for key, values in labels.items():
        if len(values) != 1:
            continue
        mol = Chem.MolFromSmiles(key)
        groups.append(MurckoScaffold.MurckoScaffoldSmiles(mol=mol))
        features.append(herg.features(mol))
        targets.append(next(iter(values)))
    return np.stack(features), np.asarray(targets), groups


def train(path: Path):
    x, y, groups = samples(path)
    split = GroupShuffleSplit(n_splits=1, test_size=0.2, random_state=42)
    train_idx, test_idx = next(split.split(x, y, groups))
    x_train = x[train_idx]
    # Leave binary fingerprint bits unscaled. Fold scaling into the exported coefficients.
    scale = np.maximum(x_train.std(axis=0), 1.0)
    model = LogisticRegression(C=0.1, max_iter=1000, solver="liblinear", random_state=42)
    model.fit(x_train / scale, y[train_idx])
    weights = model.coef_[0] / scale
    intercept = float(model.intercept_[0])
    scores = model.predict_proba(x[test_idx] / scale)[:, 1]
    np.testing.assert_allclose(scores, 1 / (1 + np.exp(-(x[test_idx] @ weights + intercept))))
    truth = y[test_idx]
    meta = {
        "version": herg.VERSION, "model": "Morgan2048 radius 2 + RDKit descriptors, logistic regression",
        "dataset": "TDC hERG_Karim", "paper": "10.1186/s13321-021-00541-z",
        "source": SOURCE, "sha256": SHA256, "source_doi": "10.7910/DVN/21LKWG",
        "rdkit": rdkit.__version__, "sklearn": sklearn.__version__,
        "endpoint": "hERG blocker (<10 µM)", "threshold": 0.5,
        "split": "Murcko scaffold, GroupShuffleSplit, test_size=0.2, seed=42",
        "n": len(train_idx), "n_test": len(test_idx), "test_positive": int(truth.sum()),
        "roc_auc": round(float(roc_auc_score(truth, scores)), 4),
        "average_precision": round(float(average_precision_score(truth, scores)), 4),
        "balanced_accuracy": round(float(balanced_accuracy_score(truth, scores >= 0.5)), 4),
    }
    package = {"metadata": meta, "intercept": intercept, "weights": weights.tolist()}
    tmp = herg.MODEL_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(package, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    tmp.replace(herg.MODEL_PATH)
    print(meta)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    with threadpool_limits(limits=1):
        train(parser.parse_args().path)
