"""
Tests for EHRTransformer forward pass shapes and basic behavior.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

import pytest
import torch
from model import EHRTransformer, RiskPredictor

# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture
def default_model():
    return EHRTransformer(
        num_features=10,
        num_classes=1,
        d_model=64,
        nhead=4,
        num_layers=2,
        dim_feedforward=128,
        dropout=0.0,
        max_seq_len=24,
    )


@pytest.fixture
def multiclass_model():
    return EHRTransformer(
        num_features=10,
        num_classes=3,
        d_model=64,
        nhead=4,
        num_layers=2,
        dim_feedforward=128,
        dropout=0.0,
        max_seq_len=24,
    )


def make_batch(batch_size: int, seq_len: int, num_features: int, pad_front: int = 0):
    """Generate a random batch with optional front-padding."""
    x = torch.randn(batch_size, seq_len, num_features)
    mask = torch.zeros(batch_size, seq_len, dtype=torch.bool)
    if pad_front > 0:
        mask[:, :pad_front] = True  # mark first pad_front steps as padding
    return x, mask


# ── Shape tests ────────────────────────────────────────────────────────────────

class TestEHRTransformerForwardShape:
    def test_binary_output_shape(self, default_model):
        x, mask = make_batch(batch_size=4, seq_len=16, num_features=10)
        logits = default_model(x, mask)
        assert logits.shape == (4, 1), f"Expected (4, 1), got {logits.shape}"

    def test_multiclass_output_shape(self, multiclass_model):
        x, mask = make_batch(batch_size=8, seq_len=12, num_features=10)
        logits = multiclass_model(x, mask)
        assert logits.shape == (8, 3), f"Expected (8, 3), got {logits.shape}"

    def test_batch_size_one(self, default_model):
        x, mask = make_batch(batch_size=1, seq_len=8, num_features=10)
        logits = default_model(x, mask)
        assert logits.shape == (1, 1)

    def test_max_seq_len(self, default_model):
        x, mask = make_batch(batch_size=2, seq_len=24, num_features=10)
        logits = default_model(x, mask)
        assert logits.shape == (2, 1)

    def test_short_sequence(self, default_model):
        x, mask = make_batch(batch_size=3, seq_len=1, num_features=10)
        logits = default_model(x, mask)
        assert logits.shape == (3, 1)

    def test_with_padding_mask(self, default_model):
        x, mask = make_batch(batch_size=4, seq_len=16, num_features=10, pad_front=4)
        logits = default_model(x, mask)
        assert logits.shape == (4, 1)

    def test_output_is_float_tensor(self, default_model):
        x, mask = make_batch(batch_size=2, seq_len=8, num_features=10)
        logits = default_model(x, mask)
        assert logits.dtype == torch.float32

    def test_no_nan_in_output(self, default_model):
        x, mask = make_batch(batch_size=4, seq_len=16, num_features=10)
        logits = default_model(x, mask)
        assert not torch.isnan(logits).any(), "NaN detected in logits"

    def test_no_inf_in_output(self, default_model):
        x, mask = make_batch(batch_size=4, seq_len=16, num_features=10)
        logits = default_model(x, mask)
        assert not torch.isinf(logits).any(), "Inf detected in logits"


# ── Gradient / training tests ─────────────────────────────────────────────────

class TestEHRTransformerTraining:
    def test_gradients_flow(self, default_model):
        x, mask = make_batch(batch_size=4, seq_len=12, num_features=10)
        labels = torch.randint(0, 2, (4, 1)).float()

        logits = default_model(x, mask)
        loss = torch.nn.functional.binary_cross_entropy_with_logits(logits, labels)
        loss.backward()

        for name, param in default_model.named_parameters():
            if param.requires_grad:
                assert param.grad is not None, f"No gradient for {name}"

    def test_different_inputs_different_outputs(self, default_model):
        default_model.eval()
        x1, mask = make_batch(batch_size=1, seq_len=10, num_features=10)
        x2 = torch.randn_like(x1)

        with torch.no_grad():
            out1 = default_model(x1, mask)
            out2 = default_model(x2, mask)

        assert not torch.allclose(out1, out2), "Different inputs produced identical outputs"

    def test_eval_mode_reproducible(self, default_model):
        default_model.eval()
        x, mask = make_batch(batch_size=2, seq_len=8, num_features=10)

        with torch.no_grad():
            out1 = default_model(x, mask)
            out2 = default_model(x, mask)

        assert torch.allclose(out1, out2), "Eval mode not reproducible"


# ── RiskPredictor tests ───────────────────────────────────────────────────────

class TestRiskPredictor:
    @pytest.fixture
    def predictor(self, default_model):
        feature_names = [f"feat_{i}" for i in range(10)]
        return RiskPredictor(default_model, feature_names=feature_names, device="cpu")

    def test_predict_returns_dict(self, predictor):
        patient_data = {
            "sequences": [
                {f"feat_{i}": float(i) * 0.1 for i in range(10)}
                for _ in range(6)
            ]
        }
        result = predictor.predict_proba(patient_data)
        assert isinstance(result, dict)

    def test_predict_values_in_range(self, predictor):
        patient_data = {
            "sequences": [
                {f"feat_{i}": float(i) * 0.1 for i in range(10)}
                for _ in range(4)
            ]
        }
        result = predictor.predict_proba(patient_data)
        for task, prob in result.items():
            assert 0.0 <= prob <= 1.0, f"{task}={prob} out of [0,1]"

    def test_predict_raises_on_empty_sequences(self, predictor):
        patient_data = {"sequences": []}
        with pytest.raises((ValueError, RuntimeError)):
            predictor.predict_proba(patient_data)
