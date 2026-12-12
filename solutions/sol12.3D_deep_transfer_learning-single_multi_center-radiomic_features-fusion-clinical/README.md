# sol12: 3D Deep Learning + Radiomics + Clinical Fusion

## Purpose

This solution implements a 3D deep learning pipeline for volumetric medical image classification, combined with traditional radiomics and clinical data. It uses 3D CNN models (e.g., 3D ResNet) with configurable ROI size, Grad-CAM for 3D visualization, and deep feature extraction from volumetric feature maps.

## Workflow

1. **data** — Split label CSV into train/val/test sets and generate DL list files.
2. **train** — Train 3D CNN models (Step 1) and traditional radiomics pipeline (Steps 4-5).
3. **infer** — 3D Grad-CAM slice visualization (Step 2) and 3D deep feature extraction (Step 2 alt).
4. **eval** — Clinical baseline (Step 6), clinical models (Step 7), metric summary with Nomogram (Step 8).

## Input

- `config.yaml`: `radio_dir`, `label_file`, `task_column`, `data_root`, `model_name`, `save_dir`, `roi_size`, `ml_models`, `fusion_models`, `sel_model`, `subsets`
- 3D NIfTI images and masks
- Label CSV with `ID`, `label`, `group` columns
- Clinical data CSV

## Output

- `split_info/`: Split CSVs and list TXT files
- `features/`: Radiomics CSVs and `dl3d_features.csv`
- `models/`: Trained model PKL files
- `results/`: Prediction CSVs, `metrics.csv`
- `img/`: ROC curves, Grad-CAM PNG slices, confusion matrices, nomogram

## How to Run

```bash
python main.py --mode data
python main.py --mode train
python main.py --mode infer
python main.py --mode eval
```
