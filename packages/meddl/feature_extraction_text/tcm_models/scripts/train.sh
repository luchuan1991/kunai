#!/bin/bash
set -e
CONFIG=${1:-configs/train_config.yaml}
MODEL_CONFIG=${2:-configs/model_config.yaml}
echo "Starting TCM-BERT training..."
python src/main.py --mode train --config "$CONFIG" --model_config "$MODEL_CONFIG"
