#!/usr/bin/env python3
"""
Single-patient risk prediction inference script.

Usage:
    python scripts/inference.py patient.json --checkpoint checkpoints/ehr/best_model.pt

Patient JSON format:
    {
      "sequences": [
        {"heart_rate": 80, "sbp": 120, "dbp": 80, ...},  // timestep 0
        {"heart_rate": 85, "sbp": 118, "dbp": 78, ...},  // timestep 1
        ...
      ]
    }
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from utils import get_logger

logger = get_logger(__name__)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Single-patient EHR risk prediction",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument(
        "patient_json",
        type=str,
        help="Path to patient JSON file with 'sequences' key",
    )
    parser.add_argument(
        "--checkpoint",
        required=True,
        type=str,
        help="Path to trained model checkpoint (.pt)",
    )
    parser.add_argument(
        "--model_config",
        default="configs/model_config.yaml",
        help="Path to model config YAML",
    )
    parser.add_argument(
        "--device",
        default="cpu",
        help="Inference device (cpu/cuda)",
    )
    parser.add_argument(
        "--output",
        type=str,
        default=None,
        help="Optional output JSON file path",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    patient_path = Path(args.patient_json)
    if not patient_path.exists():
        logger.error("Patient file not found: %s", args.patient_json)
        sys.exit(1)

    checkpoint_path = Path(args.checkpoint)
    if not checkpoint_path.exists():
        logger.error("Checkpoint not found: %s", args.checkpoint)
        sys.exit(1)

    import torch
    import yaml
    from model import EHRTransformer, RiskPredictor

    with open(args.model_config) as fh:
        model_cfg = yaml.safe_load(fh)

    with open(args.patient_json) as fh:
        patient_data = json.load(fh)

    feature_names = model_cfg.get("feature_names", None)
    num_features = (
        len(feature_names)
        if feature_names
        else model_cfg.get("num_features", 20)
    )

    model = EHRTransformer(
        num_features=num_features,
        num_classes=model_cfg.get("num_classes", 1),
        d_model=model_cfg.get("d_model", 128),
        nhead=model_cfg.get("nhead", 8),
        num_layers=model_cfg.get("num_layers", 4),
        dim_feedforward=model_cfg.get("dim_feedforward", 512),
        dropout=0.0,
        max_seq_len=model_cfg.get("max_seq_len", 48),
    )

    state = torch.load(args.checkpoint, map_location="cpu")
    model.load_state_dict(state)
    logger.info("Loaded checkpoint from %s", args.checkpoint)

    predictor = RiskPredictor(
        model,
        feature_names=feature_names,
        device=args.device,
    )

    logger.info(
        "Running prediction for patient with %d timesteps...",
        len(patient_data.get("sequences", [])),
    )
    risk_probs = predictor.predict_proba(patient_data)

    print("\n=== Risk Prediction Results ===")
    for task, prob in risk_probs.items():
        bar = "#" * int(prob * 30)
        print(f"  {task:<28} {prob:.4f}  [{bar:<30}]")

    if args.output:
        output_path = Path(args.output)
        output_path.write_text(
            json.dumps(risk_probs, indent=2), encoding="utf-8"
        )
        logger.info("Saved results to %s", args.output)


if __name__ == "__main__":
    main()
