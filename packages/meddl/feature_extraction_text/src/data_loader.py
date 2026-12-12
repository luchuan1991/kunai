"""
Data loaders for MIMIC-style EHR time-series data.
"""

from __future__ import annotations

import logging
from pathlib import Path

import numpy as np
import torch
from torch.utils.data import Dataset

logger = logging.getLogger(__name__)


class EHRDataset(Dataset):
    """
    Dataset for MIMIC-style time-series EHR data.

    Supports parquet and CSV input. Expects columns:
        subject_id, charttime, feature1, feature2, ..., label

    Handles:
    - Fixed-length truncation and zero-padding
    - Boolean padding masks (True = padded)
    - Multiple feature columns inferred automatically
    """

    RESERVED_COLS = {"subject_id", "charttime", "label", "hadm_id", "stay_id"}

    def __init__(
        self,
        data_path: str,
        max_seq_len: int = 48,
        label_col: str = "label",
        id_col: str = "subject_id",
        time_col: str = "charttime",
        feature_cols: list[str] | None = None,
        normalize: bool = True,
    ) -> None:
        self.max_seq_len = max_seq_len
        self.label_col = label_col
        self.id_col = id_col
        self.time_col = time_col
        self.normalize = normalize

        data_path = Path(data_path)
        if not data_path.exists():
            raise FileNotFoundError(f"Data file not found: {data_path}")

        import pandas as pd

        if data_path.suffix == ".parquet":
            df = pd.read_parquet(data_path)
        elif data_path.suffix in {".csv", ".tsv"}:
            sep = "\t" if data_path.suffix == ".tsv" else ","
            df = pd.read_csv(data_path, sep=sep)
        else:
            raise ValueError(f"Unsupported file format: {data_path.suffix}")

        logger.info("Loaded %d rows from %s", len(df), data_path)

        # Determine feature columns
        if feature_cols is not None:
            self.feature_cols = feature_cols
        else:
            self.feature_cols = [
                c
                for c in df.columns
                if c not in self.RESERVED_COLS
                and c != label_col
                and c != id_col
                and c != time_col
            ]
        logger.info("Feature columns (%d): %s", len(self.feature_cols), self.feature_cols)

        # Sort by subject and time
        if time_col in df.columns:
            df = df.sort_values([id_col, time_col])

        # Compute normalization stats
        if normalize:
            self._mean = df[self.feature_cols].mean().values.astype(np.float32)
            self._std = df[self.feature_cols].std().fillna(1.0).values.astype(np.float32)
            self._std[self._std == 0] = 1.0
        else:
            self._mean = np.zeros(len(self.feature_cols), dtype=np.float32)
            self._std = np.ones(len(self.feature_cols), dtype=np.float32)

        # Group by patient
        self.samples: list[tuple[np.ndarray, int]] = []
        for subject_id, group in df.groupby(id_col):
            feats = group[self.feature_cols].values.astype(np.float32)
            label = int(group[label_col].iloc[-1])  # use last row's label
            self.samples.append((feats, label))

        logger.info("Total patients: %d", len(self.samples))

    @property
    def num_features(self) -> int:
        return len(self.feature_cols)

    def __len__(self) -> int:
        return len(self.samples)

    def __getitem__(self, idx: int) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
        """
        Returns:
            feature_tensor: [max_seq_len, num_features]
            mask_tensor:    [max_seq_len]  True = padded timestep
            label:          scalar tensor
        """
        feats, label = self.samples[idx]

        # Normalize
        feats = (feats - self._mean) / self._std

        T, F = feats.shape
        seq_len = min(T, self.max_seq_len)

        # Truncate (take last seq_len timesteps — most recent)
        feats = feats[-seq_len:]

        # Pad to max_seq_len
        pad_len = self.max_seq_len - seq_len
        if pad_len > 0:
            padding = np.zeros((pad_len, F), dtype=np.float32)
            feats = np.concatenate([padding, feats], axis=0)

        feature_tensor = torch.tensor(feats, dtype=torch.float32)

        # mask: True where padded (front)
        mask = torch.zeros(self.max_seq_len, dtype=torch.bool)
        if pad_len > 0:
            mask[:pad_len] = True

        label_tensor = torch.tensor(label, dtype=torch.float32)

        return feature_tensor, mask, label_tensor

    @staticmethod
    def collate_fn(
        batch: list[tuple[torch.Tensor, torch.Tensor, torch.Tensor]],
    ) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
        features = torch.stack([item[0] for item in batch])
        masks = torch.stack([item[1] for item in batch])
        labels = torch.stack([item[2] for item in batch])
        return features, masks, labels
