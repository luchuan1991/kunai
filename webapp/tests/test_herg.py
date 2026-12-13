"""Regression checks for the bundled model, missing structures and both consumers."""
from app import admet, herb_map, herg


def test_bundled_herg_model():
    manifest = admet.field_manifest()
    assert "herg" in manifest["default"]
    assert manifest["trained"]["herg"]["version"] == herg.VERSION
    result = admet.calc(
        "invalid\nCCO\nOCC\nFc1ccc(-n2cc(NCCN3CCCCC3)nn2)cc1F\n"
        "O=C1NCCN1CCN1CCC(c2cn(-c3ccc(F)cc3)c3ccc(Cl)cc23)CC1", ["hERG", "herg"]
    )
    assert result["local_keys"] == ["herg"]
    assert result["notes"]["herg"] == herg.NOTE
    bad, first, second, third, fourth = result["rows"]
    assert bad["herg"] is None and bad["status"] == "failed"
    assert first["herg"] == second["herg"]
    assert 0 <= first["herg"] < third["herg"] < 0.5 <= fourth["herg"] <= 1
    assert "herg" not in admet.calc("CCO", ["mw"])["rows"][0]


def test_unavailable_model_preserves_other_results(monkeypatch, tmp_path):
    monkeypatch.setattr(herg, "MODEL_PATH", tmp_path / "missing.json")
    herg.load_model.cache_clear()
    result = admet.calc("CCO", ["herg", "mw"])
    assert result["warnings"] and result["local_keys"] == ["mw"]
    assert result["rows"][0]["herg"] is None
    assert result["rows"][0]["mw"] == 46.07
    assert "herg" not in admet.field_manifest()["default"]


def test_formula_scores_match_admet_and_skip_ambiguous_structures(monkeypatch):
    def item(number, smiles):
        return dict(mol_id=f"MOL{number}", name=str(number), ob=None, dl=None,
                    mw=None, logp=None, smiles=smiles)

    herbs = {
        "示例": [item(1, ""), item(2, ""), item(3, "invalid")],
        "对照": [item(1, "CCO"), item(2, "CCO"), item(2, "CCN")],
    }
    monkeypatch.setattr(herb_map, "load", lambda: dict(herbs=herbs, sources=[], n_herbs=2,
                                                       n_links=6, built="test"))
    result = herb_map.explain(["示例"])
    filled, conflict, bad = result["rows"][0]["rows"]
    assert result["n_herg_scored"] == 1
    assert filled["hERG"] == admet.calc("CCO", ["herg"])["rows"][0]["herg"]
    assert filled["structure_source"]
    assert conflict["hERG"] is None and conflict["hERG_note"] == "缺少分子结构"
    assert bad["hERG"] is None and bad["hERG_note"] == "SMILES 无法解析"
