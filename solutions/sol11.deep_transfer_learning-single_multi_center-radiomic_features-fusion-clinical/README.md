# sol11: 2D Deep Learning + Radiomics + Clinical Fusion

## Purpose

This solution combines 2D deep learning (transfer learning), traditional radiomics, and clinical data for binary classification. It supports training DL models, extracting deep features, building radiomics models, fusing DL+Rad features, and integrating clinical data via Nomogram.

## Workflow

1. **data** — Split label CSV into train/val/test sets and generate DL training list files.
2. **train** — Train 2D CNN models (Step 1), extract traditional radiomics features (Step 4), and build combined DL+Rad models (Step 5).
3. **infer** — Grad-CAM visualization (Step 2) and deep feature extraction from avgpool layer (Step 3).
4. **eval** — Clinical baseline statistics (Step 6), clinical ML models (Step 7), and full metric summary with Nomogram (Step 8).

## Input

- `config.yaml`: `radio_dir`, `label_file`, `task_column`, `dataset_column`, `clinic_file`, `data_root`, `model_name`, `save_dir`, `ml_models`, `fusion_models`, `sel_model`, `subsets`
- Imaging data with `images/` and `masks/` subdirectories
- Label CSV with `ID`, `label`, `group` columns
- Clinical data CSV

## Output

- `split_info/`: Split CSVs and DL list TXT files
- `features/`: Radiomics CSVs, `dl_features.csv`
- `models/`: Trained model PKL files
- `results/`: Prediction CSVs, `metrics.csv`, Nomogram CSVs
- `img/`: ROC, DCA, calibration, Grad-CAM, confusion matrices, nomogram

## How to Run

```bash
python main.py --mode data    # Generate dataset splits
python main.py --mode train   # Train all models
python main.py --mode infer   # Grad-CAM + feature extraction
python main.py --mode eval    # Evaluate and generate metrics
```
