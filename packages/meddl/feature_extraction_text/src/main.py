"""
Main entry point for the EHR disease prediction pipeline.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from utils import get_logger

logger = get_logger(__name__)


def mode_train(args: argparse.Namespace) -> None:
    import yaml
    from data_loader import EHRDataset
    from model import EHRTransformer
    from torch.utils.data import DataLoader
    from trainer import train

    with open(args.train_config) as fh:
        cfg = yaml.safe_load(fh)
    with open(args.model_config) as fh:
        model_cfg = yaml.safe_load(fh)

    train_ds = EHRDataset(
        args.train_data,
        max_seq_len=model_cfg.get("max_seq_len", 48),
        label_col=args.label_col,
    )
    val_ds = EHRDataset(
        args.val_data,
        max_seq_len=model_cfg.get("max_seq_len", 48),
        label_col=args.label_col,
        feature_cols=train_ds.feature_cols,
        normalize=True,
    )

    train_loader = DataLoader(
        train_ds,
        batch_size=cfg.get("batch_size", 64),
        shuffle=True,
        num_workers=cfg.get("num_workers", 4),
        collate_fn=EHRDataset.collate_fn,
    )
    val_loader = DataLoader(
        val_ds,
        batch_size=cfg.get("batch_size", 64),
        shuffle=False,
        num_workers=cfg.get("num_workers", 4),
        collate_fn=EHRDataset.collate_fn,
    )

    model = EHRTransformer(
        num_features=train_ds.num_features,
        num_classes=model_cfg.get("num_classes", 1),
        d_model=model_cfg.get("d_model", 128),
        nhead=model_cfg.get("nhead", 8),
        num_layers=model_cfg.get("num_layers", 4),
        dim_feedforward=model_cfg.get("dim_feedforward", 512),
        dropout=model_cfg.get("dropout", 0.1),
        max_seq_len=model_cfg.get("max_seq_len", 48),
    )

    logger.info(
        "Model: %d params",
        sum(p.numel() for p in model.parameters() if p.requires_grad),
    )
    train(model, train_loader, val_loader, cfg)


def mode_eval(args: argparse.Namespace) -> None:
    import torch
    import yaml
    from data_loader import EHRDataset
    from model import EHRTransformer
    from torch.utils.data import DataLoader
    from trainer import evaluate

    with open(args.model_config) as fh:
        model_cfg = yaml.safe_load(fh)

    ds = EHRDataset(
        args.data,
        max_seq_len=model_cfg.get("max_seq_len", 48),
        label_col=args.label_col,
    )
    loader = DataLoader(
        ds,
        batch_size=args.batch_size,
        shuffle=False,
        collate_fn=EHRDataset.collate_fn,
    )

    model = EHRTransformer(
        num_features=ds.num_features,
        num_classes=model_cfg.get("num_classes", 1),
        d_model=model_cfg.get("d_model", 128),
        nhead=model_cfg.get("nhead", 8),
        num_layers=model_cfg.get("num_layers", 4),
        dim_feedforward=model_cfg.get("dim_feedforward", 512),
        max_seq_len=model_cfg.get("max_seq_len", 48),
    )
    state = torch.load(args.checkpoint, map_location="cpu")
    model.load_state_dict(state)

    metrics = evaluate(model, loader, device=args.device)
    print(json.dumps(metrics, indent=2))


def mode_predict(args: argparse.Namespace) -> None:
    import torch
    import yaml
    from model import EHRTransformer, RiskPredictor

    with open(args.model_config) as fh:
        model_cfg = yaml.safe_load(fh)

    with open(args.patient_json) as fh:
        patient_data = json.load(fh)

    feature_names = model_cfg.get("feature_names", None)
    num_features = model_cfg.get("num_features", len(feature_names) if feature_names else 20)

    model = EHRTransformer(
        num_features=num_features,
        num_classes=model_cfg.get("num_classes", 1),
        d_model=model_cfg.get("d_model", 128),
        nhead=model_cfg.get("nhead", 8),
        num_layers=model_cfg.get("num_layers", 4),
        dim_feedforward=model_cfg.get("dim_feedforward", 512),
        max_seq_len=model_cfg.get("max_seq_len", 48),
    )
    state = torch.load(args.checkpoint, map_location="cpu")
    model.load_state_dict(state)

    predictor = RiskPredictor(model, feature_names=feature_names, device=args.device)
    results = predictor.predict_proba(patient_data)
    print(json.dumps(results, indent=2))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="EHR Disease Prediction Pipeline",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    sub = parser.add_subparsers(dest="mode", required=True)

    # --- train ---
    p_train = sub.add_parser("train", help="Train EHRTransformer")
    p_train.add_argument("--train_data", required=True, help="Training data file (parquet/csv)")
    p_train.add_argument("--val_data", required=True, help="Validation data file")
    p_train.add_argument("--label_col", default="label", help="Label column name")
    p_train.add_argument(
        "--model_config", default="configs/model_config.yaml"
    )
    p_train.add_argument(
        "--train_config", default="configs/train_config.yaml"
    )

    # --- eval ---
    p_eval = sub.add_parser("eval", help="Evaluate on a dataset")
    p_eval.add_argument("data", help="Data file (parquet/csv)")
    p_eval.add_argument("--checkpoint", required=True, help="Model checkpoint .pt file")
    p_eval.add_argument("--label_col", default="label")
    p_eval.add_argument("--batch_size", type=int, default=64)
    p_eval.add_argument("--device", default="cpu")
    p_eval.add_argument("--model_config", default="configs/model_config.yaml")

    # --- predict ---
    p_predict = sub.add_parser("predict", help="Predict risk for a single patient JSON")
    p_predict.add_argument("patient_json", help="Patient data JSON file")
    p_predict.add_argument("--checkpoint", required=True, help="Model checkpoint .pt file")
    p_predict.add_argument("--device", default="cpu")
    p_predict.add_argument("--model_config", default="configs/model_config.yaml")

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    if args.mode == "train":
        mode_train(args)
    elif args.mode == "eval":
        mode_eval(args)
    elif args.mode == "predict":
        mode_predict(args)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
