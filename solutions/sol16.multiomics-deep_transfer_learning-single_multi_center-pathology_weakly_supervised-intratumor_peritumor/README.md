# sol16: Multi-omics — Radiology + Pathology (Weakly Supervised) with Tumoral/Peritumoral

## Purpose

This solution combines radiology-based radiomics (tumoral and peritumoral regions) with pathology-based weakly supervised deep learning. It aggregates patch-level pathology predictions to WSI-level features using histogram and TF-IDF encoding, then fuses radiology and pathology features with clinical data.

## Workflow

1. **data** (Step 0 + Step 2.1) — List-mode dataset split; walk patch directory and generate patch train/val list files.
2. **train** (Steps 1.1-1.4, 2.2, 2.5) — Radiology radiomics pipeline (tumoral+peritumoral); pathology patch DL training; WSI-level modeling on histo_tfidf features.
3. **infer** (Steps 2.4, 2.6) — Patch2WSI aggregation (histogram + TF-IDF); Grad-CAM on patch images.
4. **eval** (Steps 2.3, 3.1, 3.2, 4) — Pathology performance evaluation; clinical baseline; metric summary with Nomogram.

## Input

- `config.yaml`: `radio_dir`, `label_file`, `task_column`, `patch_dir`, `patch_result_file`, `model_name`, `save_dir`
- Radiology NIfTI images and masks (tumoral mask_id=1, peritumoral mask_id=2)
- Pathology patch images organized by sample ID
- Label CSV

## Output

- `split_info/`: Split CSVs and patch list TXT files
- `features/`: `histogram.csv`, `tfidf.csv`, `histo_tfidf.csv`, radiology CSVs
- `results/`: Prediction CSVs, `metrics.csv`
- `img/`: Grad-CAM overlays, ROC, DCA, nomogram

## How to Run

```bash
python main.py --mode data    # Dataset split + patch list generation
python main.py --mode train   # Radiomics and pathology training
python main.py --mode infer   # Patch2WSI + Grad-CAM
python main.py --mode eval    # Evaluation
```
