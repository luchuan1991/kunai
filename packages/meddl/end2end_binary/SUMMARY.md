# Standardized Binary Classification with ZCode Data

## Overview
This project implements a standardized binary classification pipeline using skin cancer images from the zcode/data repository. The implementation includes:
- Data preparation and splitting
- Model training using ResNet18
- Evaluation with comprehensive metrics
- Inference with visualizations

## Architecture
- **Main Pipeline**: `main.py` orchestrates the workflow
- **Data Preparation**: `dataset.py` handles data loading and splitting
- **Training**: `train_standard.py` contains the training logic
- **Evaluation**: `eval.py` computes metrics and generates plots
- **Inference**: `inference.py` runs predictions on new data

## Key Features
1. **Standardized Structure**: Consistent interfaces and configurations
2. **Modular Design**: Separate modules for each stage of the pipeline
3. **Comprehensive Evaluation**: Metrics include accuracy, AUC, precision, recall, F1
4. **Visualization**: Training curves, confusion matrices, ROC curves, and inference results
5. **Configurable**: YAML-based configuration system

## Data Source
Uses skin cancer images from `/mnt/data/vscode/zcode/data/imaging/skin4seg/`
- Binary classification: Benign vs Malignant
- Preprocessed with standard normalization and augmentations

## Outputs
- **Models**: Saved trained models in `outputs/models/`
- **Plots**: Visualizations in `outputs/plots/`
- **Logs**: Training and inference logs in `outputs/logs/`

## Results
- Training successfully completed with generated plots and metrics
- Achieved reasonable performance on the skin cancer classification task
- Created comprehensive visualizations for model evaluation

## Dependencies
- PyTorch and TorchVision for deep learning
- Scikit-learn for metrics
- Pandas, NumPy for data processing
- Matplotlib, Seaborn for visualization