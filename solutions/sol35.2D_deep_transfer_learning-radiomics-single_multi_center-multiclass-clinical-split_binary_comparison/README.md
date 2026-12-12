# sol35. 2D_deep_transfer_learning-radiomics-single_multi_center-multiclass-clinical-split_binary_comparison

> 标题与说明待补：本目录的说明文件原为论文方法段摘录，缺方案标题。参数以 `config.yaml` 为准。
# Introduction

In this study, we introduce a deep learning-based radiomics model designed for the prediction of 【task】. Handcrafted features were initially extracted from computed tomography (CT) images utilizing the pyradiomics library. Subsequently, deep features were derived by cropping the maximum area slice of the region of interest (ROI) from CT images. These features were further enriched by leveraging transfer learning techniques with a pretrained ResNet50 model. To identify the most robust, non-redundant, and predictive features, we employed correlation filtering and Lasso regression. Ultimately, a radiomics signature and a corresponding radiomics nomogram were developed on an independent validation cohort. Figure 1 illustrates the workflow of radiomics analysis employed in this research.

Fig1. Workflow of this study.

## Methods

### Patients

> 这里填一下你的入组出组标准

This study divided the samples into two cohorts: a training cohort, comprising 70% of the data, and an internal validation cohort, consisting of the remaining 30%. 

### Image Acquisition

> 数据获取对应的参数，参考一下下面这个描述


**ROI Segmentation**: In our study, the Region of Interest (ROI) was manually delineated on the training dataset using ITK-SNAP, with annotations conducted by two experienced radiologists. Any discrepancies in their annotations were resolved by a senior radiologist boasting over 20 years of experience. This meticulous manual delineation provided the foundational training data for our subsequent development of an automatic segmentation model.

### Radiomics Procedure

#### Feature Extraction


Radiomic features were extracted for each habitat-derived subregion, encompassing three major categories: morphological descriptors, first-order intensity statistics, and texture-based metrics. Morphological features characterized the geometry and spatial configuration of each subregion, while intensity features quantified voxel-level signal distributions. Texture features captured intratumoral heterogeneity through matrix-based approaches, including GLCM, GLRLM, GLSZM, and NGTDM. All radiomic features were extracted using the PyRadiomics library (version 3.0.1), following the standards established by the Imaging Biomarker Standardization Initiative (IBSI).

#### Feature Selection


**Feature Standardization and Preliminary Screening**: All extracted features were first standardized using Z-score normalization to ensure comparability across heterogeneous scales. Univariate statistical tests were then applied, and features significantly associated with the target outcome (*p* < 0.05) were retained as the preliminary candidate set for further dimensionality reduction.

**Redundancy Elimination and mRMR Ranking**: To control for redundancy, pairwise Pearson correlation coefficients were computed. When two features exhibited high collinearity (|*r*| > 0.9), the one with lower discriminative variance was discarded. The remaining features were subsequently ranked using the minimum Redundancy Maximum Relevance (mRMR) algorithm, which selects variables with maximal predictive relevance while minimizing redundancy within the feature pool.

**Final Selection with LASSO Regularization**: The refined feature set was further reduced via Least Absolute Shrinkage and Selection Operator (LASSO) regression. By penalizing the absolute magnitude of regression coefficients, LASSO effectively shrunk non-informative predictors to zero, retaining only the most contributory features. The optimal penalty parameter λ was determined by 10‑fold cross-validation to balance sparsity with predictive accuracy. The final subset of selected features was then used for model construction.

### Deep Learning Procedure

#### Data Preparation


**Pre-processing**: Initially CT, MRT1, MRT2 images were resampled to achieve a voxel spacing of 1x1x1 mm, utilizing bilinear interpolation for the images and nearest neighbor interpolation for the labels. For CT images, the intensity values were adjusted to a range of [-5, 85], with a window width of 40 and a window level of 90, through a linear transformation, incorporating an optional clipping step.

#### Model Training


**Transfer Learning**: In this study, we explored the performance of prominent networks such as ResNet50, ResNet101, and DenseNet121 to enhance the performance of traditional CNN-based models. Additionally, we conducted comparative analyses of these models to identify the most suitable algorithm for our specific research requirements.

**Hyper Parameters**: In our study, to ensure the model's effectiveness across various patient populations with notable variability, we implemented transfer learning. This process involved initializing the model with pre-trained weights from the ImageNet database, enhancing its adaptability to diverse datasets. A critical aspect of our approach was the meticulous adjustment of the learning rate to foster better generalization across datasets. For this purpose, we employed the cosine decay learning rate strategy, defined as follows:
$$
\eta_t=\eta_{min}^{i}+\frac{1}{2}(\eta_{max}^{i}-\eta_{min}^{i})(1+cos(\frac{T_{cur}}{T_i}\pi))
$$

The notation $\eta_{min}^{i}=0$ sets the minimum learning rate, while $\eta_{max}^{i}=0.01$ establishes the maximum learning rate. The term $T_i=30$ denotes the number of epochs in the iterative training process. Other essential hyperparameters include the use of Stochastic Gradient Descent (SGD) as the optimizer and softmax cross-entropy for the loss function.


**Feature Early Fusion**: We integrated $features_{dl}$, $features_{rad}$ using a feature concatenation method ($\oplus$), combining these into a single comprehensive feature vector:
$$
feature_{fusion} = features_{dl} \oplus features_{rad}
$$

#### Signature Building


**Radiomics Signature**: By employing LASSO for stringent feature selection, we constructed the radiomics risk model using machine learning algorithms such as Logistic Regression, Support Vector Machine, and Random Forest. Comparative analyses were performed to gauge each model's performance, and we investigated the benefits of feature fusion by integrating multi-modal features, allowing us to explore the advantages of combining multiple imaging modalities to enhance predictive accuracy.

**Deep Learning Signature**: In our model, the output probabilities calculated by the CNN were defined as the Deep Learning Signature.

**Deep Learning Radiomics Signature**: For the optimal deep learning model in our study, the CNN model exhibited the best performance in the test set. We utilized its penultimate layer for feature extraction. Given the complexity of the CNN model, we applied Principal Component Analysis (PCA) to reduce these features to a more manageable 512 dimensions.

For constructing the Deep Learning Radiomics (DLR) signature, we employed a pre-fusion algorithm that combines the deep learning features with radiomic features. Subsequently, we followed a procedure similar to the one used in radiomics for feature selection and model construction.

**Combined Model**: To enhance its clinical relevance, we performed univariable and stepwise multivariable analyses on all clinical features to identify those of significance. By integrating these selected clinical features with the predictions from our deep learning model, we developed a Logistic Regression (LR) linear model, culminating in the creation of the Combined Signature. This signature was effectively visualized using a nomogram.

### Metrics


To comprehensively assess the discriminative performance of all models across the three classification tasks, we employed both macro and micro AUC metrics. Given the multi-class nature of our study, the micro-averaged AUC was utilized to provide an overall evaluation of model performance by aggregating contributions from all classes. A confusion matrix was further employed to visualize model performance across specific categories, offering insights into misclassification patterns and class-wise predictive accuracy. Finally, we conducted a supplementary analysis using a one versus others approach to evaluate the model's ability to distinguish the complete response category from non-response groups.


### Statistical Analysis


The normality of clinical features was verified using the Shapiro-Wilk test. Continuous variables were subjected to the t-test or the Mann-Whitney U test based on their distribution characteristics. Categorical variables were examined using Chi-square (χ²) tests. The baseline characteristics across all cohorts are detailed in Table 1. Notably, p-values exceeding 0.05 between cohorts indicated no significant differences, thus confirming an unbiased division between groups.

All data analyses were executed on the ZkeyAI platform version 4.9.1 utilizing Python 3.7.12. Statistical assessments were conducted with Statsmodels version 0.13.2. Radiomics feature extraction was performed via PyRadiomics version 3.0.1. Machine learning implementations, including the Support Vector Machine (SVM), were facilitated using Scikit-learn version 1.0.2. Our deep learning frameworks were developed on PyTorch version 1.11.0, optimized for enhanced performance through CUDA version 11.3.1 and cuDNN version 8.2.1.


| feature_name   | -label=ALL    | -label=test   | -label=train   | -label=val    | pvalue   |
|:---------------|:--------------|:--------------|:---------------|:--------------|:---------|
| age            | 44.878±17.033 | 45.694±17.687 | 44.496±16.778  | 44.580±16.963 | 0.888    |
| BMI            | 23.102±2.498  | 22.961±2.889  | 23.258±2.293   | 22.943±2.371  | 0.645    |
| chemotherapy   |               |               |                |               | 0.518    |
| 0              | 96(40.506)    | 33(45.833)    | 43(37.391)     | 20(40.000)    |          |
| 1              | 141(59.494)   | 39(54.167)    | 72(62.609)     | 30(60.000)    |          |
| gender         |               |               |                |               | 0.115    |
| 0              | 20(8.439)     | 10(13.889)    | 6(5.217)       | 4(8.000)      |          |
| 1              | 217(91.561)   | 62(86.111)    | 109(94.783)    | 46(92.000)    |          |
| degree         |               |               |                |               | 0.501    |
| 0              | 53(22.363)    | 14(19.444)    | 29(25.217)     | 10(20.000)    |          |
| 1              | 182(76.793)   | 58(80.556)    | 84(73.043)     | 40(80.000)    |          |
| 2              | 2(0.844)      |               | 2(1.739)       |               |          |
| Tstage         |               |               |                |               | 0.278    |
| 0              | 52(21.941)    | 12(16.667)    | 30(26.087)     | 10(20.000)    |          |
| 1              | 59(24.895)    | 17(23.611)    | 31(26.957)     | 11(22.000)    |          |
| 2              | 65(27.426)    | 27(37.500)    | 25(21.739)     | 13(26.000)    |          |
| 3              | 61(25.738)    | 16(22.222)    | 29(25.217)     | 16(32.000)    |          |
| smoke          |               |               |                |               | 0.551    |
| 0              | 59(24.895)    | 20(27.778)    | 25(21.739)     | 14(28.000)    |          |
| 1              | 178(75.105)   | 52(72.222)    | 90(78.261)     | 36(72.000)    |          |
| drink          |               |               |                |               | 0.712    |
| 0              | 78(32.911)    | 26(36.111)    | 35(30.435)     | 17(34.000)    |          |
| 1              | 159(67.089)   | 46(63.889)    | 80(69.565)     | 33(66.000)    |          |

Table1. baseline characters of our cohorts.

## Results


### Signature Comparison

这里可以添加指标解读

| Signature   |   Acc |   AUC | 95% CI      |   Sensitivity |   Specificity |   PPV |   NPV | Model        | Cohort   |
|:------------|------:|------:|:------------|--------------:|--------------:|------:|------:|:-------------|:---------|
| Clinical    | 0.75  | 0.552 | 0.489-0.615 |         0     |         1     | 0     | 0.75  | SVM          | train    |
| Clinical    | 0.75  | 0.645 | 0.556-0.733 |         0     |         1     | 0     | 0.75  | SVM          | val      |
| Clinical    | 0.75  | 0.699 | 0.629-0.769 |         0     |         1     | 0     | 0.75  | SVM          | test     |
| Radiomics   | 0.754 | 0.692 | 0.636-0.748 |         0.122 |         0.965 | 0.538 | 0.767 | RandomForest | train    |
| Radiomics   | 0.745 | 0.609 | 0.522-0.697 |         0.06  |         0.973 | 0.429 | 0.756 | RandomForest | val      |
| Radiomics   | 0.733 | 0.618 | 0.547-0.689 |         0.083 |         0.949 | 0.353 | 0.756 | RandomForest | test     |
| DL2D        | 0.715 | 0.609 | 0.548-0.670 |         0.061 |         0.933 | 0.233 | 0.749 | resnet18     | train    |
| DL2D        | 0.745 | 0.62  | 0.531-0.709 |         0.02  |         0.987 | 0.333 | 0.751 | resnet18     | val      |
| DL2D        | 0.764 | 0.691 | 0.621-0.761 |         0.097 |         0.986 | 0.7   | 0.766 | resnet18     | test     |
| DLR         | 0.989 | 1     | 1.000-1.000 |         0.957 |         1     | 1     | 0.986 | RandomForest | train    |
| DLR         | 0.745 | 0.576 | 0.482-0.671 |         0.08  |         0.967 | 0.444 | 0.759 | RandomForest | val      |
| DLR         | 0.729 | 0.605 | 0.532-0.678 |         0.097 |         0.94  | 0.35  | 0.757 | RandomForest | test     |
| NomoFusion  | 0.965 | 0.998 | 0.996-1.000 |         0.87  |         0.997 | 0.99  | 0.958 | RandomForest | train    |
| NomoFusion  | 0.705 | 0.626 | 0.538-0.713 |         0.14  |         0.893 | 0.304 | 0.757 | RandomForest | val      |
| NomoFusion  | 0.729 | 0.555 | 0.477-0.633 |         0.181 |         0.912 | 0.406 | 0.77  | RandomForest | test     |
| Combined    | 0.75  | 0.68  | 0.621-0.739 |         0     |         1     | 0     | 0.75  | SVM          | train    |
| Combined    | 0.75  | 0.604 | 0.514-0.694 |         0     |         1     | 0     | 0.75  | SVM          | val      |
| Combined    | 0.75  | 0.666 | 0.596-0.736 |         0     |         1     | 0     | 0.75  | SVM          | test     |

Table3. Metrics on different signature.

<img src="img/Clinical_SVM_train_roc.svg" style = "zoom: 33%" /><img src="img/Clinical_SVM_val_roc.svg" style = "zoom: 33%" /><img src="img/Clinical_SVM_test_roc.svg" style = "zoom: 33%" />
<img src="img/Radiomics_RandomForest_train_roc.svg" style = "zoom: 33%" /><img src="img/Radiomics_RandomForest_val_roc.svg" style = "zoom: 33%" /><img src="img/Radiomics_RandomForest_test_roc.svg" style = "zoom: 33%" />
<img src="img/DL2D_resnet18_train_roc.svg" style = "zoom: 33%" /><img src="img/DL2D_resnet18_val_roc.svg" style = "zoom: 33%" /><img src="img/DL2D_resnet18_test_roc.svg" style = "zoom: 33%" />
<img src="img/DLR_RandomForest_train_roc.svg" style = "zoom: 33%" /><img src="img/DLR_RandomForest_val_roc.svg" style = "zoom: 33%" /><img src="img/DLR_RandomForest_test_roc.svg" style = "zoom: 33%" />
<img src="img/NomoFusion_RandomForest_train_roc.svg" style = "zoom: 33%" /><img src="img/NomoFusion_RandomForest_val_roc.svg" style = "zoom: 33%" /><img src="img/NomoFusion_RandomForest_test_roc.svg" style = "zoom: 33%" />
<img src="img/Combined_SVM_train_roc.svg" style = "zoom: 33%" /><img src="img/Combined_SVM_val_roc.svg" style = "zoom: 33%" /><img src="img/Combined_SVM_test_roc.svg" style = "zoom: 33%" />

Fig 3. Different signatures‘ ROC on different cohort.

<img src="img/Clinical_SVM_train_cm.svg" style = "zoom: 66%" /><img src="img/Clinical_SVM_val_cm.svg" style = "zoom: 66%" /><img src="img/Clinical_SVM_test_cm.svg" style = "zoom: 66%" />
<img src="img/Radiomics_RandomForest_train_cm.svg" style = "zoom: 66%" /><img src="img/Radiomics_RandomForest_val_cm.svg" style = "zoom: 66%" /><img src="img/Radiomics_RandomForest_test_cm.svg" style = "zoom: 66%" />
<img src="img/DL2D_resnet18_train_cm.svg" style = "zoom: 66%" /><img src="img/DL2D_resnet18_val_cm.svg" style = "zoom: 66%" /><img src="img/DL2D_resnet18_test_cm.svg" style = "zoom: 66%" />
<img src="img/DLR_RandomForest_train_cm.svg" style = "zoom: 66%" /><img src="img/DLR_RandomForest_val_cm.svg" style = "zoom: 66%" /><img src="img/DLR_RandomForest_test_cm.svg" style = "zoom: 66%" />
<img src="img/NomoFusion_RandomForest_train_cm.svg" style = "zoom: 66%" /><img src="img/NomoFusion_RandomForest_val_cm.svg" style = "zoom: 66%" /><img src="img/NomoFusion_RandomForest_test_cm.svg" style = "zoom: 66%" />
<img src="img/Combined_SVM_train_cm.svg" style = "zoom: 66%" /><img src="img/Combined_SVM_val_cm.svg" style = "zoom: 66%" /><img src="img/Combined_SVM_test_cm.svg" style = "zoom: 66%" />

Fig 4. Different signatures‘ confusion Matrix on different cohort.

# Discussion

