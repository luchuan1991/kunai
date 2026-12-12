# sol27. 传统组学-2.5D vs 2D深度学习-(单)多中心-生存分析-临床

## Purpose
Compares 2.5D multi-channel deep learning against standard 2D deep learning for survival analysis, combined with traditional radiomics and clinical features. Builds Cox models for each modality and an integrated Combined model with Nomogram. Supports single- and multi-center cohorts.

## Tech Stack
- zkey_algo (ZkeyAI platform): radiomics extraction, survival training (run_survival), Grad-CAM, feature extraction
- PyTorch / MONAI: 2D and 2.5D (multi-channel .npy) CNN training for survival, Grad-CAM visualization
- PyRadiomics (ConventionalRadiomics): traditional radiomic feature extraction from 3D NIfTI
- lifelines (CoxPHFitter, KaplanMeierFitter, logrank_test): Cox regression, KM plots, C-index, Nomogram
- LASSO-Cox (lasso_cox_cv): penalized feature selection for survival
- pandas, numpy, matplotlib, seaborn

## Workflow
1. **Data** (`dataset.py`): Split survival label CSV into train/val/test for both 2D (.png) and 2.5D (.npy) pipelines with 10 random trials.
2. **Train** (`train.py`):
   - Step 1.2.1: Train 2D CNN models (e.g., resnet50, resnet101) for survival using `run_survival`.
   - Step 1.2.2: Train 2.5D multi-channel CNN models using `run_survival` with `in_channels` and `.npy` data.
3. **Infer** (`inference.py`):
   - Step 1.3.1: Grad-CAM visualization for 2D DL model (3-panel: original, CAM, overlay).
   - Step 1.3.2: Grad-CAM visualization for 2.5D DL model (per-channel + CAM panels).
   - Step 1.4.1: 2D deep feature extraction with forward hook + PCA compression to 32 dims.
   - Step 1.4.2: 2.5D deep feature extraction with forward hook + PCA compression to 32 dims.
4. **Eval** (`eval.py`):
   - Step 1.1: Radiomics extraction → uni-Cox → LASSO-Cox → CoxPHFitter → KM plots → prediction export.
   - Step 2.1: Clinical baseline statistics (clinic_stats).
   - Step 2.2: Clinical Cox model (uni-Cox → CoxPHFitter → KM plots).
   - Step 3.1: Combined model (Radiomics + DL 2D + DL 2.5D + Clinical → CoxPHFitter) + Nomogram.
   - Step 4.1: C-index summary table with 95% CI for all models per cohort.
   - Step 4.2: Time-dependent AUC, DCA, calibration curves per time point and cohort.

## Input / Output
- Input: `config.yaml` with paths to image directories, label CSV, clinical CSV, DL model roots
- Key config keys: `radio_dir`, `label_file`, `clinic_file`, `event_col`, `duration_col`, `subsets`, `model_names`, `dl_sel_model`, `model_root`, `dl25d_sel_model`, `model25d_root`, `in_channels`, `time_settings`, `summary_models`
- Output: `split_info/`, `dl_models/`, `dl25d_models/`, `features/`, `results/`, `img/`, `data/`

## How to Run
```bash
python main.py data    # generate data splits (2D + 2.5D)
python main.py train   # train 2D and 2.5D DL survival models
python main.py infer   # Grad-CAM + feature extraction for both pipelines
python main.py eval    # radiomics, clinical, combined Cox + metrics
```
