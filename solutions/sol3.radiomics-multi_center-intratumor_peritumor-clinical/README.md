# sol3. 传统组学-多中心-瘤内瘤周-临床

## Overview

Multi-center traditional radiomics pipeline with intra-tumor, peritumoral, and combined (intra+peri) analysis, clinical integration, and Nomogram construction.

This solution extends radiomics modeling to include separate and combined peritumoral/intratumoral feature extraction across multi-center datasets, followed by clinical baseline statistics, clinical model training, model comparison, and Nomogram generation.

## Workflow Steps

1. **Step1.2 - Rad-瘤内 (Intra-tumor Radiomics)** (`train.py`, section 1)
   - Feature extraction using mask_id=1 (intra-tumor mask)
   - Statistical filtering, Pearson correlation, LASSO feature selection
   - Multi-model training and evaluation (task_type='INTRA')
   - Output: `features/intra_rad_features.csv`, `results/INTRA_<model>_train/test.csv`

2. **Step1.3 - Rad-瘤周 (Peritumoral Radiomics)** (`train.py`, section 2)
   - Feature extraction using mask_id=2 (peritumoral mask)
   - Statistical filtering, Pearson correlation, LASSO feature selection
   - Multi-model training and evaluation (task_type='PERI')
   - Output: `features/peri_rad_features.csv`, `results/PERI_<model>_train/test.csv`

3. **Step1 - Rad-瘤内+瘤周 (Combined Radiomics)** (`train.py`, section 3)
   - Feature extraction using both mask IDs (intra + peri), merged into one feature set
   - Statistical filtering, Pearson correlation, LASSO feature selection
   - Multi-model training and evaluation (task_type='ALL')
   - Output: `features/all_rad_features.csv`, `results/ALL_<model>_train/test.csv`

4. **Step4 - 临床基线统计分析** (`eval.py`, section 1)
   - Clinical data merging and baseline statistics per group and per label
   - Univariate and multivariate logistic regression analysis
   - Output: `data/clinical.csv`, `stats.csv`, `clinic_sel.csv`, `img/univariable_reg.csv`, `img/multivariable_reg.csv`

5. **Step5 - Clinical模型** (`eval.py`, section 2)
   - Train clinical models using selected clinical features
   - ROC, confusion matrix, DCA visualizations
   - Output: `results/Clinic_<model>_train/test.csv`

6. **Step6.1 - 指标对比** (`eval.py`, section 3)
   - Compare multiple signatures (INTRA, PERI, ALL, Clinic) across train and test cohorts
   - ROC, Delong test, DCA, calibration curves, Hosmer-Lemeshow test
   - Output: `img/compare_train/test_auc.svg`, `img/compare_delong_*.svg`

7. **Step6.2 - 指标汇总-Nomogram** (`eval.py`, section 4)
   - Fit Nomogram combining clinical features + best Rad Signature via Logistic Regression
   - Comprehensive metrics summary across all cohorts
   - Output: `results/Nomo_train/test.csv`, `img/train/test_auc.svg`, `nomogram.png`

## Input

- `config.yaml` — configuration (ml_models, compare_model, summary_model, sel_model, task_column, label_file, etc.)
- `custom_settings/` — custom feature extraction YAML
- Image directory: 3D NIfTI images + masks (mask_id=1 for intra-tumor, mask_id=2 for peritumoral)
- Label file: multi-center CSV with `ID`, `group`, and task column
- Clinical data: CSV with clinical features

## Output

- `img/` — all visualization figures (SVG/PNG)
- `results/` — prediction scores per signature and model
- `features/` — extracted radiomics features (intra, peri, all)
- `data/` — processed clinical data
- `stats.csv`, `clinic_sel.csv` — clinical statistics and selected features

## How to Run

```bash
# Run full pipeline
python main.py --mode all

# Run only radiomics training (intra/peri/combined)
python main.py --mode train

# Run only evaluation/metrics
python main.py --mode eval
```

Or run individual scripts directly:
```bash
python train.py   # Step1: Radiomics (intra, peri, combined)
python eval.py    # Step4-6: Clinical + comparison + Nomogram
```
