"""分子指纹与相似性。

对应资产库第三十六章（分子指纹 ECFP/Morgan、MACCS、Tanimoto 相似性）。
优先用 RDKit 计算真实 ECFP/MACCS；未装 RDKit 时退化为 SMILES 字符 n-gram 哈希指纹
（简化版，仅用于演示与无依赖环境跑通）。

用法：
    from meddrug import morgan_fingerprint, tanimoto
    fp = morgan_fingerprint("CCO")
    sim = tanimoto(fp1, fp2)
"""

from __future__ import annotations

from typing import List, Optional

import numpy as np

try:
    from rdkit import Chem
    from rdkit.Chem import MACCSkeys
    _HAS_RDKIT = True
except Exception:  # pragma: no cover
    _HAS_RDKIT = False


def _smiles_hash_fingerprint(smiles: str, nbits: int = 2048, radius: int = 2) -> np.ndarray:
    """SMILES 字符 n-gram 哈希指纹（RDKit 兜底，简化演示版）。

    将 SMILES 拆成原子符号 + 键符号的 n-gram，映射到固定长度位向量。
    仅用于无 RDKit 环境的相似性演示，不保证化学语义精确。
    """
    fp = np.zeros(nbits, dtype=np.float32)
    # 粗粒度 token：原子（大写字母开头）+ 非字母符号
    import re
    tokens = re.findall(r"[A-Z][a-z]?|[^A-Za-z]", smiles)
    radius = max(1, radius)
    for i in range(len(tokens)):
        for r in range(1, radius + 2):
            if i + r > len(tokens):
                break
            gram = "".join(tokens[i:i + r])
            h = hash(gram) % nbits
            fp[h] = 1.0
    return fp


def morgan_fingerprint(smiles: str, radius: int = 2, nbits: int = 2048) -> np.ndarray:
    """Morgan/ECFP 指纹。RDKit 真实版，否则 SMILES n-gram 哈希兜底。"""
    if _HAS_RDKIT:
        mol = Chem.MolFromSmiles(smiles)
        if mol is None:
            return np.zeros(nbits, dtype=np.float32)
        from rdkit.Chem import rdFingerprintGenerator
        from rdkit.DataStructs import ConvertToNumpyArray
        gen = rdFingerprintGenerator.GetMorganGenerator(radius=radius, fpSize=nbits)
        out = np.zeros(nbits, dtype=np.float32)
        ConvertToNumpyArray(gen.GetFingerprint(mol), out)
        return out
    return _smiles_hash_fingerprint(smiles, nbits, radius)


def maccs_fingerprint(smiles: str, nbits: int = 167) -> np.ndarray:
    """MACCS 键指纹。RDKit 真实版，否则退化为 SMILES 哈希兜底。"""
    if _HAS_RDKIT:
        mol = Chem.MolFromSmiles(smiles)
        if mol is None:
            return np.zeros(nbits, dtype=np.float32)
        out = np.zeros(nbits, dtype=np.float32)
        from rdkit.DataStructs import ConvertToNumpyArray
        ConvertToNumpyArray(MACCSkeys.GenMACCSKeys(mol), out)
        return out
    return _smiles_hash_fingerprint(smiles, nbits, radius=1)


def tanimoto(a: np.ndarray, b: np.ndarray) -> float:
    """Tanimoto（Jaccard）相似性，作用于二元指纹向量。"""
    a = np.asarray(a, dtype=bool)
    b = np.asarray(b, dtype=bool)
    inter = np.logical_and(a, b).sum()
    union = np.logical_or(a, b).sum()
    if union == 0:
        return 0.0
    return float(inter / union)


def tanimoto_matrix(fps: List[np.ndarray]) -> np.ndarray:
    """指纹集合的两两 Tanimoto 相似性矩阵。"""
    n = len(fps)
    mat = np.zeros((n, n), dtype=np.float32)
    for i in range(n):
        for j in range(i + 1, n):
            s = tanimoto(fps[i], fps[j])
            mat[i, j] = mat[j, i] = s
    np.fill_diagonal(mat, 1.0)
    return mat
