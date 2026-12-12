"""
Tests for MedRetriever: build_index and retrieve.
"""

import os
import sys
import tempfile

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


SAMPLE_DOCS = [
    "Hypertension is defined as blood pressure above 140/90 mmHg.",
    "Diabetes mellitus type 2 is characterized by insulin resistance.",
    "Atrial fibrillation presents with irregular heartbeat and palpitations.",
    "Pneumonia is an infection that inflames the air sacs in the lungs.",
    "USMLE Step 1 covers basic science concepts essential for medical practice.",
]


@pytest.fixture(scope="module")
def retriever_with_index():
    from src.retriever import MedRetriever

    with tempfile.TemporaryDirectory() as tmpdir:
        index_path = os.path.join(tmpdir, "test_index")
        r = MedRetriever(
            embedding_model="sentence-transformers/all-MiniLM-L6-v2",
            index_path=index_path,
            top_k=2,
        )
        r.build_index(SAMPLE_DOCS)
        yield r


def test_build_index_size(retriever_with_index):
    r = retriever_with_index
    assert r.index is not None
    assert r.index.ntotal == len(SAMPLE_DOCS)
    assert len(r.docs) == len(SAMPLE_DOCS)


def test_retrieve_returns_list(retriever_with_index):
    r = retriever_with_index
    results = r.retrieve("What is high blood pressure?", top_k=2)
    assert isinstance(results, list)
    assert len(results) <= 2


def test_retrieve_relevant_doc(retriever_with_index):
    r = retriever_with_index
    results = r.retrieve("hypertension blood pressure", top_k=3)
    assert any("blood pressure" in doc or "Hypertension" in doc for doc in results)


def test_retrieve_top_k_limit(retriever_with_index):
    r = retriever_with_index
    results = r.retrieve("diabetes insulin", top_k=1)
    assert len(results) == 1


def test_retrieve_empty_index():
    from src.retriever import MedRetriever

    r = MedRetriever(top_k=2)
    results = r.retrieve("anything")
    assert results == []


def test_build_index_persist():
    from src.retriever import MedRetriever

    with tempfile.TemporaryDirectory() as tmpdir:
        index_path = os.path.join(tmpdir, "persist_index")
        r1 = MedRetriever(index_path=index_path, top_k=2)
        r1.build_index(SAMPLE_DOCS)

        r2 = MedRetriever(index_path=index_path, top_k=2)
        assert r2.index is not None
        assert r2.index.ntotal == len(SAMPLE_DOCS)
        results = r2.retrieve("pneumonia lungs", top_k=2)
        assert len(results) > 0
