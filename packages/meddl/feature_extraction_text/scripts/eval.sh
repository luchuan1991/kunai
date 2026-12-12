#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"

MODEL_CONFIG="${MODEL_CONFIG:-$PROJECT_DIR/configs/model_config.yaml}"
TRAIN_CONFIG="${TRAIN_CONFIG:-$PROJECT_DIR/configs/train_config.yaml}"
WITH_RAG="${WITH_RAG:-0}"

cd "$PROJECT_DIR"

EXTRA_ARGS=""
if [ "$WITH_RAG" = "1" ]; then
  EXTRA_ARGS="--with-rag"
fi

echo "Starting MedQA evaluation..."
echo "  model_config : $MODEL_CONFIG"
echo "  train_config : $TRAIN_CONFIG"
echo "  with_rag     : $WITH_RAG"
echo ""

python src/main.py \
  --mode eval \
  --model-config "$MODEL_CONFIG" \
  --train-config "$TRAIN_CONFIG" \
  $EXTRA_ARGS

echo "Evaluation complete."
