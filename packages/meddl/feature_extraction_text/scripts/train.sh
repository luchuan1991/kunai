#!/usr/bin/env bash
# Train EHR disease prediction model
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"

TRAIN_DATA="${1:-data/train.parquet}"
VAL_DATA="${2:-data/val.parquet}"
MODEL_CONFIG="${3:-configs/model_config.yaml}"
TRAIN_CONFIG="${4:-configs/train_config.yaml}"

echo "[INFO] Starting EHR disease prediction training..."
echo "[INFO] Train data: $TRAIN_DATA"
echo "[INFO] Val data:   $VAL_DATA"

python "$PROJECT_DIR/src/main.py" train \
    --train_data "$TRAIN_DATA" \
    --val_data "$VAL_DATA" \
    --model_config "$MODEL_CONFIG" \
    --train_config "$TRAIN_CONFIG"

echo "[INFO] Training complete."
