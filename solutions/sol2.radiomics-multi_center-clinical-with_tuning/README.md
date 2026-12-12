# sol2. 传统组学-多中心-临床-带模型调参

## Overview

Multi-center traditional radiomics pipeline with clinical integration, hyperparameter-tuned ML models, algorithm comparison, and Nomogram construction.

This solution extends sol1 to multi-center datasets. It adds data split generation, explicit hyperparameter tuning for each ML algorithm, algorithm comparison across cohorts (Delong, NRI, IDI), and a combined Nomogram with web deployment export.

## Workflow Steps

1. **Step0 - 生成数据划分** (`dataset.py`)
   - Split single/multi-center label CSV into train/val/test subsets
   - Supports n_trails random splits and 2.5D data format output
   - Output: `split_info/label-RND-*.csv`, `split_info/train/val-RND-*.txt`

2. **Step1 - Radiomics建模-带调参** (`train.py`)
   - Feature extraction (with optional topology/Hessian/fractal features)
   - Statistical filtering, Pearson correlation, mRMR selection
   - LASSO feature selection
   - Explicit hyperparameter tuning per model (LR, SVM, RF, XGBoost, LightGBM, ExtraTrees, GradientBoosting, AdaBoost, MLP)
   - SMOTE optional oversampling
   - Export web deployment config
   - Output: `features/rad_features.csv`, `results/Radiomics_<model>_train/test.csv`

3. **Step2 - 临床基线统计分析** (`eval.py`, section 1)
   - Clinical data merging and baseline statistics per group and per label
   - Univariate and multivariate logistic regression analysis
   - Output: `data/clinical.csv`, `data/stats_<task>.csv`, `data/clinic_sel.csv`, `results/unimulti.csv`

4. **Step3 - Clinical模型** (`eval.py`, section 2)
   - Train clinical models with explicit hyperparameter tuning
   - ROC, confusion matrix, DCA visualizations per cohort
   - Output: `results/Clinic_<model>_train/test.csv`

5. **Step4.1 - 算法模型对比** (`eval.py`, section 3)
   - Compare multiple signatures across all cohorts (subsets from config)
   - ROC, Delong test, NRI, IDI, DCA, calibration curves
   - Output: `img/mc_<subset>_auc.svg`, `img/mc_delong_*.svg`, `img/mc_NRI_*.svg`

6. **Step4.2 - 指标汇总-Nomogram** (`eval.py`, section 4)
   - Fit Nomogram combining clinical features + best Rad Signature via Logistic Regression
   - Comprehensive metrics summary across all cohorts
   - Output: `results/Nomo_<subset>.csv`, `results/metrics.csv`, `img/nomogram.png`

## Input

- `config.yaml` — configuration (ml_models, compare_algos, summary_models, subsets, sel_model, etc.)
- `custom_settings/` — custom feature extraction YAML
- Image directory: 3D NIfTI images + masks
- Label file: multi-center CSV with `ID`, `group`, and task column
- Clinical data: CSV with clinical features

## Output

- `img/` — all visualization figures (SVG/PNG)
- `results/` — prediction scores, metrics summary, nomogram
- `features/` — extracted radiomics features
- `data/` — processed clinical data
- `web/` — web deployment config exports

## How to Run

```bash
# Run full pipeline
python main.py --mode all

# Run only dataset split generation
python main.py --mode dataset

# Run only radiomics training
python main.py --mode train

# Run only evaluation/metrics
python main.py --mode eval
```

Or run individual scripts directly:
```bash
python dataset.py   # Step0: data splits
python train.py     # Step1: Radiomics + hyperparameter tuning
python eval.py      # Step2-4: Clinical + comparison + Nomogram
```
