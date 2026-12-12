"""
Tests for CDSModel utilities and diagnosis output parsing.
Uses mock LLM outputs — no model download required.
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.utils import format_patient_info, parse_diagnosis_output

# ---------------------------------------------------------------------------
# parse_diagnosis_output tests
# ---------------------------------------------------------------------------

def test_parse_valid_json():
    raw = json.dumps({
        "differentials": ["Pneumonia", "Pulmonary Embolism", "COPD exacerbation"],
        "recommended_treatment": "Empirical antibiotics; oxygen supplementation.",
        "evidence": ["ATS/IDSA guideline 2007", "NEJM 2019 review"],
    })
    result = parse_diagnosis_output(raw)
    assert result["differentials"] == ["Pneumonia", "Pulmonary Embolism", "COPD exacerbation"]
    assert "antibiotic" in result["recommended_treatment"].lower()
    assert len(result["evidence"]) == 2


def test_parse_json_in_markdown_fence():
    raw = (
        "```json\n"
        + json.dumps({
            "differentials": ["Appendicitis"],
            "recommended_treatment": "Surgical consult.",
            "evidence": [],
        })
        + "\n```"
    )
    result = parse_diagnosis_output(raw)
    assert "Appendicitis" in result["differentials"]


def test_parse_plain_fence():
    raw = (
        "```\n"
        + json.dumps({
            "differentials": ["MI"],
            "recommended_treatment": "Aspirin + PCI.",
            "evidence": ["ACC/AHA 2023"],
        })
        + "\n```"
    )
    result = parse_diagnosis_output(raw)
    assert result["differentials"] == ["MI"]


def test_parse_invalid_json_fallback():
    raw = "The most likely diagnosis is Community-Acquired Pneumonia."
    result = parse_diagnosis_output(raw)
    assert isinstance(result["differentials"], list)
    assert len(result["differentials"]) >= 1
    assert result["recommended_treatment"] == ""


def test_parse_empty_string():
    result = parse_diagnosis_output("")
    assert result == {"differentials": [], "recommended_treatment": "", "evidence": []}


def test_parse_string_differentials_coerced_to_list():
    raw = json.dumps({
        "differentials": "Hypertensive emergency",
        "recommended_treatment": "IV labetalol.",
        "evidence": "JNC 8",
    })
    result = parse_diagnosis_output(raw)
    assert isinstance(result["differentials"], list)
    assert isinstance(result["evidence"], list)


# ---------------------------------------------------------------------------
# format_patient_info tests
# ---------------------------------------------------------------------------

def test_format_with_all_fields():
    out = format_patient_info("Chest pain", "Hypertension", "Troponin elevated")
    assert "Symptoms" in out
    assert "Chest pain" in out
    assert "Medical History" in out
    assert "Troponin" in out


def test_format_symptoms_only():
    out = format_patient_info("Fever and cough")
    assert "Symptoms" in out
    assert "Medical History" not in out
    assert "Laboratory" not in out


def test_format_skips_empty_history():
    out = format_patient_info("Headache", history="", labs="MRI normal")
    assert "Medical History" not in out
    assert "MRI normal" in out


# ---------------------------------------------------------------------------
# Trainer evaluate_cds with mocked model
# ---------------------------------------------------------------------------

class MockCDSModel:
    def diagnose(self, symptoms, history="", labs=""):
        if "chest" in symptoms.lower():
            return {
                "differentials": ["MI", "Pneumonia", "PE"],
                "recommended_treatment": "Refer to cardiology.",
                "evidence": [],
            }
        return {
            "differentials": ["Unknown"],
            "recommended_treatment": "Further workup.",
            "evidence": [],
        }


def test_evaluate_cds_top1():
    from src.trainer import evaluate_cds

    cases = [
        {"symptoms": "Chest pain", "expected_diagnosis": "MI"},
        {"symptoms": "Chest pain", "expected_diagnosis": "Pneumonia"},
        {"symptoms": "Headache", "expected_diagnosis": "Migraine"},
    ]
    model = MockCDSModel()
    metrics = evaluate_cds(model, cases)
    assert 0.0 <= metrics["top1_hit_rate"] <= 1.0
    assert 0.0 <= metrics["top3_hit_rate"] <= 1.0
    assert metrics["n_cases"] == 3


def test_evaluate_cds_empty():
    from src.trainer import evaluate_cds

    metrics = evaluate_cds(MockCDSModel(), [])
    assert metrics["n_cases"] == 0
    assert metrics["top1_hit_rate"] == 0.0
