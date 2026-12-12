from __future__ import annotations

import hashlib
import json
import math
import random
from pathlib import Path
from typing import Dict, List, Mapping, Optional, Sequence


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _case_key(patient_id: object) -> str:
    return "case_" + hashlib.sha256(str(patient_id).encode("utf-8")).hexdigest()[:10]


def _provenance_sha256(payload: Mapping[str, object]) -> str:
    serialized = json.dumps(
        dict(payload),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(serialized).hexdigest()


def _build_model(input_dim: int, hidden_dim: int):
    import torch

    class GatedAttentionMIL(torch.nn.Module):
        """Ilse-style gated attention pooling for one patient/slide bag."""

        def __init__(self) -> None:
            super().__init__()
            self.value = torch.nn.Sequential(
                torch.nn.Linear(input_dim, hidden_dim),
                torch.nn.Tanh(),
            )
            self.gate = torch.nn.Sequential(
                torch.nn.Linear(input_dim, hidden_dim),
                torch.nn.Sigmoid(),
            )
            self.attention = torch.nn.Linear(hidden_dim, 1, bias=False)
            self.classifier = torch.nn.Linear(input_dim, 1)

        def forward(self, instances):
            scores = self.attention(self.value(instances) * self.gate(instances)).squeeze(1)
            weights = torch.softmax(scores, dim=0)
            bag = torch.sum(weights.unsqueeze(1) * instances, dim=0)
            return self.classifier(bag).squeeze(0), weights, bag

    return GatedAttentionMIL()


def train_oof_attention_mil(
    bags: Mapping[str, object],
    labels: Mapping[str, int],
    coordinates: Mapping[str, object],
    output_dir: object,
    bag_provenance: Optional[Mapping[str, Mapping[str, object]]] = None,
    folds: int = 5,
    epochs: int = 24,
    hidden_dim: int = 128,
    learning_rate: float = 0.0005,
    weight_decay: float = 0.0001,
    seed: int = 2026,
    device: str = "auto",
) -> Dict[str, object]:
    """Fit patient-level OOF attention MIL without using held-out folds for tuning.

    The fold count, epoch count and optimizer are fixed before fitting.  Every
    exported prediction and attention weight comes from a model that did not
    train on that patient.  This function intentionally supports binary
    classification only; survival and multiclass MIL require separate losses
    and evidence contracts.
    """

    import numpy as np
    from sklearn.model_selection import StratifiedKFold

    patient_ids = sorted(str(value) for value in bags)
    if set(patient_ids) != {str(value) for value in labels}:
        raise ValueError("MIL bags and labels must contain the same patient IDs.")
    if len(patient_ids) < 6:
        raise ValueError("Attention MIL requires at least 6 patients.")
    if bag_provenance is None:
        raise ValueError("Attention MIL requires evidence-bound bag provenance.")
    if set(patient_ids) != {str(value) for value in bag_provenance}:
        raise ValueError(
            "MIL bags and provenance must contain the same patient IDs."
        )

    provenance_digests: Dict[str, str] = {}
    required_provenance = {
        "schema",
        "patientId",
        "patientGroupId",
        "splitUnit",
        "slidePath",
        "slideSha256",
        "embeddingPackagePath",
        "embeddingPackageSha256",
        "coordinatesSha256",
        "level",
        "levelSize",
        "targetMagnification",
        "tileSize",
        "backbone",
        "modelFingerprint",
        "modelAssetPath",
        "modelAssetSha256",
        "tileManifestSha256",
    }
    for patient_id in patient_ids:
        detail = bag_provenance.get(patient_id)
        if not isinstance(detail, Mapping):
            raise ValueError("Each MIL bag requires a provenance object.")
        if not required_provenance.issubset(detail):
            raise ValueError("MIL bag provenance is missing required evidence fields.")
        if str(detail.get("schema", "") or "") != (
            "huangsir.radiomics.pathology_tile_bag.v1"
        ):
            raise ValueError("MIL bag provenance schema is unsupported.")
        if str(detail.get("patientId", "") or "") != patient_id:
            raise ValueError("MIL bag provenance patient identity does not match.")
        if (
            str(detail.get("splitUnit", "") or "") != "patient"
            or str(detail.get("patientGroupId", "") or "") != patient_id
        ):
            raise ValueError("MIL bag provenance is not bound to the patient split unit.")
        for key in (
            "slidePath",
            "embeddingPackagePath",
            "backbone",
            "modelFingerprint",
            "modelAssetPath",
        ):
            if not str(detail.get(key, "") or "").strip():
                raise ValueError("MIL bag provenance contains an empty asset identity.")
        for key in (
            "slideSha256",
            "embeddingPackageSha256",
            "coordinatesSha256",
            "modelAssetSha256",
            "tileManifestSha256",
        ):
            value = str(detail.get(key, "") or "")
            if len(value) != 64 or any(
                character not in "0123456789abcdef" for character in value.lower()
            ):
                raise ValueError("MIL bag provenance contains an invalid SHA-256.")
        provenance_digests[patient_id] = _provenance_sha256(detail)

    matrices: Dict[str, object] = {}
    coordinate_arrays: Dict[str, object] = {}
    input_dim = 0
    for patient_id in patient_ids:
        matrix = np.asarray(bags[patient_id], dtype=np.float32)
        coords = np.asarray(coordinates.get(patient_id), dtype=np.int64)
        if matrix.ndim != 2 or matrix.shape[0] < 1 or matrix.shape[1] < 2:
            raise ValueError("Each MIL bag must be a non-empty 2D embedding matrix.")
        if not np.isfinite(matrix).all():
            raise ValueError("MIL embeddings contain NaN or Inf.")
        if coords.ndim != 2 or coords.shape != (matrix.shape[0], 2):
            raise ValueError("MIL coordinates must align one-to-one with patches.")
        if input_dim and int(matrix.shape[1]) != input_dim:
            raise ValueError("All MIL bags must use the same embedding dimension.")
        input_dim = int(matrix.shape[1])
        matrices[patient_id] = matrix
        coordinate_arrays[patient_id] = coords

    y = np.asarray([int(labels[patient_id]) for patient_id in patient_ids], dtype=int)
    if set(y.tolist()) != {0, 1}:
        raise ValueError("Attention MIL currently requires binary labels encoded as 0/1.")
    minimum_class = int(min(np.bincount(y)))
    fold_count = min(max(2, int(folds)), minimum_class)
    if fold_count < 2:
        raise ValueError("Each class needs at least 2 patients for OOF attention MIL.")
    epoch_count = max(1, int(epochs))
    hidden = max(8, min(int(hidden_dim), max(8, input_dim)))

    # Keep evidence and shape validation independent from the optional deep-
    # learning runtime.  Lightweight/CI installations can still fail closed on
    # malformed bags before a valid training request requires PyTorch.
    import torch

    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)
    requested = str(device or "auto").lower()
    if requested == "cuda" and not torch.cuda.is_available():
        raise ValueError("CUDA was requested for attention MIL but is unavailable.")
    runtime_device = torch.device(
        "cuda" if torch.cuda.is_available() and requested != "cpu" else "cpu"
    )

    destination = Path(str(output_dir))
    destination.mkdir(parents=True, exist_ok=True)
    splitter = StratifiedKFold(
        n_splits=fold_count,
        shuffle=True,
        random_state=int(seed),
    )
    predictions: List[Dict[str, object]] = []
    attention_rows: List[Dict[str, object]] = []
    checkpoints: List[Dict[str, object]] = []

    for fold_index, (train_index, test_index) in enumerate(
        splitter.split(np.zeros(len(y)), y),
        1,
    ):
        train_ids = [patient_ids[int(index)] for index in train_index]
        test_ids = [patient_ids[int(index)] for index in test_index]
        training_instances = np.concatenate(
            [np.asarray(matrices[patient_id], dtype=np.float32) for patient_id in train_ids],
            axis=0,
        )
        mean = training_instances.mean(axis=0, dtype=np.float64).astype(np.float32)
        std = training_instances.std(axis=0, dtype=np.float64).astype(np.float32)
        std = np.where(std > 1e-6, std, 1.0).astype(np.float32)

        torch.manual_seed(seed + fold_index)
        model = _build_model(input_dim, hidden).to(runtime_device)
        positives = float(sum(int(labels[patient_id]) for patient_id in train_ids))
        negatives = float(len(train_ids) - positives)
        positive_weight = negatives / max(positives, 1.0)
        criterion = torch.nn.BCEWithLogitsLoss(
            pos_weight=torch.tensor([positive_weight], dtype=torch.float32, device=runtime_device)
        )
        optimizer = torch.optim.AdamW(
            model.parameters(),
            lr=float(learning_rate),
            weight_decay=float(weight_decay),
        )
        rng = random.Random(seed + fold_index)
        losses: List[float] = []
        model.train()
        for _epoch in range(epoch_count):
            order = list(train_ids)
            rng.shuffle(order)
            epoch_losses = []
            for patient_id in order:
                normalized = (
                    np.asarray(matrices[patient_id], dtype=np.float32) - mean
                ) / std
                instances = torch.from_numpy(normalized).to(runtime_device)
                target = torch.tensor(
                    [float(labels[patient_id])],
                    dtype=torch.float32,
                    device=runtime_device,
                )
                optimizer.zero_grad()
                logit, _weights, _bag = model(instances)
                loss = criterion(logit.reshape(1), target)
                if not bool(torch.isfinite(loss).item()):
                    raise ValueError("Attention MIL produced a non-finite training loss.")
                loss.backward()
                torch.nn.utils.clip_grad_norm_(model.parameters(), max_norm=5.0)
                optimizer.step()
                epoch_losses.append(float(loss.detach().cpu().item()))
            losses.append(float(sum(epoch_losses) / max(1, len(epoch_losses))))

        checkpoint_path = destination / ("fold_%02d.pt" % fold_index)
        torch.save(
            {
                "schema": "huangsir.radiomics.attention_mil_checkpoint.v1",
                "fold": fold_index,
                "inputDimension": input_dim,
                "hiddenDimension": hidden,
                "epochs": epoch_count,
                "seed": int(seed + fold_index),
                "trainingPatients": [_case_key(value) for value in train_ids],
                "heldOutPatients": [_case_key(value) for value in test_ids],
                "bagProvenanceSchema": (
                    "huangsir.radiomics.pathology_tile_bag.v1"
                ),
                "trainingBagProvenance": [
                    {
                        "caseKey": _case_key(value),
                        "sha256": provenance_digests[value],
                    }
                    for value in train_ids
                ],
                "heldOutBagProvenance": [
                    {
                        "caseKey": _case_key(value),
                        "sha256": provenance_digests[value],
                    }
                    for value in test_ids
                ],
                "standardizationMean": mean,
                "standardizationStd": std,
                "stateDict": model.state_dict(),
            },
            str(checkpoint_path),
        )
        checkpoint_sha = _sha256(checkpoint_path)
        checkpoints.append(
            {
                "fold": fold_index,
                "path": str(checkpoint_path),
                "sha256": checkpoint_sha,
                "trainingPatients": len(train_ids),
                "heldOutPatients": len(test_ids),
                "finalLoss": losses[-1] if losses else None,
            }
        )

        model.eval()
        with torch.no_grad():
            for patient_id in test_ids:
                normalized = (
                    np.asarray(matrices[patient_id], dtype=np.float32) - mean
                ) / std
                instances = torch.from_numpy(normalized).to(runtime_device)
                logit, weights, bag = model(instances)
                probability = float(torch.sigmoid(logit).detach().cpu().item())
                weight_values = weights.detach().cpu().numpy().astype(float)
                bag_values = bag.detach().cpu().numpy().astype(float)
                if not math.isclose(float(weight_values.sum()), 1.0, rel_tol=1e-5, abs_tol=1e-5):
                    raise ValueError("Attention weights do not sum to one.")
                predictions.append(
                    {
                        "ID": patient_id,
                        "caseKey": _case_key(patient_id),
                        "fold": fold_index,
                        "targetBinary": int(labels[patient_id]),
                        "score": probability,
                        "scoreRole": "positive_probability",
                        "split": "oof",
                        "predictionSource": "held_out_attention_mil",
                        "checkpointSha256": checkpoint_sha,
                        "bagProvenanceSha256": provenance_digests[patient_id],
                    }
                )
                coords = np.asarray(coordinate_arrays[patient_id], dtype=np.int64)
                for patch_index, (coordinate, attention) in enumerate(
                    zip(coords, weight_values)
                ):
                    attention_rows.append(
                        {
                            "ID": patient_id,
                            "caseKey": _case_key(patient_id),
                            "fold": fold_index,
                            "patchIndex": int(patch_index),
                            "x": int(coordinate[0]),
                            "y": int(coordinate[1]),
                            "attention": float(attention),
                            "prediction": probability,
                            "targetBinary": int(labels[patient_id]),
                            "checkpointSha256": checkpoint_sha,
                            "bagProvenanceSha256": provenance_digests[
                                patient_id
                            ],
                        }
                    )

    if len(predictions) != len(patient_ids):
        raise ValueError("OOF attention MIL did not return exactly one prediction per patient.")
    return {
        "schema": "huangsir.radiomics.attention_mil_oof.v1",
        "status": "completed",
        "patients": len(patient_ids),
        "folds": fold_count,
        "epochs": epoch_count,
        "inputDimension": input_dim,
        "hiddenDimension": hidden,
        "device": str(runtime_device),
        "seed": int(seed),
        "predictionRole": "held_out_or_oof_only",
        "attentionRole": "learned_mil_attention_not_causal",
        "bagProvenanceSchema": "huangsir.radiomics.pathology_tile_bag.v1",
        "predictions": predictions,
        "attention": attention_rows,
        "checkpoints": checkpoints,
    }


__all__ = ["train_oof_attention_mil"]
