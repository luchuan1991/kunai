# sol23. 无监督聚类 + 弱监督病理

## Purpose
Unsupervised clustering and weakly-supervised pathology analysis pipeline. Extracts deep learning features from pathology patch images using a pretrained CNN (ResNet50), then performs dimensionality reduction via t-SNE for cluster visualization.

## Tech Stack
- zkey_algo (ZkeyAI platform)
- PyTorch / MONAI
- pandas, numpy, matplotlib

## Workflow
1. **Feature Extraction** (`inference.py` Step 1): Walk pathology image directory, extract patch-level deep features using ResNet50 avgpool layer, compress features via PCA to 32 dims.
2. **Visualization** (`inference.py` Step 2): Load compressed features and cluster labels, run t-SNE dimensionality reduction and visualize cluster structure.

## Input / Output
- Input: Pathology patch images (`.jpg`) in `data_pattern` directory; cluster CSV from prior clustering step
- Output: `features/feature.csv`, `features/compress_features.csv`, `img/` visualization plots

## How to Run
```bash
python main.py infer
```
