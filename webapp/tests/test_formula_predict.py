"""方剂证候/治法预测的契约测试。

这个文件锁的是**标签口径**，不是准确率数字。三条不变式：

1. **证候与治法不得混算**：库里的「证候」字段混着「气血两虚证」与「补气养血」，
   同处一个后验里没有临床意义。标签必须分成两个通道，且病名（肝癌等）不建模。
2. **治法标签必须拆到原子**：复合治法短语在库里碎裂成 600+ 个各出现一两次的字符串，
   直接当类别等于没有标签；拆到「活血 / 清热 / 止痛」这一层才有分布。
3. **特异性加权必须真的更准**：``hit1``（tfidf）不得低于 ``hit1_plain``（普通 NB）——
   如果改进没有带来提升，就不要留着它假装先进。

运行：cd webapp && python -m pytest tests/test_formula_predict.py -v
"""
from __future__ import annotations

import pytest
from app import formula_db
from app.main import app
from fastapi.testclient import TestClient

client = TestClient(app)

#: 一个典型补益方（当归、川芎、白芍、熟地黄 + 参芪）：证候应为气血两虚，治法应为补益类
BUQI = "当归、川芎、白芍、熟地黄、党参、黄芪"

needs_vocab = pytest.mark.skipif(
    not formula_db._label_vocab()[3], reason="需中医术语库（data/heritage）")


# ---------------------------------------------------------------------------
# 一、标签分桶
# ---------------------------------------------------------------------------
def test_term_kind_separates_disease_from_syndrome() -> None:
    """病名不得被当成证候。这是原实现最直接的错误来源。"""
    syn, ther, wd, ok = formula_db._label_vocab()
    if not ok:
        pytest.skip("术语库不可用")
    assert formula_db._term_kind("肝癌", syn, ther, wd) == formula_db.LABEL_DISEASE
    assert formula_db._term_kind("气血两虚证", syn, ther, wd) == formula_db.LABEL_SYNDROME
    assert formula_db._term_kind("补气养血", syn, ther, wd) == formula_db.LABEL_THERAPY
    assert formula_db._term_kind("NA", syn, ther, wd) == formula_db.LABEL_OTHER


@needs_vocab
def test_therapy_atoms_split_compound_phrases() -> None:
    """「活血化瘀，行气止痛」要拆出至少 2 个原子，且原子都在原串里。"""
    atoms = formula_db._therapy_atoms("活血化瘀，行气止痛")
    assert len(atoms) >= 2
    assert all(a in "活血化瘀，行气止痛" for a in atoms)
    assert "活血" in atoms or "活血化瘀" in atoms


def test_therapy_atoms_no_duplicate_consumption() -> None:
    """长词命中后，其字不得再被短词重复吃一遍（否则同一条标签被计两次）。"""
    atoms = formula_db._therapy_atoms("活血化瘀")
    assert atoms.count("活血") + atoms.count("活血化瘀") == 1


# ---------------------------------------------------------------------------
# 二、预测的两个通道
# ---------------------------------------------------------------------------
@needs_vocab
def test_predict_has_two_channels() -> None:
    r = formula_db.predict(BUQI, top=3)
    assert set(r["channels"]) == {formula_db.LABEL_SYNDROME, formula_db.LABEL_THERAPY}
    # 顶层默认走证候通道，便于老调用方直接用
    assert r["label_space"] == formula_db.LABEL_SYNDROME
    assert all("label" in x for x in r["rows"])


@needs_vocab
def test_disease_labels_not_modelled() -> None:
    """病名桶只统计不建模：返回里要有明细，但不能出现在预测结果中。"""
    r = formula_db.predict(BUQI, top=50)
    assert formula_db.LABEL_DISEASE in r["label_breakdown"]
    labels = {x["label"] for x in r["rows"]}
    assert not any(x.endswith(("癌", "瘤")) for x in labels), labels


@needs_vocab
def test_buqi_formula_predicts_tonic_not_blood_activating() -> None:
    """补益方：证候 top1 应为气血两虚类，治法 top1 应为补益/健脾类。

    这条是「医学合理性」的守卫——数字好看但方向错，比数字差更危险。
    """
    r = formula_db.predict(BUQI, top=3)
    top_syn = r["channels"][formula_db.LABEL_SYNDROME]["rows"][0]["label"]
    assert "虚证" in top_syn or "气虚" in top_syn, top_syn

    ther = {x["label"] for x in r["channels"][formula_db.LABEL_THERAPY]["rows"]}
    assert ther & {"益气", "补气", "健脾", "养血", "补气养血", "益气养血"}, ther


@needs_vocab
def test_jiedu_formula_predicts_heat_clearing() -> None:
    """清热解毒方（银翘散）应预测出风热/热毒类证候 + 清热类治法。"""
    r = formula_db.predict("金银花、连翘、薄荷、桔梗、牛蒡子", top=5)
    top_syn = r["channels"][formula_db.LABEL_SYNDROME]["rows"][0]["label"]
    assert "热" in top_syn or "表" in top_syn, top_syn
    ther = {x["label"] for x in r["channels"][formula_db.LABEL_THERAPY]["rows"]}
    assert ther & {"清热解毒", "清热", "辛凉解表", "解表"}, ther


# ---------------------------------------------------------------------------
# 三、改进必须可验证
# ---------------------------------------------------------------------------
@needs_vocab
def test_tfidf_not_worse_than_plain() -> None:
    """特异性加权的 hit1 不得低于普通 NB。改进了却没提升，就不该留这个复杂度。"""
    r = formula_db.predict(BUQI, top=3)
    for chan in (formula_db.LABEL_SYNDROME, formula_db.LABEL_THERAPY):
        c = r["channels"][chan]
        if c["hit1"] == 0.0:
            continue
        assert c["hit1"] >= c["hit1_plain"], (
            f"{chan} 通道 tfidf hit1={c['hit1']} 低于 plain hit1={c['hit1_plain']}")


@needs_vocab
def test_holdout_excludes_sampled_rows() -> None:
    """留一法必须按方划出：结果不应高到不合理（≈100% 说明样本还在训练集里）。"""
    r = formula_db.predict(BUQI, top=3)
    assert r["hit1"] < 95.0, "hit1 接近 100% 说明抽中的方没被剔除"


def test_too_few_herbs_rejected() -> None:
    with pytest.raises(ValueError):
        formula_db.predict("当归")


def test_bad_label_rejected() -> None:
    with pytest.raises(ValueError):
        formula_db.predict(BUQI, label="不存在的通道")


# ---------------------------------------------------------------------------
# 五、证候同义归并：宁可漏并，不可错并
# ---------------------------------------------------------------------------
@needs_vocab
def test_canonical_keeps_position_apart() -> None:
    """「心气滞血瘀证」与「气滞血瘀证」病位不同，**不得**归为一类。

    这是按字符串 contains 归并最容易犯的错：前者包含后者，但多了病位「心」。
    """
    a = formula_db._canonical_syndrome("心气滞血瘀证")
    b = formula_db._canonical_syndrome("气滞血瘀证")
    assert a[1] and b[1], "两者都应能解析出病性"
    assert a != b, f"病位不同的证候被判为同一类：{a} vs {b}"


@needs_vocab
def test_canonical_rejects_residue() -> None:
    """整名解析后仍有残余 → 不归并。

    「血虚风燥证」扣掉「血虚」后还剩「风燥」，说明病性词表没覆盖全；
    此时若按已识别的「血虚」归并，就会把它错并进「血虚证」。
    """
    assert formula_db._canonical_syndrome("血虚风燥证") == ((), ())


@needs_vocab
def test_canonical_accepts_fully_parsed_compound() -> None:
    """能完整解析的复合证候要正常产签名，不能被「残余」规则误杀。

    「阳虚痰凝证」= 阳虚 + 痰凝，两个都是真实病性，应当可解析。
    """
    pos, nat = formula_db._canonical_syndrome("阳虚痰凝证")
    assert set(nat) == {"阳虚", "痰凝"}, nat


@needs_vocab
def test_canonical_merges_true_synonyms() -> None:
    """真正等价的写法必须能并到一组。"""
    a = formula_db._canonical_syndrome("气血两虚证")
    b = formula_db._canonical_syndrome("气血亏虚证")
    assert a[1] and a == b, f"{a} vs {b}"


@needs_vocab
def test_synonym_map_is_deterministic() -> None:
    """同一批标签两次生成映射必须完全一致（组代表选取不能靠字典顺序的偶然）。"""
    labels = ["气血两虚证", "气血亏虚证", "气滞血瘀证", "心气滞血瘀证",
              "血瘀热毒证", "热毒血瘀证"]
    m1 = formula_db.synonym_map(labels)
    m2 = formula_db.synonym_map(labels)
    assert m1 == m2


@needs_vocab
def test_synonym_flag_switchable() -> None:
    """``synonym=False`` 时必须完全不归并——留这个开关是为了能对照「归并到底有没有用」。"""
    r_off = formula_db.predict(BUQI, top=3, synonym=False)
    r_on = formula_db.predict(BUQI, top=3, synonym=True)
    assert "synonyms_merged" not in r_off["channels"]["证候"]
    # 开启时若确实归并了，映射必须逐条可查
    c = r_on["channels"]["证候"]
    if c.get("synonyms_merged"):
        assert len(c["synonym_pairs"]) == c["synonyms_merged"]
        for p in c["synonym_pairs"]:
            assert formula_db._canonical_syndrome(p["from"]) == \
                formula_db._canonical_syndrome(p["to"])


# ---------------------------------------------------------------------------
# 六、API 契约
# ---------------------------------------------------------------------------
@needs_vocab
def test_api_prediction_shape() -> None:
    r = client.post("/api/tools/formula-db/predict", json={"herbs": BUQI})
    assert r.status_code == 200
    body = r.json()
    assert "channels" in body and "label_breakdown" in body
    assert body["channels"]["证候"]["n_classes"] > 0


@needs_vocab
def test_api_label_param() -> None:
    r = client.post("/api/tools/formula-db/predict?label=治法", json={"herbs": BUQI})
    assert r.status_code == 200
    assert r.json()["label_space"] == "治法"
