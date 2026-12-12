"""
Transformer-based model for EHR time-series disease prediction.
"""

from __future__ import annotations

import logging
import math

import torch
import torch.nn as nn

logger = logging.getLogger(__name__)


class PositionalEncoding(nn.Module):
    """Sinusoidal positional encoding for transformer input."""

    def __init__(self, d_model: int, max_len: int = 512, dropout: float = 0.1) -> None:
        super().__init__()
        self.dropout = nn.Dropout(p=dropout)

        pe = torch.zeros(max_len, d_model)
        position = torch.arange(0, max_len, dtype=torch.float).unsqueeze(1)
        div_term = torch.exp(
            torch.arange(0, d_model, 2, dtype=torch.float) * (-math.log(10000.0) / d_model)
        )
        pe[:, 0::2] = torch.sin(position * div_term)
        pe[:, 1::2] = torch.cos(position * div_term)
        pe = pe.unsqueeze(0)  # [1, max_len, d_model]
        self.register_buffer("pe", pe)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        # x: [B, T, d_model]
        x = x + self.pe[:, : x.size(1), :]
        return self.dropout(x)


class EHRTransformer(nn.Module):
    """
    Transformer encoder for irregular time-series EHR data.

    Handles variable-length sequences with masking for padded timesteps.
    Supports binary or multi-class classification.
    """

    def __init__(
        self,
        num_features: int,
        num_classes: int = 1,
        d_model: int = 128,
        nhead: int = 8,
        num_layers: int = 4,
        dim_feedforward: int = 512,
        dropout: float = 0.1,
        max_seq_len: int = 512,
    ) -> None:
        super().__init__()
        self.num_features = num_features
        self.d_model = d_model

        # Project input features to d_model dimension
        self.input_proj = nn.Sequential(
            nn.Linear(num_features, d_model),
            nn.LayerNorm(d_model),
            nn.ReLU(),
        )

        self.pos_enc = PositionalEncoding(d_model, max_len=max_seq_len, dropout=dropout)

        encoder_layer = nn.TransformerEncoderLayer(
            d_model=d_model,
            nhead=nhead,
            dim_feedforward=dim_feedforward,
            dropout=dropout,
            batch_first=True,
            norm_first=True,  # Pre-LN for training stability
        )
        self.transformer = nn.TransformerEncoder(
            encoder_layer,
            num_layers=num_layers,
            norm=nn.LayerNorm(d_model),
        )

        # Classification head
        self.classifier = nn.Sequential(
            nn.Linear(d_model, d_model // 2),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(d_model // 2, num_classes),
        )

    def forward(self, x: torch.Tensor, mask: torch.Tensor) -> torch.Tensor:
        """
        Forward pass.

        Args:
            x: Feature tensor of shape [B, T, F]
            mask: Boolean padding mask [B, T], True = padded (ignored) position

        Returns:
            Logits tensor of shape [B, num_classes]
        """
        # Project features
        x = self.input_proj(x)  # [B, T, d_model]
        x = self.pos_enc(x)

        # Transformer encoder with key_padding_mask
        encoded = self.transformer(x, src_key_padding_mask=mask)  # [B, T, d_model]

        # Mean-pool over non-padded timesteps
        # Invert mask: True = valid
        valid_mask = (~mask).float().unsqueeze(-1)  # [B, T, 1]
        pooled = (encoded * valid_mask).sum(dim=1) / valid_mask.sum(dim=1).clamp(min=1)

        logits = self.classifier(pooled)  # [B, num_classes]
        return logits


class RiskPredictor:
    """
    High-level wrapper around EHRTransformer for clinical risk prediction.

    Supports multiple risk targets (readmission, mortality, etc.).
    """

    RISK_TASKS = ["readmission_30d", "in_hospital_mortality", "icu_stay_prolonged"]

    def __init__(
        self,
        model: EHRTransformer,
        feature_names: list[str] | None = None,
        device: str | None = None,
        thresholds: dict[str, float] | None = None,
    ) -> None:
        self.model = model
        self.feature_names = feature_names
        self.device = torch.device(device or ("cuda" if torch.cuda.is_available() else "cpu"))
        self.model.to(self.device)
        self.model.eval()
        self.thresholds = thresholds or {task: 0.5 for task in self.RISK_TASKS}

    def _prepare_tensor(self, patient_data: dict) -> tuple:
        """Convert patient data dict to (feature_tensor, mask_tensor)."""
        import numpy as np

        sequences = patient_data.get("sequences", [])
        if not sequences:
            raise ValueError("patient_data must contain 'sequences' key with time-step records")

        # Build feature matrix from list of dicts
        rows = []
        for step in sequences:
            if self.feature_names:
                row = [float(step.get(f, 0.0)) for f in self.feature_names]
            else:
                row = [float(v) for v in step.values()]
            rows.append(row)

        arr = np.array(rows, dtype=np.float32)  # [T, F]
        x = torch.tensor(arr).unsqueeze(0).to(self.device)  # [1, T, F]
        mask = torch.zeros(1, x.size(1), dtype=torch.bool).to(self.device)  # [1, T] all valid
        return x, mask

    def predict_proba(self, patient_data: dict) -> dict[str, float]:
        """
        Predict risk probabilities for a single patient.

        Args:
            patient_data: Dict with key 'sequences': list of timestep feature dicts

        Returns:
            Dict mapping risk task name to probability (0–1)
        """
        x, mask = self._prepare_tensor(patient_data)

        with torch.no_grad():
            logits = self.model(x, mask)  # [1, num_classes]
            probs = torch.sigmoid(logits).squeeze(0).cpu().numpy()

        results: dict[str, float] = {}
        for i, task in enumerate(self.RISK_TASKS[: logits.size(-1)]):
            p = float(probs[i]) if logits.size(-1) > 1 else float(probs[0])
            results[task] = round(p, 4)

        logger.debug("Risk predictions for patient: %s", results)
        return results
