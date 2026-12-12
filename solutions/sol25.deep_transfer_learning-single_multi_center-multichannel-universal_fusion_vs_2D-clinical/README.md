# sol25. 深度（迁移）学习-单（多）中心-多通道-万能图像融合 vs 2D深度学习-临床

## Purpose
Compares multi-channel 2.5D image fusion deep learning against standard 2D deep learning for binary classification. Integrates clinical features and generates Nomogram. Supports single- and multi-center cohorts.

## Tech Stack
- zkey_algo (ZkeyAI platform): classification pipeline, Grad-CAM, feature extraction
- PyTorch / MONAI
- scikit-learn, XGBoost, LightGBM
- lifelines (survival not primary here, clinical stats)
- pandas, numpy, matplotlib, seaborn

## Workflow
1. **Data** (`dataset.py`): Split label CSV into train/val/test for both 2.5D (.npy) and 2D (.png) pipelines with 10 random trials.
2. **Train** (`train.py`): Train CNN models (e.g., resnet50, resnet101) for 2.5D multi-channel and 2D standard pipelines.
3. **Infer** (`inference.py`): Grad-CAM visualization for both 2.5D and 2D models; deep feature extraction and PCA compression.
4. **Eval** (`eval.py`): Clinical baseline statistics, univariable/multivariable analysis, Clinical model building, model comparison (ROC/DCA/Calibration/DeLong/NRI/IDI), Nomogram generation.

## Input / Output
- Input: `config.yaml` with paths to label CSV, image directories, model config
- Output: `split_info/`, `dl_models/`, `features/`, `results/`, `img/`

## How to Run
```bash
python main.py data
python main.py train
python main.py infer
python main.py eval
```


---


In this study, we introduce a deep learning-based radiomics model designed for the prediction of 【task】. Handcrafted features were initially extracted from computed tomography (CT) images utilizing the pyradiomics library. Subsequently, deep features were derived by cropping the maximum area slice of the region of interest (ROI) from CT images. These features were further enriched by leveraging transfer learning techniques with a pretrained ResNet50 model. To identify the most robust, non-redundant, and predictive features, we employed correlation filtering and Lasso regression. Ultimately, a radiomics signature and a corresponding radiomics nomogram were developed on an independent validation cohort. Figure 1 illustrates the workflow of radiomics analysis employed in this research.

Fig1. Workflow of this study.

## Methods

### Patients

> 这里填一下你的入组出组标准

This study divided the samples into two cohorts: a training cohort, comprising 70% of the data, and an internal validation cohort, consisting of the remaining 30%. 

### Image Acquisition

> 数据获取对应的参数，参考一下下面这个描述


**ROI Segmentation**: In our study, the Region of Interest (ROI) was manually delineated on the training dataset using ITK-SNAP, with annotations conducted by two experienced radiologists. Any discrepancies in their annotations were resolved by a senior radiologist boasting over 20 years of experience. This meticulous manual delineation provided the foundational training data for our subsequent development of an automatic segmentation model.

### Deep Learning Procedure

#### Data Preparation


**Crop ROI**: In our methodology, for each patient, we selected the slice that presented the largest Region of Interest (ROI) as the representative image. To reduce complexity and minimize background noise in our algorithmic analysis, we retained only the smallest bounding rectangle encompassing the ROI. This rectangle was expanded by an additional 10 pixels, a decision guided by recent research highlighting the significance of peritumoral regions.

**Multi-Channel Image Fusion**: We processed four distinct imaging modalities: DCE, DWI, T2, and ADC. For each modality, we precisely cropped the largest ROI section and its corresponding habitat area mask. This method captures both the primary tumor cross-section and essential surrounding ecological features, addressing a common limitation in deep learning where only the largest cross-section is used, potentially missing critical contextual data. As a result, we assembled an eight-channel dataset that combines anatomical and ecological information for a more comprehensive analysis.

#### Model Training


**Transfer Learning**: In this study, we explored the performance of prominent networks such as ResNet50, ResNet101, and DenseNet121 to enhance the performance of traditional CNN-based models. Additionally, we conducted comparative analyses of these models to identify the most suitable algorithm for our specific research requirements.

**Hyper Parameters**: In our study, to ensure the model's effectiveness across various patient populations with notable variability, we implemented transfer learning. This process involved initializing the model with pre-trained weights from the ImageNet database, enhancing its adaptability to diverse datasets. A critical aspect of our approach was the meticulous adjustment of the learning rate to foster better generalization across datasets. For this purpose, we employed the cosine decay learning rate strategy, defined as follows:
$$
\eta_t=\eta_{min}^{i}+\frac{1}{2}(\eta_{max}^{i}-\eta_{min}^{i})(1+cos(\frac{T_{cur}}{T_i}\pi))
$$

The notation $\eta_{min}^{i}=0$ sets the minimum learning rate, while $\eta_{max}^{i}=0.01$ establishes the maximum learning rate. The term $T_i=30$ denotes the number of epochs in the iterative training process. Other essential hyperparameters include the use of Stochastic Gradient Descent (SGD) as the optimizer and softmax cross-entropy for the loss function.

#### Signature Building


**Deep Learning Signature**: In our model, the output probabilities calculated by the CNN were defined as the Deep Learning Signature.

### Metrics


The diagnostic efficacy of our deep learning model was rigorously evaluated in the test cohort through the construction of Receiver Operating Characteristic (ROC) curves to assess its discriminative ability. Calibration of the model was analyzed using calibration curves, complemented by the Hosmer-Lemeshow goodness-of-fit test to validate its reliability. Additionally, Decision Curve Analysis (DCA) was employed to appraise the clinical utility of our predictive models, facilitating an understanding of the potential benefits in a clinical context.

### Statistical Analysis


The normality of clinical features was verified using the Shapiro-Wilk test. Continuous variables were subjected to the t-test or the Mann-Whitney U test based on their distribution characteristics. Categorical variables were examined using Chi-square (χ²) tests. The baseline characteristics across all cohorts are detailed in Table 1. Notably, p-values exceeding 0.05 between cohorts indicated no significant differences, thus confirming an unbiased division between groups.

All data analyses were executed on the ZkeyAI platform version 4.9.1 utilizing Python 3.7.12. Statistical assessments were conducted with Statsmodels version 0.13.2. Radiomics feature extraction was performed via PyRadiomics version 3.0.1. Machine learning implementations, including the Support Vector Machine (SVM), were facilitated using Scikit-learn version 1.0.2. Our deep learning frameworks were developed on PyTorch version 1.11.0, optimized for enhanced performance through CUDA version 11.3.1 and cuDNN version 8.2.1.


| feature_name   | -label=ALL   | -label=test   | -label=train   | pvalue   |
|:---------------|:-------------|:--------------|:---------------|:---------|
| age            | 44.88±17.03  | 45.69±17.69   | 44.52±16.78    | 0.643    |
| BMI            | 23.10±2.50   | 22.96±2.89    | 23.16±2.31     | 0.281    |
| chemotherapy   |              |               |                | 0.337    |
| 0              | 96(40.51)    | 33(45.83)     | 63(38.18)      |          |
| 1              | 141(59.49)   | 39(54.17)     | 102(61.82)     |          |
| gender         |              |               |                | 0.082    |
| 0              | 20(8.44)     | 10(13.89)     | 10(6.06)       |          |
| 1              | 217(91.56)   | 62(86.11)     | 155(93.94)     |          |
| Feature        |              |               |                | 0.483    |
| 0              | 53(22.36)    | 14(19.44)     | 39(23.64)      |          |
| 1              | 182(76.79)   | 58(80.56)     | 124(75.15)     |          |
| 2              | 2(0.84)      |               | 2(1.21)        |          |
| Tstage         |              |               |                | 0.127    |
| 0              | 52(21.94)    | 12(16.67)     | 40(24.24)      |          |
| 1              | 59(24.89)    | 17(23.61)     | 42(25.45)      |          |
| 2              | 65(27.43)    | 27(37.50)     | 38(23.03)      |          |
| 3              | 61(25.74)    | 16(22.22)     | 45(27.27)      |          |
| smoke          |              |               |                | 0.607    |
| 0              | 59(24.89)    | 20(27.78)     | 39(23.64)      |          |
| 1              | 178(75.11)   | 52(72.22)     | 126(76.36)     |          |
| drink          |              |               |                | 0.588    |
| 0              | 78(32.91)    | 26(36.11)     | 52(31.52)      |          |
| 1              | 159(67.09)   | 46(63.89)     | 113(68.48)     |          |

Table1. baseline characters of our cohorts.

Our analyses were conducted using Python version 3.7.12 and statsmodels version 0.13.2. The development of our machine learning models utilized the scikit-learn version 1.0.2 interface. For deep learning training, we employed an NVIDIA 4090 GPU, with MONAI 0.8.1 and PyTorch 1.8.1 frameworks.

## Results

### Clinical Features

**Univariable Analysis**: In our study, we performed a detailed univariate analysis of all clinical features, emphasizing the calculation of Odds Ratios (OR) and associated p-values for each variable. This ratio played a critical role in the development of our final fusion model. In our experiment, significant features identified through univariable screening were employed in constructing the Clinical Signature.

| feature_name   |   OR_UNI |   OR lower 95%CI_UNI |   OR upper 95%CI_UNI |   p_value_UNI |   OR_MULTI |   OR lower 95%CI_MULTI |   OR upper 95%CI_MULTI |   p_value_MULTI |
|:---------------|---------:|---------------------:|---------------------:|--------------:|-----------:|-----------------------:|-----------------------:|----------------:|
| drink          |    0.378 |                0.267 |                0.535 |         0     |      0.352 |                  0.165 |                  0.754 |           0.024 |
| chemotherapy   |    0.437 |                0.306 |                0.622 |         0     |      0.649 |                  0.35  |                  1.203 |           0.249 |
| Feature        |    0.447 |                0.327 |                0.612 |         0     |      0.959 |                  0.492 |                  1.868 |           0.918 |
| gender         |    0.462 |                0.348 |                0.614 |         0     |      1.378 |                  0.408 |                  4.655 |           0.665 |
| smoke          |    0.482 |                0.353 |                0.66  |         0     |      2.139 |                  0.915 |                  5.003 |           0.141 |
| Tstage         |    0.794 |                0.689 |                0.914 |         0.007 |      1.329 |                  1.015 |                  1.74  |           0.082 |
| BMI            |    0.967 |                0.955 |                0.978 |         0     |      0.937 |                  0.876 |                  1.003 |           0.116 |
| age            |    0.986 |                0.98  |                0.992 |         0     |      1.008 |                  0.991 |                  1.026 |           0.436 |

Table 2. Univariable Analysis of clinical features.

### Deep Learning Radiomics Signature

#### Results

这里可以添加指标解读

| Signature       |   Accuracy |   AUC | 95% CI          |   Sensitivity |   Specificity |   PPV |   NPV | Cohort   |
|:----------------|-----------:|------:|:----------------|--------------:|--------------:|------:|------:|:---------|
| DL2D_resnet50   |      0.506 | 0.548 | 0.4527 - 0.6424 |         0.673 |         0.429 | 0.354 | 0.738 | train    |
| DL25D_resnet50  |      0.366 | 0.474 | 0.3779 - 0.5706 |         0.962 |         0.089 | 0.329 | 0.833 | train    |
| DL25D_resnet101 |      0.384 | 0.446 | 0.3513 - 0.5405 |         0.885 |         0.152 | 0.326 | 0.739 | train    |
| DL2D_resnet50   |      0.597 | 0.663 | 0.5275 - 0.7982 |         0.826 |         0.49  | 0.432 | 0.857 | test     |
| DL25D_resnet50  |      0.667 | 0.491 | 0.3298 - 0.6516 |         0.348 |         0.816 | 0.471 | 0.727 | test     |
| DL25D_resnet101 |      0.681 | 0.402 | 0.2518 - 0.5521 |         0.043 |         0.98  | 0.5   | 0.686 | test     |

Table 3. Metric results for Deep Learning Radiomics Signature.

#### Grad-CAM Visualization

To investigate the deep learning models' recognition abilities on various samples, we used the Gradient-weighted Class Activation Mapping (Grad-CAM) technique for visualization. Figure 4 illustrates Grad-CAM's application, highlighting the activations in the final convolutional layer relevant to cancer type prediction. This helps in identifying image regions that significantly impact the model's decision-making, offering insights into its interpretability.

这里添加一些CAM图

### Signature Comparison

这里可以添加指标解读

| Signature   |   Accuracy |   AUC | 95% CI          |   Sensitivity |   Specificity |   PPV |   NPV | Cohort   |
|:------------|-----------:|------:|:----------------|--------------:|--------------:|------:|------:|:---------|
| Clinic      |      0.683 | 0.568 | 0.4891 - 0.6469 |         0     |         1     | 0     | 0.683 | train    |
| DL2D        |      0.506 | 0.548 | 0.4527 - 0.6424 |         0.673 |         0.429 | 0.354 | 0.738 | train    |
| DL25D       |      0.366 | 0.474 | 0.3779 - 0.5706 |         0.962 |         0.089 | 0.329 | 0.833 | train    |
| Combined    |      0.634 | 0.602 | 0.5107 - 0.6933 |         0.481 |         0.705 | 0.431 | 0.745 | train    |
| Clinic      |      0.681 | 0.522 | 0.4000 - 0.6444 |         0     |         1     | 0     | 0.681 | test     |
| DL2D        |      0.597 | 0.663 | 0.5275 - 0.7982 |         0.826 |         0.49  | 0.432 | 0.857 | test     |
| DL25D       |      0.667 | 0.491 | 0.3298 - 0.6516 |         0.348 |         0.816 | 0.471 | 0.727 | test     |
| Combined    |      0.486 | 0.602 | 0.4618 - 0.7414 |         0.913 |         0.286 | 0.375 | 0.875 | test     |

Table3. Metrics on different signature.

<img src="img/train_auc.svg" style = "zoom: 33%;" /><img src="img/test_auc.svg" style = "zoom: 33%;" />

Fig 3. Different signatures‘ ROC on different cohort.

**Calibration Curve**: The Hosmer-Lemeshow (HL) test quantifies the discrepancy between predicted probabilities and observed outcomes; a lower HL statistic indicates better calibration.

<img src="img/train_cali.svg" style = "zoom: 50%" /><img src="img/test_cali.svg" style = "zoom: 50%" />

Fig 4. Calibration curves of different signatures for the test cohort.

**DeLong Test**: The DeLong test was applied to both training and testing sets to evaluate the statistical significance of differences between models. Our Combined model demonstrated a significant improvement over traditional omics and peritumoral area models. However, the improvement over the MIL model was not as pronounced. This could be attributed to the limited incremental information gain provided by the fusion of omics data with the MIL model.

<img src = "img/train_delong.svg" style = "zoom: 50%" /><img src = "img/test_delong.svg" style = "zoom: 50%" />

Figure 5. DeLong test results for different signatures.

### Clinical Use

**Decision Curve Analysis (DCA)**: Figure 6 presents the decision curve analysis (DCA) for both training and testing sets. The results indicate that our fusion model provides considerable advantages in terms of predicted probabilities. Furthermore, it consistently offers a greater potential for net benefit compared to other signatures, underscoring its effectiveness.

<img src = "img/train_dca.svg" style = "zoom: 50%" /><img src = "img/test_dca.svg" style = "zoom: 50%" />

Fig 6. Different signatures' decision curve on test cohort.

<img src = "img/nomogram.png" />

