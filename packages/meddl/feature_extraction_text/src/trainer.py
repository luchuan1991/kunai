"""
Training and evaluation routines for EHR disease prediction.
"""

from __future__ import annotations

import logging
import os
from typing import Any

import torch
import torch.nn as nn
from torch.optim import AdamW
from torch.optim.lr_scheduler import CosineAnnealingLR
from torch.utils.data import DataLoader

logger = logging.getLogger(__name__)


def train(
    model: nn.Module,
    train_loader: DataLoader,
    val_loader: DataLoader,
    cfg: dict[str, Any],
) -> None:
    """
    Train the EHRTransformer for binary classification.

    Args:
        model: EHRTransformer instance
        train_loader: Training DataLoader (yields feature, mask, label)
        val_loader: Validation DataLoader
        cfg: Config dict with keys: lr, epochs, device, weight_decay,
             gradient_clip, output_dir, pos_weight
    """
    device = torch.device(cfg.get("device", "cpu"))
    model = model.to(device)

    # Handle class imbalance via positive weight
    pos_weight = cfg.get("pos_weight", None)
    if pos_weight is not None:
        pw = torch.tensor([pos_weight], dtype=torch.float32, device=device)
        loss_fn = nn.BCEWithLogitsLoss(pos_weight=pw)
    else:
        loss_fn = nn.BCEWithLogitsLoss()

    optimizer = AdamW(
        model.parameters(),
        lr=cfg.get("lr", 1e-4),
        weight_decay=cfg.get("weight_decay", 1e-5),
    )
    scheduler = CosineAnnealingLR(
        optimizer,
        T_max=cfg.get("epochs", 20),
        eta_min=cfg.get("lr_min", 1e-6),
    )

    best_auroc = 0.0
    output_dir = cfg.get("output_dir", "checkpoints/ehr")
    os.makedirs(output_dir, exist_ok=True)

    for epoch in range(1, cfg.get("epochs", 20) + 1):
        model.train()
        total_loss = 0.0

        for step, (features, masks, labels) in enumerate(train_loader):
            features = features.to(device)
            masks = masks.to(device)
            labels = labels.to(device)

            logits = model(features, masks).squeeze(-1)  # [B]
            loss = loss_fn(logits, labels)

            optimizer.zero_grad()
            loss.backward()
            nn.utils.clip_grad_norm_(
                model.parameters(), cfg.get("gradient_clip", 1.0)
            )
            optimizer.step()
            total_loss += loss.item()

            if (step + 1) % cfg.get("log_every_n_steps", 20) == 0:
                logger.info(
                    "Epoch %d/%d  Step %d  loss=%.4f",
                    epoch,
                    cfg.get("epochs", 20),
                    step + 1,
                    loss.item(),
                )

        scheduler.step()
        avg_loss = total_loss / max(len(train_loader), 1)
        val_metrics = evaluate(model, val_loader, device=str(device))

        logger.info(
            "Epoch %d — loss: %.4f | auroc: %.4f | auprc: %.4f",
            epoch,
            avg_loss,
            val_metrics["auroc"],
            val_metrics["auprc"],
        )

        if val_metrics["auroc"] > best_auroc:
            best_auroc = val_metrics["auroc"]
            save_path = os.path.join(output_dir, "best_model.pt")
            torch.save(model.state_dict(), save_path)
            logger.info(
                "Saved best model (auroc=%.4f) to %s", best_auroc, save_path
            )


def evaluate(
    model: nn.Module,
    loader: DataLoader,
    device: str = "cpu",
) -> dict[str, float]:
    """
    Evaluate the EHR model on a dataset.

    Returns:
        dict with keys: auroc, auprc, threshold_optimal_f1, optimal_f1,
                        precision_at_optimal, recall_at_optimal, num_samples
    """
    from utils import compute_auprc, compute_auroc

    _device = torch.device(device)
    model.eval()

    all_probs: list = []
    all_labels: list = []

    with torch.no_grad():
        for features, masks, labels in loader:
            features = features.to(_device)
            masks = masks.to(_device)

            logits = model(features, masks).squeeze(-1)  # [B]
            probs = torch.sigmoid(logits).cpu().numpy()
            all_probs.extend(probs.tolist())
            all_labels.extend(labels.numpy().tolist())

    import numpy as np
    from sklearn.metrics import f1_score, precision_score, recall_score  # type: ignore

    probs_arr = np.array(all_probs)
    labels_arr = np.array(all_labels)

    auroc = compute_auroc(labels_arr, probs_arr)
    auprc = compute_auprc(labels_arr, probs_arr)

    # Find threshold that maximises F1
    thresholds = np.linspace(0.1, 0.9, 81)
    best_f1, best_thresh = 0.0, 0.5
    for thresh in thresholds:
        preds = (probs_arr >= thresh).astype(int)
        f1 = float(f1_score(labels_arr, preds, zero_division=0))
        if f1 > best_f1:
            best_f1 = f1
            best_thresh = float(thresh)

    preds_opt = (probs_arr >= best_thresh).astype(int)
    metrics = {
        "auroc": auroc,
        "auprc": auprc,
        "threshold_optimal_f1": best_thresh,
        "optimal_f1": best_f1,
        "precision_at_optimal": float(precision_score(labels_arr, preds_opt, zero_division=0)),
        "recall_at_optimal": float(recall_score(labels_arr, preds_opt, zero_division=0)),
        "num_samples": len(all_labels),
    }
    logger.info("Evaluation: %s", metrics)
    return metrics
