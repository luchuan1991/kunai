# sol1. 传统组学-单中心-临床

## Overview

Single-center traditional radiomics pipeline with clinical integration and Nomogram construction.

This solution builds a radiomics model from 3D medical images (e.g., CT), performs clinical baseline statistics, constructs a clinical model, and combines both signatures into a Nomogram.

## Workflow Steps

1. **Step1 - Radiomics Modeling** (`train.py`)
   - Data inspection and image/mask loading
   - Feature extraction using PyRadiomics (ConventionalRadiomics)
   - Feature normalization, statistical filtering (p < 0.05)
   - Correlation analysis and redundancy removal
   - LASSO feature selection
   - Multi-model training (SVM, KNN, RandomForest, ExtraTrees, XGBoost, LightGBM, MLP, LR)
   - ROC, confusion matrix, DCA visualization
   - Output: `results/Rad_<model>_train.csv`, `results/Rad_<model>_test.csv`, `group.csv`

2. **Step2 - Clinical Baseline Statistics** (`eval.py`, section 1)
   - Load clinical data and merge with group info
   - Map categorical columns to numerical
   - Compute baseline statistics (train/test split)
   - Univariate and multivariate logistic analysis
   - Output: `stats.csv`, `clinic_sel.csv`, `data/clinical.csv`

3. **Step3 - Clinical Model** (`eval.py`, section 2)
   - Train clinical models using selected clinical features
   - ROC, confusion matrix, DCA visualization
   - Output: `results/Clinic_<model>_train/test.csv`

4. **Step4 - Metrics Summary & Nomogram** (`eval.py`, section 3)
   - Combine Clinic Signature + Rad Signature via Logistic Regression → Nomogram
   - Compare all three models (AUC, Delong test, DCA, calibration curves)
   - Output: `results/Nomo_train/test.csv`, `img/train_auc.svg`, `img/test_auc.svg`, `nomogram.png`

## Input

- `config.yaml` / `custom_settings/` — project configuration
- Image directory: 3D NIfTI images + masks (see `radio_dir` in config)
- Label file: `label.csv` with `ID` and task column
- Clinical data: CSV with clinical features and `ID` column

## Output

- `img/` — all visualization figures (SVG format)
- `results/` — prediction scores for each model and cohort
- `models/` — saved trained model files (.pkl)
- `stats.csv` — clinical baseline statistics table
- `group.csv` — train/test group assignment

## How to Run

```bash
# Run full pipeline
python main.py --mode all

# Run only radiomics training
python main.py --mode train

# Run only evaluation/metrics
python main.py --mode eval
```

Or run individual scripts directly:
```bash
python train.py   # Step1: Radiomics
python eval.py    # Step2-4: Clinical + Nomogram
```

## References

Based on: Paper.md — traditional radiomics single-center study with clinical integration.
Feature extraction: PyRadiomics. Models: scikit-learn, XGBoost, LightGBM.
Nomogram constructed using Logistic Regression combining Rad Signature + Clinical Signature.
