"""CPU-only hERG blocker screening. Training and inference share standardized RDKit molecules."""
from __future__ import annotations

import json
import math
from functools import lru_cache
from pathlib import Path

import numpy as np
from rdkit.Chem import Crippen, Descriptors, rdFingerprintGenerator, rdMolDescriptors

MODEL_PATH = Path(__file__).with_name("data") / "herg_v1.json"
VERSION = "kunai-herg-v1"
NOTE = ("hERG 阻断评分 0–1，越高越倾向阻断。TDC hERG_Karim 以 <10 μM 为阳性，"
        "本地模型评分 ≥0.5 标为阳性。仅供单成分研究初筛，不能推断临床心律失常风险。")
_FP = rdFingerprintGenerator.GetMorganGenerator(radius=2, fpSize=2048)
_DESCRIPTORS = (
    Descriptors.MolWt, Descriptors.TPSA, Crippen.MolLogP, Descriptors.NumRotatableBonds,
    Descriptors.NumHDonors, Descriptors.NumHAcceptors, rdMolDescriptors.CalcFractionCSP3,
    Descriptors.NumAromaticRings, Descriptors.NumAliphaticRings, Descriptors.NumHeteroatoms,
)


def features(mol) -> np.ndarray:
    desc = [fn(mol) for fn in _DESCRIPTORS]
    return np.concatenate((desc, _FP.GetFingerprintAsNumPy(mol)))


@lru_cache(maxsize=1)
def load_model():
    model = json.loads(MODEL_PATH.read_text(encoding="utf-8"))
    weights = np.asarray(model["weights"], dtype=float)
    intercept = float(model["intercept"])
    if (model["metadata"]["version"] != VERSION or model["metadata"]["threshold"] != 0.5
            or weights.shape != (len(_DESCRIPTORS) + 2048,)
            or not np.isfinite(weights).all() or not math.isfinite(intercept)):
        raise ValueError("hERG 模型版本或权重异常")
    return weights, intercept, model["metadata"]


def metadata() -> dict | None:
    try:
        return load_model()[2].copy()
    except (OSError, ValueError, TypeError, KeyError):
        return None


def score(mol) -> float:
    weights, intercept, _ = load_model()
    logit = float(features(mol) @ weights) + intercept
    if not math.isfinite(logit):
        raise ValueError("hERG 特征无效")
    return round(math.exp(-float(np.logaddexp(0, -logit))), 4)
