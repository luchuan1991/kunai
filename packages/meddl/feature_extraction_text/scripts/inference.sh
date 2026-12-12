#!/bin/bash
set -e

INPUT_DIR=${1:-data/raw/tongues}
OUTPUT_CSV=${2:-data/processed/results.csv}

echo "Analyzing tongue images in: $INPUT_DIR"
DASHSCOPE_API_KEY=$DASHSCOPE_API_KEY python src/main.py \
    --input_dir "$INPUT_DIR" \
    --output_csv "$OUTPUT_CSV"
