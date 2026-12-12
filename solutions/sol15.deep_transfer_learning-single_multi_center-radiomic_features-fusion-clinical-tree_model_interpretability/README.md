# sol15: DL + Radiomics + Clinical with Tree Model Interpretability

## Purpose

This solution extends the standard DL+radiomics+clinical pipeline (sol11) with a dedicated tree model interpretability module. It supports XGBoost tree visualization, LightGBM tree plot, sklearn feature importance plots, and logistic regression formula extraction.

## Workflow

1. **data** (Part 0) — Generate dataset splits and DL list files.
2. **train** (Parts 1-3) — Train 2D DL model, extract deep features, train Rad, DL, and Rad+DL models.
3. **infer** (Part 6, Step 1) — Grad-CAM visualization.
4. **eval** (Parts 4-5) — Clinical baseline, clinical model, metric summary.
5. **utils** (Part 6, Step 2) — Tree model interpretability: feature importance, tree plots, LR formula.

## Input

- `config.yaml`: Standard radiomics/DL config keys
- Trained model PKL files in `models/`

## Output

- `img/`: Feature importance plots, tree structure plots, LR formula TXT
- Standard outputs from DL/radiomics pipeline (see sol11 README)

## How to Run

```bash
python main.py --mode data
python main.py --mode train
python main.py --mode infer
python main.py --mode eval
python main.py --mode utils    # Tree model interpretability
```
