"""跨工具数据口径与异常路径。"""
from __future__ import annotations

import random

import pytest

from app import formula_db as db
from app import herb_map


@pytest.fixture
def formulas(monkeypatch):
    def row(name, indication, source):
        return dict(name=name, herbs=["黄耆", "当归", "白术"], syndrome="NA",
                    indication=indication, source=source, lib="local", form="", category="",
                    hcanon=frozenset(["黄芪", "当归", "白术"]))

    rows = [
        row("加味示例方", "nan", "甲卷"),
        row("示例方", "气虚、气虚", "乙卷"),
        row("示例方", "气虚", "甲卷"),
    ]
    data = db._prepare(dict(rows=rows, n=len(rows), n_local=len(rows), n_herb=0))
    monkeypatch.setattr(db, "_load_all", lambda: data)
    monkeypatch.setattr(db, "_herb_profiles", lambda names: {})


def test_search_and_suggest_match_source_and_alias(formulas):
    assert db.search("示例方")["rows"][0]["name"] == "示例方"
    assert db.search("乙卷", herb="黄芪")["total"] == 1
    assert db.search("黄芪")["total"] == 3
    assert db.search("nan")["total"] == 0
    assert [h["name"] for h in db.suggest("示例方")["hits"]] == ["示例方", "加味示例方"]


def test_aliases_doses_and_counts(formulas):
    result = db.analyze("黄芪 10 g，黄耆、当归3.5克")
    assert result["n_herbs"] == 2 and result["n_pairs"] == 1
    assert result["n_similar"] == result["n_contains"] == 3
    assert result["indication"] == [{"name": "气虚", "n": 2}]
    assert result["syndrome"] == []
    match = db.compatibility("黄芪、黄耆", target="示例方", min_support=2)
    assert match["n_formulas"] == 3
    assert match["indication"] == result["indication"]
    assert db.compatibility(target="乙卷", min_support=2)["pairs"] == []
    with pytest.raises(ValueError, match="别名"):
        db.analyze("黄耆、黄芪")


def test_simulation_never_silently_widens_or_shortens(formulas):
    with pytest.raises(ValueError, match="未匹配"):
        db.simulate("无此主题")
    with pytest.raises(ValueError, match="候选药"):
        db.simulate("示例方", n_herb=4)
    r = db.simulate("示例方", n_formula=3, n_herb=3, seed=12)
    assert r == db.simulate("示例方", n_formula=3, n_herb=3, seed=12)
    assert len(r["formulas"]) == 3
    assert all(len(set(row)) == 3 for row in r["formulas"])


def test_holdout_excludes_every_duplicate_and_preserves_rng():
    pairs = [([f"药{i}", "共同药"], f"标签{i}") for i in range(12) for _ in range(6)]
    before = random.getstate()
    channel = db._fit_predict(pairs, ["共同药", "陌生药"], 3)
    assert random.getstate() == before
    assert channel["n_holdout"] == 6 * channel["n_holdout_groups"] > 0
    assert channel["hit3"] == channel["hit3_plain"] == 0
    assert channel["unrecognized"] == ["陌生药"]


def test_ames_excludes_negative_and_missing(monkeypatch):
    from app import admet

    items = [dict(name=x, mol_id=x, smiles=x, ob=None, dl=None, mw=None, logp=None)
             for x in ("检出", "未检出", "")]
    monkeypatch.setattr(herb_map, "load", lambda: dict(herbs={"示例": items}, sources=[],
                                                       n_herbs=1, n_links=3, built="test"))
    monkeypatch.setattr(admet, "calc", lambda text, keys: {"rows": [{"ames": text}]})
    result = herb_map.explain(["示例"])
    assert result["n_toxic_hint"] == 1
