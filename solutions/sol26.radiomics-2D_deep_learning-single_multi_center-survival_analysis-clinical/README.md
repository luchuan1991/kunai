# sol26. 传统组学-2D深度学习-(单)多中心-生存分析-临床

## Purpose
Builds a survival analysis pipeline combining traditional radiomics, 2D deep learning, and clinical features for single- or multi-center cohorts. Outputs Cox proportional hazard models, Kaplan-Meier curves, C-index tables with 95% CI, time-dependent AUC/DCA/calibration curves, and an integrated Combined model.

## Tech Stack
- zkey_algo (ZkeyAI platform): radiomics extraction, survival training, Grad-CAM, feature extraction
- PyTorch / MONAI: 2D CNN training for survival (run_survival), Grad-CAM visualization
- PyRadiomics (ConventionalRadiomics): traditional radiomic feature extraction from 3D NIfTI images
- lifelines (CoxPHFitter, KaplanMeierFitter, logrank_test): Cox regression, KM plots, C-index
- LASSO-Cox (lasso_cox_cv): penalized feature selection for survival
- pandas, numpy, matplotlib, seaborn

## Workflow
1. **Data** (`dataset.py`): Split survival label CSV into train/val/test with 10 random trials; generate `split_info/` files for DL training.
2. **Train** (`train.py`): Train 2D CNN models (e.g., resnet50, resnet101) for survival analysis using `run_survival`.
3. **Infer** (`inference.py`):
   - Step 1.3: Grad-CAM visualization for selected DL model.
   - Step 1.4: Deep feature extraction with forward hook + PCA compression to 32 dims.
4. **Eval** (`eval.py`):
   - Step 1.1: Radiomics extraction → uni-Cox → LASSO-Cox → CoxPHFitter → KM plots → prediction export.
   - Step 2.1: Clinical baseline statistics table (clinic_stats).
   - Step 2.2: Clinical Cox model (uni-Cox feature selection → CoxPHFitter).
   - Step 3.1: Combined model (Radiomics + DL + Clinical features → CoxPHFitter).
   - Step 4.1: C-index summary table with 95% CI for all models per cohort.
   - Step 4.2: Time-dependent AUC, DCA, calibration curves per time point and cohort.

## Input / Output
- Input: `config.yaml` with paths to image/mask directory, label CSV, clinical CSV, DL model root
- Key config keys: `radio_dir`, `label_file`, `clinic_file`, `event_col`, `duration_col`, `subsets`, `model_names`, `dl_sel_model`, `time_settings`, `summary_models`
- Output: `split_info/`, `dl_models/`, `features/`, `results/`, `img/`, `data/`

## How to Run
```bash
python main.py data    # generate data splits
python main.py train   # train DL survival models
python main.py infer   # Grad-CAM + feature extraction
python main.py eval    # radiomics, clinical, combined Cox + metrics
```
