# sol10: Multi-modal Traditional Radiomics with Modal Comparison and Clinical

## Purpose

This solution implements a multi-modal traditional radiomics pipeline for binary classification tasks. It supports single or multiple imaging modalities (e.g., CT, MR, or combined), clinical data integration, and cross-modal performance comparison.

## Workflow

1. **data** — Split the label CSV into train/val/test sets and generate DL list files.
2. **train** — Extract radiomics features per modal, apply t-test, Pearson correlation, LASSO selection, and train multiple ML classifiers (SVM, LR, RandomForest, XGBoost, LightGBM, etc.).
3. **eval** — Clinical baseline statistics, uni/multi-variable logistic regression, clinical ML model, modal comparison (DeLong, NRI, IDI, DCA, calibration), and Nomogram fusion.

## Input

- `config.yaml`: Configuration including `radio_dir`, `label_file`, `task_column`, `dataset_column`, `clinic_file`, `sel_modals`, `ml_models`, `compare_models`, `summary_models`, `subsets`, `sel_model`
- Imaging data directory with `images/` and `masks/` subfolders per modal
- Label CSV with columns: `ID`, `label`, `group`
- Clinical data CSV

## Output

- `split_info/`: Train/val/test split CSVs and DL list files
- `features/`: Radiomics feature CSVs per modal
- `models/`: Trained sklearn model PKL files
- `results/`: Prediction CSVs, `metrics.csv`, `unimulti.csv`, Nomogram CSV
- `img/`: ROC curves, DCA, calibration, confusion matrices, feature plots, nomogram

## How to Run

```bash
# Step 1: Generate dataset splits
python main.py --mode data

# Step 2: Train radiomics models (configure sel_modals in config.yaml)
python main.py --mode train

# Step 3: Evaluate and generate metrics
python main.py --mode eval
```

Configure `config.yaml` to set modal selection, file paths, and model lists before running.
