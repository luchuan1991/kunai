"""组学入口的"文件输入"测试：网页端只能给路径或一行逗号串。

三个坑都在这里锁住：
* ``ora(genes)`` 直接把 "TP53,EGFR" 当可迭代对象 → 拆成单个字符，交集恒空；
* ``gsea_preranked(ranks)`` 只认 DataFrame，路径会被转成 NaN → "排序基因只有 0 个"；
* ``ssgsea_lite(gene_sets)`` 只认 dict，前端给库名就崩。
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from kunai_std.manifest import value_manifest  # noqa: E402
from kunai_std.omics import gsea_preranked, ora, ssgsea_lite  # noqa: E402
from kunai_std.omics.enrich import load_gene_sets  # noqa: E402


@pytest.fixture(scope="module")
def hallmark_genes():
    sets = load_gene_sets("hallmark")
    names = list(sets)
    return [g for t in names[:3] for g in sets[t][:70]]


def test_ora_accepts_comma_string(hallmark_genes):
    """逗号串必须被拆成基因名，而不是拆成单个字符。"""
    text = ",".join(hallmark_genes[:60])
    res = ora(text, "hallmark")
    assert len(res) > 0
    assert res["overlap"].max() > 10       # 真命中，不是"每个基因各自为政"
    assert res["p"].min() < 1e-3


def test_ora_accepts_gene_file(tmp_path, hallmark_genes):
    f = tmp_path / "genes.txt"
    f.write_text("\n".join(hallmark_genes[:80]) + "\n", encoding="utf-8")
    res = ora(str(f), "hallmark")
    assert len(res) > 0 and res["p"].min() < 1e-3


def test_gsea_accepts_two_column_csv(tmp_path, hallmark_genes):
    """构造明确信号：前 3 条通路的基因 logFC 高、其余接近 0，NES 应显著为正。"""
    rng = np.random.default_rng(3)
    sig = set(hallmark_genes[:70])
    rows = [{"基因": g, "logFC": round(float(rng.normal(2.5, 0.2)) if g in sig
                                     else float(rng.normal(0, 0.2)), 3)}
            for g in hallmark_genes[:200]]
    f = tmp_path / "ranks.csv"
    pd.DataFrame(rows).to_csv(f, index=False)
    res = gsea_preranked(str(f), "hallmark", n_perm=100, seed=1)
    assert len(res) > 0
    assert res["NES"].max() > 1.5


def test_gsea_missing_file_message(tmp_path):
    with pytest.raises(ValueError, match="排序文件不存在"):
        gsea_preranked(str(tmp_path / "nope.csv"), "hallmark", n_perm=100)


def test_ssgsea_accepts_library_name(hallmark_genes):
    rng = np.random.default_rng(5)
    genes = hallmark_genes[:120]
    expr = pd.DataFrame(rng.normal(8, 1, size=(len(genes), 6)),
                        index=genes, columns=[f"S{i}" for i in range(6)])
    res = ssgsea_lite(expr, "hallmark")
    assert res.shape[0] == 6 and res.shape[1] > 0


def test_dataframe_manifest_has_readable_metrics():
    """裸 DataFrame 的入口原来显示「无指标」，现在至少给出规模与显著条数。"""
    df = pd.DataFrame({"term": ["A", "B", "C"], "fdr": [0.001, 0.04, 0.31]})
    m = value_manifest(df, name="t", line="omics")
    assert m["metrics"]["行数"] == 3
    assert m["metrics"]["fdr < 0.05 条数"] == 2
    assert any("首行为「A」" in t for t in m["text"])
