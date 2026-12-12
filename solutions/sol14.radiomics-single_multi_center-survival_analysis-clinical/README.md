# sol14: Traditional Radiomics — Single/Multi-center Survival Analysis with Clinical

## Purpose

This solution implements a survival analysis pipeline using traditional radiomics features. It applies univariate Cox regression for feature selection, followed by LASSO-Cox for feature reduction, and trains a CoxPH model for risk stratification. Kaplan-Meier curves, C-index with 95% CI, time-dependent AUC, DCA, and calibration plots are generated.

## Workflow

1. **data** — Split label CSV into train/val/test sets.
2. **train** — Extract radiomics features, univariate Cox selection (p<0.05), LASSO-Cox selection, fit CoxPHFitter, compute risk scores, plot Kaplan-Meier curves.
3. **eval** — C-index with bootstrap 95% CI (Step 4.1), time-dependent AUC, DCA, calibration per time point (Step 4.2).

## Input

- `config.yaml`: `radio_dir`, `label_file`, `task_column`, `time_column`, `event_column`, `time_settings` (list of time points in months), `dataset_column`
- Imaging data with `images/` and `masks/` subdirectories
- Label CSV with `ID`, `label`, `group`, time, and event columns

## Output

- `features/`: Radiomics feature CSVs
- `models/`: Fitted CoxPH model PKL files
- `results/`: Risk score CSVs, `metrics.csv` with C-index
- `img/`: Kaplan-Meier curves, time-dependent ROC/DCA/calibration plots, LASSO plots

## How to Run

```bash
python main.py --mode data
python main.py --mode train
python main.py --mode eval
```
